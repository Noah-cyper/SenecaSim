"""Device engine, fault engine, and profile-driven behaviour (spec section 11)."""
import pytest

from core.device_engine import build_channel_config, compute_sample, load_all_profiles, validate_profile
from core.device_engine.profiles import find_profile
from core.models import ChannelStatus, FaultState, Range


def _z8ai_ai1_cfg():
    prof = find_profile("Z-8AI")
    ai1 = next(c for c in prof["channels"] if c["id"] == "AI1")
    cfg = build_channel_config(ai1)
    cfg.eng_range = Range(min=0, max=10, unit="bar")
    return cfg


def test_compute_sample_pressure():
    cfg = _z8ai_ai1_cfg()
    s = compute_sample(cfg, 6.5)
    assert s.physical_value == pytest.approx(14.40)
    assert s.raw_value == 14400
    assert s.status == ChannelStatus.NORMAL
    assert s.register == 40001


def test_fault_disconnected_zeroes_signal():
    cfg = _z8ai_ai1_cfg()
    s = compute_sample(cfg, 6.5, FaultState.DISCONNECTED)
    assert s.physical_value == 0.0
    assert s.raw_value == 0
    assert s.status == ChannelStatus.FAULT
    assert s.responsive is True


def test_fault_over_range_saturates():
    cfg = _z8ai_ai1_cfg()
    s = compute_sample(cfg, 6.5, FaultState.OVER_RANGE)
    assert s.physical_value > 20.0
    assert s.status == ChannelStatus.FAULT


def test_fault_offline_makes_unresponsive():
    cfg = _z8ai_ai1_cfg()
    s = compute_sample(cfg, 6.5, FaultState.DEVICE_OFFLINE)
    assert s.responsive is False
    assert s.status == ChannelStatus.FAULT


def test_all_profiles_validate():
    profiles = load_all_profiles()
    assert "SENECA/Z-8AI" in profiles
    assert "SENECA/R-16DI-8DO" in profiles
    for prof in profiles.values():
        validate_profile(prof)          # raises on failure
        assert prof.get("verified") is False   # nothing fabricated as verified


def test_digital_device_is_json_only():
    """A different archetype works with zero engine changes."""
    prof = find_profile("R-16DI-8DO")
    di1 = next(c for c in prof["channels"] if c["id"] == "DI1")
    cfg = build_channel_config(di1)
    on = compute_sample(cfg, 1.0)
    off = compute_sample(cfg, 0.0)
    assert on.raw_value == 1
    assert off.raw_value == 0
