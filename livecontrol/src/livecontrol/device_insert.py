"""Guarded native instrument insertion without a persistent Browser catalogue."""

from uuid import uuid4

from .backends.remote_script_common import digest
from .backends.remote_script_discovery import PAGE_LIMIT
from .errors import LiveControlError


PLAN_VERSION = 1
OPERATION = "livecontrol.device.insert"


def _instrument_id(backend, name):
    page = backend.browser_page(scope="instruments", limit=PAGE_LIMIT)
    matches = []
    while True:
        matches.extend(item for item in page["items"] if item["name"] == name)
        if page["cursor"] is None:
            break
        page = backend.browser_page(cursor=page["cursor"])
    if page["coverage"] != "complete":
        raise LiveControlError("browser_incomplete", "Read a complete Instruments branch before planning an append.",
                               reason=page["reason"])
    if len(matches) != 1 or not matches[0]["has_exact_reference"]:
        raise LiveControlError("instrument_unresolved", "Choose a unique exact name from Live's Instruments root.")
    return matches[0]["id"]


def plan_insert(backend, track, instrument):
    item_id = _instrument_id(backend, instrument)
    preview = backend.native_load_preview(item_id, track)
    try:
        index = preview["track_index"]
        valid = (type(index) is int and index > 0 and preview["before"]["path"]
                 and preview["before"]["chains"][index - 1]["name"] == track
                 and (preview["item"]["id"], preview["item"]["name"]) == (item_id, instrument)
                 and "route" not in preview)
    except (IndexError, KeyError, TypeError):
        valid = False
    if not valid:
        raise LiveControlError("unexpected_reply", "The hook returned a different instrument or destination.")
    plan = {"operation": OPERATION, "version": PLAN_VERSION, "status": "preview", "nonce": uuid4().hex,
            "set": preview["before"]["path"], "track": track, "instrument": instrument, "preview": preview}
    return plan | {"id": digest(plan)}


def reviewed_preview(plan, expected):
    try:
        body = dict(plan)
        identifier = body.pop("id")
        valid = (identifier == expected == digest(body) and body["operation"] == OPERATION
                 and body["version"] == PLAN_VERSION and body["status"] == "preview"
                 and isinstance(body["preview"], dict) and "route" not in body["preview"])
    except (KeyError, TypeError, ValueError, RecursionError):
        valid = False
    if not valid:
        raise LiveControlError("invalid_insert_plan", "Supply the unchanged insert preview and its reviewed ID.")
    return body["preview"]


def verify_insert(backend, identifier, preview):
    try:
        result = backend.native_load_observe_attempt(identifier, preview)
    except LiveControlError as error:
        raise LiveControlError("write_unverified", "The hook could not verify the append. Inspect Live before any retry.",
                               plan_id=identifier, cause=error.code) from error
    if not isinstance(result, dict) or result.get("status") != "verified":
        raise LiveControlError("write_unverified", "The append is unverified. Inspect Live before any retry.",
                               plan_id=identifier, observed=result)
    return result | {"plan_id": identifier}


def apply_insert(backend, identifier, preview):
    try:
        backend.native_load_submit_attempt(identifier, preview)
    except LiveControlError as error:
        if error.code == "extension_rejected":
            raise
        # A missing response can follow a completed write. Read back once without redispatching.
    return verify_insert(backend, identifier, preview)
