"""Review, dispatch once, and reconcile a Pack update download."""

from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

from .pack_status import DOWNLOAD_LABEL
from .render_windows import DialogError, WindowsLiveDialog


SESSION_FIELDS = ("window", "process", "started")
DOWNLOAD_STATES = {
    DOWNLOAD_LABEL: "available",
    ", press Enter to pause downloading": "downloading",
    ", press Enter to resume downloading": "paused",
    ", press Enter to install": "ready_to_install",
}


class PackDownloadError(Exception):
    pass


def _fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _offer_matches(pack, evidence):
    return (isinstance(pack, str) and bool(pack.strip()) and isinstance(evidence, dict)
            and set(evidence) == {*SESSION_FIELDS, "row", "label"}
            and all(isinstance(evidence[field], str) and evidence[field].isdigit() for field in SESSION_FIELDS)
            and isinstance(evidence["row"], str) and bool(evidence["row"])
            and evidence["label"] == pack + DOWNLOAD_LABEL)


def plan_pack_download(pack, adapter):
    evidence = adapter.preview_pack_download(pack)
    if not _offer_matches(pack, evidence):
        raise PackDownloadError("The Pack download offer could not be confirmed.")
    plan = {"version": 1, "operation": "pack-update-download", "status": "preview", "pack": pack,
            "nonce": uuid4().hex, "evidence": evidence}
    return plan | {"id": _fingerprint(plan)}


def _reviewed_plan(path, expected):
    try:
        plan = json.loads(path.read_text(encoding="utf-8-sig"))
        identifier = plan.pop("id")
        if (identifier == expected == _fingerprint(plan) and plan["version"] == 1
                and plan["operation"] == "pack-update-download" and plan["status"] == "preview"
                and _offer_matches(plan["pack"], plan["evidence"])):
            return plan
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        pass
    raise PackDownloadError("Supply the unchanged Pack download preview and its reviewed ID.")


def _database(create=False):
    root = Path(os.environ.get("LOCALAPPDATA", ""))
    if not root.is_absolute():
        raise PackDownloadError("Local application data is required to record Pack download attempts.")
    path = root / "AbletonOps" / "LiveOps" / "pack-downloads.sqlite3"
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
        return closing(sqlite3.connect(path))
    if not path.is_file():
        raise PackDownloadError("No local Pack download attempts have been recorded.")
    return closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True))


def _reserve(db, identifier, plan):
    evidence = plan["evidence"]
    offer = _fingerprint([*(evidence[field] for field in SESSION_FIELDS), plan["pack"]])
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS attempts
                      (id TEXT PRIMARY KEY, offer TEXT NOT NULL, status TEXT NOT NULL)""")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS pending_offer ON attempts(offer)
                      WHERE status IN ('pending', 'submitted', 'dispatch_unknown')""")
        try:
            db.execute("INSERT INTO attempts VALUES (?, ?, 'pending')", (identifier, offer))
        except sqlite3.IntegrityError as error:
            raise PackDownloadError("This plan was attempted or the Pack already has an unresolved download attempt.") from error


def _mark(db, identifier, status):
    with db:
        db.execute("UPDATE attempts SET status = ? WHERE id = ? AND status NOT IN ('verified', 'rejected')",
                   (status, identifier))


def apply_pack_download(plan, identifier, adapter):
    with _database(create=True) as db:
        _reserve(db, identifier, plan)
        try:
            reply = adapter.submit_pack_download(plan["pack"], plan["evidence"])
            status = "submitted" if reply == {"status": "submitted"} else "dispatch_unknown"
            reason = None if status == "submitted" else "unexpected_dispatch_reply"
        except DialogError as error:
            status = "dispatch_unknown" if error.uncertain else "rejected"
            reason = str(error)
        _mark(db, identifier, status)
    return {"status": status, "pack": plan["pack"], "plan_id": identifier, "reason": reason}


def _read_back(adapter, plan):
    try:
        observed = adapter.observe_pack_download()
        evidence = plan["evidence"]
        if observed["session"] != {field: evidence[field] for field in SESSION_FIELDS}:
            return {"download_state": "unknown", "reason": "live_window_changed"}
        labels = observed["groups"].get("updates", {}).get("labels", [])
        prefix = plan["pack"] + ","
        match = [label for label in labels if label == plan["pack"] or label.startswith(prefix)]
        if len(match) != 1:
            return {"download_state": "unknown", "reason": "exact_update_row_unobserved"}
        state = DOWNLOAD_STATES.get(match[0][len(plan["pack"]):], "unknown")
        return {"download_state": state, "label": match[0]}
    except DialogError as error:
        return {"download_state": "unknown", "reason": str(error)}
    except (AttributeError, KeyError, TypeError):
        return {"download_state": "unknown", "reason": "invalid_browser_evidence"}


def verify_pack_download(plan, identifier, adapter):
    with _database() as db:
        attempt = db.execute("SELECT status FROM attempts WHERE id = ?", (identifier,)).fetchone()
        if attempt is None or attempt[0] == "rejected":
            raise PackDownloadError("The exact review has no download attempt to verify.")
        result = _read_back(adapter, plan)
        verified = result["download_state"] in {"downloading", "paused", "ready_to_install"}
        if verified:
            _mark(db, identifier, "verified")
    return {"status": "verified" if verified else "unverified", "pack": plan["pack"],
            "plan_id": identifier, **result}


def pack_download_command(args, adapter=None):
    adapter = adapter if adapter is not None else WindowsLiveDialog()
    try:
        if args.action == "plan-pack-download":
            return plan_pack_download(args.pack, adapter), 0
        plan = _reviewed_plan(args.plan, args.expected_plan_id)
        apply = args.action == "apply-pack-download"
        operation = apply_pack_download if apply else verify_pack_download
        outcome = operation(plan, args.expected_plan_id, adapter)
        return outcome, int(outcome["status"] != ("submitted" if apply else "verified"))
    except (PackDownloadError, DialogError, OSError, sqlite3.Error) as error:
        return {"error": {"code": "pack_download_unavailable", "message": str(error)}}, 1
