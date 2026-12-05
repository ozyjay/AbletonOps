"""Command-line entry point for the LiveOps inventory."""

import argparse
import json
from pathlib import Path
import sys

from . import __version__
from .inventory import scan


class UsageError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise UsageError(message)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(prog="liveops", description="Inventory saved Ableton Live Projects and Sets.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    list_sets = commands.add_parser("list-sets", help="Scan a folder for saved Sets.")
    list_sets.add_argument("--root", action="append", required=True, type=Path, help="Folder to scan.")
    list_sets.add_argument("--include-backups", action="store_true", help="Include Project Backup folders.")
    list_sets.add_argument("--json", action="store_true", help="Print compact JSON.")
    try:
        args = parser.parse_args(argv)
        if len(args.root) != 1:
            raise UsageError("Specify --root exactly once.")
    except UsageError as error:
        if "--json" in argv:
            print(json.dumps({"error": {"code": "usage", "message": str(error)}}))
        parser.print_usage(sys.stderr)
        print(f"liveops: {error}", file=sys.stderr)
        return 2

    result = scan(args.root[0], include_backups=args.include_backups)
    print(json.dumps(result, indent=None if args.json else 2, separators=(",", ":") if args.json else None))
    return 0 if result["status"] == "complete" else 1
