"""Split a Session MIDI phrase into two verified native copies."""

from .remote_script_common import REGION_FIELDS, Rejected, at, digest, finite, note_record, object_id, session_clip


def _content(clip):
    return ({field: getattr(clip, field) for field in REGION_FIELDS},
            sorted(note_record(note) for note in clip.get_all_notes_extended()))


def _parts(rows, start, beat, end):
    if any(not start <= row[2] < end or row[2] + row[3] > end
           or row[2] < beat < row[2] + row[3] for row in rows):
        raise Rejected("Choose a split between notes with the whole phrase inside the source loop.")
    left = [row for row in rows if row[2] < beat]
    right = [row for row in rows if row[2] >= beat]
    if not left or not right:
        raise Rejected("Choose a split with notes on both sides.")
    return left, right


def _split_plan(song, identity, target, beat):
    track_index, scene, left_index, right_index = target
    track, source = session_clip(song, track_index, scene)
    if song.is_playing or song.record_mode or song.session_record or track.is_frozen or source.is_recording:
        raise Rejected("Stop playback and recording and unfreeze the track before splitting a clip.")
    if not source.is_midi_clip or not source.looping or source.has_envelopes:
        raise Rejected("Choose a looped Session MIDI clip without clip envelopes.")
    destinations = [at(track.clip_slots, index, "scene") for index in (left_index, right_index)]
    if left_index == right_index or any(slot.has_clip or slot.is_group_slot for slot in destinations):
        raise Rejected("Choose two distinct empty Session slots on the source track.")
    region, rows = _content(source)
    start, end = region["start_marker"], region["end_marker"]
    if not finite(beat) or not start < beat < end or (start, end) != (region["loop_start"], region["loop_end"]):
        raise Rejected("Choose a beat inside a source whose loop and playback markers match.")
    left, right = _parts(rows, start, beat, end)
    parts = [
        {"scene": left_index + 1, "start": start, "end": beat, "note_ids": [row[0] for row in left]},
        {"scene": right_index + 1, "start": beat, "end": end, "note_ids": [row[0] for row in right]},
    ]
    scene_objects = [at(song.scenes, index, "scene") for index in (scene, left_index, right_index)]
    revision = digest([identity(track, source, *scene_objects, *destinations), track.name, source.name, region, rows, parts])
    plan = {"revision": revision, "track": track.name, "track_index": track_index + 1,
            "scene": scene + 1, "split_beat": beat, "parts": parts}
    return plan, track.clip_slots[scene], source, (region, rows), destinations


def preview_split(song, identity, target, beat):
    return _split_plan(song, identity, target, beat)[0]


def _split_copy(slot, source_slot, original, part):
    if slot.has_clip:
        raise RuntimeError("The split destination became occupied.")
    source_slot.duplicate_clip_to(slot)
    clip = slot.clip
    if not slot.has_clip or object_id(clip) == object_id(source_slot.clip) or _content(clip) != original:
        raise RuntimeError("The native copy did not match the source before editing.")
    left, right = part["start"], part["end"]
    expected_region = {"start_marker": left, "end_marker": right, "loop_start": left, "loop_end": right, "looping": True}
    for field, value in expected_region.items():
        if getattr(clip, field) != value:
            setattr(clip, field, value)
    keep = set(part["note_ids"])
    rows = original[1]
    clip.remove_notes_by_id(tuple(row[0] for row in rows if row[0] not in keep))
    if _content(clip) != (expected_region, [row for row in rows if row[0] in keep]):
        raise RuntimeError("The split copy did not match its planned notes and playback region.")


def split_clip(song, identity, target, beat, revision):
    plan, source_slot, source, original, destinations = _split_plan(song, identity, target, beat)
    if plan["revision"] != revision:
        raise Rejected("The source, notes or destinations changed. Preview the split again.")
    completed = []
    for slot, part in zip(destinations, plan["parts"]):
        try:
            _split_copy(slot, source_slot, original, part)
            if _content(source) != original:
                raise RuntimeError("The source phrase changed while splitting its copies.")
        except Exception as error:
            return {"status": "unverified", "completed": completed, "unresolved": part, "message": str(error)}
        completed.append(part)
    return {"status": "verified", "completed": completed}
