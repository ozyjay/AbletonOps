"""The Browser extension of LiveOps' config-owned SQLite index."""

from contextlib import contextmanager
import json
import sqlite3

from .library_index import LibraryIndexError, coverage, open_index, verify_index_owner


VERSION = 1
SCOPES = ("instruments", "plugins", "drift-bass", "max-audio-device")
SCHEMA = (
    "CREATE TABLE browser_schema (version INTEGER NOT NULL)",
    """CREATE TABLE browser_scopes (
        profile TEXT NOT NULL, scope TEXT NOT NULL, attempt TEXT NOT NULL,
        status TEXT NOT NULL, reason TEXT, attempted_at TEXT NOT NULL, completed_at TEXT,
        protocol INTEGER, count INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (profile, scope)
    )""",
    """CREATE TABLE browser_items (
        profile TEXT NOT NULL, scope TEXT NOT NULL, id TEXT NOT NULL,
        name TEXT NOT NULL, path TEXT NOT NULL, label TEXT NOT NULL, folded TEXT NOT NULL,
        kind TEXT NOT NULL, format TEXT, source_key TEXT, PRIMARY KEY (profile, scope, id)
    )""",
    "CREATE INDEX browser_item_order ON browser_items (profile, scope, folded, id)",
)


def _schema(db):
    if db is None or not db.execute("SELECT 1 FROM sqlite_schema WHERE name = 'browser_schema'").fetchone():
        return False
    versions = db.execute("SELECT version FROM browser_schema").fetchall()
    if len(versions) != 1 or versions[0][0] != VERSION:
        raise LibraryIndexError("Unsupported LiveOps Browser index schema.")
    return True


@contextmanager
def open_browser_index(config, *, writable=False, recover=False):
    with open_index(config.index, writable=writable, recover=recover, owner=config.filename, roots=config.roots) as db:
        if db is not None and writable:
            with db:
                db.execute("BEGIN IMMEDIATE")
                if not _schema(db):
                    for statement in SCHEMA:
                        db.execute(statement)
                    db.execute("INSERT INTO browser_schema VALUES (?)", (VERSION,))
        if db is not None and not writable:
            with db:
                db.execute("BEGIN")
                verify_index_owner(db, config.filename)
                yield db if _schema(db) else None
        else:
            yield db


def start_refresh(db, profile, scope, attempt, timestamp):
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""INSERT INTO browser_scopes (profile, scope, attempt, status, attempted_at)
                      VALUES (?, ?, ?, 'scanning', ?) ON CONFLICT(profile, scope) DO UPDATE SET
                      attempt = excluded.attempt, status = 'scanning', reason = NULL, attempted_at = excluded.attempted_at""",
                   (profile, scope, attempt, timestamp))


def finish_refresh(db, profile, scope, attempt, outcome, timestamp):
    with db:
        db.execute("BEGIN IMMEDIATE")
        written = db.execute("""UPDATE browser_scopes SET status = ?, reason = ?
                                WHERE profile = ? AND scope = ? AND attempt = ? AND status = 'scanning'""",
                             (outcome.status, outcome.reason, profile, scope, attempt)).rowcount
        if written and outcome.status == "complete":
            db.execute("DELETE FROM browser_items WHERE profile = ? AND scope = ?", (profile, scope))
            db.executemany("INSERT INTO browser_items VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           ((profile, scope, item.id, item.name, json.dumps(item.path), item.label,
                             item.label.casefold(), item.kind, item.format, item.source_key) for item in outcome.items))
            db.execute("""UPDATE browser_scopes SET completed_at = ?, protocol = ?, count = ?
                          WHERE profile = ? AND scope = ?""",
                       (timestamp, outcome.protocol, len(outcome.items), profile, scope))
    return bool(written)


def _coverage(db, profile):
    states = ({row["scope"]: dict(row) for row in db.execute(
        """SELECT scope, status AS last_attempt_status, attempted_at AS last_attempt_at, reason,
                  completed_at AS last_complete_at, count AS indexed_items, protocol
           FROM browser_scopes WHERE profile = ?""", (profile,))} if db is not None else {})
    results = []
    for scope in SCOPES:
        state = states.get(scope, {"scope": scope, "last_attempt_status": None, "last_attempt_at": None,
                                   "reason": None, "last_complete_at": None, "indexed_items": 0, "protocol": None})
        freshness = "unindexed"
        if state["last_complete_at"] is not None:
            freshness = "fresh" if state["last_attempt_status"] == "complete" else "stale"
        results.append(state | {"profile": profile, "freshness": freshness, "source": "live_browser"})
    return results


def _matches(db, profile, query, scope, item_id, limit, offset, use, favorites):
    curated = db.execute("SELECT 1 FROM sqlite_schema WHERE name = 'browser_curation'").fetchone() is not None
    if not curated and (use is not None or favorites):
        return ()
    # The optional table is added on the first annotation. Earlier indexes remain searchable.
    columns = ", c.annotation" if curated else ", NULL AS annotation"
    join = "LEFT JOIN browser_curation c ON c.profile = b.profile AND c.id = b.id" if curated else ""
    criteria, params = [], [profile, scope, scope, item_id, item_id, item_id, query.casefold()]
    if use is not None:
        criteria.append("AND EXISTS (SELECT 1 FROM json_each(c.uses_folded) WHERE value = ?)")
        params.append(use.casefold())
    if favorites:
        criteria.append("AND c.favorite = 1")
    return db.execute(f"""SELECT b.scope, b.id, b.name, b.path, b.kind, b.format, b.source_key {columns}
                          FROM browser_items b {join} WHERE b.profile = ? AND (? IS NULL OR b.scope = ?)
                          AND ((? IS NOT NULL AND b.id = ?) OR (? IS NULL AND instr(b.folded, ?) > 0))
                          {' '.join(criteria)} ORDER BY b.scope, b.folded, b.id LIMIT ? OFFSET ?""",
                      (*params, limit + 1, offset))


def _search(db, profile, query, scope, item_id, limit, offset, use, favorites):
    scopes = _coverage(db, profile)
    matches = []
    if db is not None:
        rows = _matches(db, profile, query, scope, item_id, limit, offset, use, favorites)
        indexed = {state["scope"]: state for state in scopes}
        for row in rows:
            state = indexed[row["scope"]]
            item = dict(row)
            annotation = item.pop("annotation")
            if annotation is not None:
                item["curation"] = json.loads(annotation)
            matches.append(item | {"path": json.loads(row["path"]), "profile": profile, "source": "live_browser",
                                   "freshness": state["freshness"], "observed_at": state["last_complete_at"],
                                   "visibility": "observed", "installation": "unknown", "loadability": "unknown"})
    return {"scopes": scopes, "matches": matches[:limit], "next_offset": offset + limit if len(matches) > limit else None}


def search_browser(config, profile, query="", scope=None, item_id=None, limit=100, offset=0, *, use=None, favorites=False):
    for recover in (False, True):
        try:
            with open_browser_index(config, recover=recover) as db:
                result = _search(db, profile, query, scope, item_id, limit, offset, use, favorites)
                if db is not None:
                    _attach_file_links(db, config, profile, result["matches"])
                return result
        except sqlite3.OperationalError as error:
            if recover or error.sqlite_errorcode != sqlite3.SQLITE_READONLY_ROLLBACK:
                raise


def _attach_file_links(db, config, profile, matches):
    if not matches or not db.execute("SELECT 1 FROM sqlite_schema WHERE name = 'browser_file_links'").fetchone():
        return
    by_id = {match["id"]: match for match in matches}
    roots = {root.name: coverage(db, root) for root in config.roots}
    for row in db.execute("""SELECT l.*, a.path AS indexed_path, a.size_bytes AS indexed_size,
                                 a.modified_at AS indexed_modified_at
                             FROM browser_file_links l LEFT JOIN assets a
                             ON a.root_name = l.root AND a.relative_path = l.relative_path
                             WHERE l.profile = ? AND l.id IN (SELECT value FROM json_each(?))
                             ORDER BY l.root, l.relative_path""", (profile, json.dumps(list(by_id)))):
        root = roots.get(row["root"], {})
        state = root.get("freshness", "unindexed")
        if (row["indexed_path"], row["indexed_size"], row["indexed_modified_at"]) != (row["path"], row["size"], row["modified_at"]):
            state = "unconfirmed"
        by_id[row["id"]].setdefault("filesystem_links", []).append({
            "root": row["root"], "relative_path": row["relative_path"], "path": row["path"], "freshness": state,
            "evidence": {"source": "saved_browser_origin", "set": row["set_path"], "plan_id": row["plan_id"]},
        })
