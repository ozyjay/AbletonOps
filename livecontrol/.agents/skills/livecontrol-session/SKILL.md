---
name: livecontrol-session
description: Use the livecontrol CLI to inspect an open Ableton Set, read Session MIDI, or create and verify a requested clip variation.
---

Use the installed CLI described in the [subproject README](../../../README.md). Run `doctor --json` and `inspect --json` to establish connectivity and identify the exact track, scene, and slot occupancy. Run OSC commands sequentially because the production reply port is shared.

For musical choices, consult the [AbletonOps musical knowledge base](../../../../docs/music/README.md) and choose a recipe that fits the user's intent. Check `capabilities --json` and the [verification record](../../../docs/verification.md) for operation-specific evidence. A matching MIDI read-back verifies stored notes. Report heard results from a listening pass or user feedback.

For a variation, read the source clip and use its `clip` object as the note-file payload. Preserve the musical properties outside the requested change. Resolve an empty destination on the requested track and preview the edit with `--dry-run`. When the user has requested the edit in that Set, create it and compare the read-back with the intended notes. Report the track, scene, length, and musical change.

If the target Set is ambiguous, identify it before writing. If creation times out or verification fails, inspect occupancy and read any resulting clip before deciding whether a retry is appropriate.
