"""Generate a portable two-bar, four-on-the-floor house drum pattern."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import random


@dataclass(frozen=True)
class HouseGroove:
    tempo_bpm: int = 124
    kick: int = 36
    clap: int = 39
    hat: int = 42
    swing: int = 50
    hat_variation: int = 0
    seed: int = 0

    def __post_init__(self):
        for name, lower, upper in (
            ("tempo_bpm", 110, 140), ("kick", 0, 127), ("clap", 0, 127), ("hat", 0, 127),
            ("swing", 50, 66), ("hat_variation", 0, 16), ("seed", 0, 2**32 - 1),
        ):
            value = getattr(self, name)
            if type(value) is not int or not lower <= value <= upper:
                raise ValueError(f"{name} must be an integer from {lower} to {upper}.")
        if len({self.kick, self.clap, self.hat}) != 3:
            raise ValueError("Kick, clap and hat must map to distinct MIDI pitches.")

    def note_file(self):
        rng = random.Random(self.seed)
        notes = []

        def add(pitch, start, velocity):
            notes.append({"pitch": pitch, "start": start, "duration": 0.125,
                          "velocity": velocity, "mute": False})

        for beat in range(8):
            add(self.kick, beat, 102)
            if beat % 2 == 1:
                add(self.clap, beat, 85)
            add(self.hat, beat + 0.5, 74)
            ghost_start = round(beat + 0.5 + self.swing / 200, 4)
            offset = rng.randint(-self.hat_variation, self.hat_variation)
            add(self.hat, ghost_start, 52 + offset)

        notes.sort(key=lambda note: (note["start"], note["pitch"]))
        return {"length_beats": 8, "notes": notes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new portable JSON note file")
    for field, default in vars(HouseGroove()).items():
        parser.add_argument("--" + field.replace("_", "-"), type=int, default=default)
    options = vars(parser.parse_args())
    output = options.pop("output")
    try:
        pattern = HouseGroove(**options)
        with output.open("x", encoding="utf-8", newline="\n") as destination:
            json.dump(pattern.note_file(), destination, indent=2)
            destination.write("\n")
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(f"Wrote {output}. Audition at {pattern.tempo_bpm} BPM in 4/4.")


if __name__ == "__main__":
    main()
