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
from .remote_script_common import PREFIX, REGION_FIELDS, Rejected, digest, finite, note_record, object_id, session_clip
from .remote_script_discovery import BrowserDiscovery
from .remote_script_envelope import envelope_point, read_envelope
from .remote_script_device_load import DeviceLoads
from .remote_script_groove import assign_groove, groove_pool, preview_groove
from .remote_script_live_clip import observe_live_clip
from .remote_script_structure import read_device_tree, read_structure, read_take_lanes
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

    handler.osc_server.add_handler(f"{PREFIX}/notes/read", callback(edits.read_midi))
    handler.osc_server.add_handler(f"{PREFIX}/notes/shift", callback(edits.shift_notes))
    handler.osc_server.add_handler(f"{PREFIX}/notes/patch", callback(edits.patch_notes))
    handler.osc_server.add_handler(f"{PREFIX}/groove/pool", callback(partial(groove_pool, handler.song)))
    handler.osc_server.add_handler(f"{PREFIX}/groove/preview", callback(partial(preview_groove, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/groove/assign", callback(partial(assign_groove, handler.song, edits._target)))
    def read_plan(sections):
        return placement_plan(handler.song, edits._target, sections)[0]

    handler.osc_server.add_handler(f"{PREFIX}/arrangement/preview", callback(read_plan))
    handler.osc_server.add_handler(f"{PREFIX}/arrangement/place", callback(partial(place_scenes, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/arrangement/section-preview",
                                   callback(partial(preview_section, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/arrangement/section-duplicate",
                                   callback(partial(duplicate_section, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/arrangement/move-preview",
                                   callback(partial(preview_move, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/arrangement/move-clip",
                                   callback(partial(move_clip, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/arrangement/trim-preview",
                                   callback(partial(preview_trim, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/arrangement/trim-clip",
                                   callback(partial(trim_clip, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/arrangement/locator-preview",
                                   callback(partial(preview_locator, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/arrangement/locator-edit",
                                   callback(partial(edit_locator, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/envelope/read", callback(partial(read_envelope, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/envelope/point", callback(partial(envelope_point, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/song/structure", callback(partial(read_structure, handler.song)))
    handler.osc_server.add_handler(f"{PREFIX}/device/tree", callback(partial(read_device_tree, handler.song)))
    handler.osc_server.add_handler(f"{PREFIX}/browser/v1/probe", callback(partial(probe_browser, edits.instance)))
    handler.osc_server.add_handler(f"{PREFIX}/browser/v2/page", callback(browser.page))
    handler.osc_server.add_handler(f"{PREFIX}/browser/v2/resolve", callback(browser.resolve))
    handler.osc_server.add_handler(f"{PREFIX}/native-load/v1/preview", callback(device_loads.preview))
    handler.osc_server.add_handler(f"{PREFIX}/native-load/v1/submit", callback(device_loads.submit))
    handler.osc_server.add_handler(f"{PREFIX}/native-load/v1/observe", callback(device_loads.observe))
    handler.osc_server.add_handler(f"{PREFIX}/browser-load/v1/preview", callback(device_loads.browser_preview))
    handler.osc_server.add_handler(f"{PREFIX}/live-clip/v1/observe",
                                   callback(partial(observe_live_clip, handler.song, edits.instance)))
    handler.osc_server.add_handler(f"{PREFIX}/arrangement/take-lanes", callback(partial(read_take_lanes, handler.song)))
    handler.osc_server.add_handler(f"{PREFIX}/warp/read", callback(partial(read_warp_markers, handler.song, edits._target)))
    handler.osc_server.add_handler(f"{PREFIX}/warp/edit", callback(partial(edit_warp_marker, handler.song, edits._target)))
