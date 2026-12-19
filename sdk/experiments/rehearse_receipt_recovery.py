"""Rehearse a lost reply against real Live reads with the write intercepted."""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import abletonops_mcp as mcp
from opencode.campaign import read_json
from receipt_handoff import presentation


def read_cli(*command):
    process = subprocess.run([*command, "--json"], capture_output=True, timeout=30, check=False)
    result = json.loads(process.stdout)
    if process.returncode and "error" not in result:
        raise RuntimeError(result)
    return result


def snapshot(liveops, livecontrol, receipt, open_plan):
    observed = read_cli(liveops, "set", "verify-open", "--plan", str(open_plan),
                        "--expected-plan-id", read_json(open_plan)["id"])
    if observed.get("observation_id") != receipt["observation_id"] or observed.get("set") != receipt["set_path"]:
        raise ValueError("The open Set observation differs from the preview.")
    track = receipt["track"]
    return {
        "inventory": read_cli(livecontrol, "inspect"),
        "source": read_cli(livecontrol, "clip", "read", "--track", track, "--scene",
                           str(receipt["request"]["from_scene"]), "--extended"),
        "destination": read_cli(livecontrol, "clip", "status", "--track", track, "--scene", str(receipt["scene"])),
    }


def intercept_dispatch(options, scratch):
    """Use the bridge's reservation code in an isolated directory."""
    run = subprocess.run
    reads = []
    intercepted = []

    def lose_reply(command, **kwargs):
        executable = Path(command[0]).resolve()
        action = tuple(command[1:3])
        if executable == options.livecontrol.resolve() and action == ("clip", "create"):
            intercepted.append(action)
            raise subprocess.TimeoutExpired(command, 0)
        if (executable == options.liveops.resolve() and action == ("set", "verify-open")) or (
            executable == options.livecontrol.resolve()
            and (command[1] == "inspect" or action in {("device", "tree"), ("clip", "read"), ("song", "read")})
        ):
            reads.append(list(command[1:3]))
            return run(command, **kwargs)
        raise RuntimeError(f"Rehearsal refused unexpected command: {executable.name} {action}")

    request = {"name": "livecontrol_apply_clip_create", "arguments": {"plan_id": options.approved_clip_create_id}}
    retry_error = None
    with patch("bridge_lock.gettempdir", return_value=str(scratch)), patch.object(mcp.subprocess, "run", lose_reply):
        response = mcp.call_tool(options, request, {})["structuredContent"]
        try:
            mcp.call_tool(options, request, {})
        except mcp.RequestError as error:
            retry_error = str(error)
    return {
        "reply": response,
        "same_receipt_retry_from_fresh_session": retry_error,
        "isolated_attempt_reservations": sorted(p.name for p in (scratch / "abletonops-clip-attempts").glob("*")),
        "intercepted_dispatches": len(intercepted),
        "live_read_commands": reads,
    }


def rehearse(preview, open_plan, liveops, livecontrol):
    row = read_json(preview / "result.json")
    receipt, = [event["result"] for event in row["host_calls"] if event["result"].get("status") == "dry_run"]
    view = row["operator_views"][-1]
    plan_id = receipt["plan_id"]
    if (view.get("status") != "operator_review" or view.get("plan_id") != plan_id
            or mcp._clip_plan_id({k: v for k, v in receipt.items() if k != "plan_id"}) != plan_id):
        raise ValueError("The operator view and verified receipt differ.")
    before = snapshot(liveops, livecontrol, receipt, open_plan)
    if (before["destination"].get("error", {}).get("code") != "empty_slot"
            or before["source"] != receipt["source"] or before["inventory"] != receipt["before"]):
        raise ValueError("The receipt's source or Session inventory changed.")
    decline_view = presentation({"action": "decline"}, [], receipt["observation_id"], plan_id)
    after_decline = snapshot(liveops, livecontrol, receipt, open_plan)
    with TemporaryDirectory() as directory:
        scratch = Path(directory)
        receipt_path = scratch / "receipt.json"
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        argv = ["abletonops_mcp.py", "--profile", "approved", "--liveops", liveops, "--livecontrol", livecontrol,
                "--config", str(preview / "library.toml"), "--set-open-plan", str(open_plan),
                "--reviewed-source-id", receipt["reviewed_source_id"],
                "--clip-create-plan", str(receipt_path), "--approved-clip-create-id", plan_id]
        with patch.object(sys, "argv", argv), patch.object(mcp, "serve") as setup:
            mcp.main()
        proof = intercept_dispatch(setup.call_args.args[0], scratch)
    after = snapshot(liveops, livecontrol, receipt, open_plan)
    passed = (decline_view == {"status": "declined"} and before == after_decline == after
              and proof["reply"].get("status") == "dispatch_unknown"
              and proof["intercepted_dispatches"] == len(proof["isolated_attempt_reservations"]) == 1
              and "already attempted" in (proof["same_receipt_retry_from_fresh_session"] or ""))
    return {"passed": passed, "set": receipt["set_path"], "plan_id": plan_id, "decline_view": decline_view,
            "decline_matches_baseline": before == after_decline, "independent_readback_unchanged": before == after,
            "before": before, "after": after, **proof}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preview", type=Path, help="host preview run directory")
    parser.add_argument("open_plan", type=Path, help="reviewed open Set plan")
    parser.add_argument("evidence", type=Path, help="new JSON evidence file")
    args = parser.parse_args()
    liveops, livecontrol = shutil.which("liveops"), shutil.which("livecontrol")
    if not liveops or not livecontrol:
        parser.error("The LiveOps and LiveControl executables must be on PATH.")
    if args.evidence.exists():
        parser.error("Choose a new evidence file.")
    result = rehearse(args.preview.resolve(), args.open_plan.resolve(), liveops, livecontrol)
    with args.evidence.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps({key: result[key] for key in ("passed", "intercepted_dispatches", "reply")}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
