"""Preview, save and verify the active Set at its existing path."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
from tempfile import gettempdir
from time import monotonic, sleep

from .filesystem import linked_directory_component
from .live_set_identity import SetPathError, require_saved_set_path
from .render_windows import DialogError, WindowsLiveDialog
from .set_save import SetSaveError, _digest, _file_identity, _plan_id, _saved_tracks


@contextmanager
def _connection():
    try:
        from livecontrol.errors import LiveControlError
        from livecontrol.osc import Connection
    except ModuleNotFoundError as error:
        raise SetSaveError("Install LiveControl in the LiveOps environment for Set Save.") from error
    try:
        with Connection(3) as connection:
            yield connection
    except LiveControlError as error:
        raise SetSaveError(str(error)) from error


def _save_path(root, path):
    root, path = (Path(os.path.abspath(value)) for value in (root, path))
    if path == root or not path.is_relative_to(root) or path.suffix.casefold() != ".als":
        raise SetSaveError("Choose an existing .als file below the specified root.")
    if linked_directory_component(path.parent) is not None:
        raise SetSaveError("Choose a Set outside linked directories.")
    return root, path


def _file_state(path):
    identity = _file_identity(path)
    if path.lstat().st_nlink != 1:
        raise SetSaveError("Choose a Set with a single filesystem link.")
    digest = _digest(path)
    if _file_identity(path) != identity:
        raise SetSaveError("The saved Set changed while it was being read.")
    return {"identity": list(identity), "sha256": digest}


def plan_save(root, path):
    root, path = _save_path(root, path)
    with _connection() as connection:
        require_saved_set_path(connection, path)
        before = _file_state(path)
        window = WindowsLiveDialog().observe_save_window(path.stem + "*")
        if window["enabled"] != "True":
            raise SetSaveError("Close the current Live dialog before planning Save.")
        require_saved_set_path(connection, path)
    plan = {"status": "save_plan", "root": str(root), "set": str(path), "before": before, "window": window}
    return plan | {"id": _plan_id(plan)}


def _load_save_plan(plan_path, expected_id):
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        identifier = plan.pop("id")
        if plan["status"] != "save_plan" or identifier != _plan_id(plan):
            raise SetSaveError("The Save plan changed. Preview it again.")
        if expected_id is not None and identifier != expected_id:
            raise SetSaveError("The Save plan differs from the approved plan ID.")
        _, path = _save_path(plan["root"], plan["set"])
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise SetSaveError("Provide a valid Set Save plan.") from error
    return plan, path


def _verify_saved(plan, path, adapter, connection):
    require_saved_set_path(connection, path)
    window = adapter.observe_save_window(path.stem)
    if (window["enabled"] != "True" or any(window[key] != plan["window"][key]
                                          for key in ("process", "process_started", "window"))):
        raise SetSaveError("The clean Set is unconfirmed in the original Live window.")
    saved = _file_state(path)
    if saved["sha256"] == plan["before"]["sha256"]:
        raise SetSaveError("The saved Set digest is unchanged.")
    _saved_tracks(path)
    if list(_file_identity(path)) != saved["identity"]:
        raise SetSaveError("The saved Set changed during verification.")
    require_saved_set_path(connection, path)
    return {"status": "save_output_verified", "set": str(path), "previous_sha256": plan["before"]["sha256"],
            "saved_sha256": saved["sha256"]}


def verify_save(plan_path, expected_id=None):
    plan, path = _load_save_plan(plan_path, expected_id)
    with _connection() as connection:
        return _verify_saved(plan, path, WindowsLiveDialog(), connection)


def apply_save(plan_path, expected_id):
    plan, path = _load_save_plan(plan_path, expected_id)
    adapter = WindowsLiveDialog()
    attempt = Path(gettempdir()) / (".abletonops-save-" + expected_id)
    with _connection() as connection:
        require_saved_set_path(connection, path)
        if _file_state(path) != plan["before"]:
            raise SetSaveError("The saved Set changed after preview. Run verify-save before planning another save.")
        require_saved_set_path(connection, path)
        try:
            with attempt.open("xb"):
                pass
        except FileExistsError as error:
            raise SetSaveError("This Save was already attempted. Run verify-save before retrying.") from error
        return _dispatch_save(plan, path, adapter, connection, attempt)


def _dispatch_save(plan, path, adapter, connection, attempt):
    try:
        adapter.dispatch_save(path.stem + "*", plan["window"])
    except DialogError as error:
        if not error.uncertain:
            attempt.unlink()
            raise
        return _unknown(path, error)
    except (OSError, KeyboardInterrupt) as error:
        return _unknown(path, error)

    deadline = monotonic() + 15
    problem = "Live did not confirm the save."
    try:
        while monotonic() < deadline:
            try:
                return _verify_saved(plan, path, adapter, connection)
            except (OSError, DialogError, SetSaveError) as error:
                problem = str(error)
            sleep(0.25)
    except (KeyboardInterrupt, SetPathError) as error:
        return _unknown(path, error)
    return _unknown(path, problem)


def _unknown(path, error):
    return {"status": "dispatch_unknown", "set": str(path),
            "message": str(error) or "Inspect Live and run verify-save before retrying."}


def save_command(args):
    try:
        if args.action == "plan-save":
            result = plan_save(args.root, args.set)
        elif args.action == "apply-save":
            result = apply_save(args.plan, args.expected_plan_id)
        else:
            result = verify_save(args.plan, args.expected_plan_id)
    except (OSError, SetSaveError, SetPathError, DialogError) as error:
        result = {"status": "rejected", "error": {"code": "set_save_unverified", "message": str(error)}}
    return result, int(result["status"] in {"rejected", "dispatch_unknown"})
