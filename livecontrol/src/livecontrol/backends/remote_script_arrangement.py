"""Plan and verify native Session-to-Arrangement clip copies inside Live."""

from math import isclose
from typing import NamedTuple

from .remote_script_warp import marker_pairs
from .remote_script_common import REGION_FIELDS, Rejected, at, digest, finite, note_record, object_id


class Placement(NamedTuple):
    track: object
    source: object
    content: tuple
    output: dict


def _timeline(track):
    return {object_id(clip): (clip.name, clip.start_time, clip.end_time) for clip in track.arrangement_clips}


def _content(clip):
    region = tuple(getattr(clip, field) for field in REGION_FIELDS)
    if clip.is_midi_clip:
        return digest(sorted(note_record(note)[1:] for note in clip.get_all_notes_extended())), region, ()
    properties = [clip.file_path, clip.warping, clip.gain, clip.pitch_coarse, clip.pitch_fine]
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


def _span(clip):
    if clip.is_audio_clip and not clip.warping:
        raise Rejected("Scene placement requires warped audio or MIDI clips so the planned span is in song beats.")
    if clip.looping and clip.start_marker != clip.loop_start:
        raise Rejected("A looped source must start at its loop start to preview one loop at the destination.")
    if not finite(clip.length) or clip.length <= 0:
        raise Rejected("The source clip has no usable beat span.")
    return clip.length


def _check_overlap(track_name, ranges, start, end):
    if any(start < existing_end and existing_start < end for existing_start, existing_end in ranges):
        raise Rejected(f"The planned span {start:g} to {end:g} overlaps a clip on {track_name!r}.")


def _operation(track, index, scene, scene_index, start, clip):
    if track.is_frozen or not callable(getattr(track, "duplicate_clip_to_arrangement", None)):
        raise Rejected(f"Track {track.name!r} cannot receive a native Arrangement copy.")
    end = start + _span(clip)
    if not finite(end) or end <= start:
        raise Rejected("The clip span cannot be represented at the destination beat.")
    output = {"track": track.name, "track_index": index + 1, "scene": scene_index + 1,
              "scene_name": scene.name, "name": clip.name, "start_beat": start, "end_beat": end}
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
            operation = _operation(track, index, scene, scene_index, start, slot.clip)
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
            or not isclose(new[1], expected["start_beat"], abs_tol=1e-6)
            or not isclose(new[2], expected["end_beat"], abs_tol=1e-6)
            or not _matches_content(result, operation.content) or _content(operation.source) != operation.content):
        raise RuntimeError("Arrangement read-back differs from the verified source, span, or existing clips.")


def place_scenes(song, identity, sections, revision):
    preview, operations = placement_plan(song, identity, sections)
    if preview["revision"] != revision:
        raise Rejected("The Session or Arrangement changed. Preview the placement again.")
    completed = []
    for operation in operations:
        try:
            before = _timeline(operation.track)
            start, end = operation.output["start_beat"], operation.output["end_beat"]
            _check_overlap(operation.output["track"], (row[1:] for row in before.values()), start, end)
            result = operation.track.duplicate_clip_to_arrangement(operation.source, start)
            _verify_copy(operation, before, result)
        except Exception as error:
            return {"status": "placement_unverified", "completed": completed,
                    "unresolved": operation.output, "message": str(error)}
        completed.append(operation.output)
    return {"status": "verified", "completed": completed}
