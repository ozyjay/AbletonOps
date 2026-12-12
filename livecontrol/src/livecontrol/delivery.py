"""Inspect local WAV outputs after a Live render."""

from pathlib import Path
import struct
import wave

from .errors import LiveControlError


def _midi_delta(value):
    if not 0 <= value < 1 << 28:
        raise LiveControlError("midi_timing", "A MIDI delta exceeds the Standard MIDI File range.")
    data = [value & 127]
    value >>= 7
    while value:
        data.append(128 | (value & 127))
        value >>= 7
    return bytes(reversed(data))


def export_midi(clip, output):
    ticks_per_beat = 960
    end = round(clip.length_beats * ticks_per_beat)
    if end < 1:
        raise LiveControlError("midi_timing", "Clip duration is shorter than one MIDI tick.")
    events = []
    note_ends = {}
    omitted = 0
    for note in sorted(clip.notes, key=lambda item: item.start):
        if note.mute:
            omitted += 1
            continue
        start = round(note.start * ticks_per_beat)
        stop = round((note.start + note.duration) * ticks_per_beat)
        if stop <= start or stop > end:
            raise LiveControlError("midi_timing", "A note cannot be represented within the clip at 960 ticks per beat.")
        if note_ends.get(note.pitch, -1) > start:
            raise LiveControlError("midi_overlap", f"Overlapping notes on pitch {note.pitch} share one MIDI channel.")
        note_ends[note.pitch] = stop
        events.extend(((start, 0x90, note.pitch, max(1, round(note.velocity))),
                       (stop, 0x80, note.pitch, 0)))

    track = bytearray()
    previous = 0
    for tick, message, pitch, velocity in sorted(events):
        track.extend(_midi_delta(tick - previous))
        track.extend((message, pitch, velocity))
        previous = tick
    track.extend(_midi_delta(end - previous))
    track.extend(b"\xff\x2f\x00")
    header = struct.pack(">4sIHHH4sI", b"MThd", 6, 0, 1, ticks_per_beat, b"MTrk", len(track))
    path = Path(output)
    if path.suffix.lower() not in (".mid", ".midi"):
        raise LiveControlError("usage", "Choose a .mid or .midi output path.")
    with path.open("xb") as file:
        file.write(header + track)
    return {"status": "exported", "path": str(path.resolve()), "ticks_per_beat": ticks_per_beat,
            "duration_ticks": end, "notes_written": len(events) // 2, "muted_notes_omitted": omitted}


def _wav_metadata(path: Path) -> dict:
    try:
        with wave.open(str(path), "rb") as file:
            if file.getformat() == wave.WAVE_FORMAT_IEEE_FLOAT:
                raise ValueError("Expected integer PCM encoding.")
            frames = file.getnframes()
            rate = file.getframerate()
            channels = file.getnchannels()
            width = file.getsampwidth()
            if rate <= 0:
                raise ValueError("The sample rate must be positive.")
            if frames <= 0:
                raise ValueError("The render is empty.")
            file.setpos(frames - 1)
            try:
                last_frame = file.readframes(1)
            except RuntimeError as error:
                raise ValueError("The frame offset exceeds the RIFF chunk.") from error
            if len(last_frame) != channels * width:
                raise ValueError("The render ends before the frame count in its header.")
    except (wave.Error, OSError, ValueError, EOFError) as error:
        raise LiveControlError("invalid_stem", f"Invalid PCM WAV file {path}. {error}") from error
    return {"path": str(path), "frames": frames, "sample_rate": rate, "channels": channels,
            "bit_depth": 8 * width, "duration_seconds": frames / rate}


def inspect_stems(paths, expected_rate=None, expected_channels=None, expected_frames=None):
    stems = []
    seen = set()
    for raw_path in paths:
        path = Path(raw_path).resolve()
        if path in seen:
            raise LiveControlError("usage", f"Stem path is listed twice: {path}.")
        seen.add(path)
        stems.append(_wav_metadata(path))
    mismatches = []
    for stem in stems:
        for field, expected in (
            ("sample_rate", expected_rate if expected_rate is not None else stems[0]["sample_rate"]),
            ("frames", expected_frames if expected_frames is not None else stems[0]["frames"]),
            ("channels", expected_channels),
        ):
            if expected is not None and stem[field] != expected:
                mismatches.append({"path": stem["path"], "property": field,
                                   "expected": expected, "observed": stem[field]})
    if mismatches:
        raise LiveControlError("stem_mismatch", "Rendered WAV metadata differs from the expected values.",
                               mismatches=mismatches)
    return {"status": "verified_metadata", "stems": stems}
