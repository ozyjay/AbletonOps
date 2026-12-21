"""Shared validation and publication for narrowly scoped saved Set copy edits."""

import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree
from xml.parsers import expat

from .set_save import SetSaveError, _digest


_MAX_XML_BYTES = 64 * 1024 * 1024
_SUPPORTED_LAYOUT = {"MajorVersion": "5", "MinorVersion": "12.0_12402", "SchemaChangeCount": "5"}
ARRANGEMENT_AUDIO = ("Ableton", "LiveSet", "Tracks", "AudioTrack", "DeviceChain",
                     "MainSequencer", "Sample", "ArrangerAutomation", "Events", "AudioClip")


def read_editable_set(path):
    with gzip.open(path, "rb") as file:
        raw = file.read(_MAX_XML_BYTES + 1)
    if len(raw) > _MAX_XML_BYTES or b"<!DOCTYPE" in raw or b"\0" in raw:
        raise SetSaveError("The saved Set exceeds the supported XML profile.")
    data = ElementTree.fromstring(raw)
    if data.tag != "Ableton" or any(data.get(key) != expected for key, expected in _SUPPORTED_LAYOUT.items()):
        raise SetSaveError("The Set does not use the supported Live 12.4 saved layout.")
    return raw, data


def value(node, path):
    item = node.find(path)
    if item is None or "Value" not in item.attrib:
        raise SetSaveError(f"The saved clip does not expose {path}.")
    return item.attrib["Value"]


def audio_track(data, track_name):
    matching = [track for track in data.findall("./LiveSet/Tracks/AudioTrack")
                if value(track, "Name/EffectiveName") == track_name]
    if len(matching) != 1:
        raise SetSaveError("Choose one exact saved audio track name.")
    return matching[0]


def arrangement_audio(data, track_name, start, end):
    track = audio_track(data, track_name)
    clips = [clip for clip in track.findall("/".join(ARRANGEMENT_AUDIO[4:]))
             if (float(value(clip, "CurrentStart")), float(value(clip, "CurrentEnd"))) == (start, end)]
    if len(clips) != 1 or track.get("Id") is None or clips[0].get("Id") is None:
        raise SetSaveError("The exact song-beat range must identify one saved Arrangement audio clip.")
    return track, clips[0]


def element_span(raw, path, ids):
    """Return the byte positions at the opening and closing tags of one named element."""
    parser = expat.ParserCreate()
    tags = []
    result = []

    def start(tag, attrs):
        tags.append((tag, attrs.get("Id")))
        if tuple(name for name, _ in tags) == path and all(tags[index][1] == identity for index, identity in ids.items()):
            result.append([parser.CurrentByteIndex])

    def end(tag):
        if len(tags) == len(path) and tag == path[-1] and result and len(result[-1]) == 1:
            result[-1].append(parser.CurrentByteIndex)
        tags.pop()

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.Parse(raw, True)
    if len(result) != 1 or len(result[0]) != 2:
        raise SetSaveError(f"Could not locate one exact saved {path[-1]} element.")
    return result[0]


def plan_id(plan):
    return sha256(json.dumps(plan, sort_keys=True, allow_nan=False).encode()).hexdigest()


def publish_saved_copy(source, destination, data, source_hash, verify):
    temporary = None
    try:
        with NamedTemporaryFile(dir=destination.parent, prefix=".saved-edit-", suffix=".part", delete=False) as file:
            temporary = Path(file.name)
            file.write(gzip.compress(data, mtime=0))
            file.flush()
            os.fsync(file.fileno())
        verified, parsed = read_editable_set(temporary)
        if verified != data or _digest(source) != source_hash:
            raise SetSaveError("The staged Set or original source did not verify.")
        verify(parsed)
        output_hash = _digest(temporary)
        os.link(temporary, destination)
        return output_hash
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
