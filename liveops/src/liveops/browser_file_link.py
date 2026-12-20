"""Link a saved Browser-origin preset to an exact indexed filesystem asset."""

from hashlib import sha256
import json
from pathlib import Path
import stat

from .browser_index import open_browser_index, search_browser
from .filesystem import is_link, linked_directory_component
from .load_plan import LoadPlanError, _check_asset_file, plan_load
from .native_load import BROWSER_ADAPTER, _load, recorded_device_attempt
from .saved_set_xml import SavedSetXmlError, parse_saved_set


class _PresetSource:
    def __init__(self, track_index, device_index):
        self.requested = track_index, device_index
        self.path = []
        self.track_index = self.device_index = 0
        self.track_name = self.device_class = None
        self.uris, self.files = [], []

    def start(self, tag, attrs):
        self.path.append(tag)
        path = tuple(self.path)
        if len(path) == 4 and path[:3] == ("Ableton", "LiveSet", "Tracks"):
            self.track_index += 1
        if self.track_index != self.requested[0] or path[:3] != ("Ableton", "LiveSet", "Tracks"):
            return
        if path[4:] == ("Name", "EffectiveName"):
            self.track_name = attrs.get("Value")
        if path[4:7] != ("DeviceChain", "DeviceChain", "Devices"):
            return
        if len(path) == 8:
            self.device_index += 1
            if self.device_index == self.requested[1]:
                self.device_class = tag
        if self.device_index != self.requested[1] or path[8:11] != ("SourceContext", "Value", "BranchSourceContext"):
            return
        if path[11:] == ("BrowserContentPath",):
            self.uris.append(attrs.get("Value"))
        if path[11:] == ("OriginalFileRef", "FileRef", "Path"):
            self.files.append(attrs.get("Value"))

    def end(self, _):
        self.path.pop()

    def close(self):
        if len(self.uris) != 1 or len(self.files) != 1 or not self.uris[0] or not self.files[0]:
            raise SavedSetXmlError("The saved device lacks one exact Browser origin and original file reference.")
        return self.track_name, self.device_class, self.uris[0], Path(self.files[0])


def _set_state(path):
    info = path.lstat()
    if path.suffix.casefold() != ".als" or linked_directory_component(path.parent) is not None or is_link(info) or not stat.S_ISREG(info.st_mode):
        raise LoadPlanError("Choose an ordinary saved Set outside linked directories.")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _source_matches(plan, asset):
    path = Path(plan["set_path"])
    preview = plan["preview"]
    track = preview["track_index"]
    device = len(preview["before"]["chains"][track - 1]["devices"]) + 1
    try:
        before = _set_state(path)
        name, class_name, uri, source = parse_saved_set(path, _PresetSource(track, device))
        if _set_state(path) != before:
            raise LoadPlanError("The saved Set changed while reading its Browser origin.")
    except (OSError, SavedSetXmlError) as error:
        raise LoadPlanError(str(error)) from error
    key = sha256(json.dumps([preview["path"][0], uri], sort_keys=True, allow_nan=False).encode()).hexdigest()
    if ((name, class_name, key) != (plan["destination"]["track"], preview["class_name"], preview["item"]["source_key"])
            or source != Path(asset["path"])):
        raise LoadPlanError("The saved device's Browser origin and exact file reference did not match the reviewed append.")


def link_browser_file(config, root, relative_path, plan_path, expected):
    plan = _load(plan_path, expected, config, BROWSER_ADAPTER)
    config.check_index_location()
    profile, item_id = plan["profile"], plan["catalogue_id"]
    matches = search_browser(config, profile, item_id=item_id, limit=2)["matches"]
    if len(matches) != 1 or matches[0]["kind"] not in {"preset", "rack"}:
        raise LoadPlanError("A file link requires an exact Browser preset or rack.")
    asset = plan_load(config, root, relative_path, Path(plan["set_path"]).stem, plan["destination"]["track"], None)["asset"]
    if asset["type"] != matches[0]["kind"]:
        raise LoadPlanError("The indexed asset type differs from the verified Browser resource.")
    _source_matches(plan, asset)
    with open_browser_index(config, writable=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        attempt = recorded_device_attempt(db, expected)
        if attempt is None or attempt["status"] != "verified":
            raise LoadPlanError("Verify the approved Browser append before linking its saved file evidence.")
        observed = db.execute("SELECT source_key FROM browser_items WHERE profile = ? AND scope = ? AND id = ?",
                              (profile, matches[0]["scope"], item_id)).fetchone()
        if observed is None or observed["source_key"] != plan["preview"]["item"]["source_key"]:
            raise LoadPlanError("The Browser observation changed while linking the saved file.")
        _check_asset_file(Path(asset["path"]), asset)
        db.execute("""CREATE TABLE IF NOT EXISTS browser_file_links (
                      profile TEXT NOT NULL, id TEXT NOT NULL, root TEXT NOT NULL, relative_path TEXT NOT NULL,
                      path TEXT NOT NULL, size INTEGER NOT NULL, modified_at TEXT NOT NULL, set_path TEXT NOT NULL,
                      plan_id TEXT NOT NULL, PRIMARY KEY (profile, id, root, relative_path))""")
        db.execute("""INSERT INTO browser_file_links VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                      ON CONFLICT(profile, id, root, relative_path) DO UPDATE SET path = excluded.path,
                      size = excluded.size, modified_at = excluded.modified_at, set_path = excluded.set_path,
                      plan_id = excluded.plan_id""",
                   (profile, item_id, asset["root"], asset["relative_path"], asset["path"], asset["size_bytes"],
                    asset["modified_at"], plan["set_path"], expected))
    return {"status": "linked", "item_id": item_id, "filesystem": asset,
            "evidence": {"source": "saved_browser_origin", "set": plan["set_path"], "plan_id": expected}}
