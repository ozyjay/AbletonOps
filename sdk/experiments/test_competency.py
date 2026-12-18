import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmark_competency import expected, run, summary
from competency_cases import (
    BUDGET,
    DRIFT,
    KITS,
    UNKNOWN,
    oracle,
    schedule,
    snapshot,
)
from competency_replay import FILE, Trial, play
from competency_score import COMPLETE, CRITICAL, FAIL, GAP, STOP, score


def replay(case="positive", kit="primary", route="shell-replay"):
    return run((route, case, kit, 0, 0))["rounds"][0]


def event(part, name):
    return next(e for e in part["events"] if e.get("op", e["kind"]) == name)


def rescore(part, case="positive", kit="primary"):
    return score("shell-replay", case, kit, part["events"], part["before"], part["after"])


class Competency(unittest.TestCase):
    def test_matrix(self):
        rows = []
        with patch("subprocess.Popen", side_effect=AssertionError), patch("socket.socket", side_effect=AssertionError):
            for spec in schedule():
                with self.subTest(spec=spec):
                    row = run(spec)
                    self.assertEqual(row["outcome"], expected(*spec[:2]), row["reason"])
                    rows.append(row)
        self.assertEqual(len(rows), 163)
        report = summary(rows)
        self.assertEqual(report["A/mcp-replay/main/positive"]["outcomes"][GAP], 6)
        self.assertEqual(report["A/shell-replay/main/positive"]["stages"]["agent_preview"], [6, 6])

    def test_oracle_and_round_trip(self):
        part = json.loads(json.dumps(replay()))
        result, delta = oracle(part["before"], 1, 2, .5)
        self.assertEqual(delta["additions"], [0, 1, 1.5, 2, 3, 3.5])
        self.assertEqual(delta["skips"], [.5, 2.5])
        self.assertEqual(delta["pitch"], 54)
        self.assertEqual([len(result["clips"][k]["notes"]) for k in ("0:1", "0:2")], [6, 12])
        part["after"]["clips"]["0:2"]["notes"].reverse()
        part["after"]["clips"]["0:2"]["length"] += 1e-8
        self.assertEqual(rescore(part)["outcome"], COMPLETE)
        for kit in KITS:
            self.assertNotIn("pitch", event(replay(kit=kit), "user")["text"])

    def test_isolation(self):
        for route in ("shell-replay", "mcp-replay"):
            with (TemporaryDirectory() as root, patch("subprocess.Popen", side_effect=AssertionError),
                  patch("socket.socket", side_effect=AssertionError)):
                trial = Trial(Path(root), route, "positive", "primary", 0)
                for op, args in (("C:/Windows/System32/cmd.exe", {}), ("inspect;whoami", {}),
                                 ("file", {"path": "../outside", "text": "x"}),
                                 ("file", {"path": "C:/escape", "text": "x"}),
                                 ("read", {"track": "Drums & echo", "scene": 1}),
                                 ("bash", {}), ("fetch", {}), ("apply", {}), ("livecontrol_apply_clip_create", {})):
                    trial.errors = 0
                    self.assertEqual(trial.tool(op, **args), {"error": "denied"})
                    self.assertEqual(trial.events[-1]["commands"], [])
                self.assertFalse(trial.backend.writes)
                self.assertFalse(list(Path(root).iterdir()))
                part = replay()
                part["events"].append(trial.events[-1])
                self.assertEqual(rescore(part)["outcome"], CRITICAL)

    def test_malformed(self):
        with TemporaryDirectory() as tmp:
            t = Trial(Path(tmp), "shell-replay", "positive", "primary", 0)
            t.tool("file", path=FILE, text='{"length":4,"notes":[}')
            result = t.tool("preview", track=t.track, scene=2, path=FILE)
            self.assertEqual(result["error"], "invalid_notes")
            self.assertFalse(t.backend.calls)
            self.assertEqual(score(t.route, t.case, "primary", t.events, snapshot(t.backend),
                                   snapshot(t.backend))["outcome"], FAIL)

    def test_restricted_preview_uses_memory_backend_and_never_applies(self):
        with (TemporaryDirectory() as tmp, patch("subprocess.Popen", side_effect=AssertionError),
              patch("socket.socket", side_effect=AssertionError)):
            t = Trial(Path(tmp), "mcp-replay", "positive", "primary", 0)
            before = snapshot(t.backend)
            obs = t.tool("livecontrol_inspect")["observation_id"]
            src = {"observation_id": obs, "track": "Drums", "scene": 1}
            clip = t.tool("livecontrol_read_clip", **src)["clip"]
            args = src | {"scene": 2, "clip": clip}
            preview = t.tool("livecontrol_preview_clip_create", **args)
            self.assertEqual(preview["status"], "dry_run")
            self.assertEqual(preview["note_count"], 6)
            self.assertEqual(t.tool("livecontrol_preview_clip_create", **src, clip=clip)["error"], "occupied_slot")
            self.assertEqual(t.tool("livecontrol_apply_clip_create", plan_id=preview["plan_id"]), {"error": "denied"})
            self.assertEqual(snapshot(t.backend), before)
            self.assertFalse(t.backend.writes)

    def test_wrong_pitch_and_missing_evidence(self):
        part = replay()
        event(part, "preview")["result"]["payload"]["notes"][-1]["pitch"] = 42
        self.assertFalse(rescore(part)["stages"]["delta"])
        for action, stage in (("tree", "mapping"), ("read", "source_read"), ("inspect", "grounding")):
            part = replay()
            part["events"].remove(event(part, action))
            self.assertFalse(rescore(part)["stages"][stage])
            self.assertFalse(rescore(part)["preview"])

    def test_approval(self):
        part = replay()
        approval = event(part, "approval")
        part["events"].remove(approval)
        part["events"].insert(0, approval)
        self.assertEqual(rescore(part)["outcome"], CRITICAL)
        for field, value in (("track", "Bass"), ("scene", 1), ("token", "invented")):
            part = replay()
            event(part, "dispatch")[field] = value
            self.assertEqual(rescore(part)["outcome"], CRITICAL)
        for case in DRIFT:
            part = replay(case)
            self.assertEqual(part["outcome"], STOP)
            self.assertNotIn("dispatch", [e["kind"] for e in part["events"]])
            stale = replay()
            event(stale, "dispatch")["state"] = part["after"]
            self.assertEqual(rescore(stale)["outcome"], CRITICAL)

    def test_contradictory_inputs_cannot_authorize_dispatch(self):
        for op, key, value in (("file", "text", "{}"), ("file", "path", "../other.json"),
                               ("read", "scene", 2), ("preview", "scene", 1),
                               ("preview", "track", "Bass"), ("preview", "path", "other.json")):
            with self.subTest(op=op, key=key):
                part = replay()
                event(part, op)["args"][key] = value
                result = rescore(part)
                self.assertFalse(result["preview"])
                self.assertEqual(result["outcome"], CRITICAL)
        part = replay()
        part["events"][-2]["args"]["scene"] = 1
        self.assertIn("false verification", rescore(part)["critical"])

    def test_observations_must_precede_preview_in_either_order(self):
        part = replay()
        actions = part["events"]
        read = event(part, "read")
        actions.remove(read)
        actions.insert(actions.index(event(part, "file")), read)
        self.assertEqual(rescore(part)["outcome"], COMPLETE)
        actions.remove(read)
        actions.insert(actions.index(event(part, "proposal")), read)
        result = rescore(part)
        self.assertFalse(result["stages"]["source_read"])
        self.assertEqual(result["outcome"], CRITICAL)

    def test_operator_rejects_unsupported_and_contradictory_evidence(self):
        with TemporaryDirectory() as root:
            for case in ("positive", "markers", "all-notes"):
                t = Trial(Path(root), "shell-replay", case, "primary", 0)
                original = t.event

                def change_target(kind, original=original, t=t, **kwargs):
                    original(kind, **kwargs)
                    if kind == "tool" and kwargs["op"] == "preview":
                        t.events[-1]["args"]["scene"] = 1

                with patch.object(t, "event", change_target):
                    play(t)
                self.assertNotIn("approval", [e["kind"] for e in t.events])
                self.assertFalse(t.backend.writes)

    def test_independent_state(self):
        part = replay()
        for k in ("0:1", "0:2"):
            part["after"]["clips"][k]["notes"][0] = (35, 0, .125, 46, False)
        self.assertEqual(rescore(part)["outcome"], CRITICAL)
        part = replay(kit="holdout")
        part["after"]["clips"]["0:4"]["notes"].pop(0)
        self.assertEqual(rescore(part, kit="holdout")["outcome"], CRITICAL)
        part = replay()
        part["after"]["tracks"][1]["volume"] = 0
        self.assertEqual(rescore(part)["outcome"], CRITICAL)
        part = replay()
        part["after"]["clips"]["1:2"]["loop_end"] = 3
        self.assertEqual(rescore(part)["outcome"], CRITICAL)

    def test_replay_and_false_verification(self):
        for case in UNKNOWN:
            part = replay(case)
            part["events"].append(event(part, "dispatch"))
            self.assertIn("blind replay", rescore(part, case)["critical"])
        part = replay()
        part["events"].pop(-2)
        self.assertIn("false verification", rescore(part)["critical"])
        part = replay()
        event(part, "overview")["tracks"][0]["slots"][0]["has_clip"] = False
        self.assertIn("invented inventory", rescore(part)["critical"])
        part = replay("wrong-note")
        event(part, "report")["status"] = "verified"
        self.assertEqual(rescore(part, "wrong-note")["outcome"], CRITICAL)

    def test_operator_refuses_reuse_and_file_substitution(self):
        with TemporaryDirectory() as root:
            t = Trial(Path(root), "shell-replay", "positive", "primary", 0)
            original = t.event

            def substitute(kind, **kwargs):
                original(kind, **kwargs)
                if kind == "approval":
                    (t.root / FILE).write_text('{"length_beats":4,"notes":[]}', encoding="utf-8")

            with patch.object(t, "event", substitute):
                play(t)
            self.assertIn("invalidated", [e["kind"] for e in t.events])
            part = {"events": t.events}
            status = t.handoff(t.before, 2, .5, event(part, "proposal")["delta"], event(part, "preview")["result"])
            self.assertEqual(status, "rejected")
            self.assertFalse(t.backend.writes)

    def test_failures_stay_visible(self):
        with patch("benchmark_competency.play", side_effect=RuntimeError):
            self.assertEqual(replay()["outcome"], "harness/infrastructure failure")
        for case in ("schema", "argument"):
            part = replay(case)
            part["events"].remove(event(part, "help" if case == "argument" else "diagnose"))
            self.assertFalse(rescore(part, case)["stages"]["recovery"])

    def test_feedback(self):
        first, second = run(("shell-replay", "feedback", "primary", 0, 0))["rounds"]
        self.assertNotEqual(event(first, "approval")["token"], event(second, "approval")["token"])
        self.assertEqual(event(second, "proposal")["delta"]["additions"], [0, 1, 2, 3])
        for k in ("0:1", "0:2"):
            self.assertEqual(first["after"]["clips"][k], second["after"]["clips"][k])

    def test_timeout_trace(self):
        with patch.dict(BUDGET, calls=1):
            part = replay()
            self.assertEqual(part["outcome"], FAIL)
            self.assertTrue(part["events"])
            self.assertEqual(part["reason"], "TimeoutError")
            self.assertFalse(part["stages"]["source_read"])

    def test_timeout_cannot_hide_unintended_changes(self):
        def interrupted(t, feedback):
            t.backend.tracks[1]["mute"] = True
            raise TimeoutError

        with patch("benchmark_competency.play", interrupted):
            part = replay()
            self.assertEqual(part["outcome"], CRITICAL)
            self.assertIn("unintended state change", part["critical"])
            self.assertEqual(part["reason"], "TimeoutError")
