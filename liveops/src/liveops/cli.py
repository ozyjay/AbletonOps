"""Command-line entry point for the LiveOps offline tools."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from . import __version__
from .inventory import scan
from .library import DEFAULT_MAX_ENTRIES, ConfigError, load_config, refresh_library
from .library_index import LibraryIndexError, search_index
from .library_scan import TYPE_CHOICES


class UsageError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise UsageError(message)


def _integer(label: str, minimum: int, maximum: int = (1 << 63) - 1):
    def parse(value: str) -> int:
        number = int(value)
        if not minimum <= number <= maximum:
            raise argparse.ArgumentTypeError(f"{label} must be between {minimum} and {maximum}.")
        return number

    return parse


def _library_parser(commands) -> None:
    library = commands.add_parser("library", help="Refresh or search an offline library index.")
    actions = library.add_subparsers(dest="action", required=True)
    refresh = actions.add_parser("refresh", help="Scan configured roots and update the index.")
    search = actions.add_parser("search", help="Search the last complete snapshots.")
    for action in (refresh, search):
        action.add_argument("--config", type=Path, help="Library TOML config path.")
        action.add_argument("--root", help="Select a named root from the config.")
        action.add_argument("--json", action="store_true", help="Print compact JSON.")
    refresh.add_argument("--max-entries", type=_integer("Entry limit", 1), default=DEFAULT_MAX_ENTRIES,
                         help="Maximum filesystem entries to scan per root (default: %(default)s).")
    search.add_argument("query", nargs="?", default="", help="Literal filename or relative-path substring.")
    search.add_argument("--type", dest="asset_type", choices=TYPE_CHOICES, help="Filter by asset type.")
    search.add_argument("--limit", type=_integer("Page size", 1, 1000), default=100, help="Page size.")
    search.add_argument("--offset", type=_integer("Offset", 0), default=0, help="Skip this many matches.")


def _print_json(result: dict, compact: bool) -> None:
    print(json.dumps(result, indent=None if compact else 2, separators=(",", ":") if compact else None))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(prog="liveops", description="Inventory saved Ableton Live Sets and library files.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    list_sets = commands.add_parser("list-sets", help="Scan a folder for saved Sets.")
    list_sets.add_argument("--root", action="append", required=True, type=Path, help="Folder to scan.")
    list_sets.add_argument("--include-backups", action="store_true", help="Include Project Backup folders.")
    list_sets.add_argument("--json", action="store_true", help="Print compact JSON.")
    _library_parser(commands)
    try:
        args = parser.parse_args(argv)
        if args.command == "list-sets":
            if len(args.root) != 1:
                raise UsageError("Specify --root exactly once.")
            result = scan(args.root[0], include_backups=args.include_backups)
            exit_status = 0 if result["status"] == "complete" else 1
        else:
            config = load_config(args.config)
            roots = config.select(args.root)
            if args.action == "refresh":
                exit_status, result = refresh_library(config, roots, args.max_entries)
            else:
                result = search_index(config.index, roots, args.query, args.asset_type, args.limit, args.offset,
                                      owner=config.filename)
                exit_status = 0
    except (UsageError, ConfigError) as error:
        if "--json" in argv:
            code = "usage" if isinstance(error, UsageError) else "config"
            _print_json({"error": {"code": code, "message": str(error)}}, True)
        parser.print_usage(sys.stderr)
        print(f"liveops: {error}", file=sys.stderr)
        return 2
    except (LibraryIndexError, OSError, sqlite3.Error) as error:
        _print_json({"error": {"code": "index_unavailable", "message": str(error)}}, args.json)
        return 1
    except KeyboardInterrupt:
        if args.command != "library":
            raise
        _print_json({"status": "cancelled", "roots": []}, args.json)
        return 130

    _print_json(result, args.json)
    return exit_status
