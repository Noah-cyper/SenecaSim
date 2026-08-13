"""Signal calc + engineering scaling (spec section 11)."""
import math

import pytest

from core.signal_engine import eng_to_physical, physical_to_eng, get_signal_type
from core.signal_engine.modes import update_sensor_value
from core.models import Sensor, SignalMode


def _pct(physical, lo=4, hi=20):
    return (physical - lo) / (hi - lo) * 100.0


def test_percent_from_current():
    assert _pct(4) == pytest.approx(0.0)
    assert _pct(12) == pytest.approx(50.0)
    assert _pct(20) == pytest.approx(100.0)


def test_eng_scaling_4_20ma_0_10bar():
    st = get_signal_type("4-20mA")
    # physical -> eng
    assert physical_to_eng(4, 0, 10, st.low, st.high) == pytest.approx(0.0)
    assert physical_to_eng(12, 0, 10, st.low, st.high) == pytest.approx(5.0)
    assert physical_to_eng(20, 0, 10, st.low, st.high) == pytest.approx(10.0)
    # eng -> physical (the acceptance values)
    assert eng_to_physical(6.5, 0, 10, st.low, st.high) == pytest.approx(14.40)
    assert eng_to_physical(8.0, 0, 10, st.low, st.high) == pytest.approx(16.80)


def test_0_10v_and_bipolar():
    st = get_signal_type("0-10V")
    assert eng_to_physical(50, 0, 100, st.low, st.high) == pytest.approx(5.0)
    st2 = get_signal_type("+-10V")
    assert eng_to_physical(0, -100, 100, st2.low, st2.high) == pytest.approx(0.0)
    assert eng_to_physical(100, -100, 100, st2.low, st2.high) == pytest.approx(10.0)


def test_mode_manual_and_ramp():
    s = Sensor(id="s", name="s", eng_min=0, eng_max=10, mode=SignalMode.MANUAL, value=3.3)
    assert update_sensor_value(s, 5.0) == pytest.approx(3.3)

    s.mode = SignalMode.RAMP
    s.mode_params = {"start": 0, "end": 10, "duration_s": 10}
    assert update_sensor_value(s, 0) == pytest.approx(0.0)
    assert update_sensor_value(s, 5) == pytest.approx(5.0)
    assert update_sensor_value(s, 15) == pytest.approx(10.0)  # held at end


def test_mode_sine():
    s = Sensor(id="s", name="s", eng_min=0, eng_max=10, mode=SignalMode.SINE)
    s.mode_params = {"min": 0, "max": 10, "period_s": 8}
    # at t=0 sin=0 -> midpoint 5; at quarter period -> peak 10
    assert update_sensor_value(s, 0) == pytest.approx(5.0)
    assert update_sensor_value(s, 2) == pytest.approx(10.0, abs=1e-6)
