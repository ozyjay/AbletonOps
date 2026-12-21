"""Read the MIDI and top-level rack expectations from a local Live Clip."""

import gzip
from hashlib import sha256
from io import BytesIO
import math
from xml.etree import ElementTree
from zlib import error as CompressionError

from .load_plan import LoadPlanError


MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_XML_BYTES = 32 * 1024 * 1024
RACKS = {"DrumGroupDevice", "InstrumentGroupDevice", "MidiEffectGroupDevice", "AudioEffectGroupDevice"}


def _value(parent, field):
    return parent.find(field).attrib["Value"]


def _number(value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("Non-finite Live Clip number.")
    return value


def _boolean(value):
    if value not in ("true", "false"):
        raise ValueError("Invalid Live Clip Boolean.")
    return value == "true"


def _notes(clip):
    notes = []
    for key_track in clip.findall("./Notes/KeyTracks/KeyTrack"):
        pitch = int(_value(key_track, "MidiKey"))
        for event in key_track.findall("./Notes/MidiNoteEvent"):
            note = event.attrib
            notes.append([pitch, _number(note["Time"]), _number(note["Duration"]), _number(note["Velocity"]),
                          not _boolean(note.get("IsEnabled", "true")), _number(note.get("Probability", 1)),
                          _number(note.get("VelocityDeviation", 0)), _number(note["OffVelocity"])])
            if len(notes) > 512:
                raise LoadPlanError("Live Clip import supports up to 512 MIDI notes.")
    if len(notes) != len(clip.findall(".//MidiNoteEvent")):
        raise ValueError("Unexpected MIDI note representation.")
    return sorted(notes)


def _expectation(document):
    tracks = list(document.find("./LiveSet/Tracks"))
    if len(tracks) != 1 or tracks[0].tag != "MidiTrack":
        raise LoadPlanError("Live Clip import requires a single-track MIDI Live Clip.")
    track = tracks[0]
    clips = track.findall(".//MidiClip")
    if len(clips) != 1 or track.find(".//AudioClip") is not None:
        raise LoadPlanError("Live Clip import requires exactly one MIDI clip.")
    clip = clips[0]
    loop = clip.find("Loop")
    start, end = _number(_value(clip, "CurrentStart")), _number(_value(clip, "CurrentEnd"))
    loop_start, loop_end = _number(_value(loop, "LoopStart")), _number(_value(loop, "LoopEnd"))
    if (start != 0 or loop_start != 0 or loop_end != end or end <= 0
            or _number(_value(loop, "StartRelative")) != 0 or _number(_value(loop, "OutMarker")) != end
            or not _boolean(_value(loop, "LoopOn"))):
        raise LoadPlanError("Live Clip import requires a zero-based loop matching the playback markers.")
    chain = track.find("./DeviceChain/DeviceChain/Devices")
    devices = [[device.tag, _value(device, "UserName")] for device in chain]
    if any(kind not in RACKS or not name for kind, name in devices) or len(devices) > 1:
        raise LoadPlanError("Live Clip import supports an empty chain or one named top-level native rack.")
    return {"name": _value(clip, "Name"), "length_beats": end,
            "bounds": {"start_marker": start, "end_marker": end, "loop_start": loop_start,
                       "loop_end": loop_end, "looping": True},
            "notes": _notes(clip), "devices": devices}


def live_clip_file(path):
    """Return the fingerprint and musical expectations from the same file bytes."""
    try:
        with path.open("rb") as stream:
            encoded = stream.read(MAX_FILE_BYTES + 1)
        if len(encoded) > MAX_FILE_BYTES:
            raise LoadPlanError("The compressed Live Clip exceeds the import size budget.")
        with gzip.GzipFile(fileobj=BytesIO(encoded)) as stream:
            decoded = stream.read(MAX_XML_BYTES + 1)
        if len(decoded) > MAX_XML_BYTES:
            raise LoadPlanError("The expanded Live Clip exceeds the import size budget.")
        # Accommodate Live's UTF-8 XML and exclude custom entities.
        xml = decoded.decode("utf-8-sig")
        if "<!DOCTYPE" in xml or "<!ENTITY" in xml:
            raise ValueError("Unexpected Live Clip XML declaration.")
        document = ElementTree.fromstring(xml)
        if document.tag != "Ableton" or document.attrib["MajorVersion"] != "5":
            raise ValueError("Unexpected Live Clip format.")
        return sha256(encoded).hexdigest(), _expectation(document)
    except (OSError, EOFError, CompressionError, ElementTree.ParseError, AttributeError, KeyError, TypeError,
            ValueError) as error:
        raise LoadPlanError("The indexed file is not a readable, supported MIDI Live Clip.") from error
