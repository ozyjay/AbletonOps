"""Serialize cooperating AbletonOps clients within a Windows session."""

from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from hashlib import sha256
from pathlib import Path
from tempfile import gettempdir


MUTEX_NAME = r"Local\AbletonOps.AbletonOSC"
WAIT_OBJECT_0 = 0x00000000
WAIT_ABANDONED = 0x00000080
WAIT_TIMEOUT = 0x00000102


class BridgeBusy(Exception):
    pass


def _retirement_path(observation_id):
    filename = sha256(observation_id.encode("utf-8")).hexdigest()
    return Path(gettempdir()) / "abletonops-retired-set-observations" / filename


def set_observation_retired(observation_id):
    try:
        _retirement_path(observation_id).lstat()
    except FileNotFoundError:
        return False
    return True


def retire_set_observation(observation_id):
    """Record retirement while the caller holds the Live bridge lock."""
    path = _retirement_path(observation_id)
    path.parent.mkdir(exist_ok=True)
    with path.open("xb"):
        pass


def reserve_clip_attempt(plan_id: str) -> None:
    """Share the attempt across restarts and cooperating servers for this user."""
    directory = Path(gettempdir()) / "abletonops-clip-attempts"
    directory.mkdir(exist_ok=True)
    with (directory / sha256(plan_id.encode()).hexdigest()).open("xb"):
        pass


@contextmanager
def live_bridge_lock(timeout_ms=2000):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateMutexW
    create.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    create.restype = wintypes.HANDLE
    wait = kernel.WaitForSingleObject
    wait.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    wait.restype = wintypes.DWORD
    release = kernel.ReleaseMutex
    release.argtypes = (wintypes.HANDLE,)
    release.restype = wintypes.BOOL
    close = kernel.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL

    mutex = create(None, False, MUTEX_NAME)
    if not mutex:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        status = wait(mutex, timeout_ms)
        if status == WAIT_TIMEOUT:
            raise BridgeBusy("Another AbletonOps client has the Live bridge busy.")
        if status not in (WAIT_OBJECT_0, WAIT_ABANDONED):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            yield
        finally:
            release(mutex)
    finally:
        close(mutex)
