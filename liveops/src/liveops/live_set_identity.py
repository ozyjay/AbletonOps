"""Check the active saved path through the loopback-only AbletonOSC bridge."""

from pathlib import Path

from .sample_bridge_handler import IDENTITY, VERSION


class SetPathError(Exception):
    pass


def require_saved_set_path(connection, expected):
    from livecontrol.errors import LiveControlError

    try:
        observed = connection.request(IDENTITY)
    except LiveControlError as error:
        raise SetPathError(f"Enable the loopback-only AbletonOps sample bridge in Live. {error}") from error
    if (len(observed) != 2 or observed[0] != VERSION or not isinstance(observed[1], str)
            or not observed[1] or Path(observed[1]) != expected):
        raise SetPathError("The sample bridge does not confirm the expected saved Set path.")
