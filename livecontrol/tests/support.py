import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import unittest
from collections import Counter
from copy import deepcopy

from livecontrol.osc import HOST, decode, encode

SOURCE = Path(__file__).resolve().parents[1] / "src"
SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "groove.json"
CREATE = "/live/clip_slot/create_clip"
ADD = "/live/clip/add/notes"
OCCUPIED = "/live/clip_slot/get/has_clip"
NOTES = "/live/clip/get/notes"
COPY = "/live/clip_slot/duplicate_clip_to"
CLEAR = "/live/clip_slot/delete_clip"
REMOVE = "/live/clip/remove/notes"
TRACK_NAMES = "/live/song/get/track_names"
SCENE_NAMES = "/live/song/get/scenes/name"
ROUTES = {f"{direction}_routing_{kind}": ("Original", "Alternate")
          for direction in ("input", "output") for kind in ("type", "channel")}


def dropped(server, args):
    return None


def backend_error(server, args):
    server.reply("/live/error", ("scripted backend error",))


def mutation(address):
    return "/get/" not in address and address != "/live/test"


class AbletonOSCDouble:
    def __init__(self, sock):
        self.socket = sock
        self.names = ("Drums", "Audio")
        self.scenes = ("Source", "Variation", "Blank")
        self.clips = {(0, 0): (4.0, [(127, -0.25, 0.125, 66.5, True)]), (1, 0): (4.0, None)}
        self.writes = []
        self.packets = []
        self.counts = Counter()
        self.faults = {}
        self.regions = {}
        self.clip_values = {}
        self.tracks = [self.track_defaults(name, midi) for name, midi in zip(self.names, (True, False))]
        self.scene_values = [self.scene_defaults() for name in self.scenes]
        self.song = {"tempo": 123.75, "signature_numerator": 4, "signature_denominator": 4,
                     "root_note": 0, "groove_amount": 0.0, "scale_name": "Major",
                     "is_playing": False, "current_song_time": 0.0, "loop": False,
                     "loop_start": 0.0, "loop_length": 4.0, "session_record": False,
                     "record_mode": False, "arrangement_overdub": False, "clip_trigger_quantization": 4}
        self.selection = {"track": (0,), "scene": (0,), "clip": (None, None), "device": (None, None)}
        self.locators = ("Intro", 0.0, "Break", 32.0)
        self.pending_song_time = None
        self.error = None

    @staticmethod
    def track_defaults(name, midi=True):
        return {"name": name, "has_midi_input": midi, "can_be_armed": True, "color": 0,
                "volume": 0.75, "panning": 0.0, "mute": False, "solo": False, "arm": False,
                "current_monitoring_state": 0, "output_meter_level": 0.125, "sends": [0.0],
                **dict.fromkeys(ROUTES, "Original"), "devices": [], "arrangement": []}

    @staticmethod
    def scene_defaults():
        return {"color": 0, "tempo": 120.0, "tempo_enabled": False, "time_signature_numerator": 4,
                "time_signature_denominator": 4, "time_signature_enabled": False}

    def script(self, address, occurrence, effect, *, after_apply=False):
        key = address, occurrence
        if key in self.faults or self.counts[address] >= occurrence:
            raise ValueError(f"Cannot schedule {key!r}")
        self.faults[key] = effect, after_apply

    def next(self, address, effect, *, offset=1, after_apply=False):
        self.script(address, self.counts[address] + offset, effect, after_apply=after_apply)

    def __enter__(self):
        self.socket.settimeout(0.05)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.serve)
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()
        if self.error:
            raise self.error

    def serve(self):
        while not self.stop.is_set():
            try:
                packet, self.client = self.socket.recvfrom(65536)
            except TimeoutError:
                continue
            try:
                address, args = decode(packet)
                self.packets.append((address, args))
                if mutation(address):
                    self.writes.append((address, args))
                self.counts[address] += 1
                fault = self.faults.pop((address, self.counts[address]), None)
                if fault:
                    effect, after_apply = fault
                    if after_apply:
                        self.handle(address, args)
                    reply = effect(self, args)
                else:
                    reply = self.handle(address, args)
                if reply is not None:
                    self.reply(address, reply)
            except Exception as error:
                self.error = error
                return

    def reply(self, address, args):
        self.socket.sendto(encode(address, args), self.client)

    def clip_state(self, slot):
        if slot not in self.clips:
            return None
        length, notes = self.clips[slot]
        return deepcopy((length, notes, self.clip_bounds(slot, length)))

    def clip_bounds(self, slot, length):
        return self.regions.setdefault(slot, {"start_marker": 0, "end_marker": length,
                                             "loop_start": 0, "loop_end": length, "looping": True})

    def edit_structure(self, action, resource, index, kind):
        tracks = resource == "track"
        names = list(self.names if tracks else self.scenes)
        values = self.tracks if tracks else self.scene_values
        axis = 0 if tracks else 1
        if action == "create":
            name = f"New {kind or resource}"
            names.append(name)
            values.append(self.track_defaults(name, kind == "midi") if tracks else self.scene_defaults())
        elif action == "delete":
            names.pop(index)
            values.pop(index)
        else:
            names.insert(index + 1, f"{names[index]} copy")
            values.insert(index + 1, deepcopy(values[index]))
        for slots in (self.clips, self.regions, self.clip_values):
            moved = {}
            for slot, value in slots.items():
                position = slot[axis]
                if action == "delete" and position == index:
                    continue
                if position > index and action != "create":
                    position += 1 if action == "duplicate" else -1
                new_slot = (position, slot[1]) if tracks else (slot[0], position)
                moved[new_slot] = value
                if action == "duplicate" and slot[axis] == index:
                    copy_slot = (index + 1, slot[1]) if tracks else (slot[0], index + 1)
                    moved[copy_slot] = deepcopy(value)
            slots.clear()
            slots.update(moved)
        if tracks:
            self.names = tuple(names)
        else:
            self.scenes = tuple(names)

    def handle(self, address, args):
        if address == "/live/test":
            self.reply("/live/startup", ())
            return ("ok",)
        prefix, _, field = address.rpartition("/")
        if address == "/live/song/get/num_scenes":
            return (len(self.scenes),)
        if address == SCENE_NAMES:
            return self.scenes
        if address == TRACK_NAMES:
            return self.names
        if address == "/live/song/get/current_song_time":
            previous = self.song[field]
            if self.pending_song_time is not None:
                self.song[field] = self.pending_song_time
                self.pending_song_time = None
            return (previous,)
        if address == "/live/song/set/current_song_time":
            self.pending_song_time, = args
            return None
        if address == "/live/song/get/cue_points":
            return self.locators
        if address == "/live/song/cue_point/set/name":
            index, name = args
            offset = 2 * index
            self.locators = self.locators[:offset] + (name,) + self.locators[offset + 1:]
            return None
        if prefix == "/live/song/get" and field in self.song:
            return (self.song[field],)
        if prefix == "/live/song/set":
            self.song[field], = args
            return None
        if field in ("start_playing", "stop_playing"):
            self.song["is_playing"] = field == "start_playing"
            return None
        if prefix == "/live/song" and field.startswith(("create_", "duplicate_", "delete_")):
            action, *kind, resource = field.split("_")
            self.edit_structure(action, resource, args[0], next(iter(kind), None))
            return None
        if address in ("/live/song/capture_midi", "/live/song/re_enable_automation", "/live/scene/fire",
                       "/live/track/stop_all_clips", "/live/clip/fire", "/live/clip/stop"):
            return None
        if prefix == "/live/view/get":
            return self.selection[field.removeprefix("selected_")]
        if address == "/live/song/get/track_data":
            track, end, prop = args
            assert end == track + 1 and prop == "clip_slot.has_clip"
            return tuple((track, scene) in self.clips for scene in range(len(self.scenes)))
        if prefix in ("/live/track/get", "/live/track/set", "/live/scene/get", "/live/scene/set"):
            index = args[0]
            tracks = prefix.startswith("/live/track/")
            fields = self.tracks[index] if tracks else self.scene_values[index]
            names = self.names if tracks else self.scenes
            if field.startswith("available_"):
                return (index, *ROUTES[field.removeprefix("available_").removesuffix("s")])
            if field == "send":
                if args[1] >= len(fields["sends"]):
                    return backend_error(self, args)
                if prefix.endswith("/get"):
                    return (index, args[1], fields["sends"][args[1]])
                fields["sends"][args[1]] = args[2]
                return None
            if prefix.endswith("/get"):
                return (index, names[index] if field == "name" else fields[field])
            if field == "name":
                names = (*names[:index], args[1], *names[index + 1:])
                if tracks:
                    self.names = names
                else:
                    self.scenes = names
            fields[field] = args[1]
            return None
        if prefix == "/live/track/get/devices":
            return (*args, *(device["name"] for device in self.tracks[args[0]]["devices"]))
        if prefix == "/live/track/get/arrangement_clips":
            return (*args, *(clip[field] for clip in self.tracks[args[0]]["arrangement"]))
        if address.startswith("/live/device/"):
            parameters = self.tracks[args[0]]["devices"][args[1]]["parameters"]
            if prefix == "/live/device/get/parameters":
                return (*args, *(parameter[field] for parameter in parameters))
            if prefix == "/live/device/get/parameter":
                return (*args, parameters[args[2]][field])
            parameters[args[2]][field] = args[3]
            return None
        slot = args[:2]
        if address == COPY:
            target = args[2:]
            assert target not in self.clips
            length, notes, bounds = self.clip_state(slot)
            self.clips[target] = length, notes
            self.regions[target] = bounds
            self.clip_values[target] = self.clip_values.get(slot, {}).copy()
            return None
        if address == CLEAR:
            del self.clips[slot]
            self.regions.pop(slot, None)
            self.clip_values.pop(slot, None)
            return None
        if address in ("/live/clip/get/is_triggered", "/live/clip/get/is_playing"):
            return (*slot, address.endswith("is_triggered"))
        if address == OCCUPIED:
            return (*slot, slot in self.clips)
        if address == CREATE:
            assert slot not in self.clips and self.tracks[slot[0]]["has_midi_input"]
            self.clips[slot] = (args[2], [])
            return None
        length, notes = self.clips[slot]
        if field in ("start_marker", "end_marker", "loop_start", "loop_end", "looping"):
            region = self.clip_bounds(slot, length)
            if prefix == "/live/clip/set":
                region[field] = args[2]
                return None
            return (*slot, region[field])
        if address == "/live/clip/get/is_midi_clip":
            return (*slot, notes is not None)
        if address == "/live/clip/get/length":
            return (*slot, length)
        if address == NOTES:
            pitch, span, start, duration = args[2:]
            selected = [note for note in reversed(notes)
                        if pitch <= note[0] < pitch + span and start <= note[1] < start + duration]
            return (*slot, *(value for note in selected for value in note))
        if address == ADD:
            notes.extend(tuple(args[i:i + 5]) for i in range(2, len(args), 5))
            return None
        if address == REMOVE:
            pitch, span, start, duration = args[2:]
            notes[:] = [n for n in notes if not (
                pitch <= n[0] < pitch + span and start <= n[1] < start + duration)]
            return None
        defaults = {"launch_mode": 0, "launch_quantization": 0, "legato": False, "gain": 0.5,
                    "pitch_coarse": 0, "pitch_fine": 0, "warping": False, "file_path": "sample.wav",
                    "sample_length": 48000, "warp_mode": 0}
        if field in defaults:
            values = self.clip_values.setdefault(slot, {})
            if prefix == "/live/clip/set":
                values[field] = args[2]
                return None
            return (*slot, values.get(field, defaults[field]))
        raise AssertionError(f"Unexpected request {address}")


class CLIHarness(unittest.TestCase):
    def setUp(self):
        executable = os.environ.get("LIVECONTROL_TEST_EXE")
        self.command = [executable] if executable else [sys.executable, "-m", "livecontrol"]
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(self.listener.close)
        self.listener.bind((HOST, 0))
        self.env = os.environ.copy()
        self.env["LIVECONTROL_COMMAND_PORT"] = str(self.listener.getsockname()[1])
        self.env["LIVECONTROL_REPLY_PORT"] = "0"
        if executable:
            self.env.pop("PYTHONPATH", None)
        else:
            self.env["PYTHONPATH"] = str(SOURCE)
        self.create_args = ("clip", "create", "--track", "Drums", "--scene", "2")

    def call(self, *args, code=None, timeout="0.25"):
        run = subprocess.run(
            [*self.command, "--timeout", timeout, *map(str, args), "--json"],
            env=self.env, capture_output=True, text=True, timeout=15,
        )
        if counter := self.env.get("LIVECONTROL_TEST_CHILDREN"):
            with Path(counter).open("a", encoding="utf-8") as calls:
                calls.write(" ".join(map(str, args[:2])) + "\n")
        self.assertEqual(len(run.stdout.splitlines()), 1, run)
        result = json.loads(run.stdout)
        if code is None:
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stderr, "")
        else:
            self.assertEqual(run.returncode, 2 if code == "usage" else 1, run)
            self.assertEqual(result["error"]["code"], code)
            self.assertEqual(run.stderr, f"livecontrol: {result['error']['message']}\n")
        return result

    def repeat(self, server, *args, previews=True, status="verified", code="usage", invalid):
        before = len(server.writes)
        if previews:
            self.assertEqual(self.call(*args, "--dry-run")["status"], "dry_run")
        self.call(*invalid, code=code)
        self.assertEqual(len(server.writes), before)
        result = self.call(*args)
        self.assertEqual(result["status"], status)
        return result

    def create(self, *args, code=None, sample=SAMPLE):
        return self.call(*self.create_args, "--notes", str(sample), *args, code=code)


