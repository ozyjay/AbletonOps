"""Supported integration API for LiveOps. Keep optional host connections lazy."""

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .backend import Backend
from .backends import open_backend
from .delivery import inspect_stems
from .errors import LiveControlError
from .session import Session

API_VERSION = 1
__all__ = ["API_VERSION", "LiveControlError", "inspect_stems", "open_bridge"]


class Bridge:
    def __init__(self, backend: Backend):
        self._backend = backend
        self._session = Session(backend)

    def saved_path(self) -> Path:
        return self._backend.saved_path()

    def inspect(self) -> dict:
        return self._session.inspect()

    def audio(self, track: int, scene: int) -> dict:
        return self._session.clip_properties(track, scene, "audio", None, None, False)

    def submit_sample(self, plan_id: str, path: Path, index: int, track: str,
                      scene: int, sample: Path) -> tuple | None:
        if index < 1 or scene < 1:
            raise LiveControlError("usage", "Track and scene positions start at one.")
        try:
            return self._backend.submit_sample(plan_id, path, index, track, scene, sample)
        except LiveControlError:
            # A lost reply still requires read-back before any further action.
            return None


@contextmanager
def open_bridge(timeout: float = 3) -> Iterator[Bridge]:
    with open_backend(timeout) as backend:
        yield Bridge(backend)
