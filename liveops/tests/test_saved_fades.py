import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from liveops.saved_fades import edit_saved_fade
from liveops.set_save import SetSaveError


_FADE = (
    '<Fades><FadeInLength Value="0" /><FadeOutLength Value="0" />'
    '<ClipFadesAreInitialized Value="true" /><CrossfadeInState Value="0" />'
    '<IsDefaultFadeIn Value="true" /><IsDefaultFadeOut Value="true" /></Fades>'
)


def clip(identifier, left, right):
    return (f'<AudioClip Id="{identifier}"><CurrentStart Value="{left}" /><CurrentEnd Value="{right}" />'
            '<IsWarped Value="false" /><Loop><LoopOn Value="false" /><StartRelative Value="0" />'
            '<OutMarker Value="2" /></Loop>'
            f'{_FADE}<SampleRef><FileRef><Path Value="Samples/Signal.wav" /></FileRef></SampleRef></AudioClip>')


def document(*clips):
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Ableton MajorVersion="5" MinorVersion="12.0_12402" SchemaChangeCount="5"><LiveSet><Tracks>'
            '<AudioTrack Id="7"><Name><EffectiveName Value="Audio &amp; Comp" /></Name>'
            '<DeviceChain><MainSequencer><Sample><ArrangerAutomation><Events>'
            + "".join(clips)
            + '</Events></ArrangerAutomation></Sample></MainSequencer></DeviceChain>'
            '<TakeLanes><TakeLanes><TakeLane Id="1"><ClipAutomation><Events>'
            + clip(1, 12, 16)
            + '</Events></ClipAutomation></TakeLane></TakeLanes></TakeLanes>'
            '</AudioTrack></Tracks></LiveSet></Ableton>').encode()


class SavedFades(unittest.TestCase):
    def test_verified_fade_patches_exact_clip_bytes_and_preserves_other_material(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, destination = root / "Baseline.als", root / "Fades.als"
            raw = document(clip(1, 12, 16), clip(2, 16, 20))
            compressed = gzip.compress(raw)
            source.write_bytes(compressed)
            args = (root, source, destination, "Audio & Comp", 12, 16, 0.25, 0.75)
            preview = edit_saved_fade(*args)
            self.assertEqual(preview["after_seconds"], {"In": 0.25, "Out": 0.75})
            self.assertFalse(destination.exists())
            self.assertEqual(edit_saved_fade(*args, expected=preview["id"])["status"], "fade_saved")
            expected = (_FADE.replace('FadeInLength Value="0"', 'FadeInLength Value="0.25"')
                        .replace('FadeOutLength Value="0"', 'FadeOutLength Value="0.75"')
                        .replace('IsDefaultFadeIn Value="true"', 'IsDefaultFadeIn Value="false"')
                        .replace('IsDefaultFadeOut Value="true"', 'IsDefaultFadeOut Value="false"')).encode()
            self.assertEqual(gzip.decompress(destination.read_bytes()), raw.replace(_FADE.encode(), expected, 1))
            self.assertEqual(source.read_bytes(), compressed)

    def test_refuses_stale_preview_ambiguous_target_and_existing_destination(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, destination = root / "Baseline.als", root / "Fades.als"
            raw = document(clip(1, 12, 16))
            source.write_bytes(gzip.compress(raw))
            args = (root, source, destination, "Audio & Comp", 12, 16)
            plan = edit_saved_fade(*args, fade_out=0.5)
            source.write_bytes(gzip.compress(raw.replace(b"Samples/Signal.wav", b"Samples/Other.wav")))
            with self.assertRaisesRegex(SetSaveError, "reviewed preview"):
                edit_saved_fade(*args, fade_out=0.5, expected=plan["id"])
            with self.assertRaisesRegex(SetSaveError, "inside the unwarped"):
                edit_saved_fade(*args, fade_in=1.5, fade_out=1.5)
            source.write_bytes(gzip.compress(document(clip(1, 12, 16), clip(2, 12, 16))))
            with self.assertRaisesRegex(SetSaveError, "identify one"):
                edit_saved_fade(*args, fade_out=0.5)
            source.write_bytes(gzip.compress(raw.replace(b'IsWarped Value="false"', b'IsWarped Value="true"')))
            with self.assertRaisesRegex(SetSaveError, "unwarped"):
                edit_saved_fade(*args, fade_out=0.5)
            self.assertFalse(destination.exists())
            destination.write_bytes(b"existing Set")
            with self.assertRaisesRegex(SetSaveError, "does not exist"):
                edit_saved_fade(*args, fade_out=0.5)
            self.assertEqual(destination.read_bytes(), b"existing Set")
