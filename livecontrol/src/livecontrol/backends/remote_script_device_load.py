"""Plan, submit and read back one qualified device append."""

import json
import sys
from dataclasses import dataclass
from time import monotonic

from .remote_script_browser import MAX_AUDIO_DEVICE_KEY, WORK_SECONDS
from .remote_script_common import Rejected, digest, object_id


PROTOCOL = 1
NATIVE_INSTRUMENTS = {"Analog": "UltraAnalog", "Drift": "Drift"}
MAX_ATTEMPTS = 128
QUALIFIED_BROWSER_ITEMS = {
    ("instruments", "Drift", "Bass", "Deep Bass.adv", "3411b41adc4419db31df57410d0021932f6f68f0aeddb922db3d3d0df33ebb33"):
        ("midi", "Deep Bass", "Drift", {"LP Freq": 0.2063502669, "LP Res": 0.4059405923}, None),
    ("instruments", "Drift", "Bass", "808 Drifter.adg", "13ea82bbc45060a3602bdd636bf5d95e9e218146fc641b26b8b68ca55cf7da7c"):
        ("midi", "808 Drifter", "InstrumentGroupDevice", {"Filter Cutoff": 56.0, "Release": 83.0}, None),
    ("plugins", "VST", "Relay", "aac65bbb8fde270b81737c5995167a897b99c558072308be38bead1db92f0100"):
        ("audio", "Relay", "PluginDevice", {}, "vst2"),
    ("plugins", "VST3", "iZotope", "Ozone Imager", "df5f5497bc9d2e5b3165a4d244cdd7274368bb48d6ba904bd8b50a39e730dfcf"):
        ("audio", "Ozone Imager", "PluginDevice", {}, "vst3"),
    ("max-audio-device", "Max Audio Effect", MAX_AUDIO_DEVICE_KEY):
        ("audio", "Max Audio Effect", "MxDeviceAudioEffect", {}, None),
}


@dataclass
class AppendAttempt:
    target: int
    revision: str
    submitted_device: int | None = None
    verified: bool = False


def _device(device):
    return [object_id(device), device.name, device.class_name]


def _chain(track):
    if len(track.devices) > 64:
        raise Rejected("The device chain exceeds the native insertion observation budget.")
    return {"target": object_id(track), "name": track.name, "devices": [_device(device) for device in track.devices]}


def _inventory(track):
    return [[object_id(slot), object_id(slot.clip) if slot.has_clip else None] for slot in track.clip_slots]


def _require_qualified_host():
    from Live import Application

    app = Application.get_application()
    version = app.get_major_version(), app.get_minor_version(), app.get_bugfix_version()
    if sys.platform != "win32" or version != (12, 4, 17):
        raise Rejected("Guarded device appends are qualified on Windows with Live 12.4.17.")


class DeviceLoads:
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
            raise Rejected("Stop playback and recording before appending a device.")

    def _destination(self, track_name, kind):
        _require_qualified_host()
        self._stopped()
        tracks, state = self._state()
        if not state["path"]:
            raise Rejected("Use a saved Set for this device append.")
        if state["armed"]:
            raise Rejected("Disarm the Set's tracks before appending a device.")
        targets = [(index, track) for index, track in enumerate(tracks) if track.name == track_name]
        if len(targets) != 1:
            raise Rejected("Choose a uniquely named Session track.")
        index, track = targets[0]
        if track.is_frozen or track.is_foldable or track.group_track is not None:
            raise Rejected("Choose an unfrozen, ungrouped Session track.")
        if kind == "midi" and not (track.has_midi_input and track.has_midi_output):
            raise Rejected("Choose a MIDI track with no instrument.")
        if kind == "audio" and not (track.has_audio_input and not track.has_midi_input):
            raise Rejected("Choose a compatible audio track.")
        return index, track, state

    def _preview(self, item_id, track_name):
        snapshot, _, item = self.browser.exact(item_id, monotonic() + WORK_SECONDS)
        expected_class = NATIVE_INSTRUMENTS.get(item["name"])
        if snapshot.scope != "instruments" or snapshot.positions or not expected_class:
            raise Rejected("The observed item has no qualified native insertion route.")
        index, track, state = self._destination(track_name, "midi")
        if not callable(getattr(track, "insert_device", None)):
            raise Rejected("The current Live host does not expose explicit-track insertion.")
        return {"protocol": PROTOCOL, "item": item, "class_name": expected_class,
                "track_index": index + 1, "before": state}, track

    def preview(self, item_id, track_name):
        return self._preview(item_id, track_name)[0]

    def _browser_preview(self, item_id, track_name):
        deadline = monotonic() + WORK_SECONDS
        snapshot, position, item = self.browser.exact(item_id, deadline)
        path = (snapshot.scope, *snapshot.parents, item["name"])
        qualification = QUALIFIED_BROWSER_ITEMS.get((*path, item["source_key"]))
        if qualification is None:
            raise Rejected("The observed Browser item has no qualified loading route.")
        kind, expected_name, expected_class, parameters, source_format = qualification
        index, track, state = self._destination(track_name, kind)
        # Reacquire the private Live object only inside this host callback. The reference
        # used by the client remains a short-lived observed item ID.
        loader, live_item = self.browser.live_item(snapshot, position, monotonic() + WORK_SECONDS)
        if not callable(getattr(loader, "load_item", None)):
            raise Rejected("The current Live host does not expose Browser loading.")
        selected = track.view.selected_device
        if self.song.view.selected_track != track or (track.devices and selected != track.devices[-1]):
            raise Rejected("Select the destination track and its last top-level device before a Browser append.")
        insert_mode = str(track.view.device_insert_mode)
        if insert_mode != "True":
            raise Rejected("The destination is outside the verified Browser insertion mode.")
        preview = {"protocol": PROTOCOL, "route": "browser", "path": list(path), "item": item,
                   "track_index": index + 1, "before": state, "class_name": expected_class,
                   "expected_name": expected_name, "parameters": parameters, "source_format": source_format,
                   "selection": {"track": object_id(track), "device": object_id(selected) if selected is not None else None,
                                 "insert_mode": insert_mode}}
        return preview, track, loader, live_item

    def browser_preview(self, item_id, track_name):
        return self._browser_preview(item_id, track_name)[0]

    def _dispatch(self, track, write):
        try:
            try:
                submitted = write()
            finally:
                # Live can arm a newly instrumented track during insertion. The preview
                # qualified a stopped and disarmed Set, so restore its arm state here.
                if track.can_be_armed and track.arm:
                    track.arm = False
        except Exception:
            return {"status": "dispatch_unknown"}
        return {"status": "submitted", "submitted_device": object_id(submitted) if submitted is not None else None}

    def submit(self, plan_id, preview):
        if not isinstance(plan_id, str) or len(plan_id) != 64:
            raise Rejected("Supply the approved device append plan ID.")
        if plan_id in self.attempts or len(self.attempts) >= MAX_ATTEMPTS:
            raise Rejected("This bridge already recorded the attempt or reached its attempt limit.")
        track_index = preview["track_index"] - 1
        target = preview["before"]["chains"][track_index]
        item = preview["item"]
        if preview.get("route") == "browser":
            fresh, track, loader, live_item = self._browser_preview(item["id"], target["name"])

            def write():
                loader.load_item(live_item)
                devices = track.devices
                return devices[-1] if len(devices) == len(target["devices"]) + 1 else None
        else:
            fresh, track = self._preview(item["id"], target["name"])

            def write():
                return track.insert_device(item["name"], -1)
        if fresh != preview:
            raise Rejected("The Set, Browser item or destination changed after the device append preview.")
        if any(entry.target == target["target"] and not entry.verified for entry in self.attempts.values()):
            raise Rejected("An earlier device append on this track still needs verification.")
        attempt = self.attempts[plan_id] = AppendAttempt(target["target"], digest(preview))
        result = self._dispatch(track, write)
        attempt.submitted_device = result.get("submitted_device")
        return result

    def observe(self, plan_id, preview, require_attempt=False):
        attempt = self.attempts.get(plan_id)
        if require_attempt and attempt is None:
            return {"status": "unverified", "reason": "no_recorded_attempt"}
        if attempt is not None and attempt.revision != digest(preview):
            return {"status": "unverified", "reason": "attempt_preview_changed"}
        result = self._observe(preview)
        if attempt is not None and result["status"] == "verified":
            if attempt.submitted_device is not None and result["device"]["id"] != attempt.submitted_device:
                return {"status": "unverified", "reason": "submitted_device_identity_changed"}
            attempt.verified = True
        return result

    def _observe(self, preview):
        tracks, observed = self._state()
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
        expected_name = preview.get("expected_name", preview["item"]["name"])
        if observed != before or (name, class_name) != (expected_name, preview["class_name"]):
            return {"status": "unverified", "reason": "device_identity_or_chain_changed"}
        expected_parameters = preview.get("parameters", {})
        observed_parameters = {parameter.name: parameter.value for parameter in tracks[index].devices[-1].parameters
                               if parameter.name in expected_parameters} if expected_parameters else {}
        if (observed_parameters.keys() != expected_parameters.keys() or
                any(abs(observed_parameters[key] - value) > 1e-5 for key, value in expected_parameters.items())):
            return {"status": "unverified", "reason": "preset_parameters_changed"}
        result = {"status": "verified", "track_index": index + 1, "track": after["name"],
                  "device_index": len(after["devices"]) + 1, "device": {"id": identity, "name": name, "class_name": class_name}}
        if preview.get("route") == "browser":
            result.update(matched_parameters=observed_parameters, browser_source_format=preview["source_format"])
        return result
