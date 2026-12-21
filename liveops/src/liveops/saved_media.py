"""Relink or replace one saved Arrangement sample using a Live-authored reference."""

from copy import deepcopy
from math import isfinite
import os
from pathlib import Path, PureWindowsPath
import wave
from xml.etree import ElementTree
from xml.parsers import expat
from zlib import error as CompressionError

from .filesystem import linked_directory_component
from .saved_set_edits import ARRANGEMENT_AUDIO, arrangement_audio, audio_track, element_span, plan_id, publish_saved_copy, read_editable_set, value
from .set_save import SetSaveError, _digest, _file_identity, _paths


def _sample_ref(clip, directory, *, allow_missing_fingerprint=False):
    sample = clip.find("SampleRef")
    if sample is None or value(sample, "FileRef/RelativePathType") != "3" or value(sample, "FileRef/Type") != "1":
        raise SetSaveError("Use clips with ordinary project-relative WAV references.")
    context = sample.find("SourceContext")
    if context is not None and len(context):
        raise SetSaveError("Use plain WAV references without a device or Pack source context.")
    relative = PureWindowsPath(value(sample, "FileRef/RelativePath"))
    if (relative.anchor or not relative.parts or ".." in relative.parts or relative.parts[0] != "Samples"
            or relative.suffix.casefold() != ".wav"):
        raise SetSaveError("Choose WAV references inside the Project's Samples directory.")
    path = directory.joinpath(*relative.parts)
    frames, rate = (int(value(sample, field)) for field in ("DefaultDuration", "DefaultSampleRate"))
    signature = (int(value(sample, "FileRef/OriginalFileSize")), int(value(sample, "FileRef/OriginalCrc")))
    recorded = signature[0] > 0 and 0 <= signature[1] <= 65535
    if min(frames, rate) <= 0 or not (recorded or allow_missing_fingerprint and signature == (0, 0)):
        raise SetSaveError("The saved clip has no supported sample geometry or file fingerprint.")
    return sample, path, (frames, rate), signature


def _wave_fingerprint(path, geometry, size):
    if linked_directory_component(path.parent) is not None:
        raise SetSaveError("Choose media outside linked directories.")
    identity = _file_identity(path)
    if size is not None and identity[2] != size:
        raise SetSaveError("The WAV size differs from the Live-authored sample reference.")
    try:
        with wave.open(str(path), "rb") as sample:
            if (sample.getnframes(), sample.getframerate()) != geometry:
                raise SetSaveError("The WAV frames or sample rate differ from the saved reference.")
            layout = sample.getnchannels(), sample.getsampwidth()
            sample.setpos(geometry[0] - 1)
            if len(sample.readframes(1)) != layout[0] * layout[1]:
                raise SetSaveError("The WAV ends before the saved frame count.")
    except (RuntimeError, EOFError, wave.Error) as error:
        raise SetSaveError(f"The WAV could not be read at {path}.") from error
    digest = _digest(path)
    if _file_identity(path) != identity:
        raise SetSaveError("The WAV changed during inspection.")
    return digest, layout


def _reference(data, track_name, scene):
    track = audio_track(data, track_name)
    slot = f"./DeviceChain/MainSequencer/ClipSlotList/ClipSlot[@Id='{scene - 1}']/ClipSlot/Value/AudioClip"
    clips = track.findall(slot)
    if len(clips) != 1:
        raise SetSaveError("Choose a saved Audio Clip from the exact reference track and Session scene.")
    return clips[0]


def _check_mode(mode, original, original_signature, geometry, reference_hash, layout, signature):
    if mode == "relink" and original_signature != signature:
        raise SetSaveError("The reference differs from Live's recorded original file size or checksum.")
    if os.path.lexists(original):
        original_hash, original_layout = _wave_fingerprint(original, geometry, original_signature[0])
        if original_layout != layout or (mode == "relink" and original_hash != reference_hash):
            raise SetSaveError("The WAV channel layout or original relink content differs.")
        return original_hash
    if mode == "replace":
        raise SetSaveError("Use relink mode for unavailable original media.")
    return None


def _sample_bytes(sample):
    copy = deepcopy(sample)
    copy.tail = None
    return ElementTree.tostring(copy, encoding="utf-8")


def edit_saved_sample(root, source, destination, target, reference, mode, *, expected=None):
    _, source, destination = _paths(root, source, destination)
    if os.path.lexists(destination):
        raise SetSaveError("Choose a destination that does not exist.")
    track_name, start, end = target
    ref_track, ref_scene = reference
    if mode not in ("relink", "replace") or not all(map(isfinite, (start, end))) or not 0 <= start < end or ref_scene < 1:
        raise SetSaveError("Supply exact Arrangement clip bounds and a one-based reference scene.")
    identity = _file_identity(source)
    source_hash = _digest(source)
    raw, parsed = read_editable_set(source)
    track, clip = arrangement_audio(parsed, track_name, start, end)
    _, original, geometry, original_signature = _sample_ref(clip, source.parent)
    new, media, new_geometry, signature = _sample_ref(_reference(parsed, ref_track, ref_scene), source.parent)
    if geometry != new_geometry or original == media:
        raise SetSaveError("Choose a different project-relative WAV with the same saved frames and sample rate.")
    media_hash, layout = _wave_fingerprint(media, geometry, signature[0])
    old_hash = _check_mode(mode, original, original_signature, geometry, media_hash, layout, signature)
    if _file_identity(source) != identity or _digest(source) != source_hash:
        raise SetSaveError("The saved source changed during inspection.")
    plan = {"source": str(source), "destination": str(destination), "source_sha256": source_hash,
            "mode": mode, "track": track_name, "start_beat": start, "end_beat": end,
            "reference_track": ref_track, "reference_scene": ref_scene,
            "before": str(original), "before_sha256": old_hash, "after": str(media), "after_sha256": media_hash,
            "frames": geometry[0], "sample_rate": geometry[1], "channels": layout[0]}
    identifier = plan_id(plan)
    if expected is None:
        return {"status": "sample_edit_preview", "id": identifier, **plan}
    if expected != identifier:
        raise SetSaveError("The saved Set or sample reference differs from the reviewed preview.")
    data = _replace_sample_bytes(raw, track, clip, new)

    def verify(staged):
        _, output = arrangement_audio(staged, track_name, start, end)
        output_ref, _, _, _ = _sample_ref(output, source.parent)
        if (_sample_bytes(output_ref) != _sample_bytes(new)
                or _wave_fingerprint(media, geometry, signature[0])[0] != media_hash):
            raise SetSaveError("The staged sample reference or replacement WAV failed verification.")

    output_hash = publish_saved_copy(source, destination, data, source_hash, verify)
    return {"status": "sample_edit_saved", "id": identifier, **plan, "destination_sha256": output_hash}


def _replace_sample_bytes(raw, track, clip, sample):
    left, right = element_span(raw, (*ARRANGEMENT_AUDIO, "SampleRef"), {3: track.attrib["Id"], -2: clip.attrib["Id"]})
    closing = b"</SampleRef>"
    if raw[right:right + len(closing)] != closing:
        raise SetSaveError("The saved sample reference has an unsupported closing tag.")
    return raw[:left] + _sample_bytes(sample) + raw[right + len(closing):]


def sample_edit_command(args):
    try:
        return edit_saved_sample(args.root, args.source, args.destination,
                                 (args.track_name, args.start_beat, args.end_beat),
                                 (args.reference_track, args.reference_scene), args.mode, expected=args.apply), 0
    except (SetSaveError, OSError, ValueError, EOFError, wave.Error,
            CompressionError, ElementTree.ParseError, expat.ExpatError) as error:
        return {"status": "rejected", "error": {"code": "saved_sample_unavailable", "message": str(error)}}, 1
