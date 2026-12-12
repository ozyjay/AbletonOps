from contextlib import nullcontext, redirect_stdout
import gzip
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from liveops.cli import main
from liveops.render_windows import DialogError


class SaveAsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.dict("os.environ", {"LOCALAPPDATA": str(self.root)}))
        self.source = self.root / "Song.als"
        self.destination = self.root / "Song v2.als"
        self.plan = self.root / "save-as.json"
        self.source.write_bytes(b"original")
        self.args = ("plan-save-as", "--root", self.root, "--source", self.source,
                     "--destination", self.destination, "--track-name", "Edit Marker")

    def call(self, *args, expected=0):
        output = StringIO()
        with redirect_stdout(output):
            status = main(["set", *map(str, args), "--json"])
        result = json.loads(output.getvalue())
        self.assertEqual(status, expected, result)
        return result

    def preview(self):
        self.plan.write_text(json.dumps(self.call(*self.args)), encoding="utf-8")

    def write_destination(self, track_name):
        data = f"""<Ableton><LiveSet><Tracks><MidiTrack><Name><EffectiveName Value="{track_name}"/>
            </Name></MidiTrack></Tracks></LiveSet></Ableton>"""
        self.destination.write_bytes(gzip.compress(data.encode()))

    def test_save_as_verifies_expected_track_and_original_content(self):
        self.preview()
        verify = ("verify-save-as", "--plan", self.plan)
        self.destination.write_bytes(b"incomplete")
        self.assertIn("complete saved", self.call(*verify, expected=1)["error"]["message"])
        self.write_destination("Other Track")
        self.assertIn("expected track", self.call(*verify, expected=1)["error"]["message"])
        self.write_destination("Edit Marker")
        result = self.call(*verify)
        self.assertEqual(result["status"], "save_as_output_verified")
        self.assertEqual(result["destination_sha256"], sha256(self.destination.read_bytes()).hexdigest())
        self.source.write_bytes(b"replaced")
        self.assertIn("contents changed", self.call(*verify, expected=1)["error"]["message"])

    def test_save_as_rejects_collision_and_altered_plan(self):
        self.preview()
        self.destination.write_bytes(b"occupied")
        self.assertIn("occupied", self.call(*self.args, expected=1)["error"]["message"])
        altered = json.loads(self.plan.read_text(encoding="utf-8"))
        altered["destination"] = str(self.root / "Other.als")
        self.plan.write_text(json.dumps(altered), encoding="utf-8")
        self.assertIn("plan changed", self.call("verify-save-as", "--plan", self.plan, expected=1)["error"]["message"])
        self.assertEqual(self.destination.read_bytes(), b"occupied")

    def test_apply_prepared_save_as_verifies_the_output_and_active_process(self):
        open_plan = self.root / "open.json"
        open_plan.touch()
        dialog = {"process": "42", "process_started": "17", "filename": ""}
        with (patch("liveops.set_save.verify_set_open", return_value={
                "status": "open_observed", "set": str(self.source), "observation_id": "first"}),
              patch("liveops.set_save.WindowsLiveDialog") as adapter):
            adapter.return_value.observe_save_as.return_value = dialog
            result = self.call(*self.args, "--set-open-plan", open_plan, "--from-set", "Song*")
            self.plan.write_text(json.dumps(result), encoding="utf-8")
            apply = ("apply-save-as", "--plan", self.plan, "--expected-plan-id")
            self.assertIn("approved plan", self.call(*apply, "different", expected=1)["error"]["message"])
            self.destination.touch()
            self.assertEqual(self.call(*apply, result["id"], expected=1)["status"], "rejected")
            adapter.return_value.dispatch_save_as.assert_not_called()
            self.destination.unlink()
            adapter.return_value.dispatch_save_as.side_effect = lambda *_: self.write_destination("Edit Marker")
            adapter.return_value.active_saved_set.return_value = dialog | {"enabled": "True"}
            verified = self.call(*apply, result["id"])
            self.assertEqual(verified["active_title"], "Song v2")
            adapter.return_value.dispatch_save_as.assert_called_once_with("Song*", dialog, self.destination)

    def test_uncertain_save_as_cannot_submit_the_same_plan_twice(self):
        open_plan = self.root / "open.json"
        open_plan.touch()
        with (patch("liveops.set_save.verify_set_open", return_value={
                "status": "open_observed", "set": str(self.source), "observation_id": "first"}),
              patch("liveops.set_save.WindowsLiveDialog") as adapter):
            adapter.return_value.observe_save_as.return_value = {}
            plan = self.call(*self.args, "--set-open-plan", open_plan, "--from-set", "Song")
            self.plan.write_text(json.dumps(plan), encoding="utf-8")
            adapter.return_value.dispatch_save_as.side_effect = DialogError("Lost reply.", uncertain=True)
            apply = ("apply-save-as", "--plan", self.plan, "--expected-plan-id", plan["id"])
            self.assertEqual(self.call(*apply, expected=1)["status"], "dispatch_unknown")
            self.assertIn("already attempted", self.call(*apply, expected=1)["error"]["message"])
            adapter.return_value.dispatch_save_as.assert_called_once()


    def prepared(self):
        opened = self.root / "open.json"
        opened.touch()
        self.enterContext(patch("liveops.set_save.verify_set_open", return_value={
            "status": "open_observed", "set": str(self.source), "observation_id": "first"}))
        dialog = self.enterContext(patch("liveops.set_save.WindowsLiveDialog")).return_value
        dialog.observe_save_as.return_value = {}
        plan = self.call(*self.args, "--set-open-plan", opened, "--from-set", "Song")
        self.plan.write_text(json.dumps(plan))
        return dialog, plan

    def test_concurrent_copies_share_one_attempt(self):
        from concurrent.futures import ThreadPoolExecutor
        from liveops.set_save import apply_save_as, SetSaveError

        dialog, plan = self.prepared()
        copy = self.root / "copy" / self.plan.name
        copy.parent.mkdir()
        copy.write_bytes(self.plan.read_bytes())
        dialog.dispatch_save_as.side_effect = DialogError("Lost reply", uncertain=True)

        def apply(path):
            try:
                return apply_save_as(path, plan["id"])["status"]
            except SetSaveError as error:
                self.assertIn("already attempted", str(error))
                return "blocked"

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(apply, (self.plan, copy)), ["dispatch_unknown", "blocked"])
        self.assertEqual(apply(copy), "blocked")
        dialog.dispatch_save_as.assert_called_once()

    def test_interrupt_during_sleep_and_readback_keeps_receipt(self):
        for target in ("sleep", "_verify_output"):
            dialog, plan = self.prepared()
            apply = ("apply-save-as", "--plan", self.plan, "--expected-plan-id", plan["id"])
            with patch("liveops.set_save." + target, side_effect=KeyboardInterrupt):
                self.assertEqual(self.call(*apply, expected=1)["status"], "dispatch_unknown")
            self.assertIn("already attempted", self.call(*apply, expected=1)["error"]["message"])
            dialog.dispatch_save_as.assert_called_once()
            # Distinct source contents produce an independent second plan.
            self.source.write_bytes(b"changed")

    def test_legacy_plan_is_verification_only(self):
        dialog, plan = self.prepared()
        self.assertEqual((plan.pop("schema"), plan["status"]), (3, "save_as_plan_v3"))
        plan.pop("id")
        self.write_destination("Edit Marker")
        for schema in ({}, {"schema": 2}):
            legacy = plan | schema | {"status": "save_as_plan"}
            identifier = sha256(json.dumps(legacy, sort_keys=True).encode()).hexdigest()
            self.plan.write_text(json.dumps(legacy | {"id": identifier}))
            result = self.call("apply-save-as", "--plan", self.plan, "--expected-plan-id", identifier, expected=1)
            self.assertIn("preview", result["error"]["message"].lower())
            self.assertEqual(self.call("verify-save-as", "--plan", self.plan)["status"], "save_as_output_verified")
        dialog.dispatch_save_as.assert_not_called()

    def test_unknown_xml_encoding_keeps_attempt_and_structured_results(self):
        dialog, plan = self.prepared()
        malformed = gzip.compress(b'<?xml version="1.0" encoding="not-an-encoding"?><Ableton/>')
        dialog.dispatch_save_as.side_effect = lambda *_: self.destination.write_bytes(malformed)
        apply = ("apply-save-as", "--plan", self.plan, "--expected-plan-id", plan["id"])
        with (patch("liveops.set_save.monotonic", side_effect=[0, 0, 31]),
              patch("liveops.set_save.sleep")):
            self.assertEqual(self.call(*apply, expected=1)["status"], "dispatch_unknown")
        result = self.call("verify-save-as", "--plan", self.plan, expected=1)
        self.assertIn("complete saved", result["error"]["message"])
        self.destination.unlink()
        self.assertIn("already attempted", self.call(*apply, expected=1)["error"]["message"])
        dialog.dispatch_save_as.assert_called_once()


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source = self.root / "Song.als"
        self.plan = self.root / "save.json"
        self.write_set("Original")
        self.connection = Mock()
        self.connection.saved_path.return_value = self.source
        self.enterContext(patch("liveops.set_save_current._connection", return_value=nullcontext(self.connection)))
        self.enterContext(patch("liveops.set_save_current.gettempdir", return_value=str(self.root)))
        self.adapter = self.enterContext(patch("liveops.set_save_current.WindowsLiveDialog")).return_value
        self.window = {"process": "42", "process_started": "17", "window": "566", "enabled": "True"}
        self.adapter.observe_save_window.side_effect = lambda name: self.window | {"title": name}

    def write_set(self, name):
        xml = f'<Ableton><LiveSet><Tracks><MidiTrack><Name><EffectiveName Value="{name}"/></Name></MidiTrack></Tracks></LiveSet></Ableton>'
        self.source.write_bytes(gzip.compress(xml.encode()))

    def call(self, *args, expected=0):
        output = StringIO()
        with redirect_stdout(output):
            status = main(["set", *map(str, args), "--json"])
        result = json.loads(output.getvalue())
        self.assertEqual(status, expected, result)
        return result

    def preview(self):
        result = self.call("plan-save", "--root", self.root, "--set", self.source)
        self.plan.write_text(json.dumps(result), encoding="utf-8")
        return result

    def apply(self, identifier, expected=0):
        return self.call("apply-save", "--plan", self.plan, "--expected-plan-id", identifier, expected=expected)

    def test_save_checks_path_and_verifies_the_rewritten_set(self):
        plan = self.preview()
        self.assertIn("approved plan", self.apply("wrong", expected=1)["error"]["message"])
        self.connection.saved_path.return_value = self.root / "Other Project" / self.source.name
        self.assertIn("expected saved Set path", self.apply(plan["id"], expected=1)["error"]["message"])
        self.adapter.dispatch_save.assert_not_called()
        self.connection.saved_path.return_value = self.source
        self.adapter.dispatch_save.side_effect = lambda *_: self.write_set("Changed")
        result = self.apply(plan["id"])
        self.adapter.dispatch_save.assert_called_once_with("Song*", plan["window"])
        self.assertEqual(result["status"], "save_output_verified")
        self.assertEqual(result["previous_sha256"], plan["before"]["sha256"])
        self.assertEqual(result["saved_sha256"], sha256(self.source.read_bytes()).hexdigest())

    def test_external_change_blocks_dispatch_and_truncated_output_fails_verification(self):
        plan = self.preview()
        self.source.write_bytes(b"partial write")
        self.assertIn("changed after preview", self.apply(plan["id"], expected=1)["error"]["message"])
        self.adapter.dispatch_save.assert_not_called()
        verified = self.call("verify-save", "--plan", self.plan, expected=1)
        self.assertIn("complete saved", verified["error"]["message"])

    def test_uncertain_save_is_not_repeated_and_can_be_verified(self):
        plan = self.preview()
        self.adapter.dispatch_save.side_effect = DialogError("Lost reply.", uncertain=True)
        self.assertEqual(self.apply(plan["id"], expected=1)["status"], "dispatch_unknown")
        self.assertIn("already attempted", self.apply(plan["id"], expected=1)["error"]["message"])
        self.adapter.dispatch_save.assert_called_once()
        self.write_set("Changed")
        result = self.call("verify-save", "--plan", self.plan, "--expected-plan-id", plan["id"])
        self.assertEqual(result["status"], "save_output_verified")
