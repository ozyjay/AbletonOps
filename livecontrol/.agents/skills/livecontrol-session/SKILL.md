---
name: livecontrol-session
description: Use the livecontrol CLI to inspect an open Ableton Set, read Session MIDI, or create and verify a requested clip variation.
---

Use the installed executable identified by the workspace instructions. Before choosing commands for an edit, run `--version` and `capabilities --json`, then run `--help` on each candidate subcommand to confirm its exact options. Use the capability report for operation coverage and [the verification record](../../../docs/verification.md) for host evidence. If parsing fails, read that subcommand's help and correct the invocation before asking the user for input.

Run `doctor --json` and `inspect --json` to establish connectivity and identify the exact track, scene, and slot occupancy. Run OSC commands sequentially because the production reply port is shared. Treat a request such as “Drums scene 2 in scene 3” as a destination on Drums unless the user specifies another track.

For musical choices, consult the [AbletonOps musical knowledge base](../../../../docs/music/README.md). For a variation, read the source with `clip read --track <track> --scene <source> --json` and use its `clip` object as the note-file payload. Preserve the musical properties outside the requested change.

For a kick-only or other single-pad variation, confirm the source kit's MIDI pitch and use `clip select --track <track> --scene <source> --pitch <pitch> --json`. Its `notes` array is the selection. Put those notes and the source `clip.length_beats` in the [note-file format](../../../README.md#note-file). Preview `clip create --track <track> --scene <destination> --notes <file> --dry-run --json` in the empty destination. `clip duplicate` copies the entire clip.

When the user has requested the edit in that Set, apply the previewed create, then read back the destination and compare its notes and playback bounds. Re-read the source to verify its MIDI and playback bounds when preservation is part of the request. Report the track, scene, length, and musical change. Report heard results from a listening pass or user feedback.

If the target Set is ambiguous, identify it before writing. If creation times out or verification fails, inspect occupancy and read any resulting clip before deciding whether a retry is appropriate.
