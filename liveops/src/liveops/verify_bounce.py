"""Verify a guided Freeze Track and Bounce Track in Place handoff."""

from xml.etree import ElementTree
from zlib import error as CompressionError

from .saved_media import _sample_ref, _wave_fingerprint
from .saved_set_edits import read_editable_set, value
from .set_save import SetSaveError, _digest, _file_identity, _paths


_MIXER = ("AudioOutputRouting/Target", "Mixer/Volume/Manual", "Mixer/Pan/Manual")
_TIMING = ("CurrentStart", "CurrentEnd", "Loop/LoopStart", "Loop/LoopEnd",
           "Loop/StartRelative", "Loop/OutMarker", "Loop/LoopOn")


def _set(path):
    identity, fingerprint = _file_identity(path), _digest(path)
    _, document = read_editable_set(path)
    tracks = document.findall("LiveSet/Tracks/*")
    if len({track.get("Id") for track in tracks}) != len(tracks) or any(not track.get("Id") for track in tracks):
        raise SetSaveError("Each saved track must have a unique ID.")
    return tracks, (identity, fingerprint)


def _selected_track(source, frozen, bounced, name):
    matches = [index for index, track in enumerate(source) if value(track, "Name/EffectiveName") == name]
    if len(matches) != 1 or len(source) != len(frozen) or len(source) != len(bounced):
        raise SetSaveError("Choose one exact source track in Sets with the same track layout.")
    position = matches[0]
    neighbors = lambda tracks: [(track.tag, track.get("Id"), value(track, "Name/EffectiveName"))
                                for index, track in enumerate(tracks) if index != position]
    if neighbors(source) != neighbors(frozen) or neighbors(source) != neighbors(bounced):
        raise SetSaveError("The neighboring track identities or order changed.")
    original, intermediate, audio = source[position], frozen[position], bounced[position]
    states = [(track.tag, value(track, "Freeze"), value(track, "TrackGroupId")) for track in (original, intermediate, audio)]
    if (states != [("MidiTrack", "false", "-1"), ("MidiTrack", "true", "-1"), ("AudioTrack", "false", "-1")]
            or original.get("Id") != intermediate.get("Id")):
        raise SetSaveError("Supply the unfrozen MIDI source, its frozen copy and the bounced audio copy in order.")
    if (audio.findall("DeviceChain/DeviceChain/Devices/*") or audio.findall(".//MidiClip")
            or _mixer(original) != _mixer(intermediate) or _mixer(original) != _mixer(audio)):
        raise SetSaveError("The bounced track has MIDI, devices or different output routing, volume or pan.")
    return position, original, intermediate, audio


def _mixer(track):
    return [value(track, f"DeviceChain/{path}") for path in _MIXER]


def _clips(track, sequencer, kind):
    lane = track.find(f"DeviceChain/{sequencer}")
    if lane is None:
        raise SetSaveError("The saved track has no qualifying clip sequencer.")
    session = []
    for slot in lane.findall("ClipSlotList/ClipSlot"):
        clip = slot.find(f"ClipSlot/Value/{kind}Clip")
        if clip is not None:
            session.append((int(slot.attrib["Id"]) + 1, clip))
    region = "ClipTimeable" if kind == "Midi" else "Sample"
    arrangement = lane.findall(f"{region}/ArrangerAutomation/Events/{kind}Clip")
    return session, arrangement


def _timing(clip):
    return tuple(value(clip, key) for key in _TIMING)


def _midi_inventory(track):
    session, arrangement = _clips(track, "MainSequencer", "Midi")
    tagged = [(scene, clip) for scene, clip in session] + [(None, clip) for clip in arrangement]
    return [(scene, _timing(clip), [
        (value(key, "MidiKey"), [node.attrib for node in key.findall("Notes/MidiNoteEvent")])
        for key in clip.findall("Notes/KeyTracks/KeyTrack")]) for scene, clip in tagged]


def _wav(clip, directory, category):
    _, path, geometry, signature = _sample_ref(clip, directory, allow_missing_fingerprint=category == "Freeze")
    if path.parent != directory / "Samples" / "Processed" / category:
        raise SetSaveError(f"Expected a project-local {category} WAV from Live.")
    digest, layout = _wave_fingerprint(path, geometry, signature[0] or None)
    return {"path": str(path), "sha256": digest, "frames": geometry[0], "sample_rate": geometry[1],
            "channels": layout[0], "bits_per_sample": layout[1] * 8}


def _compare_clips(frozen, bounced, directory, category):
    if len(frozen) != len(bounced):
        raise SetSaveError("Freeze and Bounce contain different audio clip counts.")
    verified = []
    for (left_key, left), (right_key, right) in zip(frozen, bounced):
        if left_key != right_key or _timing(left) != _timing(right) or _warp(left) != _warp(right):
            raise SetSaveError("The bounced slot, timeline bounds or warp mapping differs from Freeze.")
        rendered = _wav(left, directory, "Freeze")
        delivered = _wav(right, directory, "Bounce")
        if rendered["sha256"] != delivered["sha256"]:
            raise SetSaveError("The bounced WAV differs from the reviewed Freeze render.")
        verified.append({category: right_key, "bounds": list(_timing(right)[:2]),
                         "frozen": rendered, "bounced": delivered})
    return verified


def _warp(clip):
    return value(clip, "IsWarped"), [(marker.get("SecTime"), marker.get("BeatTime"))
                                     for marker in clip.findall("WarpMarkers/WarpMarker")]


def verify_bounce(root, original, frozen, bounced, track_name):
    _, original, frozen = _paths(root, original, frozen)
    _, _, bounced = _paths(root, original, bounced)
    if frozen == bounced:
        raise SetSaveError("Use separate Frozen and Bounce Set copies.")
    files = (original, frozen, bounced)
    inspected = [_set(path) for path in files]
    index, source_track, frozen_track, audio_track = _selected_track(*(item[0] for item in inspected), track_name)
    midi = _midi_inventory(source_track)
    if not any(keys for _, _, keys in midi) or midi != _midi_inventory(frozen_track):
        raise SetSaveError("The frozen copy must preserve the original MIDI notes and clip bounds.")
    frozen_slots, frozen_timeline = _clips(frozen_track, "FreezeSequencer", "Audio")
    audio_slots, audio_timeline = _clips(audio_track, "MainSequencer", "Audio")
    midi_slots = [scene for scene, _, _ in midi if scene is not None]
    starts = {bounds[0] for scene, bounds, _ in midi if scene is None}
    if (midi_slots != [scene for scene, _ in frozen_slots] or
            not starts <= {value(clip, "CurrentStart") for clip in frozen_timeline}):
        raise SetSaveError("The Freeze render does not cover every original Session slot and Arrangement clip start.")
    session = _compare_clips(frozen_slots, audio_slots, original.parent, "scene")
    arrangement = _compare_clips(list(enumerate(frozen_timeline, 1)), list(enumerate(audio_timeline, 1)),
                                 original.parent, "clip_index")
    if not session and not arrangement:
        raise SetSaveError("The bounced track must contain verified audio.")
    checksums = [item[1] for item in inspected]
    if [(_file_identity(path), _digest(path)) for path in files] != checksums:
        raise SetSaveError("A Set changed during verification.")
    return {"status": "bounce_verified", "original_track": track_name,
            "audio_track": value(audio_track, "Name/EffectiveName"), "track_index": index + 1,
            "set_sha256": {str(path): digest for path, (_, digest) in zip(files, checksums)},
            "session": session, "arrangement": arrangement}


def verify_bounce_command(args):
    try:
        return verify_bounce(args.root, args.source, args.frozen, args.bounced, args.track_name), 0
    except (SetSaveError, OSError, ValueError, EOFError, CompressionError, ElementTree.ParseError, KeyError) as error:
        return {"status": "rejected", "error": {"code": "bounce_unverified", "message": str(error)}}, 1
