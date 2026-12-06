"""Available CLI operations and their verification evidence."""

from .backends.abletonosc_metadata import HOST_EVIDENCE, LIMITATIONS, TARGET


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
    for operation in operations:
        evidence = HOST_EVIDENCE.get(operation["command"])
        if evidence is not None:
            operation["host_evidence"] = evidence.copy()
    pending = {
        "set": "tuning, active view and scoped snapshot/diff",
        "structure": "reorder, group membership, return and master addressing",
        "midi": "extended notes, in-place transforms, merge, split and groove assignment",
        "capture": "capture verification, take lanes and comping",
        "audio": "import, fades, warp markers, replacement and relinking",
        "mix": "snapshot and recall for sends, routing and device parameters",
        "devices": "nested racks, chains, pads, macros, loading and reordering",
        "automation": "Session and Arrangement envelope editing",
        "arrangement": "locator creation and deletion, placement and timeline edits",
        "delivery": "automated Set lifecycle, assets, freeze/flatten and rendering",
    }
    return {
        "target": TARGET.copy(),
        "operations": operations,
        "pending": [{"area": area, "scope": scope} for area, scope in pending.items()],
        "limitations": LIMITATIONS.copy(),
    }
