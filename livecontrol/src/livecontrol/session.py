import math
from collections import Counter
from dataclasses import replace
import time

from .backend import Backend, Locator, SlotRef, TrackSelector, is_flag, is_number, text_value
from .errors import LiveControlError
from .notes import Clip, close, native_note_changes, same_notes


TRACK_FIELDS = {
    "name": str, "color": (0, 0xffffff), "volume": (0.0, 1.0), "panning": (-1.0, 1.0),
    "mute": bool, "solo": bool, "arm": bool, "current_monitoring_state": (0, 2),
}
LAUNCH_FIELDS = {"launch_mode": (0, 3), "launch_quantization": (0, 14), "legato": bool}
AUDIO_FIELDS = {"gain": (0.0, 1.0), "pitch_coarse": (-48, 48), "pitch_fine": (-50.0, 50.0),
                "warping": bool}
ROUTING_FIELDS = {
    f"{direction}-{kind}": f"{direction}_routing_{kind}"
    for direction in ("input", "output") for kind in ("type", "channel")
}


def value_validator(spec):
    if spec is str:
        return text_value
    if spec is bool:
        return is_flag
    low, high = spec
    if type(low) is int:
        return lambda value: type(value) is int and low <= value <= high
    return lambda value: is_number(value) and low <= value <= high


def _matches_note_shift(before, after, changes):
    if before.note_id not in changes:
        return before == after
    return (close(after.note.start, changes[before.note_id])
            and replace(before, note=before.note._replace(start=after.note.start)) == after)


def _matches_note_patch(before, after, changes):
    patch = changes.get(before.note_id, {})
    observed = {field: getattr(after.note, field) for field in patch}
    return (all(close(value, observed[field]) for field, value in patch.items())
            and replace(before, note=before.note._replace(**observed)) == after)


def _matches_extended_snapshot(original, observed, match_note):
    return (observed.target == original.target and observed.bounds == original.bounds
            and observed.length_beats == original.length_beats
            and len(observed.notes) == len(original.notes)
            and all(match_note(before, after) for before, after in zip(original.notes, observed.notes)))


def _shift_selection(notes, chord, from_beat, chord_window, location):
    if chord_window is not None and (chord is None or not math.isfinite(chord_window) or chord_window < 0):
        raise LiveControlError("usage", "--chord-window requires --chord and a finite nonnegative width.")
    if chord is not None:
        window = 0.25 if chord_window is None else chord_window
        groups = []
        for note in sorted(notes, key=lambda n: n.start):
            if not groups or note.start - groups[-1][0].start > window:
                groups.append([])
            groups[-1].append(note)
        if not 1 <= chord <= len(groups):
            raise LiveControlError("invalid_chord", f"{location} contains {len(groups)} onset groups.")
        return tuple(groups[chord - 1])
    if from_beat is not None:
        if not math.isfinite(from_beat):
            raise LiveControlError("usage", "--from-beat must be finite.")
        return tuple(note for note in notes if note.start >= from_beat)
    return notes


class Session:
    def __init__(self, backend: Backend):
        self.backend = backend

    def inspect(self):
        tempo = self.backend.song_property("tempo")
        scene_count = self.backend.scene_count()
        scenes = [
            {"scene": index + 1,
             "name": self.backend.scene_property(index, "name", text_value)}
            for index in range(scene_count)
        ]
        tracks = []
        for track, name in enumerate(self.backend.track_names()):
            midi = self.backend.track_property(track, "has_midi_input", is_flag)
            flags = self.backend.track_slot_flags(track)
            if len(flags) != scene_count:
                raise LiveControlError("set_changed", "The scene count changed during inspection. Run inspect again.")
            tracks.append({"name": name, "has_midi_input": bool(midi),
                           "slots": [{"scene": index + 1, "has_clip": bool(flag)}
                                     for index, flag in enumerate(flags)]})
        return {"tempo_bpm": tempo, "tracks": tracks, "scenes": scenes}

    def _track_index(self, selector: TrackSelector, names=None) -> int:
        names = self.backend.track_names() if names is None else names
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
        if scene > (self.backend.scene_count() if count is None else count):
            raise LiveControlError("invalid_scene", f"Scene {scene} does not exist in the Set.")
        return scene - 1

    def _resolve(self, track_name: TrackSelector, scene: int) -> SlotRef:
        if scene < 1:
            raise LiveControlError("invalid_scene", "Scene numbers start at 1.")
        return SlotRef(self._track_index(track_name), self._scene_index(scene))

    def _wait_for_property(self, read, matches):
        deadline = time.monotonic() + min(self.backend.observation_timeout, 1)
        observed = read()
        while not matches(observed) and time.monotonic() < deadline:
            time.sleep(0.04)
            observed = read()
        return observed

    def _edit_property(self, field, value, valid, dry_run, read, write, guard=None):
        if not valid(value):
            raise LiveControlError("usage", f"Invalid value for {field}.", property=field)
        old = read()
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
            write(value)
            observed = self._wait_for_property(read, matches)
        except LiveControlError as error:
            raise LiveControlError("write_unverified", f"Read {field} before retrying.", **result,
                                   cause=error.code) from error
        if not matches(observed):
            raise LiveControlError("verification_failed", f"Live returned a different value for {field}.",
                                   **result, observed=observed)
        return {"status": "verified", **result, "observed": observed}

    def _guard_tracks(self, expected):
        if self.backend.track_names() != expected:
            raise LiveControlError("set_changed", "Track names or positions changed. Resolve the target again.")

    def _song_values(self, fields):
        return {field: self.backend.song_property(field, valid) for field, valid in fields.items()}

    def _edit_song_property(self, field, value, valid, dry_run):
        return self._edit_property(field, value, valid, dry_run,
                                   lambda: self.backend.song_property(field, valid),
                                   lambda updated: self.backend.set_song_property(field, updated))

    def song_command(self, action, mode=None, enabled=None, dry_run=False, track=None, scene=None):
        if action == "structure":
            return self.backend.song_structure()
        if action == "grooves":
            return self.backend.groove_pool()
        if action == "read":
            fields = dict.fromkeys(("tempo", "signature_numerator", "signature_denominator",
                                    "root_note", "groove_amount"), is_number)
            return self._song_values({**fields, "scale_name": text_value})
        if action == "restore-automation":
            self.backend.restore_automation()
            return {"status": "sent", "action": action}
        if action == "capture-midi":
            self.backend.capture_midi()
            return {"status": "sent", "action": action}
        if action == "capture-session":
            return self.capture_session(track, scene, dry_run)
        if action == "selection":
            return self._song_selection()
        modes = ("session_record", "record_mode", "arrangement_overdub")
        if mode is None and enabled is None:
            return self._song_values(dict.fromkeys(modes, is_flag))
        if mode is None or enabled is None:
            raise LiveControlError("usage", "Recording edits require --mode and --enabled or --no-enabled.")
        return self._edit_song_property(mode, enabled, is_flag, dry_run)

    def _song_selection(self):
        selection = {}
        unavailable = {}
        for field, keys in (
            ("track", ("track_index",)), ("scene", ("scene",)),
            ("clip", ("track_index", "scene")), ("device", ("track_index", "device")),
        ):
            selected = self.backend.selection(field)
            if selected.unavailable is not None:
                unavailable[field] = selected.unavailable
            else:
                selection[field] = (dict(zip(keys, (value + 1 for value in selected.positions)))
                                    if selected.positions is not None else None)
        return {"selection": selection, "unavailable": unavailable}

    def capture_session(self, track, scene, dry_run):
        names, scenes = self.backend.track_names(), self.backend.scene_names()
        slot = SlotRef(self._track_index(track, names), self._scene_index(scene, len(scenes)))
        preview = self.backend.preview_session_capture(slot)
        revision = preview.pop("revision", None)
        if (not isinstance(revision, str) or (preview.get("track"), preview.get("track_index"), preview.get("scene"))
                != (names[slot.track], slot.track + 1, scene)):
            raise LiveControlError("unexpected_reply", "The hook did not return the requested Session capture plan.")
        self._guard_tracks(names)
        if self.backend.scene_names() != scenes:
            raise LiveControlError("set_changed", "Scene names or positions changed. Preview the capture again.")
        if dry_run:
            return {"status": "dry_run", **preview}
        return self._capture_with_readback(slot, revision, preview)

    def _capture_with_readback(self, slot, revision, preview):
        try:
            submitted = self.backend.submit_session_capture(slot, revision)
            if submitted != {"status": "submitted"}:
                raise LiveControlError("unexpected_reply", "The hook did not acknowledge Session capture.")
            observed = self._wait_for_property(lambda: self.backend.observe_session_capture(revision),
                                               lambda value: value.get("status") != "pending")
            if observed.get("status") != "verified":
                raise LiveControlError("verification_failed", observed.get("reason", "Live has not reported a captured clip."))
            notes = self.backend.read_extended_midi(slot)
            expected = [[item.note_id, *item.note, item.probability, item.velocity_deviation, item.release_velocity]
                        for item in notes.notes]
            if observed.get("notes") != expected or observed.get("length_beats") != notes.length_beats:
                raise LiveControlError("verification_failed", "The captured MIDI notes changed during read-back.")
        except LiveControlError as error:
            if error.code in ("extension_rejected", "packet_too_large"):
                raise
            raise LiveControlError("capture_unverified", "Read the Session slot before retrying capture.", **preview,
                                   cause=error.code, detail=str(error)) from error
        clip = Clip(notes.length_beats, tuple(item.note for item in notes.notes))
        return {"status": "verified", **preview, "clip_name": observed["clip_name"],
                "note_count": len(notes.notes), "is_playing": observed["is_playing"], "clip": clip.musical_payload()}

    def transport_command(self, action, scene=None, beat=None, start=None, length=None,
                          enabled=None, dry_run=False):
        fields = {"current_song_time": is_number, "is_playing": is_flag, "loop": is_flag,
                  "loop_start": is_number, "loop_length": is_number}
        if action == "status":
            return {"time_basis": "song_beats", **self._song_values(fields)}
        if action == "launch-scene":
            index = self._scene_index(scene)
            self.backend.launch_scene(index)
            return {"status": "sent", "scene": scene}
        if action in ("play", "stop"):
            expected = action == "play"
            self.backend.set_transport_playing(expected)
            try:
                observed = self._wait_for_property(lambda: self.backend.song_property("is_playing", is_flag),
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
            if self.backend.song_property("is_playing", is_flag):
                raise LiveControlError("transport_running", "Stop the transport before seeking to a verified beat.")
            return self._edit_song_property("current_song_time", beat, is_number, dry_run)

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
                completed.append(self._edit_song_property(field, value, fields[field], dry_run))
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
        source = target - 1 if action == "duplicate" else target
        try:
            self.backend.edit_structure(resource, action, source, kind)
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
        names = self.backend.track_names()
        if action == "create":
            return self._structure_edit("track", action, names, len(names), self.backend.track_names, dry_run, kind)
        index = self._track_index(track, names)
        result = {"track": names[index], "track_index": index + 1}
        if action in ("duplicate", "delete"):
            return self._structure_edit("track", action, names, index + (action == "duplicate"),
                                        self.backend.track_names, dry_run)
        if action == "stop-clips":
            self._guard_tracks(names)
            self.backend.stop_track_clips(index)
            return {"status": "sent", **result}
        if action == "read":
            armable = bool(self.backend.track_property(index, "can_be_armed", is_flag))
            values = {field: self.backend.track_property(index, field, value_validator(spec))
                      for field, spec in TRACK_FIELDS.items() if field != "arm" or armable}
            return {**result, "can_be_armed": armable, "properties": values,
                    "output_meter_level": self.backend.track_property(index, "output_meter_level")}
        if action == "routing":
            return {**result, "routing": {
                key: {"current": self.backend.track_property(index, field, text_value),
                      "choices": self.backend.routing_choices(index, field)}
                for key, field in ROUTING_FIELDS.items()
            }}
        guard = lambda: self._guard_tracks(names)
        if action == "send":
            if send < 1:
                raise LiveControlError("usage", "Send numbers start at 1.")
            result["send"] = send
            if value is None:
                return {**result, "value": self.backend.send_level(index, send - 1)}
            valid = value_validator((0.0, 1.0))
            edit = self._edit_property("send", value, valid, dry_run,
                                       lambda: self.backend.send_level(index, send - 1, valid),
                                       lambda updated: self.backend.set_send_level(index, send - 1, updated), guard)
            return {**result, **edit}
        if action == "route":
            field = ROUTING_FIELDS[port]
            valid_choices = self.backend.routing_choices(index, field)
            if valid_choices.count(value) != 1:
                raise LiveControlError("invalid_route", "Choose a unique available route.", choices=valid_choices)
            valid = text_value
        else:
            field, valid = property, value_validator(TRACK_FIELDS[property])
        return {**result, **self._edit_track_property(index, field, value, valid, dry_run, guard)}

    def _edit_track_property(self, index, field, value, valid, dry_run, guard):
        return self._edit_property(field, value, valid, dry_run,
                                   lambda: self.backend.track_property(index, field, valid),
                                   lambda updated: self.backend.set_track_property(index, field, updated), guard)

    def scene_command(self, action, scene=None, property=None, value=None, dry_run=False):
        names = self.backend.scene_names()
        if action == "create":
            return self._structure_edit("scene", action, names, len(names), self.backend.scene_names, dry_run)
        index = self._scene_index(scene, len(names))
        if action in ("duplicate", "delete"):
            return self._structure_edit("scene", action, names, index + (action == "duplicate"),
                                        self.backend.scene_names, dry_run)
        if action == "read":
            properties = {field: self.backend.scene_property(index, field, valid)
                          for field, valid in {
                              "color": is_number, "tempo": is_number, "tempo_enabled": is_flag,
                              "time_signature_numerator": is_number, "time_signature_denominator": is_number,
                              "time_signature_enabled": is_flag,
                          }.items()}
            return {"scene": scene, "name": names[index], **properties}

        def guard():
            if self.backend.scene_names() != names:
                raise LiveControlError("set_changed", "Scene names or positions changed.")

        valid = text_value if property == "name" else value_validator((0, 0xffffff))
        edit = self._edit_property(property, value, valid, dry_run,
                                   lambda: self.backend.scene_property(index, property, valid),
                                   lambda updated: self.backend.set_scene_property(index, property, updated), guard)
        return {"scene": scene, **edit}

    def mix_command(self, action, snapshot=None, dry_run=False):
        names = self.backend.track_names()
        fields = {field: value_validator(TRACK_FIELDS[field]) for field in ("volume", "panning", "mute", "solo")}
        current = []
        for index, name in enumerate(names):
            values = {field: self.backend.track_property(index, field, valid)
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
                self._edit_track_property(change["track_index"] - 1, field, change["after"],
                                          fields[field], False, lambda: self._guard_tracks(names))
            except LiveControlError as error:
                raise LiveControlError(error.code, str(error), completed=completed, unresolved=change,
                                       **error.details) from error
            completed.append(change)
        return {"status": "verified", "changes": completed}

    def device_command(self, action, track, device=None, parameter=None, value=None, dry_run=False,
                       to_position=None, revision=None):
        names = self.backend.track_names()
        index = self._track_index(track, names)
        if action == "tree":
            return self._device_tree(index, names[index], device)
        if action == "move":
            return self._move_audio_effect(index, names[index], device, to_position, revision, dry_run)
        devices = self.backend.device_names(index)
        result = {"track": names[index], "track_index": index + 1}
        if action == "list":
            return {**result, "devices": [{"device": pos, "name": name}
                                          for pos, name in enumerate(devices, 1)]}
        if not 1 <= device <= len(devices):
            raise LiveControlError("usage", "Choose an existing one-based device number.")
        device_index = device - 1
        result.update(device=device, device_name=devices[device_index])
        parameters = self.backend.device_parameters(index, device_index)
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
            if (self.backend.device_names(index) != devices
                    or self.backend.parameter_names(index, device_index) != tuple(p["name"] for p in parameters)):
                raise LiveControlError("set_changed", "The device or parameter list changed.")

        edit = self._edit_property("parameter/value", value, is_number, dry_run,
                                   lambda: self.backend.parameter_value(index, device_index, parameter - 1),
                                   lambda updated: self.backend.set_parameter_value(
                                       index, device_index, parameter - 1, updated), guard)
        return {**result, "parameter": parameter, "parameter_name": selected["name"], **edit}

    def _move_audio_effect(self, index, name, source, target, revision, dry_run):
        if min(source, target) < 1 or bool(revision) == dry_run:
            raise LiveControlError("usage", "Use one-based device positions with --dry-run or the reviewed --revision.")
        try:
            observed = self.backend.move_audio_effect(index, name, source - 1, target - 1, revision)
        except LiveControlError as error:
            if dry_run or error.code == "extension_rejected":
                raise
            raise LiveControlError("write_unverified", "Inspect the device order before retrying.", cause=error.code) from error
        if observed.get("status") != ("preview" if dry_run else "verified"):
            raise LiveControlError("write_unverified", "Inspect the device order before retrying.", observed=observed)
        return observed

    def _device_tree(self, index, name, device):
        if device is not None and device < 1:
            raise LiveControlError("usage", "Choose an existing one-based device number.")
        observed = self.backend.device_tree(index, None if device is None else device - 1)
        if observed.get("track") != name:
            raise LiveControlError("set_changed", "The selected track changed during device inspection.")
        return observed

    def arrangement_command(self, action, track=None, *, beat=None, from_name=None, name=None, dry_run=False,
                            sections=None, section=None, destination=None):
        if action == "locators":
            return {"time_basis": "song_beats", "locators": [
                locator._asdict() for locator in self.backend.locators()
            ]}
        if action == "rename-locator":
            return self._rename_locator(beat, from_name, name, dry_run)
        if action in ("add-locator", "delete-locator"):
            return self._edit_locator(action.split("-")[0], beat, name, dry_run)
        if action == "place-scenes":
            return self._place_scenes(sections, dry_run)
        if action == "duplicate-section":
            return self._duplicate_section(*section, destination, dry_run)
        names = self.backend.track_names()
        index = self._track_index(track, names)
        if action in ("move-clip", "trim-clip"):
            return self._edit_arrangement_clip(action, index, names, section, destination, dry_run)
        if action == "take-lanes":
            lanes = self.backend.take_lanes(index)
            self._guard_tracks(names)
            if lanes.get("track") != names[index] or lanes.get("track_index") != index + 1:
                raise LiveControlError("set_changed", "The take-lane response addressed a different track.")
            return {"time_basis": "song_beats", **lanes}
        clips = self.backend.arrangement_clips(index)
        self._guard_tracks(names)
        return {"track": names[index], "track_index": index + 1, "time_basis": "song_beats",
                "clips": [clip._asdict() for clip in clips]}

    def _place_scenes(self, requested, dry_run):
        scenes = self.backend.scene_names()
        try:
            sections = tuple((self._scene_index(int(scene), len(scenes)), float(beat)) for scene, beat in requested)
        except (TypeError, ValueError) as error:
            raise LiveControlError("usage", "Supply a scene number and song beat for each --section.") from error
        if not sections or any(not is_number(beat) or beat < 0 for _, beat in sections):
            raise LiveControlError("usage", "Choose at least one scene and finite, nonnegative song beats.")
        preview = self.backend.preview_scene_placements(sections)
        revision = preview.get("revision")
        if not isinstance(revision, str) or not isinstance(preview.get("placements"), list):
            raise LiveControlError("unexpected_reply", "The hook did not return a placement plan.")
        result = {"time_basis": "song_beats", "placements": preview["placements"], "skipped": preview.get("skipped", [])}
        if dry_run:
            return {"status": "dry_run", **result}
        if self.backend.scene_names() != scenes:
            raise LiveControlError("set_changed", "Scene names or positions changed. Preview again.")
        return self._apply_arrangement_copy(lambda: self.backend.place_scenes(sections, revision), result)

    def _duplicate_section(self, start, end, destination, dry_run):
        if not all(map(is_number, (start, end, destination))) or not 0 <= start < end or destination < 0:
            raise LiveControlError("usage", "Choose finite, nonnegative song beats and a source end after the start.")
        preview = self.backend.preview_section(start, end, destination)
        revision = preview.get("revision")
        placements = preview.get("placements")
        if (not isinstance(revision, str) or not isinstance(placements, list) or not placements
                or preview.get("source") != [start, end] or preview.get("destination") != [destination, destination + (end - start)]):
            raise LiveControlError("unexpected_reply", "The hook did not return the requested section duplication plan.")
        result = {"time_basis": "song_beats", "source": preview["source"], "destination": preview["destination"],
                  "placements": placements}
        if dry_run:
            return {"status": "dry_run", **result}
        return self._apply_arrangement_copy(
            lambda: self.backend.duplicate_section(start, end, destination, revision), result)

    def _edit_arrangement_clip(self, action, index, names, section, destination, dry_run):
        start, end = section
        if not all(map(is_number, (start, end, destination))) or not 0 <= start < end or destination < 0:
            raise LiveControlError("usage", "Choose finite, nonnegative song beats and a source end after the start.")
        target = (index, names[index], start, end, destination)
        if action == "move-clip":
            preview = self.backend.preview_move(target)
            apply = self.backend.move_arrangement_clip
            new_start, new_end = destination, destination + (end - start)
        else:
            preview = self.backend.preview_trim(target)
            apply = self.backend.trim_arrangement_clip
            new_start, new_end = start, destination
        revision = preview.get("revision")
        placements = preview.get("placements")
        expected = {"track_index": index + 1, "track": names[index], "source_start_beat": start,
                    "source_end_beat": end, "start_beat": new_start, "end_beat": new_end}
        if (not isinstance(revision, str) or not isinstance(placements, list) or len(placements) != 1
                or not isinstance(placements[0], dict) or any(placements[0].get(key) != value for key, value in expected.items())):
            raise LiveControlError("unexpected_reply", "The hook did not return the requested Arrangement clip edit plan.")
        self._guard_tracks(names)
        result = {"time_basis": "song_beats", "placements": placements}
        if dry_run:
            return {"status": "dry_run", **result}
        return self._apply_arrangement_copy(lambda: apply(target, revision), result)

    def _apply_arrangement_copy(self, submit, result):
        try:
            applied = submit()
        except LiveControlError as error:
            if error.code in ("extension_rejected", "packet_too_large"):
                raise
            raise LiveControlError("placement_unverified", "Read the Arrangement before retrying.",
                                   **result, cause=error.code) from error
        if applied.get("status") != "verified" or applied.get("completed") != result["placements"]:
            partial = {key: applied[key] for key in ("phase",) if key in applied}
            raise LiveControlError("placement_unverified", "Read the Arrangement before retrying.", **result,
                                   completed=applied.get("completed"), unresolved=applied.get("unresolved"),
                                   detail=applied.get("message"), **partial)
        return {"status": "verified", **result}

    def envelope_command(self, action, track, scene, volume=False, device=None, parameter=None,
                         samples=None, start=None, end=None, beat=None, value=None, dry_run=False):
        if not (volume and device is None and parameter is None
                or not volume and device is not None and parameter is not None and device > 0 and parameter > 0):
            raise LiveControlError("usage", "Choose --volume or supply one-based --device and --parameter positions.")
        slot = self._clip_slot(track, scene)
        device_index, parameter_index = (None, None) if volume else (device - 1, parameter - 1)
        if action == "read":
            if not all(map(is_number, samples or ())):
                raise LiveControlError("usage", "Sample beats must be finite.")
            observed = self.backend.read_envelope(slot, device_index, parameter_index, tuple(samples or ()))
            return {"time_basis": "clip_beats", **{key: item for key, item in observed.items()
                                                   if key not in ("revision", "target")}}
        if not all(map(is_number, (start, end, beat, value))) or not start < beat < end:
            raise LiveControlError("usage", "Supply a finite value and a beat strictly inside the finite edit range.")
        return self._set_envelope_point(slot, device_index, parameter_index, start, end, beat, value, dry_run)

    def warp_command(self, action, track, scene, beat=None, destination=None, dry_run=False):
        slot = self._clip_slot(track, scene)
        location = {"track": track, "scene": scene, "time_basis": "clip_beats"}
        if action == "read":
            data = self.backend.warp_markers(slot)
            markers = data.get("markers")
            if not isinstance(markers, list) or not all(
                    isinstance(marker, list) and len(marker) == 2 and all(map(is_number, marker))
                    for marker in markers):
                raise LiveControlError("unexpected_reply", "The hook returned invalid warp marker positions.")
            return {**location, "file_path": data["file_path"], "playback_region": data["playback_region"],
                    "markers": [{"beat": marker[0], "sample_seconds": marker[1], "hidden": index == len(markers) - 1}
                                for index, marker in enumerate(markers)]}
        if not is_number(beat if action == "delete" else destination) or (beat is not None and not is_number(beat)):
            raise LiveControlError("usage", "Warp marker beats and sample seconds must be finite.")
        args = (slot, action, beat, destination)
        preview = self.backend.edit_warp_marker(*args, None)
        revision = preview.pop("revision", None)
        if not isinstance(revision, str):
            raise LiveControlError("unexpected_reply", "The hook did not return a warp marker plan.")
        result = {**location, **preview}
        if dry_run:
            return {"status": "dry_run", **result}
        try:
            applied = self.backend.edit_warp_marker(*args, revision)
        except LiveControlError as error:
            if error.code in ("extension_rejected", "packet_too_large"):
                raise
            raise LiveControlError("warp_unverified", "Read the warp markers before retrying.",
                                   **result, cause=error.code, detail=str(error)) from error
        valid_marker = ("marker" in applied and applied["marker"] is None
                        if action == "delete" else isinstance(applied.get("marker"), dict))
        if applied.get("status") != "verified" or not valid_marker:
            raise LiveControlError("warp_unverified", "Live reported a different marker list or playback region.",
                                   **result, observed=applied.get("markers"))
        return {"status": "verified", **result, "marker": applied["marker"]}

    def _set_envelope_point(self, slot, device, parameter, start, end, beat, value, dry_run):
        arguments = (slot, device, parameter, start, end, beat, value)
        preview = self.backend.envelope_point(*arguments, None)
        revision = preview.pop("revision", None)
        if not isinstance(revision, str):
            raise LiveControlError("unexpected_reply", "The hook did not return an envelope plan.")
        result = {"time_basis": "clip_beats", **preview}
        if dry_run:
            return {"status": "dry_run", **result}
        try:
            applied = self.backend.envelope_point(*arguments, revision)
        except LiveControlError as error:
            if error.code in ("extension_rejected", "packet_too_large"):
                raise
            raise LiveControlError("envelope_unverified", "Read the envelope before retrying.",
                                   **result, cause=error.code, detail=str(error)) from error
        if applied.get("status") != "verified" or not isinstance(applied.get("point"), dict):
            raise LiveControlError("envelope_unverified", "Read-back differs from the point or surrounding envelope.",
                                   **result, observed=applied.get("points"), unresolved=applied.get("unresolved"))
        return {"status": "verified", **result, "point": applied["point"]}

    def _rename_locator(self, beat, from_name, name, dry_run):
        if not is_number(beat) or not isinstance(name, str) or not name.strip() or "\x00" in name:
            raise LiveControlError("usage", "Supply a finite song beat and a nonempty locator name.")
        tracks = self.backend.track_names()
        locators = self.backend.locators()
        matches = [index for index, locator in enumerate(locators) if locator.beat == beat]
        if len(matches) != 1 or locators[matches[0]].name != from_name:
            raise LiveControlError("locator_target_mismatch",
                                   "The beat and current name must identify one locator. Read arrangement locators.")
        index = matches[0]
        result = {"time_basis": "song_beats", "beat": beat, "before": from_name, "after": name}
        if dry_run:
            return {"status": "dry_run", **result}
        self._guard_tracks(tracks)
        if self.backend.locators() != locators:
            raise LiveControlError("set_changed", "The locator list changed. Resolve the target again.")
        expected = locators[:index] + (Locator(name, beat),) + locators[index + 1:]
        if locators != expected:
            try:
                self.backend.rename_locator(index, name)
                observed = self._wait_for_property(self.backend.locators, lambda value: value == expected)
            except LiveControlError as error:
                raise LiveControlError("write_unverified", "Read arrangement locators before retrying.",
                                       **result, cause=error.code) from error
            if observed != expected:
                raise LiveControlError("verification_failed", "The locator list differs from the expected rename.",
                                       **result, observed=[locator._asdict() for locator in observed])
        return {"status": "verified", **result}

    def _edit_locator(self, action, beat, name, dry_run):
        if not is_number(beat) or beat < 0 or not isinstance(name, str) or not name.strip() or "\x00" in name:
            raise LiveControlError("usage", "Supply a finite, nonnegative song beat and a nonempty locator name.")
        expected = {"beat": beat, "before": name if action == "delete" else None,
                    "after": name if action == "add" else None}
        preview = self.backend.preview_locator(action, beat, name)
        revision = preview.get("revision")
        if not isinstance(revision, str) or any(key not in preview or preview[key] != value
                                                for key, value in expected.items()):
            raise LiveControlError("unexpected_reply", "The hook did not return the requested locator plan.")
        result = {"time_basis": "song_beats", **expected}
        if dry_run:
            return {"status": "dry_run", **result}
        try:
            applied = self.backend.edit_locator(action, beat, name, revision)
        except LiveControlError as error:
            if error.code in ("extension_rejected", "packet_too_large"):
                raise
            raise LiveControlError("write_unverified", "Read the locators and transport position before retrying.",
                                   **result, cause=error.code) from error
        if applied != {"status": "verified", **expected}:
            raise LiveControlError("write_unverified", "Read the locators and transport position before retrying.",
                                   **result, detail=applied.get("message"))
        return {"status": "verified", **result}

    def _read_midi(self, slot, location):
        if not self.backend.clip_property(slot, "is_midi_clip", is_flag):
            raise LiveControlError("audio_clip", f"{location} contains an audio clip.")
        return self.backend.read_midi(slot)

    def clip_status(self, track, scene):
        slot = self._resolve(track, scene)
        if not self.backend.slot_occupied(slot):
            raise LiveControlError("empty_slot", f"Track {track!r}, scene {scene} is empty.")
        return {
            "track": track, "scene": scene,
            "is_playing": bool(self.backend.clip_property(slot, "is_playing", is_flag)),
            "is_triggered": bool(self.backend.clip_property(slot, "is_triggered", is_flag)),
        }

    def audition(self, track, from_scene, to_scene, bars):
        if bars < 1 or from_scene == to_scene:
            raise LiveControlError("usage", "Choose distinct scenes and at least one bar.")
        source = self._resolve(track, from_scene)
        target = self._resolve(track, to_scene)
        global_grid = self.backend.global_launch_grid()
        for slot in (source, target):
            if not self.backend.slot_occupied(slot):
                raise LiveControlError("empty_slot", f"Track {track!r}, scene {slot.scene + 1} is empty.")
            grid = self.backend.clip_launch_grid(slot)
            if grid == "inherit":
                grid = global_grid
            if grid != "bar":
                raise LiveControlError("quantization", "Set both clips to one-bar launch quantization.")
        beats = self._beats_per_bar()
        bar_seconds = beats * 60 / self.backend.song_property("tempo")
        deadline = time.monotonic() + bar_seconds * (bars + 3) + self.backend.observation_timeout
        self.backend.launch_clip(source)
        started = None
        queued = False
        while time.monotonic() < deadline:
            if queued:
                if self.backend.clip_property(target, "is_playing", is_flag):
                    return {"status": "playing", "track": track, "from_scene": from_scene,
                            "to_scene": to_scene, "bars": bars}
            elif self.backend.clip_property(source, "is_playing", is_flag):
                now = self.backend.song_property("current_song_time")
                if started is None:
                    if not self.backend.clip_property(source, "is_triggered", is_flag):
                        started = now
                elif now < started or now - started >= (bars - 0.15) * beats:
                    raise LiveControlError("timing", "Transport moved outside the audition window.")
                elif now - started >= (bars - 0.8) * beats:
                    self.backend.launch_clip(target)
                    queued = True
            elif started is not None:
                raise LiveControlError("interrupted", "The source clip stopped before the switch.")
            time.sleep(0.03)
        raise LiveControlError("timeout", "Timed out waiting for the audition playback transition.")

    def playback(self, track, scene, action):
        dispatch = {"launch": self.backend.launch_clip, "stop": self.backend.stop_clip}[action]
        slot = self._resolve(track, scene)
        if not self.backend.slot_occupied(slot):
            raise LiveControlError("empty_slot", f"Track {track!r}, scene {scene} is empty.")
        dispatch(slot)
        return {"track": track, "scene": scene, "action": action, "status": "sent"}

    def _clip_slot(self, track, scene):
        slot = self._resolve(track, scene)
        location = f"Track {track!r}, scene {scene}"
        if not self.backend.slot_occupied(slot):
            raise LiveControlError("empty_slot", f"{location} is empty.")
        return slot

    def _session_clip(self, track, scene):
        return self._read_midi(self._clip_slot(track, scene), f"Track {track!r}, scene {scene}")

    def bounce_clip(self, track, scene):
        slot = self._clip_slot(track, scene)
        midi = bool(self.backend.clip_property(slot, "is_midi_clip", is_flag))
        result = {
            "kind": "midi" if midi else "audio",
            "name": self.backend.clip_property(slot, "name", text_value),
            "muted": bool(self.backend.clip_property(slot, "muted", is_flag)),
            "playback_region": self.backend.clip_region(slot),
        }
        if midi:
            clip = self.backend.read_midi(slot)
            return result | {"notes": [note._asdict() for note in clip.notes]}
        return result | {
            "file_path": self.backend.clip_property(slot, "file_path", text_value),
            "sample_length": self.backend.clip_property(slot, "sample_length"),
            "warping": bool(self.backend.clip_property(slot, "warping", is_flag)),
        }

    def select_session_slot(self, track, scene):
        slot = self._clip_slot(track, scene)
        self.backend.select_session_slot(slot)
        expected = {"track_index": slot.track + 1, "scene": scene}
        observed = self._wait_for_property(
            lambda: self._song_selection()["selection"].get("clip"), lambda value: value == expected)
        if observed != expected:
            raise LiveControlError("selection_unverified", "Live did not select the requested Session clip.")

    def find_empty(self, track, from_scene):
        names = self.backend.track_names()
        index = self._track_index(track, names)
        count = self.backend.scene_count()
        if not 1 <= from_scene <= count + 1:
            raise LiveControlError("invalid_scene", f"Search must start from scene 1 through {count + 1}.")
        flags = self.backend.track_slot_flags(index)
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
        midi = bool(self.backend.clip_property(slot, "is_midi_clip", is_flag))
        if midi:
            clip = self._read_midi(slot, "Session slot")
            content = clip.length_beats, Counter(clip.notes)
        else:
            content = (self.backend.clip_property(slot, "length"),
                       self.backend.clip_property(slot, "file_path", text_value))
        return midi, self.backend.clip_region(slot), content

    def _guard_slot(self, slot, names, scenes, *fingerprints):
        self._guard_tracks(names)
        if (self.backend.scene_names() != scenes or not self.backend.slot_occupied(slot)
                or self._clip_fingerprint(slot) not in fingerprints):
            raise LiveControlError("set_changed", "The scene order or clip changed before the edit.")

    def _clear_slot(self, slot, track, scene):
        try:
            self.backend.clear_clip(slot)
            if self.backend.slot_occupied(slot):
                raise LiveControlError("clip_mismatch", "The slot still contains a clip.")
        except LiveControlError as error:
            raise self._write_error("clear_unverified", "clip clear", slot,
                                    {"track": track, "scene": scene}, error) from error

    def clear(self, track, scene, dry_run):
        names, scenes = self.backend.track_names(), self.backend.scene_names()
        slot = SlotRef(self._track_index(track, names), self._scene_index(scene, len(scenes)))
        if not self.backend.slot_occupied(slot):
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
        if action != "settings" and self.backend.clip_property(slot, "is_midi_clip", is_flag):
            raise LiveControlError("midi_clip", "The selected clip is MIDI.")
        result = {"track": track, "scene": scene}
        if field is None and value is None and action != "audio-set":
            properties = {key: self.backend.clip_property(slot, key, value_validator(spec))
                          for key, spec in fields.items()}
            if action == "audio":
                properties.update(
                    file_path=self.backend.clip_property(slot, "file_path", text_value),
                    sample_length=self.backend.clip_property(slot, "sample_length"),
                    warp_mode=self.backend.clip_property(slot, "warp_mode"),
                )
            return {**result, "properties": properties, "playback_region": self.backend.clip_region(slot)}
        if field is None or value is None:
            raise LiveControlError("usage", "Provide --property and --value together.")
        names, scenes = self.backend.track_names(), self.backend.scene_names()
        if SlotRef(self._track_index(track, names), self._scene_index(scene, len(scenes))) != slot:
            raise LiveControlError("set_changed", "The clip location changed during inspection.")
        fingerprint = self._clip_fingerprint(slot) if not dry_run else None
        valid = value_validator(fields[field])
        edit = self._edit_clip_property(slot, field, value, valid, dry_run,
                                        lambda: self._guard_slot(slot, names, scenes, fingerprint))
        return {**result, **edit}

    def _edit_clip_property(self, slot, field, value, valid, dry_run, guard):
        return self._edit_property(field, value, valid, dry_run,
                                   lambda: self.backend.clip_property(slot, field, valid),
                                   lambda updated: self.backend.set_clip_property(slot, field, updated), guard)

    def duplicate(self, track, from_scene, to_scene, dry_run, move=False):
        names, scenes = self.backend.track_names(), self.backend.scene_names()
        index = self._track_index(track, names)
        source = SlotRef(index, self._scene_index(from_scene, len(scenes)))
        target = SlotRef(index, self._scene_index(to_scene, len(scenes)))
        if not self.backend.slot_occupied(source):
            raise LiveControlError("empty_slot", f"Track {track!r}, scene {from_scene} is empty.")
        result = {"track": track, "from_scene": from_scene, "to_scene": to_scene}
        fingerprint = self._clip_fingerprint(source)
        if self.backend.slot_occupied(target):
            raise LiveControlError("occupied_slot", f"Track {track!r}, scene {to_scene} already contains a clip.")
        if dry_run:
            return {"status": "dry_run", **result}
        self._guard_slot(source, names, scenes, fingerprint)
        if self.backend.slot_occupied(target):
            raise LiveControlError("occupied_slot", f"Track {track!r}, scene {to_scene} already contains a clip.")
        try:
            self.backend.copy_clip(source, target)
            if not self.backend.slot_occupied(target) or self._clip_fingerprint(target) != fingerprint:
                raise LiveControlError("clip_mismatch", "Destination did not match the source clip read-back.")
        except LiveControlError as error:
            raise self._write_error("duplicate_unverified", "clip duplication", target,
                                    {"track": track, "scene": to_scene}, error) from error
        if move:
            try:
                self._guard_slot(source, names, scenes, fingerprint)
                if not self.backend.slot_occupied(target) or self._clip_fingerprint(target) != fingerprint:
                    raise LiveControlError("set_changed", "The destination clip changed before clearing the source.")
                self._clear_slot(source, track, from_scene)
            except LiveControlError as error:
                raise LiveControlError("move_unverified", str(error), **result,
                                       completed=["duplicate"], unresolved="clear_source",
                                       source_state=self._observe_slot(source),
                                       destination_state=self._observe_slot(target), cause=error.code) from error
        return {"status": "verified", **result}

    def _beats_per_bar(self):
        return (4 * self.backend.song_property("signature_numerator") /
                self.backend.song_property("signature_denominator"))

    def diff(self, track, from_scene, to_scene, bars):
        end = None
        if bars is not None:
            if bars < 1:
                raise LiveControlError("usage", "--bars must be positive.")
            end = self._beats_per_bar() * bars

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

    def read(self, track, scene, extended=False):
        slot = self._clip_slot(track, scene)
        extra = {}
        if extended:
            snapshot = self.backend.read_extended_midi(slot)
            clip = Clip(snapshot.length_beats, tuple(entry.note for entry in snapshot.notes))
            bounds = snapshot.bounds
            extra["extended_notes"] = [
                {"note_id": entry.note_id, **entry.note._asdict(), "probability": entry.probability,
                 "velocity_deviation": entry.velocity_deviation, "release_velocity": entry.release_velocity}
                for entry in snapshot.notes
            ]
        else:
            clip = self._read_midi(slot, f"Track {track!r}, scene {scene}")
            bounds = self.backend.clip_region(slot)
        return {"track": track, "scene": scene, "clip": clip.musical_payload(), **extra,
                "playback_region": bounds,
                "first_note_beat": min((note.start for note in clip.notes), default=None)}

    def shift(self, track, scene, beats, dry_run, chord=None, from_beat=None, chord_window=None, in_place=False):
        if not math.isfinite(beats):
            raise LiveControlError("usage", "--beats must be finite.")
        names, scenes = self.backend.track_names(), self.backend.scene_names()
        slot = SlotRef(self._track_index(track, names), self._scene_index(scene, len(scenes)))
        location = f"Track {track!r}, scene {scene}"
        if not self.backend.slot_occupied(slot):
            raise LiveControlError("empty_slot", f"{location} is empty.")
        extended = self.backend.read_extended_midi(slot) if in_place else None
        if extended is None:
            original = self._read_midi(slot, location)
            bounds = self.backend.clip_region(slot)
        else:
            original = Clip(extended.length_beats, tuple(entry.note for entry in extended.notes))
            bounds = extended.bounds
        selected = _shift_selection(original.notes, chord, from_beat, chord_window, location)
        starts = [note.start + beats for note in selected]
        if any(not bounds["start_marker"] <= start < bounds["end_marker"] for start in starts):
            raise LiveControlError("shift_outside_region", f"{location} would have note starts outside its playback region.")
        shifted = tuple(note._replace(start=start if in_place else self.backend.normalize_note_onset(start))
                        for note, start in zip(selected, starts))
        if any(not bounds["start_marker"] <= note.start < bounds["end_marker"] for note in shifted):
            raise LiveControlError("shift_outside_region", f"{location} would have note starts outside its playback region.")
        result = {"track": track, "scene": scene, "beats": beats, "length_beats": original.length_beats,
                  "note_count": len(shifted), "first_note_beat": min((n.start for n in shifted), default=None)}
        if chord is not None or from_beat is not None:
            result["selected_start_beats"] = sorted({n.start for n in selected})
        if extended is not None:
            planned = {before: after.start for before, after in zip(selected, shifted)}
            changes = {entry.note_id: planned[entry.note] for entry in extended.notes
                       if entry.note in planned and planned[entry.note] != entry.note.start}
            result.update(edit_mode="in_place", note_ids=list(changes))
        if dry_run or shifted == selected:
            return {"status": "dry_run" if dry_run else "unchanged", **result}
        if extended is not None:
            self._guard_tracks(names)
            if self.backend.scene_names() != scenes:
                raise LiveControlError("set_changed", "Scene names or positions changed. Resolve the target again.")
            return self._shift_in_place(slot, extended, changes, result)

        return self._shift_rebuilt(slot, names, scenes, bounds, original, selected, shifted, result, location)

    def _shift_rebuilt(self, slot, names, scenes, bounds, original, selected, shifted, result, location):
        untouched = tuple((Counter(original.notes) - Counter(selected)).elements())
        remove = self.backend.prepare_remove_notes(slot, original.length_beats, selected, untouched)
        add = self.backend.prepare_add_notes(slot, shifted)
        self._guard_slot(slot, names, scenes, (True, bounds, (original.length_beats, Counter(original.notes))))
        stage = "remove_notes"
        try:
            remove()
            self._guard_slot(slot, names, scenes, (True, bounds, (original.length_beats, Counter(untouched))))
            stage = "insert_notes"
            add()
            observed = self._read_midi(slot, location)
            if (observed.length_beats != original.length_beats or self.backend.clip_region(slot) != bounds
                    or not same_notes(untouched + shifted, observed.notes)):
                raise LiveControlError("verification_failed", "Read-back did not match the expected notes or bounds.")
        except LiveControlError as error:
            raise LiveControlError("shift_unverified", f"Could not verify the shift at {location}. Inspect it in Live.",
                                   **result, cause=error.code, unresolved=stage,
                                   observed=self._observe_midi(slot, names, scenes)) from error
        return {"status": "verified", **result}

    def _shift_in_place(self, slot, original, changes, result):
        def matches(observed):
            return _matches_extended_snapshot(original, observed,
                                              lambda before, after: _matches_note_shift(before, after, changes))

        try:
            self.backend.modify_note_starts(slot, original, changes)
            observed = self._wait_for_property(lambda: self.backend.read_extended_midi(slot), matches)
        except LiveControlError as error:
            if error.code in ("extension_rejected", "packet_too_large"):
                raise
            raise LiveControlError("shift_unverified", "Read the extended notes before retrying the in-place shift.",
                                   **result, cause=error.code) from error
        if not matches(observed):
            raise LiveControlError("shift_unverified", "Live returned different note IDs, fields, onsets or bounds.",
                                   **result)
        return {"status": "verified", **result}

    def transform_notes(self, track, scene, operation, amount, dry_run, pitch=None, from_beat=None,
                        before_beat=None, grid=None, seed=None):
        names, scenes = self.backend.track_names(), self.backend.scene_names()
        slot = SlotRef(self._track_index(track, names), self._scene_index(scene, len(scenes)))
        if not self.backend.slot_occupied(slot):
            raise LiveControlError("empty_slot", f"Track {track!r}, scene {scene} is empty.")
        original = self.backend.read_extended_midi(slot)
        entries = [(entry.note_id, entry.note) for entry in original.notes]
        changes = native_note_changes(entries, original.bounds, operation, amount, pitch, from_beat, before_beat, grid, seed)
        result = {"track": names[slot.track], "scene": scene, "operation": operation, "time_basis": "clip_beats",
                  "changes": [{"note_id": key, "fields": patch} for key, patch in changes.items()]}
        if dry_run or not changes:
            return {"status": "dry_run" if dry_run else "unchanged", **result}
        self._guard_tracks(names)
        if self.backend.scene_names() != scenes:
            raise LiveControlError("set_changed", "Scene names or positions changed. Resolve the target again.")
        return self._apply_note_transform(slot, original, changes, result)

    def _apply_note_transform(self, slot, original, changes, result):
        def matches(observed):
            return _matches_extended_snapshot(original, observed,
                                              lambda before, after: _matches_note_patch(before, after, changes))

        try:
            self.backend.modify_note_fields(slot, original, changes)
            observed = self._wait_for_property(lambda: self.backend.read_extended_midi(slot), matches)
        except LiveControlError as error:
            if error.code in ("extension_rejected", "packet_too_large"):
                raise
            raise LiveControlError("transform_unverified", "Read the extended notes before retrying.",
                                   **result, cause=error.code) from error
        if not matches(observed):
            raise LiveControlError("transform_unverified", "Live returned different note IDs, fields or playback bounds.",
                                   **result)
        return {"status": "verified", **result}

    def clip_groove(self, track, scene, name=None, dry_run=False):
        if (name is None and dry_run) or (name is not None and (not name.strip() or "\x00" in name)):
            raise LiveControlError("usage", "Supply the exact name of a Groove Pool item to preview or apply.")
        names, scenes = self.backend.track_names(), self.backend.scene_names()
        slot = SlotRef(self._track_index(track, names), self._scene_index(scene, len(scenes)))
        if not self.backend.slot_occupied(slot):
            raise LiveControlError("empty_slot", f"Track {track!r}, scene {scene} is empty.")
        preview = self.backend.preview_groove(slot, name)
        if (preview.get("track"), preview.get("track_index"), preview.get("scene")) != (
                names[slot.track], slot.track + 1, scene):
            raise LiveControlError("set_changed", "The groove response addressed a different clip slot.")
        if name is None:
            return preview
        revision = preview.pop("revision", None)
        after = preview.get("after")
        if not isinstance(revision, str) or not isinstance(after, dict) or after.get("name") != name:
            raise LiveControlError("unexpected_reply", "The hook did not return the requested groove assignment.")
        if dry_run or after == preview.get("groove"):
            return {"status": "dry_run" if dry_run else "unchanged", **preview}
        self._guard_tracks(names)
        if self.backend.scene_names() != scenes:
            raise LiveControlError("set_changed", "Scene names or positions changed. Resolve the target again.")
        return self._apply_clip_groove(slot, name, revision, preview)

    def _apply_clip_groove(self, slot, name, revision, preview):
        try:
            applied = self.backend.assign_groove(slot, name, revision)
        except LiveControlError as error:
            if error.code in ("extension_rejected", "packet_too_large"):
                raise
            raise LiveControlError("groove_unverified", "Read the clip groove before retrying.", **preview,
                                   cause=error.code) from error
        if applied != {"status": "verified", "groove": preview["after"]}:
            raise LiveControlError("groove_unverified", "Read the clip groove and its notes before retrying.", **preview)
        return {"status": "verified", **preview}

    def split_midi(self, track, scene, beat, left_scene, right_scene, dry_run):
        if not is_number(beat) or len({scene, left_scene, right_scene}) != 3:
            raise LiveControlError("usage", "Choose a finite split beat and three separate scenes.")
        names, scenes = self.backend.track_names(), self.backend.scene_names()
        index = self._track_index(track, names)
        target = (index, *(self._scene_index(item, len(scenes)) for item in (scene, left_scene, right_scene)))
        preview = self.backend.preview_midi_split(target, beat)
        revision = preview.pop("revision", None)
        parts = preview.get("parts")
        if (not isinstance(revision, str) or not isinstance(parts, list) or len(parts) != 2
                or (preview.get("track"), preview.get("track_index"), preview.get("scene"), preview.get("split_beat"))
                != (names[index], index + 1, scene, beat)
                or [part.get("scene") for part in parts if isinstance(part, dict)] != [left_scene, right_scene]):
            raise LiveControlError("unexpected_reply", "The hook did not return the requested Session split plan.")
        self._guard_tracks(names)
        if self.backend.scene_names() != scenes:
            raise LiveControlError("set_changed", "Scene names or positions changed. Preview the split again.")
        if dry_run:
            return {"status": "dry_run", "time_basis": "clip_beats", **preview}
        return self._apply_split(target, beat, revision, preview)

    def _apply_split(self, target, beat, revision, preview):
        try:
            applied = self.backend.split_session_midi(target, beat, revision)
        except LiveControlError as error:
            if error.code in ("extension_rejected", "packet_too_large"):
                raise
            raise LiveControlError("split_unverified", "Read the source and destination slots before retrying.",
                                   **preview, cause=error.code) from error
        if applied != {"status": "verified", "completed": preview["parts"]}:
            raise LiveControlError("split_unverified", "Read the source and destination slots before retrying.",
                                   **preview, completed=applied.get("completed"), unresolved=applied.get("unresolved"),
                                   detail=applied.get("message"))
        return {"status": "verified", "time_basis": "clip_beats", **preview}

    def merge_midi(self, track, scene, append_scene, to_scene, notes_only, dry_run):
        if not notes_only or len({scene, append_scene, to_scene}) != 3:
            raise LiveControlError("usage", "Choose three separate scenes and use --notes-only for this merge.")
        names, scenes = self.backend.track_names(), self.backend.scene_names()
        index = self._track_index(track, names)
        target = (index, *(self._scene_index(item, len(scenes)) for item in (scene, append_scene, to_scene)))
        preview = self.backend.preview_midi_merge(target)
        revision = preview.pop("revision", None)
        if (not isinstance(revision, str) or preview.get("mode") != "notes_only"
                or (preview.get("track"), preview.get("track_index"), preview.get("source_scenes"), preview.get("scene"))
                != (names[index], index + 1, [scene, append_scene], to_scene)):
            raise LiveControlError("unexpected_reply", "The hook did not return the requested MIDI merge plan.")
        self._guard_tracks(names)
        if self.backend.scene_names() != scenes:
            raise LiveControlError("set_changed", "Scene names or positions changed. Preview the merge again.")
        if dry_run:
            return {"status": "dry_run", "time_basis": "clip_beats", **preview}
        return self._apply_merge(target, revision, preview)

    def _apply_merge(self, target, revision, preview):
        try:
            applied = self.backend.merge_session_midi(target, revision)
        except LiveControlError as error:
            if error.code in ("extension_rejected", "packet_too_large"):
                raise
            raise LiveControlError("merge_unverified", "Read the merge destination before retrying.",
                                   **preview, cause=error.code) from error
        if applied != {"status": "verified", "length_beats": preview["length_beats"], "note_count": preview["note_count"]}:
            raise LiveControlError("merge_unverified", "Read the merge destination before retrying.",
                                   **preview, stage=applied.get("stage"), detail=applied.get("message"))
        return {"status": "verified", "time_basis": "clip_beats", **preview}

    def playback_region(self, track, scene, changes, dry_run):
        if not changes:
            raise LiveControlError("usage", "Supply at least one playback setting.")
        for key, value in changes.items():
            if key != "looping":
                changes[key] = self.backend.normalize_region_beat(key, value)
        names, scenes = self.backend.track_names(), self.backend.scene_names()
        slot = SlotRef(self._track_index(track, names), self._scene_index(scene, len(scenes)))
        location = f"Track {track!r}, scene {scene}"
        if not self.backend.slot_occupied(slot):
            raise LiveControlError("empty_slot", f"{location} is empty.")
        clip = self._read_midi(slot, location)
        current = self.backend.clip_region(slot)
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
        notes = Counter(clip.notes)
        content = clip.length_beats, notes
        self._guard_slot(slot, names, scenes, (True, current, content))
        completed = []
        expected = current.copy()

        def guard_region():
            fingerprints = [(True, expected, content)]
            # Live reports MIDI clip length from the active playback bounds.
            if self._region_length(current) == clip.length_beats:
                fingerprints.append((True, expected, (self._region_length(expected), notes)))
            self._guard_slot(slot, names, scenes, *fingerprints)

        try:
            for key in order:
                valid = is_flag if key == "looping" else is_number
                if current[key] != desired[key]:
                    self._edit_clip_property(slot, key, desired[key], valid, False, guard_region)
                    expected[key] = desired[key]
                    completed.append(key)
            key = "read_back"
            observed = self.backend.clip_region(slot)
            observed_clip = self._read_midi(slot, location)
            notes_match = Counter(observed_clip.notes) == notes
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

    def _region_length(self, region):
        start, end = ("loop_start", "loop_end") if region["looping"] else ("start_marker", "end_marker")
        return self.backend.normalize_region_beat("length", region[end] - region[start])

    def _observe_midi(self, slot, names, scenes):
        try:
            self._guard_tracks(names)
            if self.backend.scene_names() == scenes and self.backend.slot_occupied(slot):
                return {"clip": self._read_midi(slot, "Session slot").musical_payload(),
                        "playback_region": self.backend.clip_region(slot)}
        except LiveControlError:
            pass
        return None

    def _observe_slot(self, slot):
        try:
            flags = self.backend.track_slot_flags(slot.track)
            if slot.scene < len(flags):
                return "occupied" if flags[slot.scene] else "empty"
        except LiveControlError:
            pass
        return "unknown"

    def _read_empty_clip(self, slot, location, length):
        if not self.backend.slot_occupied(slot):
            raise LiveControlError("empty_slot", "The slot still reads empty after creation.")
        stored = self._read_midi(slot, location)
        if not close(stored.length_beats, length) or stored.notes:
            raise LiveControlError("clip_mismatch", "Expected an empty MIDI clip of the requested length.")
        return stored

    def _guard_clip_creation_order(self, names, scenes):
        self._guard_tracks(names)
        if self.backend.scene_names() != scenes:
            raise LiveControlError("set_changed", "Scene names or positions changed.")

    def create(self, track, scene, clip, dry_run):
        names, scenes = self.backend.track_names(), self.backend.scene_names()
        slot = SlotRef(self._track_index(track, names), self._scene_index(scene, len(scenes)))
        location = f"Track {track!r}, scene {scene}"
        if not self.backend.track_property(slot.track, "has_midi_input", is_flag):
            raise LiveControlError("not_midi_track", f"{location} is on a track that cannot hold MIDI clips.")
        create_clip = self.backend.prepare_create_clip(slot, clip.length_beats)
        add_notes = self.backend.prepare_add_notes(slot, clip.notes)
        if self.backend.slot_occupied(slot):
            raise LiveControlError("occupied_slot", f"{location} already contains a clip.")

        result = {"track": track, "scene": scene, "length_beats": clip.length_beats,
                  "note_count": len(clip.notes)}
        if dry_run:
            return {"status": "dry_run", **result}

        self._guard_clip_creation_order(names, scenes)
        if self.backend.slot_occupied(slot):
            raise LiveControlError("occupied_slot", f"{location} already contains a clip.")

        try:
            create_clip()
            stored = self._read_empty_clip(slot, location, clip.length_beats)
        except LiveControlError as error:
            raise self._write_error("creation_unverified", "clip creation", slot, result, error) from error

        if clip.notes:
            try:
                self._guard_clip_creation_order(names, scenes)
                self._read_empty_clip(slot, location, clip.length_beats)
                self._guard_clip_creation_order(names, scenes)
            except LiveControlError as error:
                raise self._write_error("insertion_unverified", "note insertion", None, result, error) from error
            try:
                add_notes()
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
        state = self._observe_slot(slot) if slot is not None else "unknown"
        track, scene = target["track"], target["scene"]
        return LiveControlError(
            code,
            f"Could not verify {operation} on track {track!r}, scene {scene}. "
            f"Observed slot state is {state}. {error} Inspect the slot in Live before retrying.",
            track=track, scene=scene, slot_state=state, cause=error.code,
        )
