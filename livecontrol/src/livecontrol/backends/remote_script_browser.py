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
MAX_AUDIO_DEVICE_SCOPE = "max-audio-device"
# Qualified on Live 12.4.17. This pins the built-in device, independently of
# any same-named .amxd visible elsewhere in the much larger Browser category.
MAX_AUDIO_DEVICE_KEY = "d4159ffaff9335e8567871ea93ce1ea6c392d8df618fe6ce3f28a6e522d58a05"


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


def materialize_browser_item(instance, scope, positions, index, expected, deadline):
    """Return the rechecked Live item to the current callback only."""
    from Live import Application

    browser = Application.get_application().browser
    if scope == MAX_AUDIO_DEVICE_SCOPE:
        try:
            item, entry = _qualified_max_audio_device(browser, instance, deadline)
        except TimeoutError as error:
            raise Rejected("The qualified Max Audio Effect exceeded the resolution budget.") from error
        if positions or index or entry != expected:
            raise Rejected("The qualified Max Audio Effect changed before dispatch.")
        return browser, item
    level = getattr(browser, SCOPES[scope])
    try:
        for position in (*positions, index + 1):
            level = _parent_at(iter(level.children), position, deadline)
    except TimeoutError as error:
        raise Rejected("The live Browser item exceeded the resolution budget.") from error
    if _entry(level, instance, scope, True) != expected or not level.is_loadable or monotonic() >= deadline:
        raise Rejected("The exact Browser item changed or stopped being loadable before dispatch.")
    return browser, level


def _qualified_max_audio_device(browser, instance, deadline):
    family = _parent_at(iter(browser.max_for_live.children), 1, deadline)
    if family.name != "Max Audio Effect":
        raise Rejected("The qualified Max Audio Effect category is unavailable.")
    item = _parent_at(iter(family.children), 1, deadline)
    entry = _entry(item, instance, "max-for-live", True)
    if (entry["name"], entry["source_key"], entry["loadable_hint"]) != ("Max Audio Effect", MAX_AUDIO_DEVICE_KEY, True):
        raise Rejected("The qualified Max Audio Effect identity is unavailable.")
    if monotonic() >= deadline:
        raise TimeoutError
    return item, entry


def observe_max_audio_device(instance, positions, deadline):
    report = {"scope": MAX_AUDIO_DEVICE_SCOPE, "positions": positions, "parents": [], "items": []}
    if positions:
        return report | {"coverage": "unsupported", "reason": "built_in_device_only"}
    try:
        from Live import Application

        browser = Application.get_application().browser
        _, entry = _qualified_max_audio_device(browser, instance, deadline)
    except TimeoutError:
        return report | {"coverage": "partial", "reason": "time_budget"}
    except (Rejected, AttributeError, ImportError, RuntimeError, TypeError):
        return report | {"coverage": "unavailable", "reason": "qualified_device_unobserved"}
    return report | {"coverage": "complete", "reason": None, "items": [entry]}
