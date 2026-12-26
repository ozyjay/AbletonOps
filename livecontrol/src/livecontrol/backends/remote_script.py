"""Live-side handlers staged beside AbletonOSC's Song handler.

This module also runs under Live's bundled Python. Keep it independent of the CLI.
"""

import json
import secrets
from functools import partial

from .remote_script_arrangement import (
    duplicate_section, edit_locator, move_clip, place_scenes, placement_plan, preview_locator,
    preview_move, preview_section, preview_trim, trim_clip,
)
from .remote_script_browser import probe_browser
from .remote_script_capture import SessionCapture
from .remote_script_common import PREFIX, REGION_FIELDS, Rejected, digest, finite, note_record, object_id, session_clip
from .remote_script_discovery import BrowserDiscovery
from .remote_script_envelope import envelope_point, read_envelope
from .remote_script_device_load import DeviceLoads
from .remote_script_groove import assign_groove, groove_pool, preview_groove
from .remote_script_live_clip import observe_live_clip
from .remote_script_phrase import merge_clips, preview_merge, preview_split, split_clip
from .remote_script_structure import move_audio_effect, read_device_tree, read_structure, read_take_lanes
from .remote_script_warp import edit_warp_marker, read_warp_markers


_NOTE_PROPERTIES = {"pitch": "pitch", "start": "start_time", "duration": "duration", "velocity": "velocity"}


def _valid_note_patch(patch, note, bounds):
    if not isinstance(patch, dict) or not patch or patch.keys() - _NOTE_PROPERTIES.keys():
        return False
    if not all(map(finite, patch.values())):
        return False
    if "pitch" in patch and (type(patch["pitch"]) is not int or not 0 <= patch["pitch"] <= 127):
        return False
    if "velocity" in patch and not 1 <= patch["velocity"] <= 127:
        return False
    start = patch.get("start", note[2])
    if "start" in patch and not bounds["start_marker"] <= start < bounds["end_marker"]:
        return False
    return ("duration" not in patch
            or 0 < patch["duration"] <= bounds["end_marker"] - start)


class LiveEdits:
    def __init__(self, song):
        self.song = song
        self.instance = secrets.token_hex(16)

    def _target(self, *objects):
        return digest([self.instance, self.song.file_path, *map(object_id, objects)])

    def _midi(self, track_index, scene_index):
        track, clip = session_clip(self.song, track_index, scene_index)
        if not clip.is_midi_clip:
            raise Rejected("Extended notes require a MIDI clip.")
        if not callable(getattr(clip, "get_all_notes_extended", None)):
            raise Rejected("Live does not expose extended MIDI notes.")
        notes = clip.get_all_notes_extended()
        snapshot = {
            "target": self._target(track, self.song.scenes[scene_index], clip),
            "length_beats": clip.length,
            "bounds": {field: getattr(clip, field) for field in REGION_FIELDS},
            "notes": sorted(note_record(note) for note in notes),
        }
        snapshot["revision"] = digest(snapshot)
        return track, clip, snapshot

    def read_midi(self, track, scene):
        return self._midi(track, scene)[2]

    def shift_notes(self, track_index, scene, revision, starts):
        return self.patch_notes(track_index, scene, revision, [(key, {"start": value}) for key, value in starts])

    def patch_notes(self, track_index, scene, revision, patches):
        track, clip, snapshot = self._midi(track_index, scene)
        if snapshot["revision"] != revision:
            raise Rejected("The target or its notes changed. Read it again before editing.")
        if track.is_frozen or clip.is_recording or clip.is_overdubbing:
            raise Rejected("Finish recording or unfreeze the track before editing notes.")
        if not callable(getattr(clip, "apply_note_modifications", None)):
            raise Rejected("Live does not expose in-place note modification.")
        edits = dict(patches)
        notes = {row[0]: row for row in snapshot["notes"]}
        if (not edits or len(edits) != len(patches)
                or any(type(key) is not int or key not in notes or not _valid_note_patch(patch, notes[key], snapshot["bounds"])
                       for key, patch in edits.items())):
            raise Rejected("Note IDs and edited fields must match the current clip and playback region.")
        selected = clip.get_notes_by_id(tuple(edits))
        if {key: notes[key] for key in edits} != {note.note_id: note_record(note) for note in selected}:
            raise Rejected("The selected note IDs changed.")
        # Look up and replace vector elements explicitly. The Live vector owns its entries.
        for index, note in enumerate(selected):
            for field, value in edits[note.note_id].items():
                setattr(note, _NOTE_PROPERTIES[field], value)
            selected[index] = note
        clip.apply_note_modifications(selected)
        return {"status": "submitted"}


def register(handler):
    if handler.osc_server._local_addr[0] != "127.0.0.1":
        raise RuntimeError("LiveControl writes require loopback-only AbletonOSC.")
    edits = LiveEdits(handler.song)
    browser = BrowserDiscovery(handler.song, edits.instance)
    device_loads = DeviceLoads(handler.song, browser)
    capture = SessionCapture(handler.song, edits._target)

    def callback(operation):
        def invoke(params):
            request, payload = params
            try:
                result = operation(*json.loads(payload))
                data = json.dumps(result, allow_nan=False)
                reply = ("ok", data) if len(data.encode()) <= 64000 else ("unknown", "The observation is too large for OSC.")
            except Rejected as error:
                reply = "rejected", str(error)
            except Exception as error:
                reply = "unknown", str(error)
            return (request, *reply)
        return invoke

    def read_plan(sections):
        return placement_plan(handler.song, edits._target, sections)[0]

    song = handler.song
    guarded = (song, edits._target)
    operations = {
        "notes/read": edits.read_midi,
        "notes/shift": edits.shift_notes,
        "notes/patch": edits.patch_notes,
        "phrase/split-preview": partial(preview_split, *guarded),
        "phrase/split": partial(split_clip, *guarded),
        "phrase/merge-preview": partial(preview_merge, *guarded),
        "phrase/merge": partial(merge_clips, *guarded),
        "capture/preview": capture.preview,
        "capture/submit": capture.submit,
        "capture/observe": capture.observe,
        "groove/pool": partial(groove_pool, song),
        "groove/preview": partial(preview_groove, *guarded),
        "groove/assign": partial(assign_groove, *guarded),
        "arrangement/preview": read_plan,
        "arrangement/place": partial(place_scenes, *guarded),
        "arrangement/section-preview": partial(preview_section, *guarded),
        "arrangement/section-duplicate": partial(duplicate_section, *guarded),
        "arrangement/move-preview": partial(preview_move, *guarded),
        "arrangement/move-clip": partial(move_clip, *guarded),
        "arrangement/trim-preview": partial(preview_trim, *guarded),
        "arrangement/trim-clip": partial(trim_clip, *guarded),
        "arrangement/locator-preview": partial(preview_locator, *guarded),
        "arrangement/locator-edit": partial(edit_locator, *guarded),
        "envelope/read": partial(read_envelope, *guarded),
        "envelope/point": partial(envelope_point, *guarded),
        "song/structure": partial(read_structure, song),
        "device/tree": partial(read_device_tree, song),
        "device/move-audio-effect": partial(move_audio_effect, *guarded),
        "browser/v1/probe": partial(probe_browser, edits.instance),
        "browser/v2/page": browser.page,
        "browser/v2/resolve": browser.resolve,
        "native-load/v1/preview": device_loads.preview,
        "native-load/v1/submit": device_loads.submit,
        "native-load/v1/observe": device_loads.observe,
        "native-load/v2/submit": device_loads.submit,
        "native-load/v2/observe": device_loads.observe,
        "browser-load/v1/preview": device_loads.browser_preview,
        "live-clip/v1/observe": partial(observe_live_clip, song, edits.instance),
        "live-clip/v2/observe": partial(observe_live_clip, song, edits.instance),
        "arrangement/take-lanes": partial(read_take_lanes, song),
        "warp/read": partial(read_warp_markers, *guarded),
        "warp/edit": partial(edit_warp_marker, *guarded),
    }
    for address, operation in operations.items():
        handler.osc_server.add_handler(f"{PREFIX}/{address}", callback(operation))
