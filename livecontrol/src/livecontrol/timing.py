"""Offline conversions use quarter notes as the beat unit."""

import math

from .errors import LiveControlError


def bar_beats(meter: str) -> float:
    try:
        numerator, denominator = map(int, meter.split("/"))
    except ValueError as error:
        raise LiveControlError("usage", "Supply a meter such as 4/4 or 6/8.") from error
    if not 1 <= numerator <= 99 or denominator not in (1, 2, 4, 8, 16, 32, 64):
        raise LiveControlError("usage", "Use a numerator of 1–99 and a power-of-two denominator up to 64.")
    return 4 * numerator / denominator


def timeline(meter: str, bars: int, section_bars: int, subdivision: int, bpm: float) -> dict:
    length = bar_beats(meter)
    if not 1 <= bars <= 10000 or not 1 <= section_bars <= bars:
        raise LiveControlError("usage", "Use 1 to 10000 bars and a section length within that range.")
    if subdivision not in (1, 2, 4, 8, 16, 32, 64):
        raise LiveControlError("usage", "Use a power-of-two note denominator up to 64.")
    if not math.isfinite(bpm) or bpm <= 0 or not math.isfinite(length * bars * 60 / bpm):
        raise LiveControlError("usage", "Supply a finite positive tempo with a representable duration.")
    step = 4 / subdivision
    return {"time_basis": "quarter_notes", "meter": meter, "beats_per_bar": length,
            "subdivision_beats": step, "offbeats_in_bar": [i * step for i in range(1, math.ceil(length / step), 2)],
            "section_starts": [bar * length for bar in range(0, bars, section_bars)],
            "end_beat": bars * length, "duration_seconds": bars * length * 60 / bpm}
