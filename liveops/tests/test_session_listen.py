from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from liveops.render import RenderError
from liveops.render_windows import DialogError
from liveops.session_listen import _check_window, listen_session


class SessionListenTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source = self.root / "Source Project" / "Source.als"
        self.source.parent.mkdir()
        self.output = self.root / "Runs"
        self.output.mkdir()
        self.log = self.root / "Log.txt"
        self.log.touch()
        self.args = SimpleNamespace(track="Bass", scene=1, root=self.root, output_root=self.output,
                                    log=self.log, prompt="Suggest a lead.")
        self.adapter = Mock()
        self.events = []
        self.enterContext(patch("liveops.session_listen._cold_launch_lock", return_value=nullcontext()))
        self.enterContext(patch("liveops.session_listen._original", return_value=(self.source, "original-digest")))
        self.enterContext(patch("liveops.session_listen._digest", return_value="original-digest"))
        self.enterContext(patch("liveops.session_listen._copy_project",
                                side_effect=lambda path, digest, run: run / "Copy.als"))
        self.enterContext(patch("liveops.session_listen._switch", side_effect=self.open_copy))
        self.restore = self.enterContext(patch("liveops.session_listen._restore",
                                              side_effect=lambda *args: self.events.append("restore")))
        self.bounce = self.enterContext(patch("liveops.session_listen._bounce",
                                             side_effect=lambda *args: self.observe_bounce()))
        self.publish = self.enterContext(patch("liveops.session_listen.publish_session_clip",
                                              side_effect=self.publish_loop))
        self.analyze = self.enterContext(patch("liveops.session_listen.analyze_audio", side_effect=self.analyze_loop))

    def open_copy(self, *args):
        self.events.append("open_copy")
        return self.root / "open.json"

    def observe_bounce(self):
        self.events.append("bounce")
        return {"status": "source_observed", "receipt_id": "lease"}

    def publish_loop(self, path, identifier):
        self.events.append("publish")
        self.assertEqual((path.name, identifier), ("receipt.json", "lease"))
        return {"wav": {"path": str(self.output / "session.wav"), "sha256": "wav-digest"}}

    def analyze_loop(self, path, model, prompt, digest, *, require_audio):
        self.events.append("analyze")
        self.assertEqual((path.name, model, digest), ("session.wav", "gemma4:12b", "wav-digest"))
        self.assertIn("track 'Bass', Scene 1. Suggest a lead.", prompt)
        self.assertTrue(require_audio)
        return {"analysis": "A lead suggestion", "model": model}

    def test_restore_precedes_audio_publication_and_analysis(self):
        output = listen_session(self.args, self.adapter)
        self.assertEqual(output["status"], "analyzed")
        self.assertEqual(self.events, ["open_copy", "bounce", "restore", "publish", "analyze"])

    def test_uncertain_bounce_restores_without_dispatching_again(self):
        self.bounce.side_effect = DialogError("Reply lost", uncertain=True)
        self.assertEqual(listen_session(self.args, self.adapter)["status"], "rejected")
        self.bounce.assert_called_once()
        self.restore.assert_called_once()
        self.publish.assert_not_called()
        self.analyze.assert_not_called()

    def test_restore_failure_stops_before_analysis(self):
        self.restore.side_effect = RenderError("Another Set is open")
        result = listen_session(self.args, self.adapter)
        self.assertEqual(result["status"], "restore_unverified")
        self.assertEqual(result["original_set"], str(self.source))
        self.publish.assert_not_called()
        self.analyze.assert_not_called()

    def test_dirty_original_is_rejected(self):
        self.adapter.session_window.side_effect = [DialogError("Clean title unavailable"), {"enabled": "True"}]
        with self.assertRaisesRegex(RenderError, "unsaved changes"):
            _check_window(self.adapter, self.source)
        self.adapter.save_session_copy.assert_not_called()
