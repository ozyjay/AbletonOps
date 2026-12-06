"""Offline compatibility evidence for AbletonOSC on Live 12.4.16."""

from ..backend import BackendTarget, HostEvidence

TARGET: BackendTarget = {
    "live_version": "12.4.16", "edition": "Suite", "platform": "Windows",
    "backend": "AbletonOSC", "pinned_revision": "0ca68214bd62c9b5cb641ca34006cfd70ba94430",
}
LIMITATIONS = {"clip shift": "Rebuilds selected notes using five MIDI fields.",
               "clip duplicate": "Verifies MIDI notes or audio path and playback bounds."}

_INITIAL_COMMANDS = ("inspect", "clip read", "clip create")
_SCRATCH_COMMANDS = (
    "song read", "transport status", "transport seek", "track create", "track duplicate",
    "track delete", "track set", "scene create", "scene duplicate", "scene delete", "scene read",
    "scene set", "clip find-empty", "clip duplicate", "clip clear", "clip move", "clip settings",
    "clip diff", "clip diagnose", "clip select", "clip audition", "clip status",
    "track read", "track set panning", "track send",
    "track routing", "mix snapshot", "mix diff", "mix recall", "device list", "arrangement list",
    "arrangement locators",
)

HOST_EVIDENCE: dict[str, HostEvidence] = {
    **{command: {"live_version": TARGET["live_version"], "checkout": "847eaf3",
                 "record": "docs/archive/v0.1.0-plan.md"}
       for command in _INITIAL_COMMANDS},
    **{command: {"live_version": TARGET["live_version"], "date": "2026-12-05", "record": "docs/verification.md"}
       for command in _SCRATCH_COMMANDS},
    "arrangement rename-locator": {"live_version": TARGET["live_version"], "date": "2026-12-06",
                                    "record": "docs/verification.md#6-december-2026-arrangement-locator-rename"},
}
