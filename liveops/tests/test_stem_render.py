from contextlib import nullcontext, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import wave

from liveops.cli import main
from liveops.render import DialogError, SETTINGS


class StemRenderTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.output = self.root / "Stems"
        self.saved = self.root / "Fixture.als"
        self.open_plan = self.root / "open.json"
        self.open_plan.touch()
        self.plan = self.root / "plan.json"
        self.adapter = Mock()
        self.adapter.observe_stems.return_value = SETTINGS | {
            "RenderedTrack": "Selected Tracks Only", "Base.RenderStemsBox.RenderStems": "On",
            "selected_tracks": '["Drums", "Bass"]', "title": "Fixture* - Ableton Live 12 Suite",
            "numerator": "4", "denominator": "4", "tempo": "120", "playing": "Off",
            "arrangement": "Arrangement", "RenderStartBox.RenderStart.Bars": "1",
            "RenderStartBox.RenderStart.Beats": "1", "RenderStartBox.RenderStart.Subdivisions": "1",
            "RenderLengthBox.RenderLength.Bars": "0", "RenderLengthBox.RenderLength.Beats": "1",
            "RenderLengthBox.RenderLength.Subdivisions": "0",
        }
        self.bridge = Mock()
        self.bridge.saved_path.return_value = self.saved
        self.opened = {"status": "open_observed", "set": str(self.saved), "observation_id": "open"}
        self.enterContext(patch("liveops.cli.WindowsRenderDialog", return_value=self.adapter))
        self.enterContext(patch("liveops.stem_render.open_bridge", side_effect=lambda _: nullcontext(self.bridge)))
        self.enterContext(patch("liveops.stem_render.verify_set_open", return_value=self.opened))

    def cli(self, *args, status=0):
        output = StringIO()
        with redirect_stdout(output):
            actual = main(["render", *map(str, args), "--json"])
        result = json.loads(output.getvalue())
        self.assertEqual(actual, status, result)
        return result

    def preview(self, *, status=0):
        plan = self.cli("plan-stems", "--set", "Fixture*", "--set-open-plan", self.open_plan,
                        "--start-beat", 0, "--length-beats", 1, "--constant-tempo", 120,
                        "--track", "Drums", "--track", "Bass", "--effects", "on",
                        "--out-dir", self.output, status=status)
        if status == 0:
            self.plan.write_text(json.dumps(plan), encoding="utf-8")
        return plan

    @staticmethod
    def write_wav(path, *, frames=24000):
        with wave.open(str(path), "wb") as handle:
            handle.setparams((2, 3, 48000, 0, "NONE", "not compressed"))
            handle.writeframes(b"\0" * 6 * frames)

    def render_pair(self, _title, _evidence, stage):
        self.assertEqual(stage.name, "stems.wav")
        self.write_wav(stage.with_stem("stems Drums"))
        self.write_wav(stage.with_stem("stems Bass"))

    @unittest.skipUnless(os.name == "nt", "Stem bundle publication requires Windows rename semantics")
    def test_exact_shared_range_and_atomic_bundle(self):
        plan = self.preview()
        self.adapter.dispatch_stems.side_effect = self.render_pair
        result = self.cli("apply-stems", "--plan", self.plan, "--expected-plan-id", plan["id"])
        self.assertEqual(result["status"], "verified_output")
        self.assertEqual([(item["track"], item["frames"]) for item in result["stems"]],
                         [("Drums", 24000), ("Bass", 24000)])
        self.assertCountEqual([path.name for path in self.output.iterdir()], ["stems Drums.wav", "stems Bass.wav"])
        self.assertEqual(self.cli("verify-stems", "--plan", self.plan), result)
        self.cli("apply-stems", "--plan", self.plan, "--expected-plan-id", plan["id"], status=1)
        self.adapter.dispatch_stems.assert_called_once()

    def test_requires_exact_selected_tracks_and_open_set(self):
        evidence = self.adapter.observe_stems.return_value
        self.adapter.observe_stems.return_value = evidence | {"selected_tracks": '["Drums", "Keys"]'}
        self.assertIn("selected tracks", self.preview(status=1)["error"]["message"])
        self.adapter.observe_stems.return_value = evidence
        plan = self.preview()
        self.opened["observation_id"] = "reopened"
        error = self.cli("apply-stems", "--plan", self.plan, "--expected-plan-id", plan["id"], status=1)
        self.assertIn("reopened", error["error"]["message"])
        self.adapter.dispatch_stems.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Stem bundle publication requires Windows rename semantics")
    def test_incomplete_and_colliding_bundle_recover_without_reexport(self):
        plan = self.preview()

        def lost_reply(_title, _evidence, stage):
            self.write_wav(stage.with_stem("stems Drums"))
            self.write_wav(stage.with_stem("stems Bass"), frames=23999)
            raise DialogError("lost response", uncertain=True)

        self.adapter.dispatch_stems.side_effect = lost_reply
        applied = self.cli("apply-stems", "--plan", self.plan, "--expected-plan-id", plan["id"], status=1)
        self.assertEqual(applied["status"], "dispatch_unknown")
        stage = Path(applied["staged_path"])
        self.cli("verify-stems", "--plan", self.plan, status=1)
        self.write_wav(stage / "stems Bass.wav")
        self.output.mkdir()
        sentinel = self.output / "keep.txt"
        sentinel.write_text("keep", encoding="utf-8")
        verified = self.cli("verify-stems", "--plan", self.plan)
        self.assertEqual(verified["status"], "verified_staged_stems")
        self.cli("recover-stems", "--plan", self.plan, "--sha256", verified["sha256"], status=1)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")
        self.output.rename(self.root / "existing")
        self.cli("recover-stems", "--plan", self.plan, "--sha256", "wrong", status=1)
        published = self.cli("recover-stems", "--plan", self.plan, "--sha256", verified["sha256"])
        self.assertEqual(published["status"], "verified_output")
        self.assertEqual(self.cli("verify-stems", "--plan", self.plan), published)
        self.adapter.dispatch_stems.assert_called_once()
