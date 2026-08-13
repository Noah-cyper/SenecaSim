# SenecaSim

Realistic industrial hardware & signal simulator for **SENECA** devices. It
replaces physical sensors and SENECA hardware during development, testing,
commissioning and demos, and lets a **real external PLC / HMI / SCADA / cloud**
communicate with it over real protocols (Modbus TCP/RTU, MQTT, OPC UA) — as if
wired to real field hardware.

```
Virtual sensor → Virtual SENECA device → Modbus/MQTT/OPC UA → REAL PLC → REAL HMI → REAL cloud
```

## Repository status

This repo currently contains the **specification and source data** for the
build. Application code is **not yet implemented** — building it is the task.

| Path | What it is |
|---|---|
| **`docs/BUILD_SPEC.md`** | **Start here.** Complete, self-contained build spec & handoff brief. |
| `docs/cg_2410_en_ps.pdf` | SENECA General Catalog (272 pages) — authoritative product list. |
| `docs/device_registry.json` | 415 devices auto-extracted from the catalog (Layer 1 registry). |
| `scripts/extract_catalog.py` | Reproducible catalog → registry extractor (`pip install pymupdf`). |

## How to pick this up

1. Read **`docs/BUILD_SPEC.md`** end to end — it defines the architecture,
   device-profile schema, engine specs, protocols, MVP and acceptance test.
2. Build the **MVP first** (spec §9): one 4-20mA pressure sensor + a virtual
   **Z-8AI** + a real **Modbus TCP server**, and prove the acceptance test with a
   real external Modbus client.
3. Expand by adding **JSON device profiles** — never by editing the engine.

## Key rules

- Real engine and real interfaces — no fake values or UI-only comms.
- Devices are **JSON profiles**, not hard-coded logic. The core is
  manufacturer-independent.
- **VIRTUAL vs REAL is always explicit.** External communication is off by
  default and must be deliberately enabled (`SIMULATION` vs
  `HARDWARE_IN_THE_LOOP`).
- The general catalog gives headline specs only; per-device Modbus register maps
  come from device manuals. Anything unconfirmed stays `verified: false`.
