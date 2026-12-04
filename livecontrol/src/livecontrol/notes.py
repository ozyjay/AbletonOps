from collections import Counter, deque
from dataclasses import dataclass
from decimal import Decimal, DecimalException
import json
import math
from pathlib import Path
import struct
from typing import NamedTuple

from .osc import LiveControlError


class Note(NamedTuple):
    pitch: int
    start: float
    duration: float
    velocity: float
    mute: bool


@dataclass(frozen=True)
class Clip:
    length_beats: float
    notes: tuple[Note, ...]

    def musical_payload(self):
        return {"length_beats": self.length_beats, "notes": [note._asdict() for note in self.notes]}


def float32(value):
    return struct.unpack(">f", struct.pack(">f", value))[0]


def _number(value, label):
    if type(value) not in (int, Decimal) or not math.isfinite(float(value)):
        raise ValueError(f"{label} must be a finite number.")
    wire_value = float32(float(value))
    if not math.isfinite(wire_value) or (value and not wire_value):
        raise ValueError(f"{label} is outside the OSC float range.")
    return wire_value


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}.")
        result[key] = value
    return result


def load_clip(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"), parse_float=Decimal,
                          parse_constant=Decimal, object_pairs_hook=_unique_object)
        if not isinstance(data, dict) or data.keys() != {"length_beats", "notes"}:
            raise ValueError("Expected an object with length_beats and notes.")
        length = _number(data["length_beats"], "length_beats")
        if length <= 0:
            raise ValueError("length_beats must be positive.")
        if not isinstance(data["notes"], list):
            raise ValueError("notes must be an array.")
        notes = []
        for index, note in enumerate(data["notes"], 1):
            label = f"Note {index}"
            if not isinstance(note, dict) or note.keys() != set(Note._fields):
                raise ValueError(f"{label} must have pitch, start, duration, velocity and mute.")
            pitch, mute = note["pitch"], note["mute"]
            if type(pitch) is not int or not 0 <= pitch <= 127:
                raise ValueError(f"{label} pitch must be an integer from 0 to 127.")
            if type(mute) is not bool:
                raise ValueError(f"{label} mute must be true or false.")
            start = _number(note["start"], f"{label} start")
            duration = _number(note["duration"], f"{label} duration")
            velocity = _number(note["velocity"], f"{label} velocity")
            if not 0 <= note["velocity"] <= 127:
                raise ValueError(f"{label} velocity must be from 0 to 127.")
            if (not 0 <= start < length or duration <= 0
                    or note["start"] + note["duration"] > data["length_beats"]
                    or float32(start + duration) > length):
                raise ValueError(f"{label} must have positive duration and fit within the clip.")
            notes.append(Note(pitch, start, duration, velocity, mute))
        return Clip(length, tuple(notes))
    except (OSError, ValueError, OverflowError, DecimalException, RecursionError) as error:
        raise LiveControlError("invalid_notes", f"Invalid note file {path!r}. {error}") from error


def close(left, right):
    return math.isclose(left, right, rel_tol=1e-7, abs_tol=1e-6)


def same_notes(expected, actual):
    if len(expected) != len(actual):
        return False
    expected_counts, actual_counts = Counter(expected), Counter(actual)
    if expected_counts == actual_counts:
        return True

    # Use one-to-one matching when adjacent notes fall within each other's tolerance.
    # An exact match is tried first but may be reassigned to make room for another note.
    unmatched = set(range(len(actual)))
    assigned = {}
    candidates = {}
    for index, note in enumerate(expected):
        candidates[index] = sorted(
            (other_index for other_index, other in enumerate(actual)
             if note.pitch == other.pitch and note.mute == other.mute
             and all(close(left, right) for left, right in zip(note[1:4], other[1:4]))),
            key=lambda other_index: note != actual[other_index],
        )
        queue = deque([index])
        previous = {index: None}
        while queue:
            current = queue.popleft()
            for other in candidates[current]:
                if other in unmatched:
                    unmatched.remove(other)
                    while previous[current] is not None:
                        assigned[other] = current
                        current, other = previous[current]
                    assigned[other] = current
                    queue.clear()
                    break
                owner = assigned[other]
                if owner not in previous:
                    previous[owner] = current, other
                    queue.append(owner)
            else:
                continue
            break
        else:
            return False
    return True
