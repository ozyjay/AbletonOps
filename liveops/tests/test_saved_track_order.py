import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from liveops.saved_track_order import edit_track_order
from liveops.set_save import SetSaveError


def track(kind, identity, name, custom="", link="-1"):
    return (f'<{kind} Id="{identity}"><Name><EffectiveName Value="{name}" />'
            f'<UserName Value="{custom}" /></Name><TrackGroupId Value="-1" />'
            f'<LinkedTrackGroupId Value="{link}" /><DeviceChain><AudioOutputRouting><Target Value="AudioOut/Main" />'
            f'</AudioOutputRouting></DeviceChain></{kind}>').encode()


class SavedTrackOrder(unittest.TestCase):
    def test_moves_track_bytes_in_both_directions_and_checks_names_and_routing(self):
        guitar = track("AudioTrack", 5, "1-Guitar")
        drums = track("MidiTrack", 7, "Drums", "Drums")
        bass = track("AudioTrack", 8, "3-Bass")
        reverb = track("ReturnTrack", 9, "A-Reverb")
        start = b'<Ableton MajorVersion="5" MinorVersion="12.0_12402" SchemaChangeCount="5"><LiveSet><Tracks>\n'
        end = b'</Tracks><MainTrack /></LiveSet></Ableton>'
        original = start + b"\n".join((guitar, drums, bass, reverb)) + end
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "Original.als"
            source.write_bytes(gzip.compress(original))
            scenarios = (
                ("1-Guitar", 3, ("Drums", "2-Bass", "3-Guitar"), (drums, bass, guitar, reverb)),
                ("3-Bass", 1, ("1-Bass", "2-Guitar", "Drums"), (bass, guitar, drums, reverb)),
            )
            for label, position, names, nodes in scenarios:
                with self.subTest(track=label):
                    target = root / f"{label}.als"
                    args = (root, source, target, label, position)
                    plan = edit_track_order(*args)
                    self.assertEqual(tuple(plan["after"]), names)
                    self.assertFalse(target.exists())
                    with self.assertRaisesRegex(SetSaveError, "reviewed preview"):
                        edit_track_order(*args, expected="stale")
                    self.assertEqual(edit_track_order(*args, expected=plan["id"])["status"], "track_order_saved")
                    self.assertEqual(gzip.decompress(target.read_bytes()), start + b"\n".join(nodes) + end)
            self.assertEqual(gzip.decompress(source.read_bytes()), original)
            target = root / "Rejected.als"
            source.write_bytes(gzip.compress(original.replace(b"AudioOut/Main", b"AudioOut/Track.8", 1)))
            with self.assertRaisesRegex(SetSaveError, "routing"):
                edit_track_order(root, source, target, "1-Guitar", 2)
            source.write_bytes(gzip.compress(original.replace(b'<LinkedTrackGroupId Value="-1"', b'<LinkedTrackGroupId Value="4"', 1)))
            with self.assertRaisesRegex(SetSaveError, "Unlink"):
                edit_track_order(root, source, target, "1-Guitar", 2)
            self.assertFalse(target.exists())
