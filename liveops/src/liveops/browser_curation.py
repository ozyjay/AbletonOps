"""Explicit musical annotations and audition provenance for durable Browser IDs."""

from datetime import date
import json

from .browser_index import open_browser_index, search_browser
from .library import ConfigError


def _text_fields(record, fields):
    return (isinstance(record, dict) and record.keys() == set(fields)
            and all(isinstance(value, str) and value.strip() and len(value) <= 2000 for value in record.values()))


def _annotation(path):
    try:
        with path.open(encoding="utf-8-sig") as stream:
            raw = stream.read(32_001)
        if len(raw) > 32_000:
            raise ValueError
        annotation = json.loads(raw)
        if annotation.keys() != {"suitability", "favorite", "provenance", "audition"}:
            raise ValueError
        uses, favorite = annotation["suitability"], annotation["favorite"]
        provenance, audition = annotation["provenance"], annotation["audition"]
        if (not isinstance(uses, list) or len(uses) > 16
                or any(not isinstance(use, str) or not use.strip() or len(use) > 120 for use in uses)
                or type(favorite) not in (bool, type(None))
                or not _text_fields(provenance, ("author", "date", "source"))):
            raise ValueError
        if (date.fromisoformat(provenance["date"]).isoformat() != provenance["date"] or
                (audition is not None and not _text_fields(audition, ("variable", "baseline", "variant", "result", "source")))):
            raise ValueError
    except (OSError, ValueError, UnicodeError, AttributeError, TypeError) as error:
        raise ConfigError("Supply a Browser annotation with suitability, favorite, provenance and audition fields.") from error
    uses = list(dict.fromkeys(use.strip() for use in uses))
    return annotation | {"suitability": uses}


def annotate_browser(config, profile, item_id, evidence):
    annotation = _annotation(evidence)
    config.check_index_location()
    matches = search_browser(config, profile, item_id=item_id, limit=2)["matches"]
    if len(matches) != 1 or not matches[0]["source_key"]:
        raise ConfigError("Choose a durable Browser catalogue ID with observed source identity.")
    match = matches[0]
    with open_browser_index(config, writable=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM browser_items WHERE profile = ? AND scope = ? AND id = ?",
                          (profile, match["scope"], item_id)).fetchone():
            raise ConfigError("The Browser item changed during annotation. Search again.")
        db.execute("""CREATE TABLE IF NOT EXISTS browser_curation (
                      profile TEXT NOT NULL, id TEXT NOT NULL, annotation TEXT NOT NULL,
                      uses_folded TEXT NOT NULL, favorite INTEGER, PRIMARY KEY (profile, id))""")
        db.execute("""INSERT INTO browser_curation VALUES (?, ?, ?, ?, ?)
                      ON CONFLICT(profile, id) DO UPDATE SET annotation = excluded.annotation,
                      uses_folded = excluded.uses_folded, favorite = excluded.favorite""",
                   (profile, item_id, json.dumps(annotation), json.dumps([use.casefold() for use in annotation["suitability"]]),
                    annotation["favorite"]))
    return {"status": "annotated", "profile": profile, "item_id": item_id, "curation": annotation}
