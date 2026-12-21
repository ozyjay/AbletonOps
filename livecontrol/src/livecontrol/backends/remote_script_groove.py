"""Read the Groove Pool and assign an existing groove without committing it to notes."""

from .remote_script_common import REGION_FIELDS, Rejected, digest, note_record, object_id, session_clip


def _pool(song):
    grooves = tuple(song.groove_pool.grooves)
    rows = [{"index": index, "name": groove.name, "base": int(groove.base),
             "quantization": groove.quantization_amount, "timing": groove.timing_amount,
             "random": groove.random_amount, "velocity": groove.velocity_amount}
            for index, groove in enumerate(grooves, 1)]
    return grooves, {"grooves": rows, "global_amount": song.groove_amount}


def groove_pool(song):
    return _pool(song)[1]


def _assignment(song, identity, track_index, scene, name):
    track, clip = session_clip(song, track_index, scene)
    if not clip.is_midi_clip:
        raise Rejected("Choose a Session MIDI clip.")
    grooves, pool = _pool(song)
    current = object_id(clip.groove) if clip.has_groove else None
    rows = {object_id(groove): row for groove, row in zip(grooves, pool["grooves"])}
    if current is not None and current not in rows:
        raise Rejected("The clip's current groove could not be resolved in the Groove Pool.")
    state = {"track": track.name, "track_index": track_index + 1, "scene": scene + 1,
             "clip_name": clip.name, "groove": rows.get(current)}
    if name is None:
        return state, clip, None, None, pool
    if song.is_playing or song.record_mode or song.session_record or track.is_frozen or clip.is_recording:
        raise Rejected("Stop playback and recording, and unfreeze the track before assigning a groove.")
    candidates = [groove for groove in grooves if groove.name == name]
    if len(candidates) != 1:
        raise Rejected("Choose one exact Groove Pool name from song grooves.")
    target = candidates[0]
    contents = _contents(clip)
    revision = digest([identity(track, song.scenes[scene], clip, *grooves), pool, state, name, contents])
    return {**state, "after": rows[object_id(target)], "revision": revision}, clip, target, contents, pool


def _contents(clip):
    return ([getattr(clip, field) for field in REGION_FIELDS],
            sorted(note_record(note) for note in clip.get_all_notes_extended()))


def preview_groove(song, identity, track, scene, name):
    return _assignment(song, identity, track, scene, name)[0]


def assign_groove(song, identity, track, scene, name, revision):
    plan, clip, target, contents, pool = _assignment(song, identity, track, scene, name)
    if target is None or plan["revision"] != revision:
        raise Rejected("The clip, Groove Pool or selected groove changed. Preview the assignment again.")
    clip.groove = target
    if (not clip.has_groove or object_id(clip.groove) != object_id(target)
            or _contents(clip) != contents or groove_pool(song) != pool):
        return {"status": "unverified"}
    return {"status": "verified", "groove": plan["after"]}
