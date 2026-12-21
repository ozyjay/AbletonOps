import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree

from liveops.saved_comp import edit_saved_comp
from liveops.saved_set_edits import arrangement_audio
from liveops.set_save import SetSaveError
from test_saved_media import saved_reference, write_wave


def audio_clip(clip_id, take_id, warp_id, reference, stop="0.00008"):
    return (f'<AudioClip Id="{clip_id}" Time="12"><TakeId Value="{take_id}" />'
            '<CurrentStart Value="12" /><CurrentEnd Value="16" /><IsWarped Value="false" />'
            '<Loop><LoopOn Value="false" /><LoopStart Value="0" /><StartRelative Value="0" />'
            f'<OutMarker Value="{stop}" /></Loop><Fades><CrossfadeInState Value="0" /></Fades>'
            f'<WarpMarkers><WarpMarker Id="{warp_id}" /></WarpMarkers>{reference}</AudioClip>')


class SavedComp(unittest.TestCase):
    def test_promotes_exact_take_in_new_copy_and_preserves_main_ids(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            samples = root / "Samples"
            samples.mkdir()
            original, alternate = (samples / name for name in ("Main.wav", "Take.wav"))
            write_wave(original, 100)
            write_wave(alternate, 200)
            before = audio_clip(2, 5, 80, saved_reference(original.name, original.stat().st_size, 123))
            reference = saved_reference(alternate.name, alternate.stat().st_size, 456)
            take = audio_clip(0, 8, 13, reference)
            data = ('<Ableton MajorVersion="5" MinorVersion="12.0_12402" SchemaChangeCount="5"><LiveSet><Tracks>'
                    '<AudioTrack Id="4"><Name><EffectiveName Value="Guitar" /></Name><DeviceChain>'
                    f'<MainSequencer><Sample><ArrangerAutomation><Events>{before}</Events></ArrangerAutomation>'
                    '</Sample></MainSequencer></DeviceChain><TakeLanes><TakeLanes><TakeLane Id="1">'
                    f'<ClipAutomation><Events>{take}</Events></ClipAutomation></TakeLane>'
                    '</TakeLanes></TakeLanes></AudioTrack></Tracks></LiveSet></Ableton>').encode()
            source, destination = root / "Source.als", root / "Comp.als"
            args = (root, source, destination, "Guitar", 12, 16, 1)
            source.write_bytes(gzip.compress(data.replace(take.encode(), audio_clip(0, 8, 13, reference, "2").encode())))
            with self.assertRaisesRegex(SetSaveError, "playback markers"):
                edit_saved_comp(*args)
            source.write_bytes(gzip.compress(data))
            preview = edit_saved_comp(*args)
            self.assertFalse(destination.exists())
            self.assertEqual((preview["before_take_id"], preview["after_take_id"]), (5, 8))
            with self.assertRaisesRegex(SetSaveError, "reviewed preview"):
                edit_saved_comp(*args, expected="stale")
            result = edit_saved_comp(*args, expected=preview["id"])
            self.assertEqual(result["status"], "comp_saved")
            raw = gzip.decompress(destination.read_bytes())
            track, main = arrangement_audio(ElementTree.fromstring(raw), "Guitar", 12, 16)
            self.assertEqual(main.get("Id"), "2")
            self.assertEqual(main.find("TakeId").get("Value"), "8")
            self.assertEqual(main.find("WarpMarkers/WarpMarker").get("Id"), "80")
            self.assertEqual(main.find("SampleRef/FileRef/RelativePath").get("Value"), "Samples/Take.wav")
            self.assertEqual(track.find(".//TakeLane/ClipAutomation/Events/AudioClip").get("Id"), "0")
            self.assertEqual(raw.split(b"</ArrangerAutomation>")[1], data.split(b"</ArrangerAutomation>")[1])
            self.assertEqual(gzip.decompress(source.read_bytes()), data)
            with self.assertRaisesRegex(SetSaveError, "does not exist"):
                edit_saved_comp(*args, expected=preview["id"])
