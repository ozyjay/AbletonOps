"""Bounded feasibility observations of Live's private Browser API."""

from time import monotonic

from .remote_script_common import Rejected, digest

SCOPES = {
    "instruments": "instruments",
    "audio-effects": "audio_effects",
    "midi-effects": "midi_effects",
    "drums": "drums",
    "sounds": "sounds",
    "max-for-live": "max_for_live",
    "plugins": "plugins",
    "packs": "packs",
    "user-library": "user_library",
    "current-project": "current_project",
}
LIMIT = 32
DEPTH = 2
WORK_SECONDS = 0.04
NAME_BYTES = 512
PROTOCOL = 1


def _hint(item, property_name):
    value = getattr(item, property_name, None)
    return value if type(value) is bool else None


def _entry(item, instance, scope, include_source):
    name = getattr(item, "name", None)
    if not isinstance(name, str) or len(name.encode()) > NAME_BYTES:
        raise Rejected("Live did not supply a name within the observation budget.")
    uri = getattr(item, "uri", None)
    uri = uri if isinstance(uri, str) and 0 < len(uri) <= 4096 else None
    entry = {
        "name": name,
        "folder": _hint(item, "is_folder"),
        "loadable_hint": _hint(item, "is_loadable"),
        "uri_fingerprint": digest([instance, scope, uri]) if uri is not None else None,
    }
    if include_source:
        entry["source_key"] = digest([scope, uri]) if uri is not None else None
    return entry


def _parent_at(items, position, deadline):
    for index in range(1, position + 1):
        if monotonic() >= deadline:
            raise TimeoutError
        try:
            item = next(items)
        except StopIteration as error:
            raise Rejected("The parent position was not observed in this scope.") from error
    return item


def _observe(root, positions, instance, scope, limit, deadline, result, include_source):
    items = iter(root.children)
    for position in positions:
        parent = _parent_at(items, position, deadline)
        result["parents"].append(_entry(parent, instance, scope, include_source))
        if monotonic() >= deadline:
            raise TimeoutError
        items = iter(parent.children)
    for _ in range(limit + 1):
        if monotonic() >= deadline:
            raise TimeoutError
        try:
            item = next(items)
        except StopIteration:
            if monotonic() >= deadline:
                raise TimeoutError
            return "complete", None
        if monotonic() >= deadline:
            raise TimeoutError
        if len(result["items"]) == limit:
            return "partial", "item_limit"
        entry = _entry(item, instance, scope, include_source)
        if monotonic() >= deadline:
            raise TimeoutError
        result["items"].append(entry)


def probe_browser(instance, scope, limit, positions):
    if not isinstance(scope, str) or scope not in SCOPES:
        raise Rejected("Unknown Browser probe scope.")
    if type(limit) is not int or not 1 <= limit <= LIMIT:
        raise Rejected(f"Choose a Browser sample limit from 1 to {LIMIT}.")
    if (not isinstance(positions, list) or len(positions) > DEPTH
            or any(type(position) is not int or not 1 <= position <= LIMIT for position in positions)):
        raise Rejected(f"Choose up to {DEPTH} Browser parent positions from 1 to {LIMIT}.")

    return observe_browser(instance, scope, limit, positions)


def observe_browser(instance, scope, limit, positions, deadline=None, *, include_source=False):
    start = monotonic()
    deadline = start + WORK_SECONDS if deadline is None else deadline
    result = {"protocol": PROTOCOL, "session": instance, "scope": scope, "positions": positions,
              "parents": [], "items": []}
    try:
        from Live import Application

        browser = Application.get_application().browser
        root = getattr(browser, SCOPES[scope], None)
        if root is None:
            coverage, reason = "unsupported", "scope_unexposed"
        elif monotonic() >= deadline:
            raise TimeoutError
        else:
            coverage, reason = _observe(root, positions, instance, scope, limit, deadline, result, include_source)
    except TimeoutError:
        coverage, reason = "partial", "time_budget"
    except (ImportError, AttributeError, TypeError, RuntimeError):
        coverage, reason = "unavailable", "browser_read_failed"
    return result | {"coverage": coverage, "reason": reason, "host_ms": round((monotonic() - start) * 1000, 3)}
