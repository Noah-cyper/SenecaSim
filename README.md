# SenecaSim

Realistic industrial hardware & signal simulator for **SENECA** devices. It
replaces physical sensors and SENECA hardware during development, testing,
commissioning and demos, and lets a **real external PLC / HMI / SCADA / cloud**
communicate with it over real protocols (Modbus TCP/RTU, MQTT, OPC UA) — as if
wired to real field hardware.

```
Virtual sensor → Virtual SENECA device → Modbus/MQTT/OPC UA → REAL PLC → REAL HMI → REAL cloud
```

This is **not** a diagram or a fake signal generator. When Modbus TCP is enabled,
a real external Modbus client connects to a real `pymodbus` server and reads the
live register values the virtual device produces.

---

## What's implemented

- **Profile-driven engine** (`core/`) — signal, device, fault, scenario engines
  and a fixed-tick simulation loop. Manufacturer-independent: device behaviour
  comes from **JSON profiles** (`devices/seneca/*.json`), never model-specific code.
- **Real Modbus TCP server** (`protocols/modbus_tcp/`, `pymodbus`) — external
  clients connect and read/write. Register layout comes from each channel's profile.
- **Modbus RTU** (`pyserial`), **MQTT** (`paho-mqtt`, configurable payload), and an
  **OPC UA** scaffold (`asyncua`) behind one `ProtocolAdapter` abstraction.
- **FastAPI backend** (`backend/`) — REST control + WebSocket live values +
  SQLite/JSON project persistence.
- **React + TypeScript UI** (`frontend/`) — topology, signal monitor, parameter
  controls, protocol panel, and the **SIMULATION / HARDWARE-IN-THE-LOOP** safety banner.
- **Automated tests** (`tests/`) — signal math, scaling, faults, scenario, profile
  validation, and the MVP acceptance test driving a **real in-process Modbus client**.

Device register maps are flagged **`verified: false`** until confirmed against the
device manual (the catalog gives headline specs only — see `docs/BUILD_SPEC.md` §3).

---

## Quick start

### 1. Backend + engine (Python 3.11+)

```bash
pip install -r requirements.txt

# run the automated tests (headless, no hardware needed)
pytest -q

# start the API + engine + Modbus server host
uvicorn backend.main:app --reload --port 8000
```

The backend loads the example project (a 0–10 bar pressure sensor → Z-8AI AI1 →
register 40001) and starts the simulation loop. **External comms are OFF by
default** — enable Modbus TCP explicitly (UI button or `POST /api/protocols/modbus_tcp/enable`).

### 2. Frontend (Node 18+)

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173 (proxies /api and /ws to :8000)
# or: npm run build  -> backend serves the built app at http://localhost:8000/
```

### 3. Connect a REAL external Modbus client

With the server running and Modbus TCP enabled (default port **5020**, so it works
without root):

```python
from pymodbus.client import ModbusTcpClient
c = ModbusTcpClient("127.0.0.1", port=5020)
c.connect()
print(c.read_holding_registers(0, count=1, slave=1).registers[0])  # register 40001
```

Or with `modpoll`:

```bash
modpoll -m tcp -p 5020 -a 1 -r 1 -c 1 -t 4 127.0.0.1
```

Move the pressure slider in the UI (or `POST /api/sensors/sensor_pressure/value`)
and the external client sees the new register value within a tick. Set the sensor
fault to `disconnected` and it reads `0`; set the device fault to `device_offline`
and the client gets a real Modbus error for that unit id.

---

## The acceptance test (spec §9)

`tests/test_mvp_acceptance.py` spins up the real Modbus TCP server and asserts,
with a real in-process Modbus client:

| Step | Input | Result |
|---|---|---|
| 1 | 6.5 bar | 14.40 mA → raw 14400 → register 40001 = **14400** |
| 2 | slider 6.5 → 8.0 bar | client reads **16800** within a tick (16.80 mA) |
| 3 | fault `disconnected` | client reads **0** |
| 4 | recover | client reads **16800** again |

```bash
pytest tests/test_mvp_acceptance.py -q
```

---

## Adding a device = adding JSON (no engine changes)

Drop a new profile in `devices/<manufacturer>/<model>.json`, valid against
`devices/schema/device.schema.json`, and the engine can instantiate it. `Z-8AI`
(analog) and `R-16DI-8DO` (digital) ship as examples of two different archetypes
built from data alone. Keep `verified: false` until a manual confirms the register map.

## Layout

```
core/            protocol-agnostic engine (signal/device/fault/scenario/sim loop)
protocols/       ProtocolAdapter implementations (modbus_tcp/rtu, mqtt, opcua) + factory
devices/         device.schema.json + JSON profiles (Layer 2 accurate maps)
backend/         FastAPI app, runtime wiring, SQLite/JSON project store
frontend/        React + TypeScript (Vite) UI
tests/           pytest suite (engine + real-client Modbus)
docs/            BUILD_SPEC.md, catalog PDF, device_registry.json (415 devices, Layer 1)
```

See **`docs/BUILD_SPEC.md`** for the full specification and
**`docs/ARCHITECTURE.md`** for how the pieces fit together.

## Deploy to the web / feed real signals

- **`docs/DEPLOYMENT.md`** — publish the HMI with Docker + Cloudflare
  (Tunnel → Worker proxy → Pages).
- **`docs/REAL_SIGNALS.md`** — show **real** field signals on the web HMI: an edge
  agent (`examples/edge_agent.py`) reads real hardware and pushes to
  `POST /api/ingest`; the sensor flips to `external` mode and the topology node
  turns green **● REAL Sensor (LIVE)**. The ingested value also drives the Modbus
  register a real PLC reads.
- **`docs/SCADA_ENDPOINTS.md`** — the four SCADA-facing connection ports
  (Ethernet · Modbus TCP, RS485 · Modbus RTU, MQTT, OPC UA) are kept **ready**;
  arm one and point your SCADA at the address the HMI shows. The HMI reports each
  port's state and **how many clients are connected** ("connect the two ports").

## Safety

`SIMULATION` vs `HARDWARE_IN_THE_LOOP` is always explicit and shown in the UI
banner. Every protocol adapter is `enabled=false` by default; talking to real
systems requires a deliberate action. Nothing is sent to real hardware silently.
