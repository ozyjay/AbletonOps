"""Discover saved Sets using filesystem metadata under one root."""

from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import stat
from typing import Literal, TypedDict


PROJECT_MARKER = "ableton project info"
BACKUP_DIRECTORY = "backup"
LINK_TAGS = {stat.IO_REPARSE_TAG_SYMLINK, stat.IO_REPARSE_TAG_MOUNT_POINT}
UTC_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class SavedSet(TypedDict):
    path: str
    size_bytes: int
    modified_at: str


class Project(TypedDict):
    path: str
    sets: list[SavedSet]
    backup_sets: list[SavedSet]


class Issue(TypedDict):
    path: str
    code: str
    message: str


class Inventory(TypedDict):
    root: str
    status: Literal["complete", "partial", "error"]
    projects: list[Project]
    loose_sets: list[SavedSet]
    issues: list[Issue]


def _is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", None) in LINK_TAGS


def _directory_entries(directory: Path, issues: list[Issue]) -> list[tuple[Path, os.stat_result]]:
    # Opening failure is handled by the caller. An iteration failure can still
    # leave visible entries to process.
    entries = os.scandir(directory)
    found = []
    with entries as iterator:
        try:
            for entry in iterator:
                try:
                    found.append((directory / entry.name, entry.stat(follow_symlinks=False)))
                except OSError as error:
                    issues.append(Issue(path=entry.path, code="entry_unavailable", message=str(error)))
        except OSError as error:
            issues.append(Issue(path=str(directory), code="directory_unreadable", message=str(error)))
    return found


def _path_order(record: SavedSet | Project | Issue) -> tuple[str, str]:
    return record["path"].casefold(), record["path"]


def scan(root: Path, *, include_backups: bool = False) -> Inventory:
    """Scan disk metadata and report coverage without opening any Set files."""
    result = Inventory(root=str(root.absolute()), status="complete", projects=[], loose_sets=[], issues=[])
    issues = result["issues"]
    try:
        root = root.resolve(strict=True)
        result["root"] = str(root)
    except (OSError, ValueError) as error:
        issues.append(Issue(path=result["root"], code="root_unavailable", message=str(error)))
        result["status"] = "error"
        return result

    pending: list[tuple[Path, Project | None, bool]] = [(root, None, False)]
    while pending:
        directory, project, in_backup = pending.pop()
        try:
            # A directory on the stack may have been replaced during the scan.
            if _is_link(directory.lstat()):
                issues.append(Issue(path=str(directory), code="link_skipped", message="Link was skipped."))
                continue
            entries = _directory_entries(directory, issues)
        except OSError as error:
            if directory == root:
                issues.append(Issue(path=str(root), code="root_unavailable", message=str(error)))
                result["status"] = "error"
                return result
            issues.append(Issue(path=str(directory), code="directory_unreadable", message=str(error)))
            continue

        is_project_root = not in_backup and any(
            path.name.casefold() == PROJECT_MARKER and stat.S_ISDIR(info.st_mode) and not _is_link(info)
            for path, info in entries
        )
        if is_project_root:
            project = Project(path=str(directory), sets=[], backup_sets=[])
            result["projects"].append(project)

        for path, info in entries:
            if _is_link(info):
                issues.append(Issue(path=str(path), code="link_skipped", message="Link was skipped."))
            elif stat.S_ISDIR(info.st_mode):
                name = path.name.casefold()
                if name == PROJECT_MARKER:
                    continue
                is_project_backup = is_project_root and name == BACKUP_DIRECTORY
                if include_backups or not is_project_backup:
                    pending.append((path, project, in_backup or is_project_backup))
            elif stat.S_ISREG(info.st_mode) and path.suffix.casefold() == ".als":
                try:
                    modified = UTC_EPOCH + timedelta(microseconds=info.st_mtime_ns // 1000)
                except OverflowError:
                    issues.append(Issue(path=str(path), code="entry_unavailable",
                                        message="Modification time is outside the supported date range."))
                    continue
                saved_set = SavedSet(path=str(path), size_bytes=info.st_size,
                                     modified_at=modified.isoformat().replace("+00:00", "Z"))
                if project is None:
                    result["loose_sets"].append(saved_set)
                else:
                    project["backup_sets" if in_backup else "sets"].append(saved_set)

    result["projects"].sort(key=_path_order)
    for project in result["projects"]:
        project["sets"].sort(key=_path_order)
        project["backup_sets"].sort(key=_path_order)
    result["loose_sets"].sort(key=_path_order)
    issues.sort(key=_path_order)
    if issues:
        result["status"] = "partial"
    return result
