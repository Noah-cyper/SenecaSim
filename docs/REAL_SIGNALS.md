# Bringing REAL signals onto the web HMI

By default SenecaSim shows **virtual** signals. To display **real** field signals
on the web HMI (at your Cloudflare link), you feed real readings into the engine
through the **ingest API**. An "edge agent" running next to your hardware reads
the real value and pushes it; the value appears on the HMI within one tick and
also updates the Modbus register a real PLC reads.

```
Real sensor / PLC ─► edge agent (reads real value) ─► POST {your-link}/api/ingest
   4-20mA, Modbus,        runs near the hardware              │
   MQTT, GPIO, ADC…                                           ▼
                                    SenecaSim backend (sensor mode = external)
                                                              │
                                          ┌───────────────────┼─────────────────┐
                                          ▼                                     ▼
                                   WebSocket ─► web HMI                Modbus register ─► real PLC
                              (senecasim.<domain>)                    (LAN or Tunnel TCP)
```

The moment a sensor receives an ingested reading it flips to **`external`** mode
and its topology node turns green: **● REAL Sensor (LIVE)**. This keeps the
spec's rule — *VIRTUAL vs REAL is always explicit*.

## The ingest API

`POST {your-link}/api/ingest` — batch of readings:

```bash
curl -X POST https://senecasim.example.com/api/ingest \
  -H "Content-Type: application/json" \
  -H "X-Ingest-Token: $SENECASIM_INGEST_TOKEN" \
  -d '{"readings":[{"sensor_id":"sensor_pressure","value":6.5}]}'
```

`POST {your-link}/api/sensors/{id}/ingest` — single value: `{"value": 6.5}`.

- Value is in **engineering units** (e.g. bar). The engine applies the profile's
  transfer function → physical (mA) → raw → register, exactly like a virtual signal.
- Set `SENECASIM_INGEST_TOKEN` (env / `.env`) to require the `X-Ingest-Token`
  header. **Always set it in production** — ingest is write access from the field.
- These requests ride the same Cloudflare Worker route as the rest of `/api`, so
  your public link is all the edge agent needs.

## The edge agent

`examples/edge_agent.py` reads a source and pushes on an interval. Two sources:

```bash
# Test the whole path with no hardware (synthetic value):
python examples/edge_agent.py \
  --url https://senecasim.example.com --token "$SENECASIM_INGEST_TOKEN" \
  --sensor sensor_pressure --source demo

# Read a REAL Modbus device register and map raw -> engineering:
python examples/edge_agent.py \
  --url https://senecasim.example.com --token "$SENECASIM_INGEST_TOKEN" \
  --sensor sensor_pressure --source modbus \
  --modbus-host 192.168.1.50 --modbus-port 502 --slave 1 \
  --register 40001 --raw-min 0 --raw-max 65535 --eng-min 0 --eng-max 10
```

Adapt `read_modbus()` (or add a `read_*`) for your real source: a 4-20 mA loop on
an ADC/GPIO, an OPC UA node, an MQTT topic, a serial meter — anything you can read
in Python. It only has to return an engineering value and call `post_ingest()`.

## Dead-signal detection (staleness)

Real signals can stop. Set a sensor's `stale_after_s` (> 0) and if no fresh
reading arrives within that window the channel becomes **`comm_loss`** — a real
dead-signal fault the HMI and any PLC see, instead of a frozen last value. It
clears automatically when readings resume. (`stale_after_s = 0` disables it.)

## Which sensor ids exist?

`GET {your-link}/api/sensors` lists them. In the example project the pressure
sensor id is `sensor_pressure`. Add more sensors/devices by editing the project
(or a saved project) — each becomes an ingest target with no engine change.

## Do I need the Modbus part?

- **Just want real values on the web HMI?** Ingest + WebSocket is enough; you do
  not need to enable any protocol. The HMI shows the live real signal.
- **Want a real PLC to read the same real signal?** Enable Modbus TCP; the
  ingested value drives the register too. For a PLC over the internet see the
  Modbus-over-Cloudflare options in `docs/DEPLOYMENT.md`.
