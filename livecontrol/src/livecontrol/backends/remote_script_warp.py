"""Inspect and edit individual warp markers on a Session audio clip."""

from math import isclose

from .remote_script_common import REGION_FIELDS, Rejected, digest, finite, session_clip


def marker_pairs(clip):
    return sorted((marker.beat_time, marker.sample_time) for marker in clip.warp_markers)


def _read(song, identity, track_index, scene):
    track, clip = session_clip(song, track_index, scene)
    if not clip.is_audio_clip or not clip.warping:
        raise Rejected("Choose a warped Session audio clip.")
    markers = marker_pairs(clip)
    data = {"target": identity(track, song.scenes[scene], clip), "file_path": clip.file_path,
            "playback_region": {field: getattr(clip, field) for field in REGION_FIELDS}, "markers": markers}
    data["revision"] = digest(data)
    return track, clip, data


def read_warp_markers(song, identity, track, scene):
    return _read(song, identity, track, scene)[2]


def _new_marker(clip, markers, beat, sample):
    rate = clip.sample_rate
    frames = sample * rate
    if not finite(frames) or not 0 <= frames < clip.sample_length:
        raise Rejected("The marker must address a sample position within the audio file.")
    # Clip conversions use sample frames. A WarpMarker stores sample time in seconds.
    beat = clip.sample_to_beat_time(frames) if beat is None else beat
    sample_end = clip.sample_length / rate
    anchors = [*markers, (clip.sample_to_beat_time(clip.sample_length), sample_end)]
    for index, (left, right) in enumerate(zip(anchors, anchors[1:]), start=1):
        if left[0] < beat < right[0] and left[1] < sample < right[1]:
            return index, None, (beat, sample)
    raise Rejected("A new marker must be between the same neighboring beat and sample anchors.")


def _marker_change(clip, markers, action, beat, destination):
    if not finite(beat if action == "delete" else destination) or (beat is not None and not finite(beat)):
        raise Rejected("Supply finite marker beats and sample seconds.")
    if action == "add":
        return _new_marker(clip, markers, beat, destination)
    matches = [(index, marker) for index, marker in enumerate(markers[1:-1], 1) if marker[0] == beat]
    if len(matches) != 1:
        raise Rejected("Identify one interior warp marker at the exact beat.")
    index, original = matches[0]
    if action == "delete":
        return index, original, None
    if action == "move" and markers[index - 1][0] < destination < markers[index + 1][0]:
        return index, original, (destination, original[1])
    raise Rejected("Keep the new marker beat between its neighbors.")


def edit_warp_marker(song, identity, track, scene, action, beat, destination, revision=None):
    owner, clip, before = _read(song, identity, track, scene)
    # Live returns an auxiliary endpoint after the visible warp markers.
    # Its position can change when an editable marker changes the mapping.
    markers = before["markers"][:-1]
    index, original, replacement = _marker_change(clip, markers, action, beat, destination)
    result = {"revision": before["revision"], "file_path": before["file_path"], "index": index + 1,
              "before": _marker(original), "after": _marker(replacement)}
    if revision is None:
        return result
    if before["revision"] != revision or owner.is_frozen or clip.is_recording or clip.is_playing:
        raise Rejected("The clip or markers changed, or playback or recording is active. Read the markers again.")
    if replacement is None:
        clip.remove_warp_marker(original[0])
        expected = markers[:index] + markers[index + 1:]
    elif original is None:
        from Live.Clip import WarpMarker
        beat_time, sample_time = replacement
        clip.add_warp_marker(WarpMarker(sample_time, beat_time))
        expected = markers[:index] + [replacement] + markers[index:]
    else:
        if original != replacement:
            clip.move_warp_marker(original[0], replacement[0] - original[0])
        expected = markers[:index] + [replacement] + markers[index + 1:]
    observed = _read(song, identity, track, scene)[2]
    unchanged = all(observed[key] == before[key] for key in ("target", "file_path", "playback_region"))
    actual = observed["markers"][:-1]
    if not unchanged or len(actual) != len(expected) or not all(
            isclose(x, want_x, rel_tol=0, abs_tol=1e-6) and isclose(y, want_y, rel_tol=0, abs_tol=1e-6)
            for (x, y), (want_x, want_y) in zip(actual, expected)):
        return {"status": "warp_unverified", "markers": [_marker(marker) for marker in actual]}
    return {"status": "verified", "marker": None if replacement is None else _marker(actual[index])}


def _marker(values):
    return None if values is None else {"beat": values[0], "sample_seconds": values[1]}
