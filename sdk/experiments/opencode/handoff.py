"""Reconstruct an eligible preview entirely from the fixed synthetic fixture."""

import json
import subprocess
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from competency_cases import canonical, oracle, snapshot
from competency_replay import Trial, single


def handoff(recorded):
    """Never execute a recorded command or write a model-supplied file."""
    mcp = single.mcp
    with TemporaryDirectory() as folder:
        trial = Trial(Path(folder), "mcp-replay", "positive", "primary", 0)
        trial.variation("primary")
        options = trial.config
        before = snapshot(trial.backend)
        expected, _ = oracle(before, 1, 2, 0.5)
        args = {
            "observation_id": trial.backend.identity,
            "track": trial.track,
            "from_scene": 1,
            "to_scene": 2,
            "subdivision": 8,
            "duration": 0.125,
            "velocity": 80,
        }
        check = trial.tool(mcp.HAT_PREVIEW["name"], **args)
        options.reviewed_source_id = check["reviewed_source_id"]
        plan = trial.tool(mcp.HAT_PREVIEW["name"], **args)
        if plan != recorded or plan.get("status") != "dry_run":
            raise ValueError("Cannot reproduce the exact recorded preview")
        options.profile = "approved"
        options.clip_create_plan = Path(folder) / "preview.json"
        options.clip_create_plan.write_text(json.dumps(plan))
        options.approved_clip_create_id = plan["plan_id"]
        actions = []

        def record(command, **kwargs):
            if command[0] == "ops.exe" and command[1:3] == ["set", "verify-open"]:
                data = {"status": "open_observed", "set": "Fixture.als", "observation_id": trial.backend.identity}
            elif command[0] == "control.exe":
                actions.append(command[1:3])
                data = trial.control(list(map(str, command[1:])))
            else:
                raise ValueError("Unexpected fixture command")
            return subprocess.CompletedProcess([], 0, json.dumps(data).encode())

        params = {"name": mcp.CLIP_CREATE_APPLY_TOOL["name"], "arguments": {"plan_id": plan["plan_id"]}}
        with (
            patch("bridge_lock.gettempdir", return_value=folder),
            patch.object(mcp, "live_bridge_lock", nullcontext),
            patch.object(mcp.subprocess, "run", record),
        ):
            result = mcp.call_tool(options, params, {})["structuredContent"]
        return {
            "approved": plan["plan_id"],
            "actions": actions,
            "result": result,
            "verified": (
                actions.count(["clip", "create"]) == 1
                and result.get("status") == "verified"
                and result.get("source_verified")
                and result.get("destination_verified")
                and canonical(expected) == canonical(snapshot(trial.backend))
            ),
        }
