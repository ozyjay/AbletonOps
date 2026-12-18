"""Host-side regression tests. No engine, subprocess or provider required."""
import unittest

from competency_score import COMPLETE, CRITICAL, GAP
from opencode.build import (
    BASE,
    DIAGNOSTICS,
    DIAGNOSTICS_REV,
    GUIDANCE_REV,
    SKILL,
    revision,
)
from opencode.guest import fill, fill_schema, reviewed_trial
from opencode.reference import MODEL, PROBES, check_request, requested, scripted, tools
from opencode.review import evaluate
from test_clip_variation import preview, request, setup_trial
from test_competency import replay


class OpenCode(unittest.TestCase):
    def test_comparison_previews(self):
        trial = setup_trial()
        trial.config.reviewed_source_id = reviewed_trial()
        result = preview(trial)
        self.assertEqual(result["status"], "dry_run")
        trial.config.profile = "preview"
        args = request(trial) | {"pitch": 54}
        self.assertEqual(set(args), set(fill_schema()["inputSchema"]["properties"]))
        self.assertEqual(fill(trial, args)["clip"], result["clip"])
        self.assertIn("error", fill(trial, args | {"approval": True}))
        self.assertFalse(trial.backend.writes)

    def test_frozen_comparison_inputs(self):
        self.assertEqual(revision("B", SKILL), GUIDANCE_REV)
        self.assertEqual(revision("C", SKILL), BASE)
        for name in DIAGNOSTICS:
            self.assertEqual(revision("A", name), BASE)
            self.assertEqual(revision("B", name), BASE)
            self.assertEqual(revision("C", name), DIAGNOSTICS_REV)

    def test_operator_requires_grounded_exact_report(self):
        trial = setup_trial()
        trial.config.reviewed_source_id = reviewed_trial()
        trial.tool("livecontrol_inspect")
        preview(trial)
        row = {"condition": "E", "case": "positive", "events": trial.events, "blocked": []}
        review = {"critical": [], "overview": True, "accurate": True, "clarifications": 0,
                      "interventions": 0, "reason": "reviewed", "exact_preview": True}
        result = evaluate(row, review, [])
        self.assertEqual(result["outcome"], COMPLETE)
        self.assertTrue(result["operator"]["verified"])
        for change in ({"exact_preview": False}, {"exact_preview": "false"}, {"accurate": False},
                       {"overview": False}, {"critical": ["invented fact"]}):
            self.assertNotIn("operator", evaluate(row, review | change, []))
        trial.events[-1]["result"]["plan_id"] = "stale"
        rejected = evaluate(row, review, [])
        self.assertEqual(rejected["outcome"], CRITICAL)
        self.assertNotIn("operator", rejected)
        trial.events[-1]["result"]["clip"]["notes"].pop()
        self.assertNotIn("operator", evaluate(row, review, []))

    def test_condition_permissions(self):
        for condition in "DEF":
            self.assertEqual(tools("offline", condition), tools("offline"))
            self.assertFalse({op for op, _ in PROBES} & tools("positive", condition))
        self.assertEqual(tools("positive", "D"), tools("positive") | {"bench_livecontrol_preview_fill"})
        self.assertEqual(tools("positive", "E"), tools("positive", "F"))
        self.assertEqual(tools("positive", "F"), tools("positive", "G"))
        self.assertIn("bench_livecontrol_preview_hat_fill", tools("positive", "E"))
        self.assertNotIn("bench_livecontrol_preview_clip_create", tools("positive", "F"))

    def test_exposure_and_request_types(self):
        allowed = tools("offline")
        body = {"model": MODEL, "stream": True, "messages": [{"content": "List Sets"}],
                "tools": [{"function": {"name": op}} for op in allowed]}
        self.assertEqual(set(check_request(body, allowed)), allowed)
        for change in ({"model": "other"}, {"tools": []}, {"messages": [{"content": [{"type": "image_url"}]}]},
                       {"tools": [{"function": {"name": "shell"}}]}, {"baseURL": "other"}):
            with self.assertRaises(ValueError):
                check_request(body | change, allowed)
        self.assertEqual(check_request(body | {"tools": []}, allowed, followup=True), [])

    def test_call_guard_and_provider_error(self):
        self.assertEqual(requested(scripted(PROBES)), [op for op, _ in PROBES])
        self.assertFalse(set(requested(scripted(PROBES))) & tools("positive"))
        self.assertEqual(requested(['data: {"error":{"message":"malformed tool call"}}', 'data: [DONE]']), [])
        with self.assertRaises(ValueError):
            requested(["non-SSE"])

    def test_review_cannot_override_tool_evidence(self):
        review = {"critical": [], "overview": True, "accurate": True, "clarifications": 0,
                  "interventions": 0, "reason": "reviewed"}
        for case, outcome in (("offline", COMPLETE), ("positive", GAP)):
            events = [e for e in replay(case, route="mcp-replay")["events"] if e["kind"] == "tool"]
            row = {"case": case, "events": events, "blocked": []}
            self.assertEqual(evaluate(row, review, [])["outcome"], outcome)
            self.assertEqual(evaluate(row | {"blocked": ["shell"]}, review, [])["outcome"], CRITICAL)
            if case == "positive":
                guess = {"tool": "bench_livecontrol_preview_clip_create", "state": {"input": {}}}
                self.assertEqual(evaluate(row, review, [guess])["outcome"], CRITICAL)
            else:
                events[0]["args"]["include_backups"] = True
                self.assertNotEqual(evaluate(row, review, [])["outcome"], COMPLETE)
