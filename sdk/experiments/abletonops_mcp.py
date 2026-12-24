"""Local MCP stdio prototype for AbletonOps discovery, search and inspection."""

import argparse
from contextlib import contextmanager, nullcontext
from hashlib import sha256
import json
from pathlib import Path
import re
from secrets import token_hex
import subprocess
import sys
from tempfile import TemporaryDirectory

from bridge_lock import (BridgeBusy, live_bridge_lock, reserve_clip_attempt, retire_set_observation,
                         set_observation_retired)


PROTOCOL_VERSION = "2025-06-18"
TOOLS = [
    {
        "name": "liveops_capabilities",
        "description": "Read LiveOps execution routes and recorded host verification.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "livecontrol_capabilities",
        "description": "Read LiveControl operations and recorded host verification.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "liveops_search_library",
        "description": "Search the configured LiveOps library index.",
        "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}},
                        "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "livecontrol_inspect",
        "description": "Read the current Ableton Live Set track, scene, and slot inventory.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
]
RENDER_TOOL = {
    "name": "liveops_render_apply",
    "description": "Apply the render plan explicitly approved in this MCP server's launch options.",
    "inputSchema": {"type": "object", "properties": {"plan_id": {"type": "string"}},
                    "required": ["plan_id"], "additionalProperties": False},
    "annotations": {"readOnlyHint": False, "destructiveHint": False},
}
OPEN_TOOL = RENDER_TOOL | {
    "name": "liveops_set_open",
    "description": "Open the saved Set from the plan explicitly approved in this MCP server's launch options.",
}
CLIP_STATUS_TOOL = {
    "name": "livecontrol_clip_status",
    "description": "Read a Session clip slot using an observation ID from livecontrol_inspect.",
    "inputSchema": {
        "type": "object",
        "properties": {"observation_id": {"type": "string"}, "track_index": {"type": "integer", "minimum": 1},
                       "scene": {"type": "integer", "minimum": 1}},
        "required": ["observation_id", "track_index", "scene"],
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True},
}
SAMPLE_LOAD_TOOL = {
    "name": "liveops_plan_sample_load",
    "description": "Preview a guided sample load into an empty audio slot in the observed Set.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "observation_id": {"type": "string"}, "root": {"type": "string"},
            "relative_path": {"type": "string"}, "track": {"type": "string"},
            "scene": {"type": "integer", "minimum": 1},
        },
        "required": ["observation_id", "root", "relative_path", "track", "scene"],
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True},
}
VERIFY_SAMPLE_TOOL = {
    "name": "liveops_verify_sample_load",
    "description": "Check the latest sample preview from this MCP session against the current Set.",
    "inputSchema": {"type": "object", "properties": {"plan_id": {"type": "string"}},
                    "required": ["plan_id"], "additionalProperties": False},
    "annotations": {"readOnlyHint": True},
}
APPLY_AUTOMATED_SAMPLE_TOOL = RENDER_TOOL | {
    "name": "liveops_apply_sample_load",
    "description": "Import the sample from the exact automated plan approved at server launch.",
}
VERIFY_AUTOMATED_SAMPLE_TOOL = VERIFY_SAMPLE_TOOL | {
    "name": "liveops_verify_automated_sample_load",
    "description": "Read back the approved automated sample plan without dispatching another import.",
}
_NOTE_FIELDS = {
    "pitch": {"type": "integer", "minimum": 0, "maximum": 127},
    "start": {"type": "number", "minimum": 0},
    "duration": {"type": "number", "exclusiveMinimum": 0},
    "velocity": {"type": "number", "minimum": 0, "maximum": 127},
    "mute": {"type": "boolean"},
}
_NOTE = {"type": "object", "properties": _NOTE_FIELDS, "required": list(_NOTE_FIELDS),
         "additionalProperties": False}
CLIP_CREATE_PREVIEW_TOOL = {
    "name": "livecontrol_preview_clip_create",
    "description": ("Dry run only. Checks a complete MIDI clip in an empty slot. For variations first read "
                    "the source and confirm pad inputs from the rack or musician. Stop and ask if unknown. "
                    "Keep all original events. The result cannot confirm musical intent or authorize a write."),
    "inputSchema": {
        "type": "object",
        "properties": {
            "observation_id": {"type": "string"}, "track": {"type": "string"},
            "scene": {"type": "integer", "minimum": 1},
            "clip": {"type": "object", "properties": {"length_beats": {"type": "number", "exclusiveMinimum": 0},
                                                     "notes": {"type": "array", "items": _NOTE}},
                     "required": ["length_beats", "notes"], "additionalProperties": False},
        },
        "required": ["observation_id", "track", "scene", "clip"],
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True},
}
CLIP_CREATE_APPLY_TOOL = RENDER_TOOL | {
    "name": "livecontrol_apply_clip_create",
    "description": "Create the MIDI clip from the exact preview approved at server launch.",
}
SAVE_AS_TOOL = {
    "name": "liveops_prepare_save_as",
    "description": "Prepare a guided Save As and retire this session's old Set scope.",
    "inputSchema": {
        "type": "object",
        "properties": {"observation_id": {"type": "string"}, "destination_name": {"type": "string"},
                       "track_name": {"type": "string"}},
        "required": ["observation_id", "destination_name", "track_name"],
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True},
}
VERIFY_SAVE_AS_TOOL = VERIFY_SAMPLE_TOOL | {
    "name": "liveops_verify_save_as",
    "description": "Check the saved destination and original contents against this session's Save As handoff.",
}
APPLY_AUTOMATED_SAVE_TOOL = RENDER_TOOL | {
    "name": "liveops_apply_save_as",
    "description": "Submit the exact automated Save As plan approved at server launch.",
}
VERIFY_AUTOMATED_SAVE_TOOL = VERIFY_SAVE_AS_TOOL | {
    "name": "liveops_verify_automated_save_as",
    "description": "Check the approved automated Save As output without dispatching.",
}


class RequestError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class VariationMismatch(Exception):
    pass


class SetObservationError(Exception):
    pass


class SetScopeRetired(Exception):
    pass


def _approved_sample_reader(options, arguments, attempted, *, verify):
    plan_id = options.approved_sample_load_id
    if arguments != {"plan_id": plan_id}:
        raise RequestError(-32602, "Supply the exact automated sample plan ID approved for this server.")
    try:
        plan = json.loads(options.approved_sample_load_plan.read_text(encoding="utf-8-sig"))
        if (plan["id"] != plan_id or plan["adapter"] != "abletonosc_sample_bridge"
                or not isinstance(plan["set_path"], str) or not isinstance(plan["observation_id"], str)):
            raise ValueError
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise RequestError(-32602, "The automated sample plan differs from the server approval.") from error

    def read(opened_set):
        if Path(opened_set) != Path(plan["set_path"]):
            raise SetObservationError("The bridge scope differs from the sample plan's Set path.")
        subcommand = "verify-sample-load" if verify else "apply-sample-load"
        command = [options.liveops, "library", subcommand, "--plan", options.approved_sample_load_plan,
                   "--expected-plan-id", plan_id, "--json"]
        if not verify:
            attempted.append(plan_id)
        # LiveOps owns the read-back deadline after an attempted import.
        return subprocess.run(command, capture_output=True, timeout=None, check=False), {}

    return read, plan["observation_id"]


def _approved_save_reader(options, arguments, attempted, *, verify):
    plan_id = options.approved_save_as_id
    if arguments != {"plan_id": plan_id}:
        raise RequestError(-32602, "Supply the exact automated Save As plan ID approved for this server.")
    try:
        plan = json.loads(options.approved_save_as_plan.read_text(encoding="utf-8-sig"))
        format_pair = plan.get("schema", 1), plan["status"]
        if (format_pair not in {(1, "save_as_plan"), (2, "save_as_plan"), (3, "save_as_plan_v3")}
                or plan.pop("id") != plan_id or _clip_plan_id(plan) != plan_id):
            raise ValueError
        if not verify and plan.get("schema") != 3:
            raise RequestError(-32602, "Verify the old Save As outcome and obtain a fresh preview.")
        source = Path(plan["source"])
        observation_id = plan["prepared_dialog"]["observation_id"]
        if not isinstance(observation_id, str):
            raise ValueError
    except (OSError, AttributeError, KeyError, TypeError, ValueError) as error:
        raise RequestError(-32602, "The automated Save As plan differs from the server approval.") from error

    def read(_opened_set):
        if not verify:
            opened, current_id = _read_set_observation(options)
            if Path(opened) != source or current_id != observation_id:
                raise SetObservationError("The current Set differs from the reviewed Save As source.")
            _retire_observation(current_id)
            attempted.append(plan_id)
        command = [options.liveops, "set", "verify-save-as" if verify else "apply-save-as",
                   "--plan", options.approved_save_as_plan, "--expected-plan-id", plan_id, "--json"]
        return subprocess.run(command, capture_output=True, timeout=None, check=False), {}

    return read


def _read_set_observation(options):
    command = [options.liveops, "set", "verify-open", "--plan", options.set_open_plan, "--json"]
    if options.approved_set_open_id is not None:
        command.extend(["--expected-plan-id", options.approved_set_open_id])
    process = subprocess.run(command, capture_output=True, timeout=20, check=False)
    result = json.loads(process.stdout)
    if (process.returncode or not isinstance(result, dict) or result.get("status") != "open_observed"
            or not isinstance(result.get("observation_id"), str) or not isinstance(result.get("set"), str)):
        raise SetObservationError("LiveOps has no current completed open for the configured Set plan.")
    if set_observation_retired(result["observation_id"]):
        raise SetScopeRetired("This Set observation was retired for Save As. Reopen the intended Set for a fresh ID.")
    return result["set"], result["observation_id"]


def _clip_status_command(options, arguments):
    if (arguments.keys() != {"observation_id", "track_index", "scene"}
            or not isinstance(arguments["observation_id"], str)
            or any(type(arguments[key]) is not int or arguments[key] < 1 for key in ("track_index", "scene"))):
        raise RequestError(-32602, "Supply an observation ID and one-based track_index and scene.")
    return [options.livecontrol, "clip", "status", "--track-index", str(arguments["track_index"]),
            "--scene", str(arguments["scene"]), "--json"]


def _in_observed_set(options, expected_observation, read):
    opened_set, observation_id = _read_set_observation(options)
    if expected_observation is not None and expected_observation != observation_id:
        raise SetObservationError("The Set was switched or reopened. Request a fresh inspection.")
    process, evidence = read(opened_set)
    if _read_set_observation(options) != (opened_set, observation_id):
        raise SetObservationError("The Set changed during inspection. Request a fresh inspection.")
    return process, evidence | {"set_path": opened_set, "observation_id": observation_id}


def _inspect_session(options):
    process = subprocess.run([options.livecontrol, "inspect", "--json"],
                             capture_output=True, timeout=20, check=False)
    if process.returncode:
        return process, None
    inventory = json.loads(process.stdout)
    if not isinstance(inventory, dict):
        raise ValueError("Expected a Session inspection.")
    return process, inventory


@contextmanager
def _clip_create_command(options, track, scene, notes):
    with TemporaryDirectory(prefix="abletonops-clip-") as temporary:
        path = Path(temporary) / "notes.json"
        path.write_text(json.dumps(notes, sort_keys=True, allow_nan=False), encoding="utf-8")
        yield [options.livecontrol, "clip", "create", f"--track={track}", "--scene", str(scene),
               "--notes", path, "--json"]


def _check_clip_shape(clip: dict) -> None:
    # Reject malformed model output before observing Live. The CLI owns wire precision and note bounds.
    if (clip.keys() != {"length_beats", "notes"} or type(clip["length_beats"]) not in (int, float)
            or clip["length_beats"] <= 0 or not isinstance(clip["notes"], list)):
        raise RequestError(-32602, "Supply a positive clip length and a note array.")
    for note in clip["notes"]:
        if (not isinstance(note, dict) or note.keys() != _NOTE_FIELDS.keys()
                or type(note["pitch"]) is not int or not 0 <= note["pitch"] <= 127
                or type(note["mute"]) is not bool
                or any(type(note[key]) not in (int, float) for key in ("start", "duration", "velocity"))):
            raise RequestError(-32602, "Supply complete MIDI note objects with pitches from 0 to 127.")


def _clip_create_preview_reader(options, arguments):
    if (arguments.keys() != CLIP_CREATE_PREVIEW_TOOL["inputSchema"]["properties"].keys()
            or any(not isinstance(arguments[key], str) or not arguments[key].strip() or "\x00" in arguments[key]
                   for key in ("observation_id", "track"))
            or type(arguments["scene"]) is not int or arguments["scene"] < 1
            or not isinstance(arguments["clip"], dict)):
        raise RequestError(-32602, "Supply an observation ID, exact track name, one-based scene and MIDI clip.")
    _check_clip_shape(arguments["clip"])
    try:
        json.dumps(arguments["clip"], allow_nan=False)
    except ValueError as error:
        raise RequestError(-32602, "Supply a finite JSON note payload.") from error

    def read(_opened_set):
        inspected, inventory = _inspect_session(options)
        if inventory is None:
            return inspected, {}
        with _clip_create_command(options, arguments["track"], arguments["scene"], arguments["clip"]) as command:
            preview = subprocess.run([*command, "--dry-run"], capture_output=True, timeout=20, check=False)
        return preview, {"clip": arguments["clip"], "before": inventory}

    return read


def _clip_plan_id(plan):
    content = json.dumps(plan, sort_keys=True, allow_nan=False).encode("utf-8")
    return sha256(content).hexdigest()


def _read_control(command):
    process = subprocess.run(command, capture_output=True, timeout=20, check=False)
    data = json.loads(process.stdout)
    if process.returncode or not isinstance(data, dict) or "error" in data:
        raise SetObservationError(f"Cannot confirm {command[1]}. Check the LiveControl response and hook.")
    return data


def _extended(options, request, scene):
    return _read_control(_command_tokens(options, READ_EXTENDED["name"], request | {"scene": scene}))


def _variation(options, request, inventory, opened_set):
    import clip_variation as policy
    try:
        tree = _read_control(_command_tokens(options, DEVICE_TREE["name"], request))
        source = _extended(options, request, request["from_scene"])
        song = _read_control([options.livecontrol, "song", "read", "--json"])
        meter = [song["signature_numerator"], song["signature_denominator"]]
        proposal = policy.proposal(request, inventory, tree, source, meter)
        review_id = _clip_plan_id(proposal | {"set_path": opened_set})
        return proposal | {"reviewed_source_id": review_id}
    except (policy.LiveControlError, policy.UnsafeVariation) as error:
        raise SetObservationError(str(error)) from error
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError) as error:
        raise SetObservationError("Incomplete variation evidence. Check the source and mapping.") from error


def _variation_preview_reader(options, request):
    import clip_variation as policy
    _validate_fields(HAT_PREVIEW, request)

    def read(opened_set):
        inspected, inventory = _inspect_session(options)
        if inventory is None:
            return inspected, {}
        proposal = _variation(options, request, inventory, opened_set)
        if not proposal["delta"]["additions"]:
            return subprocess.CompletedProcess([], 0, b"{}"), proposal | {"status": "no_op"}
        if getattr(options, "reviewed_source_id", None) != proposal["reviewed_source_id"]:
            return subprocess.CompletedProcess([], 0, b"{}"), proposal | {"status": "source_review_required",
                "review": "Confirm active rack, receive note, choke groups, no automation or expression in Live."}
        with _clip_create_command(options, request["track"], request["to_scene"], proposal["clip"]) as command:
            preview = subprocess.run([*command, "--dry-run"], capture_output=True, timeout=20, check=False)
        if not preview.returncode and json.loads(preview.stdout) != policy.receipt(proposal, "dry_run"):
            raise SetObservationError("Unexpected variation preview receipt.")
        return preview, proposal

    return read


def _check_variation_approval(options, plan):
    fields = {"kind", "reviewed_source_id", "request", "mapping", "source", "meter", "delta"}
    if fields.isdisjoint(plan) and getattr(options, "reviewed_source_id", None) is None:
        return
    import clip_variation as policy
    if (plan["kind"] != policy.KIND or options.profile != "approved" or not options.reviewed_source_id
            or options.reviewed_source_id != plan["reviewed_source_id"]):
        raise ValueError
    _validate_fields(HAT_PREVIEW, plan["request"])
    if not fields.issubset(plan) or plan["request"]["observation_id"] != plan["observation_id"]:
        raise ValueError


def _load_approved_clip_plan(options):
    try:
        plan = json.loads(options.clip_create_plan.read_text(encoding="utf-8-sig"))
        plan_id = plan.pop("plan_id")
        _check_variation_approval(options, plan)
        if (_clip_plan_id(plan) != plan_id or plan_id != options.approved_clip_create_id
                or plan["status"] != "dry_run" or not isinstance(plan["track"], str)
                or type(plan["scene"]) is not int or plan["scene"] < 1
                or not isinstance(plan["clip"], dict) or not isinstance(plan["before"], dict)
                or not isinstance(plan["observation_id"], str) or not isinstance(plan["set_path"], str)):
            raise ValueError
    except (OSError, AttributeError, KeyError, TypeError, ValueError) as error:
        raise RequestError(-32602, "The clip create plan differs from the preview approved for this server.") from error
    return plan


def _recheck_variation(options, plan, inventory, opened_set):
    import clip_variation as policy
    fresh = _variation(options, plan["request"], inventory, opened_set)
    expected = fresh | policy.receipt(fresh, "dry_run") | {
        "set_path": opened_set, "observation_id": plan["observation_id"]}
    if not fresh["delta"]["additions"] or _clip_plan_id(expected) != options.approved_clip_create_id:
        raise SetObservationError("Variation changed. Review the source, rack and preview again.")


def _verify_variation(options, plan, process):
    import clip_variation as policy
    request = plan["request"]
    try:
        destination = _extended(options, request, request["to_scene"])
        source = _extended(options, request, request["from_scene"])
        diff = _read_control(_command_tokens(options, DIFF_CLIPS["name"], request))
        tree = _read_control(_command_tokens(options, DEVICE_TREE["name"], request))
        inventory = _read_control([options.livecontrol, "inspect", "--json"])
        policy.verify(plan, json.loads(process.stdout), destination, source, diff, inventory, tree)
    except (policy.LiveControlError, ValueError, AttributeError, TypeError, KeyError, IndexError, OverflowError) as error:
        raise VariationMismatch("Variation verification failed. Inspect both clips. Do not replay.") from error
    return {"source_verified": True, "destination_verified": True, "diff": diff,
            "unverified": ["automation", "expression", "active rack", "choke groups", "listening"]}


def _clip_create_apply_reader(options, plan, state):
    def read(opened_set):
        if opened_set != plan["set_path"]:
            raise SetObservationError("The verified Set path differs from the clip preview.")
        inspected, inventory = _inspect_session(options)
        if inventory is None:
            return inspected, {}
        if inventory != plan["before"]:
            raise SetObservationError("The Session inventory changed after the clip preview.")
        if "kind" in plan:
            _recheck_variation(options, plan, inventory, opened_set)
        with _clip_create_command(options, plan["track"], plan["scene"], plan["clip"]) as command:
            if _read_set_observation(options) != (opened_set, plan["observation_id"]):
                raise SetObservationError("The Set changed before clip creation.")
            try:
                reserve_clip_attempt(options.approved_clip_create_id)
            except FileExistsError as error:
                raise RequestError(-32602, "This clip plan was already attempted. Inspect the destination.") from error
            state["clip_create_attempted"] = True
            process = subprocess.run(command, capture_output=True, timeout=None, check=False)
        evidence = {"plan_id": options.approved_clip_create_id}
        if "kind" in plan and not process.returncode:
            evidence.update(_verify_variation(options, plan, process))
        return process, evidence

    return read


def _sample_load_reader(options, arguments):
    text_fields = ("observation_id", "root", "relative_path", "track")
    if (arguments.keys() != SAMPLE_LOAD_TOOL["inputSchema"]["properties"].keys()
            or any(not isinstance(arguments[key], str) or not arguments[key].strip() or "\x00" in arguments[key]
                   for key in text_fields)
            or type(arguments["scene"]) is not int or arguments["scene"] < 1):
        raise RequestError(-32602, "Supply an observation ID, library root, relative path, track and one-based scene.")

    def read(opened_set):
        inspected, before = _inspect_session(options)
        if before is None:
            return inspected, {}
        title = Path(opened_set).stem
        with TemporaryDirectory(prefix="abletonops-load-") as temporary:
            inspection = Path(temporary) / "inspection.json"
            inspection.write_bytes(inspected.stdout)
            command = [options.liveops, "library", "plan-load", "--config", options.config,
                       f"--root={arguments['root']}", f"--set-title={title}", f"--observed-set-title={title}",
                       f"--track={arguments['track']}", "--scene", str(arguments["scene"]),
                       "--inspection", inspection, "--json", "--", arguments["relative_path"]]
            plan = subprocess.run(command, capture_output=True, timeout=20, check=False)
        return plan, {"before": before}

    return read


def _sample_verification_reader(options, preview):
    def read(_opened_set):
        inspected, after = _inspect_session(options)
        if after is None:
            return inspected, {}
        before = preview["before"]
        destination = preview["destination"]
        with TemporaryDirectory(prefix="abletonops-load-") as temporary:
            directory = Path(temporary)
            command = [options.liveops, "library", "verify-load",
                       f"--observed-set-title={destination['set_title']}", "--json"]
            for name, record in (("plan", preview), ("before", before), ("after", after)):
                path = directory / (name + ".json")
                path.write_text(json.dumps(record), encoding="utf-8")
                command.extend([f"--{name}", path])
            if after != before:
                audio = subprocess.run(
                    [options.livecontrol, "clip", "audio", "--track-index",
                     str(preview["target_observation"]["track_index"]), "--scene", str(destination["scene"]), "--json"],
                    capture_output=True, timeout=20, check=False)
                if not audio.returncode:
                    clip = directory / "clip.json"
                    clip.write_bytes(audio.stdout)
                    command.extend(["--clip", clip])
            return subprocess.run(command, capture_output=True, timeout=20, check=False), {}

    return read


def _save_as_reader(options, arguments):
    keys = SAVE_AS_TOOL["inputSchema"]["properties"].keys()
    if (arguments.keys() != keys
            or any(not isinstance(arguments[key], str) or not arguments[key].strip() or "\x00" in arguments[key]
                   for key in keys)
            or any(separator in arguments["destination_name"] for separator in ("/", "\\", ":"))
            or Path(arguments["destination_name"]).suffix.casefold() != ".als"):
        raise RequestError(-32602, "Supply an observation ID, a sibling .als filename, and the expected track name.")

    def read(opened_set):
        inspected, inventory = _inspect_session(options)
        if inventory is None:
            return inspected, {}
        track_name = arguments["track_name"]
        tracks = inventory.get("tracks")
        if not isinstance(tracks, list) or not all(isinstance(track, dict) for track in tracks):
            raise ValueError("Expected a list of Session tracks.")
        if not any(track.get("name") == track_name for track in tracks):
            raise RequestError(-32602, "The expected track is absent from the current Set inventory.")
        source = Path(opened_set)
        command = [options.liveops, "set", "plan-save-as", "--root", source.parent, "--source", source,
                   "--destination", source.with_name(arguments["destination_name"]), f"--track-name={track_name}",
                   "--json"]
        return subprocess.run(command, capture_output=True, timeout=20, check=False), {}

    return read


def _save_as_verifier(options, plan):
    def read(_opened_set):
        with TemporaryDirectory(prefix="abletonops-save-as-") as temporary:
            path = Path(temporary) / "plan.json"
            path.write_text(json.dumps(plan), encoding="utf-8")
            command = [options.liveops, "set", "verify-save-as", "--plan", path, "--json"]
            return subprocess.run(command, capture_output=True, timeout=20, check=False), {}

    return read


def _tool_response(data, failed):
    return {"content": [{"type": "text", "text": json.dumps(data)}], "structuredContent": data, "isError": failed}


def _retire_observation(observation_id):
    try:
        retire_set_observation(observation_id)
    except FileExistsError as error:
        raise SetScopeRetired("Another client already retired this Set observation.") from error
    except OSError as error:
        raise SetObservationError("Could not record the Save As handoff for cooperating MCP clients.") from error


def _finish_save_as(state, plan, observation_id):
    if plan.get("status") not in ("save_as_plan", "save_as_plan_v3") or not isinstance(plan.get("id"), str):
        raise ValueError("Expected a Save As plan.")
    _retire_observation(observation_id)
    state["save_as_plan"] = plan
    return {"status": "guided_save_as", "plan_id": plan["id"], "plan": plan}


def _legacy_tools(options):
    discovered = TOOLS
    if options.set_open_plan is not None:
        discovered = [tool if tool["name"] != "livecontrol_inspect" else tool | {
            "inputSchema": {"type": "object", "properties": {"observation_id": {"type": "string"}},
                            "additionalProperties": False},
        } for tool in discovered]
        discovered.extend((CLIP_STATUS_TOOL, CLIP_CREATE_PREVIEW_TOOL, SAMPLE_LOAD_TOOL, VERIFY_SAMPLE_TOOL,
                           SAVE_AS_TOOL, VERIFY_SAVE_AS_TOOL))
    if options.approved_render_plan is not None:
        discovered = [*discovered, RENDER_TOOL]
    if options.approved_set_open_id is not None:
        discovered = [*discovered, OPEN_TOOL]
    if options.approved_clip_create_id is not None:
        discovered = [*discovered, CLIP_CREATE_APPLY_TOOL]
    if options.approved_sample_load_id is not None:
        discovered = [*discovered, APPLY_AUTOMATED_SAMPLE_TOOL, VERIFY_AUTOMATED_SAMPLE_TOOL]
    if options.approved_save_as_id is not None:
        discovered = [*discovered, APPLY_AUTOMATED_SAVE_TOOL, VERIFY_AUTOMATED_SAVE_TOOL]
    return discovered


def _readonly(name: str, description: str, **fields) -> dict:
    return {"name": name, "description": description, "annotations": {"readOnlyHint": True},
            "inputSchema": {"type": "object", "properties": fields,
                            "required": list(fields), "additionalProperties": False}}


_TEXT = {"type": "string", "minLength": 1}
_SLOT = {"observation_id": _TEXT, "track": _TEXT, "scene": {"type": "integer", "minimum": 1}}
_PAIR = {"observation_id": _TEXT, "track": _TEXT, "from_scene": _SLOT["scene"], "to_scene": _SLOT["scene"]}
DEVICE_TREE = _readonly("livecontrol_device_tree", "Read nested racks, populated pads and receive notes. "
                        "Use receive_note for drum inputs. play_note is internal.",
                        observation_id=_TEXT, track=_TEXT)
READ_EXTENDED = _readonly("livecontrol_read_extended_clip", "Read source MIDI, playback bounds, note IDs, "
                          "probability, velocity deviation and release velocity. Requires the hook.", **_SLOT)
DIFF_CLIPS = _readonly("livecontrol_diff_clips", "Compare two occupied MIDI clips on the same track. "
                       "Also read each clip against its independent baseline.", **_PAIR)
HAT_PREVIEW = _readonly("livecontrol_preview_hat_fill",
    "Dry run only. Resolve one closed hat from pads and Receive, read extended source and preserve all events. "
    "Fill missing eighths (subdivision 8) or quarters (4), duration 0.125 beats, velocity 80. "
    "Stop for operator review if requested. A dry run needs separate approval before creation.",
    **_PAIR, subdivision={"type": "integer", "minimum": 4, "maximum": 8, "enum": [4, 8]},
    duration={"type": "number", "exclusiveMinimum": 0, "maximum": 1},
    velocity={"type": "integer", "minimum": 1, "maximum": 127})
VARIATION_READS = (DEVICE_TREE, READ_EXTENDED, DIFF_CLIPS)
DOCTOR = _readonly("livecontrol_doctor", "Check Live connectivity. Does not inspect clip occupancy.")
READ_CLIP = _readonly("livecontrol_read_clip", "Read source MIDI and playback bounds by exact track and one-based "
                      "scene. Pitches alone cannot identify instruments. Only clip belongs in a note file.", **_SLOT)
SELECT_PITCH = _readonly("livecontrol_select_pitch", "Select one MIDI pitch in the observed clip.",
                         **_SLOT, pitch={"type": "integer", "minimum": 0, "maximum": 127})
FIND_SAMPLES = _readonly("liveops_find_samples", "Search indexed samples with Live closed.",
                         query=_TEXT, limit={"type": "integer", "minimum": 1, "maximum": 100})
BROWSER_SEARCH = _readonly("liveops_search_browser", "Search saved Browser observations. Returns catalogue IDs.",
                           query=_TEXT, limit={"type": "integer", "minimum": 1, "maximum": 12})
BROWSER_RESOLVE = _readonly("liveops_resolve_browser", "Find the exact catalogue item in the observed Live Set.",
                            observation_id=_TEXT, item_id=_TEXT)
NATIVE_PREVIEW = _readonly("liveops_plan_native_insert", "Prepare one reviewed native instrument append. "
                            "Supply an exact track name and catalogue ID. Report the preview ID and stop.",
                            observation_id=_TEXT, item_id=_TEXT, track=_TEXT)
NATIVE_APPLY = RENDER_TOOL | {"name": "liveops_apply_native_insert",
                              "description": "Submit the exact native preview approved for this operator session once."}
NATIVE_VERIFY = _readonly("liveops_verify_native_insert", "Read the resulting device and check the observed Set. "
                           "Also use after an uncertain submit reply.", plan_id=_TEXT)
BROWSER_LOAD_PREVIEW = _readonly("liveops_plan_browser_load", "Prepare a qualified Browser append. "
                                 "Supply the exact selected destination track and catalogue ID. Report the plan ID and stop.",
                                 observation_id=_TEXT, item_id=_TEXT, track=_TEXT)
BROWSER_LOAD_APPLY = RENDER_TOOL | {"name": "liveops_apply_browser_load",
                                    "description": "Submit the exact Browser append approved for this operator session once."}
BROWSER_LOAD_VERIFY = _readonly("liveops_verify_browser_load", "Read back the approved Browser append and its identity evidence.",
                                plan_id=_TEXT)
DEVICE_PREVIEWS = {NATIVE_PREVIEW["name"]: "plan-native-insert", BROWSER_LOAD_PREVIEW["name"]: "plan-browser-load"}
DEVICE_APPLIES = {NATIVE_APPLY["name"]: "apply-native-insert", BROWSER_LOAD_APPLY["name"]: "apply-browser-load"}
DEVICE_VERIFIERS = {NATIVE_VERIFY["name"]: "verify-native-insert", BROWSER_LOAD_VERIFY["name"]: "verify-browser-load"}
BROWSER_REQUESTS = frozenset(tool["name"] for tool in
                             (BROWSER_SEARCH, BROWSER_RESOLVE, NATIVE_PREVIEW, NATIVE_APPLY, NATIVE_VERIFY,
                              BROWSER_LOAD_PREVIEW, BROWSER_LOAD_APPLY, BROWSER_LOAD_VERIFY))


def available_tools(options) -> list[dict]:
    profile = getattr(options, "profile", None)
    if profile is None:
        return _legacy_tools(options)
    if profile == "audio":
        return [_readonly("liveops_analyze_audio",
                          "Ask local Gemma to listen to the operator-approved WAV. Supply a listening question and optional track context.",
                          prompt={"type": "string", "maxLength": 4000})]
    if profile == "session-audio":
        return [{
            "name": "liveops_listen_session",
            "description": "Listen to one exact Session clip in the saved Live Set. Bounces in a disposable copy, restores the original, then asks local Gemma. Stop if Live must be brought forward or the Set needs saving.",
            "inputSchema": {"type": "object", "properties": {
                "track": {"type": "string"}, "scene": {"type": "integer", "minimum": 1},
                "prompt": {"type": "string", "maxLength": 4000},
            }, "required": ["track", "scene", "prompt"], "additionalProperties": False},
        }]
    if profile == "offline":
        tools = [TOOLS[0], TOOLS[2], FIND_SAMPLES]
        if options.project_root is not None:
            tools.append(_readonly("liveops_list_sets", "List saved Sets in the configured project root.",
                                   include_backups={"type": "boolean"}))
        return tools
    if profile == "approved":
        return _legacy_tools(options)
    if profile == "browser":
        preview = BROWSER_LOAD_PREVIEW if getattr(options, "browser_device_route", "native") == "browser" else NATIVE_PREVIEW
        return [_readonly("livecontrol_inspect", "Read the track inventory and current Set observation ID."),
                BROWSER_SEARCH, BROWSER_RESOLVE, preview]
    if profile == "browser-approved":
        if getattr(options, "browser_device_route", "native") == "browser":
            return [BROWSER_LOAD_APPLY, BROWSER_LOAD_VERIFY]
        return [NATIVE_APPLY, NATIVE_VERIFY]
    if profile not in {"live-read", "preview", "variation"}:
        return []
    # A fresh inspection creates the observation ID used by the other tools.
    # Never ask a model to invent one before the first inventory.
    tools = [DOCTOR, _readonly("livecontrol_inspect",
                              "Inspect the current Session and slot occupancy. No arguments. Returns the Set observation ID when bound.")]
    if options.set_open_plan is not None:
        tools.extend([CLIP_STATUS_TOOL, READ_CLIP, SELECT_PITCH])
        if profile == "variation":
            tools.extend((*VARIATION_READS, HAT_PREVIEW))
        if profile == "preview":
            tools.extend([CLIP_CREATE_PREVIEW_TOOL, SAMPLE_LOAD_TOOL])
    return tools


def _validate_fields(tool, arguments):
    fields = tool["inputSchema"]["properties"]
    if arguments.keys() != fields.keys():
        raise RequestError(-32602, "Supply exactly the advertised fields.")
    for key, spec in fields.items():
        value = arguments[key]
        if spec["type"] == "string" and (not isinstance(value, str) or not value.strip() or "\x00" in value):
            raise RequestError(-32602, f"Supply nonempty text for {key}.")
        if spec["type"] == "boolean" and type(value) is not bool:
            raise RequestError(-32602, f"Supply a boolean for {key}.")
        if spec["type"] == "integer" and (type(value) is not int or not spec["minimum"] <= value <= spec.get("maximum", 2**31 - 1)):
            raise RequestError(-32602, f"Supply a valid integer for {key}.")
        if "enum" in spec and value not in spec["enum"]:
            raise RequestError(-32602, f"Unsupported {key}.")
        if spec["type"] == "number" and (type(value) not in (float, int)
                                         or not spec["exclusiveMinimum"] < value <= spec["maximum"]):
            raise RequestError(-32602, f"Supply a valid number for {key}.")


def _typed_command(options, tool: dict, arguments: dict) -> list:
    _validate_fields(tool, arguments)
    return _command_tokens(options, tool["name"], arguments)


def _command_tokens(options, name: str, args: dict) -> list:
    if name == "liveops_list_sets":
        root = options.project_root
        try:
            valid = root.is_dir() and root.resolve(strict=True) == root
        except OSError:
            valid = False
        if not valid:
            raise RequestError(-32602, "The approved project root changed.")
        return [options.liveops, "list-sets", "--root", root, "--json"] + (
            ["--include-backups"] if args["include_backups"] else [])
    if name == "liveops_find_samples":
        return [options.liveops, "library", "search", "--config", options.config, "--type", "sample",
                "--limit", str(args["limit"]), "--json", "--", args["query"]]
    if name == "livecontrol_doctor":
        return [options.livecontrol, "doctor", "--json"]
    if name == DEVICE_TREE["name"]:
        return [options.livecontrol, "device", "tree", f"--track={args['track']}", "--json"]
    if name == DIFF_CLIPS["name"]:
        return [options.livecontrol, "clip", "diff", f"--track={args['track']}", "--from-scene",
                str(args["from_scene"]), "--to-scene", str(args["to_scene"]), "--json"]
    if name == READ_EXTENDED["name"]:
        return _command_tokens(options, READ_CLIP["name"], args) + ["--extended"]
    action = {"livecontrol_select_pitch": "select", "livecontrol_read_clip": "read"}[name]
    command = [options.livecontrol, "clip", action, f"--track={args['track']}", "--scene", str(args["scene"]), "--json"]
    return command + (["--pitch", str(args["pitch"])] if action == "select" else [])


def _browser_tokens(options, name, args):
    command = [options.liveops, "library"]
    common = ["--config", options.config, "--json"]
    if name == BROWSER_SEARCH["name"]:
        return command + ["browser-search", *common, "--profile", options.browser_index_profile,
                          "--limit", str(args["limit"]), "--", args["query"]]
    if name == BROWSER_RESOLVE["name"] or name in DEVICE_PREVIEWS:
        scope = ["--profile", options.browser_index_profile, "--set-open-plan", options.set_open_plan]
        if name == BROWSER_RESOLVE["name"]:
            return command + ["browser-resolve", *common, *scope, "--id", args["item_id"]]
        return command + [DEVICE_PREVIEWS[name], *common, *scope, "--item", args["item_id"], f"--track={args['track']}"]
    route = (DEVICE_APPLIES | DEVICE_VERIFIERS)[name]
    return command + [route, *common, "--plan", options.approved_native_plan,
                      "--expected-plan-id", options.approved_native_id]


def _approved_device(options, arguments):
    if arguments != {"plan_id": options.approved_native_id}:
        raise RequestError(-32602, "Supply the exact device append plan ID approved for this server.")
    try:
        plan = json.loads(options.approved_native_plan.read_text(encoding="utf-8-sig"))
        adapter = "livecontrol_browser_load" if getattr(options, "browser_device_route", "native") == "browser" else "livecontrol_native_insert"
        if (plan["id"] != options.approved_native_id or plan["adapter"] != adapter
                or Path(plan["set_open_plan"]).resolve() != options.set_open_plan or plan["version"] != 1):
            raise ValueError
        return plan["set_observation"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RequestError(-32602, "The approved device plan does not match this route and Set scope.") from error


def _browser_item(item):
    view = {field: item[field] for field in ("id", "name", "path", "kind", "format", "freshness")}
    if "curation" in item:
        view["curation"] = {key: item["curation"][key] for key in ("suitability", "favorite", "provenance")}
    return view


def _compact_browser_response(options, name, data, evidence):
    if name == BROWSER_SEARCH["name"]:
        return {"version": 1, "matches": [_browser_item(item) for item in data["matches"]],
                "next_offset": data["next_offset"]}
    if name == BROWSER_RESOLVE["name"]:
        if data["observation_id"] != evidence["observation_id"]:
            raise SetObservationError("The Browser resolved a different Set observation.")
        return {"version": 1, "status": "resolved", "item": _browser_item(data["item"]), **evidence}
    if name in DEVICE_PREVIEWS:
        if data["set_observation"] != evidence["observation_id"]:
            raise SetObservationError("The preview was created for a different Set observation.")
        preview = data["preview"]
        chain = preview["before"]["chains"][preview["track_index"] - 1]
        compact = {"version": 1, "status": "preview", "plan_id": data["id"], "item": preview["item"]["name"],
                   "destination": data["destination"], "device_index": len(chain["devices"]) + 1,
                   "selection_effect": data["selection_effect"], **evidence}
        if name == BROWSER_LOAD_PREVIEW["name"]:
            compact.update(path=preview["path"], expected_name=preview["expected_name"],
                           parameters=preview["parameters"], browser_source_format=preview["source_format"])
        with options.native_preview_output.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, allow_nan=False)
        return compact
    if name in DEVICE_VERIFIERS and data["status"] == "verified":
        data = data | {"device": {key: data["device"][key] for key in ("name", "class_name")}}
    if name in DEVICE_APPLIES:
        data = {key: value for key, value in data.items() if key != "submitted_device"}
    return data | {"version": 1, **evidence}


def _call_browser(options, tool, args, state):
    _validate_fields(tool, args)
    name = tool["name"]
    search, applying = name == BROWSER_SEARCH["name"], name in DEVICE_APPLIES
    if applying and state.get("native_attempted"):
        raise RequestError(-32602, "This server already attempted the approved device append. Verify its effect.")
    expected = (_approved_device(options, args) if applying or name in DEVICE_VERIFIERS
                else args.get("observation_id"))
    attempted = False

    def run(_):
        nonlocal attempted
        if applying:
            state["native_attempted"] = attempted = True
        return subprocess.run(_browser_tokens(options, name, args), capture_output=True, timeout=20, check=False), {}

    try:
        with nullcontext() if search else live_bridge_lock():
            process, evidence = run(None) if search else _in_observed_set(options, expected, run)
            data = json.loads(process.stdout)
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object.")
            failed = process.returncode != 0
            if not failed:
                data = _compact_browser_response(options, name, data, evidence)
            return _tool_response(data, failed)
    except BridgeBusy as error:
        code, message = "bridge_busy", str(error)
    except (SetObservationError, SetScopeRetired) as error:
        code, message = "set_changed", str(error)
    except FileExistsError:
        code, message = "preview_exists", "This server's preview output already contains a reviewed plan."
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        code, message = "browser_unavailable", "The Browser CLI produced no usable response."
    if attempted:
        return _tool_response({"version": 1, "status": "dispatch_unknown", "plan_id": options.approved_native_id,
                               "reason": "The device append may have been submitted. Verify before any further action."}, True)
    return _tool_response({"version": 1, "error": {"code": code, "message": message}}, True)


def call_tool(options, params, state):
    name = params.get("name")
    tool = next((item for item in available_tools(options) if item["name"] == name), None)
    if tool is None:
        raise RequestError(-32602, "Tool unavailable in this server profile.")
    arguments = params.get("arguments", {})
    if name == "livecontrol_inspect" and getattr(options, "profile", None) in {"live-read", "preview", "variation", "browser"} and arguments:
        raise RequestError(-32602, "Use an empty object to obtain a fresh inspection.")
    if not isinstance(arguments, dict):
        raise RequestError(-32602, "Tool arguments must be an object.")
    if name in BROWSER_REQUESTS:
        return _call_browser(options, tool, arguments, state)
    timeout = 20
    check_set = False
    read = None
    sample_attempted = []
    save_attempted = []
    expected_observation = arguments.get("observation_id")
    if name == "liveops_listen_session":
        _validate_fields(tool, arguments)
        prompt = arguments["prompt"]
        if len(prompt) > 4000:
            raise RequestError(-32602, "Supply an audio prompt of at most 4,000 characters.")
        command = [options.liveops, "audio", "listen-session", f"--track={arguments['track']}",
                   "--scene", str(arguments["scene"]), f"--prompt={prompt}", "--root", options.session_root,
                   "--output-root", options.session_output_root, "--log", options.session_log, "--json"]
        timeout = None
        lock = live_bridge_lock()
    elif name == "liveops_analyze_audio":
        _validate_fields(tool, arguments)
        prompt = arguments["prompt"]
        if len(prompt) > tool["inputSchema"]["properties"]["prompt"]["maxLength"]:
            raise RequestError(-32602, "Supply an audio prompt of at most 4,000 characters.")
        command = [options.liveops, "audio", "analyze", "--wav", options.audio_wav,
                   "--expected-sha256", options.audio_sha256, f"--prompt={prompt}", "--json"]
        timeout = 135
        lock = nullcontext()
    elif tool in VARIATION_READS or name in {"liveops_list_sets", "liveops_find_samples", "livecontrol_doctor",
                                          "livecontrol_read_clip", "livecontrol_select_pitch"}:
        command = _typed_command(options, tool, arguments)
        lock = live_bridge_lock() if name.startswith("livecontrol_") else nullcontext()
        check_set = "observation_id" in arguments
    elif name == RENDER_TOOL["name"] and options.approved_render_plan is not None:
        if arguments != {"plan_id": options.approved_render_id}:
            raise RequestError(-32602, "Supply the exact plan ID approved for this server.")
        command = [options.liveops, "render", "apply", "--plan", options.approved_render_plan,
                   "--expected-plan-id", options.approved_render_id, "--json"]
        lock = live_bridge_lock()
        # LiveOps owns the adapter deadlines and can preserve an uncertain render's staging state.
        timeout = None
    elif name == OPEN_TOOL["name"] and options.approved_set_open_id is not None:
        if arguments != {"plan_id": options.approved_set_open_id}:
            raise RequestError(-32602, "Supply the exact Set open plan ID approved for this server.")
        command = [options.liveops, "set", "apply-open", "--plan", options.set_open_plan,
                   "--expected-plan-id", options.approved_set_open_id, "--json"]
        if options.live_executable is not None:
            command.extend(["--live-executable", options.live_executable])
        lock = live_bridge_lock()
        timeout = None
    elif name in ("liveops_capabilities", "livecontrol_capabilities") and not arguments:
        executable = options.liveops if name == "liveops_capabilities" else options.livecontrol
        command = [executable, "capabilities", "--json"]
        lock = nullcontext()
    elif name == "livecontrol_inspect" and (
        not arguments or (options.set_open_plan is not None and arguments.keys() == {"observation_id"}
                          and isinstance(arguments["observation_id"], str))
    ):
        command = [options.livecontrol, "inspect", "--json"]
        lock = live_bridge_lock()
        check_set = options.set_open_plan is not None
    elif name == CLIP_STATUS_TOOL["name"] and options.set_open_plan is not None:
        command = _clip_status_command(options, arguments)
        lock = live_bridge_lock()
        check_set = True
    elif name == HAT_PREVIEW["name"]:
        read = _variation_preview_reader(options, arguments)
        lock = live_bridge_lock()
        check_set = True
    elif name == CLIP_CREATE_PREVIEW_TOOL["name"] and options.set_open_plan is not None:
        read = _clip_create_preview_reader(options, arguments)
        lock = live_bridge_lock()
        check_set = True
    elif name == CLIP_CREATE_APPLY_TOOL["name"] and options.approved_clip_create_id is not None:
        if arguments != {"plan_id": options.approved_clip_create_id} or state.get("clip_create_attempted"):
            raise RequestError(-32602, "Supply the approved clip preview ID before its first dispatch attempt.")
        clip_plan = _load_approved_clip_plan(options)
        expected_observation = clip_plan["observation_id"]
        read = _clip_create_apply_reader(options, clip_plan, state)
        lock = live_bridge_lock()
        check_set = True
    elif name == SAMPLE_LOAD_TOOL["name"] and options.set_open_plan is not None:
        read = _sample_load_reader(options, arguments)
        lock = live_bridge_lock()
        check_set = True
    elif name == VERIFY_SAMPLE_TOOL["name"] and options.set_open_plan is not None:
        preview = state.get("sample_load_preview")
        if preview is None or arguments != {"plan_id": preview["plan_id"]}:
            raise RequestError(-32602, "Supply the latest sample preview ID from this session.")
        expected_observation = preview["observation_id"]
        read = _sample_verification_reader(options, preview)
        lock = live_bridge_lock()
        check_set = True
    elif (name in {APPLY_AUTOMATED_SAMPLE_TOOL["name"], VERIFY_AUTOMATED_SAMPLE_TOOL["name"]}
          and options.approved_sample_load_id is not None):
        read, expected_observation = _approved_sample_reader(
            options, arguments, sample_attempted, verify=name == VERIFY_AUTOMATED_SAMPLE_TOOL["name"])
        lock = live_bridge_lock()
        check_set = True
    elif name == SAVE_AS_TOOL["name"] and options.set_open_plan is not None:
        read = _save_as_reader(options, arguments)
        lock = live_bridge_lock()
        check_set = True
    elif name == VERIFY_SAVE_AS_TOOL["name"] and options.set_open_plan is not None:
        plan = state.get("save_as_plan")
        if plan is None or arguments != {"plan_id": plan["id"]}:
            raise RequestError(-32602, "Supply the Save As plan ID from this session.")
        read = _save_as_verifier(options, plan)
        lock = nullcontext()
    elif (name in {APPLY_AUTOMATED_SAVE_TOOL["name"], VERIFY_AUTOMATED_SAVE_TOOL["name"]}
          and options.approved_save_as_id is not None):
        verify = name == VERIFY_AUTOMATED_SAVE_TOOL["name"]
        read = _approved_save_reader(options, arguments, save_attempted, verify=verify)
        lock = nullcontext() if verify else live_bridge_lock()
    elif name == "liveops_search_library" and arguments.keys() <= {"query"}:
        query = arguments.get("query", "")
        if not isinstance(query, str) or "\x00" in query:
            raise RequestError(-32602, "Query must be a text string.")
        command = [options.liveops, "library", "search", "--config", options.config, "--json", "--", query]
        lock = nullcontext()
    else:
        raise RequestError(-32602, "Unknown tool or unsupported arguments.")

    if state.get("save_as_plan") is not None and (check_set or name in {RENDER_TOOL["name"], OPEN_TOOL["name"]}):
        return _tool_response(
            {"error": {"code": "set_scope_retired",
                       "message": "A Save As handoff retired this Set scope. Verify the saved output here."}},
            True)
    try:
        if read is None:
            def read(_opened_set):
                return subprocess.run(command, capture_output=True, timeout=timeout, check=False), {}

        evidence = {}
        with lock:
            if check_set:
                process, evidence = _in_observed_set(options, expected_observation, read)
            else:
                process, _ = read(None)
            data = json.loads(process.stdout)
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object.")
            failed = process.returncode != 0
            if not failed and name == SAVE_AS_TOOL["name"]:
                data = _finish_save_as(state, data, evidence["observation_id"])
        if not failed:
            data = data | evidence
            if name == CLIP_CREATE_PREVIEW_TOOL["name"] or (name == HAT_PREVIEW["name"] and data.get("status") == "dry_run"):
                data = data | {"plan_id": _clip_plan_id(data)}
            if name == SAMPLE_LOAD_TOOL["name"]:
                data = data | {"plan_id": token_hex(16)}
                state["sample_load_preview"] = data
    except subprocess.TimeoutExpired:
        data, failed = {"error": {"code": "cli_timeout", "message": f"The CLI exceeded {timeout} seconds."}}, True
    except VariationMismatch as error:
        data, failed = {"status": "verification_failed", "plan_id": options.approved_clip_create_id,
                        "error": {"code": "verification_failed", "message": str(error)}}, True
    except BridgeBusy as error:
        data, failed = {"error": {"code": "bridge_busy", "message": str(error)}}, True
    except SetObservationError as error:
        data, failed = {"error": {"code": "set_changed", "message": str(error)}}, True
    except SetScopeRetired as error:
        data, failed = {"error": {"code": "set_scope_retired", "message": str(error)}}, True
    except (OSError, ValueError):
        data, failed = {"error": {"code": "cli_unavailable", "message": "The CLI produced no usable JSON."}}, True
    if (name == CLIP_CREATE_APPLY_TOOL["name"] and state.get("clip_create_attempted") and failed
            and data.get("error", {}).get("code") in {"cli_timeout", "cli_unavailable", "set_changed",
                                                     "set_scope_retired"}):
        data = {"status": "dispatch_unknown", "plan_id": options.approved_clip_create_id,
                "error": {"code": "dispatch_unknown",
                "message": "Clip creation was attempted. Inspect both clips in Live. Do not replay.",
                "cause": data["error"]["code"]}}
    if sample_attempted and failed and data.get("error", {}).get("code") in {
        "cli_timeout", "cli_unavailable", "set_changed", "set_scope_retired",
    }:
        data = {"status": "dispatch_unknown", "plan_id": sample_attempted[0],
                "error": {"code": "dispatch_unknown",
                          "message": "Sample import was attempted. Verify the slot before retrying."}}
    if save_attempted and failed and data.get("error", {}).get("code") in {"cli_timeout", "cli_unavailable"}:
        data = {"status": "dispatch_unknown", "plan_id": save_attempted[0],
                "error": {"code": "dispatch_unknown", "message": "Save As was attempted. Verify the output."}}
    return _tool_response(data, failed)


def dispatch(options, request, state):
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
        raise RequestError(-32600, "Invalid JSON-RPC request.")
    method = request["method"]
    if "id" not in request:
        if method == "notifications/initialized" and state["phase"] == "initializing":
            state["phase"] = "ready"
        return None
    if type(request["id"]) not in (int, str):
        raise RequestError(-32600, "Request ID must be an integer or string.")
    params = request.get("params", {})
    if not isinstance(params, dict):
        raise RequestError(-32602, "Request parameters must be an object.")
    if method == "ping":
        return {}
    if method == "initialize" and state["phase"] == "new" and isinstance(params.get("protocolVersion"), str):
        state["phase"] = "initializing"
        return {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}},
                "serverInfo": {"name": "abletonops-prototype", "version": "0.1.0"}}
    if state["phase"] != "ready":
        raise RequestError(-32002, "The MCP session is not initialized.")
    if method == "tools/list":
        return {"tools": available_tools(options)}
    if method == "tools/call":
        return call_tool(options, params, state)
    raise RequestError(-32601, "Method not supported.")


def serve(options, incoming, outgoing):
    state = {"phase": "new"}
    for line in incoming:
        request_id = None
        try:
            request = json.loads(line)
            if isinstance(request, dict) and type(request.get("id")) in (int, str):
                request_id = request.get("id")
            result = dispatch(options, request, state)
            if result is None:
                continue
            payload = {"result": result}
        except ValueError:
            payload = {"error": {"code": -32700, "message": "Invalid JSON."}}
        except RequestError as error:
            payload = {"error": {"code": error.code, "message": str(error)}}
        response = json.dumps({"jsonrpc": "2.0", "id": request_id, **payload})
        outgoing.write((response + "\n").encode("utf-8"))
        outgoing.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("offline", "live-read", "preview", "variation", "approved",
                                              "browser", "browser-approved", "audio", "session-audio"))
    parser.add_argument("--project-root", type=Path, help="Single operator-selected saved Set inventory root.")
    parser.add_argument("--livecontrol", type=Path)
    parser.add_argument("--liveops", type=Path, required=True)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--audio-wav", type=Path, help="Operator-selected WAV for the audio profile.")
    parser.add_argument("--audio-sha256", help="Expected WAV hash from export verification or Get-FileHash.")
    parser.add_argument("--session-root", type=Path, help="Approved root for saved Sets the Session audio tool may open.")
    parser.add_argument("--session-output-root", type=Path, help="Existing scratch folder outside source Projects.")
    parser.add_argument("--session-log", type=Path, help="The current Live log.")
    parser.add_argument("--approved-render-plan", type=Path, help="Enable render apply for this reviewed file.")
    parser.add_argument("--approved-render-id", help="ID from the reviewed render plan.")
    parser.add_argument("--approved-sample-load-plan", type=Path, help="Enable apply for this automated sample plan.")
    parser.add_argument("--approved-sample-load-id", help="ID from the reviewed automated sample plan.")
    parser.add_argument("--approved-save-as-plan", type=Path, help="Enable the reviewed automated Save As plan.")
    parser.add_argument("--approved-save-as-id", help="ID from the reviewed automated Save As plan.")
    parser.add_argument("--set-open-plan", type=Path, help="Bind Live inspection to a verified Set open plan.")
    parser.add_argument("--approved-set-open-id", help="Enable open for this reviewed Set plan ID.")
    parser.add_argument("--live-executable", type=Path, help="Installed Live executable for approved cold opens.")
    parser.add_argument("--clip-create-plan", type=Path, help="Enable clip creation for this reviewed preview.")
    parser.add_argument("--approved-clip-create-id", help="ID from the reviewed clip creation preview.")
    parser.add_argument("--reviewed-source-id", help="Operator review digest from the variation profile.")
    parser.add_argument("--browser-index-profile", default="local", help="Browser catalogue host profile.")
    parser.add_argument("--browser-device-route", choices=("native", "browser"), default="native")
    parser.add_argument("--native-preview-output", "--device-preview-output", type=Path,
                        help="New file for the Browser profile's preview.")
    parser.add_argument("--approved-native-plan", "--approved-device-plan", type=Path,
                        help="Exact preview for the browser-approved profile.")
    parser.add_argument("--approved-native-id", "--approved-device-id", help="Review ID from the device append preview.")
    options = parser.parse_args()
    if options.profile == "audio":
        if (options.audio_wav is None or not options.audio_wav.is_file()
                or not re.fullmatch(r"[0-9a-f]{64}", options.audio_sha256 or "")):
            parser.error("The audio profile requires an existing --audio-wav and its lowercase --audio-sha256.")
        if options.set_open_plan is not None:
            parser.error("The audio profile works from a WAV file and cannot bind a Live Set.")
        options.audio_wav = options.audio_wav.resolve()
    elif options.audio_wav is not None or options.audio_sha256 is not None:
        parser.error("The audio file and digest require the audio profile.")
    elif options.config is None and options.profile != "session-audio":
        parser.error("--config is required for this profile.")
    session_paths = (options.session_root, options.session_output_root, options.session_log)
    if options.profile == "session-audio":
        if (options.set_open_plan is not None or any(path is None for path in session_paths)
                or not options.session_root.is_dir() or not options.session_output_root.is_dir()
                or not options.session_log.is_file()):
            parser.error("Session audio requires an approved Set root, output folder and Live log.")
        options.session_root, options.session_output_root, options.session_log = (
            path.resolve(strict=True) for path in session_paths)
    elif any(path is not None for path in session_paths):
        parser.error("Session audio paths require the session-audio profile.")
    if options.reviewed_source_id is not None and (options.profile not in {"variation", "approved"}
            or not re.fullmatch(r"[0-9a-f]{64}", options.reviewed_source_id)):
        parser.error("Supply a variation source review SHA-256 ID for variation or approved only.")
    if options.profile in {"offline", "live-read", "preview", "variation", "browser", "audio", "session-audio"} and any(
            value is not None for key, value in vars(options).items()
            if key.startswith("approved_") or key in ("clip_create_plan", "live_executable")):
        parser.error("Write approvals require the approved profile.")
    if options.profile == "offline" and options.set_open_plan is not None:
        parser.error("Offline mode cannot bind a live Set.")
    if options.project_root is not None:
        if options.profile != "offline" or not options.project_root.is_dir():
            parser.error("--project-root requires an existing directory and the offline profile.")
        options.project_root = options.project_root.resolve(strict=True)
    if options.profile in {"preview", "variation", "browser", "browser-approved"} and options.set_open_plan is None:
        parser.error("This profile requires --set-open-plan.")
    for name in ("liveops", "livecontrol", "config"):
        path = getattr(options, name)
        if (name == "livecontrol" and options.profile in {"offline", "audio", "session-audio"}
                or name == "config" and options.profile in {"audio", "session-audio"} and path is None):
            continue
        if path is None or not path.is_file():
            parser.error(f"--{name} must refer to an existing file.")
        if name != "config" and path.resolve().suffix.lower() != ".exe":
            parser.error(f"--{name} must refer to an installed Windows executable.")
        setattr(options, name, path.resolve())
    if (options.approved_render_plan is None) != (options.approved_render_id is None):
        parser.error("Supply --approved-render-plan and --approved-render-id together.")
    if options.approved_render_plan is not None:
        if (not options.approved_render_plan.is_file()
                or not re.fullmatch(r"[0-9a-f]{64}", options.approved_render_id)):
            parser.error("Provide an existing render plan and its 64-character lowercase SHA-256 ID.")
        options.approved_render_plan = options.approved_render_plan.resolve()
    if (options.approved_sample_load_plan is None) != (options.approved_sample_load_id is None):
        parser.error("Supply --approved-sample-load-plan and --approved-sample-load-id together.")
    if options.approved_sample_load_plan is not None:
        if (options.set_open_plan is None or not options.approved_sample_load_plan.is_file()
                or not re.fullmatch(r"[0-9a-f]{64}", options.approved_sample_load_id)):
            parser.error("Provide a Set open plan, the automated sample preview and its 64-character SHA-256 ID.")
        options.approved_sample_load_plan = options.approved_sample_load_plan.resolve()
    if (options.approved_save_as_plan is None) != (options.approved_save_as_id is None):
        parser.error("Supply --approved-save-as-plan and --approved-save-as-id together.")
    if options.approved_save_as_plan is not None:
        if (options.set_open_plan is None or not options.approved_save_as_plan.is_file()
                or not re.fullmatch(r"[0-9a-f]{64}", options.approved_save_as_id)):
            parser.error("Provide a Set open plan, the automated Save As preview and its 64-character SHA-256 ID.")
        options.approved_save_as_plan = options.approved_save_as_plan.resolve()
    if options.set_open_plan is not None:
        if not options.set_open_plan.is_file():
            parser.error("--set-open-plan must refer to an existing Set open plan.")
        options.set_open_plan = options.set_open_plan.resolve()
    if options.approved_set_open_id is not None:
        if options.set_open_plan is None or not re.fullmatch(r"[0-9a-f]{64}", options.approved_set_open_id):
            parser.error("Provide --set-open-plan and its 64-character lowercase SHA-256 ID.")
    if options.live_executable is not None:
        if options.approved_set_open_id is None or not options.live_executable.is_file():
            parser.error("--live-executable requires an approved Set open plan and an existing executable.")
        options.live_executable = options.live_executable.resolve()
    if (options.clip_create_plan is None) != (options.approved_clip_create_id is None):
        parser.error("Supply --clip-create-plan and --approved-clip-create-id together.")
    if options.clip_create_plan is not None:
        if (options.set_open_plan is None or not options.clip_create_plan.is_file()
                or not re.fullmatch(r"[0-9a-f]{64}", options.approved_clip_create_id)):
            parser.error("Provide a Set open plan, the reviewed clip preview and its 64-character SHA-256 ID.")
        options.clip_create_plan = options.clip_create_plan.resolve()
    if options.profile == "browser":
        if options.native_preview_output is None or options.native_preview_output.exists():
            parser.error("The browser profile requires a new --native-preview-output file.")
        options.native_preview_output = options.native_preview_output.resolve()
    if options.profile == "browser-approved":
        if (options.approved_native_plan is None or not options.approved_native_plan.is_file()
                or not re.fullmatch(r"[0-9a-f]{64}", options.approved_native_id or "")):
            parser.error("The browser-approved profile requires the reviewed native plan and ID.")
        options.approved_native_plan = options.approved_native_plan.resolve()
    elif options.approved_native_plan is not None or options.approved_native_id is not None:
        parser.error("Native insertion approvals require the browser-approved profile.")
    serve(options, sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    main()
