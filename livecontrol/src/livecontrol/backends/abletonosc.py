"""Translate Live Set operations to the pinned AbletonOSC protocol."""

from contextlib import contextmanager
import math
from pathlib import Path

from ..backend import ArrangementClip, ClipRegion, Locator, Selection, is_flag, is_number, text_value
from ..errors import LiveControlError
from ..notes import Clip, Note, float32
from ..osc import Connection, encode
from .abletonosc_extensions import browser_discovery, browser_observation, extended_midi, request_extension


def _unexpected(address):
    return LiveControlError("unexpected_reply", f"Unexpected AbletonOSC response to {address}.")


def _note_extent(length):
    return max(1_000_000.0, float32(length * 2))


class AbletonOSC:
    name = "AbletonOSC"

    def __init__(self, connection):
        self._connection = connection
        self.observation_timeout = connection.timeout

    @classmethod
    @contextmanager
    def connect(cls, timeout):
        with Connection(timeout) as connection:
            yield cls(connection)

    def saved_path(self) -> Path:
        reply = self._connection.request("/live/abletonops/identity")
        if len(reply) != 2 or reply[0] != "1" or not isinstance(reply[1], str) or not reply[1]:
            raise LiveControlError("unexpected_reply", "The sample bridge did not confirm a saved Set path.")
        return Path(reply[1])

    def submit_sample(self, plan_id, path, index, track, scene, sample):
        return self._connection.request("/live/abletonops/load_sample", plan_id, str(path),
                                        index - 1, track, scene - 1, str(sample))

    def probe(self):
        address = "/live/test"
        if self._connection.request(address) != ("ok",):
            raise _unexpected(address)

    def browser_probe(self, scope, limit, positions):
        return browser_observation(self._connection, scope, limit, positions)

    def browser_page(self, scope=None, limit=None, parent=None, cursor=None, generation=None):
        return browser_discovery(self._connection, "page", scope, limit, parent, cursor, generation)

    def browser_resolve(self, item):
        return browser_discovery(self._connection, "resolve", item)

    def native_load_preview(self, item, track):
        return request_extension(self._connection, "native-load/v1/preview", item, track)

    def browser_load_preview(self, item, track):
        return request_extension(self._connection, "browser-load/v1/preview", item, track)

    def observe_live_clip(self, path, track_index, scene, read_back, kind="midi"):
        args = (str(path), track_index - 1, scene - 1, read_back)
        if kind == "midi":
            return request_extension(self._connection, "live-clip/v1/observe", *args)
        return request_extension(self._connection, "live-clip/v2/observe", *args, kind)

    def native_load_submit(self, plan_id, preview):
        return request_extension(self._connection, "native-load/v1/submit", plan_id, preview)

    def native_load_observe(self, plan_id, preview):
        return request_extension(self._connection, "native-load/v1/observe", plan_id, preview)

    def native_load_submit_attempt(self, plan_id, preview):
        return request_extension(self._connection, "native-load/v2/submit", plan_id, preview)

    def native_load_observe_attempt(self, plan_id, preview):
        return request_extension(self._connection, "native-load/v2/observe", plan_id, preview, True)

    def _property(self, address, indices=(), valid=is_number):
        values = self._connection.request(address, *indices, echo=indices)
        if len(values) != 1 or not valid(values[0]):
            raise _unexpected(address)
        return values[0]

    def _vector(self, address, indices=(), valid=text_value):
        values = self._connection.request(address, *indices, echo=indices)
        if not all(valid(value) for value in values):
            raise _unexpected(address)
        return values

    def _send(self, address, *args):
        self._connection.send(encode(address, args))

    def track_names(self):
        return self._vector("/live/song/get/track_names")

    def scene_names(self):
        return self._vector("/live/song/get/scenes/name")

    def scene_count(self):
        return self._property("/live/song/get/num_scenes", valid=lambda value: type(value) is int and value >= 0)

    def selection(self, resource):
        sizes = {"track": 1, "scene": 1, "clip": 2, "device": 2}
        address = f"/live/view/get/selected_{resource}"
        try:
            values = self._connection.request(address)
        except LiveControlError as error:
            if error.code != "abletonosc_error":
                raise
            return Selection(unavailable=str(error))
        if len(values) != sizes[resource] or any(value is not None and type(value) is not int for value in values):
            raise _unexpected(address)
        return Selection(values if all(value is not None and value >= 0 for value in values) else None)

    def select_session_slot(self, slot):
        self._send("/live/view/set/selected_clip", *slot)

    def edit_structure(self, resource, action, position, kind=None):
        method = f"{action}_{kind}_{resource}" if kind else f"{action}_{resource}"
        self._send(f"/live/song/{method}", -1 if action == "create" else position)

    def song_property(self, field, valid=is_number):
        return self._property(f"/live/song/get/{field}", valid=valid)

    def song_structure(self):
        return self._extension("song/structure")

    def set_song_property(self, field, value):
        self._send(f"/live/song/set/{field}", value)

    def track_property(self, track, field, valid=is_number):
        return self._property(f"/live/track/get/{field}", (track,), valid)

    def set_track_property(self, track, field, value):
        self._send(f"/live/track/set/{field}", track, value)

    def scene_property(self, scene, field, valid=is_number):
        return self._property(f"/live/scene/get/{field}", (scene,), valid)

    def set_scene_property(self, scene, field, value):
        self._send(f"/live/scene/set/{field}", scene, value)

    def clip_property(self, slot, field, valid=is_number):
        return self._property(f"/live/clip/get/{field}", slot, valid)

    def set_clip_property(self, slot, field, value):
        self._send(f"/live/clip/set/{field}", *slot, value)

    def send_level(self, track, send, valid=is_number):
        return self._property("/live/track/get/send", (track, send), valid)

    def set_send_level(self, track, send, value):
        self._send("/live/track/set/send", track, send, value)

    def routing_choices(self, track, field):
        return self._vector(f"/live/track/get/available_{field}s", (track,))

    def device_names(self, track):
        return self._vector("/live/track/get/devices/name", (track,))

    def device_tree(self, track, device):
        try:
            result = self._extension("device/tree", track, device)
        except LiveControlError as error:
            if error.code != "abletonosc_error" or "Unknown OSC address:" not in str(error):
                raise
            raise LiveControlError("extension_unavailable", "Re-stage the LiveControl hook to use device tree.") from error
        if result.get("track_index") != track + 1 or not isinstance(result.get("devices"), list):
            raise _unexpected("device tree")
        return result

    def device_parameters(self, track, device):
        fields = {"name": text_value, "value": is_number, "min": is_number,
                  "max": is_number, "is_quantized": is_flag}
        columns = [self._vector(f"/live/device/get/parameters/{field}", (track, device), valid)
                   for field, valid in fields.items()]
        if len({len(column) for column in columns}) != 1:
            raise LiveControlError("set_changed", "Device parameters changed during inspection.")
        return tuple(dict(zip(fields, values)) for values in zip(*columns))

    def move_audio_effect(self, track, name, device, target, revision):
        return self._extension("device/move-audio-effect", track, name, device, target, revision)

    def parameter_names(self, track, device):
        return self._vector("/live/device/get/parameters/name", (track, device))

    def parameter_value(self, track, device, parameter):
        return self._property("/live/device/get/parameter/value", (track, device, parameter))

    def set_parameter_value(self, track, device, parameter, value):
        self._send("/live/device/set/parameter/value", track, device, parameter, value)

    def arrangement_clips(self, track):
        fields = {"name": text_value, "start_time": is_number, "length": is_number}
        columns = [self._vector(f"/live/track/get/arrangement_clips/{field}", (track,), valid)
                   for field, valid in fields.items()]
        if len({len(column) for column in columns}) != 1:
            raise LiveControlError("set_changed", "The Arrangement changed during inspection.")
        return tuple(ArrangementClip(*values) for values in zip(*columns))

    def _extension(self, operation, *arguments):
        response = request_extension(self._connection, operation, *arguments)
        if not isinstance(response, dict):
            raise _unexpected(operation)
        return response

    def preview_scene_placements(self, sections):
        preview = self._extension("arrangement/preview", sections)
        if preview.get("playback_region_check") is not True:
            raise LiveControlError("extension_rejected", "Update the LiveControl hook for verified playback regions.")
        return preview

    def take_lanes(self, track):
        return self._extension("arrangement/take-lanes", track)

    def place_scenes(self, sections, revision):
        return self._extension("arrangement/place", sections, revision)

    def preview_section(self, start, end, destination):
        return self._extension("arrangement/section-preview", start, end, destination)

    def duplicate_section(self, start, end, destination, revision):
        return self._extension("arrangement/section-duplicate", start, end, destination, revision)

    def preview_move(self, target):
        return self._extension("arrangement/move-preview", target)

    def move_arrangement_clip(self, target, revision):
        return self._extension("arrangement/move-clip", target, revision)

    def preview_trim(self, target):
        return self._extension("arrangement/trim-preview", target)

    def trim_arrangement_clip(self, target, revision):
        return self._extension("arrangement/trim-clip", target, revision)

    def locators(self):
        address = "/live/song/get/cue_points"
        values = self._connection.request(address)
        names, beats = values[::2], values[1::2]
        if len(names) != len(beats) or not all(map(text_value, names)) or not all(map(is_number, beats)):
            raise _unexpected(address)
        return tuple(Locator(name, beat) for name, beat in zip(names, beats))

    def rename_locator(self, index, name):
        self._send("/live/song/cue_point/set/name", index, name)

    def preview_locator(self, action, beat, name):
        return self._extension("arrangement/locator-preview", action, beat, name)

    def edit_locator(self, action, beat, name, revision):
        return self._extension("arrangement/locator-edit", action, beat, name, revision)

    def restore_automation(self):
        self._send("/live/song/re_enable_automation")

    def capture_midi(self):
        self._send("/live/song/capture_midi")

    def preview_session_capture(self, slot):
        return self._extension("capture/preview", *slot)

    def submit_session_capture(self, slot, revision):
        return self._extension("capture/submit", *slot, revision)

    def observe_session_capture(self, revision):
        return self._extension("capture/observe", revision)

    def set_transport_playing(self, playing):
        self._send("/live/song/start_playing" if playing else "/live/song/stop_playing")

    def launch_scene(self, scene):
        self._send("/live/scene/fire", scene)

    def stop_track_clips(self, track):
        self._send("/live/track/stop_all_clips", track)

    def global_launch_grid(self):
        grid = self.song_property("clip_trigger_quantization")
        return "bar" if grid == 4 else "other"

    def clip_launch_grid(self, slot):
        grid = self.clip_property(slot, "launch_quantization")
        return {0: "inherit", 5: "bar"}.get(grid, "other")

    def launch_clip(self, slot):
        self._send("/live/clip/fire", *slot)

    def stop_clip(self, slot):
        self._send("/live/clip/stop", *slot)

    def slot_occupied(self, slot):
        return bool(self._property("/live/clip_slot/get/has_clip", slot, is_flag))

    def track_slot_flags(self, track):
        # This request also gives recovery an independent reply from the single-slot poll.
        address = "/live/song/get/track_data"
        flags = self._connection.request(address, track, track + 1, "clip_slot.has_clip")
        if not all(is_flag(flag) for flag in flags):
            raise _unexpected(address)
        return tuple(map(bool, flags))

    def clip_region(self, slot) -> ClipRegion:
        bounds = {field: self.clip_property(slot, field)
                  for field in ("start_marker", "end_marker", "loop_start", "loop_end")}
        return {**bounds, "looping": bool(self.clip_property(slot, "looping", is_flag))}

    def read_midi(self, slot):
        length = self.clip_property(slot, "length", lambda value: is_number(value) and value > 0)
        # Explicitly include pitch 127 and notes outside the current playback region.
        extent = _note_extent(length)
        address = "/live/clip/get/notes"
        values = self._connection.request(address, *slot, 0, 128, -extent, 2 * extent, echo=slot)
        if len(values) % 5:
            raise _unexpected(address)
        notes = []
        for offset in range(0, len(values), 5):
            pitch, start, duration, velocity, mute = values[offset:offset + 5]
            if (type(pitch) is not int or not 0 <= pitch <= 127
                    or not all(is_number(value) for value in (start, duration, velocity))
                    or not 0 <= velocity <= 127 or not is_flag(mute)):
                raise _unexpected(address)
            notes.append(Note(pitch, start, duration, velocity, bool(mute)))
        return Clip(length, tuple(notes))

    def read_extended_midi(self, slot):
        return extended_midi(self._extension("notes/read", *slot))

    def modify_note_starts(self, slot, original, starts):
        reply = self._extension("notes/shift", *slot, original.revision, list(starts.items()))
        if reply != {"status": "submitted"}:
            raise _unexpected("extended note shift")

    def modify_note_fields(self, slot, original, patches):
        reply = self._extension("notes/patch", *slot, original.revision, list(patches.items()))
        if reply != {"status": "submitted"}:
            raise _unexpected("extended note transform")

    def groove_pool(self):
        return self._extension("groove/pool")

    def preview_groove(self, slot, name):
        return self._extension("groove/preview", *slot, name)

    def assign_groove(self, slot, name, revision):
        return self._extension("groove/assign", *slot, name, revision)

    def preview_midi_split(self, target, beat):
        return self._extension("phrase/split-preview", target, beat)

    def split_session_midi(self, target, beat, revision):
        return self._extension("phrase/split", target, beat, revision)

    def preview_midi_merge(self, target):
        return self._extension("phrase/merge-preview", target)

    def merge_session_midi(self, target, revision):
        return self._extension("phrase/merge", target, revision)

    def read_envelope(self, slot, device, parameter, samples):
        return self._extension("envelope/read", *slot, device, parameter, samples)

    def envelope_point(self, slot, device, parameter, start, end, beat, value, revision):
        return self._extension("envelope/point", (*slot, device, parameter), start, end, beat, value, revision)

    def warp_markers(self, slot):
        return self._extension("warp/read", *slot)

    def edit_warp_marker(self, slot, action, beat, destination, revision):
        return self._extension("warp/edit", *slot, action, beat, destination, revision)

    def normalize_region_beat(self, field, beat):
        try:
            value = float32(beat)
        except OverflowError:
            value = math.inf
        if not math.isfinite(value):
            raise LiveControlError("usage", f"{field} must be a finite OSC beat value.")
        return value

    def normalize_note_onset(self, beat):
        return float32(beat)

    def _prepare(self, address, *args):
        packet = encode(address, args)
        return lambda: self._connection.send(packet)

    def prepare_create_clip(self, slot, length):
        return self._prepare("/live/clip_slot/create_clip", *slot, length)

    def prepare_add_notes(self, slot, notes):
        return self._prepare("/live/clip/add/notes", *slot, *(value for note in notes for value in note))

    def prepare_remove_notes(self, slot, length, selected, untouched):
        # OSC removes a half-open range. Round its width and keep it clear of the next onset.
        first = min(note.start for note in selected)
        last = max(note.start for note in selected)
        following = min((note.start for note in untouched if note.start > last), default=_note_extent(length))
        span = float32((last - first) + (following - last) / 2)
        if not last < first + span <= following:
            raise LiveControlError("selection_range", "OSC cannot represent this onset range precisely.")
        return self._prepare("/live/clip/remove/notes", *slot, 0, 128, first, span)

    def copy_clip(self, source, target):
        self._send("/live/clip_slot/duplicate_clip_to", *source, *target)

    def clear_clip(self, slot):
        self._send("/live/clip_slot/delete_clip", *slot)
