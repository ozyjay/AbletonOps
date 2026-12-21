"""Plan one selected-track export and publish its verified WAVs as a bundle."""

import json
import ntpath
import os
from pathlib import Path
import stat

from .filesystem import is_link, linked_directory_component
from .live_set_identity import SetPathError, open_bridge, require_saved_set_path
from .render import SETTINGS, RenderError, _bounds, _check_observation, _fingerprint, _inspect, _request, _wav_verifier
from .render_windows import DialogError
from .set_open import SetOpenError, verify_set_open


SCHEMA = 1
MODE = "selected-track-stems"
EFFECTS = "Base.RenderStemsBox.RenderStems"
STAGING_BASE = "stems"


def _destination(path, *, fresh):
    path = Path(os.path.abspath(Path(path).expanduser()))
    if not path.name or ntpath.isreserved(path.name) or linked_directory_component(path.parent):
        raise RenderError("Choose an ordinary new stem bundle directory with an existing unlinked parent.")
    if fresh and os.path.lexists(path):
        raise RenderError(f"The stem bundle destination is occupied: {path}.")
    return path


def _files(tracks):
    if (not isinstance(tracks, list) or not 1 <= len(tracks) <= 64
            or any(not isinstance(track, str) or not track.strip() or track.rstrip() != track
                   or ntpath.isreserved(track) or any(char in track for char in "\\/") for track in tracks)
            or len({track.casefold() for track in tracks}) != len(tracks)):
        raise RenderError("Supply distinct track names that can be used as Windows filenames.")
    return {track: f"{STAGING_BASE} {track}.wav" for track in tracks}


def _settings(effects):
    if effects not in ("on", "off"):
        raise RenderError("Choose on or off for return and Main effects.")
    return SETTINGS | {"RenderedTrack": "Selected Tracks Only", EFFECTS: effects.capitalize()}


def _check_stems(request, evidence, tracks, effects):
    _check_observation(request, evidence, settings=_settings(effects))
    try:
        selected = json.loads(evidence["selected_tracks"])
    except (KeyError, TypeError, ValueError) as error:
        raise RenderError("Live did not report its exact selected Arrangement tracks.") from error
    if (not isinstance(selected, list) or any(not isinstance(track, str) for track in selected)
            or sorted(selected) != sorted(tracks)):
        raise RenderError(f"Live selected tracks differ from the requested stems: {selected}.")


def _opened(path):
    try:
        observed = verify_set_open(path)
    except SetOpenError as error:
        raise RenderError(str(error)) from error
    if observed["status"] != "open_observed":
        raise RenderError("The Set open plan does not confirm the current document.")
    return {"path": observed["set"], "observation_id": observed["observation_id"]}


def _guard_set(bridge, plan):
    if _opened(Path(plan["set_open_plan"])) != plan["opened"]:
        raise RenderError("The Set was switched or reopened after preview.")
    try:
        require_saved_set_path(bridge, Path(plan["opened"]["path"]))
    except SetPathError as error:
        raise RenderError(str(error)) from error


def plan_stems(title, start, length, output, tempo, tracks, effects, open_plan, adapter):
    request = _request(title, start, length, _destination(output, fresh=True), tempo)
    if request["expected_frames"] is None:
        raise RenderError("Set --constant-tempo for the entire range.")
    _files(tracks)
    open_plan = open_plan.resolve(strict=True)
    opened = _opened(open_plan)
    if title.rstrip("*") != Path(opened["path"]).stem:
        raise RenderError("The window title differs from the saved Set in the open plan.")
    plan = {"schema": SCHEMA, "mode": MODE, "status": "planned", "request": request,
            "tracks": tracks, "effects": effects, "settings": _settings(effects) | _bounds(request),
            "set_open_plan": str(open_plan), "opened": opened}
    with open_bridge(RenderError) as bridge:
        _guard_set(bridge, plan)
        evidence = adapter.observe_stems(title)
        _check_stems(request, evidence, tracks, effects)
        _guard_set(bridge, plan)
    plan["observation"] = evidence
    return plan | {"id": _fingerprint(plan)}


def _load(plan_path):
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        identifier = plan.pop("id")
        if (plan["schema"] != SCHEMA or plan["mode"] != MODE or plan["status"] != "planned"
                or _fingerprint(plan) != identifier):
            raise RenderError("The plan changed or uses an unsupported stem export schema.")
        request = plan["request"]
        output = _destination(request["output"], fresh=False)
        if (request != _request(request["set"], request["start_beat"], request["length_beats"],
                                output, request["constant_tempo_bpm"]) or request["expected_frames"] is None
                or plan["settings"] != _settings(plan["effects"]) | _bounds(request)):
            raise RenderError("The stem export range, output or settings changed.")
        _files(plan["tracks"])
        _check_stems(request, plan["observation"], plan["tracks"], plan["effects"])
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise RenderError("Read a valid LiveOps stem export plan.") from error
    return plan | {"id": identifier}, output


def _staging(plan, output):
    return output.parent / f".liveops-stems-{plan['id']}"


def _manifest(folder, plan):
    if linked_directory_component(folder):
        raise RenderError("The stem export folder was replaced by a link.")
    expected = _files(plan["tracks"])
    if {path.name for path in folder.iterdir()} != set(expected.values()):
        raise RenderError("Live has not produced exactly the expected named WAV files.")
    stems = []
    for track, name in expected.items():
        path = folder / name
        info = path.lstat()
        if is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise RenderError("Every stem must be a regular, unlinked WAV.")
        wav = _inspect(path, plan["request"]["expected_frames"])
        after = path.lstat()
        if (is_link(after) or not os.path.samestat(info, after) or after.st_nlink != 1
                or (after.st_size, after.st_mtime_ns) != (info.st_size, info.st_mtime_ns)):
            raise RenderError("A stem changed during verification.")
        stems.append(wav | {"track": track, "path": name})
    return stems


def _receipt(root, expected, *, write=False):
    receipt = root / "verified.sha256"
    if write:
        try:
            with receipt.open("x", encoding="ascii", newline="\n") as stream:
                stream.write(expected + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            return
        except FileExistsError:
            pass
    info = receipt.lstat()
    if is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_size != 65:
        raise RenderError("The stem export receipt is invalid.")
    if receipt.read_text(encoding="ascii").strip() != expected:
        raise RenderError("The stem WAVs differ from the previously verified bundle.")


def _result(status, plan, output, stems):
    return {"status": status, "plan_id": plan["id"], "output": str(output),
            "sha256": _fingerprint(stems), "stems": stems}


def _publish(plan, root, output, expected=None):
    if os.name != "nt":
        raise RenderError("Publishing the bundle requires Windows no-overwrite directory rename semantics.")
    bundle = root / "bundle"
    stems = _manifest(bundle, plan)
    digest = _fingerprint(stems)
    if expected is not None and digest != expected:
        raise RenderError("The staged bundle differs from the approved SHA-256.")
    _destination(output, fresh=True)
    _receipt(root, digest, write=True)
    if _manifest(bundle, plan) != stems:
        raise RenderError("The staged bundle changed before publication.")
    bundle.rename(output)
    return _result("verified_output", plan, output, stems)


def _unknown(plan, root, output, error):
    return {"status": "dispatch_unknown", "plan_id": plan["id"], "output": str(output),
            "staged_path": str(root / "bundle"),
            "message": str(error) or "Interrupted after apply started. Inspect Live before another export."}


def apply_stems(plan_path, expected_id, adapter):
    plan, output = _load(plan_path)
    if plan["id"] != expected_id:
        raise RenderError("Supply the exact approved stem export plan ID.")
    _destination(output, fresh=True)
    _wav_verifier()
    root = _staging(plan, output)
    bundle = root / "bundle"
    title = plan["request"]["set"]
    with open_bridge(RenderError) as bridge:
        _guard_set(bridge, plan)
        if adapter.observe_stems(title) != plan["observation"]:
            raise RenderError("The selected tracks or Export dialog changed since the preview.")
        _guard_set(bridge, plan)
        try:
            root.mkdir()
        except FileExistsError as error:
            raise RenderError("This export was already attempted. Use verify-stems.") from error
        bundle.mkdir()
        try:
            adapter.dispatch_stems(title, plan["observation"], bundle / f"{STAGING_BASE}.wav")
            return _publish(plan, root, output)
        except DialogError as error:
            if not error.uncertain:
                bundle.rmdir()
                root.rmdir()
                raise
            return _unknown(plan, root, output, error)
        except (RenderError, OSError, KeyboardInterrupt) as error:
            return _unknown(plan, root, output, error)


def verify_stems(plan_path):
    plan, output = _load(plan_path)
    root = _staging(plan, output)
    try:
        bundle = root / "bundle"
        if os.path.lexists(bundle):
            result = _result("verified_staged_stems", plan, output, _manifest(bundle, plan))
            return result | {"staged_path": str(bundle)}
        stems = _manifest(output, plan)
        if linked_directory_component(root):
            raise RenderError("The stem export receipt directory was replaced by a link.")
        _receipt(root, _fingerprint(stems))
        return _result("verified_output", plan, output, stems)
    except (RenderError, OSError, UnicodeError) as error:
        return _unknown(plan, root, output, error)


def recover_stems(plan_path, digest):
    plan, output = _load(plan_path)
    return _publish(plan, _staging(plan, output), output, expected=digest)
