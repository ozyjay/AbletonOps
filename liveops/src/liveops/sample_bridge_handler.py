"""Optional AbletonOSC hook, copied into its abletonosc package at setup."""

import os


IDENTITY = "/live/abletonops/identity"
LOAD = "/live/abletonops/load_sample"
VERSION = "1"


def _same_path(first, second):
    return bool(first and second) and os.path.normcase(os.path.normpath(first)) == os.path.normcase(os.path.normpath(second))


def _target(song, set_path, track_index, track_name, scene_index, sample):
    if not _same_path(song.file_path, set_path):
        raise ValueError("The current saved Set differs from the reviewed path.")
    tracks = song.tracks
    if (not 0 <= track_index < len(tracks) or tracks[track_index].name != track_name
            or sum(track.name == track_name for track in tracks) != 1):
        raise ValueError("The reviewed track changed or is ambiguous.")
    track = tracks[track_index]
    if not track.has_audio_input or track.has_midi_input or track.is_frozen:
        raise ValueError("The destination must be an unfrozen audio track.")
    if not 0 <= scene_index < len(track.clip_slots):
        raise ValueError("The reviewed scene is no longer available.")
    slot = track.clip_slots[scene_index]
    if slot.has_clip or slot.is_group_slot:
        raise ValueError("The destination must be an empty audio slot.")
    if not os.path.isabs(sample) or not os.path.isfile(sample):
        raise ValueError("The reviewed sample is unavailable.")
    if not callable(getattr(slot, "create_audio_clip", None)):
        raise ValueError("This Live build does not expose audio clip creation to the Remote Script.")
    return slot


def register(handler):
    if handler.osc_server._local_addr[0] != "127.0.0.1":
        raise RuntimeError("The AbletonOps sample bridge requires a loopback-only OSC server.")
    attempted = set()

    def identity(_):
        return VERSION, handler.song.file_path

    def load(params):
        try:
            plan_id, set_path, track, track_name, scene, sample = params
            if (not isinstance(plan_id, str) or len(plan_id) != 64
                    or any(char not in "0123456789abcdef" for char in plan_id)
                    or type(track) is not int or type(scene) is not int):
                raise ValueError("Invalid sample load request.")
            if plan_id in attempted:
                raise ValueError("This sample plan already attempted dispatch. Read back the slot.")
            slot = _target(handler.song, set_path, track, track_name, scene, sample)
        except Exception as error:
            return "rejected", str(error)
        attempted.add(plan_id)
        try:
            slot.create_audio_clip(sample)
        except Exception as error:
            return "dispatch_unknown", str(error)
        return "submitted", ""

    handler.osc_server.add_handler(IDENTITY, identity)
    handler.osc_server.add_handler(LOAD, load)
