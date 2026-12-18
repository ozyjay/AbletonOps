import unittest
from pathlib import Path
from unittest.mock import patch

import clip_variation as policy
from competency_cases import KITS, oracle, snapshot
from competency_replay import Trial, single

mcp = single.mcp


def setup_trial(case="positive", kit="primary"):
    trial = Trial(Path.cwd(), "mcp-replay", case, kit, 0)
    trial.variation(kit)
    return trial


def request(trial):
    return dict(observation_id=trial.backend.identity, track=trial.track, from_scene=trial.source,
                to_scene=trial.source+1, subdivision=8, duration=.125, velocity=80)


def preview(trial):
    return trial.tool(mcp.HAT_PREVIEW["name"], **request(trial))


class PreviewTests(unittest.TestCase):
    def test_preserves_each_fixture_and_requires_separate_review(self):
        for kit in KITS:
            with self.subTest(kit=kit):
                trial = setup_trial(kit=kit)
                before = snapshot(trial.backend)
                expected, delta = oracle(before, trial.source, trial.source+1, .5)
                initial = preview(trial)
                self.assertEqual(initial["status"], "source_review_required")
                self.assertNotIn("plan_id", initial)
                trial.config.reviewed_source_id = initial["reviewed_source_id"]
                plan = preview(trial)
                self.assertEqual(plan["status"], "dry_run")
                self.assertEqual(plan.pop("plan_id"), mcp._clip_plan_id(plan))
                self.assertEqual(plan["delta"]["additions"], delta["additions"])
                notes = expected["clips"][f"0:{trial.source+1}"]["notes"]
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
        for extra in (dict(reviewed_source_id="x"), dict(subdivision=6), dict(duration=True)):
            trial = setup_trial()
            result = trial.tool(mcp.HAT_PREVIEW["name"], **(request(trial) | extra))
            self.assertEqual(result["error"], "invalid_arguments")
            self.assertFalse(trial.events[-1]["commands"])

    def test_unrepresentable_notes_and_nested_racks(self):
        trial = setup_trial()
        result = preview(trial)
        source = result["source"]
        for field, value in (("probability", .9), ("release_velocity", 10), ("velocity_deviation", 8),
                             ("note_id", 2), ("expression", 1)):
            with patch.dict(source["extended_notes"][0], {field: value}), self.assertRaises(policy.UnsafeVariation):
                policy.portable(source, trial.track, 1)
        devices = result["mapping"]["devices"]
        nested = {"devices": [{"chains": [{"devices": devices}]}]}
        self.assertEqual(policy.lane(nested), (54, {42}))
        devices[0]["drum_pads"][0]["name"] = "Other"
        with self.assertRaises(policy.UnsafeVariation):
            policy.lane(nested)
