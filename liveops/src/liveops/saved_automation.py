"""Replace one existing Arrangement volume point in a new saved Set copy."""

from math import isfinite
import os
import re
from xml.etree import ElementTree
from xml.parsers import expat
from zlib import error as CompressionError

from .saved_set_edits import element_span, plan_id, publish_saved_copy, read_editable_set, value
from .set_save import SetSaveError, _digest, _file_identity, _paths


_VOLUME_MAX = 1.99526238
_TRACKS = {"AudioTrack", "MidiTrack"}


def _volume_lane(document, track_name):
    tracks = [track for track in document.findall("LiveSet/Tracks/*")
              if track.tag in _TRACKS and value(track, "Name/EffectiveName") == track_name]
    if len(tracks) != 1:
        raise SetSaveError("Choose one exactly named audio or MIDI track.")
    track = tracks[0]
    target = track.find("DeviceChain/Mixer/Volume/AutomationTarget")
    if target is None or not target.get("Id") or value(target, "LockEnvelope") != "0":
        raise SetSaveError("Choose a track with an unlocked Arrangement volume lane.")
    lanes = [lane for lane in track.findall("AutomationEnvelopes/Envelopes/AutomationEnvelope")
             if value(lane, "EnvelopeTarget/PointeeId") == target.get("Id")]
    if len(lanes) != 1:
        raise SetSaveError("Choose a track with one existing Arrangement volume lane.")
    lane = lanes[0]
    automation = lane.find("Automation")
    if (value(automation, "AutomationTransformViewState/IsTransformPending") != "false"
            or automation.findall("AutomationTransformViewState/TimeAndValueTransforms/*")):
        raise SetSaveError("Finish the lane's pending automation transform and save the Set.")
    events = list(automation.find("Events"))
    if any(event.tag != "FloatEvent" or event.get("Id") is None for event in events):
        raise SetSaveError("The saved volume lane contains an unsupported event.")
    return track, lane, events


def _point_at(events, start, beat, end):
    times = [float(event.attrib["Time"]) for event in events]
    if any(not isfinite(time) for time in times) or any(a >= b for a, b in zip(times, times[1:])):
        raise SetSaveError("The saved volume points must have unique ascending beats.")
    if beat not in times:
        raise SetSaveError("Choose an existing Arrangement volume point.")
    index = times.index(beat)
    if not 0 < index < len(times) - 1 or (times[index - 1], times[index + 1]) != (start, end):
        raise SetSaveError("Use the exact preceding and following volume points as range boundaries.")
    return events[index]


def _patch_point(raw, track, lane, event, gain):
    path = ("Ableton", "LiveSet", "Tracks", track.tag, "AutomationEnvelopes", "Envelopes", "AutomationEnvelope",
            "Automation", "Events", "FloatEvent")
    left, right = element_span(raw, path, {3: track.attrib["Id"], 6: lane.attrib["Id"], 9: event.attrib["Id"]})
    node = raw[left:right]
    if not node.endswith(b"/>"):
        raise SetSaveError("The volume point is not stored as a single event tag.")
    changed, count = re.subn(rb'(\sValue=")[^"]*(")', lambda match: match[1] + gain.encode() + match[2], node)
    if count != 1:
        raise SetSaveError("Could not locate the exact saved volume point value.")
    return raw[:left] + changed + raw[right:]


def edit_volume_point(root, source, destination, track_name, start, beat, end, gain, *, expected=None):
    _, source, destination = _paths(root, source, destination)
    if os.path.lexists(destination):
        raise SetSaveError("Choose a destination that does not exist.")
    if not all(map(isfinite, (start, beat, end, gain))) or not (0 <= start < beat < end and 0 <= gain <= _VOLUME_MAX):
        raise SetSaveError("Use a point inside nonnegative song beats and a linear gain between zero and 1.99526238.")
    identity = _file_identity(source)
    source_hash = _digest(source)
    raw, parsed = read_editable_set(source)
    track, lane, events = _volume_lane(parsed, track_name)
    point = _point_at(events, start, beat, end)
    before = float(point.attrib["Value"])
    if not isfinite(before) or _file_identity(source) != identity or _digest(source) != source_hash:
        raise SetSaveError("The saved point or source could not be verified.")
    plan = {"source": str(source), "destination": str(destination), "source_sha256": source_hash,
            "track": track_name, "start_beat": start, "beat": beat, "end_beat": end,
            "before_linear_gain": before, "after_linear_gain": gain, "event_id": point.attrib["Id"]}
    identifier = plan_id(plan)
    if expected is None:
        return {"status": "volume_point_preview", "id": identifier, **plan}
    if expected != identifier:
        raise SetSaveError("The saved Set or point differs from the reviewed preview.")
    saved_gain = format(gain, ".17g")
    data = _patch_point(raw, track, lane, point, saved_gain)
    desired = [event.attrib | {"Value": saved_gain} if event is point else event.attrib for event in events]

    def verify(staged):
        _, staged_lane, staged_events = _volume_lane(staged, track_name)
        if staged_lane.attrib != lane.attrib or [event.attrib for event in staged_events] != desired:
            raise SetSaveError("The staged Arrangement volume lane did not verify.")

    output_hash = publish_saved_copy(source, destination, data, source_hash, verify)
    return {"status": "volume_point_saved", "id": identifier, **plan, "destination_sha256": output_hash}


def volume_point_command(args):
    try:
        return edit_volume_point(args.root, args.source, args.destination, args.track_name, args.start_beat,
                                 args.beat, args.end_beat, args.linear_gain, expected=args.apply), 0
    except (SetSaveError, OSError, ValueError, EOFError, CompressionError, ElementTree.ParseError,
            expat.ExpatError, KeyError, TypeError, AttributeError) as error:
        return {"status": "rejected", "error": {"code": "saved_volume_point_unavailable", "message": str(error)}}, 1
