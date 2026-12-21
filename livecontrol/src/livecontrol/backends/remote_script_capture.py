"""Safely observe a native Session Capture MIDI action on one armed track."""

from .remote_script_common import Rejected, at, digest, note_record, object_id


class SessionCapture:
    def __init__(self, song, identity):
        self.song = song
        self.identity = identity
        self.attempt = None

    def _inventory(self):
        tracks, scenes = tuple(self.song.tracks), tuple(self.song.scenes)
        if len(tracks) > 64 or len(scenes) > 128:
            raise Rejected("The Set exceeds the Session capture observation budget.")
        inventory = [[object_id(slot.clip) if slot.has_clip else None for slot in track.clip_slots] for track in tracks]
        return tracks, scenes, self.identity(*tracks, *scenes), inventory

    def _preview(self, track_index, scene_index):
        from Live import Application

        song = self.song
        if song.is_playing or song.record_mode or song.session_record:
            raise Rejected("Stop playback and recording before previewing Session capture.")
        if not Application.get_application().view.is_view_visible("Session"):
            raise Rejected("Open Session View before capturing MIDI.")
        tracks, scenes, target, inventory = self._inventory()
        track = at(tracks, track_index, "track")
        scene = at(scenes, scene_index, "scene")
        slot = track.clip_slots[scene_index]
        armed = [item for item in tracks if item.can_be_armed and item.arm]
        if armed != [track] or not track.has_midi_input or track.is_frozen:
            raise Rejected("Arm only the selected, unfrozen MIDI track.")
        highlighted = song.view.highlighted_clip_slot
        if slot.has_clip or highlighted is None or object_id(highlighted) != object_id(slot):
            raise Rejected("Highlight the requested empty Session slot in Live.")
        if not song.can_capture_midi:
            raise Rejected("Live has no recent MIDI performance to capture.")
        plan = {"track": track.name, "track_index": track_index + 1, "scene": scene_index + 1,
                "scene_name": scene.name, "capture_ready": True}
        revision = digest([target, object_id(slot), plan, inventory])
        return {**plan, "revision": revision}, target, inventory

    def preview(self, track, scene):
        return self._preview(track, scene)[0]

    def submit(self, track, scene, revision):
        from Live import Song

        plan, target, inventory = self._preview(track, scene)
        if plan["revision"] != revision:
            raise Rejected("The Set or capture slot changed. Preview the capture again.")
        if self.attempt is not None and self.attempt[0] == revision:
            raise Rejected("This capture was already dispatched. Read the Session clip before retrying.")
        self.attempt = revision, track, scene, target, inventory
        self.song.capture_midi(Song.CaptureDestination.session)
        return {"status": "submitted"}

    def observe(self, revision):
        if self.attempt is None or self.attempt[0] != revision:
            raise Rejected("The capture attempt is unavailable from this hook.")
        _, track, scene, original_target, before = self.attempt
        tracks, _, target, current = self._inventory()
        if target != original_target:
            return {"status": "unverified", "reason": "set_or_session_inventory_changed"}
        if current == before:
            return {"status": "pending"}
        new = current[track][scene]
        current[track][scene] = None
        if new is None or before != current:
            return {"status": "unverified", "reason": "unexpected_session_destination"}
        clip = tracks[track].clip_slots[scene].clip
        if not clip.is_midi_clip:
            return {"status": "unverified", "reason": "destination_is_not_midi"}
        notes = sorted(note_record(note) for note in clip.get_all_notes_extended())
        if not notes:
            return {"status": "pending"}
        return {"status": "verified", "clip_name": clip.name, "note_count": len(notes),
                "length_beats": clip.length, "is_playing": bool(self.song.is_playing),
                "notes": notes}
