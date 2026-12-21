"""Publish a copy of a saved Set with one unwarped Arrangement clip's fades edited."""

import gzip
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree
from xml.parsers import expat
from zlib import error as CompressionError

from .set_save import SetSaveError, _digest, _file_identity, _paths


_MAX_XML_BYTES = 64 * 1024 * 1024
_CLIP_PATH = ("DeviceChain", "MainSequencer", "Sample", "ArrangerAutomation", "Events", "AudioClip")
_FADE_PATH = ("Ableton", "LiveSet", "Tracks", "AudioTrack", *_CLIP_PATH, "Fades")
_SUPPORTED_LAYOUT = {"MajorVersion": "5", "MinorVersion": "12.0_12402", "SchemaChangeCount": "5"}


def _read_xml(path):
    with gzip.open(path, "rb") as file:
        raw = file.read(_MAX_XML_BYTES + 1)
    if len(raw) > _MAX_XML_BYTES or b"<!DOCTYPE" in raw or b"\0" in raw:
        raise SetSaveError("The saved Set exceeds the supported XML profile.")
    data = ElementTree.fromstring(raw)
    if data.tag != "Ableton" or any(data.get(key) != expected for key, expected in _SUPPORTED_LAYOUT.items()):
        raise SetSaveError("The Set does not use the supported Live 12.4 saved layout.")
    return raw, data


def _value(node, path):
    item = node.find(path)
    if item is None or "Value" not in item.attrib:
        raise SetSaveError(f"The saved clip does not expose {path}.")
    return item.attrib["Value"]


def _audio_clip(data, track_name, start, end):
    matching = [track for track in data.findall("./LiveSet/Tracks/AudioTrack")
                if _value(track, "Name/EffectiveName") == track_name]
    if len(matching) != 1:
        raise SetSaveError("Choose one exact saved audio track name.")
    track = matching[0]
    clips = [clip for clip in track.findall("/".join(_CLIP_PATH))
             if (float(_value(clip, "CurrentStart")), float(_value(clip, "CurrentEnd"))) == (start, end)]
    if len(clips) != 1 or track.get("Id") is None or clips[0].get("Id") is None:
        raise SetSaveError("The exact song-beat range must identify one saved Arrangement audio clip.")
    return track, clips[0]


def _fade_span(raw, track_id, clip_id):
    parser = expat.ParserCreate()
    tags = []
    matches = []

    def start(tag, attrs):
        tags.append((tag, attrs.get("Id")))
        if tuple(name for name, _ in tags) == _FADE_PATH and tags[3][1] == track_id and tags[-2][1] == clip_id:
            matches.append([parser.CurrentByteIndex])

    def end(tag):
        if tag == "Fades" and matches and len(matches[-1]) == 1:
            matches[-1].append(parser.CurrentByteIndex)
        tags.pop()

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.Parse(raw, True)
    if len(matches) != 1 or len(matches[0]) != 2:
        raise SetSaveError("The exact saved fade fields could not be located.")
    return matches[0]


def _fade_values(clip, requested):
    if (_value(clip, "IsWarped") != "false" or _value(clip, "Loop/LoopOn") != "false"
            or _value(clip, "Fades/ClipFadesAreInitialized") != "true" or _value(clip, "Fades/CrossfadeInState") != "0"):
        raise SetSaveError("Choose an unlooped, unwarped Arrangement audio clip with initialized fades and no crossfade.")
    duration = float(_value(clip, "Loop/OutMarker")) - float(_value(clip, "Loop/StartRelative"))
    before = {side: float(_value(clip, f"Fades/Fade{side}Length")) for side in ("In", "Out")}
    after = before | requested
    if (not all(isfinite(value) and value >= 0 for value in (*before.values(), *after.values()))
            or not isfinite(duration) or duration <= 0 or sum(after.values()) > duration):
        raise SetSaveError("Use nonnegative fades whose total fits inside the unwarped source region.")
    return before, after


def _edit_fade_xml(raw, track, clip, requested):
    start, end = _fade_span(raw, track.attrib["Id"], clip.attrib["Id"])
    fields = raw[start:end]
    for side, value in requested.items():
        changes = {f"Fade{side}Length": format(value, ".17g"), f"IsDefaultFade{side}": "false"}
        for tag, replacement in changes.items():
            pattern = rb'(<%s\s+Value=")[^"]*("\s*/>)' % tag.encode()
            fields, count = re.subn(pattern, lambda match: match[1] + replacement.encode() + match[2], fields)
            if count != 1:
                raise SetSaveError(f"Could not update exactly one saved {tag} field.")
    return raw[:start] + fields + raw[end:]


def edit_saved_fade(root, source, destination, track_name, start, end, fade_in=None, fade_out=None, *, expected=None):
    _, source, destination = _paths(root, source, destination)
    identity = _file_identity(source)
    source_hash = _digest(source)
    if os.path.lexists(destination):
        raise SetSaveError("Choose a destination that does not exist.")
    if not all(isfinite(value) for value in (start, end)) or not 0 <= start < end:
        raise SetSaveError("Supply the exact nonnegative Arrangement clip bounds in song beats.")
    requested = {side: value for side, value in (("In", fade_in), ("Out", fade_out)) if value is not None}
    if not requested:
        raise SetSaveError("Supply at least one fade duration in seconds.")
    raw, parsed = _read_xml(source)
    if _file_identity(source) != identity or _digest(source) != source_hash:
        raise SetSaveError("The saved source changed during the preview.")
    track, clip = _audio_clip(parsed, track_name, start, end)
    before, after = _fade_values(clip, requested)
    plan = {"source": str(source), "destination": str(destination), "source_sha256": source_hash,
            "track": track_name, "start_beat": start, "end_beat": end, "before_seconds": before, "after_seconds": after}
    identifier = sha256(json.dumps(plan, sort_keys=True, allow_nan=False).encode()).hexdigest()
    if expected is None:
        return {"status": "fade_preview", "id": identifier, **plan}
    if expected != identifier:
        raise SetSaveError("The saved Set or requested fade differs from the reviewed preview.")
    data = _edit_fade_xml(raw, track, clip, requested)
    return _publish(source, destination, data, {"id": identifier, **plan})


def _publish(source, destination, data, plan):
    temporary = None
    try:
        with NamedTemporaryFile(dir=destination.parent, prefix=".fade-", suffix=".part", delete=False) as file:
            temporary = Path(file.name)
            file.write(gzip.compress(data, mtime=0))
            file.flush()
            os.fsync(file.fileno())
        verified, parsed = _read_xml(temporary)
        _, clip = _audio_clip(parsed, plan["track"], plan["start_beat"], plan["end_beat"])
        before, _ = _fade_values(clip, {})
        if verified != data or before != plan["after_seconds"] or _digest(source) != plan["source_sha256"]:
            raise SetSaveError("The staged Set or original source did not verify.")
        output_hash = _digest(temporary)
        os.link(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {"status": "fade_saved", **plan, "destination_sha256": output_hash}


def fade_command(args):
    try:
        return edit_saved_fade(args.root, args.source, args.destination, args.track_name, args.start_beat,
                               args.end_beat, args.fade_in_seconds, args.fade_out_seconds, expected=args.apply), 0
    except (SetSaveError, OSError, ValueError, EOFError, CompressionError, ElementTree.ParseError, expat.ExpatError) as error:
        return {"status": "rejected", "error": {"code": "saved_fade_unavailable", "message": str(error)}}, 1
