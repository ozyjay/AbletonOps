import argparse
import json
import math
import sys

from .notes import load_clip
from .osc import Connection, LiveControlError
from .session import Session


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise LiveControlError("usage", message)


def parser():
    root = Parser(prog="livecontrol", description="Inspect and edit Ableton Live Session MIDI.")
    root.add_argument("--timeout", type=float, default=2.0, metavar="SECONDS",
                      help="response deadline per OSC query (default: 2 seconds)")
    commands = root.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor", help="check the AbletonOSC connection")
    doctor.add_argument("--json", action="store_true")
    inspect = commands.add_parser("inspect", help="list tempo, scenes, tracks and slots")
    inspect.add_argument("--json", action="store_true")
    clip = commands.add_parser("clip", help="work with Session MIDI clips")
    actions = clip.add_subparsers(dest="action", required=True)
    for name in ("read", "create", "launch", "stop", "status", "audition", "diff", "playback-region", "shift", "duplicate"):
        action = actions.add_parser(name)
        action.add_argument("--track", required=True, help="exact Session track name")
        if name in ("audition", "diff", "duplicate"):
            action.add_argument("--from-scene", required=True, type=int)
            action.add_argument("--to-scene", required=True, type=int)
            if name != "duplicate":
                action.add_argument("--bars", type=int, default=2 if name == "audition" else None)
        else:
            action.add_argument("--scene", required=True, type=int, help="one-based scene number")
        action.add_argument("--json", action="store_true")
        if name == "create":
            action.add_argument("--notes", required=True, help="path to a JSON note file")
            action.add_argument("--dry-run", action="store_true", help="check the edit without applying it")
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
        if name in ("playback-region", "shift", "duplicate"):
            action.add_argument("--dry-run", action="store_true")
    return root


def run(args):
    if not math.isfinite(args.timeout) or not 0 < args.timeout <= 3600:
        raise LiveControlError("usage", "--timeout must be between 0 (exclusive) and 3600 seconds.")
    if args.command == "doctor":
        with Connection(args.timeout) as osc:
            if osc.request("/live/test") != ("ok",):
                raise LiveControlError("unexpected_reply", "Unexpected AbletonOSC response to /live/test.")
        return {"status": "connected", "backend": "AbletonOSC"}

    clip = load_clip(args.notes) if args.command == "clip" and args.action == "create" else None
    with Connection(args.timeout) as osc:
        session = Session(osc)
        if args.command == "inspect":
            return session.inspect()
        if args.action == "read":
            return session.read(args.track, args.scene)
        if args.action in ("launch", "stop"):
            return session.playback(args.track, args.scene, args.action)
        if args.action == "status":
            return session.clip_status(args.track, args.scene)
        if args.action == "audition":
            return session.audition(args.track, args.from_scene, args.to_scene, args.bars)
        if args.action == "diff":
            return session.diff(args.track, args.from_scene, args.to_scene, args.bars)
        if args.action == "duplicate":
            return session.duplicate(args.track, args.from_scene, args.to_scene, args.dry_run)
        if args.action == "playback-region":
            changes = {key: getattr(args, key) for key in
                       ("start_marker", "end_marker", "loop_start", "loop_end", "looping")
                       if getattr(args, key) is not None}
            return session.playback_region(args.track, args.scene, changes, args.dry_run)
        if args.action == "shift":
            return session.shift(args.track, args.scene, args.beats, args.dry_run,
                                 args.chord, args.from_beat, args.chord_window)
        return session.create(args.track, args.scene, clip, args.dry_run)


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
