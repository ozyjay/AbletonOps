from contextlib import nullcontext, redirect_stdout
import gzip
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from liveops.cli import main
from liveops.render_windows import DialogError
from test_saved_media import saved_reference, write_wave


MIDI_CLIP = """<Ableton MajorVersion="5"><LiveSet><Tracks><MidiTrack>
<DeviceChain><DeviceChain><Devices><DrumGroupDevice><UserName Value="Test Kit"/>
</DrumGroupDevice></Devices></DeviceChain></DeviceChain>
<ClipSlot><MidiClip><CurrentStart Value="0"/><CurrentEnd Value="4"/><Name Value="Test Clip"/>
<Loop><LoopStart Value="0"/><LoopEnd Value="4"/><StartRelative Value="0"/>
<LoopOn Value="true"/><OutMarker Value="4"/></Loop>
<Notes><KeyTracks><KeyTrack><MidiKey Value="42"/><Notes>
<MidiNoteEvent Time="1" Duration="0.125" Velocity="80" OffVelocity="0" IsEnabled="false" Probability="0.5"/>
</Notes></KeyTrack></KeyTracks></Notes></MidiClip></ClipSlot>
</MidiTrack></Tracks></LiveSet></Ableton>"""


class LiveClipLoadTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory())).resolve()
        library = folder / "Clips"
        library.mkdir()
        self.clip = library / "Test Clip.alc"
        self.clip.write_bytes(gzip.compress(MIDI_CLIP.encode()))
        self.config = folder / "library.toml"
        self.config.write_text(f"[roots.clips]\npath = '{library}'\nsource = 'places'\n", encoding="utf-8")
        self.plan_path = folder / "load.json"
        self.set_open_plan = folder / "open.json"
        self.set_open_plan.touch()
        saved_set = folder / "Fixture.als"
        self.opened = {"status": "open_observed", "set": str(saved_set), "observation_id": "exchange"}
        self.before = {"path": str(saved_set), "session": "bridge", "track": "Blank", "track_index": 2,
                       "scene": 4, "layout": "slot-and-chain-identities", "target_armed": False, "other_armed": [],
                       "source": {"place": "Clips", "file": self.clip.name, "identity": "file-uri"},
                       "occupied": False, "devices": [], "clip": None}
        self.bridge = Mock()
        self.bridge.saved_path.return_value = saved_set
        self.bridge.inspect.return_value = {"tracks": [{"name": "Sentinel"}, {"name": "Blank"}]}
        self.bridge.observe_live_clip.side_effect = self.observe
        self.after = None
        self.adapter = Mock()
        self.adapter.observe_live_clip_drop.return_value = {"handle": "100"}
        self.enterContext(patch("liveops.live_clip_load.WindowsLiveDialog", return_value=self.adapter))
        self.enterContext(patch("liveops.live_clip_load.verify_set_open", return_value=self.opened))
        self.enterContext(patch("liveops.live_clip_load.open_bridge", side_effect=lambda _: nullcontext(self.bridge)))
        self.cli("refresh")

    def observe(self, path, index, scene, *, read_back, kind="midi"):
        self.assertEqual((path, index, scene), (self.clip, 2, 4))
        return self.after if read_back else self.before

    def cli(self, action, *args, status=0):
        output = StringIO()
        with redirect_stdout(output):
            result = main(["library", action, *map(str, args), "--config", str(self.config), "--json"])
        data = json.loads(output.getvalue())
        self.assertEqual(result, status, data)
        return data

    def preview(self):
        plan = self.cli("plan-live-clip-load", self.clip.name, "--root", "clips", "--track", "Blank",
                        "--scene", 4, "--set-open-plan", self.set_open_plan)
        self.plan_path.write_text(json.dumps(plan), encoding="utf-8")
        return plan

    def execute(self, action, plan, *, status=0):
        return self.cli(f"{action}-live-clip-load", "--plan", self.plan_path, "--expected-plan-id", plan["id"],
                        status=status)

    def matched_clip(self, plan):
        expected = plan["expected"]
        return self.before | {"source": None, "track": "Test Kit", "occupied": True, "devices": expected["devices"],
                              "clip": {key: value for key, value in expected.items() if key != "devices"}}

    def test_exact_preview_apply_and_independent_verify(self):
        plan = self.preview()
        self.assertEqual(plan["expected"]["notes"], [[42, 1, 0.125, 80, True, 0.5, 0, 0]])
        self.assertEqual(plan["expected"]["devices"], [["DrumGroupDevice", "Test Kit"]])
        self.execute("verify", plan, status=1)
        self.adapter.dispatch_live_clip_drop.assert_not_called()
        self.after = self.matched_clip(plan)
        observed = self.execute("apply", plan)
        self.assertEqual((observed["track_index"], observed["scene"], observed["track"]), (2, 4, "Test Kit"))
        self.assertEqual(self.execute("verify", plan), observed)
        self.execute("apply", plan, status=1)
        self.adapter.dispatch_live_clip_drop.assert_called_once()

    def test_stale_destination_and_tampered_plan_are_rejected_before_dispatch(self):
        plan = self.preview()
        self.before = self.before | {"layout": "changed elsewhere"}
        result = self.execute("apply", plan, status=1)
        self.assertIn("changed", result["error"]["message"])
        plan["window"]["handle"] = "different window"
        self.plan_path.write_text(json.dumps(plan), encoding="utf-8")
        self.assertIn("approved", self.execute("apply", plan, status=1)["error"]["message"])
        self.adapter.dispatch_live_clip_drop.assert_not_called()

    def test_lost_reply_can_be_verified_but_never_replayed(self):
        plan = self.preview()
        self.adapter.dispatch_live_clip_drop.side_effect = DialogError("lost reply", uncertain=True)
        self.assertEqual(self.execute("apply", plan, status=1)["status"], "dispatch_unknown")
        self.execute("apply", plan, status=1)
        self.after = self.matched_clip(plan) | {"layout": "unexpected extra track"}
        self.execute("verify", plan, status=1)
        self.after = self.matched_clip(plan) | {"devices": [["DrumGroupDevice", "Different Kit"]]}
        self.execute("verify", plan, status=1)
        self.after = self.matched_clip(plan)
        self.assertEqual(self.execute("verify", plan)["status"], "verified")
        self.adapter.dispatch_live_clip_drop.assert_called_once()

    def test_audio_drop_pins_wav_bytes_and_verifies_native_clip(self):
        samples = self.clip.parent / "Samples"
        samples.mkdir()
        media = samples / "Test.wav"
        write_wave(media, 100)
        reference = saved_reference(media.name, media.stat().st_size, 123)
        audio = ('<Ableton MajorVersion="5"><LiveSet><Tracks><AudioTrack>'
                 '<DeviceChain><DeviceChain><Devices /></DeviceChain></DeviceChain>'
                 '<AudioClip><Name Value="Test Clip" /><IsWarped Value="false" />'
                 '<SampleVolume Value="1" /><PitchCoarse Value="0" /><PitchFine Value="0" />'
                 '<Loop><LoopStart Value="0" /><LoopEnd Value="0.00008" /><StartRelative Value="0" />'
                 f'<LoopOn Value="false" /><OutMarker Value="0.00008" /></Loop>{reference}</AudioClip>'
                 '</AudioTrack></Tracks></LiveSet></Ableton>')
        self.clip.write_bytes(gzip.compress(audio.encode()))
        self.cli("refresh")
        plan = self.preview()
        self.bridge.observe_live_clip.assert_called_with(self.clip, 2, 4, read_back=False, kind="audio")
        self.assertEqual(plan["expected"]["audio"]["file_path"], str(media))
        write_wave(media, 200)
        self.assertIn("changed", self.execute("apply", plan, status=1)["error"]["message"])
        self.adapter.dispatch_live_clip_drop.assert_not_called()
        write_wave(media, 100)
        self.after = self.matched_clip(plan)
        self.after["clip"]["gain"] = 0.4000000059604645
        self.assertEqual(self.execute("apply", plan)["status"], "verified")
        self.assertEqual(self.execute("verify", plan)["clip"]["audio"]["sample_length"], 4)
        self.after["clip"]["audio"]["file_path"] = str(samples / "Wrong.wav")
        self.assertIn("observed WAV", self.execute("verify", plan, status=1)["error"]["message"])
