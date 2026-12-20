"""Bind a catalogue result to an approved, one-shot device append."""

from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from .browser_index import open_browser_index, search_browser
from .browser_library import BrowserUnavailable, live_catalogue_item
from .live_set_identity import SetPathError, open_bridge, require_saved_set_path
from .load_plan import LoadPlanError
from .set_open import SetOpenError, verify_set_open


PLAN_VERSION = 1
ADAPTER = "livecontrol_native_insert"
BROWSER_ADAPTER = "livecontrol_browser_load"


def _fingerprint(plan):
    return sha256(json.dumps(plan, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _opened(open_plan):
    try:
        opened = verify_set_open(open_plan)
    except SetOpenError as error:
        raise LoadPlanError(str(error)) from error
    if opened["status"] != "open_observed":
        raise LoadPlanError("The supplied plan does not confirm the open Set.")
    return opened["set"], opened["observation_id"]


def _require_set(bridge, path):
    try:
        require_saved_set_path(bridge, Path(path))
    except SetPathError as error:
        raise LoadPlanError(str(error)) from error


def _catalogue_item(config, profile, catalogue_id, adapter):
    scope = None if adapter == BROWSER_ADAPTER else "instruments"
    matches = search_browser(config, profile, scope=scope, item_id=catalogue_id, limit=2)["matches"]
    if len(matches) != 1 or not matches[0]["source_key"] or (scope and matches[0]["kind"] != "instrument"):
        raise LoadPlanError("Choose an exact resource from the Browser catalogue for this load route.")
    return matches[0]


def _live_item(bridge, entry):
    try:
        item, _ = live_catalogue_item(bridge, entry)
    except BrowserUnavailable as error:
        raise LoadPlanError(str(error)) from error
    return item["id"]


def _preview_device(bridge, adapter, item_id, track):
    method = "browser_load_preview" if adapter == BROWSER_ADAPTER else "native_load_preview"
    preview = getattr(bridge, method, None)
    if not callable(preview):
        raise LoadPlanError("Install LiveControl with the requested device loading support.")
    return preview(item_id, track)


def plan_native_insert(config, profile, catalogue_id, track, set_open_plan, *, adapter=ADAPTER):
    set_open_plan = set_open_plan.resolve(strict=True)
    identity = _opened(set_open_plan)
    resource = _catalogue_item(config, profile, catalogue_id, adapter)
    with open_bridge(LoadPlanError) as bridge:
        _require_set(bridge, identity[0])
        preview = _preview_device(bridge, adapter, _live_item(bridge, resource), track)
    if _opened(set_open_plan) != identity or preview.get("before", {}).get("path") != identity[0]:
        raise LoadPlanError("The Set changed while planning native insertion.")
    plan = {"version": PLAN_VERSION, "adapter": adapter, "status": "preview", "nonce": uuid4().hex,
            "config_index": str(config.index), "config_filename": config.filename, "profile": profile,
            "set_open_plan": str(set_open_plan), "set_path": identity[0], "set_observation": identity[1],
            "catalogue_id": catalogue_id, "destination": {"track": track, "placement": "append"},
            "selection_effect": "Live can select the destination track and appended device.",
            "preview": preview}
    return plan | {"id": _fingerprint(plan)}


def _load(plan_path, expected, config, adapter):
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        identifier = plan.pop("id")
        if (identifier != expected or identifier != _fingerprint(plan) or plan["version"] != PLAN_VERSION
                or plan["adapter"] != adapter or plan["status"] != "preview"
                or (plan["config_index"], plan["config_filename"]) != (str(config.index), config.filename)):
            raise ValueError
        return plan
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise LoadPlanError("Supply the unchanged approved device append plan and its original library config.") from error


def _check_open_plan(plan):
    if _opened(Path(plan["set_open_plan"])) != (plan["set_path"], plan["set_observation"]):
        raise LoadPlanError("The Set was switched or reopened after the native insertion preview.")


def _reserve(db, plan, identifier):
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS browser_native_attempts (
                        id TEXT PRIMARY KEY, set_path TEXT NOT NULL, status TEXT NOT NULL, submitted_device INTEGER)""")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS browser_native_pending_set
                      ON browser_native_attempts(set_path) WHERE status != 'verified' AND status != 'rejected'""")
        try:
            db.execute("INSERT INTO browser_native_attempts VALUES (?, ?, 'pending', NULL)",
                       (identifier, str(Path(plan["set_path"])).casefold()))
        except sqlite3.IntegrityError as error:
            raise LoadPlanError("This plan was attempted, or an earlier native insertion still needs verification.") from error


def _mark(db, identifier, status, identity=None):
    with db:
        db.execute("""UPDATE browser_native_attempts SET status = ?, submitted_device = COALESCE(?, submitted_device)
                      WHERE id = ? AND status NOT IN ('rejected', 'verified')""", (status, identity, identifier))


def recorded_device_attempt(db, identifier):
    has_ledger = db.execute("SELECT 1 FROM sqlite_schema WHERE name = 'browser_native_attempts'").fetchone()
    return db.execute("SELECT status, submitted_device FROM browser_native_attempts WHERE id = ?",
                      (identifier,)).fetchone() if has_ledger else None


def apply_native_insert(config, plan_path, expected, *, adapter=ADAPTER):
    plan = _load(plan_path, expected, config, adapter)
    config.check_index_location()
    _check_open_plan(plan)
    resource = _catalogue_item(config, plan["profile"], plan["catalogue_id"], adapter)
    preview = plan["preview"]
    if (resource["name"], resource["source_key"]) != (preview["item"]["name"], preview["item"]["source_key"]):
        raise LoadPlanError("The catalogue identity changed after the preview.")
    with open_bridge(LoadPlanError) as bridge, open_browser_index(config, writable=True) as db:
        _require_set(bridge, plan["set_path"])
        fresh = _preview_device(bridge, adapter, preview["item"]["id"], plan["destination"]["track"])
        if fresh != preview:
            raise LoadPlanError("Live no longer matches the device append preview.")
        _check_open_plan(plan)
        _reserve(db, plan, expected)
        result = bridge.native_load_submit(expected, preview)
        status = result["status"] if result.get("status") in {"submitted", "rejected"} else "dispatch_unknown"
        _mark(db, expected, status, result.get("submitted_device"))
    return result | {"status": status, "plan_id": expected}


def verify_native_insert(config, plan_path, expected, *, adapter=ADAPTER):
    plan = _load(plan_path, expected, config, adapter)
    config.check_index_location()
    _check_open_plan(plan)
    with open_bridge(LoadPlanError) as bridge, open_browser_index(config, writable=True) as db:
        _require_set(bridge, plan["set_path"])
        attempt = recorded_device_attempt(db, expected)
        if attempt is None or attempt["status"] == "rejected":
            raise LoadPlanError("The exact plan has no recorded dispatch attempt to verify.")
        observed = bridge.native_load_observe(expected, plan["preview"])
        _check_open_plan(plan)
        if observed.get("status") == "verified":
            identity = observed["device"]["id"]
            if attempt["submitted_device"] is not None and attempt["submitted_device"] != identity:
                return {"status": "unverified", "plan_id": expected, "reason": "submitted_device_identity_changed"}
            _mark(db, expected, "verified", identity)
    return observed | {"plan_id": expected}
