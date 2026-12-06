"""Check the three Main exports in the scratch-v1 render fixture."""

import argparse
from itertools import groupby
import json
from pathlib import Path
import wave

from prepare_scratch import LENGTH, ONSET, REVISION, SAMPLE_RATE, TAIL


FRAME_BYTES = 6  # Stereo, signed 24-bit PCM.


def read_render(path):
    with wave.open(str(path), "rb") as audio:
        expected = (2, 3, SAMPLE_RATE, 2 * LENGTH)
        observed = (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getnframes())
        if observed != expected:
            raise ValueError(f"{path}: expected stereo 24-bit PCM, {SAMPLE_RATE} Hz and {2 * LENGTH} frames.")
        pcm = audio.readframes(2 * LENGTH)
    if len(pcm) != FRAME_BYTES * 2 * LENGTH:
        raise ValueError(f"{path}: truncated PCM data.")
    return pcm


def signal_ranges(pcm):
    offset = 0
    spans = []
    frames = (pcm[index:index + FRAME_BYTES] for index in range(0, len(pcm), FRAME_BYTES))
    silence = bytes(FRAME_BYTES)
    for active, run in groupby(frames, key=lambda frame: frame != silence):
        end = offset + sum(1 for _ in run)
        if active:
            spans.append((offset, end))
        offset = end
    return spans


def verify(single_dry, double_dry, single_wet):
    paths = {"single_dry": single_dry, "double_dry": double_dry, "single_wet": single_wet}
    if len({path.resolve() for path in paths.values()}) != len(paths):
        raise ValueError("Supply three distinct render files.")
    renders = {name: read_render(path) for name, path in paths.items()}
    spans = {name: signal_ranges(pcm) for name, pcm in renders.items()}
    errors = []
    if spans["single_dry"] != [(ONSET, TAIL)]:
        errors.append("The single dry render does not match the expected signal and silence boundaries.")
    if spans["double_dry"] != [(ONSET, TAIL), (LENGTH + ONSET, LENGTH + TAIL)]:
        errors.append("The double dry render does not match the two expected signal ranges.")
    midpoint = LENGTH * FRAME_BYTES
    reference = renders["single_dry"][:midpoint]
    if renders["double_dry"] != reference + reference:
        errors.append("The two dry clips differ in PCM from the single dry reference.")
    wet = spans["single_wet"]
    tail_frames = sum(end - max(start, TAIL) for start, end in wet if end > TAIL)
    gap_tail_frames = sum(max(0, min(end, LENGTH + ONSET) - max(start, TAIL)) for start, end in wet)
    if not wet or wet[0][0] != ONSET:
        errors.append("The return-enabled render does not start at the dry onset.")
    if not gap_tail_frames:
        errors.append("The return-enabled render has no signal between the dry cutoff and the second clip's onset.")
    return {"status": "failed" if errors else "verified", "fixture": REVISION, "sample_rate": SAMPLE_RATE,
            "frames": 2 * LENGTH, "nonzero_ranges": spans, "wet_tail_frames": tail_frames, "errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("single-dry", "double-dry", "single-wet"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(args.single_dry, args.double_dry, args.single_wet)
    except (OSError, ValueError, EOFError, wave.Error) as error:
        report = {"status": "failed", "fixture": REVISION, "errors": [str(error)]}
    print(json.dumps(report, indent=2))
    return int(report["status"] != "verified")


if __name__ == "__main__":
    raise SystemExit(main())
