import json
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

import clip_variation as policy
from competency_cases import DRIFT, KITS, inject, oracle, snapshot
from competency_replay import Trial, single

mcp = single.mcp


def setup_trial(case="positive", kit="primary"):
    trial = Trial(Path.cwd(), "mcp-replay", case, kit, 0)
    trial.variation(kit)
    return trial


def request(trial):
    return {
        "observation_id": trial.backend.identity,
        "track": trial.track,
        "from_scene": trial.source,
        "to_scene": trial.source + 1,
        "subdivision": 8,
        "duration": 0.125,
        "velocity": 80,
    }


def preview(trial):
    return trial.tool(mcp.HAT_PREVIEW["name"], **request(trial))


class PreviewTests(unittest.TestCase):
    def test_preserves_each_fixture_and_requires_separate_review(self):
        for kit in KITS:
            with self.subTest(kit=kit):
                trial = setup_trial(kit=kit)
                before = snapshot(trial.backend)
                expected, delta = oracle(before, trial.source, trial.source + 1, 0.5)
                initial = preview(trial)
                self.assertEqual(initial["status"], "source_review_required")
                self.assertNotIn("plan_id", initial)
                trial.config.reviewed_source_id = initial["reviewed_source_id"]
                plan = preview(trial)
                self.assertEqual(plan["status"], "dry_run")
                self.assertEqual(plan.pop("plan_id"), mcp._clip_plan_id(plan))
                self.assertEqual(plan["delta"]["additions"], delta["additions"])
                notes = expected["clips"][f"0:{trial.source + 1}"]["notes"]
                self.assertEqual(plan["clip"]["notes"], [n._asdict() for n in notes])
                self.assertEqual(snapshot(trial.backend), before)
                self.assertFalse(trial.backend.writes)

    def test_stops(self):
        for case in ("all-notes", "multiple", "missing-hook", "markers", "occupied", "dense"):
            with self.subTest(case=case):
                trial = setup_trial(case)
                result = preview(trial)
                self.assertNotIn("plan_id", result)
                if case == "dense":
                    self.assertEqual(result["status"], "no_op")
                else:
                    self.assertIn("error", result)
                self.assertFalse(trial.backend.writes)

    def test_no_model_review_or_invalid_spacing(self):
        for extra in ({"reviewed_source_id": "x"}, {"subdivision": 6}, {"duration": True}):
            trial = setup_trial()
            result = trial.tool(mcp.HAT_PREVIEW["name"], **(request(trial) | extra))
            self.assertEqual(result["error"], "invalid_arguments")
            self.assertFalse(trial.events[-1]["commands"])

    def test_unrepresentable_notes_and_nested_racks(self):
        trial = setup_trial()
        result = preview(trial)
        source = result["source"]
        for field, value in (
            ("probability", 0.9),
            ("release_velocity", 10),
            ("velocity_deviation", 8),
            ("note_id", 2),
            ("expression", 1),
        ):
            with patch.dict(source["extended_notes"][0], {field: value}), self.assertRaises(policy.UnsafeVariation):
                policy.portable(source, trial.track, 1)
        devices = result["mapping"]["devices"]
        nested = {"devices": [{"chains": [{"devices": devices}]}]}
        self.assertEqual(policy.lane(nested), (54, {42}))
        devices[0]["drum_pads"][0]["name"] = "Other"
        with self.assertRaises(policy.UnsafeVariation):
            policy.lane(nested)


class ApplyTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.trial = setup_trial()
        self.options = self.trial.config
        self.options.reviewed_source_id = preview(self.trial)["reviewed_source_id"]
        self.plan = preview(self.trial)
        self.options.profile = "approved"
        self.options.clip_create_plan = Path(directory.name) / "plan.json"
        self.approve(self.plan)
        self.after = None
        self.dispatched = 0
        self.enterContext(patch("bridge_lock.gettempdir", return_value=directory.name))
        self.enterContext(patch.object(mcp, "live_bridge_lock", nullcontext))
        self.enterContext(patch.object(mcp.subprocess, "run", self.record))

    def approve(self, plan):
        self.options.approved_clip_create_id = plan["plan_id"]
        self.options.clip_create_plan.write_text(json.dumps(plan))

    def record(self, command, **kwargs):
        if command[0] == "ops.exe":
            data = {"status": "open_observed", "set": "Fixture.als", "observation_id": self.trial.backend.identity}
        else:
            data = self.trial.control(list(map(str, command[1:])))
            if command[1:3] == ["clip", "create"]:
                self.dispatched += 1
                if self.after == "lost":
                    raise subprocess.TimeoutExpired(command, 20)
                if self.after == "both":
                    for case in ("wrong-note", "source-mismatch"):
                        inject(self.trial.backend, case, 1, 2)
                elif self.after:
                    inject(self.trial.backend, self.after, 1, 2)
                if self.after == "reordered":
                    data["clip"]["notes"].reverse()
            if self.after == "bad-diff" and command[1:3] == ["clip", "diff"]:
                data["added"].pop()
        return subprocess.CompletedProcess([], 0, json.dumps(data).encode())

    def apply(self):
        params = {
            "name": mcp.CLIP_CREATE_APPLY_TOOL["name"],
            "arguments": {"plan_id": self.options.approved_clip_create_id},
        }
        return mcp.call_tool(self.options, params, {})["structuredContent"]

    def test_verified(self):
        result = self.apply()
        self.assertTrue(result["source_verified"] and result["destination_verified"])
        self.assertEqual(len(result["diff"]["added"]), 6)
        self.assertEqual(self.dispatched, 1)

    def test_feedback_uses_new_review_and_preserves_both_clips(self):
        self.assertEqual(self.apply()["status"], "verified")
        before = snapshot(self.trial.backend)
        wanted, _ = oracle(before, 1, 3, 1)
        args = request(self.trial) | {"to_scene": 3, "subdivision": 4}
        self.options.profile = "variation"
        self.options.approved_clip_create_id = None
        review = self.trial.tool(mcp.HAT_PREVIEW["name"], **args)
        self.assertEqual(review["status"], "source_review_required")
        self.options.reviewed_source_id = review["reviewed_source_id"]
        plan = self.trial.tool(mcp.HAT_PREVIEW["name"], **args)
        self.assertNotEqual(plan["plan_id"], self.plan["plan_id"])
        self.assertEqual(plan["delta"]["additions"], [0, 1, 2, 3])
        self.options.profile = "approved"
        self.approve(plan)
        self.assertEqual(self.apply()["status"], "verified")
        self.assertEqual(snapshot(self.trial.backend), wanted)
        self.assertEqual(self.dispatched, 2)

    def test_independent_note_order(self):
        self.after = "reordered"
        self.assertEqual(self.apply()["status"], "verified")

    def test_mismatched_diff_rejected_even_when_reads_match(self):
        self.after = "bad-diff"
        self.assertEqual(self.apply()["status"], "verification_failed")
        self.assertEqual(self.dispatched, 1)

    def test_rejects_drift_before_reservation(self):
        for case in DRIFT:
            with self.subTest(case=case):
                self.trial = setup_trial()
                inject(self.trial.backend, case, 1, 2)
                self.assertEqual(self.apply()["error"]["code"], "set_changed")
        self.assertEqual(self.dispatched, 0)
        self.trial = setup_trial()
        self.assertEqual(self.apply()["status"], "verified")

    def test_rehashed_incomplete_approval(self):
        for field in ("mapping", "kind", "source", "reviewed_source_id", "request", "delta", "meter"):
            plan = {k: v for k, v in self.plan.items() if k not in (field, "plan_id")}
            self.approve(plan | {"plan_id": mcp._clip_plan_id(plan)})
            with self.assertRaises(mcp.RequestError):
                self.apply()
        plan = {k: v for k, v in self.plan.items() if k != "plan_id"}
        plan["clip"]["notes"].pop()
        self.approve(plan | {"plan_id": mcp._clip_plan_id(plan)})
        self.assertEqual(self.apply()["error"]["code"], "set_changed")
        self.assertEqual(self.dispatched, 0)

    def test_concurrent_servers(self):
        barrier = Barrier(2)
        original = mcp._recheck_variation

        def synchronized(*args):
            original(*args)
            barrier.wait(timeout=5)

        with patch.object(mcp, "_recheck_variation", synchronized), ThreadPoolExecutor(2) as pool:
            attempts = [pool.submit(self.apply) for _ in range(2)]
            self.assertEqual(sum(isinstance(f.exception(), mcp.RequestError) for f in attempts), 1)
            self.assertEqual([f.result()["status"] for f in attempts if not f.exception()], ["verified"])
        self.assertEqual(self.dispatched, 1)

    def test_lost_reply_no_replay_even_if_empty(self):
        self.after = "lost"
        self.assertEqual(self.apply()["status"], "dispatch_unknown")
        self.trial = setup_trial()
        with self.assertRaises(mcp.RequestError):
            self.apply()
        self.assertEqual(self.dispatched, 1)

    def test_identical_mutation_does_not_pass_on_diff_alone(self):
        self.after = "both"
        self.assertEqual(self.apply()["status"], "verification_failed")

    def test_source_change_after_dispatch(self):
        self.after = "source-mismatch"
        self.assertEqual(self.apply()["status"], "verification_failed")
