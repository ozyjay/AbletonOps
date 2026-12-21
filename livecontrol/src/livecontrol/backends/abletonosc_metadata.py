"""Offline compatibility evidence for AbletonOSC on Live 12.4.16."""

from ..backend import BackendTarget, HostEvidence
from ..notes import TRANSFORMS

TARGET: BackendTarget = {
    "live_version": "12.4.16", "edition": "Suite", "platform": "Windows",
    "backend": "AbletonOSC", "pinned_revision": "0ca68214bd62c9b5cb641ca34006cfd70ba94430",
}
LIMITATIONS = {"clip shift": "Without --in-place, rebuilds selected notes using five MIDI fields.",
               "clip duplicate": "Verifies MIDI notes or audio path and playback bounds.",
               "clip read --extended": "Reads note IDs, probability, velocity deviation and release velocity. MPE curves are verified from saved Sets.",
               "arrangement place-scenes": "Copies clips onto the source track in a stopped Set. Looped sources must start at the loop start. Unwarped clips require whole samples and a compatible fixed tempo.",
               "arrangement duplicate-section": "Copies fully contained clips without clip envelopes into an empty, disjoint Arrangement range. Preserves track assignments and clip offsets.",
               "arrangement move-clip": "Moves one whole clip without clip envelopes to a disjoint range on the same track. Verifies the copy before removing the source.",
               "arrangement trim-clip": "Shortens the right edge of a one-loop MIDI clip with matching markers and without clip envelopes.",
               "arrangement add-locator": "Uses a bar start in stopped Arrangement View with Global Launch Quantization set to None or 1 Bar.",
               "arrangement delete-locator": "Checks the exact name and beat against the stopped Arrangement insertion position.",
               "envelope set-point": "Edits one continuous Session parameter at a time and compares events across the clip's playback markers and loop."}

_INITIAL_COMMANDS = ("inspect", "clip read", "clip create")
_SCRATCH_COMMANDS = (
    "song read", "transport status", "transport play", "transport stop", "transport seek",
    "track create", "track duplicate",
    "track delete", "track set", "scene create", "scene duplicate", "scene delete", "scene read",
    "scene set", "clip find-empty", "clip duplicate", "clip clear", "clip move", "clip settings",
    "clip diff", "clip diagnose", "clip select", "clip audition", "clip status",
    "track read", "track set panning", "track send",
    "track routing", "mix snapshot", "mix diff", "mix recall", "device list", "arrangement list",
    "arrangement locators",
)


def _host_check(date, heading, scope=None, *, version=TARGET["live_version"]) -> HostEvidence:
    record: HostEvidence = {"live_version": version, "date": date,
                            "record": f"docs/verification.md#{heading}"}
    if scope is not None:
        record["scope"] = scope
    return record


_MIXER = "6-december-2026-mixer-and-routing-on-livecontrol-020"
_DEVICES = "6-december-2026-device-parameters-and-recording-controls"
_AUDIO = "6-december-2026-audio-playback-and-dry-render"
_MIDI = "6-december-2026-midi-export-and-live-reimport"

HOST_EVIDENCE: dict[str, HostEvidence] = {
    **{f"clip transform {operation}": _host_check("2026-12-21", "21-december-2026-in-place-session-midi-transforms",
                                                 version="12.4.17")
       for operation in TRANSFORMS},
    "song grooves": _host_check("2026-12-21", "21-december-2026-session-groove-assignment", version="12.4.17"),
    "clip groove": _host_check("2026-12-21", "21-december-2026-session-groove-assignment", version="12.4.17"),
    "song capture-session": _host_check("2026-12-21", "21-december-2026-guarded-session-midi-capture",
                                         "Axiom Pro 49 performance captured into an exact highlighted Session slot.",
                                         version="12.4.17"),
    "clip split": _host_check("2026-12-21", "21-december-2026-session-midi-split",
                               "Split an expressive MIDI clip between notes and verified saved pressure.", version="12.4.17"),
    "clip merge": _host_check("2026-12-21", "21-december-2026-notes-only-session-midi-merge", version="12.4.17"),
    "warp delete": _host_check("2026-12-21", "21-december-2026-interior-warp-marker-deletion", version="12.4.17"),
    **{command: {"live_version": TARGET["live_version"], "checkout": "847eaf3",
                 "record": "docs/archive/v0.1.0-plan.md"}
       for command in _INITIAL_COMMANDS},
    **{command: {"live_version": TARGET["live_version"], "date": "2026-12-05", "record": "docs/verification.md"}
       for command in _SCRATCH_COMMANDS},
    "arrangement rename-locator": _host_check("2026-12-06", "6-december-2026-arrangement-locator-rename"),
    "arrangement add-locator": _host_check("2026-12-21", "21-december-2026-arrangement-locator-add-and-delete",
                                           version="12.4.17"),
    "arrangement delete-locator": _host_check("2026-12-21", "21-december-2026-arrangement-locator-add-and-delete",
                                              version="12.4.17"),
    "arrangement duplicate-section": _host_check("2026-12-21", "21-december-2026-arrangement-section-duplication",
                                                 version="12.4.17"),
    "arrangement move-clip": _host_check("2026-12-21", "21-december-2026-bounded-arrangement-clip-move",
                                         "MIDI clip with ten extended-note records.", version="12.4.17"),
    "arrangement trim-clip": _host_check("2026-12-21", "21-december-2026-bounded-arrangement-right-edge-trim",
                                         "One-loop MIDI clip and a single-step Undo.", version="12.4.17"),
    "arrangement list": _host_check("2026-12-06", "6-december-2026-internal-audio-take",
                                    "Read populated source and recorded clips on the Arrangement timeline."),
    "clip audio": _host_check("2026-12-06", _AUDIO, "Read all audio clip fields after reopening a saved copy."),
    "clip audio-set": _host_check("2026-12-06", _AUDIO, "Fine pitch round trip: 0 to 12.5 to 0 cents."),
    "clip playback-region": _host_check("2026-12-06", _MIDI, "Restored an eight-beat end marker and loop end together."),
    "delivery export-midi": _host_check("2026-12-06", _MIDI, "Live reimport matched note timing, pitch and velocity. Live shortened trailing silence."),
    "delivery inspect-stems": _host_check("2026-12-10", "10-december-2026-house-arrangement-and-aligned-stems",
                                          "Verified stereo 48 kHz PCM and equal frame counts for Live exports."),
    "device parameters": _host_check("2026-12-06", _DEVICES, "Read the 18 parameters of the Complete Vocal Strip."),
    "device set": _host_check("2026-12-06", _DEVICES, "Continuous Air macro and quantized Device On round trips."),
    "mix recall": _host_check("2026-12-06", _MIXER, "Restored volume, pan, mute and solo together."),
    "song capture-midi": _host_check("2026-12-06", "6-december-2026-midi-capture-and-diagnosis-on-livecontrol-020",
                                    "Separate inspection observed a captured clip, playback and inferred tempo."),
    "song recording": _host_check("2026-12-06", _DEVICES, "Round-tripped all three switches in a stopped, unarmed Set."),
    "song restore-automation": _host_check("2026-12-10", "10-december-2026-bounded-arrangement-automation",
                                           "Arrangement Track Volume playback resumed following a manual lane edit and override."),
    "track route": _host_check("2026-12-06", _MIXER, "Round-tripped input and output types and channels."),
    "track send": _host_check("2026-12-06", _MIXER, "Send A changed from 0 to 0.25 and back."),
    "track set arm": _host_check("2026-12-06", _MIXER, "Arm change and restore on an audio track."),
    "track set current_monitoring_state": _host_check("2026-12-06", _MIXER, "Monitoring change and restore on an audio track."),
    "track set volume": _host_check("2026-12-06", _MIXER, "Volume change and snapshot restore on an audio track."),
    "clip read --extended": _host_check("2026-12-10", "10-december-2026-in-place-midi-and-scene-placement",
                                       "Read note IDs, probability, velocity deviation and release velocity on the expressive MIDI fixture."),
    "clip shift --in-place": _host_check("2026-12-10", "10-december-2026-in-place-midi-and-scene-placement",
                                        "One note moved with all other note fields, nine neighbors and its saved MPE pressure events unchanged."),
    "arrangement place-scenes": _host_check("2026-12-10", "10-december-2026-in-place-midi-and-scene-placement",
                                            "Two MIDI scenes, warped audio placement, empty slots and an occupied-range rejection."),
    "envelope read": _host_check("2026-12-10", "10-december-2026-session-volume-envelope",
                                 "Read five Session Track Volume breakpoints, control coefficients and native values."),
    "envelope set-point": _host_check("2026-12-10", "10-december-2026-session-volume-envelope",
                                      "Replaced the interior Track Volume point, verified the other points and observed playback."),
    "arrangement take-lanes": _host_check("2026-12-10", "10-december-2026-take-lanes-comping-and-track-structure",
                                         "Read two source takes and the main-lane spans before and after a guided comp."),
    "song structure": _host_check("2026-12-10", "10-december-2026-take-lanes-comping-and-track-structure",
                                  "Observed a new group, its two children, two return tracks and Main."),
    "warp read": _host_check("2026-12-10", "10-december-2026-warp-marker-editing",
                             "Read the visible markers, Live's hidden endpoint, sample path and playback bounds."),
    "warp add": _host_check("2026-12-10", "10-december-2026-warp-marker-editing",
                            "Added three anchors on the test WAV using its current warp mapping."),
    "warp move": _host_check("2026-12-10", "10-december-2026-warp-marker-editing",
                             "Moved the 1-second anchor from clip beat 2 to 2.25 with other anchors and bounds preserved."),
}
