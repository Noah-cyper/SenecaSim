"""Signal modes: how a sensor's engineering value evolves over time.

Each mode is a pure function of (sensor, elapsed_time) -> engineering value.
The simulation loop calls update_sensor_value() once per tick before the
device/protocol stages, so a slider move or a ramp appears at the real PLC on
the next tick.
"""
from __future__ import annotations

import math
import random

from core.models import Sensor, SignalMode


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def update_sensor_value(sensor: Sensor, elapsed_s: float) -> float:
    """Return the sensor's engineering value for the given elapsed time.

    manual/slider  -> sensor.value is authoritative (set by API/UI).
    ramp           -> start..end over duration_s, then hold at end.
    sine           -> min + (max-min)/2 * (1 + sin(2*pi*t/period)).
    random         -> base + uniform(-variation, +variation), clamped.
    scenario       -> handled by the scenario engine (returns current value).
    """
    p = sensor.mode_params or {}
    lo, hi = sensor.eng_min, sensor.eng_max

    # MANUAL/SLIDER: UI-authoritative. SCENARIO: set by the scenario runner.
    # EXTERNAL: set by real field data pushed via /api/ingest. In all these the
    # current sensor.value is authoritative and simply held between updates.
    if sensor.mode in (SignalMode.MANUAL, SignalMode.SLIDER,
                       SignalMode.SCENARIO, SignalMode.EXTERNAL):
        return _clamp(sensor.value, min(lo, hi), max(lo, hi))

    if sensor.mode == SignalMode.RAMP:
        start = float(p.get("start", lo))
        end = float(p.get("end", hi))
        duration = float(p.get("duration_s", 10.0)) or 1e-9
        frac = _clamp(elapsed_s / duration, 0.0, 1.0)
        return start + frac * (end - start)

    if sensor.mode == SignalMode.SINE:
        vmin = float(p.get("min", lo))
        vmax = float(p.get("max", hi))
        period = float(p.get("period_s", 10.0)) or 1e-9
        return vmin + (vmax - vmin) / 2.0 * (1.0 + math.sin(2.0 * math.pi * elapsed_s / period))

    if sensor.mode == SignalMode.RANDOM:
        base = float(p.get("base", (lo + hi) / 2.0))
        variation = float(p.get("variation", (hi - lo) * 0.05))
        return _clamp(base + random.uniform(-variation, variation), min(lo, hi), max(lo, hi))

    return sensor.value
