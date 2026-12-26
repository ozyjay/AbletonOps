"""Read-only Browser pages backed by bounded, rechecked Live observations."""

from collections import OrderedDict
from secrets import token_hex
from time import monotonic

from .remote_script_browser import (DEPTH, MAX_AUDIO_DEVICE_SCOPE, WORK_SECONDS, materialize_browser_item, observe_browser,
                                    observe_max_audio_device)
from .remote_script_common import Rejected, digest, object_id


PROTOCOL = 2
SCOPES = ("instruments", "plugins", "packs", "max-for-live", MAX_AUDIO_DEVICE_SCOPE)
PAGE_LIMIT = 16
BRANCH_LIMIT = 128
SNAPSHOT_LIMIT = 8
LIFETIME_SECONDS = 120


def _revision(report):
    return digest([report[key] for key in ("scope", "positions", "parents", "items", "coverage", "reason")])


class BrowserSnapshot:
    def __init__(self, report, target, limit, parent, observation):
        self.generation = token_hex(16)
        self.expires = monotonic() + LIFETIME_SECONDS
        if parent is not None:
            self.expires = min(self.expires, parent.expires)
        self.target = target
        self.limit = limit
        self.parent = parent
        self.observation = observation
        self.scope = report["scope"]
        self.positions = tuple(report["positions"])
        self.parents = tuple(entry["name"] for entry in report["parents"])
        self.revision = _revision(report)
        self.coverage = report["coverage"]
        self.reason = report["reason"]
        self.items = report["items"]
        self.ids = {digest([self.generation, "item", index]): index for index in range(len(self.items))}
        self.cursors = {digest([self.generation, "page", offset]): offset
                        for offset in range(limit, len(self.items), limit)}

    def item_view(self, item_id, index):
        item = self.items[index]
        fingerprint = item["uri_fingerprint"]
        unique = fingerprint is not None and sum(row["uri_fingerprint"] == fingerprint for row in self.items) == 1
        resolvable = self.coverage == "complete" and unique
        return {"id": item_id, "name": item["name"], "folder": item["folder"], "source_key": item["source_key"],
                "has_exact_reference": resolvable, "installation": "unknown", "loadability": "unknown"}

    def page_view(self, offset):
        end = min(offset + self.limit, len(self.items))
        cursor = next((key for key, value in self.cursors.items() if value == end), None)
        return {"protocol": PROTOCOL, "generation": self.generation, "scope": self.scope,
                "observation": self.observation,
                "offset": offset, "cursor": cursor, "coverage": "partial" if cursor else self.coverage,
                "reason": "more_pages" if cursor else self.reason,
                "items": [self.item_view(key, index) for key, index in self.ids.items() if offset <= index < end]}


class BrowserDiscovery:
    def __init__(self, song, instance):
        self.song = song
        self.instance = instance
        self.snapshots = OrderedDict()

    def _target(self):
        return object_id(self.song), self.song.file_path

    def _references(self, target):
        now = monotonic()
        for key, snapshot in tuple(self.snapshots.items()):
            if snapshot.expires <= now or snapshot.target != target:
                del self.snapshots[key]
        return self.snapshots.values()

    def _lookup(self, token, field, target):
        if isinstance(token, str) and len(token) == 64:
            for snapshot in self._references(target):
                index = getattr(snapshot, field).get(token)
                if index is not None:
                    return snapshot, index
        raise Rejected("The Browser reference is stale or unknown. Request a fresh observation.")

    def _observe(self, scope, positions, deadline):
        if scope == MAX_AUDIO_DEVICE_SCOPE:
            return observe_max_audio_device(self.instance, positions, deadline)
        return observe_browser(self.instance, scope, BRANCH_LIMIT, positions, deadline, include_source=True)

    def _retire(self, scope, positions):
        for key, snapshot in tuple(self.snapshots.items()):
            if snapshot.scope == scope and snapshot.positions[:len(positions)] == positions:
                del self.snapshots[key]

    def _recheck(self, snapshot, deadline):
        if snapshot.parent is not None:
            self._recheck(snapshot.parent, deadline)
        report = self._observe(snapshot.scope, snapshot.positions, deadline)
        if _revision(report) != snapshot.revision:
            self._retire(snapshot.scope, snapshot.positions)
            raise Rejected("The Browser observation changed or could not be confirmed. Start from a fresh page.")

    def _resolve(self, item_id, target, deadline):
        snapshot, index = self._lookup(item_id, "ids", target)
        self._recheck(snapshot, deadline)
        item = snapshot.item_view(item_id, index)
        if not item["has_exact_reference"]:
            raise Rejected("The Browser item lacks a unique identity in a complete branch.")
        return snapshot, index, item

    def _resume(self, cursor, generation, target, deadline):
        if generation is not None:
            self._references(target)
            snapshot = self.snapshots.get(generation) if isinstance(generation, str) else None
            if snapshot is None:
                raise Rejected("The Browser generation is stale or unknown. Request a fresh observation.")
            offset = 0
        else:
            snapshot, offset = self._lookup(cursor, "cursors", target)
        self._recheck(snapshot, deadline)
        return snapshot.page_view(offset)

    def _start(self, scope, positions, limit, parent, target, deadline):
        self._references(target)
        snapshot = BrowserSnapshot(self._observe(scope, positions, deadline), target, limit, parent,
                                   digest([self.instance, target]))
        if any(previous.scope == scope and previous.positions == positions and previous.revision != snapshot.revision
               for previous in self.snapshots.values()):
            self._retire(scope, positions)
        self.snapshots[snapshot.generation] = snapshot
        if len(self.snapshots) > SNAPSHOT_LIMIT:
            self.snapshots.popitem(last=False)
        return snapshot.page_view(0)

    def page(self, scope, limit, parent_id, cursor, generation=None):
        deadline = monotonic() + WORK_SECONDS
        target = self._target()
        if cursor is not None or generation is not None:
            if sum(value is not None for value in (scope, limit, parent_id, cursor, generation)) != 1:
                raise Rejected("Use a Browser continuation cursor or generation on its own.")
            return self._resume(cursor, generation, target, deadline)
        if type(limit) is not int or not 1 <= limit <= PAGE_LIMIT:
            raise Rejected(f"Choose a Browser page size from 1 to {PAGE_LIMIT}.")
        positions, parent = (), None
        if parent_id is not None:
            parent, index, _ = self._resolve(parent_id, target, deadline)
            if scope is not None or len(parent.positions) >= DEPTH:
                raise Rejected("Use a parent reference alone and stay within the Browser depth limit.")
            scope, positions = parent.scope, (*parent.positions, index + 1)
        if scope not in SCOPES:
            raise Rejected("Choose a supported Browser scope.")
        return self._start(scope, positions, limit, parent, target, deadline)

    def resolve(self, item_id):
        snapshot, _, item = self.exact(item_id, monotonic() + WORK_SECONDS)
        return {"protocol": PROTOCOL, "scope": snapshot.scope,
                "generation": snapshot.generation, "observation": snapshot.observation, "item": item}

    def exact(self, item_id, deadline):
        return self._resolve(item_id, self._target(), deadline)

    def live_item(self, snapshot, index, deadline):
        return materialize_browser_item(self.instance, snapshot.scope, snapshot.positions, index,
                                        snapshot.items[index], deadline)
