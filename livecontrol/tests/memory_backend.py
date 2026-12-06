"""Test backend with positional Set objects and scripted observation or dispatch faults."""

from collections import Counter
from contextlib import contextmanager
from copy import deepcopy

from livecontrol.backend import Selection, SlotRef, is_flag, is_number
from livecontrol.errors import LiveControlError
from livecontrol.notes import Clip


class MemoryBackend:
    name = "In memory"
    observation_timeout = 0.01

    def __init__(self):
        self.tracks = [{"name": "Drums", "has_midi_input": True, "volume": 0.75,
                        "panning": 0.0, "mute": False, "solo": False, "sends": [0.0], "devices": []}]
        self.scenes = [{"name": name} for name in ("Source", "Variation", "Blank")]
        self.song = {"tempo": 123.75, "signature_numerator": 4, "signature_denominator": 4,
                     "is_playing": False, "current_song_time": 0.0}
        self.clips = {}
        self.selections = {}
        self.routes = {}
        self.arrangement = {}
        self.cue_points = ()
        self.playing = set()
        self.calls = []
        self.writes = []
        self.counts = Counter()
        self.faults = {}
        self.note_limit = 1000
        self.active = False

    @contextmanager
    def connect(self, timeout):
        self.active = True
        self.calls.append(("open", (timeout,)))
        try:
            yield self
        finally:
            self.active = False
            self.calls.append(("close", ()))

    def next(self, operation, effect, *, offset=1):
        self.faults[operation, self.counts[operation] + offset] = effect

    def _call(self, operation, args, perform, *, write=False):
        self.calls.append((operation, args))
        self.counts[operation] += 1
        if write:
            self.writes.append((operation, args))
        if effect := self.faults.pop((operation, self.counts[operation]), None):
            return effect()
        return perform()

    def probe(self):
        self._call("probe", (), lambda: None)

    def track_names(self):
        return self._call("track_names", (), lambda: tuple(track["name"] for track in self.tracks))

    def scene_names(self):
        return self._call("scene_names", (), lambda: tuple(scene["name"] for scene in self.scenes))

    def scene_count(self):
        return len(self.scenes)

    def selection(self, resource):
        return self.selections.get(resource, Selection())

    def edit_structure(self, resource, action, position, kind=None):
        items = self.tracks if resource == "track" else self.scenes

        def edit():
            if action == "create":
                items.append({"name": f"New {kind or resource}"})
                return
            if action == "duplicate":
                duplicate = deepcopy(items[position])
                duplicate["name"] += " copy"
                items.insert(position + 1, duplicate)
            else:
                del items[position]
            relocated = {}
            for slot, clip in self.clips.items():
                axis = slot.track if resource == "track" else slot.scene
                if action == "delete" and axis == position:
                    continue
                if axis <= position:
                    relocated[slot] = clip
                if axis > position or (axis == position and action == "duplicate"):
                    updated = axis + (1 if action == "duplicate" else -1)
                    target = SlotRef(updated, slot.scene) if resource == "track" else SlotRef(slot.track, updated)
                    relocated[target] = deepcopy(clip) if axis == position else clip
            self.clips = relocated

        self._call("edit_structure", (resource, action, position, kind), edit, write=True)

    def _property(self, resource, fields, field, valid, *target):
        def read():
            value = fields[field]
            if not valid(value):
                raise LiveControlError("unexpected_reply", f"Invalid {resource} property {field}.")
            return value

        return self._call(f"{resource}_property:{field}", target, read)

    def _set_property(self, resource, fields, field, value, *target):
        self._call(f"set_{resource}_property:{field}", (*target, value),
                   lambda: fields.update({field: value}), write=True)

    def song_property(self, field, valid=is_number):
        return self._property("song", self.song, field, valid)

    def set_song_property(self, field, value):
        self._set_property("song", self.song, field, value)

    def track_property(self, track, field, valid=is_number):
        return self._property("track", self.tracks[track], field, valid, track)

    def set_track_property(self, track, field, value):
        self._set_property("track", self.tracks[track], field, value, track)

    def scene_property(self, scene, field, valid=is_number):
        return self._property("scene", self.scenes[scene], field, valid, scene)

    def set_scene_property(self, scene, field, value):
        self._set_property("scene", self.scenes[scene], field, value, scene)

    def clip_property(self, slot, field, valid=is_number):
        if field == "is_playing":
            return self._call("clip_property:is_playing", (slot,), lambda: slot in self.playing)
        return self._property("clip", self.clips[slot], field, valid, slot)

    def set_clip_property(self, slot, field, value):
        self._set_property("clip", self.clips[slot], field, value, slot)

    def send_level(self, track, send, valid=is_number):
        return self._property("send", self.tracks[track]["sends"], send, valid, track, send)

    def set_send_level(self, track, send, value):
        levels = self.tracks[track]["sends"]
        self._call("set_send_level", (track, send, value), lambda: levels.__setitem__(send, value), write=True)

    def routing_choices(self, track, field):
        return self.routes[track, field]

    def device_names(self, track):
        return tuple(device["name"] for device in self.tracks[track]["devices"])

    def device_parameters(self, track, device):
        return tuple(deepcopy(self.tracks[track]["devices"][device]["parameters"]))

    def parameter_names(self, track, device):
        return tuple(parameter["name"] for parameter in self.device_parameters(track, device))

    def parameter_value(self, track, device, parameter):
        return self.device_parameters(track, device)[parameter]["value"]

    def set_parameter_value(self, track, device, parameter, value):
        values = self.tracks[track]["devices"][device]["parameters"][parameter]
        self._set_property("parameter", values, "value", value, track, device, parameter)

    def arrangement_clips(self, track):
        return self.arrangement.get(track, ())

    def locators(self):
        return self.cue_points

    def rename_locator(self, index, name):
        def update():
            points = self.cue_points
            self.cue_points = points[:index] + (points[index]._replace(name=name),) + points[index + 1:]

        self._call("rename_locator", (index, name), update, write=True)

    def restore_automation(self):
        self._call("restore_automation", (), lambda: None, write=True)

    def capture_midi(self):
        self._call("capture_midi", (), lambda: None, write=True)

    def set_transport_playing(self, playing):
        self.set_song_property("is_playing", playing)

    def launch_scene(self, scene):
        self._call("launch_scene", (scene,), lambda: None, write=True)

    def stop_track_clips(self, track):
        self._call("stop_track_clips", (track,),
                   lambda: self.playing.difference_update({slot for slot in self.playing if slot.track == track}),
                   write=True)

    def global_launch_grid(self):
        return "bar"

    def clip_launch_grid(self, slot):
        return self.clips[slot]["grid"]

    def launch_clip(self, slot):
        self._call("launch_clip", (slot,), lambda: self.playing.add(slot), write=True)

    def stop_clip(self, slot):
        self._call("stop_clip", (slot,), lambda: self.playing.discard(slot), write=True)

    def slot_occupied(self, slot):
        return self._call("slot_occupied", (slot,), lambda: slot in self.clips)

    def track_slot_flags(self, track):
        return tuple(SlotRef(track, scene) in self.clips for scene in range(self.scene_count()))

    def clip_region(self, slot):
        bounds = {field: self.clip_property(slot, field)
                  for field in ("start_marker", "end_marker", "loop_start", "loop_end")}
        return {**bounds, "looping": bool(self.clip_property(slot, "looping", is_flag))}

    def seed_clip(self, slot, clip):
        self.clips[slot] = {"is_midi_clip": True, "length": clip.length_beats, "notes": list(clip.notes),
                            "start_marker": 0.0, "end_marker": clip.length_beats, "loop_start": 0.0,
                            "loop_end": clip.length_beats, "looping": True, "is_triggered": False, "grid": "inherit"}

    def read_midi(self, slot):
        return self._call("read_midi", (slot,),
                          lambda: Clip(self.clips[slot]["length"], tuple(self.clips[slot]["notes"])))

    def normalize_region_beat(self, field, beat):
        return beat

    def normalize_note_onset(self, beat):
        return beat

    def prepare_create_clip(self, slot, length):
        self.calls.append(("prepare_create_clip", (slot, length)))
        return lambda: self._call("create_clip", (slot, length),
                                  lambda: self.seed_clip(slot, Clip(length, ())), write=True)

    def prepare_add_notes(self, slot, notes):
        self.calls.append(("prepare_add_notes", (slot, notes)))
        if len(notes) > self.note_limit:
            raise LiveControlError("note_limit", "The note payload exceeds this backend's limit.")
        return lambda: self._call("add_notes", (slot, notes),
                                  lambda: self.clips[slot]["notes"].extend(notes), write=True)

    def prepare_remove_notes(self, slot, length, selected, untouched):
        self.calls.append(("prepare_remove_notes", (slot, selected)))

        def remove():
            for note in selected:
                self.clips[slot]["notes"].remove(note)

        return lambda: self._call("remove_notes", (slot, selected), remove, write=True)

    def copy_clip(self, source, target):
        def copy():
            self.clips[target] = deepcopy(self.clips[source])

        self._call("copy_clip", (source, target), copy, write=True)

    def clear_clip(self, slot):
        self._call("clear_clip", (slot,), lambda: self.clips.pop(slot), write=True)
