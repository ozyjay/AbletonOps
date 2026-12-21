"""Promote a whole unwarped audio take into a saved Set copy's main lane."""

from copy import deepcopy
from math import isfinite
import os
from xml.etree import ElementTree
from xml.parsers import expat
from zlib import error as CompressionError

from .saved_media import _sample_ref, _wave_fingerprint
from .saved_set_edits import (
    ARRANGEMENT_AUDIO, arrangement_audio, element_span, plan_id, publish_saved_copy, read_editable_set, value,
)
from .set_save import SetSaveError, _digest, _file_identity, _paths


def _take_at(track, lane, start, end):
    lanes = track.findall("TakeLanes/TakeLanes/TakeLane")
    if not 1 <= lane <= len(lanes):
        raise SetSaveError("Use the one-based take lane position from the Arrangement inventory.")
    clips = [item for item in lanes[lane - 1].findall("ClipAutomation/Events/AudioClip")
             if (float(value(item, "CurrentStart")), float(value(item, "CurrentEnd"))) == (start, end)]
    if len(clips) != 1:
        raise SetSaveError("Choose one whole take at the exact main-lane clip span.")
    return clips[0]


def _check_comp_clip(clip):
    if (value(clip, "IsWarped") != "false" or value(clip, "Loop/LoopOn") != "false"
            or value(clip, "Fades/CrossfadeInState") != "0" or clip.findall("./Envelopes/Envelopes/*")):
        raise SetSaveError("Use unlooped, unwarped audio clips without clip envelopes or crossfades.")
    if clip.findall(".//PointeeId") or clip.findall(".//AutomationTarget"):
        raise SetSaveError("The clip has unsupported cross-object references.")


def _id_nodes(node, path=()):
    if node.get("Id") is not None and path:
        yield path, node
    for index, child in enumerate(node):
        yield from _id_nodes(child, (*path, (child.tag, index)))


def _clip_bytes(clip):
    copy = deepcopy(clip)
    copy.tail = None
    return ElementTree.tostring(copy, encoding="utf-8")


def _main_copy(take, main):
    _check_comp_clip(take)
    _check_comp_clip(main)
    take_id = int(value(take, "TakeId"))
    if take_id < 0 or value(main, "TakeId") == str(take_id):
        raise SetSaveError("Choose a distinct take with a saved Take ID.")
    replacement = deepcopy(take)
    replacement.attrib = main.attrib.copy()
    for field in ("LomId", "LomIdView"):
        old = main.find(field)
        new = replacement.find(field)
        if old is not None and new is not None:
            new.attrib = old.attrib.copy()
    old_nodes, new_nodes = dict(_id_nodes(main)), dict(_id_nodes(replacement))
    if old_nodes.keys() != new_nodes.keys():
        raise SetSaveError("The clips use different saved child-ID layouts.")
    for path, item in new_nodes.items():
        item.set("Id", old_nodes[path].get("Id"))
    return replacement


def _take_media(take, project):
    _, path, geometry, signature = _sample_ref(take, project)
    start = float(value(take, "Loop/LoopStart")) + float(value(take, "Loop/StartRelative"))
    stop = float(value(take, "Loop/OutMarker"))
    if not 0 <= start < stop <= geometry[0] / geometry[1] + 1e-9:
        raise SetSaveError("The selected take's unwarped playback markers must lie inside the WAV.")
    return path, geometry, signature[0]


def edit_saved_comp(root, source, destination, track_name, start, end, lane, *, expected=None):
    _, source, destination = _paths(root, source, destination)
    if os.path.lexists(destination):
        raise SetSaveError("Choose a destination that does not exist.")
    if not all(map(isfinite, (start, end))) or not 0 <= start < end:
        raise SetSaveError("Supply the exact nonnegative song-beat range for the take and main clip.")
    identity = _file_identity(source)
    source_hash = _digest(source)
    raw, parsed = read_editable_set(source)
    track, main = arrangement_audio(parsed, track_name, start, end)
    take = _take_at(track, lane, start, end)
    replacement = _main_copy(take, main)
    path, geometry, size = _take_media(take, source.parent)
    media_hash, _ = _wave_fingerprint(path, geometry, size)
    if _file_identity(source) != identity or _digest(source) != source_hash:
        raise SetSaveError("The saved source changed during inspection.")
    plan = {"source": str(source), "destination": str(destination), "source_sha256": source_hash,
            "track": track_name, "start_beat": start, "end_beat": end, "lane": lane,
            "before_take_id": int(value(main, "TakeId")), "after_take_id": int(value(take, "TakeId")),
            "sample": str(path), "sample_sha256": media_hash}
    identifier = plan_id(plan)
    if expected is None:
        return {"status": "comp_preview", "id": identifier, **plan}
    if expected != identifier:
        raise SetSaveError("The Set or selected take differs from the reviewed preview.")
    left, right = element_span(raw, ARRANGEMENT_AUDIO, {3: track.attrib["Id"], -1: main.attrib["Id"]})
    closing = b"</AudioClip>"
    if raw[right:right + len(closing)] != closing:
        raise SetSaveError("The saved main clip has an unsupported closing tag.")
    data = raw[:left] + _clip_bytes(replacement) + raw[right + len(closing):]

    def verify(staged):
        staged_track, staged_main = arrangement_audio(staged, track_name, start, end)
        staged_take = _take_at(staged_track, lane, start, end)
        if (_clip_bytes(staged_main) != _clip_bytes(replacement) or _clip_bytes(staged_take) != _clip_bytes(take)
                or _wave_fingerprint(path, geometry, size)[0] != media_hash):
            raise SetSaveError("The staged main clip, take lane or sample did not verify.")

    output_hash = publish_saved_copy(source, destination, data, source_hash, verify)
    return {"status": "comp_saved", "id": identifier, **plan, "destination_sha256": output_hash}


def comp_command(args):
    try:
        return edit_saved_comp(args.root, args.source, args.destination, args.track_name, args.start_beat,
                               args.end_beat, args.take_lane, expected=args.apply), 0
    except (SetSaveError, OSError, ValueError, EOFError, CompressionError, ElementTree.ParseError, expat.ExpatError) as error:
        return {"status": "rejected", "error": {"code": "saved_comp_unavailable", "message": str(error)}}, 1
