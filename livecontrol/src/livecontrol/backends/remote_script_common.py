"""Shared targeting and wire primitives for the staged Remote Script."""

import hashlib
import json
import math


PREFIX = "/live/abletonops/livecontrol/v1"
REGION_FIELDS = ("start_marker", "end_marker", "loop_start", "loop_end", "looping")


class Rejected(ValueError):
    """A precondition failed before the handler edited Live."""


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def at(values, index, name):
    if type(index) is not int or not 0 <= index < len(values):
        raise Rejected(f"Invalid {name} position.")
    return values[index]


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def session_clip(song, track_index, scene_index):
    track = at(song.tracks, track_index, "track")
    slot = at(track.clip_slots, scene_index, "scene")
    if not slot.has_clip:
        raise Rejected("The Session slot is empty.")
    return track, slot.clip


def object_id(obj):
    return obj._live_ptr


def note_record(note):
    return [note.note_id, note.pitch, note.start_time, note.duration, note.velocity, note.mute,
            note.probability, note.velocity_deviation, note.release_velocity]
