"""Client and staging support for the optional LiveControl Remote Script hook."""

import json
from pathlib import Path
import secrets
from shutil import copytree, ignore_patterns

from ..backend import ExtendedMidi, ExtendedNote, is_flag, is_number
from ..errors import LiveControlError
from ..notes import Note
from .remote_script_browser import PROTOCOL
from .remote_script_common import PREFIX, REGION_FIELDS
from .remote_script_discovery import PAGE_LIMIT, PROTOCOL as DISCOVERY_PROTOCOL, SCOPES as DISCOVERY_SCOPES


def request_extension(connection, operation, *arguments):
    request = secrets.randbits(30)
    address = f"{PREFIX}/{operation}"
    try:
        reply = connection.request(address, request, json.dumps(arguments, allow_nan=False), echo=(request,))
    except LiveControlError as error:
        if error.code != "timeout":
            raise
        raise LiveControlError("extension_timeout", "No reply from the LiveControl hook. Check its installation in Live.") from error
    if len(reply) == 2 and isinstance(reply[1], str):
        status, payload = reply
        if status == "rejected":
            raise LiveControlError("extension_rejected", payload)
        if status == "unknown":
            raise LiveControlError("extension_error", payload or "The Live hook reported an error.")
        if status == "ok":
            try:
                return json.loads(payload)
            except ValueError:
                pass
    raise LiveControlError("unexpected_reply", f"Unexpected LiveControl hook response to {operation}.")


def _browser_entry(entry):
    if not isinstance(entry, dict) or set(entry) != {"name", "folder", "loadable_hint", "uri_fingerprint"}:
        return False
    fingerprint = entry["uri_fingerprint"]
    return (isinstance(entry["name"], str)
            and all(type(entry[key]) in (bool, type(None)) for key in ("folder", "loadable_hint"))
            and (fingerprint is None or isinstance(fingerprint, str) and len(fingerprint) == 64))


def _browser_scope(report, scope, positions, limit):
    coverage, reason = report["coverage"], report["reason"]
    parents, items = report["parents"], report["items"]
    if (not isinstance(items, list) or len(items) > limit or not all(map(_browser_entry, items))
            or (report["scope"], report["positions"]) != (scope, list(positions))):
        return False
    if (not isinstance(parents, list) or len(parents) > len(positions) or not all(map(_browser_entry, parents))
            or (len(parents) < len(positions) and (items or coverage == "complete"))):
        return False
    if coverage == "complete":
        return reason is None
    return coverage in ("partial", "unsupported", "unavailable") and isinstance(reason, str) and bool(reason)


def browser_observation(connection, scope, limit, positions):
    try:
        report = request_extension(connection, "browser/v1/probe", scope, limit, positions)
    except LiveControlError as error:
        missing = error.code == "abletonosc_error" and "Unknown OSC address:" in str(error)
        if error.code != "extension_timeout" and not missing:
            raise
        raise LiveControlError("extension_unavailable", "No Browser probe reply. Check the staged hook and Live.") from error
    version = report.get("protocol") if isinstance(report, dict) else None
    if type(version) is int and version != PROTOCOL:
        raise LiveControlError("extension_unavailable", "The staged hook uses a different Browser probe protocol.")
    try:
        valid = (type(version) is int
                 and isinstance(report["session"], str) and bool(report["session"])
                 and is_number(report["host_ms"]) and report["host_ms"] >= 0
                 and _browser_scope(report, scope, positions, limit))
    except (KeyError, TypeError, ValueError):
        valid = False
    if not valid:
        raise LiveControlError("unexpected_reply", "The hook returned an invalid Browser observation.")
    return report


def _opaque(value, length):
    return isinstance(value, str) and len(value) == length and all(char in "0123456789abcdef" for char in value)


def _discovery_item(item):
    return (isinstance(item, dict) and _opaque(item.get("id"), 64)
            and isinstance(item.get("name"), str) and type(item.get("has_exact_reference")) is bool
            and "folder" in item and type(item["folder"]) in (bool, type(None))
            and "source_key" in item and (item["source_key"] is None or _opaque(item["source_key"], 64))
            and item.get("installation") == item.get("loadability") == "unknown")


def _discovery_page(report, scope, limit, cursor):
    items, continuation = report.get("items"), report.get("cursor")
    coverage, reason, offset = report.get("coverage"), report.get("reason"), report.get("offset")
    if (not isinstance(items, list) or len(items) > (limit or PAGE_LIMIT) or not all(map(_discovery_item, items))
            or len({item["id"] for item in items}) != len(items)
            or type(offset) is not int or (offset <= 0 if cursor else offset != 0)
            or (scope is not None and report["scope"] != scope) or "cursor" not in report):
        return False
    if continuation is not None:
        return _opaque(continuation, 64) and continuation != cursor and coverage == "partial" and reason == "more_pages"
    if coverage == "complete":
        return reason is None
    return coverage in ("partial", "unsupported", "unavailable") and isinstance(reason, str) and reason != "more_pages"


def browser_discovery(connection, operation, *arguments):
    try:
        report = request_extension(connection, f"browser/v2/{operation}", *arguments)
    except LiveControlError as error:
        if error.code == "abletonosc_error" and "Unknown OSC address:" in str(error):
            raise LiveControlError("extension_unavailable", "Stage the Browser discovery hook and reload Live.") from error
        raise
    if not (isinstance(report, dict) and type(report.get("protocol")) is int
            and report["protocol"] == DISCOVERY_PROTOCOL and _opaque(report.get("generation"), 32)
            and _opaque(report.get("observation"), 64)
            and report.get("scope") in DISCOVERY_SCOPES):
        raise LiveControlError("unexpected_reply", "The hook returned an invalid Browser discovery identity.")
    if operation == "page":
        scope, limit, _, cursor, generation = arguments
        valid = (_discovery_page(report, scope, limit, cursor)
                 and (generation is None or report["generation"] == generation))
    else:
        item = report.get("item")
        valid = _discovery_item(item) and item["id"] == arguments[0] and item["has_exact_reference"]
    if not valid:
        raise LiveControlError("unexpected_reply", "The hook returned an invalid Browser discovery response.")
    return report


def _extended_note(row):
    note_id, pitch, start, duration, velocity, mute, probability, deviation, release = row
    if (type(note_id) is not int or type(pitch) is not int or not 0 <= pitch <= 127
            or not all(map(is_number, (start, duration, velocity, probability, deviation, release)))
            or not is_flag(mute)):
        raise ValueError("Invalid extended MIDI fields.")
    return ExtendedNote(note_id, Note(pitch, start, duration, velocity, bool(mute)), probability, deviation, release)


def extended_midi(data):
    try:
        target, revision, length = data["target"], data["revision"], data["length_beats"]
        bounds = data["bounds"]
        notes = tuple(map(_extended_note, data["notes"]))
        if (not all(isinstance(value, str) and value for value in (target, revision))
                or not is_number(length) or length <= 0 or not is_flag(bounds["looping"])
                or not all(is_number(bounds[field]) for field in REGION_FIELDS[:-1])
                or len({note.note_id for note in notes}) != len(notes)):
            raise ValueError("Invalid MIDI snapshot fields.")
        return ExtendedMidi(target, revision, length, bounds, notes)
    except (KeyError, TypeError, ValueError) as error:
        raise LiveControlError("unexpected_reply", "The hook returned an invalid MIDI snapshot.") from error


def _staged_sources(source):
    song = Path("abletonosc/song.py")
    hook = Path("abletonosc/abletonops_livecontrol.py")
    manager = Path("manager.py")
    register = "register_abletonops_livecontrol"
    for relative in (song, manager):
        if (source / relative).resolve() != source / relative:
            raise ValueError("The source handler and manager must be regular files.")
    song_text = (source / song).read_text(encoding="utf-8")
    manager_text = (source / manager).read_text(encoding="utf-8")
    imports = "from .handler import AbletonOSCHandler"
    anchor = '        self.osc_server.add_handler("/live/song/get/track_names", song_get_track_names)'
    if register in song_text or song_text.count(imports) != 1 or song_text.count(anchor) != 1:
        raise ValueError("Use the supported AbletonOSC Song handler before adding the LiveControl hook.")
    song_text = song_text.replace(imports, f"{imports}\nfrom .abletonops_livecontrol import register as {register}")
    song_text = song_text.replace(anchor, f"{anchor}\n        {register}(self)")
    default_server = "self.osc_server = abletonosc.OSCServer()"
    local_server = 'self.osc_server = abletonosc.OSCServer(local_addr=("127.0.0.1", abletonosc.OSC_LISTEN_PORT))'
    if manager_text.count(default_server) + manager_text.count(local_server) != 1:
        raise ValueError("The source server initialization differs from the supported AbletonOSC layout.")
    files = {song: song_text, manager: manager_text.replace(default_server, local_server)}
    scripts = {hook: "remote_script.py"}
    scripts.update({song.parent / name: name for name in
                    ("remote_script_common.py", "remote_script_arrangement.py", "remote_script_browser.py", "remote_script_capture.py",
                     "remote_script_discovery.py", "remote_script_envelope.py",
                     "remote_script_device_load.py", "remote_script_groove.py", "remote_script_live_clip.py", "remote_script_phrase.py",
                     "remote_script_structure.py", "remote_script_warp.py")})
    for relative, name in scripts.items():
        if (source / relative).exists() or (source / relative).is_symlink():
            raise ValueError("The source already contains LiveControl hook files.")
        files[relative] = Path(__file__).with_name(name).read_text(encoding="utf-8")
    return files


def stage_extension(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination.exists() or destination.is_relative_to(source):
        raise LiveControlError("stage_destination", "Choose a new staging directory outside the source folder.")
    try:
        files = _staged_sources(source)
        for relative, contents in files.items():
            compile(contents, str(relative), "exec")
        copytree(source, destination, symlinks=True, ignore=ignore_patterns("__pycache__", ".git", "logs"))
        for relative, contents in files.items():
            (destination / relative).write_text(contents, encoding="utf-8")
    except (OSError, SyntaxError, ValueError) as error:
        raise LiveControlError("stage_failed", f"Could not stage the LiveControl hook. {error}") from error
    return {"status": "staged", "source": str(source), "destination": str(destination)}
