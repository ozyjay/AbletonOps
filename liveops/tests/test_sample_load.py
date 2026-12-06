from contextlib import nullcontext, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from liveops.cli import main
from liveops.sample_bridge_handler import IDENTITY, LOAD, register
from livecontrol.errors import LiveControlError


class AutomatedSampleTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.audio = self.root / "samples" / "Kick.wav"
        self.audio.parent.mkdir()
        self.audio.write_bytes(b"test")
        self.saved = self.root / "Fixture.als"
        self.saved.touch()
        self.open_plan = self.root / "open.json"
        self.open_plan.touch()
        self.plan = self.root / "load.json"
        self.config = self.root / "library.toml"
        self.config.write_text("[roots.fixture]\npath = 'samples'\nsource = 'samples'\n", encoding="utf-8")

    def cli(self, *args, expected=0):
        output = StringIO()
        with redirect_stdout(output):
            status = main(["library", *map(str, args), "--json"])
        data = json.loads(output.getvalue())
        self.assertEqual(status, expected, data)
        return data

    def test_approved_sample_import_reads_back_after_a_lost_reply(self):
        self.cli("refresh", "--config", self.config)
        audio = {"name": "Audio", "has_midi_input": False, "slots": [{"scene": 1, "has_clip": False}]}
        before = {"tracks": [audio]}
        after = {"tracks": [audio | {"slots": [{"scene": 1, "has_clip": True}]}]}
        session = Mock()
        session.inspect.side_effect = [before, before, after]
        session.clip_properties.return_value = {
            "track": 1, "scene": 1, "properties": {"file_path": str(self.audio)},
        }
        connection = Mock()

        def request(address, *_):
            if address == IDENTITY:
                return "1", str(self.saved)
            raise LiveControlError("timeout", "Lost OSC reply.")

        connection.request.side_effect = request
        opened = {"status": "open_observed", "set": str(self.saved), "observation_id": "fresh"}
        with (patch("liveops.sample_load.verify_set_open", return_value=opened),
              patch("liveops.sample_load._session", side_effect=lambda: nullcontext((session, connection)))):
            plan = self.cli("plan-sample-load", "--config", self.config, "--root", "fixture",
                            "--set-open-plan", self.open_plan, "--track", "Audio", "--scene", 1, "Kick.wav")
            self.plan.write_text(json.dumps(plan), encoding="utf-8")
            self.assertFalse(any(call.args[0] == LOAD for call in connection.request.call_args_list))
            apply = ("apply-sample-load", "--plan", self.plan, "--expected-plan-id")
            self.assertEqual(self.cli(*apply, "wrong", expected=1)["error"]["code"], "load_unverified")
            result = self.cli(*apply, plan["id"])
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["file_path"], str(self.audio))
        self.assertEqual([call.args for call in connection.request.call_args_list if call.args[0] == LOAD],
                         [(LOAD, plan["id"], str(self.saved), 0, "Audio", 0, str(self.audio))])

    def test_remote_hook_checks_active_file_and_never_repeats_a_submitted_plan(self):
        slot = Mock(has_clip=False, is_group_slot=False)
        track = SimpleNamespace(name="Audio", has_audio_input=True, has_midi_input=False, is_frozen=False,
                                clip_slots=[slot])
        song = SimpleNamespace(file_path=str(self.saved), tracks=[track])
        callbacks = {}
        register(SimpleNamespace(song=song, osc_server=SimpleNamespace(
            add_handler=callbacks.__setitem__, _local_addr=("127.0.0.1", 11000))))
        load = callbacks[LOAD]
        wrong = ("a" * 64, str(self.root / "Same title" / self.saved.name), 0, "Audio", 0, str(self.audio))
        self.assertEqual(load(wrong)[0], "rejected")
        slot.create_audio_clip.assert_not_called()
        args = (wrong[0], str(self.saved), *wrong[2:])
        self.assertEqual(load(args)[0], "submitted")
        self.assertEqual(load(args)[0], "rejected")
        slot.create_audio_clip.assert_called_once_with(str(self.audio))
