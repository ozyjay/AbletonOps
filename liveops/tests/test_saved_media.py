import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from liveops.saved_media import edit_saved_sample
from liveops.set_save import SetSaveError


def saved_reference(name, size, checksum):
    return (f'<SampleRef><FileRef><RelativePathType Value="3" /><RelativePath Value="Samples/{name}" />'
            f'<Path Value="" /><Type Value="1" /><OriginalFileSize Value="{size}" /><OriginalCrc Value="{checksum}" />'
            '</FileRef><DefaultDuration Value="4" /><DefaultSampleRate Value="48000" /></SampleRef>')


def write_wave(path, amplitude):
    with wave.open(str(path), "wb") as handle:
        handle.setparams((1, 2, 48000, 4, "NONE", "not compressed"))
        handle.writeframes(amplitude.to_bytes(2, "little", signed=True) * 4)


class SavedMedia(unittest.TestCase):
    def test_replace_uses_reference_only_and_relink_requires_matching_original(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            samples = root / "Samples"
            samples.mkdir()
            current, same, different = (samples / name for name in ("Original.wav", "Relocated.wav", "Alternate.wav"))
            for path, level in ((current, 100), (same, 100), (different, 200)):
                write_wave(path, level)
            size = current.stat().st_size
            original = saved_reference(current.name, size, 123)
            replacement = saved_reference(different.name, size, 456)
            relocated = saved_reference(same.name, size, 123)
            data = ('<Ableton MajorVersion="5" MinorVersion="12.0_12402" SchemaChangeCount="5"><LiveSet><Tracks>'
                    '<AudioTrack Id="2"><Name><EffectiveName Value="Main Audio" /></Name><DeviceChain>'
                    '<MainSequencer><Sample><ArrangerAutomation><Events>'
                    '<AudioClip Id="1"><CurrentStart Value="12" /><CurrentEnd Value="16" />'
                    f'<Loop><LoopStart Value="0" /></Loop>{original}</AudioClip></Events></ArrangerAutomation></Sample>'
                    '</MainSequencer></DeviceChain></AudioTrack>'
                    '<AudioTrack Id="3"><Name><EffectiveName Value="Ref" /></Name><DeviceChain><MainSequencer><ClipSlotList>'
                    f'<ClipSlot Id="0"><ClipSlot><Value><AudioClip>{replacement}</AudioClip></Value></ClipSlot></ClipSlot>'
                    f'<ClipSlot Id="1"><ClipSlot><Value><AudioClip>{relocated}</AudioClip></Value></ClipSlot></ClipSlot>'
                    '</ClipSlotList></MainSequencer></DeviceChain></AudioTrack></Tracks></LiveSet></Ableton>').encode()
            source, output = root / "Baseline.als", root / "Replaced.als"
            raw = gzip.compress(data)
            source.write_bytes(raw)
            args = (root, source, output, ("Main Audio", 12, 16))
            review = edit_saved_sample(*args, ("Ref", 1), "replace")
            self.assertEqual(review["after"], str(different))
            self.assertFalse(output.exists())
            with self.assertRaisesRegex(SetSaveError, "recorded original"):
                edit_saved_sample(*args, ("Ref", 1), "relink")
            self.assertEqual(edit_saved_sample(*args, ("Ref", 1), "replace", expected=review["id"])["status"],
                             "sample_edit_saved")
            self.assertEqual(gzip.decompress(output.read_bytes()), data.replace(original.encode(), replacement.encode(), 1))
            self.assertEqual(source.read_bytes(), raw)
            current.unlink()
            relink_args = (root, source, root / "Relinked.als", ("Main Audio", 12, 16), ("Ref", 2), "relink")
            preview = edit_saved_sample(*relink_args)
            self.assertIsNone(preview["before_sha256"])
            self.assertEqual(edit_saved_sample(*relink_args, expected=preview["id"])["status"], "sample_edit_saved")
            self.assertEqual(gzip.decompress(relink_args[2].read_bytes()), data.replace(original.encode(), relocated.encode(), 1))
