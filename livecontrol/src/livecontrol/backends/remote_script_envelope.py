"""Read and edit one Session parameter envelope using Live's event API."""

from math import isclose

from .remote_script_common import REGION_FIELDS, Rejected, at, digest, finite, session_clip


def _event(event):
    curve = event.control_coefficients
    return {"beat": event.time, "stored_value": event.value,
            "curve": {field: getattr(curve, field) for field in ("x1", "y1", "x2", "y2")}}


def _points(envelope, bounds):
    if envelope is None:
        return []
    if not callable(getattr(envelope, "events_in_range", None)):
        raise Rejected("Live does not expose Session envelope events.")
    # The Remote Script API rejects an unbounded interval. Observe events across
    # the playback markers and clip loop.
    start = min(0, bounds["start_marker"], bounds["loop_start"])
    end = max(bounds["end_marker"], bounds["loop_end"])
    return sorted((_event(event) for event in envelope.events_in_range(start, end)), key=lambda point: point["beat"])


def _lane(song, identity, track_index, scene, device, parameter, samples):
    track, clip = session_clip(song, track_index, scene)
    if clip.is_audio_clip and not clip.warping:
        raise Rejected("Envelope positions require MIDI or warped audio clip beats.")
    if device is None:
        control = track.mixer_device.volume
    else:
        target = at(track.devices, device, "device")
        control = at(target.parameters, parameter, "parameter")
    if not callable(getattr(clip, "automation_envelope", None)):
        raise Rejected("Live does not expose Session clip automation envelopes.")
    envelope = clip.automation_envelope(control)
    bounds = {field: getattr(clip, field) for field in REGION_FIELDS}
    snapshot = {"target": identity(track, song.scenes[scene], clip, control), "track": track.name,
                "scene": scene + 1, "parameter": control.name,
                "min": control.min, "max": control.max, "quantized": bool(control.is_quantized),
                "bounds": bounds, "exists": envelope is not None, "points": _points(envelope, bounds)}
    snapshot["revision"] = digest(snapshot)
    if samples:
        if any(not finite(beat) or not bounds["start_marker"] <= beat <= bounds["end_marker"] for beat in samples):
            raise Rejected("Sample beats must lie within the clip playback markers.")
        snapshot["samples"] = [{"beat": beat, "value": None if envelope is None else envelope.value_at_time(beat)}
                               for beat in samples]
    return track, clip, control, envelope, snapshot


def read_envelope(song, identity, track, scene, device, parameter, samples=()):
    return _lane(song, identity, track, scene, device, parameter, samples)[4]


def _validate_point(snapshot, start, end, beat, value):
    bounds = snapshot["bounds"]
    if (not all(map(finite, (start, end, beat, value)))
            or not bounds["start_marker"] <= start < beat < end <= bounds["end_marker"]):
        raise Rejected("The point must lie strictly between the range boundaries within the playback markers.")
    if not snapshot["min"] <= value <= snapshot["max"] or snapshot["quantized"]:
        raise Rejected("Choose a continuous parameter and a value in its native range.")
    matches = [point for point in snapshot["points"] if point["beat"] == beat]
    if len(matches) > 1:
        raise Rejected("More than one envelope event already occupies the requested beat.")
    return matches[0] if matches else None


def _replace_window(others, start, end, beat):
    left = max((point["beat"] for point in others if start < point["beat"] < beat), default=start)
    right = min((point["beat"] for point in others if beat < point["beat"] < end), default=end)
    window = beat - (beat - left) / 2, beat + (right - beat) / 2
    if not left < window[0] <= beat < window[1] < right:
        raise Rejected("Live cannot isolate the target event from its neighbors at this beat resolution.")
    return window


def _write_event(song, clip, control, envelope, event, bounds, others, window):
    song.begin_undo_step()
    try:
        if envelope is None:
            envelope = clip.create_automation_envelope(control)
        if window is not None:
            envelope.delete_events_in_range(*window)
            after_delete = _points(envelope, bounds)
            if after_delete != others:
                return {"status": "envelope_unverified", "unresolved": "remove_point", "points": after_delete}
        envelope.create_event(event)
    finally:
        song.end_undo_step()
    return None


def envelope_point(song, identity, address, start, end, beat, value, revision=None):
    track, clip, control, envelope, snapshot = _lane(song, identity, *address, ())
    old = _validate_point(snapshot, start, end, beat, value)
    before = None if old is None else {**old, "value": envelope.value_at_time(beat)}
    if revision is None:
        return {"revision": snapshot["revision"], "before": before, "beat": beat, "value": value,
                "range": [start, end], "track": track.name, "scene": snapshot["scene"],
                "parameter": control.name, "creates_envelope": envelope is None}
    if snapshot["revision"] != revision or track.is_frozen or clip.is_recording or clip.is_overdubbing:
        raise Rejected("The envelope changed or its clip is recording or frozen. Preview again.")
    if before is not None and isclose(before["value"], value, abs_tol=1e-6):
        return {"status": "verified", "point": before}

    # Load Live's event types only in the installed host, immediately before writing.
    from Live.Envelope import EnvelopeEvent, EnvelopeEventControlCoefficients

    event = (EnvelopeEvent(beat, value) if old is None else
             EnvelopeEvent(beat, value, EnvelopeEventControlCoefficients(**old["curve"])))
    others = [point for point in snapshot["points"] if point["beat"] != beat]
    window = None if old is None else _replace_window(others, start, end, beat)
    partial = _write_event(song, clip, control, envelope, event, snapshot["bounds"], others, window)
    if partial is not None:
        return partial
    observed = clip.automation_envelope(control)
    after = _points(observed, snapshot["bounds"])
    updated = [point for point in after if point["beat"] == beat]
    sampled = observed.value_at_time(beat)
    if ([point for point in after if point["beat"] != beat] != others or len(updated) != 1
            or not isclose(sampled, value, abs_tol=1e-6)
            or (old is not None and updated[0]["curve"] != old["curve"])):
        return {"status": "envelope_unverified", "points": after}
    return {"status": "verified", "point": {**updated[0], "value": sampled}}
