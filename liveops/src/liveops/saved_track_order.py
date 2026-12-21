"""Reorder ordinary ungrouped tracks in a new saved Set copy."""

import os
import re
from xml.etree import ElementTree
from xml.parsers import expat
from zlib import error as CompressionError

from .saved_set_edits import element_span, plan_id, publish_saved_copy, read_editable_set, value
from .set_save import SetSaveError, _digest, _file_identity, _paths


_REGULAR = {"AudioTrack", "MidiTrack"}
_ROUTING = re.compile(r"(Audio|Midi)(In|Out)/(External(?:[/.].*)?|Main|None)")
_ROUTING_FIELDS = {"AudioInputRouting", "AudioOutputRouting", "MidiInputRouting", "MidiOutputRouting"}


def _track_inventory(document):
    tracks = document.findall("LiveSet/Tracks/*")
    if any(track.tag not in _REGULAR | {"ReturnTrack"} for track in tracks):
        raise SetSaveError("Use a Set whose track list contains audio, MIDI and return tracks.")
    regular = [track for track in tracks if track.tag in _REGULAR]
    if tracks[:len(regular)] != regular:
        raise SetSaveError("The saved return tracks must follow the audio and MIDI tracks.")
    if any(value(track, label) != "-1" for track in regular for label in ("TrackGroupId", "LinkedTrackGroupId")):
        raise SetSaveError("Unlink the ordinary tracks and save before reordering them.")
    routes = [route for route in document.iter() if route.tag in _ROUTING_FIELDS]
    if not all(_ROUTING.fullmatch(value(route, "Target")) for route in routes):
        raise SetSaveError("Use a Set with ordinary external, Main or disabled track routing.")
    inventory = [(track.tag, track.attrib["Id"], value(track, "Name/EffectiveName"), value(track, "Name/UserName"))
                 for track in tracks]
    if len({item[1] for item in inventory}) != len(inventory):
        raise SetSaveError("The saved tracks must have unique IDs.")
    return inventory, len(regular)


def _track_span(raw, track):
    tag, object_id = track[:2]
    start, end = element_span(raw, ("Ableton", "LiveSet", "Tracks", tag), {3: object_id})
    closing = f"</{tag}>".encode()
    if not raw.startswith(closing, end):
        raise SetSaveError("A saved track has an unsupported closing tag.")
    return start, end + len(closing)


def _new_names(before, after):
    original_positions = {item[1]: index for index, item in enumerate(before, 1)}
    names = []
    for index, (_, identity, label, custom) in enumerate(after, 1):
        previous = original_positions[identity]
        if index != previous and not custom:
            prefix = f"{previous}-"
            if not label.startswith(prefix):
                raise SetSaveError("A moved track's automatic name uses an unsupported position format.")
            label = f"{index}-{label.removeprefix(prefix)}"
        names.append(label)
    return names


def _move_track_bytes(raw, source, target, forward):
    start, end = _track_span(raw, source)
    target_start, target_end = _track_span(raw, target)
    if forward and end < target_end:
        between = raw[end:target_end]
        content = between.lstrip()
        separator = between[:len(between) - len(content)]
        return raw[:start] + content + separator + raw[start:end] + raw[target_end:]
    if not forward and target_start < start:
        between = raw[target_start:start]
        content = between.rstrip()
        separator = between[len(content):]
        return raw[:target_start] + raw[start:end] + separator + content + raw[end:]
    raise SetSaveError("The saved track positions changed during inspection.")


def edit_track_order(root, source, destination, track_name, position, *, expected=None):
    _, source, destination = _paths(root, source, destination)
    if os.path.lexists(destination):
        raise SetSaveError("Choose a destination that does not exist.")
    identity = _file_identity(source)
    source_hash = _digest(source)
    raw, parsed = read_editable_set(source)
    inventory, count = _track_inventory(parsed)
    matches = [index for index, item in enumerate(inventory[:count]) if item[2] == track_name]
    if len(matches) != 1 or not 1 <= position <= count:
        raise SetSaveError("Choose one exactly named ordinary track and a one-based ordinary track position.")
    old, new = matches[0], position - 1
    if old == new:
        raise SetSaveError("Choose a different final track position.")
    after = inventory[:]
    after.insert(new, after.pop(old))
    if _file_identity(source) != identity or _digest(source) != source_hash:
        raise SetSaveError("The saved source changed during inspection.")
    plan = {"source": str(source), "destination": str(destination), "source_sha256": source_hash,
            "track": track_name, "from_position": old + 1, "to_position": position,
            "before": [item[2] for item in inventory[:count]], "after": _new_names(inventory[:count], after[:count])}
    identifier = plan_id(plan)
    if expected is None:
        return {"status": "track_order_preview", "id": identifier, **plan}
    if expected != identifier:
        raise SetSaveError("The Set or track order differs from the reviewed preview.")
    data = _move_track_bytes(raw, inventory[old], inventory[new], old < new)

    def verify(staged):
        if _track_inventory(staged) != (after, count):
            raise SetSaveError("The staged track identities and order did not verify.")

    output_hash = publish_saved_copy(source, destination, data, source_hash, verify)
    return {"status": "track_order_saved", "id": identifier, **plan, "destination_sha256": output_hash}


def track_order_command(args):
    try:
        return edit_track_order(args.root, args.source, args.destination, args.track_name,
                                args.to_position, expected=args.apply), 0
    except (SetSaveError, OSError, ValueError, EOFError, CompressionError, ElementTree.ParseError,
            expat.ExpatError, KeyError) as error:
        return {"status": "rejected", "error": {"code": "saved_track_order_unavailable", "message": str(error)}}, 1
