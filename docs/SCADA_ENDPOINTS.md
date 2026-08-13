# SCADA connection endpoints — "connect the two ports"

SenecaSim keeps four connection endpoints **ready** at all times. Integrating a
SCADA is: **arm the endpoint** (one click in the HMI, or one API call) and point
the SCADA at the address the HMI shows. Nothing else to configure.

Endpoints are **off by default** and armed explicitly (spec safety rule:
external comms never open silently). "Ready" = defined, listening on one click.

| Endpoint (HMI) | Transport | SenecaSim role | Default address |
|---|---|---|---|
| Ethernet · Modbus TCP | Ethernet | **Slave/server** — SCADA connects as master | `0.0.0.0:5020`, unit id 1 |
| RS485 · Modbus RTU | RS485 serial | **Slave** on a COM port | `/dev/ttyUSB0 @ 19200 8E1`, unit id 1 |
| Ethernet · MQTT | Ethernet | **Publisher** to a broker | `localhost:1883`, topic `senecasim/{device}/{channel}` |
| Ethernet · OPC UA | Ethernet | **Server** endpoint | `opc.tcp://0.0.0.0:4840/senecasim/` |

The HMI shows each endpoint's **state** (`● LISTENING` / `○ READY (off)`) and,
for the server endpoints, **how many clients are connected** — so you can see the
moment a SCADA "plugs in".

## Arm an endpoint

- **HMI:** Connection Endpoints panel → **Arm / Connect**.
- **API:** `POST /api/protocols/{kind}/enable` (kinds: `modbus_tcp`, `modbus_rtu`,
  `mqtt`, `opcua`). Disarm with `.../disable`. `GET /api/protocols` lists state,
  address and live client count.

## Ethernet — Modbus TCP (most common)

SenecaSim is the slave/server. In the SCADA/PLC, add a **Modbus TCP master**:

```
IP    = <host running SenecaSim>       (LAN, or the Cloudflare Tunnel TCP route)
Port  = 5020
Unit / Slave id = 1
Register = 40001 (holding)  ->  the live value
```

Verify from any machine:

```bash
modpoll -m tcp -p 5020 -a 1 -r 1 -c 1 -t 4 <host>
```

Change the bind port in the project's `modbus_tcp` config (default 5020 works
without root; use 502 if your SCADA insists and you can run privileged).

## RS485 — Modbus RTU (two serial ports together)

SenecaSim binds a serial port and answers as a Modbus RTU slave. "Connect the
two ports" = wire SenecaSim's serial line to the SCADA's RS485 master.

- **Real hardware:** two USB-RS485 adapters, A–A / B–B (and GND). Set
  SenecaSim's `modbus_rtu.port` to its adapter (e.g. `/dev/ttyUSB0`), matching
  **baud / parity / stop bits / slave id** with the SCADA.
- **Test on one machine (virtual pair)** with `socat` — this literally connects
  two serial ports back-to-back:

  ```bash
  socat -d -d pty,raw,echo=0,link=/dev/ttyV0 pty,raw,echo=0,link=/dev/ttyV1
  # SenecaSim modbus_rtu.port = /dev/ttyV0   (arm it)
  # SCADA / test master        = /dev/ttyV1
  ```

If the port can't be opened the endpoint reports the error and stays down —
the rest of SenecaSim keeps running.

## Ethernet — MQTT

SenecaSim publishes each channel as JSON to your broker. In the SCADA/cloud,
subscribe to the topic. Payload template is configurable per project
(`mqtt.payload_template`); default fields: device, channel, value, unit, signal,
status.

## Ethernet — OPC UA

SenecaSim exposes an OPC UA server; point a SCADA OPC UA client at the endpoint
URL. Each device is an Object, each channel a Variable (see the node mapping in
`protocols/opcua/server.py`). Full server needs `asyncua` installed; without it
the endpoint runs in scaffold mode (inspectable node map, no live socket).

## Over the internet

The Ethernet endpoints reach a remote SCADA through the same Cloudflare setup as
the HMI. Modbus TCP / OPC UA are raw TCP, so use a **Cloudflare Tunnel TCP route**
+ `cloudflared access tcp` on the SCADA side (or Spectrum), per
`docs/DEPLOYMENT.md`. MQTT just needs the broker reachable by both sides. For
LAN-local SCADA, connect directly to the host — no Cloudflare needed.
