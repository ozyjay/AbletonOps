"""Generate the reference files for the LiveControl scratch Set recipe."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import wave


REVISION = "scratch-v1"
SAMPLE_RATE = 48000
LENGTH = 96000
ONSET = 12000
TAIL = 84000


def write_fixture(folder):
    folder.mkdir(parents=True, exist_ok=False)
    sample = folder / "LC Test Signal.wav"
    with wave.open(str(sample), "wb") as audio:
        audio.setparams((1, 2, SAMPLE_RATE, LENGTH, "NONE", "not compressed"))
        signal = bytearray(2 * LENGTH)
        for frame in range(ONSET, TAIL):
            amplitude = max(1, 12000 * (TAIL - frame) // (TAIL - ONSET))
            struct.pack_into("<h", signal, frame * 2, amplitude if (frame // 60) % 2 == 0 else -amplitude)
        audio.writeframes(signal)

    def notes_file(name, notes):
        path = folder / name
        payload = {"length_beats": 8, "notes": [dict(zip(("pitch", "start", "duration", "velocity", "mute"), note))
                                                for note in notes]}
        path.write_bytes((json.dumps(payload, indent=2) + "\n").encode("utf-8"))
        return path

    source = notes_file("source.json", [(36, 0, 2, 96, False), (42, 1, 0.25, 78, False),
                                         (46, 1.125, 0.25, 74, False), (42, 7.75, 0.25, 70, True)])
    sentinel = notes_file("sentinel.json", [(60, 2, 0.5, 67, False)])
    hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (sample, source, sentinel)}
    manifest = {
        "revision": REVISION, "tempo": 120, "meter": [4, 4], "track_names": ["LC Drums", "LC Audio", "LC Sentinel"],
        "scene_names": ["LC Source", "LC Target", "LC Neighbor"],
        "clips": {"LC Drums": {"1": source.name, "2": None, "3": sentinel.name},
                  "LC Audio": {"1": sample.name, "2": None, "3": None},
                  "LC Sentinel": {"1": sentinel.name, "2": None, "3": None}},
        "render": {"start_beat": 8, "length_beats": 8, "sample_rate": SAMPLE_RATE, "frames": 192000,
                   "dry_onset_frame": ONSET, "dry_tail_exclusive_frame": TAIL},
        "source_media_sha256": hashes,
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new directory for the fixture media and manifest")
    args = parser.parse_args()
    print(json.dumps(write_fixture(args.directory), indent=2))
