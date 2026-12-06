"""Classify supplied Project dependencies and references in selected saved Sets."""

from collections.abc import Sequence
import os
from pathlib import Path
import stat

from .filesystem import is_link, linked_directory_component
from .saved_set_xml import SavedSetXmlError, parse_saved_set


RUNTIME_KINDS = {"pack", "plugin", "max_for_live"}


def _media_reference(project: Path, reference: Path) -> dict:
    candidate = project / reference
    result = {"reference": str(reference), "path": str(candidate)}
    try:
        resolved = candidate.resolve(strict=True)
        result["path"] = str(resolved)
        if not stat.S_ISREG(resolved.stat().st_mode):
            return result | {"status": "unknown", "reason": "reference_is_not_a_regular_file"}
    except (FileNotFoundError, NotADirectoryError):
        return result | {"status": "missing"}
    except OSError:
        return result | {"status": "unknown", "reason": "reference_unavailable"}
    return result | {"status": "internal" if resolved.is_relative_to(project) else "external"}


class _SavedFileReferences:
    fields = ("RelativePathType", "RelativePath", "Path")

    def __init__(self):
        self.path = []
        self.file_ref_depth = None
        self.current = {}
        self.references = set()
        self.has_live_set = False

    def start(self, tag, attrs):
        self.path.append(tag)
        if self.path == ["Ableton", "LiveSet"]:
            self.has_live_set = True
        if self.path[:2] != ["Ableton", "LiveSet"]:
            return
        depth = len(self.path)
        if tag == "FileRef" and self.file_ref_depth is None:
            self.file_ref_depth = depth
        elif self.file_ref_depth == depth - 1 and tag in self.fields:
            self.current[tag] = attrs.get("Value", "")

    def end(self, _tag):
        if self.file_ref_depth == len(self.path):
            reference = tuple(self.current.get(key, "") for key in self.fields)
            if any(reference[1:]):
                self.references.add(reference)
            self.current = {}
            self.file_ref_depth = None
        self.path.pop()

    def close(self):
        if not self.has_live_set:
            raise SavedSetXmlError("The file lacks an Ableton LiveSet element.")
        return sorted(self.references)


def _recorded_path(project, value, *, classify):
    if not value:
        return None
    path = Path(value)
    if not classify or path.drive.startswith("\\\\"):
        return {"reference": value, "status": "unknown", "reason": "unsupported_saved_path"}
    return _media_reference(project, path) | {"reference": value}


def _saved_references(project, set_path):
    path = Path(os.path.abspath(project / set_path))
    result = {"set": str(path), "coverage": "saved_file_refs"}
    try:
        if (not path.is_relative_to(project) or path.suffix.casefold() != ".als"
                or linked_directory_component(path.parent) is not None):
            raise SavedSetXmlError("Choose an .als within the Project outside linked directories.")
        info = path.lstat()
        if is_link(info) or not stat.S_ISREG(info.st_mode):
            raise SavedSetXmlError("Choose an ordinary saved .als file.")
        records = parse_saved_set(path, _SavedFileReferences())
        after = path.lstat()
        if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
            raise SavedSetXmlError("The saved Set changed while reading references.")
    except (OSError, SavedSetXmlError) as error:
        return result | {"status": "unavailable", "message": str(error), "references": []}
    return result | {"status": "observed", "references": [
        {"relative_path_type": path_type,
         "relative": _recorded_path(project, relative, classify=path_type == "3" and not Path(relative).anchor),
         "absolute": _recorded_path(project, absolute, classify=Path(absolute).is_absolute())}
        for path_type, relative, absolute in records
    ]}


def report_dependencies(project: Path, media: list[Path], requirements: list[tuple[str, str]],
                        saved_sets: Sequence[Path] = ()) -> dict:
    project = project.resolve(strict=True)
    if not project.is_dir():
        raise NotADirectoryError(f"Project directory is required: {project}")
    result = {
        "project": str(project),
        "coverage": "supplied_references",
        "media": [_media_reference(project, reference) for reference in media],
        "runtime_requirements": [{"kind": kind, "name": name, "status": "unknown"} for kind, name in requirements],
    }
    if saved_sets:
        result["saved_sets"] = [_saved_references(project, path) for path in saved_sets]
    return result
