import math
from collections import Counter
import time

from .notes import Clip, Note, close, float32, same_notes
from .osc import LiveControlError, encode


def unexpected(address):
    return LiveControlError("unexpected_reply", f"Unexpected AbletonOSC response to {address}.")


def is_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def is_flag(value):
    return type(value) in (bool, int) and value in (0, 1)


TRACK_FIELDS = {
    "name": str, "color": (0, 0xffffff), "volume": (0.0, 1.0), "panning": (-1.0, 1.0),
    "mute": bool, "solo": bool, "arm": bool, "current_monitoring_state": (0, 2),
}
LAUNCH_FIELDS = {"launch_mode": (0, 3), "launch_quantization": (0, 14), "legato": bool}
AUDIO_FIELDS = {"gain": (0.0, 1.0), "pitch_coarse": (-48, 48), "pitch_fine": (-50, 50),
                "warping": bool}
ROUTING_FIELDS = {
    f"{direction}-{kind}": (f"{direction}_routing_{kind}", f"available_{direction}_routing_{kind}s")
    for direction in ("input", "output") for kind in ("type", "channel")
}


def text_value(value):
    return isinstance(value, str)


def value_validator(spec):
    if spec is str:
        return text_value
    if spec is bool:
        return is_flag
    low, high = spec
    if type(low) is int:
        return lambda value: type(value) is int and low <= value <= high
    return lambda value: is_number(value) and low <= value <= high


class Session:
    def __init__(self, osc):
        self.osc = osc

    def _property(self, address, indices=(), valid=is_number):
        values = self.osc.request(address, *indices, echo=indices)
        if len(values) != 1 or not valid(values[0]):
            raise unexpected(address)
        return values[0]

    def _track_names(self):
        address = "/live/song/get/track_names"
        names = self.osc.request(address)
        if not all(isinstance(name, str) for name in names):
            raise unexpected(address)
        return names

    def _scene_count(self):
        return self._property("/live/song/get/num_scenes", valid=lambda value: type(value) is int and value >= 0)

    def _slot_flags(self, track):
        address = "/live/song/get/track_data"
        flags = self.osc.request(address, track, track + 1, "clip_slot.has_clip")
        if not all(is_flag(flag) for flag in flags):
            raise unexpected(address)
        return flags

    def inspect(self):
        tempo = self._property("/live/song/get/tempo")
        scene_count = self._scene_count()
        scenes = [
            {"scene": index + 1,
             "name": self._property("/live/scene/get/name", (index,), valid=lambda value: isinstance(value, str))}
            for index in range(scene_count)
        ]
        tracks = []
        for track, name in enumerate(self._track_names()):
            midi = self._property("/live/track/get/has_midi_input", (track,), valid=is_flag)
            flags = self._slot_flags(track)
            if len(flags) != scene_count:
                raise LiveControlError("set_changed", "The scene count changed during inspection. Run inspect again.")
            tracks.append({"name": name, "has_midi_input": bool(midi),
                           "slots": [{"scene": index + 1, "has_clip": bool(flag)}
                                     for index, flag in enumerate(flags)]})
        return {"tempo_bpm": tempo, "tracks": tracks, "scenes": scenes}

    def _track_index(self, selector, names=None):
        names = self._track_names() if names is None else names
        if type(selector) is int:
            if not 1 <= selector <= len(names):
                raise LiveControlError("track_not_found", f"Track position {selector} does not exist.")
            return selector - 1
        matches = [index for index, name in enumerate(names) if name == selector]
        if not matches:
            raise LiveControlError("track_not_found", f"No Session track named {selector!r}.")
        if len(matches) > 1:
            raise LiveControlError("ambiguous_track", f"Multiple tracks are named {selector!r}. Use --track-index.")
        return matches[0]

    def _scene_index(self, scene, count=None):
        if scene < 1:
            raise LiveControlError("invalid_scene", "Scene numbers start at 1.")
        if scene > (self._scene_count() if count is None else count):
            raise LiveControlError("invalid_scene", f"Scene {scene} does not exist in the Set.")
        return scene - 1

    def _resolve(self, track_name, scene):
        if scene < 1:
            raise LiveControlError("invalid_scene", "Scene numbers start at 1.")
        return self._track_index(track_name), self._scene_index(scene)

    def _send(self, endpoint, *args):
        self.osc.send(encode(endpoint, args))

    def _vector(self, endpoint, indices=(), valid=text_value):
        values = self.osc.request(endpoint, *indices, echo=indices)
        if not all(valid(value) for value in values):
            raise unexpected(endpoint)
        return values

    def _wait_for_property(self, endpoint, indices, valid, matches):
        deadline = time.monotonic() + min(self.osc.timeout, 1)
        observed = self._property(endpoint, indices, valid)
        while not matches(observed) and time.monotonic() < deadline:
            time.sleep(0.04)
            observed = self._property(endpoint, indices, valid)
        return observed

    def _edit_property(self, base, field, indices, value, valid, dry_run, guard=None):
        if not valid(value):
            raise LiveControlError("usage", f"Invalid value for {field}.", property=field)
        read = f"{base}/get/{field}"
        old = self._property(read, indices, valid)
        result = {"property": field, "before": old, "after": value}
        if dry_run:
            return {"status": "dry_run", **result}
        if guard:
            guard()
        if old == value:
            return {"status": "verified", **result, "observed": old}

        def matches(observed):
            return close(observed, value) if type(value) is float else observed == value

        try:
            self._send(f"{base}/set/{field}", *indices, value)
            observed = self._wait_for_property(read, indices, valid, matches)
        except LiveControlError as error:
            raise LiveControlError("write_unverified", f"Read {field} before retrying.", **result,
                                   cause=error.code) from error
        if not matches(observed):
            raise LiveControlError("verification_failed", f"Live returned a different value for {field}.",
                                   **result, observed=observed)
        return {"status": "verified", **result, "observed": observed}

    def _guard_tracks(self, expected):
        if self._track_names() != expected:
            raise LiveControlError("set_changed", "Track names or positions changed. Resolve the target again.")

    def _scenes(self):
        return self._vector("/live/song/get/scenes/name")

    def _song_values(self, fields):
        return {field: self._property(f"/live/song/get/{field}", valid=valid)
                for field, valid in fields.items()}

    def song_command(self, action, mode=None, enabled=None, dry_run=False):
        if action == "read":
            fields = dict.fromkeys(("tempo", "signature_numerator", "signature_denominator",
                                    "root_note", "groove_amount"), is_number)
            return self._song_values({**fields, "scale_name": text_value})
        if action == "restore-automation":
            self._send("/live/song/re_enable_automation")
            return {"status": "sent", "action": action}
        if action == "capture-midi":
            self._send("/live/song/capture_midi")
            return {"status": "sent", "action": action}
        if action == "selection":
            selection = {}
            unavailable = {}
            for field, size, keys in (
                ("track", 1, ("track_index",)), ("scene", 1, ("scene",)),
                ("clip", 2, ("track_index", "scene")), ("device", 2, ("track_index", "device")),
            ):
                address = f"/live/view/get/selected_{field}"
                try:
                    values = self.osc.request(address)
                except LiveControlError as error:
                    if error.code != "abletonosc_error":
                        raise
                    unavailable[field] = str(error)
                    continue
                if len(values) != size or any(value is not None and type(value) is not int for value in values):
                    raise unexpected(address)
                selection[field] = (dict(zip(keys, (value + 1 for value in values)))
                                    if all(value is not None and value >= 0 for value in values) else None)
            return {"selection": selection, "unavailable": unavailable}
        modes = ("session_record", "record_mode", "arrangement_overdub")
        if mode is None and enabled is None:
            return self._song_values(dict.fromkeys(modes, is_flag))
        if mode is None or enabled is None:
            raise LiveControlError("usage", "Recording edits require --mode and --enabled or --no-enabled.")
        return self._edit_property("/live/song", mode, (), enabled, is_flag, dry_run)

    def transport_command(self, action, scene=None, beat=None, start=None, length=None,
                          enabled=None, dry_run=False):
        fields = {"current_song_time": is_number, "is_playing": is_flag, "loop": is_flag,
                  "loop_start": is_number, "loop_length": is_number}
        if action == "status":
            return {"time_basis": "song_beats", **self._song_values(fields)}
        if action == "launch-scene":
            index = self._scene_index(scene)
            self._send("/live/scene/fire", index)
            return {"status": "sent", "scene": scene}
        if action in ("play", "stop"):
            method = "start_playing" if action == "play" else "stop_playing"
            self._send(f"/live/song/{method}")
            expected = action == "play"
            try:
                observed = self._wait_for_property("/live/song/get/is_playing", (), is_flag,
                                                   lambda value: bool(value) == expected)
            except LiveControlError as error:
                raise LiveControlError("write_unverified", f"Read transport status before retrying {action}.",
                                       cause=error.code) from error
            if bool(observed) != expected:
                raise LiveControlError("write_unverified", f"Live has not confirmed transport {action}.",
                                       is_playing=bool(observed))
            return {"status": "verified", "is_playing": bool(observed)}
        if action == "seek":
            if not is_number(beat) or beat < 0:
                raise LiveControlError("usage", "Choose a finite nonnegative song beat.")
            if self._property("/live/song/get/is_playing", valid=is_flag):
                raise LiveControlError("transport_running", "Stop the transport before seeking to a verified beat.")
            return self._edit_property("/live/song", "current_song_time", (), beat, is_number, dry_run)

        values = {"loop_start": start, "loop_length": length, "loop": enabled}
        changes = {field: value for field, value in values.items() if value is not None}
        if not changes:
            return {"time_basis": "song_beats",
                    **self._song_values({field: fields[field] for field in values})}
        if (start is not None and (not is_number(start) or start < 0)
                or length is not None and (not is_number(length) or length <= 0)):
            raise LiveControlError("usage", "Loop start must be nonnegative and loop length must be positive.")
        completed = []
        for field, value in changes.items():
            try:
                completed.append(self._edit_property("/live/song", field, (), value, fields[field], dry_run))
            except LiveControlError as error:
                raise LiveControlError(error.code, str(error), completed=completed, unresolved=field,
                                       **error.details) from error
        return {"status": "dry_run" if dry_run else "verified", "time_basis": "song_beats",
                "steps": completed}

    def _structure_edit(self, resource, action, names, target, reader, dry_run, kind=None):
        result = {resource: target + 1, "action": action, "before": names}
        if kind:
            result["kind"] = kind
        if dry_run:
            return {"status": "dry_run", **result}
        if reader() != names:
            raise LiveControlError("set_changed", f"The {resource} list changed before the edit.")
        method = f"{action}_{kind}_{resource}" if kind else f"{action}_{resource}"
        source = target - 1 if action == "duplicate" else target
        try:
            self._send(f"/live/song/{method}", -1 if action == "create" else source)
            observed = reader()
        except LiveControlError as error:
            raise LiveControlError("write_unverified", f"Inspect the {resource} list before retrying.",
                                   **result, cause=error.code) from error
        expected = names[:target] + names[target + (action == "delete"):]
        remaining = observed if action == "delete" else observed[:target] + observed[target + 1:]
        expected_count = len(names) + (-1 if action == "delete" else 1)
        if remaining != expected or len(observed) != expected_count:
            raise LiveControlError("write_unverified", f"The {resource} order differs from the preview.",
                                   **result, observed=observed)
        return {"status": "verified", **result, "observed": observed}

    def track_command(self, action, track=None, kind=None, property=None, value=None,
                      send=None, port=None, dry_run=False):
        names = self._track_names()
        if action == "create":
            return self._structure_edit("track", action, names, len(names), self._track_names, dry_run, kind)
        index = self._track_index(track, names)
        result = {"track": names[index], "track_index": index + 1}
        if action in ("duplicate", "delete"):
            return self._structure_edit("track", action, names, index + (action == "duplicate"),
                                        self._track_names, dry_run)
        if action == "stop-clips":
            self._guard_tracks(names)
            self._send("/live/track/stop_all_clips", index)
            return {"status": "sent", **result}
        if action == "read":
            armable = bool(self._property("/live/track/get/can_be_armed", (index,), is_flag))
            values = {field: self._property(f"/live/track/get/{field}", (index,), value_validator(spec))
                      for field, spec in TRACK_FIELDS.items() if field != "arm" or armable}
            return {**result, "can_be_armed": armable, "properties": values,
                    "output_meter_level": self._property("/live/track/get/output_meter_level", (index,))}
        if action == "routing":
            return {**result, "routing": {
                key: {"current": self._property(f"/live/track/get/{field}", (index,), text_value),
                      "choices": self._vector(f"/live/track/get/{choices}", (index,))}
                for key, (field, choices) in ROUTING_FIELDS.items()
            }}
        indices = (index,)
        if action == "send":
            if send < 1:
                raise LiveControlError("usage", "Send numbers start at 1.")
            indices = (index, send - 1)
            result["send"] = send
            if value is None:
                return {**result, "value": self._property("/live/track/get/send", indices)}
            field, valid = "send", value_validator((0.0, 1.0))
        elif action == "route":
            field, choices = ROUTING_FIELDS[port]
            valid_choices = self._vector(f"/live/track/get/{choices}", indices)
            if valid_choices.count(value) != 1:
                raise LiveControlError("invalid_route", "Choose a unique available route.", choices=valid_choices)
            valid = text_value
        else:
            field, valid = property, value_validator(TRACK_FIELDS[property])
        edit = self._edit_property("/live/track", field, indices, value, valid, dry_run,
                                   lambda: self._guard_tracks(names))
        return {**result, **edit}

    def scene_command(self, action, scene=None, property=None, value=None, dry_run=False):
        names = self._scenes()
        if action == "create":
            return self._structure_edit("scene", action, names, len(names), self._scenes, dry_run)
        index = self._scene_index(scene, len(names))
        if action in ("duplicate", "delete"):
            return self._structure_edit("scene", action, names, index + (action == "duplicate"),
                                        self._scenes, dry_run)
        if action == "read":
            properties = {field: self._property(f"/live/scene/get/{field}", (index,), valid)
                          for field, valid in {
                              "color": is_number, "tempo": is_number, "tempo_enabled": is_flag,
                              "time_signature_numerator": is_number, "time_signature_denominator": is_number,
                              "time_signature_enabled": is_flag,
                          }.items()}
            return {"scene": scene, "name": names[index], **properties}

        def guard():
            if self._scenes() != names:
                raise LiveControlError("set_changed", "Scene names or positions changed.")

        valid = text_value if property == "name" else value_validator((0, 0xffffff))
        return {"scene": scene, **self._edit_property("/live/scene", property, (index,),
                                                     value, valid, dry_run, guard)}

    def mix_command(self, action, snapshot=None, dry_run=False):
        names = self._track_names()
        fields = {field: value_validator(TRACK_FIELDS[field]) for field in ("volume", "panning", "mute", "solo")}
        current = []
        for index, name in enumerate(names):
            values = {field: self._property(f"/live/track/get/{field}", (index,), valid)
                      for field, valid in fields.items()}
            current.append({"name": name, **values})
        self._guard_tracks(names)
        if action == "snapshot":
            return {"snapshot": {"version": 1, "tracks": current}}
        if (not isinstance(snapshot, dict) or type(snapshot.get("version")) is not int
                or snapshot["version"] != 1 or not isinstance(snapshot.get("tracks"), list)):
            raise LiveControlError("invalid_snapshot", "Expected the version 1 snapshot object.")
        wanted = snapshot["tracks"]
        for track in wanted:
            if (not isinstance(track, dict) or track.keys() != {"name", *fields}
                    or not text_value(track["name"]) or not all(valid(track[field]) for field, valid in fields.items())):
                raise LiveControlError("invalid_snapshot", "Invalid track entry in mix snapshot.")
        if tuple(track["name"] for track in wanted) != names or len(set(names)) != len(names):
            raise LiveControlError("snapshot_target_mismatch", "Recall and diff require matching unique track names in order.")
        changes = [
            {"track_index": index, "track": source["name"], "property": field,
             "before": source[field], "after": target[field]}
            for index, (source, target) in enumerate(zip(current, wanted), 1)
            for field in fields if source[field] != target[field]
        ]
        if action == "diff" or dry_run:
            return {"status": "dry_run" if dry_run else "compared", "changes": changes}
        completed = []
        for change in changes:
            field = change["property"]
            try:
                self._edit_property("/live/track", field, (change["track_index"] - 1,),
                                    change["after"], fields[field], False, lambda: self._guard_tracks(names))
            except LiveControlError as error:
                raise LiveControlError(error.code, str(error), completed=completed, unresolved=change,
                                       **error.details) from error
            completed.append(change)
        return {"status": "verified", "changes": completed}

    def device_command(self, action, track, device=None, parameter=None, value=None, dry_run=False):
        names = self._track_names()
        index = self._track_index(track, names)
        devices = self._vector("/live/track/get/devices/name", (index,))
        result = {"track": names[index], "track_index": index + 1}
        if action == "list":
            return {**result, "devices": [{"device": pos, "name": name}
                                          for pos, name in enumerate(devices, 1)]}
        if not 1 <= device <= len(devices):
            raise LiveControlError("usage", "Choose an existing one-based device number.")
        indices = (index, device - 1)
        result.update(device=device, device_name=devices[device - 1])
        fields = {"name": text_value, "value": is_number, "min": is_number,
                  "max": is_number, "is_quantized": is_flag}
        columns = [self._vector(f"/live/device/get/parameters/{field}", indices, valid)
                   for field, valid in fields.items()]
        if len({len(column) for column in columns}) != 1:
            raise LiveControlError("set_changed", "Device parameters changed during inspection.")
        parameters = [dict(zip(fields, values)) for values in zip(*columns)]
        if action == "parameters":
            return {**result, "parameters": [{"parameter": pos, **params}
                                             for pos, params in enumerate(parameters, 1)]}
        if not 1 <= parameter <= len(parameters):
            raise LiveControlError("usage", "Choose an existing one-based parameter number.")
        selected = parameters[parameter - 1]
        if not is_number(value) or not selected["min"] <= value <= selected["max"]:
            raise LiveControlError("usage", "Parameter value is outside the available range.", **selected)

        def guard():
            self._guard_tracks(names)
            if (self._vector("/live/track/get/devices/name", (index,)) != devices
                    or self._vector("/live/device/get/parameters/name", indices) != columns[0]):
                raise LiveControlError("set_changed", "The device or parameter list changed.")

        return {**result, "parameter": parameter, "parameter_name": selected["name"],
                **self._edit_property("/live/device", "parameter/value", (*indices, parameter - 1),
                                      value, is_number, dry_run, guard)}

    def arrangement_command(self, action, track=None):
        if action == "locators":
            address = "/live/song/get/cue_points"
            values = self.osc.request(address)
            if len(values) % 2 or not all(map(text_value, values[::2])) or not all(map(is_number, values[1::2])):
                raise unexpected(address)
            return {"time_basis": "song_beats", "locators": [
                {"name": name, "beat": beat} for name, beat in zip(values[::2], values[1::2])
            ]}
        names = self._track_names()
        index = self._track_index(track, names)
        fields = {"name": text_value, "start_time": is_number, "length": is_number}
        columns = [self._vector(f"/live/track/get/arrangement_clips/{field}", (index,), valid)
                   for field, valid in fields.items()]
        if len({len(column) for column in columns}) != 1:
            raise LiveControlError("set_changed", "The Arrangement changed during inspection.")
        self._guard_tracks(names)
        return {"track": names[index], "track_index": index + 1, "time_basis": "song_beats",
                "clips": [{"name": name, "start_beat": start, "length_beats": length}
                          for name, start, length in zip(*columns)]}

    def _occupied(self, slot):
        return bool(self._property("/live/clip_slot/get/has_clip", slot, valid=is_flag))

    def _read_midi(self, slot, location):
        if not self._property("/live/clip/get/is_midi_clip", slot, valid=is_flag):
            raise LiveControlError("audio_clip", f"{location} contains an audio clip.")
        length = self._property("/live/clip/get/length", slot,
                                valid=lambda value: is_number(value) and value > 0)

        # Request pitch 127 explicitly. The upstream default span is only 127 pitches.
        # The wide time range includes notes outside the current loop and start markers.
        extent = max(1_000_000.0, float32(length * 2))
        address = "/live/clip/get/notes"
        values = self.osc.request(address, *slot, 0, 128, -extent, 2 * extent, echo=slot)
        if len(values) % 5:
            raise unexpected(address)
        notes = []
        for offset in range(0, len(values), 5):
            pitch, start, duration, velocity, mute = values[offset:offset + 5]
            if (type(pitch) is not int or not 0 <= pitch <= 127
                    or not all(is_number(value) for value in (start, duration, velocity))
                    or not 0 <= velocity <= 127 or not is_flag(mute)):
                raise unexpected(address)
            notes.append(Note(pitch, start, duration, velocity, bool(mute)))
        return Clip(length, tuple(notes))

    def clip_status(self, track, scene):
        slot = self._resolve(track, scene)
        if not self._occupied(slot):
            raise LiveControlError("empty_slot", f"Track {track!r}, scene {scene} is empty.")
        return {
            "track": track, "scene": scene,
            "is_playing": bool(self._property("/live/clip/get/is_playing", slot, valid=is_flag)),
            "is_triggered": bool(self._property("/live/clip/get/is_triggered", slot, valid=is_flag)),
        }

    def audition(self, track, from_scene, to_scene, bars):
        if bars < 1 or from_scene == to_scene:
            raise LiveControlError("usage", "Choose distinct scenes and at least one bar.")
        source = self._resolve(track, from_scene)
        target = self._resolve(track, to_scene)
        global_grid = self._property("/live/song/get/clip_trigger_quantization")
        for slot in (source, target):
            if not self._occupied(slot):
                raise LiveControlError("empty_slot", f"Track {track!r}, scene {slot[1] + 1} is empty.")
            grid = self._property("/live/clip/get/launch_quantization", slot)
            # One bar is clip enum 5 or song enum 4 when the clip inherits it.
            if grid != 5 and not (grid == 0 and global_grid == 4):
                raise LiveControlError("quantization", "Set both clips to one-bar launch quantization.")
        beats = (4 * self._property("/live/song/get/signature_numerator") /
                 self._property("/live/song/get/signature_denominator"))
        bar_seconds = beats * 60 / self._property("/live/song/get/tempo")
        deadline = time.monotonic() + bar_seconds * (bars + 3) + self.osc.timeout
        self.osc.send(encode("/live/clip/fire", source))
        started = None
        queued = False
        while time.monotonic() < deadline:
            if queued:
                if self._property("/live/clip/get/is_playing", target, valid=is_flag):
                    return {"status": "playing", "track": track, "from_scene": from_scene,
                            "to_scene": to_scene, "bars": bars}
            elif self._property("/live/clip/get/is_playing", source, valid=is_flag):
                now = self._property("/live/song/get/current_song_time")
                if started is None:
                    if not self._property("/live/clip/get/is_triggered", source, valid=is_flag):
                        started = now
                elif now < started or now - started >= (bars - 0.15) * beats:
                    raise LiveControlError("timing", "Transport moved outside the audition window.")
                elif now - started >= (bars - 0.8) * beats:
                    self.osc.send(encode("/live/clip/fire", target))
                    queued = True
            elif started is not None:
                raise LiveControlError("interrupted", "The source clip stopped before the switch.")
            time.sleep(0.03)
        raise LiveControlError("timeout", "Timed out waiting for the audition playback transition.")

    def playback(self, track, scene, action):
        address = {"launch": "/live/clip/fire", "stop": "/live/clip/stop"}[action]
        slot = self._resolve(track, scene)
        if not self._occupied(slot):
            raise LiveControlError("empty_slot", f"Track {track!r}, scene {scene} is empty.")
        self.osc.send(encode(address, slot))
        return {"track": track, "scene": scene, "action": action, "status": "sent"}

    def _clip_slot(self, track, scene):
        slot = self._resolve(track, scene)
        location = f"Track {track!r}, scene {scene}"
        if not self._occupied(slot):
            raise LiveControlError("empty_slot", f"{location} is empty.")
        return slot

    def _session_clip(self, track, scene):
        return self._read_midi(self._clip_slot(track, scene), f"Track {track!r}, scene {scene}")

    def _playback_bounds(self, slot):
        bounds = {key: self._property(f"/live/clip/get/{key}", slot)
                  for key in ("start_marker", "end_marker", "loop_start", "loop_end")}
        bounds["looping"] = bool(self._property("/live/clip/get/looping", slot, valid=is_flag))
        return bounds

    def find_empty(self, track, from_scene):
        names = self._track_names()
        index = self._track_index(track, names)
        count = self._scene_count()
        if not 1 <= from_scene <= count + 1:
            raise LiveControlError("invalid_scene", f"Search must start from scene 1 through {count + 1}.")
        flags = self._slot_flags(index)
        self._guard_tracks(names)
        if len(flags) != count:
            raise LiveControlError("set_changed", "The scene count changed during the search.")
        for scene in range(from_scene, count + 1):
            if not flags[scene - 1]:
                return {"status": "empty", "track": names[index], "track_index": index + 1,
                        "scene": scene, "ref": {"type": "session_slot", "track_index": index + 1,
                                                "track_name": names[index], "scene": scene}}
        raise LiveControlError("no_empty_slot", "No existing empty slot was found.", from_scene=from_scene)

    def diagnose(self, track, scene):
        result = self.read(track, scene)
        notes = result.pop("clip")["notes"]
        region = result["playback_region"]
        start = region["loop_start"] if region["looping"] else region["start_marker"]
        end = region["loop_end"] if region["looping"] else region["end_marker"]
        return {**result, "time_basis": "clip_beats", "note_count": len(notes),
                "last_release_beat": max((n["start"] + n["duration"] for n in notes), default=None),
                "notes_starting_before_region": sum(n["start"] < start for n in notes),
                "notes_starting_at_or_after_region": sum(n["start"] >= end for n in notes),
                "notes_releasing_after_region": sum(n["start"] + n["duration"] > end for n in notes)}

    def select_notes(self, track, scene, pitch, start, end, duration, velocity, muted):
        if pitch is not None and not 0 <= pitch <= 127:
            raise LiveControlError("usage", "Pitch must be between 0 and 127.")
        if any(value is not None and not is_number(value) for value in (start, end, duration, velocity)):
            raise LiveControlError("usage", "Note selection bounds must be finite.")
        if ((start is not None and end is not None and start >= end)
                or (duration is not None and duration < 0)
                or (velocity is not None and not 0 <= velocity <= 127)):
            raise LiveControlError("usage", "Invalid onset, duration, or velocity range.")
        clip = self._session_clip(track, scene)
        notes = [n._asdict() for n in clip.notes
                 if (pitch is None or n.pitch == pitch)
                 and (start is None or n.start >= start)
                 and (end is None or n.start < end)
                 and (duration is None or n.duration >= duration)
                 and (velocity is None or n.velocity >= velocity)
                 and (muted is None or n.mute == muted)]
        return {"track": track, "scene": scene, "time_basis": "clip_beats", "notes": notes}

    def _clip_fingerprint(self, slot):
        midi = bool(self._property("/live/clip/get/is_midi_clip", slot, is_flag))
        if midi:
            clip = self._read_midi(slot, "Session slot")
            content = clip.length_beats, Counter(clip.notes)
        else:
            content = (self._property("/live/clip/get/length", slot),
                       self._property("/live/clip/get/file_path", slot, text_value))
        return midi, self._playback_bounds(slot), content

    def _guard_slot(self, slot, names, scenes, fingerprint):
        self._guard_tracks(names)
        if self._scenes() != scenes or not self._occupied(slot) or self._clip_fingerprint(slot) != fingerprint:
            raise LiveControlError("set_changed", "The scene order or clip changed before the edit.")

    def _clear_slot(self, slot, track, scene):
        try:
            self._send("/live/clip_slot/delete_clip", *slot)
            if self._occupied(slot):
                raise LiveControlError("clip_mismatch", "The slot still contains a clip.")
        except LiveControlError as error:
            raise self._write_error("clear_unverified", "clip clear", slot,
                                    {"track": track, "scene": scene}, error) from error

    def clear(self, track, scene, dry_run):
        names, scenes = self._track_names(), self._scenes()
        slot = (self._track_index(track, names), self._scene_index(scene, len(scenes)))
        if not self._occupied(slot):
            raise LiveControlError("empty_slot", f"Scene {scene} is already empty.")
        result = {"track": track, "scene": scene}
        if dry_run:
            return {"status": "dry_run", **result}
        fingerprint = self._clip_fingerprint(slot)
        self._guard_slot(slot, names, scenes, fingerprint)
        self._clear_slot(slot, track, scene)
        return {"status": "verified", **result}

    def move(self, track, from_scene, to_scene, dry_run):
        return self.duplicate(track, from_scene, to_scene, dry_run, move=True)

    def clip_properties(self, track, scene, action, field, value, dry_run):
        slot = self._clip_slot(track, scene)
        fields = LAUNCH_FIELDS if action == "settings" else AUDIO_FIELDS
        if action != "settings" and self._property("/live/clip/get/is_midi_clip", slot, is_flag):
            raise LiveControlError("midi_clip", "The selected clip is MIDI.")
        result = {"track": track, "scene": scene}
        if field is None and value is None and action != "audio-set":
            properties = {key: self._property(f"/live/clip/get/{key}", slot, value_validator(spec))
                          for key, spec in fields.items()}
            if action == "audio":
                properties.update(
                    file_path=self._property("/live/clip/get/file_path", slot, text_value),
                    sample_length=self._property("/live/clip/get/sample_length", slot),
                    warp_mode=self._property("/live/clip/get/warp_mode", slot),
                )
            return {**result, "properties": properties, "playback_region": self._playback_bounds(slot)}
        if field is None or value is None:
            raise LiveControlError("usage", "Provide --property and --value together.")
        names, scenes = self._track_names(), self._scenes()
        if (self._track_index(track, names), self._scene_index(scene, len(scenes))) != slot:
            raise LiveControlError("set_changed", "The clip location changed during inspection.")
        fingerprint = self._clip_fingerprint(slot) if not dry_run else None
        return {**result, **self._edit_property("/live/clip", field, slot, value, value_validator(fields[field]),
                                              dry_run, lambda: self._guard_slot(slot, names, scenes, fingerprint))}

    def duplicate(self, track, from_scene, to_scene, dry_run, move=False):
        names, scenes = self._track_names(), self._scenes()
        index = self._track_index(track, names)
        source = (index, self._scene_index(from_scene, len(scenes)))
        target = (index, self._scene_index(to_scene, len(scenes)))
        if not self._occupied(source):
            raise LiveControlError("empty_slot", f"Track {track!r}, scene {from_scene} is empty.")
        result = {"track": track, "from_scene": from_scene, "to_scene": to_scene}
        fingerprint = self._clip_fingerprint(source)
        if self._occupied(target):
            raise LiveControlError("occupied_slot", f"Track {track!r}, scene {to_scene} already contains a clip.")
        if dry_run:
            return {"status": "dry_run", **result}
        self._guard_slot(source, names, scenes, fingerprint)
        if self._occupied(target):
            raise LiveControlError("occupied_slot", f"Track {track!r}, scene {to_scene} already contains a clip.")
        try:
            self.osc.send(encode("/live/clip_slot/duplicate_clip_to", (*source, *target)))
            if not self._occupied(target) or self._clip_fingerprint(target) != fingerprint:
                raise LiveControlError("clip_mismatch", "Destination did not match the source clip read-back.")
        except LiveControlError as error:
            raise self._write_error("duplicate_unverified", "clip duplication", target,
                                    {"track": track, "scene": to_scene}, error) from error
        if move:
            try:
                self._guard_slot(source, names, scenes, fingerprint)
                if not self._occupied(target) or self._clip_fingerprint(target) != fingerprint:
                    raise LiveControlError("set_changed", "The destination clip changed before clearing the source.")
                self._clear_slot(source, track, from_scene)
            except LiveControlError as error:
                raise LiveControlError("move_unverified", str(error), **result,
                                       completed=["duplicate"], unresolved="clear_source",
                                       source_state=self._observe_slot(source),
                                       destination_state=self._observe_slot(target), cause=error.code) from error
        return {"status": "verified", **result}

    def diff(self, track, from_scene, to_scene, bars):
        end = None
        if bars is not None:
            if bars < 1:
                raise LiveControlError("usage", "--bars must be positive.")
            end = (4 * self._property("/live/song/get/signature_numerator")
                   / self._property("/live/song/get/signature_denominator")) * bars

        def counts(scene):
            clip = self._session_clip(track, scene)
            return Counter(note for note in clip.notes if end is None or 0 <= note.start < end)

        source, target = counts(from_scene), counts(to_scene)
        return {
            "track": track, "from_scene": from_scene, "to_scene": to_scene, "bars": bars,
            "matching": sum((source & target).values()),
            "added": [n._asdict() for n in sorted((target - source).elements())],
            "removed": [n._asdict() for n in sorted((source - target).elements())],
        }

    def read(self, track, scene):
        slot = self._clip_slot(track, scene)
        clip = self._read_midi(slot, f"Track {track!r}, scene {scene}")
        return {"track": track, "scene": scene, "clip": clip.musical_payload(),
                "playback_region": self._playback_bounds(slot),
                "first_note_beat": min((note.start for note in clip.notes), default=None)}

    def shift(self, track, scene, beats, dry_run, chord=None, from_beat=None, chord_window=None):
        if not math.isfinite(beats):
            raise LiveControlError("usage", "--beats must be finite.")
        names, scenes = self._track_names(), self._scenes()
        slot = self._track_index(track, names), self._scene_index(scene, len(scenes))
        location = f"Track {track!r}, scene {scene}"
        if not self._occupied(slot):
            raise LiveControlError("empty_slot", f"{location} is empty.")
        original = self._read_midi(slot, location)
        bounds = self._playback_bounds(slot)
        selected = original.notes
        if chord_window is not None and (chord is None or not math.isfinite(chord_window) or chord_window < 0):
            raise LiveControlError("usage", "--chord-window requires --chord and a finite nonnegative width.")
        if chord is not None:
            window = 0.25 if chord_window is None else chord_window
            groups = []
            for note in sorted(selected, key=lambda n: n.start):
                if not groups or note.start - groups[-1][0].start > window:
                    groups.append([])
                groups[-1].append(note)
            if not 1 <= chord <= len(groups):
                raise LiveControlError("invalid_chord", f"{location} contains {len(groups)} onset groups.")
            selected = tuple(groups[chord - 1])
        elif from_beat is not None:
            if not math.isfinite(from_beat):
                raise LiveControlError("usage", "--from-beat must be finite.")
            selected = tuple(n for n in selected if n.start >= from_beat)
        starts = [note.start + beats for note in selected]
        if any(not bounds["start_marker"] <= start < bounds["end_marker"] for start in starts):
            raise LiveControlError("shift_outside_region", f"{location} would have note starts outside its playback region.")
        shifted = tuple(note._replace(start=float32(start)) for note, start in zip(selected, starts))
        if any(not bounds["start_marker"] <= note.start < bounds["end_marker"] for note in shifted):
            raise LiveControlError("shift_outside_region", f"{location} would have note starts outside its playback region.")
        result = {"track": track, "scene": scene, "beats": beats, "length_beats": original.length_beats,
                  "note_count": len(shifted), "first_note_beat": min((n.start for n in shifted), default=None)}
        if chord is not None or from_beat is not None:
            result["selected_start_beats"] = sorted({n.start for n in selected})
        if dry_run or shifted == selected:
            return {"status": "dry_run" if dry_run else "unchanged", **result}

        # AbletonOSC exposes removal and insertion, but no note move endpoint.
        extent = max(1_000_000.0, float32(original.length_beats * 2))
        untouched = tuple((Counter(original.notes) - Counter(selected)).elements())
        first = min(n.start for n in selected)
        last = max(n.start for n in selected)
        following = min((n.start for n in untouched if n.start > last), default=extent)
        span = float32((last - first) + (following - last) / 2)
        if not last < first + span <= following:
            raise LiveControlError("selection_range", "OSC cannot represent this onset range precisely.")
        remove = encode("/live/clip/remove/notes", (*slot, 0, 128, first, span))
        add = encode("/live/clip/add/notes", (*slot, *(value for note in shifted for value in note)))
        self._guard_slot(slot, names, scenes, (True, bounds, (original.length_beats, Counter(original.notes))))
        stage = "remove_notes"
        try:
            self.osc.send(remove)
            self._guard_slot(slot, names, scenes, (True, bounds, (original.length_beats, Counter(untouched))))
            stage = "insert_notes"
            self.osc.send(add)
            observed = self._read_midi(slot, location)
            if (observed.length_beats != original.length_beats or self._playback_bounds(slot) != bounds
                    or not same_notes(untouched + shifted, observed.notes)):
                raise LiveControlError("verification_failed", "Read-back did not match the expected notes or bounds.")
        except LiveControlError as error:
            raise LiveControlError("shift_unverified", f"Could not verify the shift at {location}. Inspect it in Live.",
                                   **result, cause=error.code, unresolved=stage,
                                   observed=self._observe_midi(slot, names, scenes)) from error
        return {"status": "verified", **result}

    def playback_region(self, track, scene, changes, dry_run):
        if not changes:
            raise LiveControlError("usage", "Supply at least one playback setting.")
        for key, value in changes.items():
            if key != "looping":
                try:
                    wire_value = float32(value)
                except OverflowError:
                    wire_value = math.inf
                if not math.isfinite(wire_value):
                    raise LiveControlError("usage", f"{key} must be a finite OSC beat value.")
                changes[key] = wire_value
        names, scenes = self._track_names(), self._scenes()
        slot = self._track_index(track, names), self._scene_index(scene, len(scenes))
        location = f"Track {track!r}, scene {scene}"
        if not self._occupied(slot):
            raise LiveControlError("empty_slot", f"{location} is empty.")
        clip = self._read_midi(slot, location)
        current = self._playback_bounds(slot)
        desired = current | changes
        pairs = (("loop_start", "loop_end"), ("start_marker", "end_marker"))
        for start, end in pairs:
            if desired[start] >= desired[end]:
                raise LiveControlError("invalid_region", f"{start} must be before {end}.")
        result = {"track": track, "scene": scene, "before": current, "after": desired}
        if dry_run:
            return {"status": "dry_run", **result}

        order = [] if desired["looping"] else ["looping"]
        for start, end in pairs:
            order.extend((end, start) if desired[end] > current[end] else (start, end))
        if desired["looping"]:
            order.append("looping")
        content = clip.length_beats, Counter(clip.notes)
        self._guard_slot(slot, names, scenes, (True, current, content))
        completed = []
        expected = current.copy()
        try:
            for key in order:
                valid = is_flag if key == "looping" else is_number
                if current[key] != desired[key]:
                    self._edit_property("/live/clip", key, slot, desired[key], valid, False,
                                        lambda: self._guard_slot(slot, names, scenes, (True, expected, content)))
                    expected[key] = desired[key]
                    completed.append(key)
            key = "read_back"
            observed = self._playback_bounds(slot)
            observed_clip = self._read_midi(slot, location)
            notes_match = Counter(observed_clip.notes) == Counter(clip.notes)
        except LiveControlError as error:
            raise LiveControlError("playback_region_unverified", f"Could not verify playback region at {location}.",
                                   **result, completed=completed, unresolved=key, cause=error.code,
                                   observed=self._observe_midi(slot, names, scenes)) from error
        if observed != desired or not notes_match:
            raise LiveControlError("playback_region_unverified",
                                   f"{location} did not match the requested bounds or original notes.",
                                   **result, completed=completed, unresolved="read_back", notes_unchanged=notes_match,
                                   observed={"clip": observed_clip.musical_payload(), "playback_region": observed})
        return {"status": "verified", **result, "note_count": len(clip.notes), "notes_unchanged": True}

    def _observe_midi(self, slot, names, scenes):
        try:
            self._guard_tracks(names)
            if self._scenes() == scenes and self._occupied(slot):
                return {"clip": self._read_midi(slot, "Session slot").musical_payload(),
                        "playback_region": self._playback_bounds(slot)}
        except LiveControlError:
            pass
        return None

    def _observe_slot(self, slot):
        # Use a different endpoint so a late has_clip response cannot answer this probe.
        track, scene_index = slot
        try:
            flags = self._slot_flags(track)
            if scene_index < len(flags):
                return "occupied" if flags[scene_index] else "empty"
        except LiveControlError:
            pass
        return "unknown"

    def create(self, track, scene, clip, dry_run):
        names, scenes = self._track_names(), self._scenes()
        slot = self._track_index(track, names), self._scene_index(scene, len(scenes))
        location = f"Track {track!r}, scene {scene}"
        if not self._property("/live/track/get/has_midi_input", slot[:1], valid=is_flag):
            raise LiveControlError("not_midi_track", f"{location} is on a track that cannot hold MIDI clips.")
        create_packet = encode("/live/clip_slot/create_clip", (*slot, clip.length_beats))
        note_args = tuple(value for note in clip.notes for value in note)
        notes_packet = encode("/live/clip/add/notes", (*slot, *note_args))
        if self._occupied(slot):
            raise LiveControlError("occupied_slot", f"{location} already contains a clip.")

        result = {"track": track, "scene": scene, "length_beats": clip.length_beats,
                  "note_count": len(clip.notes)}
        if dry_run:
            return {"status": "dry_run", **result}

        self._guard_tracks(names)
        if self._scenes() != scenes:
            raise LiveControlError("set_changed", "Scene names or positions changed.")
        if self._occupied(slot):
            raise LiveControlError("occupied_slot", f"{location} already contains a clip.")

        try:
            self.osc.send(create_packet)
            if not self._occupied(slot):
                raise LiveControlError("empty_slot", "The slot still reads empty after creation.")
            stored = self._read_midi(slot, location)
            if not close(stored.length_beats, clip.length_beats) or stored.notes:
                raise LiveControlError("clip_mismatch", "Expected an empty MIDI clip of the requested length.")
        except LiveControlError as error:
            raise self._write_error("creation_unverified", "clip creation", slot, result, error) from error

        if clip.notes:
            try:
                self.osc.send(notes_packet)
                stored = self._read_midi(slot, location)
            except LiveControlError as error:
                raise self._write_error("insertion_unverified", "note insertion", slot, result, error) from error
            if not close(stored.length_beats, clip.length_beats) or not same_notes(clip.notes, stored.notes):
                raise LiveControlError(
                    "verification_failed",
                    f"{location} did not match the requested clip. Inspect the slot in Live before retrying.",
                    track=track, scene=scene, slot_state="occupied", expected_note_count=len(clip.notes),
                    observed_note_count=len(stored.notes), observed_length_beats=stored.length_beats,
                )
        return {"status": "verified", **result, "clip": stored.musical_payload()}

    def _write_error(self, code, operation, slot, target, error):
        state = self._observe_slot(slot)
        track, scene = target["track"], target["scene"]
        return LiveControlError(
            code,
            f"Could not verify {operation} on track {track!r}, scene {scene}. "
            f"Observed slot state is {state}. {error} Inspect the slot in Live before retrying.",
            track=track, scene=scene, slot_state=state, cause=error.code,
        )
