"""Report only the Pack download and update evidence shown in Live's Browser."""

from datetime import UTC, datetime

from .render_windows import DialogError, WindowsLiveDialog


DOWNLOAD_LABEL = ", press Enter to start downloading"


def _entry(label):
    name = label.removesuffix(DOWNLOAD_LABEL)
    if name != label and name:
        return {"name": name, "download_state": "available"}
    return {"name": None, "download_state": "unknown", "label": label}


def _group(observation):
    if observation is None:
        return {"coverage": "unknown", "reported_count": None, "items": [], "reason": "group_unobserved"}
    count = observation["count"]
    labels = observation["labels"]
    if ((count is not None and (type(count) is not int or count < len(labels)))
            or not isinstance(labels, list) or any(not isinstance(label, str) or not label for label in labels)):
        raise ValueError("Invalid group evidence.")
    complete = count is not None and len(labels) == count
    return {"coverage": "complete" if complete else "partial", "reported_count": count,
            "items": [_entry(label) for label in labels],
            "reason": None if complete else "count_or_items_unobserved"}


def pack_status_command(adapter=None):
    try:
        observation = (adapter if adapter is not None else WindowsLiveDialog()).observe_pack_status()
        if not isinstance(observation, dict) or set(observation) - {"updates", "downloads"}:
            raise ValueError("Unexpected Pack groups.")
        groups = {name: _group(observation.get(name)) for name in ("updates", "downloads")}
    except DialogError as error:
        return {"error": {"code": "pack_status_unavailable", "message": str(error)}}, 1
    except (KeyError, TypeError, ValueError):
        return {"error": {"code": "pack_status_unavailable", "message": "Live returned inconsistent Pack status."}}, 1
    return {"status": "observed", "source": "live-packs-browser", "observed_at": datetime.now(UTC).isoformat(),
            **groups}, 0
