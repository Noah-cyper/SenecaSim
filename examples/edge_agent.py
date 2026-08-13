#!/usr/bin/env python3
"""SenecaSim edge agent — push REAL field signals to the web HMI.

Runs next to your hardware (or anywhere that can read it), reads a real value,
and POSTs it to the SenecaSim ingest API. Point --url at your Cloudflare link and
the value appears on the web HMI within a tick.

    Real sensor/PLC ──► edge_agent.py ──► POST {url}/api/ingest ──► HMI

Sources:
  --source demo    : synthetic value (test the whole path without hardware)
  --source modbus  : read a real Modbus/TCP device (needs pymodbus)

Examples
--------
# 1) Prove the path end-to-end against your public HMI link:
python examples/edge_agent.py \
    --url https://senecasim.example.com \
    --token "$SENECASIM_INGEST_TOKEN" \
    --sensor sensor_pressure --source demo

# 2) Read a real Modbus device holding register and map it to engineering units:
python examples/edge_agent.py \
    --url https://senecasim.example.com --token "$SENECASIM_INGEST_TOKEN" \
    --sensor sensor_pressure --source modbus \
    --modbus-host 192.168.1.50 --modbus-port 502 --slave 1 \
    --register 40001 --raw-min 0 --raw-max 65535 --eng-min 0 --eng-max 10
"""
from __future__ import annotations

import argparse
import json
import math
import time
import urllib.request


def post_ingest(url: str, token: str | None, sensor_id: str, value: float) -> None:
    body = json.dumps({"readings": [{"sensor_id": sensor_id, "value": value}]}).encode()
    req = urllib.request.Request(f"{url.rstrip('/')}/api/ingest", data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Ingest-Token", token)
    with urllib.request.urlopen(req, timeout=10) as resp:
        json.load(resp)  # raises on non-2xx


def read_demo(t: float, eng_min: float, eng_max: float) -> float:
    """Synthetic slow sine so you can watch the HMI move without hardware."""
    return eng_min + (eng_max - eng_min) / 2 * (1 + math.sin(t / 5.0))


def read_modbus(args) -> float:
    """Read a real Modbus holding register and scale raw -> engineering."""
    from pymodbus.client import ModbusTcpClient

    base = 40001 if 40000 <= args.register < 50000 else 30001
    offset = args.register - base
    client = ModbusTcpClient(args.modbus_host, port=args.modbus_port)
    if not client.connect():
        raise ConnectionError(f"cannot connect to {args.modbus_host}:{args.modbus_port}")
    try:
        rr = (client.read_input_registers(offset, count=1, slave=args.slave)
              if base == 30001 else
              client.read_holding_registers(offset, count=1, slave=args.slave))
        if rr.isError():
            raise IOError(f"modbus error: {rr}")
        raw = rr.registers[0]
    finally:
        client.close()
    span = (args.raw_max - args.raw_min) or 1
    pct = (raw - args.raw_min) / span
    return args.eng_min + pct * (args.eng_max - args.eng_min)


def main() -> None:
    p = argparse.ArgumentParser(description="Push real signals to the SenecaSim HMI")
    p.add_argument("--url", required=True, help="HMI base URL (your Cloudflare link)")
    p.add_argument("--token", default=None, help="X-Ingest-Token (if the backend requires one)")
    p.add_argument("--sensor", required=True, help="target sensor id (e.g. sensor_pressure)")
    p.add_argument("--interval", type=float, default=1.0, help="seconds between readings")
    p.add_argument("--source", choices=["demo", "modbus"], default="demo")
    # engineering range (both sources)
    p.add_argument("--eng-min", type=float, default=0.0)
    p.add_argument("--eng-max", type=float, default=10.0)
    # modbus source options
    p.add_argument("--modbus-host", default="127.0.0.1")
    p.add_argument("--modbus-port", type=int, default=502)
    p.add_argument("--slave", type=int, default=1)
    p.add_argument("--register", type=int, default=40001)
    p.add_argument("--raw-min", type=float, default=0.0)
    p.add_argument("--raw-max", type=float, default=65535.0)
    args = p.parse_args()

    print(f"edge agent: {args.source} -> {args.url} sensor={args.sensor} every {args.interval}s")
    t0 = time.time()
    while True:
        try:
            value = (read_demo(time.time() - t0, args.eng_min, args.eng_max)
                     if args.source == "demo" else read_modbus(args))
            post_ingest(args.url, args.token, args.sensor, value)
            print(f"  pushed {args.sensor} = {value:.3f}")
        except Exception as exc:  # keep the agent alive across transient errors
            print(f"  ! {type(exc).__name__}: {exc}")
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
