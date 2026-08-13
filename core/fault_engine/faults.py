"""Fault injection in the signal chain.

Faults are injected on the *physical signal* (or at the adapter), so the PLC
receives the fault through the real protocol exactly as it would from real
hardware. This module decides, for a given fault, what physical signal the
channel should carry and whether the device should keep answering the bus.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from core.models import FaultState


@dataclass
class FaultResult:
    physical: Optional[float]   # override physical signal, or None to keep computed value
    responsive: bool            # False => adapter must not respond (real Modbus timeout)
    is_fault: bool              # True => channel status becomes FAULT


def apply_fault(fault: FaultState, computed_physical: float,
                sig_lo: float, sig_hi: float) -> FaultResult:
    """Map a fault state to its effect on the physical signal / responsiveness.

    sig_lo/sig_hi are the channel's signal-type span (e.g. 4..20 mA), used to
    force zero-scale, under- and over-range values.
    """
    if fault == FaultState.NORMAL:
        return FaultResult(physical=None, responsive=True, is_fault=False)

    # Signal forced to absolute zero (broken wire / no loop current).
    if fault in (FaultState.DISCONNECTED, FaultState.ZERO):
        return FaultResult(physical=0.0, responsive=True, is_fault=True)

    # Below live-zero (e.g. < 4 mA on a 4-20 loop) but not fully dead.
    if fault == FaultState.UNDER_RANGE:
        span = sig_hi - sig_lo
        return FaultResult(physical=sig_lo - 0.1 * span, responsive=True, is_fault=True)

    # Above full-scale (over-range / saturation).
    if fault == FaultState.OVER_RANGE:
        span = sig_hi - sig_lo
        return FaultResult(physical=sig_hi + 0.1 * span, responsive=True, is_fault=True)

    # Short circuit -> excessive current, treated as over-range saturation.
    if fault == FaultState.SHORT_CIRCUIT:
        span = sig_hi - sig_lo
        return FaultResult(physical=sig_hi + 0.25 * span, responsive=True, is_fault=True)

    # Communication / device faults -> the adapter stops answering for this
    # device, producing a real timeout / no-response at the client.
    if fault in (FaultState.COMM_TIMEOUT, FaultState.COMM_LOSS,
                 FaultState.DEVICE_OFFLINE, FaultState.POWER_FAILURE,
                 FaultState.MODBUS_ERROR, FaultState.INVALID_REGISTER):
        return FaultResult(physical=0.0, responsive=False, is_fault=True)

    return FaultResult(physical=None, responsive=True, is_fault=False)
