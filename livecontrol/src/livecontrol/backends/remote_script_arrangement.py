"""Plan and verify native Arrangement edits inside Live."""

from math import isclose
from typing import NamedTuple

from .remote_script_warp import marker_pairs
from .remote_script_common import REGION_FIELDS, Rejected, at, digest, finite, note_record, object_id


class Placement(NamedTuple):
    track: object
    source: object
    content: tuple
    output: dict


def _locators(song):
    return {object_id(cue): (cue.time, cue.name) for cue in song.cue_points}


def _check_locator_position(song, action, beat, occupied):
    from Live import Application

    if song.is_playing or song.record_mode or song.session_record:
        raise Rejected("Stop playback and recording before editing locators.")
    if not Application.get_application().view.is_view_visible("Arranger"):
        raise Rejected("Open Arrangement View before editing locators.")
    if not callable(getattr(song, "set_or_delete_cue", None)) or not hasattr(song, "is_cue_point_selected"):
        raise Rejected("Live does not expose the locator toggle and selection check.")
    if song.current_song_time != beat:
        raise Rejected("Set the stopped transport to the exact locator beat and preview again.")
    if song.start_time != beat:
        raise Rejected(f"Place the Arrangement insertion marker at beat {beat:g}; playback starts at {song.start_time:g}.")
    if action == "add":
        time = song.get_current_beats_song_time()
        if (time.beats, time.sub_division, time.ticks) != (1, 1, 1) or int(song.clip_trigger_quantization) not in (0, 4):
            raise Rejected("Add locators at a bar start with Global Launch Quantization set to None or 1 Bar.")
    selected = song.is_cue_point_selected
    if callable(selected):
        selected = selected()
    if selected != occupied:
        raise Rejected("Live's locator selection differs from the requested beat. Place the Arrangement insertion marker there.")


def _locator_plan(song, identity, action, beat, name):
    if (action not in ("add", "delete") or not finite(beat) or beat < 0
            or not isinstance(name, str) or not name.strip() or "\x00" in name):
        raise Rejected("Supply a finite, nonnegative song beat and a nonempty locator name.")
    before = _locators(song)
    matches = {key: row for key, row in before.items() if row[0] == beat}
    if action == "add" and matches:
        raise Rejected("A locator already exists at that song beat.")
    if action == "delete" and list(matches.values()) != [(beat, name)]:
        raise Rejected("The beat and name must identify one locator. Read arrangement locators.")
    _check_locator_position(song, action, beat, bool(matches))
    plan = {"beat": beat, "before": name if matches else None, "after": None if matches else name,
            "revision": digest([identity(), before, action, beat, name])}
    return plan, before, next(iter(matches), None)


def preview_locator(song, identity, action, beat, name):
    return _locator_plan(song, identity, action, beat, name)[0]


def _toggle_locator(song, beat, name, before, target):
    song.set_or_delete_cue()
    after = _locators(song)
    expected = before.copy()
    if target is None:
        new = after.keys() - before.keys()
        if len(new) != 1 or {key: after.get(key) for key in before} != before:
            raise RuntimeError("Live did not create exactly one new locator.")
        key, = new
        cue = next(cue for cue in song.cue_points if object_id(cue) == key)
        if cue.time != beat:
            raise RuntimeError(f"Live created a locator at beat {cue.time:g} instead of {beat:g}.")
        cue.name = name
        expected[key] = (beat, name)
    else:
        del expected[target]
    if _locators(song) != expected:
        raise RuntimeError("The locator list differs from the planned result.")
    if song.current_song_time != beat or song.start_time != beat:
        raise RuntimeError("Live changed the stopped transport or Arrangement insertion position.")


def edit_locator(song, identity, action, beat, name, revision):
    plan, before, target = _locator_plan(song, identity, action, beat, name)
    if revision != plan["revision"]:
        raise Rejected("The Set or locator list changed. Preview the edit again.")
    try:
        _toggle_locator(song, beat, name, before, target)
    except Exception as error:
        return {"status": "unverified", "message": str(error)}
    return {"status": "verified", "beat": beat, "before": plan["before"], "after": plan["after"]}


def _timeline(track):
    return {object_id(clip): (clip.name, clip.start_time, clip.end_time) for clip in track.arrangement_clips}


def _content(clip):
    region = tuple(getattr(clip, field) for field in REGION_FIELDS)
    if clip.is_midi_clip:
        return digest(sorted(note_record(note)[1:] for note in clip.get_all_notes_extended())), region, ()
    properties = [clip.file_path, clip.warping, clip.gain, clip.pitch_coarse, clip.pitch_fine]
    if not clip.warping:
        return digest([*properties, clip.sample_rate, clip.sample_length]), region, ()
    # Live appends a computed endpoint after the editable markers.
    return digest(properties), region, tuple(marker_pairs(clip)[:-1])


def _matches_content(clip, expected):
    properties, region, markers = _content(clip)
    wanted_properties, wanted_region, wanted_markers = expected
    return (properties == wanted_properties and region[-1] == wanted_region[-1]
            and all(isclose(actual, wanted, rel_tol=0, abs_tol=1e-6)
                    for actual, wanted in zip(region[:-1], wanted_region[:-1]))
            and len(markers) == len(wanted_markers)
            and all(isclose(actual, wanted, rel_tol=0, abs_tol=1e-6)
                    for pair, original in zip(markers, wanted_markers)
                    for actual, wanted in zip(pair, original)))


def _unwarped_tempo(song, clip, span):
    tempo = song.tempo
    parameter = song.master_track.mixer_device.song_tempo
    if (not finite(tempo) or tempo <= 0 or int(parameter.automation_state) != 0
            or song.tempo_follower_enabled or song.is_ableton_link_enabled):
        raise Rejected("Unwarped placement requires a fixed, unautomated Set tempo with Link and Tempo Follower off.")
    if (clip.looping or clip.start_marker != 0 or clip.loop_start != 0
            or not finite(clip.sample_rate) or clip.sample_rate <= 0 or not finite(clip.loop_end)
            or not isclose(clip.loop_end, clip.sample_length / clip.sample_rate, rel_tol=0, abs_tol=1e-6)):
        raise Rejected("Choose an unwarped Session clip that plays the whole sample from its start.")
    if not isclose(span, clip.loop_end * tempo / 60, rel_tol=0, abs_tol=1e-6):
        raise Rejected("The unwarped source playback duration does not fit Live's native copy span at this tempo.")
    return tempo


def _span(clip):
    if clip.looping and clip.start_marker != clip.loop_start:
        raise Rejected("A looped source must start at its loop start to preview one loop at the destination.")
    if not finite(clip.length) or clip.length <= 0:
        raise Rejected("The source clip has no usable beat span.")
    return clip.length


def _check_overlap(track_name, ranges, start, end):
    if any(start < existing_end and existing_start < end for existing_start, existing_end in ranges):
        raise Rejected(f"The planned span {start:g} to {end:g} overlaps a clip on {track_name!r}.")


def _copy_placement(song, track, index, start, clip, span, context):
    if track.is_frozen or not callable(getattr(track, "duplicate_clip_to_arrangement", None)):
        raise Rejected(f"Track {track.name!r} cannot receive a native Arrangement copy.")
    end = start + span
    if not finite(end) or end <= start:
        raise Rejected("The clip span cannot be represented at the destination beat.")
    output = {"track": track.name, "track_index": index + 1, **context, "name": clip.name,
              "start_beat": start, "end_beat": end}
    if clip.is_audio_clip and not clip.warping:
        output.update(tempo_bpm=_unwarped_tempo(song, clip, span), sample_duration_seconds=clip.loop_end)
    return Placement(track, clip, _content(clip), output)


def placement_plan(song, identity, sections):
    tracks = list(song.tracks)
    scenes = list(song.scenes)
    if not sections:
        raise Rejected("Supply at least one scene and destination beat.")
    if song.is_playing or song.record_mode or song.session_record:
        raise Rejected("Stop playback and recording before arranging scenes.")
    operations, skipped = [], []
    timelines, planned = {}, {}
    for scene_index, start in sections:
        scene = at(scenes, scene_index, "scene")
        if not finite(start) or start < 0:
            raise Rejected("Destination song beats must be finite and nonnegative.")
        for index, track in enumerate(tracks):
            slot = track.clip_slots[scene_index]
            if not slot.has_clip:
                skipped.append({"track_index": index + 1, "scene": scene_index + 1, "beat": start})
                continue
            operation = _copy_placement(song, track, index, start, slot.clip, _span(slot.clip),
                                        {"scene": scene_index + 1, "scene_name": scene.name})
            end = operation.output["end_beat"]
            if index not in timelines:
                timelines[index] = _timeline(track)
                planned[index] = [interval[1:] for interval in timelines[index].values()]
            _check_overlap(track.name, planned[index], start, end)
            planned[index].append((start, end))
            operations.append(operation)
    if not operations:
        raise Rejected("The selected scenes contain no clips to place.")
    entries = [operation.output for operation in operations]
    revision = digest([identity(*tracks, *scenes), timelines, skipped, entries,
                       [(object_id(item.source), item.content) for item in operations]])
    return {"revision": revision, "placements": entries, "skipped": skipped,
            "warp_check": True, "playback_region_check": True}, operations


def _verify_copy(operation, before, result):
    after = _timeline(operation.track)
    key = object_id(result)
    new = after.pop(key, None)
    expected = operation.output
    if (new is None or key in before or before != after or new[0] != expected["name"]
            or not isclose(new[1], expected["start_beat"], rel_tol=0, abs_tol=1e-6)
            or not isclose(new[2], expected["end_beat"], rel_tol=0, abs_tol=1e-6)
            or not _matches_content(result, operation.content) or _content(operation.source) != operation.content):
        raise RuntimeError("Arrangement read-back differs from the verified source, span, or existing clips.")


def place_scenes(song, identity, sections, revision):
    preview, operations = placement_plan(song, identity, sections)
    if preview["revision"] != revision:
        raise Rejected("The Session or Arrangement changed. Preview the placement again.")
    return _copy_placements(song, operations)


def section_plan(song, identity, start, end, destination):
    if (not all(map(finite, (start, end, destination))) or not 0 <= start < end or destination < 0):
        raise Rejected("Choose finite nonnegative song beats and a source end after the start.")
    if song.is_playing or song.record_mode or song.session_record:
        raise Rejected("Stop playback and recording before duplicating an Arrangement section.")
    destination_end = destination + (end - start)
    if not finite(destination_end) or destination_end <= destination:
        raise Rejected("The section span cannot be represented at the destination beat.")
    if start < destination_end and destination < end:
        raise Rejected("Choose a destination section disjoint from the source section.")
    tracks = tuple(song.tracks)
    timelines, operations = {}, []
    for index, track in enumerate(tracks):
        timeline = _timeline(track)
        timelines[index] = timeline
        _check_overlap(track.name, (row[1:] for row in timeline.values()), destination, destination_end)
        for clip in track.arrangement_clips:
            if start < clip.end_time and clip.start_time < end:
                operations.append(_section_clip(song, track, index, clip, start, end, destination))
    if not operations:
        raise Rejected("The selected section contains no Arrangement clips.")
    entries = [operation.output for operation in operations]
    revision = digest([identity(*tracks), timelines, start, end, destination, entries,
                       [(object_id(item.source), item.content) for item in operations]])
    return {"revision": revision, "placements": entries, "source": [start, end],
            "destination": [destination, destination_end]}, operations


def _section_clip(song, track, index, clip, start, end, destination):
    left, right = clip.start_time, clip.end_time
    if left < start or right > end:
        raise Rejected(f"Source section cuts through clip {clip.name!r} on {track.name!r}.")
    if clip.has_envelopes or not isclose(_span(clip), right - left, rel_tol=0, abs_tol=1e-6):
        raise Rejected(f"Choose fully bounded source clips without clip envelopes. Check {clip.name!r}.")
    return _copy_placement(song, track, index, destination + (left - start), clip, right - left,
                           {"source_start_beat": left, "source_end_beat": right})


def preview_section(song, identity, start, end, destination):
    return section_plan(song, identity, start, end, destination)[0]


def duplicate_section(song, identity, start, end, destination, revision):
    preview, operations = section_plan(song, identity, start, end, destination)
    if preview["revision"] != revision:
        raise Rejected("The Arrangement or section changed. Preview the duplication again.")
    return _copy_placements(song, operations)


def _arrangement_source(song, track_index, track_name, start, end, destination):
    if not all(map(finite, (start, end, destination))) or not 0 <= start < end or destination < 0:
        raise Rejected("Choose finite nonnegative song beats and a source end after the start.")
    if song.is_playing or song.record_mode or song.session_record:
        raise Rejected("Stop playback and recording before editing an Arrangement clip.")
    track = at(song.tracks, track_index, "track")
    if track.name != track_name or track.is_frozen:
        raise Rejected("The selected track changed or is frozen.")
    clips = [clip for clip in track.arrangement_clips if (clip.start_time, clip.end_time) == (start, end)]
    if len(clips) != 1:
        raise Rejected("The source range must identify one whole Arrangement clip on the selected track.")
    return track, clips[0]


def _move_plan(song, identity, track_index, track_name, start, end, destination):
    track, clip = _arrangement_source(song, track_index, track_name, start, end, destination)
    if not callable(getattr(track, "delete_clip", None)):
        raise Rejected("The selected track cannot remove an Arrangement source clip.")
    operation = _section_clip(song, track, track_index, clip, start, end, destination)
    timeline = _timeline(track)
    _check_overlap(track.name, (row[1:] for row in timeline.values()), destination, operation.output["end_beat"])
    revision = digest([identity(track), timeline, operation.output, object_id(operation.source), operation.content])
    return {"revision": revision, "placements": [operation.output]}, operation, timeline


def preview_move(song, identity, target):
    return _move_plan(song, identity, *target)[0]


def move_clip(song, identity, target, revision):
    preview, operation, before = _move_plan(song, identity, *target)
    if preview["revision"] != revision:
        raise Rejected("The track, Arrangement or clip changed. Preview the move again.")
    output = operation.output
    phase = "copy"
    try:
        result = _submit_copy(song, operation, before)
        phase = "remove-source"
        copied = _timeline(operation.track)
        del copied[object_id(operation.source)]
        operation.track.delete_clip(operation.source)
        if _timeline(operation.track) != copied or not _matches_content(result, operation.content):
            raise RuntimeError("Live did not verify removal of the exact source and retention of the destination.")
    except Exception as error:
        return {"status": "placement_unverified", "completed": [], "phase": phase,
                "unresolved": output, "message": str(error)}
    return {"status": "verified", "completed": [output]}


def _trim_plan(song, identity, track_index, track_name, start, end, new_end):
    track, clip = _arrangement_source(song, track_index, track_name, start, end, new_end)
    if not start < new_end < end:
        raise Rejected("The new right edge must be strictly inside the source clip.")
    if not clip.is_midi_clip or not clip.looping or clip.has_envelopes:
        raise Rejected("Right-edge trimming requires a looped MIDI clip without clip envelopes.")
    if (clip.start_marker != clip.loop_start or clip.end_marker != clip.loop_end
            or not isclose(clip.loop_end - clip.loop_start, end - start, rel_tol=0, abs_tol=1e-6)):
        raise Rejected("Choose an Arrangement clip that covers one complete loop with matching playback markers.")
    timeline = _timeline(track)
    original = _trim_content(clip)
    output = {"track": track.name, "track_index": track_index + 1, "name": clip.name,
              "source_start_beat": start, "source_end_beat": end, "start_beat": start, "end_beat": new_end}
    revision = digest([identity(track, clip), timeline, output, original])
    return {"revision": revision, "placements": [output]}, track, clip, timeline, original


def _trim_content(clip):
    return tuple(getattr(clip, field) for field in REGION_FIELDS), sorted(
        note_record(note) for note in clip.get_all_notes_extended())


def preview_trim(song, identity, target):
    return _trim_plan(song, identity, *target)[0]


def trim_clip(song, identity, target, revision):
    preview, track, clip, before, original = _trim_plan(song, identity, *target)
    if preview["revision"] != revision:
        raise Rejected("The track, Arrangement or clip changed. Preview the trim again.")
    output = preview["placements"][0]
    marker = clip.loop_start + (output["end_beat"] - output["start_beat"])
    _, end_marker, _, loop_end, _ = original[0]
    try:
        song.begin_undo_step()
        try:
            # Live adopts the current loop extent as the right edge when Loop is disabled.
            clip.end_marker = marker
            clip.loop_end = marker
            clip.looping = False
            clip.looping = True
            clip.loop_end = loop_end
            clip.end_marker = end_marker
        finally:
            song.end_undo_step()
        before[object_id(clip)] = (output["name"], output["start_beat"], output["end_beat"])
        if _timeline(track) != before or _trim_content(clip) != original:
            raise RuntimeError("Live did not verify the right edge, original playback settings, and MIDI notes.")
    except Exception as error:
        return {"status": "placement_unverified", "completed": [], "phase": "trim",
                "unresolved": output, "message": str(error)}
    return {"status": "verified", "completed": [output]}


def _submit_copy(song, operation, before):
    start, end = operation.output["start_beat"], operation.output["end_beat"]
    _check_overlap(operation.output["track"], (row[1:] for row in before.values()), start, end)
    if ("tempo_bpm" in operation.output
            and _unwarped_tempo(song, operation.source, end - start) != operation.output["tempo_bpm"]):
        raise RuntimeError("The fixed Set tempo changed before copying an unwarped clip.")
    result = operation.track.duplicate_clip_to_arrangement(operation.source, start)
    _verify_copy(operation, before, result)
    return result


def _copy_placements(song, operations):
    completed = []
    for operation in operations:
        try:
            _submit_copy(song, operation, _timeline(operation.track))
        except Exception as error:
            return {"status": "placement_unverified", "completed": completed,
                    "unresolved": operation.output, "message": str(error)}
        completed.append(operation.output)
    return {"status": "verified", "completed": completed}
