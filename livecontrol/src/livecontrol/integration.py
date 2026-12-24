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

    def browser_page(self, *, scope=None, limit=None, parent=None, cursor=None, generation=None) -> dict:
        return self._backend.browser_page(scope, limit, parent, cursor, generation)

    def browser_resolve(self, item: str) -> dict:
        return self._backend.browser_resolve(item)

    def native_load_preview(self, item: str, track: str) -> dict:
        return self._backend.native_load_preview(item, track)

    def browser_load_preview(self, item: str, track: str) -> dict:
        return self._backend.browser_load_preview(item, track)

    def observe_live_clip(self, path: Path, track_index: int, scene: int, *, read_back: bool = False,
                          kind: str = "midi") -> dict:
        if track_index < 1 or scene < 1:
            raise LiveControlError("usage", "Track and scene positions start at one.")
        return self._backend.observe_live_clip(path, track_index, scene, read_back, kind)

    def native_load_submit(self, plan_id: str, preview: dict) -> dict:
        try:
            return self._backend.native_load_submit(plan_id, preview)
        except LiveControlError as error:
            status = "rejected" if error.code == "extension_rejected" else "dispatch_unknown"
            return {"status": status, "reason": str(error)}

    def native_load_observe(self, plan_id: str, preview: dict) -> dict:
        return self._backend.native_load_observe(plan_id, preview)

    def audio(self, track: int, scene: int) -> dict:
        return self._session.clip_properties(track, scene, "audio", None, None, False)

    def session_bounce_clip(self, track: int, scene: int) -> dict:
        return self._session.bounce_clip(track, scene)

    def session_bounce_state(self) -> dict:
        return self.inspect() | {
            "selected_clip": self._session.song_command("selection")["selection"].get("clip"),
            "transport": self._session.transport_command("status"),
        }

    def select_session_slot(self, track: str, scene: int) -> None:
        self._session.select_session_slot(track, scene)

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
