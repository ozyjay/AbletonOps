import argparse
import json
import math
from pathlib import Path
import sys

from . import __version__
from .backend import BackendFactory
from .backends import open_backend
from .backends.abletonosc_extensions import stage_extension
from .backends.remote_script_browser import DEPTH as BROWSER_DEPTH
from .backends.remote_script_browser import LIMIT as BROWSER_LIMIT
from .backends.remote_script_browser import SCOPES as BROWSER_SCOPES
from .backends.remote_script_discovery import PAGE_LIMIT, SCOPES as DISCOVERY_SCOPES
from .capabilities import report
from .delivery import export_midi, inspect_stems
from .device_insert import apply_insert, plan_insert, reviewed_preview, verify_insert
from .errors import LiveControlError
from .notes import TRANSFORMS, load_clip, transform
from .timing import bar_beats, timeline
from .session import Session, TRACK_FIELDS, LAUNCH_FIELDS, AUDIO_FIELDS


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise LiveControlError("usage", message)


def add_track_selector(command):
    selector = command.add_mutually_exclusive_group(required=True)
    selector.add_argument("--track", help="exact Session track name")
    selector.add_argument("--track-index", dest="track", type=int, help="one-based Session track position")


def json_scalar(value):
    try:
        parsed = json.loads(value)
    except ValueError:
        return value
    if type(parsed) in (str, int, float, bool):
        return parsed
    raise argparse.ArgumentTypeError("expected a string, number, or boolean")


def add_set_commands(commands):
    groups = {
        "song": ("read", "selection", "structure", "recording", "capture-midi", "capture-session", "restore-automation", "grooves"),
        "transport": ("status", "play", "stop", "seek", "loop", "launch-scene"),
        "track": ("read", "set", "send", "routing", "route", "stop-clips", "create", "duplicate", "delete"),
        "scene": ("read", "set", "create", "duplicate", "delete"),
        "device": ("list", "tree", "parameters", "set", "move"),
        "arrangement": ("list", "locators", "rename-locator", "add-locator", "delete-locator", "place-scenes",
                        "duplicate-section", "move-clip", "trim-clip", "take-lanes"),
        "mix": ("snapshot", "diff", "recall"),
    }
    for group, names in groups.items():
        actions = commands.add_parser(group).add_subparsers(dest="action", required=True)
        for name in names:
            action = actions.add_parser(name)
            action.add_argument("--json", action="store_true")
            if (name == "capture-session" or (group in ("track", "device") and name != "create")
                    or (group == "arrangement" and name in ("list", "take-lanes", "move-clip", "trim-clip"))):
                add_track_selector(action)
            _add_position_arguments(action, group, name)
            _add_edit_arguments(action, group, name)
            _add_transport_arguments(action, name)
        if group == "device":
            _add_device_insert_commands(actions)


def _add_device_insert_commands(actions):
    plan = actions.add_parser("plan-insert", help="preview a native instrument append")
    plan.add_argument("--track", required=True, help="unique exact Session track name")
    plan.add_argument("--instrument", required=True, help="exact name from Live's Instruments root")
    plan.add_argument("--json", action="store_true")
    for name, help_text in (
        ("apply-insert", "append the approved instrument once and verify it"),
        ("verify-insert", "read back a recorded append without dispatching"),
    ):
        command = actions.add_parser(name, help=help_text)
        command.add_argument("--plan", required=True, type=Path)
        command.add_argument("--expected-plan-id", required=True)
        command.add_argument("--json", action="store_true")


def _add_position_arguments(action, group, name):
    if name in ("rename-locator", "add-locator", "delete-locator"):
        action.add_argument("--beat", required=True, type=float, help="exact song beat")
        action.add_argument("--name", required=True, help="locator name after an add or rename, or before a deletion")
        action.add_argument("--dry-run", action="store_true")
    if name == "rename-locator":
        action.add_argument("--from-name", required=True, help="current locator name")
    if name == "place-scenes":
        action.add_argument("--section", dest="sections", metavar=("SCENE", "BEAT"),
                            nargs=2, action="append", required=True)
        action.add_argument("--dry-run", action="store_true")
    if group == "arrangement" and name in ("duplicate-section", "move-clip", "trim-clip"):
        action.add_argument("--range", dest="section", metavar=("START", "END"), type=float, nargs=2, required=True)
        if name == "trim-clip":
            action.add_argument("--end", dest="destination", type=float, required=True, help="new right edge in song beats")
        else:
            action.add_argument("--to", dest="destination", type=float, required=True, help="destination song beat")
        action.add_argument("--dry-run", action="store_true")
    if group == "mix" and name != "snapshot":
        action.add_argument("--snapshot", required=True)
        if name == "recall":
            action.add_argument("--dry-run", action="store_true")
    if (group == "scene" and name != "create") or name == "launch-scene":
        action.add_argument("--scene", required=True, type=int)
    if name == "capture-session":
        action.add_argument("--scene", required=True, type=int, help="one-based highlighted empty Session slot")
        action.add_argument("--dry-run", action="store_true")


def _add_transport_arguments(action, name):
    if name == "seek":
        action.add_argument("--beat", required=True, type=float)
    if name == "loop":
        action.add_argument("--start", type=float)
        action.add_argument("--length", type=float)
        action.add_argument("--enabled", action=argparse.BooleanOptionalAction, default=None)
    if name == "recording":
        action.add_argument("--mode", choices=("session_record", "record_mode", "arrangement_overdub"))
        action.add_argument("--enabled", action=argparse.BooleanOptionalAction, default=None)


def _add_edit_arguments(action, group, name):
    if name in ("create", "duplicate", "delete", "set", "send", "route", "seek", "loop", "recording"):
        action.add_argument("--dry-run", action="store_true")
    if name == "create" and group == "track":
        action.add_argument("--kind", required=True, choices=("audio", "midi"))
    if name == "set" and group in ("track", "scene"):
        action.add_argument("--property", required=True,
                            choices=TRACK_FIELDS if group == "track" else ("name", "color"))
        action.add_argument("--value", required=True, type=json_scalar)
    if name == "send":
        action.add_argument("--send", required=True, type=int)
        action.add_argument("--value", type=float)
    if name == "route":
        action.add_argument("--port", required=True,
                            choices=("input-type", "input-channel", "output-type", "output-channel"))
        action.add_argument("--value", required=True)
    if group == "device" and name != "list":
        _add_device_arguments(action, name)


def _add_device_arguments(action, name):
    action.add_argument("--device", required=name != "tree", type=int, help="one-based top-level device position")
    if name == "set":
        action.add_argument("--parameter", required=True, type=int)
        action.add_argument("--value", required=True, type=float)
    if name == "move":
        action.add_argument("--to-position", required=True, type=int, help="final one-based device position")
        mode = action.add_mutually_exclusive_group(required=True)
        mode.add_argument("--dry-run", action="store_true")
        mode.add_argument("--revision", help="revision returned by the move preview")


def _arguments(args: argparse.Namespace) -> dict:
    arguments = vars(args).copy()
    for key in ("command", "action", "timeout", "json"):
        arguments.pop(key)
    return arguments


def run_set_command(session: Session, args: argparse.Namespace) -> dict:
    arguments = _arguments(args)
    handler = {
        "song": session.song_command, "transport": session.transport_command,
        "track": session.track_command, "scene": session.scene_command,
        "device": session.device_command, "arrangement": session.arrangement_command,
        "mix": session.mix_command, "envelope": session.envelope_command, "warp": session.warp_command,
    }.get(args.command)
    if handler is None:
        raise LiveControlError("usage", "Unsupported Set command.")
    if args.command == "mix" and "snapshot" in arguments:
        try:
            arguments["snapshot"] = json.loads(Path(arguments["snapshot"]).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError, RecursionError) as error:
            raise LiveControlError("invalid_snapshot", f"Unable to read mix snapshot. {error}") from error
    return handler(args.action, **arguments)


def add_hook_commands(commands):
    bridge = commands.add_parser("bridge", help="prepare the optional LiveControl Remote Script hook")
    stage = bridge.add_subparsers(dest="action", required=True).add_parser("stage")
    stage.add_argument("--abletonosc", required=True, help="source AbletonOSC folder")
    stage.add_argument("--output", required=True, help="new output folder")
    stage.add_argument("--json", action="store_true")
    envelope = commands.add_parser("envelope", help="read and edit Session clip automation")
    lanes = envelope.add_subparsers(dest="action", required=True)
    for name in ("read", "set-point"):
        lane = lanes.add_parser(name)
        add_track_selector(lane)
        lane.add_argument("--scene", required=True, type=int)
        lane.add_argument("--json", action="store_true")
        target = lane.add_mutually_exclusive_group(required=True)
        target.add_argument("--volume", action="store_true", help="use the track's mixer volume")
        target.add_argument("--device", type=int, help="one-based device position")
        lane.add_argument("--parameter", type=int, help="one-based parameter position when using --device")
        if name == "read":
            lane.add_argument("--sample-beat", dest="samples", type=float, action="append")
        else:
            lane.add_argument("--start", required=True, type=float)
            lane.add_argument("--end", required=True, type=float)
            lane.add_argument("--beat", required=True, type=float)
            lane.add_argument("--value", required=True, type=float)
            lane.add_argument("--dry-run", action="store_true")

    warp = commands.add_parser("warp", help="inspect and edit Session audio warp markers")
    edits = warp.add_subparsers(dest="action", required=True)
    for name in ("read", "add", "move", "delete"):
        edit = edits.add_parser(name)
        add_track_selector(edit)
        edit.add_argument("--scene", required=True, type=int)
        edit.add_argument("--json", action="store_true")
        if name != "read":
            edit.add_argument("--beat", type=float, required=name != "add")
            if name != "delete":
                edit.add_argument("--sample-seconds" if name == "add" else "--to-beat", dest="destination",
                                  type=float, required=True)
            edit.add_argument("--dry-run", action="store_true")


def parser():
    root = Parser(prog="livecontrol", description="Inspect and edit Ableton Live Sets.")
    root.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    root.add_argument("--timeout", type=float, default=2.0, metavar="SECONDS",
                      help="response deadline per OSC query (default: 2 seconds)")
    commands = root.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor", help="check the AbletonOSC connection")
    doctor.add_argument("--json", action="store_true")
    inspect = commands.add_parser("inspect", help="list tempo, scenes, tracks and slots")
    inspect.add_argument("--json", action="store_true")
    commands.add_parser("capabilities", help="report available operations and host evidence").add_argument(
        "--json", action="store_true")
    add_hook_commands(commands)
    browser = commands.add_parser("browser", help="probe Live's Browser without loading items")
    browser_actions = browser.add_subparsers(dest="action", required=True)
    probe = browser_actions.add_parser("probe")
    probe.add_argument("--scope", required=True, choices=BROWSER_SCOPES)
    probe.add_argument("--limit", type=int, default=8, help=f"maximum sample size (1–{BROWSER_LIMIT})")
    probe.add_argument("--children-of", type=int, action="append", default=[],
                       help=f"one-based parent position, repeat up to {BROWSER_DEPTH} levels")
    probe.add_argument("--json", action="store_true")
    page = browser_actions.add_parser("list", help="list items in a bounded Browser observation")
    query = page.add_mutually_exclusive_group(required=True)
    query.add_argument("--scope", choices=DISCOVERY_SCOPES)
    query.add_argument("--parent", help="exact reference from a previous listing")
    query.add_argument("--cursor", help="continue a previous listing")
    query.add_argument("--generation", help="recheck a previous listing and return its first page")
    page.add_argument("--limit", type=int, help=f"page size (1–{PAGE_LIMIT}, default 8)")
    page.add_argument("--json", action="store_true")
    resolve = browser_actions.add_parser("resolve", help="confirm an exact Browser item reference")
    resolve.add_argument("--item", required=True)
    resolve.add_argument("--json", action="store_true")
    _add_offline_commands(commands)
    add_set_commands(commands)
    _add_clip_commands(commands)
    return root


def _add_offline_commands(commands):
    preview = commands.add_parser("transform", help="preview a local MIDI note-file transform")
    _add_transform_options(preview)
    preview.add_argument("--notes", required=True)
    preview.add_argument("--bar-starts", metavar="METER", help="shift only bar starts in this meter, e.g. 4/4")
    timing = commands.add_parser("timing", help="compute quarter-note offsets and duration at constant tempo")
    timing.add_argument("--meter", required=True)
    timing.add_argument("--bars", type=int, required=True)
    timing.add_argument("--section-bars", type=int, default=1)
    timing.add_argument("--subdivision", type=int, default=8, help="note denominator (8 for eighth notes)")
    timing.add_argument("--bpm", type=float, required=True)
    timing.add_argument("--json", action="store_true")
    preview.add_argument("--json", action="store_true")
    delivery = commands.add_parser("delivery", help="check rendered files")
    delivery_actions = delivery.add_subparsers(dest="action", required=True)
    midi = delivery_actions.add_parser("export-midi", help="export a JSON note file as Standard MIDI")
    midi.add_argument("--notes", required=True)
    midi.add_argument("--output", required=True)
    midi.add_argument("--json", action="store_true")
    stems = delivery_actions.add_parser("inspect-stems")
    stems.add_argument("paths", nargs="+")
    stems.add_argument("--sample-rate", type=int)
    stems.add_argument("--channels", type=int)
    stems.add_argument("--frames", type=int)
    stems.add_argument("--json", action="store_true")


def _add_transform_options(action):
    action.add_argument("operation", choices=TRANSFORMS)
    action.add_argument("--amount", required=True, type=float)
    action.add_argument("--pitch", type=int)
    action.add_argument("--from-beat", type=float)
    action.add_argument("--before-beat", type=float)
    action.add_argument("--grid", type=float)
    action.add_argument("--seed", type=int)


def _add_clip_commands(commands):
    clip = commands.add_parser("clip", help="work with Session clips")
    actions = clip.add_subparsers(dest="action", required=True)
    for name in ("read", "create", "launch", "stop", "status", "audition", "diff", "playback-region",
                 "shift", "duplicate", "find-empty", "diagnose", "move", "clear", "settings",
                 "audio", "audio-set", "select", "transform", "groove", "split", "merge"):
        action = actions.add_parser(name)
        add_track_selector(action)
        if name in ("audition", "diff", "duplicate", "move"):
            action.add_argument("--from-scene", required=True, type=int)
            action.add_argument("--to-scene", required=True, type=int)
            if name in ("audition", "diff"):
                action.add_argument("--bars", type=int, default=2 if name == "audition" else None)
        elif name == "find-empty":
            action.add_argument("--from-scene", type=int, default=1)
        else:
            action.add_argument("--scene", required=True, type=int, help="one-based scene number")
        action.add_argument("--json", action="store_true")
        if name == "split":
            action.add_argument("--at", dest="beat", type=float, required=True, help="split position in clip beats")
            action.add_argument("--left-scene", type=int, required=True)
            action.add_argument("--right-scene", type=int, required=True)
        if name == "merge":
            action.add_argument("--append-scene", type=int, required=True)
            action.add_argument("--to-scene", type=int, required=True)
            action.add_argument("--notes-only", action="store_true", required=True,
                                help="create new notes from readable data and keep both sources")
        _add_clip_options(action, name)


def _add_clip_options(action, name):
    if name == "create":
        action.add_argument("--notes", required=True, metavar="FILE",
                            help="path to a JSON note file containing only length_beats and notes. "
                                 "Save the clip object from clip read. Inline JSON is unsupported.")
        action.add_argument("--dry-run", action="store_true", help="check the edit without applying it")
    if name == "read":
        action.add_argument("--extended", action="store_true", help="include Live note IDs and extended MIDI fields")
    if name == "playback-region":
        action.add_argument("--start", type=float, dest="start_marker", metavar="BEAT")
        action.add_argument("--end", type=float, dest="end_marker", metavar="BEAT")
        action.add_argument("--loop-start", type=float, metavar="BEAT")
        action.add_argument("--loop-end", type=float, metavar="BEAT")
        action.add_argument("--looping", action=argparse.BooleanOptionalAction, default=None)
    if name == "shift":
        selection = action.add_mutually_exclusive_group()
        selection.add_argument("--chord", type=int, help="one-based onset group, in playback order")
        selection.add_argument("--from-beat", type=float, help="include notes starting at or after this beat offset")
        action.add_argument("--chord-window", type=float, help="maximum spread from the first onset (default 0.25 beats)")
        action.add_argument("--beats", required=True, type=float,
                            help="signed offset in beats, negative moves earlier")
        action.add_argument("--in-place", action="store_true", help="shift by Live note ID using the optional hook")
    if name == "transform":
        _add_transform_options(action)
    if name == "groove":
        action.add_argument("--name", help="exact groove name reported by song grooves")
    if name in ("settings", "audio-set"):
        fields = LAUNCH_FIELDS if name == "settings" else AUDIO_FIELDS
        action.add_argument("--property", choices=fields)
        action.add_argument("--value", type=json_scalar)
    if name == "select":
        action.add_argument("--pitch", type=int)
        action.add_argument("--from-beat", type=float)
        action.add_argument("--before-beat", type=float)
        action.add_argument("--min-duration", type=float)
        action.add_argument("--min-velocity", type=float)
        action.add_argument("--muted", action=argparse.BooleanOptionalAction, default=None)
    if name in ("playback-region", "shift", "duplicate", "move", "clear", "settings", "audio-set",
                "transform", "groove", "split", "merge"):
        action.add_argument("--dry-run", action="store_true")


def _offline(args: argparse.Namespace) -> dict:
    if args.command == "capabilities":
        return report()
    if args.command == "bridge" and args.action == "stage":
        return stage_extension(args.abletonosc, args.output)
    if args.command == "timing":
        return timeline(args.meter, args.bars, args.section_bars, args.subdivision, args.bpm)
    if args.command == "transform":
        return transform(load_clip(args.notes), args.operation, args.amount, args.pitch,
                         args.from_beat, args.before_beat, args.grid, args.seed,
                         bar_length=bar_beats(args.bar_starts) if args.bar_starts is not None else None)
    if args.command == "delivery":
        if args.action == "export-midi":
            return export_midi(load_clip(args.notes), args.output)
        if args.action == "inspect-stems":
            return inspect_stems(args.paths, args.sample_rate, args.channels, args.frames)
    raise LiveControlError("usage", "Unsupported offline operation.")


def _clip_command(session: Session, args: argparse.Namespace, clip) -> dict:
    action = args.action
    if action == "create":
        return session.create(args.track, args.scene, clip, args.dry_run)
    if action in ("launch", "stop"):
        return session.playback(args.track, args.scene, action)
    if args.action == "select":
        return session.select_notes(args.track, args.scene, args.pitch, args.from_beat,
                                    args.before_beat, args.min_duration, args.min_velocity, args.muted)
    if args.action in ("settings", "audio", "audio-set"):
        return session.clip_properties(args.track, args.scene, args.action,
                                       getattr(args, "property", None), getattr(args, "value", None),
                                       getattr(args, "dry_run", False))
    if args.action == "playback-region":
        changes = {key: getattr(args, key) for key in
                   ("start_marker", "end_marker", "loop_start", "loop_end", "looping")
                   if getattr(args, key) is not None}
        return session.playback_region(args.track, args.scene, changes, args.dry_run)
    handlers = {
        "read": session.read, "status": session.clip_status, "audition": session.audition,
        "diff": session.diff, "duplicate": session.duplicate, "move": session.move,
        "clear": session.clear, "find-empty": session.find_empty, "diagnose": session.diagnose,
        "shift": session.shift, "transform": session.transform_notes, "groove": session.clip_groove,
        "split": session.split_midi, "merge": session.merge_midi,
    }
    if action not in handlers:
        raise LiveControlError("usage", f"Unsupported clip action: {action}.")
    return handlers[action](**_arguments(args))


def _browser_command(args, backend_factory):
    if args.action == "probe":
        positions = tuple(args.children_of)
        if (not 1 <= args.limit <= BROWSER_LIMIT or len(positions) > BROWSER_DEPTH
                or any(not 1 <= position <= BROWSER_LIMIT for position in positions)):
            raise LiveControlError("usage", f"Use a sample size from 1 to {BROWSER_LIMIT} and up to "
                                   f"{BROWSER_DEPTH} parent positions in the same range.")
        with backend_factory(args.timeout) as backend:
            return backend.browser_probe(args.scope, args.limit, positions)
    if args.action == "resolve":
        with backend_factory(args.timeout) as backend:
            return backend.browser_resolve(args.item)
    continued = args.cursor is not None or args.generation is not None
    if args.limit is not None and (continued or not 1 <= args.limit <= PAGE_LIMIT):
        raise LiveControlError("usage", f"Use a page size from 1 to {PAGE_LIMIT} on the first page only.")
    limit = None if continued else args.limit or 8
    with backend_factory(args.timeout) as backend:
        return backend.browser_page(args.scope, limit, args.parent, args.cursor, args.generation)


def _device_insert_command(args, backend_factory):
    if args.action == "plan-insert":
        with backend_factory(args.timeout) as backend:
            return plan_insert(backend, args.track, args.instrument)
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    except (ValueError, RecursionError) as error:
        raise LiveControlError("invalid_insert_plan", "Read the approved preview as a JSON file.") from error
    preview = reviewed_preview(plan, args.expected_plan_id)
    operation = apply_insert if args.action == "apply-insert" else verify_insert
    with backend_factory(args.timeout) as backend:
        return operation(backend, args.expected_plan_id, preview)


def run(args: argparse.Namespace, backend_factory: BackendFactory = open_backend) -> dict:
    if not math.isfinite(args.timeout) or not 0 < args.timeout <= 3600:
        raise LiveControlError("usage", "--timeout must be between 0 (exclusive) and 3600 seconds.")
    if args.command in {"capabilities", "bridge", "transform", "delivery", "timing"}:
        return _offline(args)
    if args.command == "browser":
        return _browser_command(args, backend_factory)
    if args.command == "device" and args.action in ("plan-insert", "apply-insert", "verify-insert"):
        return _device_insert_command(args, backend_factory)
    clip = load_clip(args.notes) if args.command == "clip" and args.action == "create" else None
    with backend_factory(args.timeout) as backend:
        if args.command == "doctor":
            backend.probe()
            return {"status": "connected", "backend": backend.name}
        session = Session(backend)
        if args.command == "inspect":
            return session.inspect()
        if args.command != "clip":
            return run_set_command(session, args)
        return _clip_command(session, args, clip)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    json_mode = "--json" in argv
    try:
        args = parser().parse_args(argv)
        result = run(args)
        print(json.dumps(result, allow_nan=False, indent=None if args.json else 2))
    except (LiveControlError, OSError) as error:
        code = error.code if isinstance(error, LiveControlError) else "io_error"
        if json_mode:
            details = error.details if isinstance(error, LiveControlError) else {}
            print(json.dumps({"error": {"code": code, "message": str(error), **details}},
                             allow_nan=False))
        print(f"livecontrol: {error}", file=sys.stderr)
        return 2 if code == "usage" else 1
    return 0
