import contextlib
import io
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
import wave

from liveops.cli import main
from liveops.render import SETTINGS, RenderError, apply_render, plan_render, verify_render
from liveops.render_windows import DialogError


def write_wav(path, width=3, marker=0):
    with wave.open(str(path), "wb") as wav:
        wav.setparams((2, width, 48000, 0, "NONE", "not compressed"))
        wav.writeframes(bytes([marker]) + bytes(192000 * width * 2 - 1))


class Dialog:
    def __init__(self):
        self.observation = SETTINGS | {
            "title": "Fixture - Ableton Live 12 Suite",
            "window": "42", "numerator": "4", "denominator": "4",
            "tempo": "120.00", "arrangement": "Arrangement", "playing": "Off",
            "RenderStartBox.RenderStart.Bars": "3", "RenderStartBox.RenderStart.Beats": "1",
            "RenderStartBox.RenderStart.Subdivisions": "1", "RenderLengthBox.RenderLength.Bars": "2",
            "RenderLengthBox.RenderLength.Beats": "0", "RenderLengthBox.RenderLength.Subdivisions": "0",
        }
        self.sent = 0

    def observe(self, _title):
        return dict(self.observation)

    def dispatch(self, _title, _evidence, stage):
        self.sent += 1
        write_wav(stage)


class RenderTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.output = self.root / "export.wav"
        self.plan_path = self.root / "plan.json"
        self.dialog = Dialog()

    def plan(self):
        result = plan_render("Fixture", "8", "8", self.output, "120", "windows-uia", self.dialog)
        self.plan_path.write_text(json.dumps(result), encoding="utf-8-sig")
        return result

    def test_apply_publishes_once_and_verify_reads_the_same_digest(self):
        self.assertEqual(self.plan()["request"]["expected_frames"], 192000)
        result = apply_render(self.plan_path, self.dialog)
        self.assertEqual(result["status"], "verified_output")
        self.assertEqual(result, verify_render(self.plan_path))
        with self.assertRaisesRegex(RenderError, "occupied"):
            apply_render(self.plan_path, self.dialog)
        self.assertEqual(self.dialog.sent, 1)
        write_wav(self.output, marker=1)
        result = verify_render(self.plan_path)
        self.assertEqual(result["status"], "dispatch_unknown")
        self.assertIn("differs from the verified staged render", result["message"])

    def test_plan_refuses_different_title_and_existing_output(self):
        self.dialog.observation["title"] = "Other - Ableton Live 12 Suite"
        with self.assertRaisesRegex(RenderError, "title"):
            self.plan()
        self.output.write_bytes(b"existing")
        with self.assertRaisesRegex(RenderError, "occupied"):
            self.plan()

    def test_zero_rate_does_not_escape_or_publish(self):
        def malformed(_title, _evidence, path):
            write_wav(path)
            with path.open("r+b") as stream:
                stream.seek(24)
                stream.write(bytes(4))

        self.plan()
        self.dialog.dispatch = malformed
        result = apply_render(self.plan_path, self.dialog)
        self.assertEqual(result["status"], "dispatch_unknown")
        self.assertTrue(Path(result["staged_path"]).exists())
        self.assertFalse(self.output.exists())
        guided = plan_render("Fixture", "8", "8", self.output, "120", "guided", None)
        self.plan_path.write_text(json.dumps(guided))
        malformed(None, None, self.output)
        failure = self.cli("verify", "--plan", str(self.plan_path), expected=1)
        self.assertEqual(failure["error"]["code"], "render_unavailable")

    def test_invalid_riff_size_and_float_encoding_preserve_staging(self):
        for field, value in ((4, struct.pack("<I", 36)), (20, struct.pack("<H", 3))):
            with self.subTest(field=field):
                def malformed(_title, _evidence, stage):
                    write_wav(stage)
                    with stage.open("r+b") as stream:
                        stream.seek(field)
                        stream.write(value)

                self.output = self.root / f"export-{field}.wav"
                self.plan()
                self.dialog.dispatch = malformed
                result = apply_render(self.plan_path, self.dialog)
                self.assertEqual(result["status"], "dispatch_unknown")
                self.assertEqual(verify_render(self.plan_path)["status"], "dispatch_unknown")
                self.assertFalse(self.output.exists())
                self.assertTrue(Path(result["staged_path"]).is_file())

    def test_stale_dialog_and_tampered_request_do_not_dispatch(self):
        plan = self.plan()
        self.dialog.observation["window"] = "different"
        with self.assertRaisesRegex(RenderError, "evidence changed"):
            apply_render(self.plan_path, self.dialog)
        plan["request"]["length_beats"] = "4"
        self.plan_path.write_text(json.dumps(plan), encoding="utf-8")
        with self.assertRaisesRegex(RenderError, "plan changed"):
            apply_render(self.plan_path, self.dialog)
        self.assertEqual(self.dialog.sent, 0)

    def test_cli_apply_requires_the_approved_plan_id(self):
        approved = self.plan()["id"]
        self.dialog.observation["window"] = "replacement window"
        replacement = self.plan()
        self.assertNotEqual(replacement["id"], approved)
        failure = self.cli("apply", "--plan", str(self.plan_path), "--expected-plan-id", approved, expected=1)
        self.assertIn("approved plan ID", failure["error"]["message"])
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.iterdir()), [self.plan_path])

    def test_unknown_dialog_before_save_rejects(self):
        self.plan()

        def unknown_dialog(*_args):
            raise DialogError("Unexpected save dialog.")

        self.dialog.dispatch = unknown_dialog
        with self.assertRaisesRegex(DialogError, "Unexpected"):
            apply_render(self.plan_path, self.dialog)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.iterdir()), [self.plan_path])

    def test_cancel_and_lost_completion_recover_without_retry(self):
        for failure in (KeyboardInterrupt(), DialogError("Timed out.", uncertain=True)):
            with self.subTest(failure=type(failure).__name__):
                self.output = self.root / (type(failure).__name__ + ".wav")
                self.plan()

                def interrupted(_title, _evidence, stage):
                    self.dialog.sent += 1
                    stage.write_bytes(b"partial")
                    raise failure

                self.dialog.dispatch = interrupted
                result = apply_render(self.plan_path, self.dialog)
                self.assertEqual(result["status"], "dispatch_unknown")
                self.assertEqual(verify_render(self.plan_path)["status"], "dispatch_unknown")
                stage = Path(result["staged_path"])
                write_wav(stage)
                self.assertEqual(verify_render(self.plan_path)["status"], "verified_staged_wav")
                with self.assertRaisesRegex(RenderError, "earlier attempt"):
                    apply_render(self.plan_path, self.dialog)
                self.assertFalse(self.output.exists())
        self.assertEqual(self.dialog.sent, 2)

    def test_concurrent_destination_is_preserved(self):
        self.plan()

        def render_with_collision(_title, _evidence, stage):
            write_wav(stage)
            write_wav(self.output, marker=1)

        self.dialog.dispatch = render_with_collision
        result = apply_render(self.plan_path, self.dialog)
        self.assertEqual(result["status"], "dispatch_unknown")
        self.assertTrue(Path(result["staged_path"]).is_file())
        recovered = self.cli("verify", "--plan", str(self.plan_path))
        self.assertEqual(recovered["status"], "verified_staged_wav")
        self.assertEqual(recovered["staged_path"], result["staged_path"])
        self.assertIn("destination is occupied", recovered["message"])
        with wave.open(str(self.output), "rb") as existing:
            self.assertEqual(existing.readframes(1), b"\x01\x00\x00\x00\x00\x00")

        digest = recovered["wav"]["sha256"]
        args = ("recover", "--plan", str(self.plan_path), "--sha256")
        blocked = self.cli(*args, digest, expected=1)
        self.assertIn("occupied", blocked["error"]["message"])
        self.output.rename(self.root / "existing.wav")
        mismatch = self.cli(*args, "0" * 64, expected=1)
        self.assertIn("approved SHA-256", mismatch["error"]["message"])
        self.assertFalse(self.output.exists())
        published = self.cli(*args, digest)
        self.assertEqual(published["status"], "verified_output")
        self.assertEqual(published["wav"]["sha256"], digest)
        self.assertEqual(self.cli("verify", "--plan", str(self.plan_path)), published)

    def test_uncertain_dispatch_cannot_use_an_unrelated_output(self):
        self.plan()

        def interrupted(_title, _evidence, _stage):
            write_wav(self.output)
            raise DialogError("Timed out before a staged WAV appeared.", uncertain=True)

        self.dialog.dispatch = interrupted
        self.assertEqual(apply_render(self.plan_path, self.dialog)["status"], "dispatch_unknown")
        result = self.cli("verify", "--plan", str(self.plan_path), expected=1)
        self.assertEqual(result["status"], "dispatch_unknown")

    def test_guided_entry_point_and_bit_depth_rejection(self):
        result = self.cli("plan", "--adapter", "guided", "--set", "Fixture",
                          "--start-beat", "8", "--length-beats", "8", "--output", str(self.output))
        self.assertEqual(result["status"], "offline_plan")
        self.assertIsNone(result["request"]["expected_frames"])
        self.plan_path.write_text(json.dumps(result), encoding="utf-8")
        self.assertEqual(self.cli("apply", "--plan", str(self.plan_path))["status"], "guided_handoff")
        write_wav(self.output, width=2)
        failure = self.cli("verify", "--plan", str(self.plan_path), expected=1)
        self.assertIn("24-bit", failure["error"]["message"])
        write_wav(self.output)
        self.assertEqual(self.cli("verify", "--plan", str(self.plan_path))["status"], "verified_output")

    def cli(self, *args, expected=0):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["render", *args, "--json"]), expected)
        return json.loads(output.getvalue())
