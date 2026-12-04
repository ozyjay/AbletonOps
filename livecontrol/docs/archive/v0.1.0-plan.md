# livecontrol development plan

Build a Windows CLI that lets Codex inspect and edit the open Ableton Live Set. The first release targets Live 12.4.16 Suite and uses the AbletonOSC Control Surface. Python is the proposed implementation language. The CLI accepts ordinary command arguments and JSON note files and returns JSON when requested.

## 1. Connect and inspect

- [x] Pin the AbletonOSC protocol and setup instructions to revision `0ca68214bd62c9b5cb641ca34006cfd70ba94430`.
- [x] Verify the pinned revision with a scratch Set in Live 12.4.16 Suite on Windows.
- [x] Bind the loopback reply port (UDP 11001) before sending to port 11000. Keep one request outstanding and match the reply address and any echoed indices. Report a busy reply port separately from a timeout. [AbletonOSC protocol](https://github.com/ideoforms/AbletonOSC#usage)
- [x] Add `livecontrol doctor` to check whether AbletonOSC responds.
- [x] Add `livecontrol inspect --json` to list tempo, tracks, and scenes in the open Set.
- [x] Set a response timeout and report how to check Live and the AbletonOSC Control Surface if no response arrives.

**Done when** the CLI reports the correct tempo, tracks, and scenes in a scratch Set and gives a useful error when Live is closed or the Control Surface is disabled.

## 2. Read Session MIDI

- [x] Include slot occupancy in inspection so Codex can identify the next empty scene on the source track. Translate user-facing scene numbers to zero-based OSC indices at the transport boundary.
- [x] Give clip reads and writes the same musical payload: clip length in beats plus notes with pitch, start, duration, velocity, and mute. Measure note starts from clip beat zero. The first release promises fidelity for these fields only.
- [x] Add `livecontrol clip read --track "Drums" --scene 1 --json`.
- [x] Return note pitch, start beat, duration in beats, velocity, and mute state.
- [x] Use one-based scene numbers and report missing or ambiguous tracks, empty slots, and audio clips clearly.

**Done when** the reported notes match what Live shows for a known Session MIDI clip.

## 3. Write and verify a groove

- [x] Reject invalid pitches, non-finite timing, nonpositive lengths, and notes outside the requested clip bounds before creating the clip. Confirm a MIDI-capable target and recheck occupancy at execution time, including after a dry run.
- [x] Treat creation and note insertion as separate writes. Verify creation before insertion. If delivery is uncertain, query the slot and report the observed state. Blind retries can duplicate notes. The occupancy check and write are separate calls, so concurrent edits in Live can still race.
- [x] Compare note collections independent of ordering, preserving duplicate counts and allowing for OSC float precision. Exercise lost replies, occupied slots, and dry runs against a local OSC test double.
- [x] Repeat the successful round trip in Live.
- [x] Add `livecontrol clip create --track "Drums" --scene 2 --notes groove.json` and document the JSON format, including clip length and note timing in beats.
- [x] Add `--dry-run` to report the resolved track, scene, clip length, and note count without editing the Set.
- [x] Validate the full note file and check that the slot is empty before writing.
- [x] Read the clip back after writing. Report verification failures or partial writes with the affected track and scene so the edit can be inspected before retrying.

**Done when** the CLI can write a two-bar groove into an empty slot, verify the stored notes, and reject a repeat against the occupied slot.

## 4. Package it for Codex

- [x] Package the CLI as the `livecontrol` command on Windows and document installation and AbletonOSC setup.
- [x] In JSON mode emit one parseable result on stdout, keep diagnostics on stderr, and return a nonzero exit status for failed or unverified edits. Test these conventions from PowerShell.
- [x] Document the scratch-Set workflow for a fresh Codex chat.

**First release acceptance check** In a scratch Set in Live 12.4.16 Suite, ask Codex to read a drum clip, create a two-bar variation in the next empty Session slot, and report what changed. Compare the new clip against the CLI’s read-back in Live.

## After the first release

The [capability roadmap](docs/capabilities.md) maps composable Set operations, backend investigations, and acceptance workflows for future releases.

Consider scene launching and mixer control based on use in real projects. If Arrangement editing, automation, or plug-in loading becomes a priority, verify the specific operations exposed by the backend before designing commands around them.

## Verification record — 5 December 2026

Windows checkout at `847eaf3` with the port-isolation changes in the working tree, Live 12.4.16 Suite, and the AbletonOSC revision pinned above.

- Automated suite passed 9/9 with ephemeral loopback ports while Live remained open.
- Installed CLI connected and inspected the open Set at 123 BPM across 20 scenes. Reading Drums scene 1 returned 28 notes. A dry run targeting empty scene 3 reported 8 beats and 12 notes.
- Live write acceptance passed in the authorized Drums scene 3 of `drums5050_piano`. The eight-beat variation kept the first five source notes and added pitch 42 at beat 7.5 (duration 0.125 beats, velocity 50). Dry run and creation each reported six notes. A repeat create returned `occupied_slot` with exit code 1. Independent read-back matched the length and all six notes field by field. Scene 1 still matched the original 32-beat, 28-note read.
