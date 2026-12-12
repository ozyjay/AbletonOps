"""Preview and verify a guided Save As to a new file beside its source."""

from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import stat
from time import monotonic, sleep

from .filesystem import is_link, linked_directory_component
from .render_windows import DialogError, WindowsLiveDialog
from .saved_set_xml import SavedSetXmlError, parse_saved_set
from .set_open import SetOpenError, verify_set_open


class SetSaveError(Exception):
    pass


def _paths(root, source, destination):
    root, source, destination = (Path(os.path.abspath(path)) for path in (root, source, destination))
    if (not source.is_relative_to(root) or source.parent != destination.parent
            or any(path.suffix.casefold() != ".als" for path in (source, destination))
            or source.name.casefold() == destination.name.casefold()):
        raise SetSaveError("Choose a new .als name beside the source Set under the specified root.")
    if linked_directory_component(source.parent) is not None:
        raise SetSaveError("Choose a Set outside linked directories.")
    return root, source, destination


def _file_identity(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or is_link(info):
        raise SetSaveError(f"Expected an ordinary .als file at {path}.")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


class _SavedTracks:
    """Collect effective names from the saved track list without retaining the Set XML."""

    def __init__(self):
        self.path = []
        self.has_track_list = False
        self.names = set()

    def start(self, tag, attrs):
        self.path.append(tag)
        if self.path == ["Ableton", "LiveSet", "Tracks"]:
            self.has_track_list = True
        if (len(self.path) == 6 and self.path[:3] == ["Ableton", "LiveSet", "Tracks"]
                and self.path[-2:] == ["Name", "EffectiveName"]):
            self.names.add(attrs.get("Value"))

    def end(self, _tag):
        self.path.pop()

    def close(self):
        return self.names if self.has_track_list else None


def _saved_tracks(path):
    try:
        tracks = parse_saved_set(path, _SavedTracks())
    except SavedSetXmlError as error:
        raise SetSaveError("The destination is not a complete saved Ableton Set.") from error
    if tracks is None:
        raise SetSaveError("The destination lacks an Ableton Set track list.")
    return tracks


def _plan_id(plan):
    return sha256(json.dumps(plan, sort_keys=True).encode("utf-8")).hexdigest()


def _open_observation(open_plan, source):
    observed = verify_set_open(open_plan)
    if observed["status"] != "open_observed" or Path(observed["set"]) != source:
        raise SetSaveError("The Set open plan does not verify this source path.")
    return observed["observation_id"]


def plan_save_as(root, source, destination, track_name, *, open_plan=None, from_set=None, open_dialog=False):
    root, source, destination = _paths(root, source, destination)
    if not track_name.strip():
        raise SetSaveError("Provide the expected track name from the Set in Live.")
    if os.path.lexists(destination):
        raise SetSaveError("The Save As destination is occupied.")
    identity = _file_identity(source)
    digest = _digest(source)
    if _file_identity(source) != identity or os.path.lexists(destination):
        raise SetSaveError("The source or destination changed during preview.")
    plan = {"schema": 3, "status": "save_as_plan_v3", "root": str(root), "source": str(source), "destination": str(destination),
            "source_sha256": digest, "track_name": track_name}
    if (open_plan is None) != (from_set is None) or (open_dialog and open_plan is None):
        raise SetSaveError("Provide --set-open-plan and --from-set together for a prepared Save As.")
    if open_plan is not None:
        if from_set not in {source.stem, source.stem + "*"}:
            raise SetSaveError("Use the source Set's exact current window title before the Live suffix.")
        open_plan = open_plan.resolve(strict=True)
        observation = _open_observation(open_plan, source)
        adapter = WindowsLiveDialog()
        dialog = adapter.prepare_save_as(from_set) if open_dialog else adapter.observe_save_as(from_set)
        plan["prepared_dialog"] = {"open_plan": str(open_plan), "observation_id": observation,
                                   "title": from_set, "dialog": dialog}
    return plan | {"id": _plan_id(plan)}


def _load_plan(plan_path, expected_id=None):
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        identifier = plan.pop("id")
        format_pair = plan.get("schema", 1), plan["status"]
        if format_pair not in {(1, "save_as_plan"), (2, "save_as_plan"), (3, "save_as_plan_v3")} or identifier != _plan_id(plan):
            raise SetSaveError("The Save As plan changed. Preview it again.")
        if expected_id is not None and identifier != expected_id:
            raise SetSaveError("The Save As plan differs from the approved plan ID.")
        _, source, destination = _paths(plan["root"], plan["source"], plan["destination"])
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise SetSaveError("Provide a valid Save As plan.") from error
    return plan, source, destination


def _verify_output(plan, source, destination):
    source_identity = _file_identity(source)
    destination_identity = _file_identity(destination)
    if source_identity[:2] == destination_identity[:2]:
        raise SetSaveError("The destination points to the same file as the source.")
    if plan["track_name"] not in _saved_tracks(destination):
        raise SetSaveError("The expected track name is absent from the saved destination.")
    destination_digest = _digest(destination)
    if _digest(source) != plan["source_sha256"]:
        raise SetSaveError("The original Set's contents changed after preview.")
    if (_file_identity(source) != source_identity or _file_identity(destination) != destination_identity
            or linked_directory_component(source.parent) is not None):
        raise SetSaveError("The source or destination changed during verification.")
    return {"status": "save_as_output_verified", "source": str(source), "destination": str(destination),
            "destination_sha256": destination_digest, "track_name": plan["track_name"]}


def verify_save_as(plan_path, expected_id=None):
    return _verify_output(*_load_plan(plan_path, expected_id))


def apply_save_as(plan_path, expected_id):
    plan, source, destination = _load_plan(plan_path, expected_id)
    if plan.get("schema") != 3:
        raise SetSaveError("Verify the old Save As outcome and capture a fresh preview before applying.")
    prepared = plan.get("prepared_dialog")
    if not prepared:
        raise SetSaveError("Preview the prepared Save As dialog before applying.")
    if _open_observation(Path(prepared["open_plan"]), source) != prepared["observation_id"]:
        raise SetSaveError("The Set was reopened after the Save As preview.")
    adapter = WindowsLiveDialog()
    title, evidence = prepared["title"], prepared["dialog"]
    identity = _file_identity(source)
    if (_digest(source) != plan["source_sha256"] or _file_identity(source) != identity
            or os.path.lexists(destination)):
        raise SetSaveError("The original Set or destination changed after preview.")

    attempt = _reserve_attempt(expected_id)
    try:
        adapter.dispatch_save_as(title, evidence, destination)
    except DialogError as error:
        if not error.uncertain:
            attempt.unlink()
            raise
        return _unverified(destination, error)
    except (OSError, KeyboardInterrupt) as error:
        return _unverified(destination, error)

    return _wait_for_save_as(plan, source, destination, adapter, evidence)


def _reserve_attempt(expected_id: str) -> Path:
    # An uncertain submission leaves its receipt so the same plan cannot dispatch again.
    local = os.environ.get("LOCALAPPDATA")
    if not local or not Path(local).is_absolute():
        raise SetSaveError("A local application data directory is required to record Save As attempts.")
    directory = Path(local) / "AbletonOps" / "LiveOps" / "save-as-attempts"
    directory.mkdir(parents=True, exist_ok=True)
    attempt = directory / expected_id
    try:
        with attempt.open("xb"):
            pass
    except FileExistsError as error:
        raise SetSaveError("This Save As was already attempted. Run verify-save-as before considering another plan.") from error
    return attempt


def _wait_for_save_as(plan, source, destination, adapter, evidence) -> dict:
    try:
        deadline = monotonic() + 30
        error = "Live did not confirm the save."
        while monotonic() < deadline:
            try:
                checked = _verify_output(plan, source, destination)
                active = adapter.active_saved_set(destination.stem)
                if (active.get("enabled") != "True" or any(
                        active.get(key) != evidence[key] for key in ("process", "process_started"))):
                    raise SetSaveError("The saved Set is unconfirmed in the original Live process.")
                return checked | {"active_title": destination.stem}
            except (OSError, DialogError, SetSaveError) as problem:
                error = str(problem)
                sleep(0.25)
    except KeyboardInterrupt as problem:
        return _unverified(destination, problem)
    return _unverified(destination, error)


def _unverified(destination, error):
    return {"status": "dispatch_unknown", "destination": str(destination),
            "message": str(error) or "Inspect Live and run verify-save-as before retrying."}


def save_as_command(args):
    try:
        if args.action == "plan-save-as":
            result = plan_save_as(args.root, args.source, args.destination, args.track_name,
                                  open_plan=args.set_open_plan, from_set=args.from_set, open_dialog=args.open_dialog)
        elif args.action == "apply-save-as":
            result = apply_save_as(args.plan, args.expected_plan_id)
        else:
            result = verify_save_as(args.plan, args.expected_plan_id)
    except (OSError, SetSaveError, SetOpenError, DialogError) as error:
        result = {"status": "rejected", "error": {"code": "set_save_unverified", "message": str(error)}}
    return result, int(result["status"] in {"rejected", "dispatch_unknown"})
