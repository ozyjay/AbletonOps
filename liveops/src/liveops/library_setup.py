"""Initialize a library config, add missing roots, and refresh its index."""

from contextlib import contextmanager, suppress
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree

from .library import ConfigError, config_path, parse_config, refresh_library


SETUP_ROOTS = {
    "user_library": ("user", "user_library", "Location of the Ableton User Library."),
    "core_library": ("core_library", "places", "Live's installed Resources/Core Library folder."),
    "factory_packs": ("factory_packs", "places", "Folder containing the installed factory Packs."),
    "projects": ("projects", "projects", "Folder containing saved Ableton Projects."),
}


def _find_user_library() -> Path:
    app_data = os.environ.get("APPDATA")
    try:
        preferences = max(
            (file for file in (Path(app_data) / "Ableton").glob("Live */Preferences/Library.cfg") if file.is_file()),
            key=lambda file: (file.stat().st_mtime_ns, str(file)), default=None,
        ) if app_data else None
        if preferences:
            project = ElementTree.parse(preferences).find(".//UserLibrary/LibraryProject")
            if project is not None:
                parent = project.find("ProjectPath")
                name = project.find("ProjectName")
                if parent is not None and name is not None and parent.get("Value") and name.get("Value"):
                    return Path(parent.attrib["Value"]) / name.attrib["Value"]
    except (OSError, ElementTree.ParseError) as error:
        raise ConfigError(f"Could not read Live's library preferences. Pass --user-library PATH. {error}") from error
    return Path.home() / "Documents" / "Ableton" / "User Library"


def _missing_tables(path, requested, existing):
    tables = {}
    for option, (name, source, _) in SETUP_ROOTS.items():
        if option not in requested:
            continue
        folder = Path(os.path.abspath(requested[option]))
        root = existing.get(name)
        if root:
            if (root.path, root.source) != (folder, source):
                raise ConfigError(f"Root {name!r} already uses {root.path} ({root.source}). Edit {path} to change it.")
            continue
        if not folder.is_dir():
            flag = option.replace("_", "-")
            raise ConfigError(f"Library root {name!r} is not a directory: {folder}. Pass --{flag} PATH.")
        quoted_folder = json.dumps(str(folder), ensure_ascii=False).replace("\x7f", "\\u007f")
        tables[name] = f'[roots.{name}]\npath = {quoted_folder}\nsource = "{source}"\n'
    return tables


def _prepare(path, requested):
    try:
        original = path.read_bytes()
    except FileNotFoundError:
        original = None
    if original is None and not requested:
        requested = {"user_library": _find_user_library()}
    previous = parse_config(path, original) if original is not None else None
    existing = {root.name: root for root in previous.roots} if previous else {}
    tables = _missing_tables(path, requested, existing)
    if not tables:
        return original, original, previous, tables
    if path.is_symlink():
        raise ConfigError(f"Cannot add roots through a config symlink. Pass --config {path.resolve()} explicitly.")
    new_tables = "\n".join(tables.values()).encode("utf-8")
    contents = original + b"\n\n" + new_tables if original is not None else new_tables
    try:
        config = parse_config(path, contents)
    except ConfigError as error:
        if previous is None:
            raise
        raise ConfigError(f"Could not append root tables to {path}. Add them in the TOML file and rerun setup. {error}") from error
    return original, contents, config, tables


@contextmanager
def _config_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_name(f".{path.name}.setup.lock").open("ab") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ConfigError(f"Could not lock {path} for setup. Retry once any other setup has finished.") from error
        yield  # Closing the file releases the OS lock, including on process exit.


def _write_config(path, original, contents):
    stage = NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False)
    staged_path = Path(stage.name)
    try:
        with stage:
            stage.write(contents)
        if original is not None:
            if path.is_symlink() or path.read_bytes() != original:
                raise ConfigError(f"Library config changed during setup. Retry with the current file at {path}.")
            staged_path.replace(path)
        elif os.name == "nt":
            staged_path.rename(path)
        else:
            os.link(staged_path, path)
    finally:
        with suppress(FileNotFoundError):
            staged_path.unlink()


def setup_library(path, requested, *, dry_run, config_only, max_entries):
    path = config_path(path)
    _, _, config, tables = _prepare(path, requested)
    config.check_index_location()
    if tables and not dry_run:
        with _config_lock(path):
            original, contents, config, tables = _prepare(path, requested)
            config.check_index_location()
            if tables:
                _write_config(path, original, contents)
    result = {"config": str(path), "added_roots": list(tables)}
    if dry_run or config_only:
        return result | {
            "status": "preview" if dry_run else "configured",
            "roots": [{"name": root.name, "path": str(root.path), "source": root.source} for root in config.roots],
        }, 0
    status, refresh = refresh_library(config, config.roots, max_entries)
    return result | refresh, status
