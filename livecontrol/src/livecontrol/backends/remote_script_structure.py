"""Inspect Live resources that aren't addressed by the stock OSC track list."""

from .remote_script_common import at, object_id


def read_structure(song):
    tracks = list(song.tracks)
    positions = {object_id(track): index for index, track in enumerate(tracks, start=1)}
    ordinary = []
    for index, track in enumerate(tracks, start=1):
        group = track.group_track
        ordinary.append({"track_index": index, "name": track.name, "is_group": bool(track.is_foldable),
                         "group_track_index": positions.get(object_id(group)) if group is not None else None})
    return {"tracks": ordinary,
            "returns": [{"return_index": index, "name": track.name}
                        for index, track in enumerate(song.return_tracks, start=1)],
            "master": {"name": song.master_track.name}}


def _clip_summary(clip):
    return {"name": clip.name, "start_beat": clip.start_time, "end_beat": clip.end_time,
            "type": "audio" if clip.is_audio_clip else "midi",
            "file_path": clip.file_path if clip.is_audio_clip else None,
            "start_marker": clip.start_marker, "end_marker": clip.end_marker,
            "marker_time_basis": "seconds" if clip.is_audio_clip and not clip.warping else "clip_beats"}


def read_take_lanes(song, track_index):
    track = at(song.tracks, track_index, "track")
    return {"track_index": track_index + 1, "track": track.name,
            "main_clips": [_clip_summary(clip) for clip in track.arrangement_clips],
            "lanes": [{"lane": index, "name": lane.name, "clips": [_clip_summary(clip) for clip in lane.arrangement_clips]}
                      for index, lane in enumerate(track.take_lanes, start=1)]}
