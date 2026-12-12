"""Optional LiveControl integration. Disk-only commands do not import the package."""

from contextlib import contextmanager
from pathlib import Path


class SetPathError(Exception):
    pass


def integration(error_type):
    try:
        from livecontrol import integration as api
    except ImportError as error:
        raise error_type("Install a compatible LiveControl with integration API 1 alongside LiveOps.") from error
    if getattr(api, "API_VERSION", None) != 1:
        raise error_type("This LiveOps build requires LiveControl integration API 1.")
    return api


@contextmanager
def open_bridge(error_type):
    api = integration(error_type)
    try:
        with api.open_bridge() as bridge:
            yield bridge
    except api.LiveControlError as error:
        raise error_type(str(error)) from error


def require_saved_set_path(bridge, expected: Path) -> None:
    api = integration(SetPathError)
    try:
        observed = bridge.saved_path()
    except api.LiveControlError as error:
        raise SetPathError(f"Enable the loopback-only AbletonOps sample bridge in Live. {error}") from error
    if observed != expected:
        raise SetPathError("The sample bridge does not confirm the expected saved Set path.")
