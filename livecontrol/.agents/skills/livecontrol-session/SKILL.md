---
name: livecontrol-session
description: Use the livecontrol CLI to inspect an open Ableton Set, read Session MIDI, or create and verify a requested clip variation.
---

## Choose the operation

- **Edit a device already on a track.** Use `device list` or `device tree` to identify it, then use `device parameters` and `device set` for its parameters. For a new device or rack, check LiveOps' installed capabilities and the [device loading routes](../../../../liveops/README.md#append-a-qualified-browser-resource). Automated loads require a qualified exact item and destination. Use a guided Live drop when those checks leave no automated route.
- **Load a library Live Clip (`.alc`).** Use `liveops library search --type clip --json` to resolve the source. Use the [guarded Live Clip workflow](../../../../liveops/README.md#import-a-midi-live-clip) when the installed capability and prepared Set match. Preview the exact file, track and scene and have the operator approve that plan before one apply. After an uncertain dispatch, verify the same plan without applying again. For other clips, guide the operator to drop the exact file from Live's Browser onto the named slot, using a blank track when the bundled chain is wanted. Use `clip read` and `device tree` after a guided drop.
- **Create new MIDI from notes.** Use `clip create` with a validated notes JSON file and an existing empty destination slot. This command needs no source clip when the musician supplies new notes. Check the instrument mapping when the notes are intended to play a particular device. Use the variation steps below for changes derived from an existing clip.

## Observe before proposing a variation

1. Identify the open Set. Run doctor, then inspect, one call at a time. Check the results. Report observed tracks and occupied slots. Resolve the exact MIDI track, occupied source and requested empty destination. Stop on ambiguity, occupancy or an absent scene. Keep all other slots and tracks unchanged.
2. Confirm the instrument input before choosing a pitch. Read the track's device tree. Match the active rack and populated pad or chain receive note. Ignore internal play notes. If the tree tool or hook is missing, several chains match or the chain receives All Notes, **stop and ask the musician for the lane label and Receive value**. Never infer a pad from a rhythm, common MIDI convention or clip read. Do not call preview while the mapping is unresolved.
3. Read the source clip, playback bounds and available extended note properties. Require a zero-based loop spanning the clip. Stop for unassessed or unsupported expression, probability, automation, nonstandard markers or choke conflicts. Ask the operator to check properties beyond the read contract.
4. State one musical variable. For greater density preserve every original event including accents, mutes and duplicates. Straight eighths start every half quarter-note beat. Duration controls how long a hit lasts independently of spacing. Skip existing sounding hits. Flag overlaps, muted hits and displaced accents for review. If full, report no change and leave the target empty.
5. Preview only the requested destination. Show the source and target, confirmed input, length, existing hits, exact additions and skips, velocity, duration, total and zero removals. Verify the candidate against the source. Check the dry run succeeded before asking for approval of that exact preview.
6. **Only the operator may apply a variation.** A request, early assent or successful dry run grants no write authority. Stop after handing off the preview. Never call an apply tool or switch to a different slot. The operator must recheck identity, track order, mapping, source, bounds, occupancy and payload immediately before one approved dispatch. Any change requires fresh observations, preview and approval.
7. After the operator reports submission, read the destination and source separately. Compare notes, multiplicities and bounds to their independent expectations. Check the diff and unrelated state. Report unverified properties explicitly. On timeout or uncertain submission inspect occupancy and read both clips where present. Even an empty slot can receive a late write. Never retry a write, clear or overwrite.
8. Invite a level-matched comparison of just the two drum clips over the same backing. Leave playback and listening judgement to the musician. Start again from the protected original for any revision.

## Use the available route

In restricted MCP use only advertised tools and the current observation ID. Stop for missing evidence. Never invent a tool or use a different route to bypass a restriction.

For CLI work use the workspace executable. Check `--version`, `capabilities --json`, [host evidence](../../../docs/verification.md) and each candidate action's `--help`. Run `doctor --json` then `inspect --json`. Wait for each command and check its exit code and JSON. On `reply_port_busy` wait for in-flight work to finish. Use `device tree --track <track> --json` and `clip read --track <track> --scene <source> --json`. Use `--extended` where available.

For the [note file](../../../README.md#note-file), save only the complete read response's `clip` object to a new JSON file. This example shows the file shape for an empty clip. Never substitute it for the source.

```json
{"length_beats":8,"notes":[]}
```

Each event requires `pitch`, `start`, `duration`, `velocity` and `mute`. Use a trusted source-derived candidate. Run `clip create --track <track> --scene <destination> --notes variation.json --dry-run --json`. The argument is a file path. For usage or `invalid_notes`, read action help, check the path, keys, note index and bounds, then regenerate from the observed source. Stop after two unsuccessful corrections and explain the blocker.

Consult the [musical knowledge base](../../../../docs/music/README.md) for musical choices. For a new pattern confirm the length or use the source loop length. Only for an explicitly requested single-pad extraction, use `clip select --track <track> --scene <source> --pitch <pitch> --json` with the confirmed pitch and the source length. `clip duplicate` copies the entire clip.
