import json
import math
import random
import struct
from collections import Counter, deque
from dataclasses import dataclass
from decimal import Decimal, DecimalException
from pathlib import Path
from typing import NamedTuple

from .errors import LiveControlError


class Note(NamedTuple):
    pitch: int
    start: float
    duration: float
    velocity: float
    mute: bool


TRANSFORMS = ("transpose", "shift", "trim", "stretch", "quantize", "velocity", "humanize")


@dataclass(frozen=True)
class Clip:
    length_beats: float
    notes: tuple[Note, ...]

    def musical_payload(self):
        return {"length_beats": self.length_beats, "notes": [note._asdict() for note in self.notes]}


def _fits(start: float, duration: float, length: float) -> bool:
    return 0 <= start < length and duration > 0 and float32(start + duration) <= length


def _validate_transform(operation, amount, pitch, start, end, grid, seed, bar_length):
    if (operation not in TRANSFORMS
            or any(value is not None and not math.isfinite(value) for value in (amount, start, end, grid))
            or (pitch is not None and not 0 <= pitch <= 127)
            or (start is not None and end is not None and start >= end)):
        raise LiveControlError("usage", "Invalid transform amount or selection.")
    if operation in ("transpose", "velocity") and not amount.is_integer():
        raise LiveControlError("usage", "Transpose and velocity offsets must be whole numbers.")
    if operation in ("stretch", "trim") and amount <= 0:
        raise LiveControlError("usage", "Stretch factor and maximum duration must be positive.")
    if operation == "quantize" and (grid is None or grid <= 0 or not 0 <= amount <= 1):
        raise LiveControlError("usage", "Quantization needs a positive grid and strength from 0 to 1.")
    if operation == "humanize" and (seed is None or amount < 0):
        raise LiveControlError("usage", "Humanization needs a seed and a nonnegative beat range.")

    if bar_length is not None and operation != "shift":
        raise LiveControlError("usage", "--bar-starts is available on shift only.")

def _edit_note(note, operation, amount, start, grid, rng):
    if operation == "transpose":
        note = note._replace(pitch=note.pitch + int(amount))
    elif operation == "shift":
        note = note._replace(start=note.start + amount)
    elif operation == "stretch":
        anchor = start if start is not None else 0
        note = note._replace(start=anchor + (note.start - anchor) * amount,
                             duration=note.duration * amount)
    elif operation == "trim":
        note = note._replace(duration=min(note.duration, amount))
    elif operation == "velocity":
        note = note._replace(velocity=max(0, min(127, note.velocity + amount)))
    elif operation == "humanize":
        note = note._replace(start=note.start + rng.uniform(-amount, amount))
    elif operation == "quantize":
        try:
            position = math.floor(note.start / grid + 0.5) * grid
        except OverflowError as error:
            raise LiveControlError("usage", "The quantization grid is too small.") from error
        note = note._replace(start=note.start + (position - note.start) * amount)
    return note


def _selected(note, pitch, start, end, bar_length=None):
    return ((pitch is None or note.pitch == pitch)
            and (start is None or note.start >= start)
            and (end is None or note.start < end)
            and (bar_length is None or note.start % bar_length == 0))


def native_note_changes(notes, bounds, operation, amount, pitch, start, end, grid, seed):
    """Plan a minimal native field patch per stable note ID."""
    _validate_transform(operation, amount, pitch, start, end, grid, seed, None)
    rng = random.Random(seed)
    changes = {}
    for note_id, original in notes:
        if not _selected(original, pitch, start, end):
            continue
        edited = _edit_note(original, operation, amount, start, grid, rng)
        if operation == "velocity":
            edited = edited._replace(velocity=max(1, edited.velocity))
        patch = {field: value for field, value in edited._asdict().items() if getattr(original, field) != value}
        if patch and not _native_note_patch_valid(patch, edited.start, edited.duration, bounds):
            raise LiveControlError("transform_out_of_range",
                                   f"Note ID {note_id} would exceed the pitch or playback bounds.", note_id=note_id)
        if patch:
            changes[note_id] = patch
    return changes


def _native_note_patch_valid(patch, start, duration, bounds):
    if "pitch" in patch and not 0 <= patch["pitch"] <= 127:
        return False
    if "start" in patch and not bounds["start_marker"] <= start < bounds["end_marker"]:
        return False
    if "duration" in patch and not 0 < duration <= bounds["end_marker"] - start:
        return False
    return True


def transform(clip, operation, amount, pitch=None, start=None, end=None, grid=None, seed=None, *, bar_length=None):
    """Preview a transform of a portable five-field payload."""
    _validate_transform(operation, amount, pitch, start, end, grid, seed, bar_length)
    rng = random.Random(seed)
    changed = []
    notes = []
    for index, original in enumerate(clip.notes, 1):
        note = original
        if _selected(original, pitch, start, end, bar_length):
            note = _edit_note(original, operation, amount, start, grid, rng)
        try:
            note = note._replace(start=float32(note.start), duration=float32(note.duration))
            fits = 0 <= note.pitch <= 127 and _fits(note.start, note.duration, clip.length_beats)
        except (OverflowError, struct.error):
            fits = False
        if not fits:
            raise LiveControlError("transform_out_of_range",
                                   f"Note {index} would exceed the pitch or clip bounds.", note=index)
        if original != note:
            changed.append({"note": index, "before": original._asdict(), "after": note._asdict()})
        notes.append(note)
    return {"status": "preview", "time_basis": "clip_beats", "operation": operation,
            "changes": changed, "clip": Clip(clip.length_beats, tuple(notes)).musical_payload(),
            "note_fields": list(Note._fields)}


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
            raise ValueError(f"Duplicate JSON key {key!r:.64}.")
        result[key] = value
    return result


def _fields(value, required, label):
    if not isinstance(value, dict):
        raise TypeError(f"{label} must be an object with {', '.join(required)}.")
    missing = [key for key in required if key not in value]
    unexpected = sorted(value.keys() - set(required))
    problems = []
    if missing:
        problems.append("missing " + ", ".join(missing))
    if unexpected:
        problems.append("unexpected " + ", ".join(ascii(key)[:48] for key in unexpected[:4]))
    if problems:
        raise ValueError(f"{label} has {' and '.join(problems)}. Use exactly {', '.join(required)}.")


def parse_clip(text):
    """Parse the same portable JSON for file input and supervised snapshots."""
    try:
        data = json.loads(text, parse_float=Decimal, parse_constant=Decimal, object_pairs_hook=_unique_object)
        _fields(data, ("length_beats", "notes"), "Clip")
        length = _number(data["length_beats"], "length_beats")
        if length <= 0:
            raise ValueError("length_beats must be positive.")
        if not isinstance(data["notes"], list):
            raise TypeError("notes must be an array.")
        notes = []
        for index, note in enumerate(data["notes"], 1):
            label = f"Note {index}"
            _fields(note, Note._fields, label)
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
            # Only exempt already-normalized wire values from a second, higher-precision release check.
            raw = float(note["start"]), float(note["duration"]), float(data["length_beats"])
            if (not _fits(start, duration, length)
                    or (raw[0] + raw[1] > raw[2] and raw != (start, duration, length))):
                raise ValueError(f"{label} must have positive duration and fit within the clip.")
            notes.append(Note(pitch, start, duration, velocity, mute))
        return Clip(length, tuple(notes))
    except (ValueError, TypeError, OverflowError, DecimalException, RecursionError) as error:
        raise LiveControlError("invalid_notes", f"Invalid note data. {str(error)[:384]}") from error


def load_clip(path):
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, ValueError) as error:
        if str(path).lstrip().startswith(("{", "[")):
            message = ("--notes expects a JSON file path. Save the clip object from clip read "
                       "to variation.json and use --notes variation.json. Inline JSON is unsupported.")
        else:
            reason = error.strerror if isinstance(error, OSError) else str(error)
            message = f"Cannot read note file {ascii(str(path))[:120]}. {str(reason)[:128]}"
        raise LiveControlError("invalid_notes", message) from error
    return parse_clip(text)


def close(left, right):
    return math.isclose(left, right, rel_tol=1e-7, abs_tol=1e-6)


def _fill_parameters(pitch, subdivision, duration, velocity):
    if type(pitch) is not int or not 0 <= pitch <= 127:
        raise LiveControlError("usage", "Supply one confirmed input pitch from 0 to 127.")
    if type(subdivision) is not int or subdivision not in (4, 8):
        raise LiveControlError("usage", "Use subdivision 8 for eighths or 4 for quarters.")
    step = 4 / subdivision
    if type(duration) not in (float, int) or not 0 < duration <= step or not float32(duration):
        raise LiveControlError("usage", "Use a positive duration no longer than the spacing.")
    if type(velocity) is not int or not 1 <= velocity <= 127:
        raise LiveControlError("usage", "Use an integer velocity from 1 to 127.")
    return step


def _lane_hits(source, pitch, choke_pitches):
    hits = {}
    for note in source.notes:
        if note.pitch in choke_pitches and not note.mute:
            raise LiveControlError("variation_conflict", "Review sounding choke-group notes before filling.")
        if note.pitch != pitch:
            continue
        # Offbeat eighths are retained when asking for fewer additions on a quarter grid.
        beat = round(note.start * 2) / 2
        if note.mute or note.velocity == 0 or not close(beat, note.start):
            raise LiveControlError("variation_conflict", "Review a muted, silent or displaced hit.", beat=note.start)
        hits[beat] = max(hits.get(beat, 0), note.start + note.duration)
    return hits


def fill_missing_hits(source: Clip, pitch: int, subdivision: int, duration: float, velocity: int,
                      *, choke_pitches=()) -> tuple[Clip, dict]:
    """Fill a confirmed lane of a portable clip. All positions use quarter-note beats."""
    step = _fill_parameters(pitch, subdivision, duration, velocity)
    if source.length_beats > 32768:
        raise LiveControlError("variation_conflict", "Review the loop length before filling more than 65536 positions.")
    hits = _lane_hits(source, pitch, choke_pitches)
    grid = [i * step for i in range(math.ceil(source.length_beats / step))]
    added = [Note(pitch, t, float32(duration), velocity, False) for t in grid if t not in hits]
    releases = hits | {n.start: n.start + n.duration for n in added}
    previous_end = 0
    for beat, end in sorted(releases.items()):
        if previous_end > beat and not close(previous_end, beat):
            raise LiveControlError("variation_conflict", "Review overlapping hits.", beat=beat)
        previous_end = end
    if added and not _fits(added[-1].start, added[-1].duration, source.length_beats):
        raise LiveControlError("variation_conflict", "The final hit would cross the loop end.")
    candidate = Clip(source.length_beats, source.notes + tuple(added))
    delta = {"pitch": pitch, "subdivision": subdivision, "spacing_beats": step,
             "duration": float32(duration), "velocity": velocity, "mute": False,
             "length_beats": source.length_beats, "existing": [n.start for n in source.notes if n.pitch == pitch],
             "additions": [n.start for n in added], "skips": [t for t in grid if t in hits],
             "removals": 0, "total": len(candidate.notes)}
    return candidate, delta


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
