"""Device engine: build channel configs from a profile and compute samples.

No per-model code. Everything is driven by the profile channel definition plus
per-project overrides (engineering range, chosen signal type, source sensor).
"""
from __future__ import annotations

import time
from typing import Any

from core.fault_engine import apply_fault
from core.models import (
    ChannelConfig,
    ChannelStatus,
    FaultState,
    Range,
    Sample,
)
from core.signal_engine import eng_to_physical, get_signal_type


# Modbus data-model base addresses (1-based register -> 0-based PDU offset).
_TABLE_BASE = {"holding": 40001, "input": 30001, "coil": 1, "discrete": 10001}


def register_offset(register: int, table: str) -> int:
    """Convert a 1-based data-model register (e.g. 40001) to a 0-based offset."""
    base = _TABLE_BASE.get(table, 40001)
    return register - base


def build_channel_config(profile_channel: dict[str, Any]) -> ChannelConfig:
    """Create a ChannelConfig from a profile channel using profile defaults."""
    ch = profile_channel
    sig = ch.get("default_signal_type") or (ch.get("signal_types") or ["4-20mA"])[0]
    ir = ch.get("input_range", {})
    eng = ch.get("engineering_default", {})
    raw = ch.get("raw", {})
    modbus = ch.get("modbus", {})
    return ChannelConfig(
        channel_id=ch["id"],
        type=ch.get("type", "analog_input"),
        signal_type=sig,
        input_range=Range(min=ir.get("min", 4), max=ir.get("max", 20), unit=ir.get("unit", "mA")),
        eng_range=Range(min=eng.get("min", 0), max=eng.get("max", 10), unit=eng.get("unit", "")),
        scaling=ch.get("scaling", "linear"),
        raw_map=raw.get("map", "scaled_from_input"),
        raw_scale=raw.get("scale", 1000.0),
        raw_min=raw.get("min", 0.0),
        raw_max=raw.get("max", 65535.0),
        register=modbus.get("register"),
        register_table=modbus.get("table", "holding"),
        register_words=modbus.get("words", 1),
        register_encoding=modbus.get("encoding", "uint16"),
    )


def _physical_to_raw(cfg: ChannelConfig, physical: float) -> int:
    """Map a physical signal to the device's raw integer per the profile."""
    if cfg.raw_map == "scaled_from_input":
        raw = physical * cfg.raw_scale
    elif cfg.raw_map == "linear_from_input":
        ir = cfg.input_range
        span = (ir.max - ir.min) or 1e-9
        pct = (physical - ir.min) / span
        raw = cfg.raw_min + pct * (cfg.raw_max - cfg.raw_min)
    else:  # passthrough
        raw = physical
    return int(round(raw))


def _encode_clamp(raw: int, encoding: str, raw_min: float, raw_max: float) -> int:
    """Clamp/encode raw to the wire representation of the register."""
    raw = int(max(raw_min, min(raw_max, raw)))
    if encoding == "uint16":
        return max(0, min(65535, raw))
    if encoding == "int16":
        return max(-32768, min(32767, raw)) & 0xFFFF
    if encoding in ("uint32", "int32", "float32"):
        return raw  # width handled by the protocol adapter (words=2)
    if encoding == "bool":
        return 1 if raw else 0
    return raw


def compute_sample(cfg: ChannelConfig, eng_value: float,
                   fault: FaultState = FaultState.NORMAL,
                   device_id: str = "", slave_id: int = 1) -> Sample:
    """Full per-channel computation: eng -> physical -> fault -> raw -> status."""
    st = get_signal_type(cfg.signal_type)
    eng_lo, eng_hi = cfg.eng_range.min, cfg.eng_range.max

    # 1) engineering -> physical signal
    physical = eng_to_physical(eng_value, eng_lo, eng_hi, st.low, st.high)

    # 2) fault override on the physical signal / responsiveness
    fr = apply_fault(fault, physical, st.low, st.high)
    if fr.physical is not None:
        physical = fr.physical

    # 3) physical -> raw integer (profile-driven)
    raw = _physical_to_raw(cfg, physical)
    raw = _encode_clamp(raw, cfg.register_encoding, cfg.raw_min, cfg.raw_max)

    # 4) status
    if fr.is_fault:
        status = ChannelStatus.FAULT
        # report engineering back-computed from the (possibly overridden) signal
        eng_report = 0.0 if fault in (FaultState.DISCONNECTED, FaultState.ZERO) else eng_value
    else:
        status = ChannelStatus.NORMAL
        eng_report = eng_value
        if cfg.alarm_lo is not None and eng_value <= cfg.alarm_lo:
            status = ChannelStatus.ALARM
        if cfg.alarm_hi is not None and eng_value >= cfg.alarm_hi:
            status = ChannelStatus.ALARM

    return Sample(
        device_id=device_id,
        channel_id=cfg.channel_id,
        eng_value=round(eng_report, 6),
        eng_unit=cfg.eng_range.unit,
        physical_value=round(physical, 6),
        physical_unit=st.unit,
        raw_value=raw,
        register=cfg.register,
        register_table=cfg.register_table,
        slave_id=slave_id,
        status=status,
        fault=fault,
        responsive=fr.responsive,
        timestamp=time.time(),
    )
