"""Classify explicitly observed Project references without opening Set files."""

from pathlib import Path
import stat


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


def report_dependencies(project: Path, media: list[Path], requirements: list[tuple[str, str]]) -> dict:
    project = project.resolve(strict=True)
    if not project.is_dir():
        raise NotADirectoryError(f"Project directory is required: {project}")
    return {
        "project": str(project),
        "coverage": "supplied_references",
        "media": [_media_reference(project, reference) for reference in media],
        "runtime_requirements": [{"kind": kind, "name": name, "status": "unknown"} for kind, name in requirements],
    }
