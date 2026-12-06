"""Coordinate a Main WAV export and verify the file produced by Live."""

from decimal import Decimal, InvalidOperation
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path

from .filesystem import is_link
from .render_windows import DialogError, WindowsRenderDialog


RATE = 48000
SETTINGS = {
    "RenderedTrack": "Main",
    "RenderAsLoopBox.RenderAsLoop": "Off",
    "ConvertToMonoBox.ConvertToMono": "Off",
    "NormalizeBox.Normalize": "Off",
    "AnalysisFileBox.CreateAnalysisFile": "Off",
    "SampleRateBox.SampleRate": str(RATE),
    "EncodePcmBox.EncodePcm": "On",
    "FileTypeBox.FileType": "WAV",
    "FileTypeOptionsBox.FileTypeOptionsCardView.BitDepthBox.BitDepth": "24",
    "FileTypeOptionsBox.FileTypeOptionsCardView.DitherTypeBox.DitherType": "No Dither",
    "EncodeMp3Box.EncodeMp3": "Off",
    "VideoOptionsCardView.CreateVideoBox.CreateVideo": "Off",
}


class RenderError(Exception):
    pass


def _number(value):
    try:
        number = Decimal(value)
    except (InvalidOperation, TypeError, ValueError) as error:
        raise RenderError("Use finite numeric beats and tempo.") from error
    if not number.is_finite() or not 0 <= number <= 1_000_000:
        raise RenderError("Beats and tempo must be finite and between 0 and 1,000,000.")
    return number


def _destination(path, *, fresh):
    # Resolve the parent separately so an existing output symlink counts as a collision.
    path = Path(path).expanduser()
    if path.suffix.lower() != ".wav":
        raise RenderError("Choose a .wav output filename.")
    if os.name == "nt" and os.path.isreserved(path.name):
        raise RenderError("Choose a regular Windows filename for the WAV.")
    parent = path.parent.resolve(strict=True)
    if not parent.is_dir():
        raise RenderError("The WAV output directory must already exist.")
    output = parent / path.name
    try:
        existing = output.lstat()
    except FileNotFoundError:
        pass
    else:
        if fresh or is_link(existing):
            raise RenderError(f"The output path is already occupied: {output}")
    return output


def _request(title, start, length, path, tempo):
    start, length = _number(start), _number(length)
    if not isinstance(title, str) or not title.strip() or not length:
        raise RenderError("Supply an exact Set title and a positive render length.")
    if any(value * 4 % 1 for value in (start, length)):
        raise RenderError("Use whole beats or sixteenth-note increments for the 4/4 export dialog.")
    tempo = _number(tempo) if tempo is not None else None
    if tempo == 0:
        raise RenderError("Constant tempo must be positive.")
    frames = round(length * RATE * 60 / tempo) if tempo is not None else None
    return {"set": title, "start_beat": str(start), "length_beats": str(length), "output": str(path),
            "constant_tempo_bpm": str(tempo) if tempo is not None else None, "expected_frames": frames}


def _bounds(request):
    values = {}
    for field, beat, offset in (("Start", request["start_beat"], 1), ("Length", request["length_beats"], 0)):
        bars, remainder = divmod(int(Decimal(beat) * 4), 16)
        beats, subdivisions = divmod(remainder, 4)
        prefix = f"Render{field}Box.Render{field}"
        for label, value in zip(("Bars", "Beats", "Subdivisions"), (bars, beats, subdivisions)):
            values[f"{prefix}.{label}"] = str(value + offset)
    return values


def _check_observation(request, evidence):
    expected = SETTINGS | _bounds(request) | {
        "title": request["set"] + " - Ableton Live 12 Suite",
        "numerator": "4", "denominator": "4", "playing": "Off", "arrangement": "Arrangement",
    }
    for field, value in expected.items():
        if evidence.get(field) != value:
            raise RenderError(f"Live {field}: expected {value}, observed {evidence.get(field)}.")
    if request["constant_tempo_bpm"] is None or _number(evidence.get("tempo")) != _number(request["constant_tempo_bpm"]):
        raise RenderError("Live tempo differs from the asserted constant tempo.")


def _fingerprint(plan):
    return sha256(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def plan_render(title, start, length, output, tempo, route, adapter):
    request = _request(title, start, length, _destination(output, fresh=True), tempo)
    evidence = None
    if route == "windows-uia":
        if tempo is None:
            raise RenderError("Windows automation requires --constant-tempo for the whole range.")
        evidence = adapter.observe(title)
        _check_observation(request, evidence)
    plan = {"schema": 2, "status": "planned" if evidence else "offline_plan", "request": request,
            "settings": SETTINGS | _bounds(request), "adapter": route, "observation": evidence,
            "tempo_basis": "operator-asserted constant tempo" if tempo is not None else "unknown"}
    return plan | {"id": _fingerprint(plan)}


def _load(path):
    try:
        plan = json.loads(path.read_text(encoding="utf-8-sig"))
        identifier = plan.pop("id")
        if plan["schema"] not in (1, 2) or identifier != _fingerprint(plan):
            raise RenderError("The render plan changed or uses an unsupported schema.")
        request = plan["request"]
        output = _destination(request["output"], fresh=False)
        if request != _request(request["set"], request["start_beat"], request["length_beats"],
                               output, request["constant_tempo_bpm"]):
            raise RenderError("The request or resolved output changed.")
        if plan["settings"] != SETTINGS | _bounds(request):
            raise RenderError("The planned settings are unsupported.")
    except (TypeError, KeyError, ValueError, AttributeError) as error:
        raise RenderError("Read a valid LiveOps render plan.") from error
    return plan | {"id": identifier}, output


def _wav_verifier():
    try:
        from livecontrol.delivery import inspect_stems
        from livecontrol.errors import LiveControlError
    except ModuleNotFoundError as error:
        raise RenderError("Install LiveControl in the LiveOps Python environment for WAV verification.") from error
    return inspect_stems, LiveControlError


def _inspect(path, frames):
    inspect_stems, invalid_wav = _wav_verifier()
    before = path.stat()
    try:
        wav = inspect_stems([path], expected_rate=RATE, expected_channels=2, expected_frames=frames)["stems"][0]
    except invalid_wav as error:
        raise RenderError(str(error)) from error
    if wav["bit_depth"] != 24:
        raise RenderError("Expected 24-bit PCM WAV.")
    with path.open("rb") as file:
        digest = file_digest(file, "sha256").hexdigest()
    after = path.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise RenderError("The WAV changed during verification.")
    return wav | {"sha256": digest}


def _stage(plan, output):
    return output.parent / (".liveops-render-" + plan["id"]) / "main.wav"


def _inspect_stage(stage, frames):
    if any(is_link(path.lstat()) for path in (stage.parent, stage)):
        raise RenderError("The render staging path was replaced by a link.")
    return _inspect(stage, frames)


def _read_receipt(receipt):
    if is_link(receipt.lstat()) or not receipt.is_file():
        raise RenderError("The render receipt must be a regular file.")
    return receipt.read_text(encoding="ascii", errors="replace").strip()


def _publish_stage(stage, output, frames, *, expected_sha256=None):
    before = stage.lstat()
    wav = _inspect_stage(stage, frames)
    digest = wav["sha256"]
    if expected_sha256 is not None and digest != expected_sha256:
        raise RenderError("The staged WAV differs from the approved SHA-256. Run render verify again.")
    receipt = stage.parent / "verified.sha256"
    try:
        with receipt.open("x", encoding="ascii") as stream:
            stream.write(digest + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError:
        if _read_receipt(receipt) != digest:
            raise RenderError("The staged WAV differs from the render receipt.")
    after = stage.lstat()
    if is_link(after) or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns,
    ):
        raise RenderError("The staged WAV changed before publication.")
    if os.name == "nt":
        stage.rename(output)  # Windows rename fails if the destination appeared during render.
    else:
        os.link(stage, output)
    return {"status": "verified_output", "wav": wav | {"path": str(output)}}


def verify_render(plan_path):
    plan, output = _load(plan_path)
    frames = plan["request"]["expected_frames"]
    if plan["adapter"] != "windows-uia":
        return {"status": "verified_output", "wav": _inspect(output, frames)}

    stage = _stage(plan, output)
    try:
        if os.path.lexists(stage.parent) and is_link(stage.parent.lstat()):
            raise RenderError("The render staging directory was replaced by a link.")
        if os.path.lexists(stage) and (os.name == "nt" or not output.exists() or not stage.samefile(output)):
            wav = _inspect_stage(stage, frames)
            result = {"status": "verified_staged_wav", "output": str(output), "staged_path": str(stage), "wav": wav}
            if output.exists():
                result["message"] = "The destination is occupied. The verified render is still staged."
            return result
        if not output.exists():
            raise RenderError("The render has no published or complete staged WAV.")
        receipt = stage.parent / "verified.sha256"
        if plan["schema"] == 1 and not os.path.lexists(receipt):
            return {"status": "verified_output", "wav": _inspect(output, frames), "provenance": "unrecorded"}
        wav = _inspect(output, frames)
        if wav["sha256"] != _read_receipt(receipt):
            raise RenderError("The published WAV differs from the verified staged render.")
    except (RenderError, OSError, UnicodeError) as error:
        return _unknown(output, stage, error)
    return {"status": "verified_output", "wav": wav}


def recover_render(plan_path, expected_sha256):
    plan, output = _load(plan_path)
    if plan["adapter"] != "windows-uia":
        raise RenderError("Only an automated plan has a recoverable staging file.")
    _destination(output, fresh=True)
    return _publish_stage(_stage(plan, output), output, plan["request"]["expected_frames"],
                          expected_sha256=expected_sha256)


def apply_render(plan_path, adapter, *, expected_plan_id=None):
    plan, output = _load(plan_path)
    if expected_plan_id is not None and plan["id"] != expected_plan_id:
        raise RenderError("The render plan differs from the approved plan ID.")
    _destination(output, fresh=True)
    if plan["adapter"] == "guided":
        return {"status": "guided_handoff", "request": plan["request"], "settings": plan["settings"]}
    if plan["adapter"] != "windows-uia" or not isinstance(plan.get("observation"), dict):
        raise RenderError("The plan has no supported dispatch route.")
    request = plan["request"]
    _check_observation(request, plan["observation"])
    _wav_verifier()
    if adapter.observe(request["set"]) != plan["observation"]:
        raise RenderError("Live Set or Export dialog evidence changed since planning.")
    stage = _stage(plan, output)
    try:
        stage.parent.mkdir()
    except FileExistsError as error:
        raise RenderError(f"An earlier attempt exists. Inspect the Live dialog and {stage} before retrying.") from error
    try:
        adapter.dispatch(request["set"], plan["observation"], stage)
        return _publish_stage(stage, output, request["expected_frames"])
    except DialogError as error:
        if not error.uncertain:
            stage.parent.rmdir()
            raise
        return _unknown(output, stage, error)
    except (RenderError, OSError, KeyboardInterrupt) as error:
        return _unknown(output, stage, error)
def _unknown(output, stage, error):
    return {"status": "dispatch_unknown", "output": str(output), "staged_path": str(stage),
            "message": str(error) or "Interrupted after apply started. Inspect Live and the staging path."}


def render_command(args):
    adapter = WindowsRenderDialog()
    try:
        if args.action == "plan":
            result = plan_render(args.set, args.start_beat, args.length_beats, args.output, args.constant_tempo,
                                 args.adapter, adapter)
        elif args.action == "apply":
            result = apply_render(args.plan, adapter, expected_plan_id=args.expected_plan_id)
        elif args.action == "recover":
            result = recover_render(args.plan, args.sha256)
        else:
            result = verify_render(args.plan)
    except (RenderError, DialogError, OSError) as error:
        return {"status": "rejected", "error": {"code": "render_unavailable", "message": str(error)}}, 1
    return result, int(result["status"] == "dispatch_unknown")
