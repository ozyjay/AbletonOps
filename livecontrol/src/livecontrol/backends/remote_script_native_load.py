"""Preview, submit, and read back a qualified explicit-track native insertion."""

import json
from time import monotonic

from .remote_script_browser import WORK_SECONDS
from .remote_script_common import Rejected, digest, object_id


PROTOCOL = 1
NATIVE_INSTRUMENTS = {"Analog": "UltraAnalog"}
MAX_ATTEMPTS = 128


def _device(device):
    return [object_id(device), device.name, device.class_name]


def _chain(track):
    if len(track.devices) > 64:
        raise Rejected("The device chain exceeds the native insertion observation budget.")
    return {"target": object_id(track), "name": track.name, "devices": [_device(device) for device in track.devices]}


def _inventory(track):
    return [[object_id(slot), object_id(slot.clip) if slot.has_clip else None] for slot in track.clip_slots]


class NativeBrowserLoads:
    def __init__(self, song, browser):
        self.song = song
        self.browser = browser
        self.attempts = {}

    def _state(self):
        song = self.song
        if len(song.tracks) + len(song.return_tracks) > 64 or len(song.scenes) > 128:
            raise Rejected("The Set exceeds the native insertion observation budget.")
        tracks = tuple(song.tracks)
        chains = [_chain(track) for track in (*tracks, *song.return_tracks, song.master_track)]
        state = {"path": song.file_path, "session": self.browser.instance, "chains": chains,
                 "armed": [object_id(track) for track in tracks if track.can_be_armed and track.arm],
                 "inventory": digest([[object_id(scene) for scene in song.scenes], *map(_inventory, tracks)])}
        if len(json.dumps(state).encode()) > 32000:
            raise Rejected("The Set observations exceed the native insertion reply budget.")
        return tracks, state

    def _stopped(self):
        if self.song.is_playing or self.song.record_mode or self.song.session_record:
            raise Rejected("Stop playback and recording before native insertion.")

    def _preview(self, item_id, track_name):
        self._stopped()
        snapshot, _, item = self.browser.exact(item_id, monotonic() + WORK_SECONDS)
        expected_class = NATIVE_INSTRUMENTS.get(item["name"])
        if snapshot.scope != "instruments" or snapshot.positions or not expected_class:
            raise Rejected("The observed item has no qualified native insertion route.")
        tracks, state = self._state()
        if not state["path"]:
            raise Rejected("Use a saved Set for this native insertion.")
        if state["armed"]:
            raise Rejected("Disarm the Set's tracks before native insertion.")
        targets = [(index, track) for index, track in enumerate(tracks) if track.name == track_name]
        if len(targets) != 1:
            raise Rejected("Choose a uniquely named Session track.")
        index, track = targets[0]
        if (track.is_frozen or track.is_foldable or track.group_track is not None or not track.has_midi_input
                or not track.has_midi_output or not callable(getattr(track, "insert_device", None))):
            raise Rejected("Native insertion needs an unfrozen, ungrouped MIDI track with no instrument.")
        return {"protocol": PROTOCOL, "item": item, "class_name": expected_class,
                "track_index": index + 1, "before": state}, track

    def preview(self, item_id, track_name):
        return self._preview(item_id, track_name)[0]

    def submit(self, plan_id, preview):
        if not isinstance(plan_id, str) or len(plan_id) != 64:
            raise Rejected("Supply the approved native insertion plan ID.")
        if plan_id in self.attempts or len(self.attempts) >= MAX_ATTEMPTS:
            raise Rejected("This bridge already recorded the attempt or reached its attempt limit.")
        track_index = preview["track_index"] - 1
        target = preview["before"]["chains"][track_index]
        name = preview["item"]["name"]
        fresh, track = self._preview(preview["item"]["id"], target["name"])
        if fresh != preview:
            raise Rejected("The Set, Browser item or destination changed after the native insertion preview.")
        if any(entry == target["target"] for entry in self.attempts.values()):
            raise Rejected("An earlier native insertion on this track still needs verification.")
        self.attempts[plan_id] = target["target"]
        try:
            try:
                submitted = track.insert_device(name, -1)
            finally:
                # Live can arm a newly instrumented track during insertion. The preview
                # qualified a stopped and disarmed Set, so restore its arm state here.
                if track.can_be_armed and track.arm:
                    track.arm = False
        except Exception:
            return {"status": "dispatch_unknown"}
        return {"status": "submitted", "submitted_device": object_id(submitted) if submitted is not None else None}

    def observe(self, plan_id, preview):
        _, observed = self._state()
        before = preview["before"]
        if (observed["path"], observed["session"]) != (before["path"], before["session"]):
            return {"status": "unverified", "reason": "set_or_bridge_changed"}
        index = preview["track_index"] - 1
        if len(observed["chains"]) != len(before["chains"]) or observed["inventory"] != before["inventory"]:
            return {"status": "unverified", "reason": "set_inventory_changed"}
        after = observed["chains"][index]
        if len(after["devices"]) != len(before["chains"][index]["devices"]) + 1:
            return {"status": "unverified", "reason": "expected_one_append"}
        identity, name, class_name = after["devices"].pop()
        if observed != before or (name, class_name) != (preview["item"]["name"], preview["class_name"]):
            return {"status": "unverified", "reason": "device_identity_or_chain_changed"}
        if plan_id in self.attempts:
            self.attempts[plan_id] = None
        return {"status": "verified", "track_index": index + 1, "track": after["name"],
                "device_index": len(after["devices"]) + 1, "device": {"id": identity, "name": name, "class_name": class_name}}
