"""Read exact source and Session destination evidence for a Windows Live Clip drop."""

from itertools import islice
from pathlib import PureWindowsPath
import sys
from time import monotonic
from urllib.parse import unquote

from .remote_script_common import REGION_FIELDS, Rejected, at, digest, note_record, object_id


BROWSER_CATEGORIES = {"all", "sounds", "drums", "instruments", "audio effects", "midi effects", "modulators",
                      "max for live", "plug-ins", "clips", "samples", "grooves", "tunings", "templates",
                      "favorites", "packs", "splice", "cloud", "push", "user library", "current project"}


def _qualified_application():
    from Live import Application

    app = Application.get_application()
    version = (app.get_major_version(), app.get_minor_version(), app.get_bugfix_version())
    if sys.platform != "win32" or version != (12, 4, 17):
        raise Rejected("Live Clip imports require Windows Live 12.4.17.")
    return app


def _browser_source(browser, path):
    asset = PureWindowsPath(path)
    if not asset.is_absolute() or asset.suffix.casefold() != ".alc":
        raise Rejected("Supply the absolute path of a Live Clip in a Browser Place.")
    if browser.hotswap_target is not None:
        raise Rejected("Leave Browser Hot-Swap mode before importing a Live Clip.")
    deadline = monotonic() + 0.04
    places = list(islice(browser.user_folders, 65))
    if len(places) > 64:
        raise Rejected("The Live Browser Places exceed the observation budget.")
    matches = [place for place in places if place.uri.startswith("userfolder:")
               and PureWindowsPath(unquote(place.uri.removeprefix("userfolder:"))) == asset.parent]
    if len(matches) != 1 or sum(place.name == matches[0].name for place in places) != 1:
        raise Rejected("Add the clip's containing folder as one uniquely named Live Browser Place.")
    place = matches[0]
    if place.name.casefold() in BROWSER_CATEGORIES:
        raise Rejected("Choose a Browser Place whose name differs from Live's built-in categories.")
    items = []
    for count, item in enumerate(place.children):
        if count >= 256 or monotonic() >= deadline:
            raise Rejected("The Live Clip's Browser folder exceeds the observation budget.")
        if item.name == asset.name:
            items.append(item)
    if monotonic() >= deadline or len(items) != 1 or not items[0].is_loadable or items[0].is_folder:
        raise Rejected("The exact Live Clip is missing or ambiguous in the prepared Browser Place.")
    return {"place": place.name, "file": asset.name, "identity": digest([place.uri, items[0].uri])}


def _track_state(track, excluded_slot):
    arrangement = () if track.is_foldable else track.arrangement_clips
    if len(track.devices) > 64 or len(arrangement) > 1024:
        raise Rejected("A track exceeds the Live Clip observation budget.")
    return [object_id(track), track.name, [object_id(device) for device in track.devices],
            [[object_id(slot), object_id(slot.clip) if slot != excluded_slot and slot.has_clip else None]
             for slot in track.clip_slots],
            [object_id(clip) for clip in arrangement]]


def _device_chain(track):
    if len(track.devices) > 32:
        raise Rejected("The destination chain exceeds the observation budget.")
    return [[device.class_name, device.name] for device in track.devices]


def _clip_readback(clip):
    if clip is None:
        return None
    bounds = {field: getattr(clip, field) for field in REGION_FIELDS}
    if not clip.is_midi_clip and clip.is_audio_clip:
        fields = ("file_path", "sample_length", "warping", "pitch_coarse", "pitch_fine")
        return {"name": clip.name, "bounds": bounds, "audio": {key: getattr(clip, key) for key in fields},
                "gain": clip.gain}
    if not clip.is_midi_clip:
        return None
    notes = clip.get_all_notes_extended()
    if len(notes) > 512:
        raise Rejected("The imported clip exceeds the MIDI read-back budget.")
    return {"name": clip.name, "length_beats": clip.length,
            "bounds": bounds,
            "notes": sorted(note_record(note)[1:] for note in notes)}


def observe_live_clip(song, instance, path, track_index, scene_index, read_back, kind="midi"):
    app = _qualified_application()
    tracks = tuple(song.tracks)
    if len(tracks) > 64 or len(song.scenes) > 128 or len(song.return_tracks) > 32:
        raise Rejected("The Set exceeds the Live Clip observation budget.")
    if song.is_playing or song.record_mode or song.session_record or not app.view.is_view_visible("Session"):
        raise Rejected("Stop playback and recording and show Session View.")
    track = at(tracks, track_index, "track")
    slot = at(track.clip_slots, scene_index, "scene")
    matches = kind == "midi" and track.has_midi_input or kind == "audio" and track.has_audio_input
    if track.is_frozen or track.is_foldable or track.group_track is not None or not matches:
        raise Rejected(f"Choose an unfrozen, ungrouped Session {kind.upper()} track.")
    armed = [object_id(item) for item in tracks if item.can_be_armed and item.arm]
    if not read_back and (armed or track.devices or track.arrangement_clips or any(item.has_clip for item in track.clip_slots)):
        raise Rejected(f"Choose a completely blank {kind.upper()} track, and disarm all tracks.")
    names = [item.name for item in tracks]
    if names.count(track.name) != 1:
        raise Rejected("Choose a uniquely named destination track.")

    layout = [_track_state(item, slot if item == track else None) for item in tracks]
    # Live can rename a blank track as its instrument arrives. Its object ID
    # and every non-destination slot stay part of the layout comparison.
    layout[track_index][1:3] = [None, None]
    other_chains = [[object_id(item), [object_id(device) for device in item.devices]]
                    for item in (*song.return_tracks, song.master_track)]
    return {"path": song.file_path, "session": instance, "track": track.name,
            "track_index": track_index + 1, "scene": scene_index + 1,
            "layout": digest([[(object_id(item), item.name) for item in song.scenes], layout, other_chains]),
            "other_armed": [identity for identity in armed if identity != object_id(track)],
            "target_armed": object_id(track) in armed,
            "source": None if read_back else _browser_source(app.browser, path),
            "occupied": slot.has_clip, "devices": _device_chain(track),
            "clip": _clip_readback(slot.clip) if read_back and slot.has_clip else None}
