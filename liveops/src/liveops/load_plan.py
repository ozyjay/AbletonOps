"""Resolve a local indexed asset for a guided, read-only load preview."""

from hashlib import sha256
import json
import math
from pathlib import Path
import stat

from .filesystem import is_link, linked_directory_component, modified_at
from .library import LibraryConfig
from .library_index import search_index
from .library_scan import LibraryRoot


NATIVE_DEVICE_CATEGORIES = ("MIDI Effects", "Audio Effects", "Instruments")


class LoadPlanError(Exception):
    pass


def _read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object.")
    return value


def _inspect_destination(data: dict, observed_set_title: str, destination: dict) -> dict:
    if observed_set_title != destination["set_title"]:
        raise LoadPlanError("The observed Set title differs from the planned Set title.")
    tracks = data["tracks"]
    names = [track["name"] for track in tracks]
    if not isinstance(tracks, list) or not all(isinstance(name, str) for name in names):
        raise ValueError
    if names.count(destination["track"]) != 1:
        raise LoadPlanError("The planned track is missing or ambiguous in the inspection.")
    index = names.index(destination["track"])
    track = tracks[index]
    fingerprint = sha256(json.dumps(data, sort_keys=True).encode("utf-8")).hexdigest()
    evidence = {"track_index": index + 1, "track_order": names, "set_title": observed_set_title,
                "inspection_sha256": fingerprint}
    if "scene" in destination:
        if type(track["has_midi_input"]) is not bool:
            raise ValueError
        if track["has_midi_input"]:
            raise LoadPlanError("The sample destination is a MIDI track.")
        matches = [slot for slot in track["slots"] if slot["scene"] == destination["scene"]]
        if len(matches) != 1 or type(matches[0]["has_clip"]) is not bool:
            raise LoadPlanError("The planned scene is missing or ambiguous in the inspection.")
        if matches[0]["has_clip"]:
            raise LoadPlanError("The planned Session slot is occupied.")
        evidence["slot"] = "empty"
    return evidence


def inspect_destination(inspection: Path, observed_set_title: str, destination: dict) -> dict:
    try:
        return _inspect_destination(_read_json(inspection), observed_set_title, destination)
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise LoadPlanError("Supply a readable JSON inspection from livecontrol inspect --json.") from error


def verify_sample_load(plan: Path, before: Path, after: Path, clip: Path | None, observed_set_title: str) -> dict:
    try:
        preview, initial, final = map(_read_json, (plan, before, after))
        observed = _read_json(clip) if clip is not None else None
    except (OSError, ValueError, TypeError, KeyError, IndexError) as error:
        raise LoadPlanError("Supply the preview, both LiveControl inspections, and clip audio read-back.") from error
    return verify_sample_observation(preview, initial, final, observed, observed_set_title)


def verify_sample_observation(preview, initial, final, observed, observed_set_title):
    try:
        asset, destination = preview["asset"], preview["destination"]
        if preview["status"] != "preview" or asset["type"] != "sample" or destination["placement"] != "empty_session_slot":
            raise LoadPlanError("Verification requires a sample load preview for an empty Session slot.")
        target = _inspect_destination(initial, observed_set_title, destination)
        if target != preview["target_observation"]:
            raise LoadPlanError("The pre-load inspection differs from the preview.")
        index, scene = target["track_index"] - 1, destination["scene"]
        if initial == final:
            raise LoadPlanError(
                "The destination is still empty at the time of inspection. The load outcome remains unknown. "
                "Check Live for pending work or dialogs and capture fresh read-back before considering another load."
            )
        final_name = final["tracks"][index]["name"]
        if not isinstance(final_name, str) or sum(track["name"] == final_name for track in final["tracks"]) != 1:
            raise LoadPlanError("The destination track name is ambiguous after load.")

        # Live may name a previously empty audio track after the first imported sample.
        original = initial["tracks"][index]
        slots = [slot | {"has_clip": True} if slot["scene"] == scene else slot for slot in original["slots"]]
        expected_tracks = initial["tracks"][:]
        expected_tracks[index] = original | {"name": final_name, "slots": slots}
        if initial | {"tracks": expected_tracks} != final:
            raise LoadPlanError("The Session inventory changed outside the intended load.")
        if observed is None:
            raise LoadPlanError("The destination is occupied. Supply clip audio read-back to identify its source.")
        if (type(observed["scene"]) is not int or observed["scene"] != scene
                or type(observed["track"]) not in (int, str) or observed["track"] not in (index + 1, final_name)):
            raise LoadPlanError("The audio read-back addresses a different slot.")
        path = Path(asset["path"])
        if Path(observed["properties"]["file_path"]).resolve(strict=True) != path.resolve(strict=True):
            raise LoadPlanError("The loaded clip refers to a different audio file.")
        _check_asset_file(path, asset)
        return {"status": "verified", "file_path": str(path), "track_index": index + 1, "track": final_name,
                "scene": scene, "set_title": observed_set_title, "inventory_matches": True}
    except (OSError, ValueError, TypeError, KeyError, IndexError) as error:
        raise LoadPlanError("Supply the preview, both LiveControl inspections, and clip audio read-back.") from error


def _device_chains(paths: list[Path], track_order: list[str]) -> dict[int, list[str]]:
    chains = {}
    for path in paths:
        chain = _read_json(path)
        index = chain["track_index"]
        if (type(index) is not int or not 1 <= index <= len(track_order)
                or index in chains or chain["track"] != track_order[index - 1]):
            raise LoadPlanError("Each device chain must match a distinct Session track in the inspection.")
        devices = chain["devices"]
        if not isinstance(devices, list) or any(
            type(device["device"]) is not int or device["device"] != position
            or not isinstance(device["name"], str)
            for position, device in enumerate(devices, 1)
        ):
            raise LoadPlanError("Device read-back must list devices in one-based chain order.")
        chains[index] = [device["name"] for device in devices]
    if len(chains) != len(track_order):
        raise LoadPlanError("Supply a device chain for every Session track in each observation.")
    return chains


def plan_native_device(name: str, category: str, set_title: str, track: str, inspection: Path,
                       observed_set_title: str, before_chains: list[Path]) -> dict:
    if not all(value.strip() for value in (name, set_title, track)) or category not in NATIVE_DEVICE_CATEGORIES:
        raise LoadPlanError("Supply the native Browser device name, category, Set title and track.")
    destination = {"set_title": set_title, "track": track, "placement": "append_device"}
    try:
        initial = _read_json(inspection)
        target = _inspect_destination(initial, observed_set_title, destination)
        midi = initial["tracks"][target["track_index"] - 1]["has_midi_input"]
        if type(midi) is not bool:
            raise ValueError
        if category in {"MIDI Effects", "Instruments"} and not midi:
            raise LoadPlanError("MIDI effects and instruments require a MIDI track.")
        chains = _device_chains(before_chains, target["track_order"])
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise LoadPlanError("Supply the LiveControl inspection and device lists for every Session track.") from error
    return {"status": "preview", "adapter": "live_ui",
            "asset": {"type": "native_device", "name": name, "browser_category": category},
            "destination": destination, "target_observation": target, "host_verified": False,
            "before_chains": list(chains[index] for index in range(1, len(chains) + 1))}


def _verify_preset_parameters(preview, result, parameter_path):
    expected = preview.get("parameter_expectations")
    if expected is None and parameter_path is None:
        return result
    if preview["asset"]["type"] != "preset" or parameter_path is None or not isinstance(expected, dict) or not expected:
        raise LoadPlanError("Supply a preset preview with parameter expectations and the appended device's read-back.")
    read_back = _read_json(parameter_path)
    if any(read_back[key] != result[key] for key in ("track", "track_index", "device")):
        raise LoadPlanError("The parameter read-back refers to a different device.")
    for name, requested in expected.items():
        values = [item["value"] for item in read_back["parameters"] if item["name"] == name]
        if (len(values) != 1 or type(values[0]) not in (int, float) or type(requested) not in (int, float)
                or not math.isfinite(requested) or not math.isclose(values[0], requested, rel_tol=0, abs_tol=1e-5)):
            raise LoadPlanError(f"The appended device's parameter {name!r} does not match the reviewed preset value.")
    return result | {"verification": "device_name_order_and_parameters", "parameters_verified": expected}


def verify_device_load(plan: Path, before: Path, after: Path, before_chains: list[Path],
                       after_chains: list[Path], observed_set_title: str, device_name: str | None,
                       parameter_path: Path | None = None) -> dict:
    try:
        preview, initial, final = map(_read_json, (plan, before, after))
        asset, destination = preview["asset"], preview["destination"]
        if (preview["status"] != "preview" or asset["type"] not in {"rack", "preset", "native_device"}
                or destination["placement"] != "append_device"):
            raise LoadPlanError("Device verification requires a native device, rack or preset append preview.")
        target = _inspect_destination(initial, observed_set_title, destination)
        if target != preview["target_observation"]:
            raise LoadPlanError("The pre-load inspection differs from the preview.")
        if initial != final:
            raise LoadPlanError("The Session inventory changed during the device load.")

        previous = _device_chains(before_chains, target["track_order"])
        native = asset["type"] == "native_device"
        if native:
            if device_name is not None and device_name != asset["name"]:
                raise LoadPlanError("The expected device name differs from the native device preview.")
            device_name = asset["name"]
            if [previous[index] for index in range(1, len(previous) + 1)] != preview["before_chains"]:
                raise LoadPlanError("The pre-load device chains differ from the native device preview.")
        if not isinstance(device_name, str) or not device_name.strip():
            raise LoadPlanError("Supply the expected Live device name with --device-name.")
        observed = _device_chains(after_chains, target["track_order"])
        if previous == observed:
            raise LoadPlanError(
                "All observed device chains are unchanged. The load outcome remains unknown. "
                "Check Live for pending work or dialogs and capture fresh read-back before considering another load."
            )
        index = target["track_index"]
        previous[index].append(device_name)
        if previous != observed:
            raise LoadPlanError("Device read-back differs from a single expected append on the planned track.")
        if not native:
            _check_asset_file(Path(asset["path"]), asset)
        return _verify_preset_parameters(preview, {
            "status": "verified", "verification": "device_name_and_order",
            "track_index": index, "track": destination["track"], "device": len(observed[index]),
            "name": device_name, "set_title": observed_set_title,
        }, parameter_path)
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise LoadPlanError("Supply the preview, both LiveControl inspections, and both sets of device lists.") from error


def _check_asset_file(path: Path, asset: dict) -> None:
    try:
        if linked_directory_component(path.parent) is not None:
            raise LoadPlanError("The asset now resolves through a symbolic link or junction.")
        info = path.lstat()
    except OSError as error:
        raise LoadPlanError("The indexed asset is inaccessible. Refresh the library root.") from error
    if is_link(info) or not stat.S_ISREG(info.st_mode):
        raise LoadPlanError("The asset must be a regular file without links.")
    if (info.st_size, modified_at(info)) != (asset["size_bytes"], asset["modified_at"]):
        raise LoadPlanError("The asset changed since indexing. Refresh the library root.")


def indexed_load_asset(config: LibraryConfig, root: LibraryRoot, relative_path: str) -> dict:
    relative = Path(relative_path)
    if relative.anchor or not relative.parts or ".." in relative.parts:
        raise LoadPlanError("Supply the indexed path relative to the selected library root.")
    lookup = search_index(config.index, [root], relative.as_posix(), None, 2, 0,
                          owner=config.filename, exact=True)
    if lookup["roots"][0]["freshness"] != "fresh":
        raise LoadPlanError("Refresh the selected library root before planning a load.")
    matches = lookup["matches"]
    if len(matches) != 1:
        raise LoadPlanError("The relative path must select exactly one indexed asset.")
    asset = matches[0]
    path = Path(asset["path"])
    if path != root.path / Path(asset["relative_path"]):
        raise LoadPlanError("The indexed path does not match the configured library root.")
    _check_asset_file(path, asset)
    return asset


def plan_load(config: LibraryConfig, root: LibraryRoot, relative_path: str, set_title: str,
              track: str, scene: int | None) -> dict:
    asset = indexed_load_asset(config, root, relative_path)
    if asset["type"] not in {"sample", "preset", "rack"}:
        raise LoadPlanError("Guided plans support samples, presets, and racks.")
    if (asset["type"] == "sample") != (scene is not None):
        raise LoadPlanError("Specify a scene for a sample. Presets and racks use the device chain.")
    if not set_title.strip() or not track.strip():
        raise LoadPlanError("Supply the intended Set title and track name.")

    destination = {"set_title": set_title, "track": track}
    if scene is not None:
        destination.update(scene=scene, placement="empty_session_slot")
    else:
        destination["placement"] = "append_device"
    return {"status": "preview", "adapter": "live_ui", "asset": asset,
            "destination": destination, "host_verified": False}
