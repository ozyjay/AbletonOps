"""Locate low-level gaps in a recording of a continuous playback reference."""
import argparse
import json
import math
import wave
from pathlib import Path


def channel_rms(block, channels, width):
    sums = [0] * channels
    frames = len(block) // (channels * width)
    for index, offset in enumerate(range(0, len(block), width)):
        sample = int.from_bytes(block[offset:offset + width], "little", signed=True)
        sums[index % channels] += sample * sample
    scale = 1 << (8 * width - 1)
    return [math.sqrt(total / frames) / scale for total in sums]


def scan(path, window_ms, floor_dbfs, minimum_gap_ms):
    if (window_ms <= 0 or minimum_gap_ms < window_ms or not math.isfinite(floor_dbfs)
            or floor_dbfs >= 0):
        raise ValueError("Use positive window and gap durations and a negative RMS floor in dBFS")
    with wave.open(str(path), "rb") as recording:
        channels, width, rate, frames, *_ = recording.getparams()
        if width not in (2, 3, 4) or frames == 0:
            raise ValueError("Expected a nonempty 16-, 24- or 32-bit integer PCM WAV")
        step = max(1, round(window_ms * rate / 1000))
        floor = 10 ** (floor_dbfs / 20)
        minimum_frames = math.ceil(minimum_gap_ms * rate / 1000)
        starts = [None] * channels
        above_floor = [0] * channels
        gaps = []
        for frame in range(0, frames, step):
            count = min(step, frames - frame)
            block = recording.readframes(count)
            if len(block) != count * channels * width:
                raise ValueError("Recording ended before its declared frame count")
            for channel, rms in enumerate(channel_rms(block, channels, width)):
                if rms <= floor:
                    if starts[channel] is None:
                        starts[channel] = frame
                    continue
                above_floor[channel] += count
                start = starts[channel]
                if start is not None and frame - start >= minimum_frames:
                    gaps.append({"channel": channel + 1, "start_frame": start, "end_frame": frame})
                starts[channel] = None
        for channel, start in enumerate(starts, 1):
            if start is not None and frames - start >= minimum_frames:
                gaps.append({"channel": channel, "start_frame": start, "end_frame": frames})
    return {"sample_rate_hz": rate, "channels": channels, "frames": frames,
            "window_frames": step, "minimum_gap_frames": minimum_frames, "rms_floor_dbfs": floor_dbfs,
            "frames_above_floor_by_channel": above_floor,
            "gaps": sorted(gaps, key=lambda gap: (gap["start_frame"], gap["channel"]))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("--window-ms", type=int, required=True)
    parser.add_argument("--floor-dbfs", type=float, required=True)
    parser.add_argument("--minimum-gap-ms", type=int, required=True)
    args = parser.parse_args()
    try:
        report = scan(args.recording, args.window_ms, args.floor_dbfs, args.minimum_gap_ms)
    except (OSError, EOFError, ValueError, wave.Error) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
