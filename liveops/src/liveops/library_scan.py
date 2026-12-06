"""Metadata-only discovery for configured library folders."""

from collections.abc import Iterator
from dataclasses import dataclass, field
import os
from pathlib import Path
import stat
from typing import NamedTuple

from .filesystem import is_link, modified_at
from .inventory import Issue


ASSET_TYPES = dict.fromkeys((".wav", ".aif", ".aiff", ".flac", ".ogg", ".mp3"), "sample") | {
    ".adv": "preset", ".adg": "rack", ".amxd": "max_for_live_device", ".alc": "clip",
    ".agr": "groove", ".als": "set",
}
TYPE_CHOICES = sorted(set(ASSET_TYPES.values()) | {"template"})
MAX_ISSUE_DETAILS = 100


@dataclass(frozen=True)
class LibraryRoot:
    name: str
    path: Path
    source: str

    @property
    def path_key(self) -> str:
        return os.path.normcase(str(self.path))


class Asset(NamedTuple):
    name: str
    path: str
    relative_path: str
    path_folded: str
    type: str
    size_bytes: int
    modified_at: str


@dataclass
class ScanReport:
    status: str = "complete"
    entries_seen: int = 0
    assets_seen: int = 0
    issue_count: int = 0
    issues: list[Issue] = field(default_factory=list)

    def issue(self, path: Path, code: str, message: str, *, status: str | None = "partial") -> None:
        self.issue_count += 1
        if len(self.issues) < MAX_ISSUE_DETAILS:
            self.issues.append(Issue(path=str(path), code=code, message=message))
        if status is not None:
            self.status = status


def _linked_component(path: Path) -> Path | None:
    # Work from the anchor down so metadata checks do not traverse a known link.
    for component in (*reversed(path.parents), path):
        info = component.lstat()
        if is_link(info):
            return component
        if not stat.S_ISDIR(info.st_mode):
            raise NotADirectoryError(f"{component} is not a directory.")
    return None


def scan_assets(root: LibraryRoot, max_entries: int, report: ScanReport) -> Iterator[Asset]:
    pending = [root.path]
    while pending:
        directory = pending.pop()
        is_root = directory == root.path
        try:
            link = _linked_component(directory)
            if link is not None:
                report.issue(link, "link_skipped", "Link was skipped.", status="error" if is_root else "partial")
                continue
            with os.scandir(directory) as entries:
                for entry in entries:
                    if report.entries_seen == max_entries:
                        report.issue(directory, "entry_limit", f"Scan exceeded {max_entries} filesystem entries.")
                        return
                    report.entries_seen += 1
                    path = directory / entry.name
                    try:
                        info = entry.stat(follow_symlinks=False)
                        if is_link(info):
                            report.issue(path, "link_skipped", "Link was skipped.", status=None)
                        elif stat.S_ISDIR(info.st_mode):
                            pending.append(path)
                        elif stat.S_ISREG(info.st_mode):
                            asset_type = ASSET_TYPES.get(path.suffix.casefold())
                            if asset_type is None:
                                continue
                            relative = path.relative_to(root.path)
                            relative_path = relative.as_posix()
                            if asset_type == "set" and (
                                root.source == "templates" or (
                                    root.source == "user_library" and len(relative.parts) > 1
                                    and relative.parts[0].casefold() == "templates"
                                )
                            ):
                                asset_type = "template"
                            modified = modified_at(info)
                            # SQLite text requires valid Unicode, even when the host filesystem permits more.
                            str(path).encode("utf-8")
                            report.assets_seen += 1
                            yield Asset(path.name, str(path), relative_path, relative_path.casefold(),
                                        asset_type, info.st_size, modified)
                    except (OSError, OverflowError, UnicodeError) as error:
                        report.issue(path, "entry_unavailable", str(error))
        except OSError as error:
            report.issue(directory, "root_unavailable" if is_root else "directory_unreadable",
                         str(error), status="error" if is_root else "partial")
