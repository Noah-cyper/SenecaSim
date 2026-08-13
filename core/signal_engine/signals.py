"""Signal-type registry and linear transfer functions.

A signal type describes the physical carrier (e.g. 4-20 mA) as a numeric span
[low, high] with a unit. The engineering value is mapped onto that span
linearly; the inverse recovers engineering from the physical signal.

New signal types are added to SIGNAL_TYPES as data, never by rewriting the
engine. Temperature (PT100/PT1000) uses a documented resistance approximation.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SignalType:
    key: str
    low: float          # physical value at 0 %
    high: float         # physical value at 100 %
    unit: str
    kind: str = "analog"    # analog | digital | temperature | pulse


# Extensible registry. Add entries here to support more carriers.
SIGNAL_TYPES: dict[str, SignalType] = {
    "4-20mA": SignalType("4-20mA", 4.0, 20.0, "mA"),
    "0-20mA": SignalType("0-20mA", 0.0, 20.0, "mA"),
    "0-10V": SignalType("0-10V", 0.0, 10.0, "V"),
    "0-5V": SignalType("0-5V", 0.0, 5.0, "V"),
    "+-10V": SignalType("+-10V", -10.0, 10.0, "V"),
    # Temperature RTDs use a DOCUMENTED LINEAR APPROXIMATION of resistance vs
    # temperature over the span below (not full Callendar-Van Dusen): the low
    # value is R at the low engineering temperature, high value is R at the high
    # temperature. Spans here cover -200..+100 C (PT100 ~18.52..138.51 ohm,
    # PT1000 x10). Replace with Callendar-Van Dusen when per-device accuracy is
    # needed; flagged as an approximation until then.
    "PT100": SignalType("PT100", 18.52, 138.51, "ohm", kind="temperature"),
    "PT1000": SignalType("PT1000", 185.2, 1385.1, "ohm", kind="temperature"),
    "DI": SignalType("DI", 0.0, 1.0, "", kind="digital"),
    "DO": SignalType("DO", 0.0, 1.0, "", kind="digital"),
    "relay": SignalType("relay", 0.0, 1.0, "", kind="digital"),
    "frequency": SignalType("frequency", 0.0, 1000.0, "Hz", kind="pulse"),
    "counter": SignalType("counter", 0.0, 65535.0, "counts", kind="pulse"),
}


def get_signal_type(key: str) -> SignalType:
    if key not in SIGNAL_TYPES:
        raise KeyError(f"Unknown signal type: {key!r}")
    return SIGNAL_TYPES[key]


def eng_to_physical(eng: float, eng_lo: float, eng_hi: float,
                    sig_lo: float, sig_hi: float) -> float:
    """Engineering value -> physical signal (linear)."""
    if eng_hi == eng_lo:
        return sig_lo
    percent = (eng - eng_lo) / (eng_hi - eng_lo)
    return sig_lo + percent * (sig_hi - sig_lo)


def physical_to_eng(physical: float, eng_lo: float, eng_hi: float,
                    sig_lo: float, sig_hi: float) -> float:
    """Physical signal -> engineering value (inverse linear)."""
    if sig_hi == sig_lo:
        return eng_lo
    percent = (physical - sig_lo) / (sig_hi - sig_lo)
    return eng_lo + percent * (eng_hi - eng_lo)
