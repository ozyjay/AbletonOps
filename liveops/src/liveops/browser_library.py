"""Refresh complete Browser scopes without publishing incomplete observations."""

from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from .browser_index import finish_refresh, open_browser_index, search_browser, start_refresh
from .filesystem import utc_timestamp
from .live_set_identity import SetPathError, open_bridge, require_saved_set_path
from .set_open import SetOpenError, verify_set_open


FORMATS = {"VST": "vst2", "VST3": "vst3"}
UNQUALIFIED_FORMAT_ROOTS = {"AU", "AUv2", "AUv3"}
INSTRUMENT_KINDS = {True: "category", False: "instrument", None: "browser_item"}
QUALIFIED_BRANCHES = {
    "drift-bass": ("instruments", ("Drift", "Bass")),
}
# This fits within the bridge's bounded observation cache, including the parent branches.
MAX_BRANCHES = 8
MAX_BRANCH_ITEMS = 128


class BrowserUnavailable(Exception):
    pass


class BrowserPartial(BrowserUnavailable):
    pass


@dataclass(frozen=True)
class BrowserItem:
    id: str
    name: str
    path: tuple[str, ...]
    kind: str
    format: str | None
    source_key: str | None

    @property
    def label(self):
        return " / ".join(self.path)


@dataclass(frozen=True)
class RefreshOutcome:
    status: str
    reason: str | None = None
    items: tuple[BrowserItem, ...] = ()
    protocol: int | None = None


class BrowserTraversal:
    def __init__(self, bridge, profile, scope):
        self.bridge = bridge
        self.profile = profile
        self.scope = scope
        self.root_scope, self.parent_names = QUALIFIED_BRANCHES.get(scope, (scope, ()))
        self.first_pages = []
        self.protocol = None
        self.observation = None
        self.items = []

    def read(self, **target):
        page = self.bridge.browser_page(**target)
        identity = page["protocol"], page["observation"]
        if self.observation is None:
            self.protocol, self.observation = identity
        if identity != (self.protocol, self.observation) or page["scope"] != self.root_scope:
            raise BrowserPartial("Live or the Browser observation changed during refresh.")
        return page

    def branch(self, **target):
        if len(self.first_pages) >= MAX_BRANCHES:
            raise BrowserPartial("The plug-in hierarchy exceeded the refresh branch limit.")
        page = self.read(limit=16, **target)
        self.first_pages.append(page)
        generation = page["generation"]
        items = []
        while True:
            if page["generation"] != generation or page["offset"] != len(items):
                raise BrowserPartial("The Browser branch generation or page order changed.")
            items.extend(page["items"])
            if len(items) > MAX_BRANCH_ITEMS or len({item["id"] for item in items}) != len(items):
                raise BrowserPartial("The Browser exceeded the item limit or returned duplicate references.")
            cursor = page["cursor"]
            if cursor is None:
                break
            if not page["items"]:
                raise BrowserPartial("The Browser returned an empty continuation page.")
            page = self.read(cursor=cursor)
        if page["coverage"] == "unsupported":
            raise BrowserUnavailable(page["reason"])
        if page["coverage"] != "complete":
            raise BrowserPartial(page["reason"])
        return items

    def add(self, item, parents, kind, format=None):
        path = (*[entry["name"] for entry in parents], item["name"])
        identity = tuple(entry["source_key"] if entry["has_exact_reference"] else entry["id"]
                         for entry in (*parents, item))
        identifier = sha256(json.dumps((self.profile, self.scope, identity)).encode()).hexdigest()
        source_key = item["source_key"] if item["has_exact_reference"] else None
        self.items.append(BrowserItem(identifier, item["name"], path, kind, format, source_key))

    def plugins(self, roots):
        for format_entry in roots:
            format = FORMATS.get(format_entry["name"])
            if format is None:
                if format_entry["name"] in UNQUALIFIED_FORMAT_ROOTS:
                    continue
                raise BrowserPartial("The plug-in root did not identify the format of every branch.")
            for entry in self.branch(parent=format_entry["id"]):
                if entry["folder"] is None:
                    raise BrowserPartial("The Browser did not identify a plug-in branch or device.")
                if entry["folder"] is not True:
                    self.add(entry, (format_entry,), "plugin", format)
                    continue
                for device in self.branch(parent=entry["id"]):
                    if device["folder"] is not False:
                        raise BrowserPartial("The plug-in hierarchy extends beyond qualified device leaves.")
                    self.add(device, (format_entry, entry), "plugin", format)

    def at_path(self, names):
        entries = self.branch(scope=self.root_scope)
        parents = []
        for name in names:
            matches = [item for item in entries if item["has_exact_reference"] and item["name"] == name]
            if len(matches) != 1:
                raise BrowserPartial("The current Browser parent is unavailable or ambiguous.")
            parents.append(matches[0])
            entries = self.branch(parent=matches[0]["id"])
        return parents, entries

    def _collect_items(self):
        parents, entries = self.at_path(self.parent_names)
        if self.scope == "plugins":
            self.plugins(entries)
        elif self.scope == "instruments":
            for entry in entries:
                self.add(entry, (), INSTRUMENT_KINDS[entry["folder"]])
        elif self.scope == "max-audio-device":
            for entry in entries:
                if entry["folder"] is False:
                    self.add(entry, parents, "max_audio_effect", "amxd")
        elif self.scope == "drift-bass":
            formats = {".adv": "preset", ".adg": "rack"}
            for entry in entries:
                suffix = Path(entry["name"]).suffix.casefold()
                if entry["folder"] is False and suffix in formats:
                    self.add(entry, parents, formats[suffix], suffix[1:])

    def complete(self):
        self._collect_items()
        for first in reversed(self.first_pages):
            if self.read(generation=first["generation"]) != first:
                raise BrowserPartial("A Browser branch changed before catalogue publication.")
        if len({row.id for row in self.items}) != len(self.items):
            raise BrowserPartial("The Browser returned ambiguous catalogue identities.")
        return RefreshOutcome("complete", items=tuple(self.items), protocol=self.protocol)


def live_catalogue_item(bridge, entry):
    traversal = BrowserTraversal(bridge, entry["profile"], entry["scope"])
    _, entries = traversal.at_path(entry["path"][:-1])
    matches = [item for item in entries if item["has_exact_reference"]
               and (item["name"], item["source_key"]) == (entry["name"], entry["source_key"])]
    if len(matches) != 1:
        raise BrowserUnavailable("The current Browser item is unavailable or ambiguous.")
    return matches[0], traversal.observation


def resolve_catalogue(config, profile, item_id, open_plan):
    matches = search_browser(config, profile, item_id=item_id, limit=2)["matches"]
    if len(matches) != 1 or not matches[0]["source_key"]:
        raise BrowserUnavailable("Choose a catalogue item with exact observed identity evidence.")
    try:
        before = verify_set_open(open_plan)
        if before["status"] != "open_observed":
            raise BrowserUnavailable("The supplied plan does not confirm the open Set.")
        with open_bridge(BrowserUnavailable) as bridge:
            if not callable(getattr(bridge, "browser_page", None)):
                raise BrowserUnavailable("Install LiveControl with Browser discovery protocol 2.")
            require_saved_set_path(bridge, Path(before["set"]))
            _, observation = live_catalogue_item(bridge, matches[0])
        if verify_set_open(open_plan) != before:
            raise BrowserUnavailable("The Set changed while resolving the Browser item.")
    except (SetPathError, SetOpenError) as error:
        raise BrowserUnavailable(str(error)) from error
    return {"version": 1, "status": "resolved", "observation_id": before["observation_id"],
            "browser_observation": observation, "item": matches[0]}


def _collect(profile, scope, connect):
    try:
        with connect(BrowserUnavailable) as bridge:
            if not callable(getattr(bridge, "browser_page", None)):
                raise BrowserUnavailable("Install LiveControl with Browser discovery protocol 2.")
            return BrowserTraversal(bridge, profile, scope).complete()
    except BrowserPartial as error:
        return RefreshOutcome("partial", str(error))
    except BrowserUnavailable as error:
        return RefreshOutcome("unavailable", str(error))


def _now():
    return utc_timestamp(datetime.now(UTC))


def refresh_browser(config, profile, scope, *, connect=open_bridge):
    config.check_index_location()
    attempt = uuid4().hex
    with open_browser_index(config, writable=True) as db:
        start_refresh(db, profile, scope, attempt, _now())
        try:
            outcome = _collect(profile, scope, connect)
            committed = finish_refresh(db, profile, scope, attempt, outcome, _now())
        except KeyboardInterrupt:
            outcome = RefreshOutcome("cancelled", "The Browser refresh was interrupted.")
            committed = finish_refresh(db, profile, scope, attempt, outcome, _now())
        except sqlite3.Error:
            with suppress(sqlite3.Error):
                finish_refresh(db, profile, scope, attempt, RefreshOutcome("error", "Index write failed."), _now())
            raise
    state = search_browser(config, profile, scope=scope, limit=1)["scopes"]
    coverage = next(record for record in state if record["scope"] == scope)
    status = outcome.status if committed else "superseded"
    return {"status": status, "coverage": coverage}, 130 if status == "cancelled" else int(status != "complete")
