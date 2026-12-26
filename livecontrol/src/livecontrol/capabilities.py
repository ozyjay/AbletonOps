"""Available CLI operations and their verification evidence."""

from .backends.abletonosc_metadata import HOST_EVIDENCE, LIMITATIONS, TARGET
from .notes import TRANSFORMS


def report():
    groups = (
        ("set", "inspect", "song read", "song selection"),
        ("transport", "transport status", "transport play", "transport stop",
         "transport seek", "transport loop", "transport launch-scene", "track stop-clips"),
        ("structure", "track create", "track duplicate", "track delete", "track set",
         "scene create", "scene duplicate", "scene delete", "scene read", "scene set"),
        ("session", "clip find-empty", "clip duplicate", "clip clear", "clip move",
         "clip settings", "clip playback-region", "clip launch", "clip stop",
         "clip status", "clip audition"),
        ("midi", "clip read", "clip create", "clip diff", "clip shift", "clip diagnose", "clip select"),
        ("timing", "timing"),
        ("midi", "transform transpose", "transform shift", "transform trim", "transform stretch",
         "transform quantize", "transform velocity", "transform humanize"),
        ("capture", "track set arm", "track set current_monitoring_state", "song recording", "song capture-midi"),
        ("audio", "clip audio", "clip audio-set"),
        ("mix", "track read", "track set volume", "track set panning", "track send",
         "track routing", "track route", "mix snapshot", "mix diff", "mix recall"),
        ("devices", "device list", "device parameters", "device set"),
        ("automation", "song restore-automation"),
        ("arrangement", "arrangement list", "arrangement locators", "arrangement rename-locator"),
        ("delivery", "delivery export-midi", "delivery inspect-stems"),
    )
    operations = [
        {"area": area, "command": command, "status": "implemented"}
        for area, *commands in groups for command in commands
    ]
    hook_operations = (
        ("midi", "clip read --extended", "clip shift --in-place", "song grooves", "clip groove", "clip split",
         "clip merge",
         *(f"clip transform {operation}" for operation in TRANSFORMS)),
        ("capture", "song capture-session"),
        ("arrangement", "arrangement add-locator", "arrangement delete-locator", "arrangement place-scenes",
         "arrangement duplicate-section", "arrangement move-clip", "arrangement trim-clip", "arrangement take-lanes"),
        ("automation", "envelope read", "envelope set-point"),
        ("structure", "song structure"),
        ("devices", "device tree", "device move", "device plan-insert", "device apply-insert", "device verify-insert"),
        ("browser", "browser probe", "browser list", "browser resolve"),
        ("audio", "warp read", "warp add", "warp move", "warp delete"),
    )
    operations.extend({"area": area, "command": command, "status": "implemented",
                       "requires": "LiveControl Remote Script hook"}
                      for area, *commands in hook_operations for command in commands)
    operations.append({"area": "setup", "command": "bridge stage", "status": "implemented"})
    for operation in operations:
        evidence = HOST_EVIDENCE.get(operation["command"])
        if evidence is not None:
            operation["host_evidence"] = evidence.copy()
    pending = {
        "set": "tuning, active view and scoped snapshot/diff",
        "structure": "track and scene reorder, group edits, return and master writes",
        "midi": "merging per-note expression and clip envelopes, splitting sustained notes, and clearing groove assignments",
        "capture": "Arrangement and overdub capture read-back, comp selection edits",
        "audio": "fades, sample replacement and relinking",
        "mix": "snapshot and recall for sends, routing and device parameters",
        "devices": "nested parameter access, rack editing, macro mappings, broader loading and reordering",
        "browser": "wider Browser coverage and qualification of additional device and preset identities",
        "automation": "Arrangement envelope editing and Session curves beyond individual points",
        "arrangement": "unwarped placement for trimmed clips and mismatched spans, overlapping moves, left-edge trimming, audio and unlooped trimming, and section automation",
        "delivery": "freeze/flatten and delivery through additional formats and hardware outputs",
    }
    return {
        "target": TARGET.copy(),
        "operations": operations,
        "pending": [{"area": area, "scope": scope} for area, scope in pending.items()],
        "limitations": LIMITATIONS.copy(),
    }
