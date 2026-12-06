"""Plan and verify one AbletonOSC audio clip import."""

from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree, ignore_patterns
from time import monotonic, sleep

from .filesystem import is_link, linked_directory_component
from .load_plan import LoadPlanError, _check_asset_file, _inspect_destination, plan_load, verify_sample_observation
from .sample_bridge_handler import IDENTITY, LOAD, VERSION
from .set_open import SetOpenError, verify_set_open


@contextmanager
def _session():
    try:
        from livecontrol.backends.abletonosc import AbletonOSC
        from livecontrol.errors import LiveControlError
        from livecontrol.osc import Connection
        from livecontrol.session import Session
    except ModuleNotFoundError as error:
        raise LoadPlanError("Install LiveControl in the LiveOps Python environment for sample loading.") from error
    try:
        with Connection(3) as connection:
            yield Session(AbletonOSC(connection)), connection
    except LiveControlError as error:
        raise LoadPlanError(str(error)) from error


def _identity(connection, expected):
    from livecontrol.errors import LiveControlError

    try:
        observed = connection.request(IDENTITY)
    except LiveControlError as error:
        raise LoadPlanError(f"Enable the loopback-only AbletonOps sample bridge in Live. {error}") from error
    if (len(observed) != 2 or observed[0] != VERSION or not isinstance(observed[1], str)
            or not observed[1] or Path(observed[1]) != expected):
        raise LoadPlanError("The sample bridge does not confirm the expected saved Set path.")


def _observe(open_plan):
    try:
        opened = verify_set_open(Path(open_plan))
    except SetOpenError as error:
        raise LoadPlanError(str(error)) from error
    if opened["status"] != "open_observed":
        raise LoadPlanError("The supplied plan does not verify the active Set exchange.")
    return Path(opened["set"]), opened["observation_id"]


def _plan_id(plan):
    return sha256(json.dumps(plan, sort_keys=True).encode("utf-8")).hexdigest()


def plan_sample_load(config, root, relative_path, track, scene, open_plan):
    open_plan = open_plan.resolve(strict=True)
    path, observation_id = _observe(open_plan)
    plan = plan_load(config, root, relative_path, path.stem, track, scene)
    with _session() as (session, connection):
        _identity(connection, path)
        before = session.inspect()
        target = _inspect_destination(before, path.stem, plan["destination"])
        _identity(connection, path)
    if _observe(open_plan) != (path, observation_id):
        raise LoadPlanError("The Set changed during sample planning.")
    plan.update(adapter="abletonosc_sample_bridge", before=before, target_observation=target,
                set_open_plan=str(open_plan), set_path=str(path), observation_id=observation_id)
    return plan | {"id": _plan_id(plan)}


def _load_plan(plan_path, expected_id):
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        identifier = plan.pop("id")
        if (identifier != expected_id or identifier != _plan_id(plan) or plan["status"] != "preview"
                or plan["adapter"] != "abletonosc_sample_bridge" or plan["asset"]["type"] != "sample"
                or plan["destination"]["placement"] != "empty_session_slot"):
            raise ValueError
        opened = Path(plan["set_path"]), plan["observation_id"]
        target = _inspect_destination(plan["before"], opened[0].stem, plan["destination"])
        if target != plan["target_observation"]:
            raise ValueError
    except (AttributeError, TypeError, ValueError, KeyError) as error:
        raise LoadPlanError("Supply the exact approved automated sample load preview.") from error
    if _observe(plan["set_open_plan"]) != opened:
        raise LoadPlanError("The Set changed after the sample preview.")
    return plan, opened


def apply_sample_load(plan_path, expected_id):
    plan, opened = _load_plan(plan_path, expected_id)
    path, _ = opened
    asset, destination = plan["asset"], plan["destination"]
    sample = Path(asset["path"])
    track_index = plan["target_observation"]["track_index"]
    scene = destination["scene"]
    attempted = False
    try:
        with _session() as (session, connection):
            _identity(connection, path)
            if session.inspect() != plan["before"]:
                raise LoadPlanError("Session inventory changed after the sample preview.")
            _check_asset_file(sample, asset)
            if _observe(plan["set_open_plan"]) != opened:
                raise LoadPlanError("The Set changed before the sample import.")
            attempted = True
            reply = _submit(connection, expected_id, str(path), track_index - 1,
                            destination["track"], scene - 1, str(sample))
            if reply and len(reply) == 2 and reply[0] == "rejected":
                attempted = False
                raise LoadPlanError(str(reply[1]))
            return _verify_import(plan, opened, session, connection, track_index, scene)
    except (LoadPlanError, KeyboardInterrupt, OSError) as error:
        if not attempted:
            raise
        return {"status": "dispatch_unknown", "plan_id": expected_id,
                "message": str(error) or "Inspect the target slot before retrying."}


def _submit(connection, *arguments):
    from livecontrol.errors import LiveControlError

    try:
        return connection.request(LOAD, *arguments)
    except LiveControlError:
        # Submission may have succeeded even if AbletonOSC could not return a reply.
        return None


def verify_automated_sample_load(plan_path, expected_id):
    plan, opened = _load_plan(plan_path, expected_id)
    with _session() as (session, connection):
        return _verify_import(plan, opened, session, connection, plan["target_observation"]["track_index"],
                              plan["destination"]["scene"])


def _verify_import(plan, opened, session, connection, track_index, scene):
    path, _ = opened
    deadline = monotonic() + 10
    while monotonic() < deadline:
        _identity(connection, path)
        after = session.inspect()
        if after != plan["before"]:
            observed = session.clip_properties(track_index, scene, "audio", None, None, False)
            result = verify_sample_observation(plan, plan["before"], after, observed, path.stem)
            _identity(connection, path)
            if _observe(plan["set_open_plan"]) != opened:
                raise LoadPlanError("The Set changed during load verification.")
            return result | {"set_path": str(path)}
        sleep(0.25)
    raise LoadPlanError("The slot still reads empty. Inspect Live before dispatching again.")


def stage_sample_bridge(source, destination):
    source, destination = source.resolve(strict=True), destination.resolve()
    if destination.is_relative_to(source) or destination.exists():
        raise LoadPlanError("Choose a new staging directory outside the original AbletonOSC folder.")
    handler = Path("abletonosc/song.py")
    hook = Path("abletonosc/abletonops_sample.py")
    manager = Path("manager.py")
    if any(linked_directory_component((source / file).parent) or is_link((source / file).lstat())
           for file in (manager, handler)):
        raise LoadPlanError("Choose a source AbletonOSC package with regular handler and manager files.")
    original = (source / handler).read_text(encoding="utf-8")
    manager_text = (source / manager).read_text(encoding="utf-8")
    anchor = "        self.osc_server.add_handler(\"/live/song/get/track_names\", song_get_track_names)"
    if original.count(anchor) != 1 or (source / hook).exists() or "register_abletonops_sample" in original:
        raise LoadPlanError("Use an unmodified compatible AbletonOSC Song handler.")
    patched = original.replace(anchor, anchor + "\n        register_abletonops_sample(self)")
    import_anchor = "from .handler import AbletonOSCHandler"
    if patched.count(import_anchor) != 1:
        raise LoadPlanError("The AbletonOSC Song handler import differs from the supported layout.")
    patched = patched.replace(import_anchor, import_anchor + "\nfrom .abletonops_sample import register as register_abletonops_sample")
    server = "self.osc_server = abletonosc.OSCServer()"
    if manager_text.count(server) != 1:
        raise LoadPlanError("The AbletonOSC server initialization differs from the supported layout.")
    manager_text = manager_text.replace(server,
        'self.osc_server = abletonosc.OSCServer(local_addr=("127.0.0.1", abletonosc.OSC_LISTEN_PORT))')
    implementation = Path(__file__).with_name("sample_bridge_handler.py").read_text(encoding="utf-8")
    compile(patched, str(handler), "exec")
    compile(manager_text, str(manager), "exec")
    compile(implementation, str(hook), "exec")
    copytree(source, destination, symlinks=True, ignore=ignore_patterns("__pycache__", ".git", "logs"))
    (destination / handler).write_text(patched, encoding="utf-8")
    (destination / manager).write_text(manager_text, encoding="utf-8")
    (destination / hook).write_text(implementation, encoding="utf-8")
    return {"status": "staged", "source": str(source), "destination": str(destination)}
