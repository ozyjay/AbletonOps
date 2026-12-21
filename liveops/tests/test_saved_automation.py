import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from liveops.saved_automation import edit_volume_point
from liveops.set_save import SetSaveError


class SavedAutomation(unittest.TestCase):
    def test_replaces_only_the_reviewed_volume_point_between_its_neighbors(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source, destination = root / "Source.als", root / "Edited.als"
            lane = ('<AutomationEnvelope Id="0"><EnvelopeTarget><PointeeId Value="42" /></EnvelopeTarget>'
                    '<Automation><Events><FloatEvent Id="0" Time="0" Value="0.5" />'
                    '<FloatEvent Id="1" Time="4" Value="0.5" />'
                    '<FloatEvent Id="2" Time="8" Value="0.75" CurveControl1X="0.4" />'
                    '<FloatEvent Id="3" Time="12" Value="0.5" />'
                    '<FloatEvent Id="4" Time="16" Value="0.5" /></Events>'
                    '<AutomationTransformViewState><IsTransformPending Value="false" /><TimeAndValueTransforms />'
                    '</AutomationTransformViewState></Automation></AutomationEnvelope>')
            raw = ('<Ableton MajorVersion="5" MinorVersion="12.0_12402" SchemaChangeCount="5"><LiveSet><Tracks>'
                   '<MidiTrack Id="6"><Name><EffectiveName Value="Keys" /></Name>'
                   f'<AutomationEnvelopes><Envelopes>{lane}</Envelopes></AutomationEnvelopes>'
                   '<DeviceChain><Mixer><Volume><AutomationTarget Id="42"><LockEnvelope Value="0" />'
                   '</AutomationTarget></Volume></Mixer></DeviceChain></MidiTrack></Tracks></LiveSet></Ableton>').encode()
            source.write_bytes(gzip.compress(raw))
            args = (root, source, destination, "Keys", 4, 8, 12, 0.25)
            preview = edit_volume_point(*args)
            self.assertEqual((preview["before_linear_gain"], preview["after_linear_gain"]), (0.75, 0.25))
            self.assertFalse(destination.exists())
            with self.assertRaisesRegex(SetSaveError, "preceding and following"):
                edit_volume_point(root, source, destination, "Keys", 0, 8, 12, 0.25)
            with self.assertRaisesRegex(SetSaveError, "reviewed preview"):
                edit_volume_point(*args, expected="stale")
            applied = edit_volume_point(*args, expected=preview["id"])
            self.assertEqual(applied["status"], "volume_point_saved")
            self.assertEqual(gzip.decompress(destination.read_bytes()), raw.replace(b'Value="0.75"', b'Value="0.25"'))
            self.assertEqual(gzip.decompress(source.read_bytes()), raw)
