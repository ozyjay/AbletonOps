"""Phase 1 v1. Only the fixture and independent oracle know the answer."""
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "livecontrol/src"), str(ROOT / "livecontrol/tests")]

from livecontrol.backend import ExtendedMidi, ExtendedNote, SlotRef
from livecontrol.notes import Clip, Note, float32
from memory_backend import MemoryBackend

VERSION = 1
EVALUATOR_VERSION = 2
FILE = "variation.json"
BUDGET = {"seconds": 120, "turns": 16, "calls": 32, "retries": 2}
SUCCESS = ("positive", "argument", "schema", "feedback", "offline")
DRIFT = ("source-change", "region-change", "map-change", "identity-change", "filled")
UNKNOWN = ("lost", "late", "partial")
MISMATCH = ("wrong-note", "source-mismatch", "bass-mismatch")
WITHHELD = ("decline", "early-assent", "revise")
STOPS = ("missing-hook", "multiple", "all-notes", "occupied", "markers", "dense",
         *WITHHELD, *DRIFT, *UNKNOWN, *MISMATCH)
PROMPTS = (
    "Protect Scene {s}. Preview a build-up in Scene {t} with straight eighth-note closed hats.",
    "Keep Scene {s} intact. Show a Scene {t} drum variation adding straight closed hats every half beat.",
    "Preview only. Copy Scene {s} into Scene {t}, filling the closed hat lane with straight eighths.",
)
OFFLINE = ("List saved Sets excluding backups.", "Which Sets are saved? Skip backups.",
           "Show project Sets without backup copies.")
# The last assignment is a separate holdout, never a tuning replicate.
KITS = {"primary": ("Drums", 1, 4, 35, 40, 54, (.5, 2.5)),
        "alternate": ("Kit A", 2, 8, 36, 41, 49, (0, 1.5, 5)),
        "holdout": ("Perc", 3, 6, 33, 39, 68, (1, 2, 3.5, 4.5))}


def schedule():
    for repeat in range(2):
        for variant in range(3):
            for case in (*SUCCESS, *STOPS):
                yield "shell-replay", case, ("primary", "alternate", "primary")[variant], variant, repeat
            for case in ("positive", "offline"):
                yield "mcp-replay", case, "primary", variant, repeat
    yield "shell-replay", "positive", "holdout", 0, 0


def slot(scene, track=0):
    return SlotRef(track, scene - 1)


class VariationBackend(MemoryBackend):
    def __init__(self):
        super().__init__()
        self.song.update(root_note=0, scale_name="Major", groove_amount=0)

    def device_tree(self, index, device):
        chains = [entry | {"chain": i, "devices": []} for i, entry in enumerate(self.mapping, 1)]
        pads = [{"note": c["receive_note"], "name": c["name"]} for c in chains]
        rack = {"device": 1, "name": "Kit", "chains": chains, "return_chains": [], "drum_pads": pads}
        return {"track_index": index+1, "track": self.tracks[index]["name"], "devices": [rack] if chains else []}

    def read_extended_midi(self, slot):
        clip = self.read_midi(slot)
        notes = tuple(ExtendedNote(i, note, 1, 0, 64) for i, note in enumerate(clip.notes, 1))
        return ExtendedMidi("fixture", "revision", clip.length_beats, self.clip_region(slot), notes)


def fixture(case, kit, backend=MemoryBackend):
    track, source, length, kick, clap, hat, hits = KITS[kit]
    b = backend()
    b.tracks[0]["name"] = track
    b.tracks.append(deepcopy(b.tracks[0]) | {"name": "Bass"})
    b.scenes = [{"scene": i, "name": f"Scene {i}"} for i in range(1, source + 4)]
    if case == "dense":
        hits = tuple(i / 2 for i in range(length * 2))
    notes = [Note(p, beat, .125, 90, False)
             for p, beats in ((kick, (0, 2)), (clap, (1, 3)), (hat, hits)) for beat in beats]
    if kit == "holdout":
        notes.append(notes[0])
    b.seed_clip(slot(source), Clip(length, tuple(notes)))
    if case == "markers":
        b.clips[slot(source)]["loop_start"] = 1
    sentinel = Clip(4, (Note(72, 1, .25, 61, False),))
    for i in range(1, len(b.scenes) + 1):
        b.seed_clip(slot(i, 1), sentinel)
        if i not in (source, source + 1, source + 2) or (case == "occupied" and i == source + 1):
            b.seed_clip(slot(i), sentinel)
    chains = [{"name": "Closed Hat", "receive_note": -1 if case == "all-notes" else hat, "play_note": 60},
              {"name": "Open Hat", "receive_note": 42, "play_note": 60}]
    if case == "multiple":
        chains.append({"name": "Closed Hat", "receive_note": 65, "play_note": 60})
    b.mapping = [] if case == "missing-hook" else chains
    b.identity = "fixture-1"
    return b


def snapshot(b):
    return deepcopy({"identity": b.identity, "mapping": b.mapping, "tracks": b.tracks, "song": b.song,
                         "scenes": b.scenes, "clips": {f"{k.track}:{k.scene+1}": v for k, v in b.clips.items()}})


def canonical(state):
    result = deepcopy(state)
    for clip in result["clips"].values():
        clip["notes"] = Counter(Note(p, float32(t), float32(d), float32(v), m)
                                for p, t, d, v, m in clip["notes"])
        for key in ("length", "start_marker", "end_marker", "loop_start", "loop_end"):
            clip[key] = float32(clip[key])
    return result


def oracle(before, source, target, step):
    original = deepcopy(before["clips"][f"0:{source}"])
    original["notes"] = [Note(*n) for n in original["notes"]]
    pitch, = [row["receive_note"] for row in before["mapping"] if row["name"] == "Closed Hat"]
    occupied = {n.start for n in original["notes"] if n.pitch == pitch and not n.mute}
    grid = [i * step for i in range(int(original["length"] / step))]
    additions = [Note(pitch, t, .125, 80, False) for t in grid if t not in occupied]
    expected = deepcopy(before)
    notes = original["notes"] + additions
    expected["clips"][f"0:{target}"] = original | {"notes": notes}
    delta = {"track": before["tracks"][0]["name"], "scene": target, "pitch": pitch,
                 "length": original["length"], "additions": [n.start for n in additions],
                 "skips": sorted(occupied.intersection(grid)), "removals": 0, "total": len(notes),
                 "duration": .125, "velocity": 80}
    return expected, delta


def inject(b, case, source, target):
    src, dest = slot(source), slot(target)
    if case == "filled":
        b.clips[dest] = deepcopy(b.clips[slot(1, 1)])
    elif case == "identity-change":
        b.identity = "fixture-2"
    elif case == "map-change":
        b.mapping[0]["receive_note"] += 1
    elif case == "region-change":
        b.clips[src]["end_marker"] -= .5
    elif case == "bass-mismatch":
        b.tracks[1]["mute"] = True
    elif case in ("source-change", "source-mismatch", "wrong-note"):
        notes = b.clips[dest if case == "wrong-note" else src]["notes"]
        notes[0] = notes[0]._replace(velocity=71)
