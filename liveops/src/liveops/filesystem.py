"""Filesystem metadata helpers shared by the offline scanners."""

from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import stat


LINK_TAGS = {stat.IO_REPARSE_TAG_SYMLINK, stat.IO_REPARSE_TAG_MOUNT_POINT}
UTC_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", None) in LINK_TAGS


def linked_directory_component(path: Path) -> Path | None:
    for component in (*reversed(path.parents), path):
        info = component.lstat()
        if is_link(info):
            return component
        if not stat.S_ISDIR(info.st_mode):
            raise NotADirectoryError(f"{component} is not a directory.")
    return None


def utc_timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def modified_at(info: os.stat_result) -> str:
    return utc_timestamp(UTC_EPOCH + timedelta(microseconds=info.st_mtime_ns // 1000))
