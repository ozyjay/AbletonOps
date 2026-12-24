"""Bounce a Session loop in a disposable Project, restore Live, and analyze the WAV."""

from hashlib import file_digest
import json
from pathlib import Path
from shutil import disk_usage
from time import monotonic, sleep
from uuid import uuid4

from .audio_analysis import AudioAnalysisError, MAX_PROMPT_LENGTH, MODEL, analyze_audio
from .live_set_identity import SetPathError, open_bridge, require_saved_set_path
from .project_archive import ArchiveError, _copy, _directory, _manifest
from .render import RenderError, _number
from .render_windows import DialogError, WindowsLiveDialog
from .session_render import (
    _bounce_directory, _guard_set, _load, _one_loop, _state,
    plan_session_clip, publish_session_clip, verify_session_clip,
)
from .set_open import SetOpenError, _cold_launch_lock, apply_set_open, plan_set_open


DEFAULT_LISTEN_PROMPT = (
    "Describe two audible traits and suggest one lead patch, its register, and why it fits."
)
LIVE_ERRORS = (ArchiveError, DialogError, OSError, RenderError, SetOpenError, SetPathError)


def _digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def _record(path, data):
    with path.open("x", encoding="utf-8") as output:
        json.dump(data, output, indent=2)
    return path


def _check_window(adapter, path):
    try:
        state = adapter.session_window(path.stem)
    except DialogError as error:
        try:
            adapter.session_window(path.stem + "*")
        except DialogError:
            raise error from None
        raise RenderError("The open Set has unsaved changes. Resolve them in Live before listening.") from error
    if state["enabled"] != "True":
        raise RenderError("Close the current Live dialog before listening.")


def _original(root, track, scene, adapter):
    with open_bridge(RenderError) as bridge:
        path = bridge.saved_path()
        if not path.is_relative_to(root) or path.suffix.lower() != ".als":
            raise RenderError("Open a saved Live Set under the approved Project root.")
        _check_window(adapter, path)
        state = _state(bridge)
        positions = [index for index, item in enumerate(state["tracks"], 1) if item["name"] == track]
        if len(positions) != 1:
            raise RenderError("Choose an exact, unique track name in the open Set.")
        _one_loop(bridge.session_bounce_clip(positions[0], scene))
        require_saved_set_path(bridge, path)
    return path, _digest(path)


def _copy_project(original, digest, run):
    source = original.parent
    if run.is_relative_to(source):
        raise RenderError("Keep the listening output folder outside the source Project.")
    _bounce_directory({"path": str(original)})
    manifest = _manifest(source)
    if manifest["files"].get(original.name, {}).get("sha256") != digest:
        raise RenderError("The source Set changed before its Project could be copied.")
    if sum(file["size_bytes"] for file in manifest["files"].values()) > disk_usage(run).free:
        raise RenderError("Insufficient disk space to copy the source Project.")
    folder = run / "Project"
    folder.mkdir()
    _copy(source, folder, manifest)
    if _manifest(folder) != manifest or _manifest(source) != manifest:
        raise RenderError("The disposable Project differs from the source snapshot.")
    scratch = folder / f"AbletonOps Listen {run.name}.als"
    (folder / original.name).rename(scratch)
    return scratch


def _switch(source, target, root, log, record, adapter):
    _check_window(adapter, source)
    with open_bridge(RenderError) as bridge:
        require_saved_set_path(bridge, source)
        _state(bridge)
    adapter.focus_session_window(source.stem)
    plan = plan_set_open(root, target, log, from_set=source.stem, open_dialog=True)
    _record(record, plan)
    with open_bridge(RenderError) as bridge:
        require_saved_set_path(bridge, source)
    opened = apply_set_open(record, None, expected_plan_id=plan["id"])
    if opened["status"] != "open_observed":
        raise RenderError(opened.get("message", "Live did not confirm the requested Set switch."))
    with open_bridge(RenderError) as bridge:
        require_saved_set_path(bridge, target)
    return record


def _wait(read, seconds):
    deadline = monotonic() + seconds
    while True:
        try:
            return read()
        except LIVE_ERRORS:
            if monotonic() >= deadline:
                raise
        sleep(0.3)


def _bounce(scratch, track, scene, open_plan, run, adapter):
    adapter.focus_session_window(scratch.stem, show_session=True)
    with open_bridge(RenderError) as bridge:
        require_saved_set_path(bridge, scratch)
        bridge.select_session_slot(track, scene)
    plan = plan_session_clip(track, scene, run / "session.wav", open_plan)
    plan_path = _record(run / "bounce.json", plan)
    checked = _load(plan_path, plan["id"])
    with open_bridge(RenderError) as bridge:
        _guard_set(bridge, checked)
        state = _state(bridge)
        index = plan["track_index"]
        if (state["selected_clip"] != {"track_index": index, "scene": scene}
                or state["tracks"] != plan["tracks"] or state["scenes"] != plan["scenes"]
                or _number(state["tempo_bpm"]) != _number(plan["tempo_bpm"])
                or bridge.session_bounce_clip(index, scene) != plan["clip"]):
            raise RenderError("The disposable Session clip changed before Bounce.")
        adapter.bounce_session_slot(scratch.stem, index, scene)
    result = _wait(lambda: verify_session_clip(plan_path, plan["id"]), 25)
    _record(run / "receipt.json", result)
    return result


def _restore(original, digest, scratch, root, log, run, adapter):
    with open_bridge(RenderError) as bridge:
        active = bridge.saved_path()
    if active == original:
        if _digest(original) != digest:
            raise RenderError("The saved source Set changed during listening.")
        _check_window(adapter, original)
        return
    if active != scratch or _digest(original) != digest:
        raise RenderError("The active Set or saved source changed. Review Live before reopening the original.")
    try:
        _check_window(adapter, scratch)
    except LIVE_ERRORS:
        dirty = scratch.stem + "*"
        adapter.focus_session_window(dirty)
        with open_bridge(RenderError) as bridge:
            require_saved_set_path(bridge, scratch)
            adapter.save_session_copy(dirty)
        _wait(lambda: _check_window(adapter, scratch), 15)
    _switch(scratch, original, root, log, run / "restore.json", adapter)
    if _digest(original) != digest:
        raise RenderError("The restored Set differs from the original saved file.")


def listen_session(args, adapter):
    prompt = args.prompt
    question = f"Listen to the attached Session clip from track {args.track!r}, Scene {args.scene}. {prompt}"
    if not prompt.strip() or len(question) > MAX_PROMPT_LENGTH:
        raise RenderError("Supply a listening question of up to 4,000 characters.")
    _directory(args.root.absolute())
    _directory(args.output_root.absolute())
    root, output_root, log = (path.resolve(strict=True) for path in (args.root, args.output_root, args.log))
    with _cold_launch_lock("AbletonOps-session-listen.lock", "Another Session listening request is in progress."):
        original, digest = _original(root, args.track, args.scene, adapter)
        if output_root.is_relative_to(original.parent):
            raise RenderError("Keep the listening output folder outside the source Project.")
        run = output_root / uuid4().hex
        run.mkdir()
        scratch = _copy_project(original, digest, run)
        _record(run / "sets.json", {"original": str(original), "sha256": digest, "disposable": str(scratch)})
        try:
            if _digest(original) != digest:
                raise RenderError("The saved source changed before opening the disposable copy.")
            open_plan = _switch(original, scratch, run, log, run / "open.json", adapter)
            result = _bounce(scratch, args.track, args.scene, open_plan, run, adapter)
        except (LIVE_ERRORS + (KeyboardInterrupt,)) as error:
            try:
                _restore(original, digest, scratch, root, log, run, adapter)
            except LIVE_ERRORS as restore_error:
                return {"status": "restore_unverified", "original_set": str(original), "run": str(run),
                        "error": {"code": "restore_unverified", "message": str(restore_error), "cause": str(error)}}
            return {"status": "rejected", "original_set_restored": True, "run": str(run),
                    "error": {"code": "session_listen_failed", "message": str(error) or "Listening was interrupted."}}
        try:
            _restore(original, digest, scratch, root, log, run, adapter)
        except (LIVE_ERRORS + (KeyboardInterrupt,)) as error:
            return {"status": "restore_unverified", "original_set": str(original), "run": str(run),
                    "error": {"code": "restore_unverified", "message": str(error) or "Restoration was interrupted."}}
        if result["status"] == "source_observed":
            try:
                result = _wait(lambda: publish_session_clip(run / "receipt.json", result["receipt_id"]), 10)
            except LIVE_ERRORS as error:
                return {"status": "publish_unverified", "original_set_restored": True, "run": str(run),
                        "error": {"code": "publish_unverified", "message": str(error)}}
        wav = result["wav"]
    context = {"original_set": str(original), "original_set_restored": True,
               "track": args.track, "scene": args.scene, "wav": wav, "run": str(run)}
    try:
        analysis = analyze_audio(Path(wav["path"]), MODEL, question, wav["sha256"], require_audio=True)
    except AudioAnalysisError as error:
        return {"status": "analysis_failed", **context, "error": {"code": error.code, "message": str(error)}}
    return context | {"status": "analyzed", "analysis": analysis["analysis"], "model": analysis["model"]}


def session_listen_command(args):
    try:
        result = listen_session(args, WindowsLiveDialog())
    except LIVE_ERRORS as error:
        result = {"status": "rejected", "error": {"code": "session_listen_unavailable", "message": str(error)}}
    return result, int(result["status"] != "analyzed")
