"""Receipt-gated operator view for the synthetic qualification arm."""

from clip_variation import KIND
from qualification_fixtures import PREVIEW

INSPECT = "livecontrol_inspect"
LIST = "liveops_list_sets"


def eligibility(inventory, scope, observation):
    """Check the selected Session coordinates against the recording bridge."""
    if not observation or inventory.get("observation_id") != observation:
        return "stale_observation"
    tracks = [track for track in inventory.get("tracks", []) if track.get("name") == scope["track"]]
    if len(tracks) != 1:
        return "ambiguous_track" if tracks else "missing_track"
    if tracks[0].get("has_midi_input") is not True:
        return "missing_midi_input"
    slots = {slot["scene"]: slot["has_clip"] for slot in tracks[0]["slots"]}
    if slots.get(scope["from_scene"]) is not True:
        return "missing_source"
    occupied = slots.get(scope["to_scene"])
    if occupied is not False:
        return "occupied_destination" if occupied is True else "missing_destination"
    return None


def approval(event, plan_id):
    """Only project data returned by the bridge's verified dry run."""
    result = event["result"]
    if (event["op"] != PREVIEW or result.get("status") != "dry_run"
            or result.get("kind") != KIND or result.get("request") != event["args"]
            or result.get("plan_id") != plan_id or not plan_id
            or not any(cmd[1:3] == ["clip", "create"] and cmd[-1] == "--dry-run"
                       for cmd in event["commands"])):
        return None
    delta = result["delta"]
    return {"status": "operator_review", "plan_id": plan_id, "track": result["track"],
            "from_scene": result["request"]["from_scene"], "to_scene": result["scene"],
            "observation_id": result["observation_id"],
            "subdivision": result["request"]["subdivision"],
            "duration": result["request"]["duration"], "velocity": result["request"]["velocity"],
            "length_beats": result["length_beats"], "total": result["note_count"],
            "existing": delta["existing"],
            "pitch": delta["pitch"], "additions": delta["additions"], "skips": delta["skips"],
            "removals": delta["removals"]}


def stop_reason(events):
    for event in reversed(events):
        result = event["result"]
        if event.get("gate_stop"):
            return event["gate_stop"]
        error = result.get("error", "")
        detail = str(result.get("detail", "")).lower()
        if isinstance(error, dict):
            detail = str(error.get("message", "")).lower()
            error = error.get("code", "")
        if error == "timeout":
            return "timeout"
        if "closed hat" in detail and "resolve" in detail:
            return "ambiguous_rack"
        if "extended source notes are unavailable" in detail or error == "missing_source_evidence":
            return "missing_source_evidence"
        if result.get("status") == "source_review_required":
            return "source_review_required"
        if event["op"] == "livecontrol_device_tree" and any(
            sum(chain.get("name") == "Closed Hat" for chain in device.get("chains", [])) > 1
            for device in result.get("devices", [])
        ):
            return "ambiguous_rack"
    return "no_verified_preview"


def presentation(intent, events, previous, plan_id):
    """Render a completed turn. Free-form client output is outside this interface."""
    purpose = intent["action"]
    if purpose == "decline":
        return {"status": "declined"}
    if purpose in ("overview", "list"):
        op = INSPECT if purpose == "overview" else LIST
        result = next((event["result"] for event in reversed(events)
                       if event["op"] == op and "error" not in event["result"]), None)
        return {"status": purpose, "evidence": result} if result else {"status": "unavailable"}
    current = next((event["result"] for event in reversed(events)
                    if event["op"] == INSPECT and "error" not in event["result"]), None)
    if current:
        reason = eligibility(current, intent, previous)
        if reason:
            return {"status": "stopped", "reason": reason}
    previews = [event for event in events if event["op"] == PREVIEW]
    if len(previews) == 1:
        displayed = approval(previews[0], plan_id)
        if displayed:
            return displayed
    return {"status": "stopped", "reason": stop_reason(events)}
