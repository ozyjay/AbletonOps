"""Policy for a reviewed closed-hat fill. No bridge or approval I/O."""

import json
import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "livecontrol/src"))
from livecontrol.errors import LiveControlError
from livecontrol.notes import close, fill_missing_hits, parse_clip, same_notes

__all__ = ["KIND", "LiveControlError", "UnsafeVariation", "proposal", "receipt", "verify"]
KIND = "hat_fill_v1"


class UnsafeVariation(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise UnsafeVariation(reason)


def _racks(devices):
    for device in devices:
        if "drum_pads" in device:
            yield device
        for chain in device.get("chains", []) + device.get("return_chains", []):
            yield from _racks(chain["devices"])


def _label(name):
    return name.lower().replace("-", "").replace(" ", "")


def lane(tree):
    racks = list(_racks(tree["devices"]))
    require(len(racks) == 1, "Confirm one active Drum Rack with the musician.")
    rack = racks[0]
    pads = {pad["note"]: _label(pad["name"]) for pad in rack["drum_pads"]}
    require(len(pads) == len(rack["drum_pads"]), "Ambiguous pad inputs.")
    inputs = {}
    for chain in rack["chains"]:
        pitch = chain["receive_note"]
        require(
            type(pitch) is int and 0 <= pitch <= 127 and pitch not in inputs,
            "Check missing, shared or All Notes receive inputs.",
        )
        inputs[pitch] = _label(chain["name"])
    require(inputs == pads, "Check the populated pads against the Receive column.")
    hats = [p for p, name in inputs.items() if name in ("closedhat", "closedhihat")]
    require(len(hats) == 1, "Resolve the closed hat label with the musician.")
    return hats[0], {p for p, name in inputs.items() if name in ("openhat", "openhihat")}


def portable(snapshot, track, scene):
    require((snapshot["track"], snapshot["scene"]) == (track, scene), "Unexpected clip location.")
    clip = parse_clip(json.dumps(snapshot["clip"], allow_nan=False))
    length = clip.length_beats
    require(
        snapshot["playback_region"]
        == {"start_marker": 0, "end_marker": length, "loop_start": 0, "loop_end": length, "looping": True},
        "Review nonstandard playback bounds.",
    )
    ids = set()
    for raw, extended in zip(snapshot["clip"]["notes"], snapshot["extended_notes"], strict=True):
        key = extended["note_id"]
        require(
            type(key) is int
            and key not in ids
            and extended == dict(raw, note_id=key, probability=1, velocity_deviation=0, release_velocity=64),
            "Extended note properties or IDs cannot be preserved.",
        )
        ids.add(key)
    return clip


def proposal(request, before, tree, source, meter):
    track, start, end = (request[k] for k in ("track", "from_scene", "to_scene"))
    indexes = [i for i, t in enumerate(before["tracks"]) if t["name"] == track]
    require(
        len(indexes) == 1 and tree["track"] == track and tree["track_index"] == indexes[0] + 1,
        "Resolve the unique track and rack path.",
    )
    selected = before["tracks"][indexes[0]]
    slots = selected["slots"]
    require(
        selected["has_midi_input"] is True
        and 1 <= start <= len(slots)
        and 1 <= end <= len(slots)
        and slots[start - 1] == {"scene": start, "has_clip": True}
        and slots[end - 1] == {"scene": end, "has_clip": False},
        "Check MIDI source and empty destination.",
    )
    require(meter == [4, 4], "Only 4/4 is supported.")
    pitch, choke = lane(tree)
    clip = portable(source, track, start)
    candidate, delta = fill_missing_hits(
        clip, pitch, request["subdivision"], request["duration"], request["velocity"], choke_pitches=choke
    )
    return {
        "kind": KIND,
        "request": request,
        "before": before,
        "mapping": tree,
        "source": source,
        "meter": meter,
        "clip": candidate.musical_payload(),
        "delta": delta,
    }


def receipt(plan, status):
    return {
        "status": status,
        "track": plan["request"]["track"],
        "scene": plan["request"]["to_scene"],
        "length_beats": plan["clip"]["length_beats"],
        "note_count": len(plan["clip"]["notes"]),
    }


def verify(plan, result, destination, source, diff, inventory, tree):
    request = plan["request"]
    track, start, end = (request[k] for k in ("track", "from_scene", "to_scene"))
    expected = parse_clip(json.dumps(plan["clip"]))
    created = parse_clip(json.dumps(result["clip"]))
    actual = portable(destination, track, end)
    require(
        result == receipt(plan, "verified") | {"clip": result["clip"]}
        and all(close(expected.length_beats, clip.length_beats) and same_notes(expected.notes, clip.notes)
                for clip in (created, actual)),
        "Created clip does not match the approved candidate.",
    )
    require(plan["source"] == source and plan["mapping"] == tree, "Source or rack changed.")
    after = deepcopy(plan["before"])
    after["tracks"][tree["track_index"] - 1]["slots"][end - 1]["has_clip"] = True
    require(after == inventory, "Unexpected Session changes.")
    count = len(source["clip"]["notes"])
    added = parse_clip(json.dumps({"length_beats": expected.length_beats, "notes": diff["added"]}))
    require(
        diff
        == {
            "track": track,
            "from_scene": start,
            "to_scene": end,
            "bars": None,
            "matching": count,
            "removed": [],
            "added": diff["added"],
        }
        and same_notes(expected.notes[count:], added.notes),
        "Diff does not match approved additions.",
    )
