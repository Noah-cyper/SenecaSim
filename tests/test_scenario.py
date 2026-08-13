"""Scenario engine (spec section 11): 0 -> 5 -> 10 bar."""
import pytest

from core.device_engine import build_channel_config, compute_sample
from core.device_engine.profiles import find_profile
from core.models import Range, Scenario, ScenarioStep
from core.scenario_engine import ScenarioRunner


def _cfg():
    prof = find_profile("Z-8AI")
    ai1 = next(c for c in prof["channels"] if c["id"] == "AI1")
    cfg = build_channel_config(ai1)
    cfg.eng_range = Range(min=0, max=10, unit="bar")
    return cfg


def test_scenario_steps_and_registers():
    sc = Scenario(id="sc", sensor_id="s", steps=[
        ScenarioStep(value=0.0, duration_s=2.0),
        ScenarioStep(value=5.0, duration_s=2.0),
        ScenarioStep(value=10.0, duration_s=2.0),
    ])
    runner = ScenarioRunner(sc)
    cfg = _cfg()

    # step 1: 0 bar -> 4 mA -> raw 4000
    assert runner.value_at(0.5) == 0.0
    assert compute_sample(cfg, runner.value_at(0.5)).raw_value == 4000
    # step 2: 5 bar -> 12 mA -> raw 12000
    assert runner.value_at(3.0) == 5.0
    assert compute_sample(cfg, runner.value_at(3.0)).raw_value == 12000
    # step 3: 10 bar -> 20 mA -> raw 20000
    assert runner.value_at(5.0) == 10.0
    assert compute_sample(cfg, runner.value_at(5.0)).raw_value == 20000
    # after end holds last value
    assert runner.value_at(99.0) == 10.0
    assert runner.is_done(99.0)


def test_scenario_loops():
    sc = Scenario(id="sc", sensor_id="s", loop=True, steps=[
        ScenarioStep(value=1.0, duration_s=1.0),
        ScenarioStep(value=2.0, duration_s=1.0),
    ])
    runner = ScenarioRunner(sc)
    assert runner.value_at(0.5) == 1.0
    assert runner.value_at(1.5) == 2.0
    assert runner.value_at(2.5) == 1.0   # wrapped
    assert not runner.is_done(99.0)
