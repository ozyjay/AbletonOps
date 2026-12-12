---
name: livecontrol-session
description: Use the livecontrol CLI to inspect an open Ableton Set, read Session MIDI, or create and verify a requested clip variation.
---

Use the installed executable identified by the workspace instructions. Before choosing commands for an edit, run `--version` and `capabilities --json`, then run `--help` on each candidate subcommand to confirm its exact options. Use the capability report for operation coverage and [the verification record](../../../docs/verification.md) for host evidence. If parsing fails, read that subcommand's help and correct the invocation before asking the user for input.

For ideas about a named Set, check the live session before falling back to general suggestions. Run `doctor --json`, wait for it to finish, then run `inspect --json` in a separate call. Run every OSC command in sequence because the production reply port is shared. Check the command's exit code and JSON even when the shell tool reports completion. On `reply_port_busy`, let any in-flight call finish before retrying. On a timeout, report that Live did not answer. Inventory shows track names and slot occupancy. Use `clip read` for the musical content of a MIDI slot. Treat a request such as “Drums scene 2 in scene 3” as a destination on Drums unless the user specifies another track.

For musical choices, consult the [AbletonOps musical knowledge base](../../../../docs/music/README.md). For a variation, read the source with `clip read --track <track> --scene <source> --json` and use its `clip` object as the note-file payload. If the user asks for a new pattern, choose a concrete pattern and use the source loop length unless they specify another length. For a drum variation focused on hats, keep the rest of the drum notes in the payload and change only the confirmed hat pitches. `clip read` gives MIDI pitches and timing. Check the actual Drum Rack pad mapping in Live when the labels are needed. Ask for the specific mapping only if it remains unresolved. Preserve the musical properties outside the requested change.

For a kick-only or other single-pad variation, confirm the source kit's MIDI pitch and use `clip select --track <track> --scene <source> --pitch <pitch> --json`. Its `notes` array is the selection. Put those notes and the source `clip.length_beats` in the [note-file format](../../../README.md#note-file). Preview `clip create --track <track> --scene <destination> --notes <file> --dry-run --json` in the empty destination. `clip duplicate` copies the entire clip.

When the user has requested the edit in that Set, apply the previewed create, then read back the destination and compare its notes and playback bounds. Re-read the source to verify its MIDI and playback bounds when preservation is part of the request. Report the track, scene, length, and musical change. Report heard results from a listening pass or user feedback.

If the target Set is ambiguous, identify it before writing. If creation times out or verification fails, inspect occupancy and read any resulting clip before deciding whether a retry is appropriate.
