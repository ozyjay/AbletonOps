"""Available CLI operations and their verification evidence."""

PINNED_REVISION = "0ca68214bd62c9b5cb641ca34006cfd70ba94430"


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
        ("arrangement", "arrangement list", "arrangement locators"),
        ("delivery", "delivery export-midi", "delivery inspect-stems"),
    )
    operations = [
        {"area": area, "command": command, "status": "implemented"}
        for area, *commands in groups for command in commands
    ]
    historical = {"inspect", "clip read", "clip create"}
    scratch_checks = {
        "song read", "transport status", "transport seek", "track create", "track duplicate",
        "track delete", "track set", "scene create", "scene duplicate", "scene delete", "scene read",
        "scene set", "clip find-empty", "clip duplicate", "clip clear", "clip move", "clip settings",
        "clip diff", "clip diagnose", "clip select", "clip audition", "clip status",
        "track read", "track set panning", "track send",
        "track routing", "mix snapshot", "mix diff", "mix recall", "device list", "arrangement list",
        "arrangement locators",
    }
    for operation in operations:
        if operation["command"] in historical:
            operation["host_evidence"] = {
                "live_version": "12.4.16", "checkout": "847eaf3",
                "record": "docs/archive/v0.1.0-plan.md",
            }
        elif operation["command"] in scratch_checks:
            operation["host_evidence"] = {
                "live_version": "12.4.16", "date": "2026-12-05", "record": "docs/verification.md",
            }
    pending = {
        "set": "tuning, active view and scoped snapshot/diff",
        "structure": "reorder, group membership, return and master addressing",
        "midi": "extended notes, in-place transforms, merge, split and groove assignment",
        "capture": "capture verification, take lanes and comping",
        "audio": "import, fades, warp markers, replacement and relinking",
        "mix": "snapshot and recall for sends, routing and device parameters",
        "devices": "nested racks, chains, pads, macros, loading and reordering",
        "automation": "Session and Arrangement envelope editing",
        "arrangement": "locator edits, placement and timeline edits",
        "delivery": "automated Set lifecycle, assets, freeze/flatten and rendering",
    }
    return {
        "target": {"live_version": "12.4.16", "edition": "Suite", "platform": "Windows",
                   "backend": "AbletonOSC", "pinned_revision": PINNED_REVISION},
        "operations": operations,
        "pending": [{"area": area, "scope": scope} for area, scope in pending.items()],
        "limitations": {"clip shift": "Rebuilds selected notes using five MIDI fields.",
                        "clip duplicate": "Verifies MIDI notes or audio path and playback bounds."},
    }
