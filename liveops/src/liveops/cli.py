"""Command-line entry point for the LiveOps offline tools."""

import argparse
import json
import math
from pathlib import Path
import sqlite3
import sys

from . import __version__
from .audio_analysis import DEFAULT_PROMPT, MODEL as AUDIO_MODEL, audio_command
from .browser_index import SCOPES as BROWSER_SCOPES, search_browser
from .browser_curation import annotate_browser
from .browser_file_link import link_browser_file
from .browser_library import BrowserUnavailable, refresh_browser, resolve_catalogue
from .capabilities import report
from .inventory import scan
from .library import DEFAULT_MAX_ENTRIES, ConfigError, load_config, refresh_library
from .library_index import LibraryIndexError, search_index
from .library_scan import TYPE_CHOICES
from .library_setup import SETUP_ROOTS, setup_library
from .live_clip_load import apply_live_clip_load, plan_live_clip_load, verify_live_clip_load
from .load_plan import (
    NATIVE_DEVICE_CATEGORIES, LoadPlanError, inspect_destination, plan_load, plan_native_device,
    verify_device_load, verify_sample_load,
)
from .native_load import ADAPTER as NATIVE_ADAPTER, BROWSER_ADAPTER, apply_native_insert, plan_native_insert, verify_native_insert
from .pack_download import pack_download_command
from .pack_status import pack_status_command
from .project_archive import ArchiveError, project_archive, retire_project
from .project_dependencies import RUNTIME_KINDS, report_dependencies
from .render import RenderError, render_command
from .render_windows import DialogError, WindowsRenderDialog
from .session_render import plan_session_clip, publish_session_clip, verify_session_clip
from .session_listen import DEFAULT_LISTEN_PROMPT, session_listen_command
from .saved_automation import volume_point_command
from .saved_comp import comp_command
from .saved_fades import fade_command
from .saved_media import sample_edit_command
from .saved_track_order import track_order_command
from .stem_render import apply_stems, plan_stems, recover_stems, verify_stems
from .set_open import SetOpenError, apply_set_open, plan_set_open, verify_set_open
from .set_save import save_as_command
from .set_save_current import save_command
from .sample_load import apply_sample_load, plan_sample_load, stage_sample_bridge, verify_automated_sample_load
from .verify_bounce import verify_bounce_command


SAVED_SET_EDITS = {
    "fade": fade_command,
    "sample-reference": sample_edit_command,
    "comp": comp_command,
    "volume-point": volume_point_command,
    "track-order": track_order_command,
    "verify-bounce": verify_bounce_command,
}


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
    library = commands.add_parser("library", help="Set up, refresh, or search an offline library index.")
    actions = library.add_subparsers(dest="action", required=True)
    _library_setup_parser(actions)
    refresh = actions.add_parser("refresh", help="Scan configured roots and update the index.")
    search = actions.add_parser("search", help="Search the last complete snapshots.")
    plan = actions.add_parser("plan-load", help="Preview a guided load into Live.")
    for action in (refresh, search, plan):
        action.add_argument("--config", type=Path, help="Library TOML config path.")
        action.add_argument("--root", required=action is plan, help="Select a named root from the config.")
        action.add_argument("--json", action="store_true", help="Print compact JSON.")
    refresh.add_argument("--max-entries", type=_integer("Entry limit", 1), default=DEFAULT_MAX_ENTRIES,
                         help="Maximum filesystem entries to scan per root (default: %(default)s).")
    search.add_argument("query", nargs="?", default="", help="Literal filename or relative-path substring.")
    search.add_argument("--type", dest="asset_type", choices=TYPE_CHOICES, help="Filter by asset type.")
    search.add_argument("--limit", type=_integer("Page size", 1, 1000), default=100, help="Page size.")
    search.add_argument("--offset", type=_integer("Offset", 0), default=0, help="Skip this many matches.")
    search.add_argument("--include-browser", action="store_true", help="Also search saved Browser observations.")
    search.add_argument("--browser-profile", default="local", help="Browser host profile to search.")
    search.add_argument("--browser-offset", type=_integer("Browser offset", 0), default=0)
    plan.add_argument("relative_path", help="Exact relative path from library search.")
    plan.add_argument("--set-title", required=True, help="Intended active Set title as shown in Live.")
    plan.add_argument("--track", required=True, help="Exact destination track name.")
    plan.add_argument("--scene", type=_integer("Scene", 1), help="One-based empty Session slot for a sample.")
    plan.add_argument("--inspection", type=Path, help="Current JSON from livecontrol inspect --json.")
    plan.add_argument("--observed-set-title", help="Set title observed in Live when taking the inspection.")
    plan.add_argument("--expect-parameter", type=_preset_parameter, action="append", default=[],
                      help="Expected preset parameter as NAME=VALUE. Repeat for each value to check.")
    _browser_parser(actions)
    _pack_parser(actions)
    _load_parser(actions)


def _pack_parser(actions):
    status = actions.add_parser("pack-status", help="Read the download and update groups exposed by Live's Packs Browser.")
    status.add_argument("--json", action="store_true", help="Print compact JSON.")
    plan = actions.add_parser("plan-pack-download", help="Preview the exact visible update download.")
    plan.add_argument("--pack", required=True, help="Exact Pack name in Live's Updates group.")
    plan.add_argument("--json", action="store_true", help="Print compact JSON.")
    for action, help_text in (
        ("apply-pack-download", "Submit the exact reviewed update download once."),
        ("verify-pack-download", "Read back an attempted Pack update download."),
    ):
        command = actions.add_parser(action, help=help_text)
        command.add_argument("--plan", type=Path, required=True)
        command.add_argument("--expected-plan-id", required=True)
        command.add_argument("--json", action="store_true", help="Print compact JSON.")


def _library_setup_parser(actions):
    setup = actions.add_parser("setup", help="Initialize or extend the library config and refresh its index.")
    setup.add_argument("--config", type=Path, help="Library TOML config path.")
    for option, (_, _, description) in SETUP_ROOTS.items():
        setup.add_argument(f"--{option.replace('_', '-')}", type=Path, metavar="PATH", help=description)
    setup.add_argument("--config-only", action="store_true", help="Save the configuration without refreshing the index.")
    setup.add_argument("--dry-run", action="store_true", help="Show the planned roots without writing the config or index.")
    setup.add_argument("--max-entries", type=_integer("Entry limit", 1), default=DEFAULT_MAX_ENTRIES,
                       help="Maximum filesystem entries to scan per root (default: %(default)s).")
    setup.add_argument("--json", action="store_true", help="Print compact JSON.")


def _browser_parser(actions):
    refresh = actions.add_parser("browser-refresh", help="Record a complete Browser snapshot from Live.")
    search = actions.add_parser("browser-search", help="Search recorded Browser observations offline.")
    resolve = actions.add_parser("browser-resolve", help="Resolve an exact catalogue item in the current Set.")
    annotate = actions.add_parser("browser-annotate", help="Record evidence-backed musical information for a catalogue item.")
    for command in (refresh, search, resolve, annotate):
        command.add_argument("--config", type=Path, help="Library TOML config path.")
        command.add_argument("--profile", default="local", help="Local name for the Browser host profile.")
        command.add_argument("--json", action="store_true")
    refresh.add_argument("--scope", choices=BROWSER_SCOPES, required=True)
    search.add_argument("--scope", choices=BROWSER_SCOPES)
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--id", help="Exact catalogue item ID.")
    search.add_argument("--limit", type=_integer("Page size", 1, 1000), default=100)
    search.add_argument("--offset", type=_integer("Offset", 0), default=0)
    search.add_argument("--use", help="Filter by an exact curated suitability label.")
    search.add_argument("--favorites", action="store_true", help="Show items explicitly marked as favorites.")
    resolve.add_argument("--id", required=True)
    resolve.add_argument("--set-open-plan", type=Path, required=True)
    annotate.add_argument("--id", required=True)
    annotate.add_argument("--evidence", type=Path, required=True, help="Reviewed musical annotation JSON.")
    link = actions.add_parser("browser-link-file", help="Link a verified Browser preset to its indexed file.")
    link.add_argument("--config", type=Path)
    link.add_argument("--root", required=True)
    link.add_argument("--plan", type=Path, required=True)
    link.add_argument("--expected-plan-id", required=True)
    link.add_argument("--json", action="store_true")
    link.add_argument("relative_path")


def _load_parser(actions) -> None:
    _device_load_parser(actions, "native-insert", "qualified native instrument")
    _device_load_parser(actions, "browser-load", "qualified Browser resource")
    _live_clip_parser(actions)
    sample = actions.add_parser("plan-sample-load", help="Preview automated audio import through the sample bridge.")
    sample.add_argument("--config", type=Path)
    sample.add_argument("--root", required=True)
    sample.add_argument("--set-open-plan", type=Path, required=True)
    sample.add_argument("--track", required=True)
    sample.add_argument("--scene", type=_integer("Scene", 1), required=True)
    sample.add_argument("relative_path")
    sample.add_argument("--json", action="store_true")
    for name, help_text in (("apply-sample-load", "Import and read back the approved sample."),
                            ("verify-sample-load", "Read back an automated sample plan without dispatch.")):
        command = actions.add_parser(name, help=help_text)
        command.add_argument("--plan", type=Path, required=True)
        command.add_argument("--expected-plan-id", required=True)
        command.add_argument("--json", action="store_true")
    sample_stage = actions.add_parser("stage-sample-bridge", help="Stage a separate AbletonOSC copy with audio import.")
    sample_stage.add_argument("--abletonosc", type=Path, required=True)
    sample_stage.add_argument("--output", type=Path, required=True)
    sample_stage.add_argument("--json", action="store_true")
    native = actions.add_parser("plan-native-device", help="Preview an append of a native Live Browser device.")
    native.add_argument("name", help="Exact native device name observed in Live's Browser.")
    native.add_argument("--category", choices=NATIVE_DEVICE_CATEGORIES, required=True)
    native.add_argument("--set-title", required=True)
    native.add_argument("--track", required=True, help="Exact destination Session track name.")
    native.add_argument("--inspection", type=Path, required=True)
    native.add_argument("--observed-set-title", required=True)
    native.add_argument("--before-chain", type=Path, action="append", required=True,
                        help="JSON from livecontrol device list. Repeat once per Session track.")
    native.add_argument("--json", action="store_true")
    verify = actions.add_parser("verify-load", help="Verify a guided sample load from LiveControl read-back.")
    verify_device = actions.add_parser("verify-device-load", help="Verify a guided device, rack or preset append.")
    for command in (verify, verify_device):
        for name in ("plan", "before", "after"):
            command.add_argument(f"--{name}", type=Path, required=True)
        command.add_argument("--observed-set-title", required=True)
        command.add_argument("--json", action="store_true")
    verify.add_argument("--clip", type=Path, help="Clip audio read-back when the destination is occupied.")
    for name in ("before-chain", "after-chain"):
        verify_device.add_argument(f"--{name}", type=Path, action="append", required=True,
                                   help="JSON from livecontrol device list. Repeat once per Session track.")
    verify_device.add_argument("--device-name", help="Expected Live device name for an indexed rack or preset.")
    verify_device.add_argument("--parameters", type=Path, help="LiveControl parameter read-back for an indexed preset.")


def _print_json(result: dict, compact: bool) -> None:
    print(json.dumps(result, indent=None if compact else 2, separators=(",", ":") if compact else None))


def _runtime_requirement(value: str) -> tuple[str, str]:
    kind, _, name = value.partition(":")
    if kind not in RUNTIME_KINDS or not name.strip():
        raise argparse.ArgumentTypeError("Use pack:NAME, plugin:NAME, or max_for_live:NAME.")
    return kind, name.strip()


def _preset_parameter(value: str) -> tuple[str, float]:
    name, separator, text = value.rpartition("=")
    try:
        number = float(text)
    except ValueError:
        number = math.nan
    if not separator or not name.strip() or not math.isfinite(number):
        raise argparse.ArgumentTypeError("Use an exact parameter NAME=VALUE with a finite value.")
    return name.strip(), number


def _render_parser(commands):
    render = commands.add_parser("render", help="Plan, dispatch, verify or recover a Main WAV or stem export.")
    actions = render.add_subparsers(dest="action", required=True)
    plan = actions.add_parser("plan", help="Read a prepared Export dialog or create a guided plan.")
    for flag in ("--set", "--start-beat", "--length-beats", "--output"):
        plan.add_argument(flag, required=True)
    plan.add_argument("--constant-tempo", metavar="BPM", help="Assert constant tempo throughout the render range.")
    plan.add_argument("--adapter", choices=("windows-uia", "guided"), default="windows-uia")
    plan.add_argument("--json", action="store_true")
    for name in ("apply", "verify", "recover"):
        action = actions.add_parser(name)
        action.add_argument("--plan", type=Path, required=True)
        if name == "apply":
            action.add_argument("--expected-plan-id", help="Require the exact previously reviewed plan ID.")
        if name == "recover":
            action.add_argument("--sha256", required=True, help="SHA-256 reported by verify for the staged WAV.")
        action.add_argument("--json", action="store_true")
    _stem_parser(actions)
    preview = actions.add_parser("plan-session-clip", help="Preview a native one-loop Session clip bounce.")
    preview.add_argument("--track", required=True, help="Exact name of the selected Session track.")
    preview.add_argument("--scene", type=_integer("Scene", 1), required=True)
    preview.add_argument("--output", required=True, type=Path)
    preview.add_argument("--set-open-plan", required=True, type=Path, help="Open plan for the disposable Set.")
    preview.add_argument("--json", action="store_true")
    verify = actions.add_parser("verify-session-clip", help="Verify and publish a completed native Session bounce.")
    verify.add_argument("--plan", required=True, type=Path)
    verify.add_argument("--expected-plan-id", required=True)
    verify.add_argument("--json", action="store_true")
    publish = actions.add_parser("publish-session-clip", help="Publish from a verified receipt after Live releases the WAV.")
    publish.add_argument("--receipt", required=True, type=Path)
    publish.add_argument("--expected-receipt-id", required=True)
    publish.add_argument("--json", action="store_true")


def _stem_parser(actions):
    preview = actions.add_parser("plan-stems", help="Read a prepared Selected Tracks Only Export dialog.")
    for flag in ("--set", "--start-beat", "--length-beats", "--out-dir", "--constant-tempo"):
        preview.add_argument(flag, required=True)
    preview.add_argument("--track", required=True, action="append", help="Exact Arrangement track name. Repeat per stem.")
    preview.add_argument("--effects", choices=("on", "off"), required=True,
                         help="Include Return and Main Effects for each output.")
    preview.add_argument("--set-open-plan", type=Path, required=True)
    preview.add_argument("--json", action="store_true")
    for action in ("apply-stems", "verify-stems", "recover-stems"):
        parser = actions.add_parser(action)
        parser.add_argument("--plan", type=Path, required=True)
        parser.add_argument("--json", action="store_true")
        if action == "apply-stems":
            parser.add_argument("--expected-plan-id", required=True)
        if action == "recover-stems":
            parser.add_argument("--sha256", required=True, help="Bundle SHA-256 reported by verify-stems.")


def _render_command(args):
    if not args.action.endswith(("-stems", "-session-clip")):
        return render_command(args)
    try:
        if args.action == "plan-session-clip":
            result = plan_session_clip(args.track, args.scene, args.output, args.set_open_plan)
        elif args.action == "verify-session-clip":
            result = verify_session_clip(args.plan, args.expected_plan_id)
        elif args.action == "publish-session-clip":
            result = publish_session_clip(args.receipt, args.expected_receipt_id)
        elif args.action == "plan-stems":
            result = plan_stems(args.set, args.start_beat, args.length_beats, args.out_dir, args.constant_tempo,
                                args.track, args.effects, args.set_open_plan, WindowsRenderDialog())
        elif args.action == "apply-stems":
            result = apply_stems(args.plan, args.expected_plan_id, WindowsRenderDialog())
        elif args.action == "recover-stems":
            result = recover_stems(args.plan, args.sha256)
        else:
            result = verify_stems(args.plan)
    except (RenderError, DialogError, OSError) as error:
        return {"status": "rejected", "error": {"code": "render_unavailable", "message": str(error)}}, 1
    return result, int(result["status"] == "dispatch_unknown")


def _set_parser(commands):
    actions = commands.add_parser("set", help="Open or save a Live Set.").add_subparsers(
        dest="action", required=True)
    plan = actions.add_parser("plan-open", help="Preview the target and record a fresh Live log checkpoint.")
    for name in ("root", "set", "log"):
        plan.add_argument(f"--{name}", type=Path, required=True)
    plan.add_argument("--from-set", help="Current Set title with Live's Open dialog already prepared.")
    plan.add_argument("--open-dialog", action="store_true", help="Open the dialog in the foreground Live window.")
    plan.add_argument("--json", action="store_true")
    save = actions.add_parser("plan-save", help="Preview saving changes to the active Set's existing file.")
    save.add_argument("--root", type=Path, required=True)
    save.add_argument("--set", type=Path, required=True)
    save.add_argument("--json", action="store_true")
    for name in ("apply-save", "verify-save"):
        action = actions.add_parser(name)
        action.add_argument("--plan", type=Path, required=True)
        action.add_argument("--expected-plan-id", required=name == "apply-save",
                            help="Require the exact previously reviewed plan ID.")
        action.add_argument("--json", action="store_true")
    save_as = actions.add_parser("plan-save-as", help="Preview a guided Save As beside the source Set.")
    for name in ("root", "source", "destination"):
        save_as.add_argument(f"--{name}", type=Path, required=True)
    save_as.add_argument("--track-name", required=True, help="Exact track name expected in the new Set.")
    save_as.add_argument("--set-open-plan", type=Path, help="Verified source Set open plan for automated Save As.")
    save_as.add_argument("--from-set", help="Current Live window title before the edition suffix, with its dirty marker.")
    save_as.add_argument("--open-dialog", action="store_true", help="Open Save As in the foreground Live window.")
    save_as.add_argument("--json", action="store_true")
    apply_save = actions.add_parser("apply-save-as", help="Submit a prepared Save As dialog and verify the output.")
    apply_save.add_argument("--plan", type=Path, required=True)
    apply_save.add_argument("--expected-plan-id", required=True)
    apply_save.add_argument("--json", action="store_true")
    verify_save = actions.add_parser("verify-save-as", help="Check the saved output and source preservation.")
    verify_save.add_argument("--plan", type=Path, required=True)
    verify_save.add_argument("--expected-plan-id", help="Require the exact previously reviewed plan ID.")
    verify_save.add_argument("--json", action="store_true")
    for name in ("verify-open", "apply-open"):
        action = actions.add_parser(name)
        action.add_argument("--plan", type=Path, required=True)
        action.add_argument("--json", action="store_true")
        action.add_argument("--expected-plan-id", help="Require the exact previously reviewed plan ID.")
        if name == "apply-open":
            action.add_argument("--live-executable", type=Path, help="Installed Live executable for a cold open.")
    _saved_edit_parser(actions)


def _saved_edit_parser(actions):
    fade = actions.add_parser("fade", help="Preview or publish fades on a new copy of a saved Set.")
    _set_copy_range_options(fade)
    fade.add_argument("--fade-in-seconds", type=float)
    fade.add_argument("--fade-out-seconds", type=float)
    media = actions.add_parser("sample-reference", help="Relink or replace an Arrangement sample in a saved Set copy.")
    _set_copy_range_options(media)
    media.add_argument("--reference-track", required=True)
    media.add_argument("--reference-scene", type=int, required=True)
    media.add_argument("--mode", choices=("relink", "replace"), required=True)
    comp = actions.add_parser("comp", help="Promote one whole audio take in a copy of a saved Set.")
    _set_copy_range_options(comp)
    comp.add_argument("--take-lane", type=int, required=True)
    point = actions.add_parser("volume-point", help="Replace one Arrangement volume point in a saved Set copy.")
    _set_copy_range_options(point)
    point.add_argument("--beat", type=float, required=True)
    point.add_argument("--linear-gain", type=float, required=True)
    reorder = actions.add_parser("track-order", help="Reorder ungrouped tracks in a saved Set copy.")
    _set_copy_track_options(reorder)
    reorder.add_argument("--to-position", type=int, required=True)
    bounce = actions.add_parser("verify-bounce", help="Verify a frozen MIDI track and the resulting audio delivery copy.")
    for name in ("root", "source", "frozen", "bounced"):
        bounce.add_argument(f"--{name}", type=Path, required=True)
    bounce.add_argument("--track-name", required=True)
    bounce.add_argument("--json", action="store_true")


def _set_copy_range_options(action):
    _set_copy_track_options(action)
    action.add_argument("--start-beat", type=float, required=True)
    action.add_argument("--end-beat", type=float, required=True)


def _set_copy_track_options(action):
    for name in ("root", "source", "destination"):
        action.add_argument(f"--{name}", type=Path, required=True)
    action.add_argument("--track-name", required=True)
    action.add_argument("--apply", metavar="PREVIEW_ID")
    action.add_argument("--json", action="store_true")


type Outcome = tuple[dict, int]


def _archive_parser(commands) -> None:
    archive = commands.add_parser("archive", help="Snapshot, restore or retire a saved Project.")
    archive_actions = archive.add_subparsers(dest="action", required=True)
    for action in ("snapshot", "restore", "retire"):
        operation = archive_actions.add_parser(action)
        operation.add_argument("--root", type=Path, required=True)
        operation.add_argument("--source", type=Path, required=True)
        operation.add_argument("--destination", type=Path, required=True)
        operation.add_argument("--apply", metavar="PREVIEW_ID", help="Publish the exact previewed operation.")
        operation.add_argument("--json", action="store_true")
        if action == "retire":
            operation.add_argument("--archive", type=Path, required=True, help="Verified snapshot directory.")
            operation.add_argument("--restored", type=Path, required=True, help="Restored Project opened in Live.")
            operation.add_argument("--confirm-reviewed", action="store_true",
                                   help="Confirm the source is closed and reopen and dependency checks passed.")
    dependencies = archive_actions.add_parser("dependencies", help="Classify references collected from Live.")
    dependencies.add_argument("--project", type=Path, required=True)
    dependencies.add_argument("--media", type=Path, action="append", default=[])
    dependencies.add_argument("--set", dest="saved_sets", type=Path, action="append", default=[],
                              help="Read recorded file paths in this saved Set within the Project.")
    dependencies.add_argument("--requires", type=_runtime_requirement, action="append", default=[])
    dependencies.add_argument("--json", action="store_true")


def build_parser() -> Parser:
    parser = Parser(prog="liveops", description="Inventory saved Ableton Live Sets and library files.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("capabilities", help="Report execution routes and recorded host verification.").add_argument(
        "--json", action="store_true", help="Print compact JSON.")
    list_sets = commands.add_parser("list-sets", help="Scan a folder for saved Sets.")
    list_sets.add_argument("--root", action="append", required=True, type=Path, help="Folder to scan.")
    list_sets.add_argument("--include-backups", action="store_true", help="Include Project Backup folders.")
    list_sets.add_argument("--json", action="store_true", help="Print compact JSON.")
    _library_parser(commands)
    _set_parser(commands)
    _render_parser(commands)
    audio = commands.add_parser("audio", help="Analyze an existing WAV with local Ollama.")
    audio_actions = audio.add_subparsers(dest="action", required=True)
    analyze = audio_actions.add_parser("analyze", help="Send PCM WAV audio to Gemma for text analysis.")
    analyze.add_argument("--wav", type=Path, required=True, help="Existing WAV, up to 30 seconds.")
    analyze.add_argument("--model", default=AUDIO_MODEL, help="Local audio model (default: %(default)s).")
    analyze.add_argument("--prompt", default=DEFAULT_PROMPT, help="Listening question and optional Set context.")
    analyze.add_argument("--expected-sha256", help="Require the WAV to match a verified export digest.")
    analyze.add_argument("--json", action="store_true", help="Print compact JSON.")
    listen = audio_actions.add_parser("listen-session", help="Bounce one Session loop in a copy and ask local Gemma.")
    listen.add_argument("--track", required=True, help="Exact Session track name.")
    listen.add_argument("--scene", type=_integer("Scene", 1), required=True)
    listen.add_argument("--root", required=True, type=Path, help="Approved root for the open saved Set.")
    listen.add_argument("--output-root", required=True, type=Path, help="Existing folder outside the source Project.")
    listen.add_argument("--log", required=True, type=Path, help="The current Ableton Live log.")
    listen.add_argument("--prompt", default=DEFAULT_LISTEN_PROMPT)
    listen.add_argument("--json", action="store_true")
    _archive_parser(commands)
    return parser


def _inventory(args: argparse.Namespace) -> Outcome:
    if len(args.root) != 1:
        raise UsageError("Specify --root exactly once.")
    result = scan(args.root[0], include_backups=args.include_backups)
    return result, int(result["status"] != "complete")


def _set_command(args: argparse.Namespace) -> Outcome:
    if args.action in SAVED_SET_EDITS:
        return SAVED_SET_EDITS[args.action](args)
    if args.action in {"plan-save-as", "apply-save-as", "verify-save-as"}:
        return save_as_command(args)
    if args.action in {"plan-save", "apply-save", "verify-save"}:
        return save_command(args)
    try:
        if args.action == "plan-open":
            result = plan_set_open(args.root, args.set, args.log, from_set=args.from_set,
                                   open_dialog=args.open_dialog)
        elif args.action == "apply-open":
            result = apply_set_open(args.plan, args.live_executable, expected_plan_id=args.expected_plan_id)
        elif args.action == "verify-open":
            result = verify_set_open(args.plan, expected_plan_id=args.expected_plan_id)
        else:
            raise UsageError("Unknown Set action.")
    except (OSError, SetOpenError, DialogError) as error:
        result = {"status": "rejected", "error": {"code": "set_open_unavailable", "message": str(error)}}
    return result, int(result["status"] in {"open_unverified", "rejected"})


def _archive_command(args: argparse.Namespace) -> Outcome:
    try:
        if args.action == "dependencies":
            result = report_dependencies(args.project, args.media, args.requires, args.saved_sets)
        elif args.action == "retire":
            result = retire_project(args.root, args.source, args.destination, args.archive, args.restored,
                                    expected=args.apply, reviewed=args.confirm_reviewed)
        elif args.action in {"snapshot", "restore"}:
            result = project_archive(args.action, args.root, args.source, args.destination, expected=args.apply)
        else:
            raise UsageError("Unknown archive action.")
    except OSError as error:
        raise ArchiveError(str(error)) from error
    exit_status = int(any(item["status"] == "unavailable" for item in result.get("saved_sets", [])))
    return result, exit_status


def _guided_plan(args: argparse.Namespace, config, root) -> dict:
    result = plan_load(config, root, args.relative_path, args.set_title, args.track, args.scene)
    if (args.inspection is None) != (args.observed_set_title is None):
        raise UsageError("Provide --inspection and --observed-set-title together.")
    if args.inspection is not None:
        result["target_observation"] = inspect_destination(
            args.inspection, args.observed_set_title, result["destination"])
    if args.expect_parameter:
        if result["asset"]["type"] != "preset" or args.inspection is None:
            raise LoadPlanError("Parameter expectations require an indexed preset and a destination inspection.")
        values = dict(args.expect_parameter)
        if len(values) != len(args.expect_parameter):
            raise LoadPlanError("Supply each expected parameter name once.")
        result["parameter_expectations"] = values
    return result


def _device_load_parser(actions, route, description):
    plan = actions.add_parser(f"plan-{route}", help=f"Preview a {description} append.")
    plan.add_argument("--profile", default="local")
    plan.add_argument("--item", required=True, help="Catalogue item ID from browser-search.")
    plan.add_argument("--track", required=True, help="Exact destination track name.")
    plan.add_argument("--set-open-plan", type=Path, required=True)
    apply = actions.add_parser(f"apply-{route}", help=f"Submit the exact approved {description} append once.")
    verify = actions.add_parser(f"verify-{route}", help=f"Read back the {description} append.")
    for command in (plan, apply, verify):
        command.add_argument("--config", type=Path)
        command.add_argument("--json", action="store_true")
    for command in (apply, verify):
        command.add_argument("--plan", type=Path, required=True)
        command.add_argument("--expected-plan-id", required=True)


def _live_clip_parser(actions):
    plan = actions.add_parser("plan-live-clip-load", help="Preview a Live Clip drop into a blank Session track.")
    plan.add_argument("relative_path", help="Exact indexed .alc filename in the prepared Browser Place.")
    plan.add_argument("--root", required=True)
    plan.add_argument("--set-open-plan", type=Path, required=True)
    plan.add_argument("--track", required=True)
    plan.add_argument("--scene", type=_integer("Scene", 1), required=True)
    apply = actions.add_parser("apply-live-clip-load", help="Drop the exact approved .alc once and read it back.")
    verify = actions.add_parser("verify-live-clip-load", help="Read back an attempted .alc drop without dispatch.")
    for command in (plan, apply, verify):
        command.add_argument("--config", type=Path)
        command.add_argument("--json", action="store_true")
    for command in (apply, verify):
        command.add_argument("--plan", type=Path, required=True)
        command.add_argument("--expected-plan-id", required=True)


DEVICE_LOAD_COMMANDS = {f"{action}-{route}": (action, adapter) for action in ("plan", "apply", "verify")
                        for route, adapter in (("native-insert", NATIVE_ADAPTER), ("browser-load", BROWSER_ADAPTER))}


def _device_load_command(args):
    config = load_config(args.config)
    action, adapter = DEVICE_LOAD_COMMANDS[args.action]
    if action == "plan":
        return plan_native_insert(config, args.profile, args.item, args.track, args.set_open_plan, adapter=adapter), 0
    apply = action == "apply"
    command = apply_native_insert if apply else verify_native_insert
    result = command(config, args.plan, args.expected_plan_id, adapter=adapter)
    return result, int(result["status"] != ("submitted" if apply else "verified"))


def _live_clip_command(args):
    config = load_config(args.config)
    if args.action == "plan-live-clip-load":
        return plan_live_clip_load(config, config.select(args.root)[0], args.relative_path,
                                   args.track, args.scene, args.set_open_plan), 0
    operation = apply_live_clip_load if args.action == "apply-live-clip-load" else verify_live_clip_load
    result = operation(config, args.plan, args.expected_plan_id)
    return result, int(result["status"] != "verified")


LIBRARY_HOST_LOADS = dict.fromkeys(DEVICE_LOAD_COMMANDS, _device_load_command) | dict.fromkeys(
    ("plan-live-clip-load", "apply-live-clip-load", "verify-live-clip-load"), _live_clip_command)


def _browser_index_command(args):
    config = load_config(args.config)
    if args.action == "browser-refresh":
        return refresh_browser(config, args.profile, args.scope)
    if args.action == "browser-resolve":
        return resolve_catalogue(config, args.profile, args.id, args.set_open_plan), 0
    if args.action == "browser-annotate":
        return annotate_browser(config, args.profile, args.id, args.evidence), 0
    if args.action == "browser-link-file":
        return link_browser_file(config, config.select(args.root)[0], args.relative_path, args.plan,
                                 args.expected_plan_id), 0
    return search_browser(config, args.profile, args.query, args.scope, args.id, args.limit, args.offset,
                          use=args.use, favorites=args.favorites), 0


def _indexed_command(args: argparse.Namespace) -> Outcome:
    config = load_config(args.config)
    roots = config.select(args.root)
    if args.action == "refresh":
        status, result = refresh_library(config, roots, args.max_entries)
        return result, status
    if args.action == "plan-load":
        return _guided_plan(args, config, roots[0]), 0
    if args.action == "plan-sample-load":
        return plan_sample_load(config, roots[0], args.relative_path, args.track, args.scene, args.set_open_plan), 0
    if args.action == "search":
        result = search_index(config.index, roots, args.query, args.asset_type, args.limit, args.offset,
                              owner=config.filename)
        if args.include_browser:
            result["browser"] = search_browser(config, args.browser_profile, args.query,
                                               limit=args.limit, offset=args.browser_offset)
        return result, 0
    raise UsageError("Unknown library action.")


def _library_command(args: argparse.Namespace) -> Outcome:
    if args.action == "pack-status":
        return pack_status_command()
    if args.action == "setup":
        requested = {option: value for option in SETUP_ROOTS if (value := getattr(args, option)) is not None}
        return setup_library(args.config, requested, dry_run=args.dry_run, config_only=args.config_only,
                             max_entries=args.max_entries)
    if handler := LIBRARY_COMMANDS.get(args.action):
        return handler(args)
    if args.action == "verify-load":
        result = verify_sample_load(args.plan, args.before, args.after, args.clip, args.observed_set_title)
    elif args.action == "stage-sample-bridge":
        result = stage_sample_bridge(args.abletonosc, args.output)
    elif args.action == "apply-sample-load":
        result = apply_sample_load(args.plan, args.expected_plan_id)
        return result, int(result["status"] == "dispatch_unknown")
    elif args.action == "verify-sample-load":
        result = verify_automated_sample_load(args.plan, args.expected_plan_id)
    elif args.action == "verify-device-load":
        result = verify_device_load(args.plan, args.before, args.after, args.before_chain,
                                    args.after_chain, args.observed_set_title, args.device_name, args.parameters)
    elif args.action == "plan-native-device":
        result = plan_native_device(args.name, args.category, args.set_title, args.track, args.inspection,
                                    args.observed_set_title, args.before_chain)
    else:
        raise UsageError("Unknown library action.")
    return result, 0


LIBRARY_COMMANDS = (LIBRARY_HOST_LOADS
                    | dict.fromkeys(("plan-pack-download", "apply-pack-download", "verify-pack-download"),
                                    pack_download_command)
                    | dict.fromkeys(("refresh", "plan-load", "plan-sample-load", "search"), _indexed_command)
                    | dict.fromkeys(("browser-refresh", "browser-search", "browser-resolve", "browser-annotate",
                                     "browser-link-file"), _browser_index_command))


def dispatch(args: argparse.Namespace) -> Outcome:
    if args.command == "capabilities":
        return report(), 0
    if args.command == "audio" and args.action == "listen-session":
        return session_listen_command(args)
    handler = {"render": _render_command, "set": _set_command, "list-sets": _inventory,
               "archive": _archive_command, "library": _library_command, "audio": audio_command}.get(args.command)
    if handler is None:
        raise UsageError("Unknown command.")
    return handler(args)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = build_parser()
    args = None
    try:
        args = parser.parse_args(argv)
        result, exit_status = dispatch(args)
    except (UsageError, ConfigError) as error:
        if "--json" in argv:
            code = "usage" if isinstance(error, UsageError) else "config"
            _print_json({"error": {"code": code, "message": str(error)}}, True)
        parser.print_usage(sys.stderr)
        print(f"liveops: {error}", file=sys.stderr)
        return 2
    except LoadPlanError as error:
        code = ("load_plan_unavailable" if args.action in {"plan-load", "plan-native-device", "plan-native-insert", "plan-browser-load", "plan-sample-load", "plan-live-clip-load",
                                                          "stage-sample-bridge"} else "load_unverified")
        _print_json({"error": {"code": code, "message": str(error)}}, args.json)
        return 1
    except ArchiveError as error:
        _print_json({"error": {"code": "archive_unavailable", "message": str(error)}}, args.json)
        return 1
    except BrowserUnavailable as error:
        _print_json({"error": {"code": "browser_unavailable", "message": str(error)}}, args.json)
        return 1
    except (LibraryIndexError, OSError, sqlite3.Error) as error:
        _print_json({"error": {"code": "index_unavailable", "message": str(error)}}, args.json)
        return 1
    except KeyboardInterrupt:
        if args is None or args.command not in {"library", "archive", "render", "audio"}:
            raise
        result = {"status": "cancelled"}
        if args.command == "library":
            result["roots"] = []
        _print_json(result, args.json)
        return 130

    _print_json(result, args.json)
    return exit_status
