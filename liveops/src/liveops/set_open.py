"""Plan a saved Set open and verify fresh evidence from Live's log."""

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from tempfile import gettempdir
from time import monotonic, sleep

from .filesystem import is_link, linked_directory_component
from .render_windows import DialogError, WindowsLiveDialog


EXE = "Ableton Live 12 Suite.exe"
MAX_LOG_DELTA = 4 * 1024 * 1024
LOADING = re.compile(r'Loading document "(.+\.als)"$', re.IGNORECASE)
DOCUMENT_TRANSITIONS = ("Default App: Open document:", "Default App: Begin OnNew",
                        "Default App: Begin OnQuit", "Default App: Begin InitApplication")


class SetOpenError(Exception):
    pass


def _fingerprint(data):
    return sha256(json.dumps(data, sort_keys=True).encode("utf-8")).hexdigest()


def _saved_set(root, path):
    root, path = (Path(os.path.abspath(value)) for value in (root, path))
    if not path.is_relative_to(root) or path.suffix.lower() != ".als":
        raise SetOpenError("Choose a saved .als below the specified root.")
    if linked_directory_component(path.parent) is not None:
        raise SetOpenError("Choose a Set outside linked directories.")
    info = path.lstat()
    if is_link(info) or not stat.S_ISREG(info.st_mode):
        raise SetOpenError("Choose an ordinary saved .als file.")
    return root, path, [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]


def _cursor(log):
    with log.open("rb") as stream:
        info = os.fstat(stream.fileno())
        offset = info.st_size
        stream.seek(max(0, offset - 256))
        tail = stream.read(min(offset, 256))
    return {"device": info.st_dev, "inode": info.st_ino, "offset": offset,
            "checkpoint": sha256(tail).hexdigest(), "line_boundary": not tail or tail.endswith(b"\n")}


def _fresh_lines(log, cursor):
    with log.open("rb") as stream:
        info = os.fstat(stream.fileno())
        offset = cursor["offset"]
        if (info.st_dev, info.st_ino) != (cursor["device"], cursor["inode"]) or info.st_size < offset:
            raise SetOpenError("The Live log rotated or was truncated. Capture a new open plan.")
        stream.seek(max(0, offset - 256))
        if sha256(stream.read(min(256, offset))).hexdigest() != cursor["checkpoint"]:
            raise SetOpenError("The Live log changed before the checkpoint.")
        data = stream.read(MAX_LOG_DELTA + 1)
    if len(data) > MAX_LOG_DELTA:
        raise SetOpenError("The open attempt exceeded the log observation window.")
    lines = data.split(b"\n")
    for index, raw in enumerate(lines[:-1]):
        offset += len(raw) + 1
        if index or cursor["line_boundary"]:
            yield offset, raw.rstrip(b"\r").decode("utf-8", errors="replace")


def _opened_file(lines):
    candidate = completed = None
    loaded = exchanging = False
    for offset, line in lines:
        _, marker, event = line.partition(": info: ")
        if not marker:
            continue
        match = LOADING.fullmatch(event)
        if event.startswith(DOCUMENT_TRANSITIONS):
            candidate = None
            completed = None
            loaded = exchanging = False
        elif match:
            # Live also loads documents for resources such as the default MIDI
            # track. A bare load does not exchange the active Set.
            candidate = Path(match[1])
            loaded = exchanging = False
        elif event.startswith("Loaded document was created by Ableton Live "):
            loaded = candidate is not None
        elif event == "Default App: Begin ExchangeDocument":
            completed = None
            exchanging = loaded
        elif event == "Default App: End ExchangeDocument":
            completed = (candidate, offset, line) if exchanging else None
            candidate = None
            loaded = exchanging = False
    return completed


def plan_set_open(root, path, log, *, from_set=None, open_dialog=False):
    root, path, identity = _saved_set(root, path)
    log = log.resolve(strict=True)
    plan = {"status": "open_plan", "root": str(root), "set": str(path), "set_identity": identity,
            "log": str(log), "cursor": _cursor(log)}
    if from_set is None and open_dialog:
        raise SetOpenError("Provide --from-set to open the dialog in the reviewed Live window.")
    if from_set is not None:
        if not from_set.strip() or from_set.endswith("*"):
            raise SetOpenError("Resolve unsaved changes and provide the current Set title.")
        adapter = WindowsLiveDialog()
        observation = adapter.prepare_open(from_set) if open_dialog else adapter.observe_open(from_set)
        plan["prepared_dialog"] = {"from_set": from_set, "observation": observation}
    return plan | {"id": _fingerprint(plan)}


def _load_plan(plan_path, expected_plan_id=None):
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        identifier = plan.pop("id")
        if plan["status"] != "open_plan" or identifier != _fingerprint(plan):
            raise SetOpenError("The Set open plan changed. Preview it again.")
        if expected_plan_id is not None and identifier != expected_plan_id:
            raise SetOpenError("The Set open plan differs from the approved plan ID.")
        _, target, identity = _saved_set(plan["root"], plan["set"])
        if identity != plan["set_identity"]:
            raise SetOpenError("The target Set changed. Preview it again.")
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise SetOpenError("Provide a valid Set open plan.") from error
    return plan, target


def _observe_open(log, cursor, target):
    result = {"status": "open_unverified", "set": str(target), "evidence": "live_log"}
    observed = _opened_file(_fresh_lines(log, cursor))
    if observed is not None and observed[0] == target:
        return result | {"status": "open_observed", "observation_id": _fingerprint(
            (str(log), cursor["device"], cursor["inode"], observed[1], observed[2], str(target)))}
    return result


def verify_set_open(plan_path, *, expected_plan_id=None):
    plan, target = _load_plan(plan_path, expected_plan_id)
    return _observe_open(Path(plan["log"]), plan["cursor"], target)


@contextmanager
def _cold_launch_lock(filename="AbletonOps-cold-open.lock", busy="Another LiveOps Set open is in progress."):
    if os.name != "nt":
        raise SetOpenError("Launching Live requires Windows.")
    import msvcrt

    with (Path(gettempdir()) / filename).open("ab") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise SetOpenError(busy) from error
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def _require_live_closed():
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        result = subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-Command",
             "[System.Diagnostics.Process]::GetProcessesByName('Ableton Live 12 Suite').Length"],
            capture_output=True, text=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired as error:
        raise SetOpenError("Could not establish whether Live is closed.") from error
    count = result.stdout.strip()
    if result.returncode or not count.isdecimal():
        raise SetOpenError("Could not establish whether Live is closed.")
    if int(count):
        raise SetOpenError("Close Live before using automatic open. With Live open, use the guided Open dialog.")


def apply_set_open(plan_path, executable, *, expected_plan_id=None):
    plan, target = _load_plan(plan_path, expected_plan_id)
    if "prepared_dialog" in plan:
        if executable is not None:
            raise SetOpenError("The prepared Open dialog plan does not use --live-executable.")
        return _apply_prepared_dialog(plan, target)
    if executable is None:
        raise SetOpenError("Supply --live-executable for an open plan without a prepared dialog.")
    executable = executable.resolve(strict=True)
    if executable.name != EXE or not executable.is_file():
        raise SetOpenError(f"Choose the installed {EXE}.")
    log = Path(plan["log"])
    with _cold_launch_lock():
        _require_live_closed()
        _, _, identity = _saved_set(plan["root"], target)
        if identity != plan["set_identity"]:
            raise SetOpenError("The target Set changed before launch. Preview it again.")
        cursor = _cursor(log)
        # Launch the specified document in Live itself, without shell associations.
        process = subprocess.Popen([executable, target], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = monotonic() + 60
        result = {"status": "open_unverified", "set": str(target), "evidence": "live_log"}
        try:
            while process.poll() is None and monotonic() < deadline:
                observed = _observe_open(log, cursor, target)
                if observed["status"] == "open_observed":
                    return observed | {"process_id": process.pid}
                sleep(0.25)
        except (SetOpenError, OSError, KeyboardInterrupt) as error:
            return result | {"process_id": process.pid, "message": str(error)}
        return result | {"process_id": process.pid, "message": "Live did not confirm the open. Inspect Live before retrying."}


def _apply_prepared_dialog(plan, target):
    prepared = plan["prepared_dialog"]
    title, expected = prepared["from_set"], prepared["observation"]
    dialog = WindowsLiveDialog()
    log = Path(plan["log"])
    unverified = {"status": "open_unverified", "set": str(target), "evidence": "live_log"}
    with _cold_launch_lock():
        if dialog.observe_open(title) != expected:
            raise SetOpenError("Live Set or Open dialog evidence changed since planning.")
        _, _, identity = _saved_set(plan["root"], target)
        if identity != plan["set_identity"]:
            raise SetOpenError("The target Set changed before Open. Preview it again.")
        cursor = _cursor(log)
        try:
            dialog.dispatch_open(title, expected, target)
        except DialogError as error:
            if not error.uncertain:
                raise
            return unverified | {"message": str(error)}
        deadline = monotonic() + 30
        try:
            while monotonic() < deadline:
                observed = _observe_open(log, cursor, target)
                if observed["status"] == "open_observed":
                    return observed
                sleep(0.25)
        except (OSError, SetOpenError, KeyboardInterrupt) as error:
            return unverified | {"message": str(error) or "Open interrupted. Check Live before retrying."}
    return unverified | {"message": "Live did not confirm the open. Check for a save prompt before retrying."}
