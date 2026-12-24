"""Plan a native Session bounce and publish the resulting one-loop WAV."""

from decimal import Decimal
from hashlib import file_digest
import json
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile
import wave

from .audio_analysis import MAX_DURATION_SECONDS, MAX_WAV_BYTES
from .filesystem import is_link, linked_directory_component
from .live_set_identity import open_bridge
from .render import RenderError, _destination, _fingerprint, _number
from .stem_render import _guard_set, _opened


MODE = "session-clip-bounce"


def _bounce_directory(opened):
    project = Path(opened["path"]).parent
    if not (project / "Ableton Project Info").is_dir():
        raise RenderError("Use a disposable Set saved at the root of an Ableton Project.")
    directory = project / "Samples" / "Processed" / "Bounce"
    for component in (project, project / "Samples", directory.parent, directory):
        try:
            linked = linked_directory_component(component)
        except FileNotFoundError:
            break
        if linked:
            raise RenderError("Use a Project with an unlinked Bounce folder.")
    return directory


def _state(bridge):
    observe = getattr(bridge, "session_bounce_state", None)
    if observe is None:
        raise RenderError("Install a LiveControl build with Session bounce inspection.")
    state = observe()
    if state["transport"]["is_playing"]:
        raise RenderError("Stop Live transport before planning or verifying the Session bounce.")
    return state


def _one_loop(clip):
    region = clip["playback_region"]
    end = _number(region["loop_end"])
    if (clip["muted"] or not region["looping"] or not end or region["start_marker"] != 0
            or region["loop_start"] != 0 or region["end_marker"] != end
            or (clip["kind"] == "audio" and not clip["warping"])):
        raise RenderError("Choose an active MIDI or warped audio clip with a full loop starting at zero.")
    return end


def plan_session_clip(track, scene, output, open_plan):
    output = _destination(output, fresh=True)
    open_plan = open_plan.resolve(strict=True)
    opened = _opened(open_plan)
    bounce = _bounce_directory(opened)
    plan = {"schema": 1, "mode": MODE, "set_open_plan": str(open_plan), "opened": opened,
            "track": track, "scene": scene, "output": str(output)}
    with open_bridge(RenderError) as bridge:
        _guard_set(bridge, plan)
        state = _state(bridge)
        positions = [index for index, item in enumerate(state["tracks"], 1) if item["name"] == track]
        if len(positions) != 1 or state["selected_clip"] != {"track_index": positions[0], "scene": scene}:
            raise RenderError("Select only the exact requested Session clip before planning.")
        index = positions[0]
        clip = bridge.session_bounce_clip(index, scene)
        beats = _one_loop(clip)
        tempo = _number(state["tempo_bpm"])
        if not tempo or beats * 60 / tempo > MAX_DURATION_SECONDS:
            raise RenderError("Choose a loop that renders in at most 30 seconds at the current tempo.")
        _guard_set(bridge, plan)
        if _state(bridge) != state:
            raise RenderError("The Set changed during preview.")
    plan |= {"track_index": index, "clip": clip, "length_beats": str(beats), "tempo_bpm": str(tempo),
             "tracks": state["tracks"], "scenes": state["scenes"],
             "existing_bounces": sorted(path.name for path in bounce.iterdir()) if bounce.is_dir() else []}
    return plan | {"status": "planned", "id": _fingerprint(plan),
                   "handoff": "In the disposable Set, show Session View and select only this clip. "
                              "Use Bounce to New Track (Ctrl+B) once. Then run verify-session-clip."}


def _load(path, expected_id):
    try:
        plan = json.loads(path.read_text(encoding="utf-8-sig"))
        identifier = plan.pop("id")
        plan.pop("status")
        plan.pop("handoff")
        if (plan["schema"], plan["mode"], identifier) != (1, MODE, expected_id) or _fingerprint(plan) != identifier:
            raise RenderError("Supply the unchanged Session bounce plan and its exact reviewed ID.")
    except (KeyError, AttributeError, ValueError, TypeError) as error:
        raise RenderError("Read a valid LiveOps Session bounce plan.") from error
    return plan


def _observe_bounce(bridge, plan):
    _guard_set(bridge, plan)
    state = _state(bridge)
    tracks = state["tracks"]
    index = plan["track_index"]
    before, after = plan["tracks"], tracks[:index] + tracks[index + 1:]
    if (len(tracks) != len(before) + 1 or not _same_surviving_tracks(before, after, index)
            or state["scenes"] != plan["scenes"] or _number(state["tempo_bpm"]) != _number(plan["tempo_bpm"])):
        raise RenderError("Expected exactly one new track below the source with the same Session layout and tempo.")
    destination = tracks[index]
    scene = plan["scene"]
    if destination["has_midi_input"] or [slot["scene"] for slot in destination["slots"] if slot["has_clip"]] != [scene]:
        raise RenderError("The new audio track must contain only the requested Session slot.")
    source = bridge.session_bounce_clip(index, scene)
    if source != plan["clip"] | {"muted": True}:
        raise RenderError("The source clip differs from the preview or Live did not deactivate it after bounce.")
    clip = bridge.session_bounce_clip(index + 1, scene)
    region = clip["playback_region"]
    if clip["kind"] != "audio" or clip["muted"] or region["start_marker"] != 0:
        raise RenderError("Expected an active bounced audio clip starting at the beginning of its WAV.")
    _guard_set(bridge, plan)
    if _state(bridge) != state:
        raise RenderError("The Set changed during bounce verification.")
    return clip, destination["name"]


def _same_surviving_tracks(before, after, insertion_index):
    # Live's default track names include their position, which shifts after insertion.
    for index, (old, new) in enumerate(zip(before, after), 1):
        if old == new:
            continue
        prefix = f"{index}-"
        if (index <= insertion_index or not old["name"].startswith(prefix)
                or old | {"name": f"{index + 1}-{old['name'][len(prefix):]}"} != new):
            return False
    return True


def _loop_pass(clip, length):
    region = clip["playback_region"]
    if region["end_marker"] == length and (
        not region["looping"] or (region["loop_start"], region["loop_end"]) == (0, length)
    ):
        return 0
    if (clip.get("warping") and region["looping"] and region["end_marker"] == length * 2
            and (region["loop_start"], region["loop_end"]) == (length, length * 2)):
        return 1
    raise RenderError("The bounced clip must expose one source loop, or a second pass marked as its loop.")


def _write_loop(path, staged, clip, plan):
    try:
        with wave.open(str(path), "rb") as stream:
            rate, frames = stream.getframerate(), stream.getnframes()
            channels, width = stream.getnchannels(), stream.getsampwidth()
            length = Decimal(plan["length_beats"])
            pass_index = _loop_pass(clip, length)
            expected = length * rate * 60 / Decimal(plan["tempo_bpm"])
            first = round(expected * pass_index)
            count = frames - first
            if (rate <= 0 or not 0 < count <= MAX_DURATION_SECONDS * rate or channels not in (1, 2)
                    or abs(expected * (pass_index + 1) - frames) > 1 or clip["sample_length"] != frames):
                raise RenderError("The WAV frame count must match the clip and complete source loop passes.")
            stream.setpos(first)
            payload = stream.readframes(count)
            if len(payload) != count * channels * width:
                raise RenderError("The bounced WAV is incomplete.")
            with wave.open(staged, "wb") as target:
                target.setparams(stream.getparams()._replace(nframes=count))
                target.setformat(stream.getformat())
                target.writeframes(payload)
    except (EOFError, ValueError, RuntimeError, wave.Error) as error:
        raise RenderError(f"Invalid bounced WAV: {error}") from error
    return {"frames": count, "sample_rate": rate, "channels": channels, "source_frame_offset": first,
            "bit_depth": width * 8, "duration_seconds": count / rate}


def _source_identity(path):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or is_link(before):
        raise RenderError("Expected an ordinary Live-authored bounce WAV.")
    if before.st_size > 2 * MAX_WAV_BYTES:
        raise RenderError("The bounced WAV exceeds the limit for two analysis passes.")
    return [before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns]


def _publish(path, output, clip, plan, expected_identity):
    if _source_identity(path) != expected_identity:
        raise RenderError("The bounced WAV differs from the verified Session reference.")
    temporary = None
    try:
        with NamedTemporaryFile(dir=output.parent, suffix=".wav", delete=False) as handle:
            temporary = Path(handle.name)
            wav = _write_loop(path, handle, clip, plan)
        if _source_identity(path) != expected_identity:
            raise RenderError("The bounced WAV changed while copying.")
        if temporary.stat().st_size > MAX_WAV_BYTES:
            raise RenderError("The exported loop exceeds the 24 MiB analysis limit.")
        with temporary.open("rb") as staged:
            digest = file_digest(staged, "sha256").hexdigest()
        os.link(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink()
    return wav | {"path": str(output), "sha256": digest}


def verify_session_clip(plan_path, expected_id):
    plan = _load(plan_path, expected_id)
    output = _destination(plan["output"], fresh=True)
    bounce = _bounce_directory(plan["opened"])
    with open_bridge(RenderError) as bridge:
        clip, track = _observe_bounce(bridge, plan)
        path = Path(clip["file_path"])
        if (path.parent != bounce or path.suffix.lower() != ".wav" or not path.is_absolute()
                or path.name.casefold() in {name.casefold() for name in plan["existing_bounces"]}):
            raise RenderError("The clip must reference a new WAV from the disposable Project's Bounce folder.")
        identity = _source_identity(path)
        provenance = {"plan_id": expected_id, "track": plan["track"], "scene": plan["scene"],
                      "bounced_track": track}
        receipt = {"schema": 1, "mode": MODE, "provenance": provenance, "opened": plan["opened"],
                   "output": str(output), "source": str(path), "source_identity": identity, "clip": clip,
                   "length_beats": plan["length_beats"], "tempo_bpm": plan["tempo_bpm"]}
        try:
            wav = _publish(path, output, clip, plan, identity)
        except PermissionError as error:
            if not error.filename or Path(error.filename) != path:
                raise
            return {"status": "source_observed", **provenance, "receipt": receipt,
                    "receipt_id": _fingerprint(receipt),
                    "message": "The WAV could not be copied while Live is open. Save the disposable Set, "
                               "close it to release the WAV, then use publish-session-clip with this receipt."}
    return {"status": "verified_output", **provenance, "wav": wav}


def publish_session_clip(receipt_path, expected_id):
    try:
        result = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
        receipt = result["receipt"]
        if ((receipt["schema"], receipt["mode"]) != (1, MODE)
                or result["receipt_id"] != expected_id or _fingerprint(receipt) != expected_id):
            raise RenderError("Supply the unchanged Session bounce receipt and its exact ID.")
        output = _destination(receipt["output"], fresh=True)
        source = Path(receipt["source"])
        if source.parent != _bounce_directory(receipt["opened"]) or source.suffix.lower() != ".wav":
            raise RenderError("The receipt must reference a WAV in the disposable Project's Bounce folder.")
        observed = receipt["source_identity"]
        released = _source_identity(source)
        # Live can trim preallocated space when it closes the file. Bind the receipt
        # to the same file and then check the completed WAV and its exact frame count.
        if released != observed and not (released[:2] == observed[:2] and released[2] < observed[2]):
            raise RenderError("The bounced WAV differs from the verified Session reference.")
        wav = _publish(source, output, receipt["clip"], receipt, released)
    except (KeyError, AttributeError, ValueError, TypeError) as error:
        raise RenderError("Read a valid LiveOps Session bounce receipt.") from error
    return {"status": "verified_output", **receipt["provenance"], "wav": wav}
