"""Split and join Session MIDI phrases while preserving their source clips."""

from math import isclose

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


def _merge_section(clip, offset):
    if not clip.is_midi_clip or not clip.looping or clip.is_recording:
        raise Rejected("Choose stopped, looped Session MIDI source clips.")
    region, rows = _content(clip)
    left, right = region["loop_start"], region["loop_end"]
    if not finite(left) or not finite(right) or left >= right or (left, right) != (
            region["start_marker"], region["end_marker"]):
        raise Rejected("Both sources must have matching loop and playback markers.")
    if any(not left <= row[2] < right or row[2] + row[3] > right for row in rows):
        raise Rejected("Both source loops must contain their entire notes.")
    shifted = [(row[1], offset + (row[2] - left), *row[3:]) for row in rows]
    return (region, rows), right - left, shifted


def _merge_plan(song, identity, target):
    track_index, first, second, destination = target
    track, earlier = session_clip(song, track_index, first)
    _, later = session_clip(song, track_index, second)
    if song.is_playing or song.record_mode or song.session_record or track.is_frozen:
        raise Rejected("Stop playback and recording and unfreeze the track before merging clips.")
    slot = at(track.clip_slots, destination, "scene")
    if first == second or slot.has_clip or slot.is_group_slot:
        raise Rejected("Choose distinct source scenes and an empty merge destination.")
    start, first_length, first_rows = _merge_section(earlier, 0)
    end, second_length, second_rows = _merge_section(later, first_length)
    notes = sorted(first_rows + second_rows)
    length = first_length + second_length
    if not notes or not finite(length) or length <= first_length:
        raise Rejected("The merged phrase must have notes and a representable length.")
    scenes = [at(song.scenes, index, "scene") for index in (first, second, destination)]
    plan = {"track": track.name, "track_index": track_index + 1, "source_scenes": [first + 1, second + 1],
            "scene": destination + 1, "length_beats": length, "second_start_beat": first_length,
            "note_count": len(notes), "mode": "notes_only"}
    revision = digest([identity(track, earlier, later, slot, *scenes), earlier.name, later.name, plan, start, end])
    return {**plan, "revision": revision}, slot, (earlier, later), (start, end), notes


def preview_merge(song, identity, target):
    return _merge_plan(song, identity, target)[0]


def _matches_merged_notes(clip, length, expected):
    region, notes = _content(clip)
    actual = sorted(tuple(note[1:]) for note in notes)
    return (region["start_marker"] == region["loop_start"] == 0 and region["looping"]
            and all(isclose(region[field], length, rel_tol=0, abs_tol=1e-6) for field in ("end_marker", "loop_end"))
            and len(actual) == len(expected)
            and all(row[0] == wanted[0] and row[3:] == wanted[3:]
                    and all(isclose(value, requested, rel_tol=0, abs_tol=1e-6)
                            for value, requested in zip(row[1:3], wanted[1:3]))
                    for row, wanted in zip(actual, expected)))


def merge_clips(song, identity, target, revision):
    from Live.Clip import MidiNoteSpecification

    plan, slot, sources, contents, notes = _merge_plan(song, identity, target)
    if plan["revision"] != revision:
        raise Rejected("The source phrases or destination changed. Preview the merge again.")
    specs = tuple(MidiNoteSpecification(*note) for note in notes)
    length = plan["length_beats"]
    stage = "create_clip"
    try:
        slot.create_clip(length)
        clip = slot.clip
        if not slot.has_clip or not clip.is_midi_clip or not _matches_merged_notes(clip, length, []):
            raise RuntimeError("Live did not create an empty MIDI clip of the planned length.")
        stage = "add_notes"
        clip.add_new_notes(specs)
        if not _matches_merged_notes(clip, length, notes) or tuple(map(_content, sources)) != contents:
            raise RuntimeError("The destination notes or source snapshots differed from the merge plan.")
    except Exception as error:
        return {"status": "unverified", "stage": stage, "message": str(error)}
    return {"status": "verified", "length_beats": length, "note_count": len(notes)}
