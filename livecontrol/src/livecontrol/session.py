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

    def _resolve(self, track_name, scene):
        if scene < 1:
            raise LiveControlError("invalid_scene", "Scene numbers start at 1.")
        matches = [index for index, name in enumerate(self._track_names()) if name == track_name]
        if not matches:
            raise LiveControlError("track_not_found", f"No Session track named {track_name!r}.")
        if len(matches) > 1:
            raise LiveControlError("ambiguous_track", f"Multiple tracks are named {track_name!r}. Rename one in Live.")
        if scene > self._scene_count():
            raise LiveControlError("invalid_scene", f"Scene {scene} does not exist in the Set.")
        return matches[0], scene - 1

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

    def duplicate(self, track, from_scene, to_scene, dry_run):
        source = self._clip_slot(track, from_scene)
        target = self._resolve(track, to_scene)
        result = {"track": track, "from_scene": from_scene, "to_scene": to_scene}
        source_bounds = self._playback_bounds(source)
        if self._occupied(target):
            raise LiveControlError("occupied_slot", f"Track {track!r}, scene {to_scene} already contains a clip.")
        if dry_run:
            return {"status": "dry_run", **result}
        try:
            self.osc.send(encode("/live/clip_slot/duplicate_clip_to", (*source, *target)))
            if not self._occupied(target) or self._playback_bounds(target) != source_bounds:
                raise LiveControlError("clip_mismatch", "Destination did not match the source playback bounds.")
        except LiveControlError as error:
            raise self._write_error("duplicate_unverified", "clip duplication", target,
                                    {"track": track, "scene": to_scene}, error) from error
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
        slot = self._clip_slot(track, scene)
        location = f"Track {track!r}, scene {scene}"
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
        add, restore = (
            encode("/live/clip/add/notes", (*slot, *(value for note in notes for value in note)))
            for notes in (shifted, selected)
        )

        def replace(packet, expected):
            self.osc.send(remove)
            if not same_notes(untouched, self._read_midi(slot, location).notes):
                raise LiveControlError("verification_failed", "Could not verify the notes were cleared.")
            self.osc.send(packet)
            observed = self._read_midi(slot, location)
            if (observed.length_beats != original.length_beats or self._playback_bounds(slot) != bounds
                    or not same_notes(untouched + expected, observed.notes)):
                raise LiveControlError("verification_failed", "Read-back did not match the expected notes or bounds.")

        try:
            replace(add, shifted)
        except LiveControlError as error:
            try:
                observed = self._read_midi(slot, location).notes
                if same_notes(untouched, observed):
                    self.osc.send(restore)
                    observed = self._read_midi(slot, location).notes
                if not same_notes(original.notes, observed):
                    raise LiveControlError("partial_shift", "Unexpected note data after shift.")
            except LiveControlError as restore_error:
                raise LiveControlError("shift_unverified", f"{location} could not be restored. Inspect it in Live.",
                                       track=track, scene=scene, cause=restore_error.code) from error
            raise LiveControlError("shift_failed", f"{location} shift failed. Original note data was restored.",
                                   track=track, scene=scene, cause=error.code) from error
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
        slot = self._clip_slot(track, scene)
        location = f"Track {track!r}, scene {scene}"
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
        try:
            for key in order:
                valid = is_flag if key == "looping" else is_number
                value = self._property(f"/live/clip/get/{key}", slot, valid=valid)
                if value != desired[key]:
                    self.osc.send(encode(f"/live/clip/set/{key}", (*slot, desired[key])))
            observed = self._playback_bounds(slot)
            notes_match = Counter(self._read_midi(slot, location).notes) == Counter(clip.notes)
        except LiveControlError as error:
            raise self._write_error("playback_region_unverified", "playback region", slot, result, error) from error
        if observed != desired or not notes_match:
            raise LiveControlError("playback_region_unverified",
                                   f"{location} did not match the requested bounds or original notes.",
                                   **result, observed=observed, notes_unchanged=notes_match)
        return {"status": "verified", **result, "note_count": len(clip.notes), "notes_unchanged": True}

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
        slot = self._resolve(track, scene)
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
