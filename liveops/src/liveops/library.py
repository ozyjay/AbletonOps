"""Configuration and offline library refresh workflow."""

from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
import os
from pathlib import Path
import sqlite3
import tomllib
from uuid import uuid4

from .filesystem import utc_timestamp
from .library_index import finish_scan, open_index, stage_assets, start_scan
from .library_scan import LibraryRoot, ScanReport, scan_assets


DEFAULT_MAX_ENTRIES = 1_000_000
SOURCES = {"user_library", "samples", "places", "projects", "templates"}


class ConfigError(Exception):
    """The library configuration or root selection is invalid."""


@dataclass(frozen=True)
class LibraryConfig:
    index: Path
    roots: list[LibraryRoot]
    filename: str

    def select(self, name: str | None) -> list[LibraryRoot]:
        if name is None:
            return self.roots
        for root in self.roots:
            if root.name == name:
                return [root]
        raise ConfigError(f"Unknown library root {name!r}.")

    def check_index_location(self) -> None:
        index_ancestors = set()
        for parent in self.index.parents:
            with suppress(FileNotFoundError):
                index_ancestors.add(parent.stat())
        for root in self.roots:
            try:
                info = root.path.lstat()
            except OSError:
                info = None  # The scanner reports unavailable roots individually.
            if self.index.is_relative_to(root.path) or (
                info is not None and any(os.path.samestat(info, parent) for parent in index_ancestors)
            ):
                raise ConfigError(f"The index would be inside library root {root.name!r}: {self.index}")


def config_path(path: Path | None) -> Path:
    if path is None:
        local_app_data = os.environ.get("LOCALAPPDATA")
        if not local_app_data:
            raise ConfigError("LOCALAPPDATA is unset. Specify --config PATH.")
        path = Path(local_app_data) / "AbletonOps" / "LiveOps" / "library.toml"
    return Path(os.path.abspath(path))


def load_config(path: Path | None) -> LibraryConfig:
    path = config_path(path)
    try:
        contents = path.read_bytes()
    except OSError as error:
        raise ConfigError(f"Could not read library config {path}: {error}") from error
    return parse_config(path, contents)


def parse_config(path: Path, contents: bytes) -> LibraryConfig:
    try:
        data = tomllib.loads(contents.decode("utf-8"))
        config_directory = path.parent.resolve()
        index = (config_directory / path.name).with_suffix(".sqlite3")
        if index.name.casefold() == path.name.casefold():
            raise ConfigError("Choose a config filename with a suffix other than .sqlite3.")
    except (OSError, UnicodeError, ValueError) as error:
        raise ConfigError(f"Could not read library config {path}: {error}") from error

    root_tables = data.get("roots")
    if set(data) != {"roots"} or not isinstance(root_tables, dict) or not root_tables:
        raise ConfigError(f"Configure at least one [roots.NAME] table in {path}.")
    roots = []
    for name, table in sorted(root_tables.items()):
        if not name.strip() or "\x00" in name or not isinstance(table, dict) or set(table) != {"path", "source"}:
            raise ConfigError(f"Root {name!r} requires a name, path and source.")
        folder, source = table["path"], table["source"]
        if not isinstance(folder, str) or not folder.strip() or "\x00" in folder:
            raise ConfigError(f"Root {name!r} requires a non-empty filesystem path.")
        if not isinstance(source, str) or source not in SOURCES:
            raise ConfigError(f"Root {name!r} source must be one of: {', '.join(sorted(SOURCES))}.")
        candidate = Path(folder)
        if candidate.anchor and not candidate.is_absolute():
            raise ConfigError(f"Root {name!r} path must be absolute or relative to the config directory.")
        roots.append(LibraryRoot(name, Path(os.path.abspath(config_directory / candidate)), source))
    return LibraryConfig(index, roots, os.path.normcase(path.name))


def refresh_library(config: LibraryConfig, roots: list[LibraryRoot], max_entries: int) -> tuple[int, dict]:
    config.check_index_location()
    outcomes = []
    with open_index(config.index, writable=True, owner=config.filename, roots=config.roots) as db:
        for root in roots:
            attempt = uuid4().hex
            report = ScanReport()
            try:
                start_scan(db, root, attempt, utc_timestamp(datetime.now(UTC)))
                stage_assets(db, scan_assets(root, max_entries, report))
                recorded, state = finish_scan(db, root, attempt, report.status,
                                              utc_timestamp(datetime.now(UTC)), report.assets_seen)
            except KeyboardInterrupt:
                report.issue(root.path, "cancelled", "Refresh interrupted.", status="cancelled")
                _, state = finish_scan(db, root, attempt, report.status, utc_timestamp(datetime.now(UTC)), 0)
                outcomes.append(_outcome(state, report))
                return 130, {"status": "cancelled", "roots": outcomes}
            except sqlite3.Error:
                # Keep the original error if the index cannot record a terminal outcome.
                with suppress(sqlite3.Error):
                    finish_scan(db, root, attempt, "error", utc_timestamp(datetime.now(UTC)), 0)
                raise
            if not recorded:
                report.issue(root.path, "superseded", "A newer refresh replaced this attempt.", status="superseded")
            outcomes.append(_outcome(state, report))
    complete = all(outcome["status"] == "complete" for outcome in outcomes)
    status = "complete" if complete else "partial"
    if all(outcome["status"] == "error" for outcome in outcomes):
        status = "error"
    return (0 if complete else 1), {"status": status, "roots": outcomes}


def _outcome(state: dict, report: ScanReport) -> dict:
    return state | {
        "status": report.status, "entries_seen": report.entries_seen, "assets_seen": report.assets_seen,
        "issue_count": report.issue_count, "issues": report.issues,
    }
