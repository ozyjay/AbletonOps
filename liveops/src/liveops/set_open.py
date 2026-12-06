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


EXE = "Ableton Live 12 Suite.exe"
MAX_LOG_DELTA = 4 * 1024 * 1024
LOADING = re.compile(r'Loading document "(.+\.als)"$', re.IGNORECASE)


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
    start = 0 if cursor["line_boundary"] else data.find(b"\n") + 1
    complete = data[start:data.rfind(b"\n") + 1]
    return complete.decode("utf-8", errors="replace").splitlines()


def _opened_file(lines):
    candidate = completed = None
    loaded = exchanging = False
    for line in lines:
        _, marker, event = line.partition(": info: ")
        if not marker:
            continue
        match = LOADING.fullmatch(event)
        if match or event.startswith(("Default App: Open document:", "Default App: Begin OnQuit")):
            candidate = Path(match[1]) if match else None
            completed = None
            loaded = exchanging = False
        elif event.startswith("Loaded document was created by Ableton Live "):
            loaded = candidate is not None
        elif event == "Default App: Begin ExchangeDocument":
            completed = None
            exchanging = loaded
        elif event == "Default App: End ExchangeDocument":
            completed = candidate if exchanging else None
            candidate = None
            loaded = exchanging = False
    return completed


def plan_set_open(root, path, log):
    root, path, identity = _saved_set(root, path)
    log = log.resolve(strict=True)
    plan = {"status": "open_plan", "root": str(root), "set": str(path), "set_identity": identity,
            "log": str(log), "cursor": _cursor(log)}
    return plan | {"id": _fingerprint(plan)}


def _load_plan(plan_path):
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        identifier = plan.pop("id")
        if plan["status"] != "open_plan" or identifier != _fingerprint(plan):
            raise SetOpenError("The Set open plan changed. Preview it again.")
        _, target, identity = _saved_set(plan["root"], plan["set"])
        if identity != plan["set_identity"]:
            raise SetOpenError("The target Set changed. Preview it again.")
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise SetOpenError("Provide a valid Set open plan.") from error
    return plan, target


def _observe_open(log, cursor, target):
    result = {"status": "open_unverified", "set": str(target), "evidence": "live_log"}
    observed = _opened_file(_fresh_lines(log, cursor))
    if observed == target:
        return result | {"status": "open_observed"}
    return result


def verify_set_open(plan_path):
    plan, target = _load_plan(plan_path)
    return _observe_open(Path(plan["log"]), plan["cursor"], target)


@contextmanager
def _cold_launch_lock():
    if os.name != "nt":
        raise SetOpenError("Launching Live requires Windows.")
    import msvcrt

    with (Path(gettempdir()) / "AbletonOps-cold-open.lock").open("ab") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise SetOpenError("Another LiveOps cold open is in progress.") from error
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


def apply_set_open(plan_path, executable):
    plan, target = _load_plan(plan_path)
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
                if _observe_open(log, cursor, target)["status"] == "open_observed":
                    return result | {"status": "open_observed", "process_id": process.pid}
                sleep(0.25)
        except (SetOpenError, OSError, KeyboardInterrupt) as error:
            return result | {"process_id": process.pid, "message": str(error)}
        return result | {"process_id": process.pid, "message": "Live did not confirm the open. Inspect Live before retrying."}
