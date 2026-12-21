"""Approve and verify a one-shot Live Clip drop into a blank Session track."""

from hashlib import sha256
import json
import math
from pathlib import Path
import sqlite3
from time import monotonic, sleep
from uuid import uuid4

from .library_index import open_index
from .live_clip_file import live_clip_file
from .live_set_identity import SetPathError, integration, open_bridge, require_saved_set_path
from .load_plan import LoadPlanError, indexed_load_asset
from .render_windows import DialogError, WindowsLiveDialog
from .set_open import SetOpenError, verify_set_open


ADAPTER = "windows_live_clip_drop"
VERSION = 1


def _id(plan):
    return sha256(json.dumps(plan, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _opened(open_plan):
    try:
        opened = verify_set_open(open_plan)
    except SetOpenError as error:
        raise LoadPlanError(str(error)) from error
    if opened["status"] != "open_observed":
        raise LoadPlanError("The supplied plan does not confirm the current saved Set.")
    return [opened["set"], opened["observation_id"]]


def _observe(bridge, opened, path, index, scene, *, read_back=False, kind="midi"):
    try:
        require_saved_set_path(bridge, Path(opened[0]))
    except SetPathError as error:
        raise LoadPlanError(str(error)) from error
    observer = getattr(bridge, "observe_live_clip", None)
    if not callable(observer):
        raise LoadPlanError("Install LiveControl with Live Clip support and re-stage its Remote Script hook.")
    api = integration(LoadPlanError)
    try:
        options = {} if kind == "midi" else {"kind": kind}
        evidence = observer(path, index, scene, read_back=read_back, **options)
    except api.LiveControlError as error:
        raise LoadPlanError(str(error)) from error
    if Path(evidence["path"]) != Path(opened[0]):
        raise LoadPlanError("The Set changed during Live Clip inspection.")
    return evidence


def _asset(config, root, relative_path):
    asset = indexed_load_asset(config, root, relative_path)
    if asset["type"] != "clip" or Path(asset["path"]).suffix.casefold() != ".alc":
        raise LoadPlanError("Choose an indexed .alc file.")
    return asset


def _ui_target(before):
    return before["source"] | {
        "track": before["track"], "scene": str(before["scene"]),
        "scene_offset": str(before["scene"] - 1),
    }


def plan_live_clip_load(config, root, relative_path, track, scene, set_open_plan):
    set_open_plan = set_open_plan.resolve(strict=True)
    opened = _opened(set_open_plan)
    asset = _asset(config, root, relative_path)
    path = Path(asset["path"])
    fingerprint, expected = live_clip_file(path)
    adapter = WindowsLiveDialog()
    with open_bridge(LoadPlanError) as bridge:
        tracks = bridge.inspect()["tracks"]
        indices = [index for index, item in enumerate(tracks, 1) if item["name"] == track]
        if len(indices) != 1:
            raise LoadPlanError("Choose the exact name of one Session track.")
        before = _observe(bridge, opened, path, indices[0], scene, kind=expected.get("kind", "midi"))
        if before["track"] != track:
            raise LoadPlanError("The target moved during Live Clip inspection.")
        try:
            window = adapter.observe_live_clip_drop(Path(opened[0]).stem, _ui_target(before))
        except DialogError as error:
            raise LoadPlanError(str(error)) from error
    if _opened(set_open_plan) != opened:
        raise LoadPlanError("The Set changed while planning the Live Clip drop.")
    plan = {"status": "preview", "version": VERSION, "adapter": ADAPTER, "nonce": uuid4().hex,
            "config": config.filename, "index": str(config.index), "root": root.name,
            "set_open_plan": str(set_open_plan), "opened": opened, "asset": asset, "asset_sha256": fingerprint,
            "expected": expected, "before": before, "window": window}
    return plan | {"id": _id(plan)}


def _approved(config, plan_path, expected_id):
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        identifier = plan.pop("id")
        if (identifier != expected_id or identifier != _id(plan) or plan["version"] != VERSION
                or plan["adapter"] != ADAPTER or plan["status"] != "preview"
                or (plan["config"], plan["index"]) != (config.filename, str(config.index))):
            raise ValueError
    except (OSError, AttributeError, KeyError, TypeError, ValueError) as error:
        raise LoadPlanError("Supply the unchanged approved Live Clip plan and its original library config.") from error
    _check_open(plan)
    asset = _asset(config, config.select(plan["root"])[0], plan["asset"]["relative_path"])
    path = Path(asset["path"])
    if (asset != plan["asset"] or live_clip_file(path) != (plan["asset_sha256"], plan["expected"])):
        raise LoadPlanError("The indexed Live Clip changed after approval.")
    return plan, path


def _check_open(plan):
    if _opened(Path(plan["set_open_plan"])) != plan["opened"]:
        raise LoadPlanError("The Set switched or reopened after the Live Clip preview.")


def _attempt(db, plan, identifier, *, reserve):
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS live_clip_attempts
                      (id TEXT PRIMARY KEY, set_path TEXT NOT NULL, status TEXT NOT NULL)""")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS live_clip_pending_set ON live_clip_attempts(set_path)
                      WHERE status = 'pending'""")
        if not reserve:
            return db.execute("SELECT status FROM live_clip_attempts WHERE id = ?", (identifier,)).fetchone()
        try:
            db.execute("INSERT INTO live_clip_attempts VALUES (?, ?, 'pending')",
                       (identifier, plan["opened"][0].casefold()))
        except sqlite3.IntegrityError as error:
            raise LoadPlanError("This plan was already attempted or the Set has an unresolved Live Clip drop.") from error


def _note_matches(actual, expected):
    return actual[0] == expected[0] and actual[4] is expected[4] and all(
        math.isclose(actual[index], expected[index], abs_tol=1e-6, rel_tol=0)
        for index in (1, 2, 3, 5, 6, 7))


def _readback_clip(clip, expected):
    if clip["name"] != expected["name"] or clip["bounds"] != expected["bounds"]:
        raise LoadPlanError("The observed clip name or playback bounds differ from the source Live Clip.")
    if expected.get("kind") == "audio":
        audio = clip.get("audio")
        if (not audio or Path(audio["file_path"]) != Path(expected["audio"]["file_path"])
                or any(audio.get(key) != value for key, value in expected["audio"].items() if key != "file_path")
                or not math.isclose(clip["gain"], 0.4, abs_tol=1e-6, rel_tol=0)):
            raise LoadPlanError("The observed WAV, warp state, pitch or gain differs from the source Live Clip.")
        return clip
    notes = clip.get("notes")
    if (notes is None or clip["length_beats"] != expected["length_beats"]
            or len(notes) != len(expected["notes"])
            or not all(_note_matches(*pair) for pair in zip(notes, expected["notes"]))):
        raise LoadPlanError("The observed MIDI notes or length differ from the source Live Clip.")
    return dict(clip, note_count=len(notes))


def _verified(plan, observed):
    before, expected = plan["before"], plan["expected"]
    if any(observed[key] != before[key] for key in ("session", "layout", "other_armed", "track_index", "scene")):
        raise LoadPlanError("Set structure, other slots, device chains or arm states changed during the drop.")
    clip = observed["clip"]
    if clip is None or not observed["occupied"]:
        raise LoadPlanError("The planned slot does not yet contain the Live Clip.")
    if observed["devices"] != expected["devices"]:
        raise LoadPlanError("The observed device chain differs from the source Live Clip.")
    return {"status": "verified", "track_index": observed["track_index"], "track": observed["track"],
            "scene": observed["scene"], "target_armed": observed["target_armed"],
            "clip": _readback_clip(clip, expected), "devices": observed["devices"]}


def _verify(bridge, db, plan, path, identifier, *, wait):
    before = plan["before"]
    deadline = monotonic() + wait
    while True:
        _check_open(plan)
        observed = _observe(bridge, plan["opened"], path, before["track_index"], before["scene"],
                            read_back=True, kind=plan["expected"].get("kind", "midi"))
        if observed["occupied"] or observed["layout"] != before["layout"] or monotonic() >= deadline:
            result = _verified(plan, observed)
            break
        sleep(0.2)
    _check_open(plan)
    if live_clip_file(path) != (plan["asset_sha256"], plan["expected"]):
        raise LoadPlanError("The source Live Clip or its media changed during read-back.")
    with db:
        db.execute("UPDATE live_clip_attempts SET status = 'verified' WHERE id = ?", (identifier,))
    return result | {"plan_id": identifier, "set_path": plan["opened"][0], "source": str(path)}


def _run(config, plan_path, identifier, *, apply):
    plan, path = _approved(config, plan_path, identifier)
    before = plan["before"]
    config.check_index_location()
    with (open_bridge(LoadPlanError) as bridge,
          open_index(config.index, writable=True, owner=config.filename, roots=config.roots) as db):
        if not apply:
            attempt = _attempt(db, plan, identifier, reserve=False)
            if attempt is None or attempt["status"] == "rejected":
                raise LoadPlanError("This Live Clip plan has no recorded dispatch to verify.")
            return _verify(bridge, db, plan, path, identifier, wait=0)
        if _attempt(db, plan, identifier, reserve=False) is not None:
            raise LoadPlanError("This Live Clip plan was already attempted. Use verify-live-clip-load.")
        if _observe(bridge, plan["opened"], path, before["track_index"], before["scene"],
                    kind=plan["expected"].get("kind", "midi")) != before:
            raise LoadPlanError("The Set, Browser source or destination changed after the Live Clip preview.")
        _check_open(plan)
        _attempt(db, plan, identifier, reserve=True)
        try:
            WindowsLiveDialog().dispatch_live_clip_drop(Path(plan["opened"][0]).stem, _ui_target(before), plan["window"])
        except DialogError as error:
            if not error.uncertain:
                with db:
                    db.execute("UPDATE live_clip_attempts SET status = 'rejected' WHERE id = ?", (identifier,))
                raise LoadPlanError(str(error)) from error
            return {"status": "dispatch_unknown", "plan_id": identifier, "reason": str(error)}
        except (OSError, KeyboardInterrupt):
            return {"status": "dispatch_unknown", "plan_id": identifier, "reason": "The drop was interrupted."}
        try:
            return _verify(bridge, db, plan, path, identifier, wait=3)
        except (LoadPlanError, OSError, sqlite3.Error, KeyboardInterrupt) as error:
            return {"status": "dispatch_unknown", "plan_id": identifier, "reason": str(error) or "Read-back was interrupted."}


def apply_live_clip_load(config, plan_path, identifier):
    return _run(config, plan_path, identifier, apply=True)


def verify_live_clip_load(config, plan_path, identifier):
    return _run(config, plan_path, identifier, apply=False)
