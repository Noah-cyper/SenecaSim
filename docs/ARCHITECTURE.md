# SenecaSim Architecture

Three strictly separated layers: **UI → Backend → Engine**, with protocols
plugged in behind an abstraction. The engine is importable and testable without
the UI or the web server.

```
┌───────────────────────────────────────────────────────────────┐
│  UI  (React + TypeScript, frontend/)                          │
│  Topology │ Signal Monitor │ Parameters │ Protocol panel      │
│  Banner: [SIMULATION] / [HARDWARE-IN-THE-LOOP]   RUN ▷ STOP ◼ │
└───────────────┬───────────────────────────────────────────────┘
                │  REST (control)  +  WebSocket (live values)
┌───────────────▼───────────────────────────────────────────────┐
│  BACKEND  (FastAPI, backend/)                                 │
│  main.py (REST+WS)  ·  runtime.py (wiring)  ·  store.py (SQLite)│
│  ┌────────────────── SIMULATION ENGINE (core/) ───────────┐   │
│  │ signal_engine │ device_engine │ fault_engine │ scenario │   │
│  │           sim_loop.py  — fixed ~20 ms tick              │   │
│  └───────────────────────┬─────────────────────────────────┘   │
│                          │  ProtocolManager (fan-out)           │
│  ┌───────────────────────▼─────────────────────────────────┐   │
│  │ ProtocolAdapter: modbus_tcp │ modbus_rtu │ mqtt │ opcua  │   │
│  └─────────────────────────────────────────────────────────┘   │
└───────────────┬───────────────────────────────────────────────┘
                ▼  (only when the user explicitly enables a protocol)
        ═══ REAL: PLC · HMI/SCADA · MQTT broker · Cloud ═══
```

## Tick order (the reason a slider move reaches the PLC)

`core/sim_loop.py` runs a fixed tick (~20 ms). Each tick, in order:

1. **Signal-mode update** — each sensor's engineering value is recomputed
   (`manual/slider/ramp/sine/random/scenario`).
2. **Fault override** — device-level fault wins over sensor fault; the fault
   engine decides the physical signal and whether the device still answers the bus.
3. **Device raw + status** — `compute_sample()` maps engineering → physical
   (linear transfer function) → raw integer (profile's `raw` map) → register/status.
4. **Protocol update** — `ProtocolManager.update(sample)` pushes the raw value
   into every running adapter (e.g. writes the Modbus holding register).
5. **Publish snapshot** — the backend broadcasts the tick's samples over WebSocket.

Because the protocol write happens every tick, an external client reads the new
value on its next poll — exactly like real hardware.

## Profile-driven, no hard-coding

A device is **data** (`devices/seneca/*.json`, validated against
`devices/schema/device.schema.json`). `core/device_engine` builds channels and
computes samples from the profile fields — `input_range`, `raw` map, `engineering_default`,
`modbus` register/table/encoding. There is no `if model == …` anywhere. Adding a
device is adding a JSON file; two archetypes ship as proof (`Z-8AI` analog,
`R-16DI-8DO` digital).

Register maps use archetype/MVP defaults flagged `verified: false`. When a device
manual is available, its exact map replaces the defaults in the JSON and the
profile is set `verified: true` — still no engine change.

## Protocol abstraction

`core/protocol_engine/adapter.py` defines `ProtocolAdapter`
(`start/stop/is_running/update/status`). Each protocol implements it:

- **`protocols/modbus_tcp`** — real `pymodbus` async TCP server. Shared datastore
  logic in `protocols/modbus_common.py`. Register offset = `register − table_base`
  (holding `40001`, input `30001`). An unresponsive fault removes the slave from the
  server context, so the client gets a real `NoSuchSlave` error / timeout.
- **`protocols/modbus_rtu`** — same datastore over a serial line (`pyserial`);
  degrades gracefully when no port exists (CI-safe).
- **`protocols/mqtt`** — `paho-mqtt` publisher with a configurable JSON payload
  template; no-ops when no broker is reachable.
- **`protocols/opcua`** — `asyncua` scaffold with a device→object / channel→variable
  node mapping; degrades to an inspectable local map when `asyncua` is absent.

`protocols/factory.py` turns a `ProtocolConfig` into an adapter, keeping `core/`
free of protocol imports. `backend/runtime.py` wires adapters to the engine and
enforces "off by default".

## Safety model

- `Project.mode` is `SIMULATION` or `HARDWARE_IN_THE_LOOP`, shown in the UI banner.
- Every `ProtocolConfig.enabled` defaults to `false`; adapters are created but not
  started. Enabling is an explicit REST/UI action. Nothing reaches real systems silently.

## Persistence

`backend/store.py` keeps projects as JSON blobs in SQLite and mirrors each to a
`projects/*.json` file for export/import/versioning. The engine never depends on it.
