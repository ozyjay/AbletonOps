"""SQLite snapshots and refresh attempt state for the offline library."""

from collections.abc import Iterable
from contextlib import closing, contextmanager
import json
from itertools import batched
from pathlib import Path
import sqlite3
import stat

from .filesystem import is_link
from .library_scan import Asset, LibraryRoot


SCHEMA = (
    """CREATE TABLE roots (
        name TEXT PRIMARY KEY, path_key TEXT NOT NULL, source TEXT NOT NULL,
        attempt TEXT NOT NULL, attempt_status TEXT NOT NULL, attempted_at TEXT NOT NULL,
        last_complete_at TEXT, asset_count INTEGER NOT NULL
    )""",
    """CREATE TABLE assets (
        root_name TEXT NOT NULL, relative_path TEXT NOT NULL, path_folded TEXT NOT NULL,
        name TEXT NOT NULL, path TEXT NOT NULL, type TEXT NOT NULL,
        size_bytes INTEGER NOT NULL, modified_at TEXT NOT NULL,
        PRIMARY KEY (root_name, relative_path)
    )""",
    "CREATE INDEX assets_search_order ON assets (root_name, path_folded, relative_path)",
)
STAGED_COLUMNS = "name, path, relative_path, path_folded, type, size_bytes, modified_at"
APPLICATION_ID = 0x4C564F50  # LVOP


class LibraryIndexError(Exception):
    """The configured SQLite index cannot be used safely."""


@contextmanager
def open_index(path: Path, *, writable: bool, recover: bool = False):
    exists = False
    for suffix in ("", "-journal", "-wal", "-shm"):
        file = path.with_name(path.name + suffix)
        try:
            info = file.lstat()
        except FileNotFoundError:
            continue
        if is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise LibraryIndexError(f"Index files must be regular, unlinked files: {file}")
        exists = exists or not suffix
    if not exists and not writable:
        yield None
        return

    mode = "rwc" if writable else "rw" if recover else "ro"
    uri = path.as_uri() + f"?mode={mode}"
    with closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        if writable:
            db.execute("PRAGMA temp_store = FILE")
            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    if _schema_version(db) == 0:
                        for statement in SCHEMA:
                            db.execute(statement)
                        db.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                        db.execute("PRAGMA user_version = 1")
            _schema_version(db)
        elif recover:
            db.execute("PRAGMA query_only = ON")
        yield db


def _schema_version(db: sqlite3.Connection) -> int:
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == 0 and db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone() is not None:
        raise LibraryIndexError("Index path points to a database without a LiveOps schema.")
    if version not in (0, 1):
        raise LibraryIndexError(f"Unsupported LiveOps index version {version}.")
    if version == 1 and db.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
        raise LibraryIndexError("Index path points to a database without a LiveOps schema.")
    return version


def _root_state(db: sqlite3.Connection | None, root: LibraryRoot) -> sqlite3.Row | None:
    if db is None:
        return None
    return db.execute(
        "SELECT * FROM roots WHERE name = ? AND path_key = ? AND source = ?",
        (root.name, root.path_key, root.source),
    ).fetchone()


def coverage(db: sqlite3.Connection | None, root: LibraryRoot) -> dict:
    state = _root_state(db, root)
    last_complete = state["last_complete_at"] if state else None
    attempt_status = state["attempt_status"] if state else None
    freshness = "unindexed"
    if last_complete is not None:
        freshness = "fresh" if attempt_status == "complete" else "stale"
    return {
        "name": root.name, "path": str(root.path), "source": root.source, "freshness": freshness,
        "last_complete_at": last_complete, "indexed_assets": state["asset_count"] if state else 0,
        "last_attempt_at": state["attempted_at"] if state else None, "last_attempt_status": attempt_status,
    }


def start_scan(db: sqlite3.Connection, root: LibraryRoot, attempt: str, attempted_at: str) -> None:
    with db:
        db.execute("BEGIN IMMEDIATE")
        if _root_state(db, root) is None:
            db.execute("DELETE FROM assets WHERE root_name = ?", (root.name,))
            db.execute("DELETE FROM roots WHERE name = ?", (root.name,))
            db.execute("INSERT INTO roots VALUES (?, ?, ?, ?, 'scanning', ?, NULL, 0)",
                       (root.name, root.path_key, root.source, attempt, attempted_at))
        else:
            db.execute("UPDATE roots SET attempt = ?, attempt_status = 'scanning', attempted_at = ? WHERE name = ?",
                       (attempt, attempted_at, root.name))


def stage_assets(db: sqlite3.Connection, assets: Iterable[Asset]) -> None:
    # This transaction touches only the temp schema, so other clients can use the index during traversal.
    with db:
        db.execute("BEGIN")
        db.execute("DROP TABLE IF EXISTS temp.staged_assets")
        db.execute("""CREATE TEMP TABLE staged_assets (
            name TEXT, path TEXT, relative_path TEXT, path_folded TEXT, type TEXT, size_bytes INTEGER, modified_at TEXT
        )""")
        for batch in batched(assets, 512):
            db.executemany("INSERT INTO staged_assets VALUES (?, ?, ?, ?, ?, ?, ?)", batch)


def finish_scan(db: sqlite3.Connection, root: LibraryRoot, attempt: str, status: str,
                finished_at: str, asset_count: int) -> tuple[bool, dict]:
    with db:
        db.execute("BEGIN IMMEDIATE")
        state = _root_state(db, root)
        if state is None or state["attempt"] != attempt or state["attempt_status"] != "scanning":
            return False, coverage(db, root)
        if status == "complete":
            db.execute("DELETE FROM assets WHERE root_name = ?", (root.name,))
            db.execute(
                f"INSERT INTO assets (root_name, {STAGED_COLUMNS}) "
                f"SELECT ?, {STAGED_COLUMNS} FROM staged_assets", (root.name,),
            )
            db.execute("UPDATE roots SET last_complete_at = ?, asset_count = ? WHERE name = ?",
                       (finished_at, asset_count, root.name))
        db.execute("UPDATE roots SET attempt_status = ? WHERE name = ?", (status, root.name))
        return True, coverage(db, root)


def _read_search(db: sqlite3.Connection | None, roots: list[LibraryRoot], query: str, asset_type: str | None,
                 limit: int, offset: int) -> dict:
    root_status = [coverage(db, root) for root in roots]
    indexed_names = [item["name"] for item in root_status if item["freshness"] != "unindexed"]
    matches = []
    if db is not None and indexed_names:
        filters = "root_name IN (SELECT value FROM json_each(?))"
        params: list = [json.dumps(indexed_names)]
        if asset_type is not None:
            filters += " AND type = ?"
            params.append(asset_type)
        if query:
            filters += " AND instr(path_folded, ?) > 0"
            params.append(query.replace("\\", "/").casefold())
        matches = [dict(row) for row in db.execute(f"""
            SELECT root_name AS root, roots.source, assets.name, path, relative_path,
                   type, size_bytes, modified_at, roots.last_complete_at AS last_seen_at
            FROM assets JOIN roots ON roots.name = assets.root_name
            WHERE {filters}
            ORDER BY root_name, path_folded, relative_path
            LIMIT ? OFFSET ?
        """, (*params, limit + 1, offset))]
        freshness = {item["name"]: item["freshness"] for item in root_status}
        for match in matches:
            match["freshness"] = freshness[match["root"]]
    return {
        "roots": root_status, "matches": matches[:limit],
        "next_offset": offset + limit if len(matches) > limit else None,
    }


def search_index(path: Path, roots: list[LibraryRoot], query: str, asset_type: str | None,
                 limit: int, offset: int) -> dict:
    for recover in (False, True):
        try:
            with open_index(path, writable=False, recover=recover) as db:
                if db is not None:
                    with db:
                        db.execute("BEGIN")
                        if _schema_version(db) != 0:
                            return _read_search(db, roots, query, asset_type, limit, offset)
                return _read_search(None, roots, query, asset_type, limit, offset)
        except sqlite3.OperationalError as error:
            if recover or error.sqlite_errorcode != sqlite3.SQLITE_READONLY_ROLLBACK:
                raise
            # SQLite needs write access to roll back an interrupted publication before reading.
