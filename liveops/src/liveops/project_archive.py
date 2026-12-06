"""Stage and verify snapshots of saved Project folders on Windows."""

from contextlib import contextmanager
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import stat
from uuid import uuid4

from .filesystem import is_link, linked_directory_component
from .inventory import PROJECT_MARKER


class ArchiveError(Exception):
    pass


def _directory(path: Path) -> None:
    if linked_directory_component(path) is not None:
        raise ArchiveError(f"Linked directories are outside the archive workflow: {path}")


def _entry_state(info: os.stat_result) -> tuple:
    return (info.st_mode, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns,
            getattr(info, "st_reparse_tag", None))


def _manifest(project: Path, observed: dict[Path, tuple] | None = None) -> dict:
    _directory(project)
    if observed is not None:
        observed[project] = _entry_state(project.lstat())
    directories = []
    files = {}
    pending = [project]
    while pending:
        directory = pending.pop()
        _directory(directory)
        for path in sorted(directory.iterdir()):
            info = path.lstat()
            relative = path.relative_to(project).as_posix()
            if is_link(info):
                raise ArchiveError(f"Project contains a symbolic link or junction: {relative}")
            state = _entry_state(info)
            if observed is not None:
                observed[path] = state
            if stat.S_ISDIR(info.st_mode):
                directories.append(relative)
                pending.append(path)
            elif stat.S_ISREG(info.st_mode):
                with path.open("rb") as stream:
                    digest = file_digest(stream, "sha256").hexdigest()
                if _entry_state(path.lstat()) != state:
                    raise ArchiveError(f"Project file changed while reading: {relative}")
                files[relative] = {"size_bytes": info.st_size, "sha256": digest}
            else:
                raise ArchiveError(f"Project contains a nonregular file: {relative}")
    if not any(directory.casefold() == PROJECT_MARKER for directory in directories):
        raise ArchiveError("The source has no Ableton Project Info directory.")
    return {"version": 1, "directories": sorted(directories), "files": files, "dependencies": "unknown"}


def _copy(source: Path, dest: Path, manifest: dict) -> None:
    for relative in manifest["directories"]:
        _directory((source / relative).parent)
        (dest / relative).mkdir()
    for relative in manifest["files"]:
        path = source / relative
        _directory(path.parent)
        info = path.lstat()
        if is_link(info) or not stat.S_ISREG(info.st_mode):
            raise ArchiveError(f"Project file changed before copying: {relative}")
        shutil.copy2(path, dest / relative, follow_symlinks=False)


@contextmanager
def _staging_directory(parent: Path):
    _directory(parent)
    stage = parent / f".liveops-stage-{uuid4().hex}"
    # Windows owner-only temporary directory permissions can survive the final rename.
    stage.mkdir()
    try:
        yield stage
    finally:
        if os.path.lexists(stage):
            _directory(stage)
            if stage.resolve() != stage:
                raise ArchiveError(f"The staging directory changed before cleanup: {stage}")
            shutil.rmtree(stage)


def _saved_manifest(archive: Path, observed: dict[Path, tuple] | None = None) -> dict:
    path = archive / "manifest.json"
    info = path.lstat()
    if is_link(info) or not stat.S_ISREG(info.st_mode):
        raise ArchiveError("The archive manifest must be a regular file.")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeError) as error:
        raise ArchiveError("The archive manifest could not be read.") from error
    if observed is not None:
        state = _entry_state(info)
        if _entry_state(path.lstat()) != state:
            raise ArchiveError("The archive manifest changed while reading.")
        observed[path] = state
    return manifest


def _separate_under_root(root: Path, *paths: Path) -> None:
    for index, path in enumerate(paths):
        if path == root or not path.is_relative_to(root):
            raise ArchiveError("Archive workflow paths must be below the specified root.")
        for other in paths[:index]:
            if path.is_relative_to(other) or other.is_relative_to(path):
                raise ArchiveError("Archive workflow paths must be separate directory trees.")


def retire_project(root: Path, source: Path, destination: Path, archive: Path, restored: Path, *,
                   expected: str | None, reviewed: bool) -> dict:
    root, source, destination, archive, restored = map(
        lambda path: Path(os.path.abspath(path)), (root, source, destination, archive, restored))
    _separate_under_root(root, source, destination, archive, restored)
    if source.parent != destination.parent:
        raise ArchiveError("Retirement must rename the Project within its current parent directory.")
    for path in (source, destination.parent, archive, restored):
        _directory(path)
    if os.path.lexists(destination):
        raise ArchiveError("The retirement destination already exists.")
    source_info = source.stat()
    identity = (source_info.st_dev, source_info.st_ino, source_info.st_mtime_ns)

    entry_states: dict[Path, tuple] = {}
    observed = entry_states if expected is not None else None
    if observed is not None:
        observed[archive] = _entry_state(archive.lstat())
    manifest = _manifest(archive / "project", observed)
    if _saved_manifest(archive, observed) != manifest:
        raise ArchiveError("The archive does not match its recorded manifest.")
    if _manifest(restored, observed) != manifest or _manifest(source, observed) != manifest:
        raise ArchiveError("The source and restored Project must match the verified archive.")
    preview_id = sha256(json.dumps(
        ("retire", str(root), str(source), str(destination), str(archive), str(restored), identity, manifest),
        sort_keys=True,
    ).encode("utf-8")).hexdigest()
    result = {"status": "preview", "action": "retire", "source": str(source), "destination": str(destination),
              "archive": str(archive), "restored": str(restored), "preview_id": preview_id,
              "dependencies": "manual_review", "file_count": len(manifest["files"])}
    if expected is None:
        return result
    if expected != preview_id:
        raise ArchiveError("The retirement paths or Project contents differ from the preview. Preview again.")
    if not reviewed:
        raise ArchiveError("Confirm the Live reopen and dependency review with --confirm-reviewed before applying.")
    if os.name != "nt":
        raise ArchiveError("Retirement requires Windows no-overwrite directory rename semantics.")
    _directory(source)
    _directory(archive)
    _directory(restored)
    for path, state in entry_states.items():
        if _entry_state(path.lstat()) != state:
            raise ArchiveError(f"A verified entry changed before retirement: {path}")
    current = source.stat()
    if (current.st_dev, current.st_ino, current.st_mtime_ns) != identity:
        raise ArchiveError("The source directory changed during retirement.")
    source.rename(destination)
    return result | {"status": "retired"}


def project_archive(action: str, root: Path, source: Path, destination: Path, *, expected: str | None) -> dict:
    root, source, destination = (Path(os.path.abspath(path)) for path in (root, source, destination))
    _separate_under_root(root, source, destination)
    _directory(source)
    _directory(destination.parent)
    if os.path.lexists(destination):
        raise ArchiveError("The destination already exists. Choose a fresh directory.")
    restoring = action == "restore"
    project = source / "project" if restoring else source
    manifest = _manifest(project)
    if restoring and _saved_manifest(source) != manifest:
        raise ArchiveError("The archive does not match its recorded manifest.")
    size = sum(file["size_bytes"] for file in manifest["files"].values())
    available = shutil.disk_usage(destination.parent).free
    preview_id = sha256(json.dumps((action, str(root), str(source), str(destination), manifest),
                                   sort_keys=True).encode("utf-8")).hexdigest()
    result = {"status": "preview", "action": action, "source": str(source), "destination": str(destination),
              "file_count": len(manifest["files"]), "size_bytes": size, "available_bytes": available,
              "dependencies": "unknown", "preview_id": preview_id}
    if expected is None:
        return result
    if expected != preview_id:
        raise ArchiveError("The source or destination differs from the preview. Preview the operation again.")
    if os.name != "nt":
        raise ArchiveError("Publishing archives requires Windows no-overwrite directory rename semantics.")
    if available < size:
        raise ArchiveError("The destination has insufficient free space for the Project files.")

    with _staging_directory(destination.parent) as staged:
        staged_project = staged if restoring else staged / "project"
        if not restoring:
            staged_project.mkdir()
        _copy(project, staged_project, manifest)
        if _manifest(staged_project) != manifest or _manifest(project) != manifest:
            raise ArchiveError("The staged copy or current source differs from the initial manifest.")
        if restoring:
            if _saved_manifest(source) != manifest:
                raise ArchiveError("The archive manifest changed before publishing the restore.")
        else:
            (staged / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        _directory(destination.parent)
        staged.rename(destination)
    return result | {"status": "verified"}
