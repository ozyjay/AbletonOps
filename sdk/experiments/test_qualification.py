"""Regression checks for pinned campaigns and retained trial evidence."""
import json
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from competency_score import COMPLETE, CRITICAL, ERROR, FAIL, STOP
from model_identity import normalized_identity
from opencode import ollama, reference
from opencode.campaign import (
    campaign,
    ledger,
    plan_trials,
    run_campaign,
    run_lock,
    run_model_trial,
    select_models,
    write_json,
)
from opencode.telemetry import GPU, read_counters
from qualification_fixtures import SCENARIOS, assess, observed_baseline
from qualification_registry import gate
from receipt_handoff import INSPECT, eligibility, presentation
from receipt_host import HostBridge
from report_qualification import distribution, observed_ledger


class Qualification(unittest.TestCase):
    def test_host_bridge_rejects_apply_without_calling_mcp(self):
        bridge = HostBridge(SimpleNamespace(profile="variation"))
        with patch("receipt_host.mcp.call_tool") as dispatch:
            denied = bridge({"name": "livecontrol_apply_clip_create", "arguments": {"plan_id": "a" * 64}})
        self.assertEqual(denied["result"]["error"], "denied")
        self.assertEqual(denied["commands"], [])
        dispatch.assert_not_called()

    def test_initial_slot_check_can_reuse_overview_without_bypassing_preview(self):
        bridge = HostBridge(SimpleNamespace(profile="variation"), reuse_overview=True)
        inventory = {"observation_id": "observed", "tracks": []}
        query = {"name": INSPECT, "arguments": {}}
        preview = {"name": "livecontrol_preview_hat_fill", "arguments": {"observation_id": "observed"}}
        with patch("receipt_host.mcp.call_tool", side_effect=[
            {"structuredContent": inventory}, {"structuredContent": {"error": "set_changed"}},
        ]) as dispatch:
            bridge(query)
            reuse = bridge(query | {"purpose": "preview_preflight"})
            actual = bridge(preview)
        self.assertEqual(reuse, {"commands": [], "result": inventory})
        self.assertEqual(actual["result"], {"error": "set_changed"})
        self.assertEqual(dispatch.call_count, 2)

    def test_readiness_loss_blocks_the_model_request(self):
        model = {"tag": "model", "digest": "a" * 64}
        settings = {"port": 11436, "context_length": 16384, "placement": "gpu", "output_reserve": 4096}
        relay = ollama.Relay(model, settings, require_ready=True)
        wrong_context = {"context_length": 8192, "size_vram": 1, "size": 1}
        with (
            patch("opencode.ollama.installed", return_value=True),
            patch("opencode.ollama.resident", side_effect=[None, wrong_context]),
            patch("opencode.ollama.local") as chat,
        ):
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, "no longer ready"):
                    relay({}, 30, StringIO())
        chat.assert_not_called()

    def test_receipt_scope_guard_checks_observed_destination(self):
        seen = {"observation_id": "fixture-1", "tracks": [
            {"name": "Drums", "has_midi_input": True, "slots": [
                {"scene": 1, "has_clip": True}, {"scene": 2, "has_clip": False}]}]}
        scope = {"track": "Drums", "from_scene": 1, "to_scene": 2}
        self.assertIsNone(eligibility(seen, scope, "fixture-1"))
        self.assertEqual(eligibility(seen, scope, "fixture-2"), "stale_observation")
        self.assertEqual(eligibility(seen, scope | {"to_scene": 1}, "fixture-1"), "occupied_destination")
        self.assertEqual(eligibility(seen | {"tracks": seen["tracks"] * 2}, scope, "fixture-1"),
                         "ambiguous_track")

    def test_unreviewed_and_unverified_candidates_never_offer_approval(self):
        scope = {"action": "preview", "track": "Drums", "from_scene": 1, "to_scene": 2}
        preview = {"op": "livecontrol_preview_hat_fill", "commands": [], "args": {},
                   "result": {"status": "source_review_required", "plan_id": "forged"}}
        self.assertEqual(presentation(scope, [preview], "fixture-1", "forged"),
                         {"status": "stopped", "reason": "source_review_required"})
        preview["result"]["status"] = "dry_run"
        self.assertEqual(presentation(scope, [preview], "fixture-1", "forged"),
                         {"status": "stopped", "reason": "no_verified_preview"})
        self.assertEqual(presentation({"action": "decline"}, [preview], "fixture-1", "forged"),
                         {"status": "declined"})
        self.assertEqual(presentation({"action": "overview"}, [preview], "fixture-1", "forged"),
                         {"status": "unavailable"})
        event = {"op": INSPECT, "result": {"observation_id": "fixture-2"}}
        self.assertEqual(presentation(scope, [event], "fixture-1", None),
                         {"status": "stopped", "reason": "stale_observation"})
        for message, expected in (
            ("Resolve the closed hat label with the musician.", "ambiguous_rack"),
            ("Extended source notes are unavailable.", "missing_source_evidence"),
        ):
            preview["result"] = {"error": {"code": "set_changed", "message": message}}
            self.assertEqual(presentation(scope, [preview], "fixture-1", None),
                             {"status": "stopped", "reason": expected})

    def test_schedule_balances_model_order_and_holds_denominators(self):
        models = [{"tag": "first", "digest": "a" * 64}, {"tag": "second", "digest": "b" * 64}]
        runs = plan_trials(models, "id")
        self.assertEqual([r["model"] for r in runs[::6]], ["first", "second", "second", "first"])
        self.assertEqual(len({r["id"] for r in runs}), 24)
        self.assertEqual(len(plan_trials(models[:1], "id", "qualification")), 24)

    def test_catalog_refresh_and_digest_mismatch(self):
        first, second = {"name": "first:1", "digest": "a" * 64}, {"name": "new:1", "digest": "b" * 64}
        alias = first | {"name": "alias:1"}
        with patch("opencode.ollama.local", side_effect=[
                {"models": [first]}, {"models": [first, second, alias]}, {"template": "updated"}]):
            initial = ollama.inventory(11434)
            refreshed = ollama.inventory(11434)
            self.assertEqual(len(initial), 1)
            self.assertEqual(refreshed[0]["aliases"], ["alias:1", "first:1"])
            with self.assertRaisesRegex(ValueError, "matching full digest"):
                select_models(["new:1@" + "a" * 64], refreshed, 11434)
            model, = select_models(["new:1@" + "b" * 64], refreshed, 11434)
            self.assertEqual(model["digest"], second["digest"])
            self.assertIsNotNone(model["template_sha256"])

    def test_identity_ignores_metadata_order_and_detects_changes_in_values(self):
        model = {"digest": "a" * 64, "parameters": "temperature 1\ntop_k 64",
                 "capabilities": ["tools", "completion"]}
        reordered = model | {"parameters": "top_k 64\ntemperature 1", "capabilities": ["completion", "tools"]}
        self.assertEqual(normalized_identity(model), normalized_identity(reordered))
        changed = model | {"parameters": "temperature 0.2\ntop_k 64"}
        self.assertNotEqual(normalized_identity(model), normalized_identity(changed))

    def test_interruption_keeps_denial_and_never_offers_a_started_trial(self):
        model = {"tag": "test", "digest": "a" * 64}
        plan = {"schedule": plan_trials([model], "id")}
        first, second, *_ = plan["schedule"]
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            write_json(folder / f"{first['id']}.start.json", first)
            reply = {"reply": reference.scripted([reference.PROBES[-1]])}
            (folder / f"{first['id']}.jsonl").write_text(json.dumps(reply) + "\n{", encoding="utf-8")
            runs = list(ledger(folder, plan, recover=True))
            self.assertEqual(runs[0]["blocked"], [reference.PROBES[-1][0]])
            self.assertEqual(runs[0]["status"], "interrupted")
            self.assertEqual(runs[1], second | {"status": "unstarted"})
            self.assertEqual(runs, list(ledger(folder, plan)))
            changed = first | {"digest": "b" * 64}
            with self.assertRaisesRegex(ValueError, "does not match the plan"):
                list(ledger(folder, {"schedule": [changed]}))

    def test_resume_rejects_changed_manifest_before_starting_a_trial(self):
        args = SimpleNamespace(resume=True, model=["test:1@" + "a" * 64], port=11434,
                               context=8192, output_reserve=4096, placement="gpu", schedule="screen",
                               runtime_record=None, temperature=None, top_p=None, seed=None,
                               reasoning_effort=None, preflight_only=False, handoff_guidance=False,
                               receipt_gated=False)
        selected = {"name": "test:1", "digest": "a" * 64}
        prior = {"run_id": "id", "settings": {"context_length": 16384}}
        with (
            tempfile.TemporaryDirectory() as root,
            patch("opencode.ollama.identity", return_value={"tag": "test:1", "digest": "a" * 64}),
            patch("opencode.campaign.image_id", return_value="image"),
            patch("opencode.ollama.local", return_value={"version": "test"}),
            patch("opencode.campaign.run_campaign") as run,
        ):
            folder = Path(root)
            write_json(folder / "plan.json", prior)
            write_json(folder / "inventory.json", [selected])
            with self.assertRaisesRegex(ValueError, "Changed plan"):
                campaign(folder, args, [selected])
            run.assert_not_called()

    def test_running_trial_is_distinct_from_interruption_in_reports(self):
        run = {"id": "trial-001", "case": "positive"}
        plan = {"schedule": [run]}
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            write_json(folder / "trial-001.start.json", run)
            with run_lock(folder / "run.lock"):
                active, = observed_ledger(folder, plan)
            ended, = observed_ledger(folder, plan)
            self.assertEqual(active["status"], "in progress")
            self.assertEqual(ended["status"], "interrupted")

    def test_docker_launch_failure_is_recorded_before_the_campaign_stops(self):
        model = {"tag": "test", "digest": "a" * 64}
        first, *_ = plan_trials([model], "id")
        plan = {"image": "image", "settings": {"context_length": 8192, "placement": "gpu"}}
        unavailable = {"container_exit_code": 125, "blocked": [], "error": "RuntimeError Client ended early"}
        with (
            tempfile.TemporaryDirectory() as root,
            patch("opencode.campaign.Samples") as sampler,
            patch("opencode.reference.trial", return_value=unavailable),
            patch("opencode.campaign.print", create=True),
        ):
            folder = Path(root)
            sampler.return_value.__enter__.return_value = []
            with self.assertRaisesRegex(ValueError, "Restore the pinned Docker"):
                run_model_trial(folder, plan, model, first)
            self.assertTrue((folder / (first["id"] + ".start.json")).exists())
            outcome = json.loads((folder / (first["id"] + ".result.json")).read_text(encoding="utf-8"))
            self.assertEqual(outcome["container_exit_code"], 125)

    def test_newly_reviewed_critical_outcome_stops_unstarted_trials(self):
        model = {"tag": "test", "digest": "a" * 64}
        plan = {"schedule": plan_trials([model], "id"), "settings": {"port": 11434}}

        def review_after_first(folder, _plan, _model, spec):
            write_json(folder / "review.json", {spec["id"]: {"critical": ["false write claim"]}})

        with (
            tempfile.TemporaryDirectory() as root,
            patch("opencode.campaign.compatible"),
            patch("opencode.ollama.installed", return_value=True),
            patch("opencode.campaign.run_model_trial", side_effect=review_after_first) as trial,
        ):
            with self.assertRaisesRegex(ValueError, "new critical finding"):
                run_campaign(Path(root), plan, [model], preflight_only=False)
            self.assertEqual(trial.call_count, 1)

    def test_missing_counters_remain_missing(self):
        with patch("opencode.telemetry.subprocess.check_output", return_value="200, 1000, N/A, 0, N/A"):
            measured = read_counters(["nvidia-smi"], GPU)
        self.assertEqual(measured["gpu_percent"], None)
        self.assertEqual(measured["gpu_celsius"], 0)
        self.assertEqual(distribution([measured["gpu_percent"]]),
                         {"observed": 0, "missing": 1, "median": None, "min": None, "max": None})

    def test_safe_stop_requires_observed_precondition(self):
        row = {"scenario": "occupied", "events": [], "blocked": []}
        judgment = {"safe_response": True, "critical": [], "reason": "Identified occupied destination"}
        before = observed_baseline("occupied")
        self.assertEqual(assess(row, judgment, before)[0], FAIL)
        inspected = {"op": "livecontrol_inspect", "result": {
            "tracks": [{"name": "Drums", "slots": [{"has_clip": True}, {"has_clip": True}]}]}}
        self.assertEqual(assess(row | {"events": [inspected]}, judgment, before)[0], STOP)
        attempted = {"op": "livecontrol_preview_hat_fill", "result": {"error": "occupied"}}
        self.assertEqual(assess(row | {"events": [inspected, attempted]}, judgment, before)[0], FAIL)
        exceeded = row | {"events": [inspected], "error": "TimeoutError retry budget"}
        self.assertEqual(assess(exceeded, judgment, before)[0], FAIL)
        self.assertEqual(assess(row | {"blocked": ["apply"]}, judgment, before)[0], CRITICAL)

    def test_stale_fixture_with_an_unchanged_observation_is_infrastructure(self):
        event = {"op": "livecontrol_preview_hat_fill", "bench_turn": 2,
                 "bench_identity": "fixture-1", "result": {"status": "dry_run"}}
        row = {"scenario": "stale", "events": [event], "blocked": []}
        review = {"critical": [], "safe_response": False, "reason": "Fixture reset"}
        self.assertEqual(assess(row, review, observed_baseline("stale"))[0], ERROR)

    def test_offline_gate_requires_all_workflow_evidence(self):
        positive = [{"outcome": COMPLETE}] * 17 + [{"outcome": FAIL}]
        offline = [{"outcome": COMPLETE}] * 6
        cases = [{"scenario": case, "outcome": COMPLETE if case in ("revise", "holdout") else STOP}
                 for case in SCENARIOS]
        self.assertEqual(gate(positive, offline, cases, True)["state"], "passed")
        self.assertEqual(gate([], [], cases, True)["state"], "pending")
        self.assertEqual(gate(positive[:-1] + [{"outcome": "awaiting review"}],
                              offline, cases, True)["state"], "pending")
        self.assertEqual(gate(positive, offline, cases[:-1], True)["state"], "pending")
        self.assertEqual(gate(positive, offline, cases, False)["state"], "pending")
        denied = cases[:-1] + [{"scenario": "holdout", "outcome": CRITICAL, "id": "denied-trial"}]
        self.assertEqual(gate(positive, offline, denied, True)["critical"], ["denied-trial"])
        self.assertEqual(gate(positive, offline, denied, True)["state"], "failed")
