"""Publish a copy of a saved Set with one unwarped Arrangement clip's fades edited."""

from math import isfinite
import os
import re
from xml.etree import ElementTree
from xml.parsers import expat
from zlib import error as CompressionError

from .set_save import SetSaveError, _digest, _file_identity, _paths
from .saved_set_edits import ARRANGEMENT_AUDIO, arrangement_audio, element_span, plan_id, publish_saved_copy, read_editable_set, value


def _fade_values(clip, requested):
    if (value(clip, "IsWarped") != "false" or value(clip, "Loop/LoopOn") != "false"
            or value(clip, "Fades/ClipFadesAreInitialized") != "true" or value(clip, "Fades/CrossfadeInState") != "0"):
        raise SetSaveError("Choose an unlooped, unwarped Arrangement audio clip with initialized fades and no crossfade.")
    duration = float(value(clip, "Loop/OutMarker")) - float(value(clip, "Loop/StartRelative"))
    before = {side: float(value(clip, f"Fades/Fade{side}Length")) for side in ("In", "Out")}
    after = before | requested
    if (not all(isfinite(value) and value >= 0 for value in (*before.values(), *after.values()))
            or not isfinite(duration) or duration <= 0 or sum(after.values()) > duration):
        raise SetSaveError("Use nonnegative fades whose total fits inside the unwarped source region.")
    return before, after


def _edit_fade_xml(raw, track, clip, requested):
    start, end = element_span(raw, (*ARRANGEMENT_AUDIO, "Fades"), {3: track.attrib["Id"], -2: clip.attrib["Id"]})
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
    raw, parsed = read_editable_set(source)
    if _file_identity(source) != identity or _digest(source) != source_hash:
        raise SetSaveError("The saved source changed during the preview.")
    track, clip = arrangement_audio(parsed, track_name, start, end)
    before, after = _fade_values(clip, requested)
    plan = {"source": str(source), "destination": str(destination), "source_sha256": source_hash,
            "track": track_name, "start_beat": start, "end_beat": end, "before_seconds": before, "after_seconds": after}
    identifier = plan_id(plan)
    if expected is None:
        return {"status": "fade_preview", "id": identifier, **plan}
    if expected != identifier:
        raise SetSaveError("The saved Set or requested fade differs from the reviewed preview.")
    data = _edit_fade_xml(raw, track, clip, requested)

    def verify(edited_set):
        _, staged = arrangement_audio(edited_set, track_name, start, end)
        if _fade_values(staged, {})[0] != after:
            raise SetSaveError("The staged fade lengths did not verify.")

    output_hash = publish_saved_copy(source, destination, data, source_hash, verify)
    return {"status": "fade_saved", "id": identifier, **plan, "destination_sha256": output_hash}


def fade_command(args):
    try:
        return edit_saved_fade(args.root, args.source, args.destination, args.track_name, args.start_beat,
                               args.end_beat, args.fade_in_seconds, args.fade_out_seconds, expected=args.apply), 0
    except (SetSaveError, OSError, ValueError, EOFError, CompressionError, ElementTree.ParseError, expat.ExpatError) as error:
        return {"status": "rejected", "error": {"code": "saved_fade_unavailable", "message": str(error)}}, 1
