# SenecaSim — Build Specification & Handoff Brief

> **Purpose of this document.** This is a complete, self-contained specification
> for building **SenecaSim**, a realistic industrial hardware & signal simulator
> for SENECA devices. It is written so that another developer (or another AI
> coding agent) can pick it up with **zero prior context** and build the system.
> Read it top to bottom before writing code.
>
> **Status of the repo today:** contains only this spec, the SENECA catalog
> (`docs/cg_2410_en_ps.pdf`), the auto-extracted device registry
> (`docs/device_registry.json`), and the extractor (`scripts/extract_catalog.py`).
> No application code exists yet — building it is the task.

---

## 0. TL;DR — what to build

A local engineering application that **replaces physical sensors and SENECA
devices** during development, testing, commissioning and demos. It is **not** a
diagram or a fake signal generator: it is a **virtual industrial device** that a
**real external PLC / HMI / SCADA / cloud** can talk to over real protocols.

```
Virtual sensor → Virtual SENECA device → Modbus/MQTT/OPC UA → REAL PLC → REAL HMI → REAL cloud
```

**The single most important acceptance test:**

> A real external Modbus client connects to the simulator's Modbus TCP server
> and reads changing values produced by the virtual sensor/device, exactly as if
> it were wired to real field hardware. Set `6.5 bar` → simulator computes
> `14.40 mA` → `Z-8AI AI1 = 14.40 mA` → register `40001 = 14400` → the external
> client reads it. Move the slider `6.5 → 8.0 bar` → the client sees the new
> value immediately.

Build the **MVP first** (section 9), prove that test passes with a real client,
then expand.

---

## 1. Non-negotiable engineering principles

These are hard requirements. Violating them fails the project.

1. **Real simulation engine, real interfaces.** If Modbus TCP is enabled, a real
   external Modbus client must connect and read. If MQTT is enabled, a real
   broker/subscriber must receive messages. No fake values, no UI-only comms.
2. **Profile-driven, never hard-coded devices.** Device behaviour comes from
   **JSON device profiles**, not from `if model == "Z-8AI"` branches. Adding a
   new device = adding a profile, **never** editing the engine.
3. **Protocol abstraction.** Device logic must not depend on a protocol. All
   protocols implement a common `ProtocolAdapter` interface. The same virtual
   device can be exposed over Modbus TCP, Modbus RTU, MQTT, OPC UA.
4. **Manufacturer-independent core.** The engine must not assume "SENECA". SENECA
   is just the first profile set. The schema must allow any manufacturer.
5. **Safety: VIRTUAL vs REAL is always explicit.** Two modes — `SIMULATION` and
   `HARDWARE_IN_THE_LOOP`. Never send signals to real systems silently. External
   communication is **off by default** and must be explicitly enabled by the user.
6. **Do not fabricate device specifications.** The general catalog gives headline
   specs only (see section 3). Any spec not confirmed from a device manual must
   be flagged `verified: false`. Never invent a register map and present it as
   real.

---

## 2. Source material

- **`docs/cg_2410_en_ps.pdf`** — SENECA General Catalog "Automation Interfaces"
  (272 pages). The authoritative product list. Egress to `seneca.it` is blocked
  in the build environment, so this in-repo copy is the source of truth.
- **`docs/device_registry.json`** — auto-extracted registry of **415 devices**
  (accessories removed), each with model, description, catalog page, inferred
  archetype, inferred protocols, and `verified: false`.
- **`scripts/extract_catalog.py`** — reproducible extractor (needs `pymupdf`).
  Re-run it if the catalog is updated.

## 3. The two-layer device strategy (read this carefully)

The catalog provides the **product range and headline specs** (channel counts,
signal types, protocols, supply voltage). It does **NOT** contain per-device
**Modbus register maps** — those live in each device's user manual. Therefore
"support all devices" is delivered in two layers:

- **Layer 1 — ALL devices, from the catalog (automatic).** Every one of the 415
  devices is present in the registry and loadable into the generic engine at the
  catalog level (archetype, channels, signal types, protocols). Values are
  simulated for real; register maps use archetype defaults and are flagged
  `verified: false`.
- **Layer 2 — accurate register maps, from manuals (prioritised).** For each
  device the user actually needs, fill the exact register map, scaling and
  parameters from that device's manual and set `verified: true`. Start with the
  MVP device (Z-8AI). Devices without a manual stay at Layer 1.

This satisfies "all devices" honestly and matches principle #2/#6: the engine is
written once; accuracy is added per profile without touching the engine.

### Device families present in the catalog (from the registry)

| Archetype (engine behaviour) | Count | Representative real models |
|---|---:|---|
| `energy_meter` | 73 | S203, S204, S500, S604, R203-2, S311A totalizers |
| `converter` (isolator / signal conditioner) | 71 | K109PT, K109TC, K109UI, Z109REG2, T121, K111 |
| `current_transducer` | 37 | T201, T201DC, T201DCH, Rogowski RC150/RC190 |
| `rtu_cpu` | 35 | Z-TWS4-RT, Z-TWS11, S6001-RTU, RTU-LP, RTURADIO-169 |
| `temperature` (RTD/TC) | 35 | Z-4TC, K109PT/PT1000, R-4RTD-8DIDO |
| `panel_instrument` | 31 | S311, S711, TPM203, S20N1 batch controllers |
| `digital_io` | 21 | R-16DI-8DO, R-32DIDO, ZC-24DI, ZC-24DO, Z-8R-10A |
| `gateway` (bridge / pass-through) | 21 | Z-KEY-2ETH, Z-PASS2, R-KEY-LT, R-KEY-MBUS, R-PASS |
| `datalogger_iiot` | 17 | Z-LOGGER3, Z-GPRS3, MyALARM2/3, B-ALARM |
| `analog_io` | 15 | **Z-8AI**, Z-4AI, R-8AI-8DIDO, R-4AO-8DIDO, ZE-4DI-2AI-2DO |
| `radiomodem` | 5 | RM169, RTURADIO-169 |
| `unclassified` | 54 | need manual review / better keywords |

Protocols seen across the catalog (justifies the adapter abstraction):
**Modbus RTU, Modbus TCP, Profinet IO, Ethernet/IP, OPC UA, IEC 61850, M-BUS, MQTT.**

---

## 4. Architecture

Three layers. Keep them strictly separated.

```
┌───────────────────────────────────────────────────────────────┐
│  UI  (React + TypeScript)                                     │
│  Devices │ System Topology │ Parameters │ Signal Monitor      │
│  Banner: [SIMULATION] / [HARDWARE-IN-THE-LOOP]   RUN ▷  STOP ◼ │
└───────────────┬───────────────────────────────────────────────┘
                │  REST (config/control)  +  WebSocket (live values)
┌───────────────▼───────────────────────────────────────────────┐
│  BACKEND  (Python + FastAPI)                                  │
│  ┌────────────────── SIMULATION ENGINE ────────────────────┐  │
│  │  Signal Engine │ Device Engine │ Fault │ Scenario        │  │
│  │              Simulation loop (fixed tick ~20 ms)         │  │
│  └───────────────────────┬─────────────────────────────────┘  │
│                          │  Protocol Engine                    │
│  ┌───────────────────────▼─────────────────────────────────┐  │
│  │  ProtocolAdapter: ModbusTCP │ ModbusRTU │ MQTT │ OPCUA   │  │
│  └─────────────────────────────────────────────────────────┘  │
│  Persistence: SQLite  +  project files (project.json + parts) │
└───────────────┬───────────────────────────────────────────────┘
                ▼   (only when the user explicitly enables external comms)
        ═══ REAL: PLC · HMI/SCADA · MQTT broker · Cloud ═══
```

### Repository layout to create

```
SenecaSim/
├── backend/
│   ├── main.py                 # FastAPI app: REST + WebSocket + lifecycle
│   └── api/                    # routers: project, devices, signals, protocol, monitor
├── core/
│   ├── models.py               # shared dataclasses / pydantic models
│   ├── signal_engine/          # signal types, transfer functions, modes
│   ├── device_engine/          # DeviceInstance, Channel, raw/status computation
│   ├── protocol_engine/        # ProtocolAdapter base + registry + manager
│   ├── fault_engine/           # fault definitions + injection
│   ├── scenario_engine/        # timed step sequences
│   └── sim_loop.py             # the real-time tick loop
├── protocols/
│   ├── modbus_tcp/             # real Modbus TCP server (pymodbus)
│   ├── modbus_rtu/             # Modbus RTU server (pymodbus + pyserial)
│   ├── mqtt/                   # MQTT publisher (paho-mqtt)
│   └── opcua/                  # OPC UA server (asyncua)  [architecture in MVP, impl later]
├── devices/
│   ├── schema/device.schema.json     # JSON Schema for a device profile (validated)
│   └── seneca/                        # z-8ai.json, r-16di-8do.json, ...
├── projects/                   # saved projects + one example project
├── frontend/                   # React + TS app
├── tests/                      # pytest: signal, scaling, fault, modbus, scenario
├── docs/                       # this spec, catalog, registry, architecture doc
└── README.md
```

---

## 5. Core data model

Define these (pydantic v2 recommended). Names/fields are the contract; keep them.

- **Project**: `id, name, mode ("SIMULATION"|"HARDWARE_IN_THE_LOOP"), devices[],
  sensors[], connections[], protocols[], scenarios[], network`.
- **Sensor** (virtual field source): `id, name, quantity ("pressure"...),
  eng_unit ("bar"), eng_min, eng_max, signal_type ("4-20mA"), mode (SignalMode),
  mode_params, fault (FaultState)`.
- **DeviceProfile** (loaded from JSON, see section 6). Immutable template.
- **DeviceInstance**: a profile + user config: `id, profile_ref, name,
  comm_config (slave_id, baud...), channels[] (ChannelConfig)`.
- **ChannelConfig**: `channel_id ("AI1"), signal_type, input_range{min,max,unit},
  eng_range{min,max,unit}, scaling ("linear"), raw_scaling, register_map,
  filter, alarm{lo,hi,...}, source (which Sensor drives it)`.
- **Connection**: `sensor_id → device_id.channel_id`.
- **ProtocolConfig**: discriminated union — ModbusTcpConfig, ModbusRtuConfig,
  MqttConfig, OpcUaConfig. Includes `enabled: bool` (default **false**).
- **Sample** (runtime, per channel, per tick): `eng_value, physical_value,
  raw_value, register, status ("NORMAL"|"ALARM"|"FAULT"), fault, timestamp`.

---

## 6. Device Profile schema (the heart of "no hard-coding")

A profile is data. The engine reads it to build a working device. Validate every
profile against `devices/schema/device.schema.json`. Skeleton:

```jsonc
{
  "schema_version": "1.0",
  "manufacturer": "SENECA",
  "model": "Z-8AI",
  "category": "analog_io",          // = engine archetype (section 3 table)
  "verified": false,                 // true only when confirmed against the manual
  "catalog_page": "38",
  "power": { "supply_vdc": [10, 40], "supply_vac": [19, 28], "note": "unverified" },
  "communication": ["RS485"],
  "protocols": ["modbus_rtu", "modbus_tcp"],
  "params": [                        // configurable comm/device params + valid ranges
    { "key": "slave_id", "type": "int", "min": 1, "max": 247, "default": 1 },
    { "key": "baud", "type": "enum", "values": [9600,19200,38400,115200], "default": 19200 },
    { "key": "parity", "type": "enum", "values": ["none","even","odd"], "default": "even" },
    { "key": "stop_bits", "type": "enum", "values": [1,2], "default": 1 }
  ],
  "channels": [
    {
      "id": "AI1",
      "type": "analog_input",
      "signal_types": ["4-20mA", "0-20mA", "0-10V"],
      "default_signal_type": "4-20mA",
      "input_range": { "min": 4, "max": 20, "unit": "mA" },
      "raw": { "min": 0, "max": 65535, "map": "linear_from_input" }, // physical→raw
      "engineering_default": { "min": 0, "max": 10, "unit": "bar" }, // per-project override
      "scaling": "linear",
      "modbus": { "register": 40001, "table": "holding", "words": 1, "encoding": "uint16" }
    }
    // AI2..AI8 (same shape; registers 40002..40008)
  ],
  "fault_states": ["normal","disconnected","zero","under_range","over_range","short","offline"]
}
```

> **MVP note on raw encoding.** The task's own worked example uses
> `raw = mA × 1000` (14.40 mA → `14400`). Use that as the Z-8AI MVP convention,
> flagged `verified: false`, and expose it as a profile field so the real manual
> value can replace it later without code changes.

---

## 7. Engine specifications

### 7.1 Signal Engine

A reusable module. Input: an engineering value + a signal-type definition.
Output: the physical signal, plus the inverse (physical → engineering).

**Signal types to implement first** (extensible registry, add types without
rewriting): `4-20mA`, `0-20mA`, `0-10V`, `0-5V`, `±10V`; temperature `PT100`,
`PT1000`, thermocouple (type as param); digital `DI/DO/relay` (ON/OFF); pulse
`frequency/counter`.

**Transfer function (linear analog).** For range `[s_lo, s_hi]` mapped to
engineering `[e_lo, e_hi]`:

```
percent   = (eng - e_lo) / (e_hi - e_lo)
physical  = s_lo + percent * (s_hi - s_lo)
eng       = e_lo + (physical - s_lo)/(s_hi - s_lo) * (e_hi - e_lo)   # inverse
```

Worked examples the tests must assert:

```
4-20mA, 0-10 bar:
  4 mA  → 0 bar     ( 0%)
  12 mA → 5 bar     (50%)
  20 mA → 10 bar    (100%)
  6.5 bar → 14.40 mA           # 4 + 0.65*16
  8.0 bar → 16.80 mA
```

**Signal modes** (each sensor has one active mode; the loop updates the value):
- `manual` — value set directly.
- `slider` — like manual but continuously updated from the UI in real time.
- `ramp` — linear from `start` to `end` over `duration_s`.
- `sine` — `min + (max-min)/2 * (1 + sin(2π t / period_s))`.
- `random` — `base + uniform(-variation, +variation)`, clamped.
- `scenario` — ordered steps `[{value, duration_s}, ...]`, optional hold/loop.

Temperature: implement PT100/PT1000 as resistance↔temperature (Callendar–Van
Dusen or a documented linear approximation, clearly noted). Thermocouple: leave a
typed hook + linear approximation flagged for later accuracy.

### 7.2 Device Engine

- Build a `DeviceInstance` from a `DeviceProfile` + user config. No per-model code.
- Each tick, for each channel: take the driving sensor's physical value → compute
  `raw` (physical→raw map from profile) → apply scaling → produce a `Sample`
  with `eng_value, physical_value, raw_value, register, status, fault`.
- Status: `NORMAL`, `ALARM` (channel alarm thresholds), `FAULT` (fault active).

### 7.3 Protocol Engine

- `ProtocolAdapter` abstract base:
  ```
  class ProtocolAdapter(ABC):
      def start(self): ...
      def stop(self): ...
      def is_running(self) -> bool: ...
      def update(self, device_id, channel_id, sample): ...   # push new value
      def status(self) -> AdapterStatus: ...                 # connected clients etc.
  ```
- **Modbus register map is configurable per channel** (from the profile), never a
  fixed layout. Support holding/input registers; word count and encoding
  (uint16/int16/uint32/float32) from the profile.
- A `ProtocolManager` owns enabled adapters and fans out `update()` each tick.

### 7.4 Fault Engine

Fault states (at least): `normal, disconnected, zero (0 mA), under_range,
over_range, short_circuit, comm_timeout, comm_loss, modbus_error,
invalid_register, device_offline, power_failure`.

Injection happens **in the signal chain**, so the PLC receives the fault through
the real protocol. Examples:
- `disconnected`/`zero` → physical signal forced to 0 mA → raw/register follow.
- `over_range`/`under_range` → clamp beyond the input range.
- `device_offline`/`comm_loss` → adapter stops responding for that device (real
  Modbus timeout at the client).

### 7.5 Scenario Engine

Runs a `scenario` sequence and drives a sensor's value over time. Test:
`0 → 5 → 10 bar` produces the corresponding physical/register values at each step.

### 7.6 Simulation loop

Fixed tick (~20 ms). Order each tick:
`1) signal mode update → 2) fault override → 3) device raw+status → 4) protocol
update → 5) push snapshot to UI via WebSocket`. This is what makes a slider move
appear instantly at the real PLC.

---

## 8. External interfaces — concrete requirements

- **Modbus TCP server (MVP, must be real).** `pymodbus` async server. Config:
  bind IP, port (default 502; allow 5020 for non-root). External clients
  (pymodbus client, modpoll, QModMaster, a real PLC) must read/write. Register
  map from profiles.
- **Modbus RTU.** `pymodbus` RTU over `pyserial`. Config: COM port, slave id,
  baud, parity, data bits, stop bits. Works with real or virtual COM (socat /
  com0com) when available; degrade gracefully when no port exists.
- **MQTT.** `paho-mqtt` publisher. Config: host, port, username, password, TLS,
  topic, **configurable JSON payload template**. Example payload:
  `{"device":"Z-8AI","channel":"AI1","value":6.5,"unit":"bar","signal":14.4,"status":"normal"}`.
- **OPC UA.** `asyncua`. Provide the adapter class + node mapping design in MVP;
  full implementation can follow.

**Safety:** every adapter is `enabled=false` by default. Enabling requires an
explicit user action in the UI, and the app must be in `HARDWARE_IN_THE_LOOP`
mode to talk to real systems. Show connection status (PLC / Modbus / MQTT).

---

## 9. MVP definition (build this first)

Scope:
- 1 virtual 4-20mA pressure sensor, engineering `0-10 bar`.
- 1 virtual SENECA **Z-8AI** (`devices/seneca/z-8ai.json`), 8 AI channels.
- Sensor → `AI1`; `AI1 → register 40001`.
- **Real Modbus TCP server** with a real external client connection.
- Signal modes: manual, slider, ramp. Fault: at least `disconnected`.
- Register monitor + live Signal Monitor.

**Acceptance criteria (must all pass):**
1. Set pressure `6.5 bar` → simulator shows `14.40 mA`, `AI1 = 14.40 mA`,
   `raw = 14400`, `register 40001 = 14400`.
2. A real external Modbus client (e.g. `pymodbus` client or `modpoll`) connects
   and reads `40001` = the value above.
3. Move the slider `6.5 → 8.0 bar` → the external client reads the updated value
   within one or two ticks (`16.80 mA` → raw `16800`).
4. Trigger `disconnected` → external client reads the fault value (`0 mA` → raw 0).

Ship the MVP with an automated test that spins up the server and asserts 1–4
using a real in-process Modbus client.

---

## 10. Build phases (ordered)

```
Phase 0  Repo skeleton, core models, device profile schema, wire up registry.
Phase 1  Signal Engine (analog + modes) + Device Engine + sim loop. Unit tests.
Phase 2  Z-8AI profile + Modbus TCP server. Prove MVP acceptance (section 9).  ★
Phase 3  Fault Engine + Scenario Engine. Tests (fault values, 0→5→10 bar).
Phase 4  React+TS UI: Devices / Topology / Parameters / Signal Monitor + banner.
Phase 5  Modbus RTU + MQTT (configurable payload). OPC UA adapter scaffold.
Phase 6  Roll out more device profiles by family (Layer 2), prioritised by need:
         digital_io → temperature → energy_meter → gateway → ...
Phase 7  Project save/load/import/export; example project; docs; setup guide.
```

Do not build everything at once. Phase 2 (real MVP) is the gate.

---

## 11. Testing requirements (automated, pytest)

- **Signal calc:** `4mA→0%`, `12mA→50%`, `20mA→100%`.
- **Engineering scaling:** `4mA→0 bar`, `12mA→5 bar`, `20mA→10 bar`,
  `6.5 bar→14.40 mA`.
- **Faults:** disconnected→0 mA, over-range, comm timeout behaviour.
- **Modbus:** read register, write register (where supported), multiple channels,
  multiple devices — using a real client against the running server.
- **Scenario:** `0 → 5 → 10 bar` yields the correct physical/register values.
- **Profile validation:** every JSON profile validates against the schema.

CI-friendly: tests must run headless without external hardware (use in-process
Modbus client and, for RTU, a virtual serial pair or skip if unavailable).

---

## 12. Technology

- **Backend/engine:** Python 3.11+, FastAPI, pydantic v2, uvicorn.
- **Industrial libs:** `pymodbus` (TCP/RTU), `pyserial`, `paho-mqtt`, `asyncua`.
- **Persistence:** SQLite (via SQLModel/SQLAlchemy) + JSON project files.
- **Frontend:** React + TypeScript (Vite). WebSocket for live values.
- **Testing:** pytest (+ pytest-asyncio).
- Keep modules decoupled; the engine must be importable and testable without the UI.

---

## 13. Deliverables checklist

- [ ] Working application (backend + frontend) that runs locally.
- [ ] Source code in the module layout of section 4.
- [ ] Architecture documentation (expand `docs/`).
- [ ] Device profile JSON Schema + validated example **Z-8AI** profile.
- [ ] 4-20mA signal engine (with the other analog/temperature/digital/pulse types).
- [ ] Real Modbus TCP server (verified with an external client).
- [ ] Modbus RTU, MQTT (configurable payload), OPC UA scaffold.
- [ ] Fault engine + scenario engine.
- [ ] Project save/load/import/export + one example project.
- [ ] Real-time Signal Monitor + system topology view + safety banner.
- [ ] Automated tests (section 11), green.
- [ ] Setup instructions + README + how to connect a real Modbus client.

---

## 14. Definition of done

1. `README` setup steps produce a running app on a clean machine.
2. MVP acceptance (section 9) passes with a **real external Modbus client**.
3. Adding a new device is done by adding a **JSON profile only** — demonstrated
   by shipping at least one second device profile (e.g. `R-16DI-8DO`) with no
   engine changes.
4. All automated tests pass headless.
5. `SIMULATION` vs `HARDWARE_IN_THE_LOOP` is explicit; external comms are
   off by default and require deliberate enabling.

---

*Reference data: `docs/device_registry.json` (415 devices) and
`docs/cg_2410_en_ps.pdf` (SENECA General Catalog). Specs not confirmed against a
device manual must remain `verified: false`.*
