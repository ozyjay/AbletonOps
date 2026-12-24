from contextlib import nullcontext, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import wave

from liveops.cli import main


class SessionRenderTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.saved = self.root / "Copy.als"
        (self.root / "Ableton Project Info").mkdir()
        self.bounce = self.root / "Samples" / "Processed" / "Bounce" / "Bass.wav"
        self.open_plan = self.root / "open.json"
        self.open_plan.touch()
        self.plan = self.root / "plan.json"
        self.output = self.root / "Bass.wav"
        self.bridge = Mock()
        self.opened = {"status": "open_observed", "set": str(self.saved), "observation_id": "copy"}
        self.enterContext(patch("liveops.session_render.open_bridge", return_value=nullcontext(self.bridge)))
        self.enterContext(patch("liveops.stem_render.verify_set_open", return_value=self.opened))
        self.bridge.saved_path.return_value = self.saved
        self.bass = {"name": "Bass", "has_midi_input": True, "slots": [
            {"scene": 1, "has_clip": True}, {"scene": 2, "has_clip": False}]}
        self.state = {"tempo_bpm": 120.0, "tracks": [self.bass], "scenes": [{"scene": 1}, {"scene": 2}],
                      "selected_clip": {"track_index": 1, "scene": 1}, "transport": {"is_playing": False}}
        self.region = {"start_marker": 0.0, "end_marker": 2.0, "loop_start": 0.0,
                       "loop_end": 2.0, "looping": True}
        self.source = {"name": "Source", "kind": "midi", "muted": False, "playback_region": self.region,
                       "notes": [{"pitch": 43, "start": 0.5, "duration": 0.25, "velocity": 89, "mute": False}]}
        self.bridge.session_bounce_state.return_value = self.state
        self.bridge.session_bounce_clip.return_value = self.source

    def cli(self, *arguments, status=0):
        capture = StringIO()
        with redirect_stdout(capture):
            actual = main(["render", *map(str, arguments), "--json"])
        result = json.loads(capture.getvalue())
        self.assertEqual(actual, status, result)
        return result

    def preview(self):
        plan = self.cli("plan-session-clip", "--track", "Bass", "--scene", 1, "--output", self.output,
                        "--set-open-plan", self.open_plan)
        self.plan.write_text(json.dumps(plan), encoding="utf-8")
        return plan["id"]

    def bounce_completed(self, *, frames=48000, region=None):
        self.bounce.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(self.bounce), "wb") as out:
            out.setparams((2, 3, 48000, 0, "NONE", "not compressed"))
            out.writeframes(bytes(frames * 6))
        self.state["tracks"] = [self.bass, self.bass | {"name": "Bass Bounce", "has_midi_input": False}]
        self.bridge.session_bounce_clip.side_effect = lambda track, _: (self.source | {"muted": True}
            if track == 1 else {"kind": "audio", "muted": False, "playback_region": region or self.region,
                                "sample_length": frames, "file_path": str(self.bounce)})

    def verify(self, identifier, *, status=0):
        return self.cli("verify-session-clip", "--plan", self.plan, "--expected-plan-id", identifier, status=status)

    def test_one_loop_is_published_with_exact_digest(self):
        identifier = self.preview()
        self.assertFalse(self.output.exists())
        self.bounce_completed()
        result = self.verify(identifier)
        self.assertEqual(result["wav"]["sha256"], sha256(self.bounce.read_bytes()).hexdigest())
        self.assertEqual(result["wav"]["frames"], 48000)
        self.assertEqual(self.output.read_bytes(), self.bounce.read_bytes())
        self.assertEqual(self.verify(identifier, status=1)["status"], "rejected")

    def test_wrong_clip_selection_cannot_be_planned(self):
        self.state["selected_clip"]["scene"] = 2
        result = self.cli("plan-session-clip", "--track", "Bass", "--scene", 1, "--output", self.output,
                          "--set-open-plan", self.open_plan, status=1)
        self.assertIn("exact requested Session clip", result["error"]["message"])

    def test_bounce_with_wrong_start_or_duration_is_not_published(self):
        identifier = self.preview()
        self.bounce_completed(region=self.region | {"start_marker": 0.5})
        self.assertIn("beginning", self.verify(identifier, status=1)["error"]["message"])
        self.bounce_completed(frames=44000)
        self.assertIn("frame count", self.verify(identifier, status=1)["error"]["message"])
        self.assertFalse(self.output.exists())

    def test_bounce_from_another_scene_is_rejected(self):
        identifier = self.preview()
        self.bounce_completed()
        self.state["tracks"][1]["slots"] = [{"scene": 1, "has_clip": False}, {"scene": 2, "has_clip": True}]
        self.assertIn("requested Session slot", self.verify(identifier, status=1)["error"]["message"])
        self.assertFalse(self.output.exists())

    def test_live_two_pass_bounce_uses_marked_loop_and_accepts_numbered_tracks(self):
        self.state["tracks"].append(self.bass | {"name": "2-Pad"})
        identifier = self.preview()
        self.bounce_completed(frames=96000)
        self.state["tracks"].append(self.bass | {"name": "3-Pad"})
        second_pass = struct.pack("<ff", 0.25, -0.25) * 48000
        with wave.open(str(self.bounce), "wb") as out:
            out.setparams((2, 4, 48000, 0, "NONE", "not compressed"))
            out.setformat(wave.WAVE_FORMAT_IEEE_FLOAT)
            out.writeframes(bytes(len(second_pass)) + second_pass)
        self.bridge.session_bounce_clip.side_effect = lambda track, _: (self.source | {"muted": True}
            if track == 1 else {"kind": "audio", "muted": False, "warping": True,
                                "playback_region": self.region | {"end_marker": 4.0, "loop_start": 2.0, "loop_end": 4.0},
                                "sample_length": 96000, "file_path": str(self.bounce)})
        result = self.verify(identifier)
        self.assertEqual(result["wav"]["source_frame_offset"], 48000)
        self.assertEqual(result["wav"]["sha256"], sha256(self.output.read_bytes()).hexdigest())
        with wave.open(str(self.output), "rb") as wav:
            self.assertEqual(wav.getformat(), wave.WAVE_FORMAT_IEEE_FLOAT)
            self.assertEqual(wav.readframes(wav.getnframes()), second_pass)

    def test_locked_bounce_can_publish_from_unchanged_receipt_after_close(self):
        identifier = self.preview()
        self.bounce_completed()
        denied = PermissionError(13, "Live holds the WAV", str(self.bounce))
        with patch("liveops.session_render._write_loop", side_effect=denied):
            observed = self.verify(identifier)
        self.assertEqual(observed["status"], "source_observed")
        self.assertFalse(self.output.exists())
        receipt = self.root / "observed.json"
        receipt.write_text(json.dumps(observed), encoding="utf-8")
        args = ("publish-session-clip", "--receipt", receipt, "--expected-receipt-id", observed["receipt_id"])
        identity = observed["receipt"]["source_identity"]
        with patch("liveops.session_render._source_identity", return_value=[*identity[:3], identity[3] + 1]):
            self.assertIn("verified Session reference", self.cli(*args, status=1)["error"]["message"])
        with patch("liveops.session_render._source_identity", return_value=[identity[0], identity[1] + 1,
                                                                             identity[2] - 1, identity[3]]):
            self.assertIn("verified Session reference", self.cli(*args, status=1)["error"]["message"])
        result = self.cli(*args)
        self.assertEqual(result["wav"]["sha256"], sha256(self.output.read_bytes()).hexdigest())
