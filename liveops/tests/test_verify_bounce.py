import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from liveops.set_save import SetSaveError
from liveops.verify_bounce import verify_bounce
from test_saved_media import saved_reference, write_wave


_BOUNDS = ('<CurrentStart Value="0" /><CurrentEnd Value="8" /><Loop><LoopStart Value="0" />'
           '<LoopEnd Value="8" /><StartRelative Value="0" /><OutMarker Value="8" />'
           '<LoopOn Value="false" /></Loop>')
_MIDI = (f'<MidiClip>{_BOUNDS}<Notes><KeyTracks><KeyTrack><MidiKey Value="60" />'
         '<Notes><MidiNoteEvent Time="0" Duration="1" /></Notes></KeyTrack></KeyTracks></Notes></MidiClip>')


def _sequence(name, region, clip):
    return (f'<{name}><ClipSlotList><ClipSlot Id="0"><ClipSlot><Value>{clip}</Value></ClipSlot>'
            f'</ClipSlot></ClipSlotList><{region}><ArrangerAutomation><Events>{clip}</Events>'
            f'</ArrangerAutomation></{region}></{name}>')


def _saved(path, kind, name, frozen, sequence, *, identity="1"):
    data = ('<Ableton MajorVersion="5" MinorVersion="12.0_12402" SchemaChangeCount="5"><LiveSet><Tracks>'
            f'<{kind}Track Id="{identity}"><Name><EffectiveName Value="{name}" /></Name>'
            f'<Freeze Value="{frozen}" /><TrackGroupId Value="-1" /><DeviceChain>'
            '<AudioOutputRouting><Target Value="AudioOut/Main" /></AudioOutputRouting>'
            '<Mixer><Volume><Manual Value="1" /></Volume><Pan><Manual Value="0" /></Pan></Mixer>'
            f'{sequence}</DeviceChain></{kind}Track>'
            '<ReturnTrack Id="4"><Name><EffectiveName Value="Return" /></Name></ReturnTrack>'
            '</Tracks></LiveSet></Ableton>')
    path.write_bytes(gzip.compress(data.encode()))


class VerifyBounce(unittest.TestCase):
    def test_checks_midi_continuity_and_exact_rendered_audio(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            original, frozen, bounced = (root / name for name in ("MIDI.als", "Frozen.als", "Audio.als"))
            frozen_dir, bounce_dir = (root / "Samples" / "Processed" / name for name in ("Freeze", "Bounce"))
            frozen_dir.mkdir(parents=True)
            bounce_dir.mkdir(parents=True)
            render, delivery = frozen_dir / "Piano.wav", bounce_dir / "Piano.wav"
            write_wave(render, 100)
            write_wave(delivery, 100)
            frozen_ref = saved_reference("Processed/Freeze/Piano.wav", 0, 0)
            audio_ref = saved_reference("Processed/Bounce/Piano.wav", delivery.stat().st_size, 123)
            midi = _sequence("MainSequencer", "ClipTimeable", _MIDI)
            freeze = _sequence("FreezeSequencer", "Sample", f'<AudioClip>{_BOUNDS}<IsWarped Value="true" />'
                               f'{frozen_ref}</AudioClip>')
            audio = _sequence("MainSequencer", "Sample", f'<AudioClip>{_BOUNDS}<IsWarped Value="true" />'
                              f'{audio_ref}</AudioClip>')
            _saved(original, "Midi", "Piano", "false", midi)
            _saved(frozen, "Midi", "Piano", "true", midi + freeze)
            _saved(bounced, "Audio", "Piano Audio", "false", audio, identity="9")
            result = verify_bounce(root, original, frozen, bounced, "Piano")
            self.assertEqual(result["status"], "bounce_verified")
            self.assertEqual(result["session"][0]["scene"], 1)
            self.assertEqual(result["arrangement"][0]["bounced"]["frames"], 4)
            self.assertEqual(result["session"][0]["frozen"]["sha256"], result["session"][0]["bounced"]["sha256"])
            write_wave(delivery, 200)
            with self.assertRaisesRegex(SetSaveError, "differs from"):
                verify_bounce(root, original, frozen, bounced, "Piano")
            write_wave(delivery, 100)
            _saved(frozen, "Midi", "Piano", "true", midi.replace('Value="60"', 'Value="61"') + freeze)
            with self.assertRaisesRegex(SetSaveError, "original MIDI"):
                verify_bounce(root, original, frozen, bounced, "Piano")
