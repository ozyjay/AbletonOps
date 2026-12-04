# livecontrol

`livecontrol` is a Windows CLI for inspecting an open Ableton Live Set, reading a Session MIDI clip and creating a verified MIDI clip in an empty slot. The first release targets Ableton Live 12.4.16 Suite and uses AbletonOSC.

## Install on Windows

From the repository root in PowerShell 7, with Python 3.10 or later installed:

```powershell
py -m venv .\livecontrol\.venv
.\livecontrol\.venv\Scripts\python.exe -m pip install .\livecontrol
.\livecontrol\path.ps1
livecontrol --help
```

Run the [PATH script](path.ps1) in the PowerShell terminal where you want to use LiveControl. The change applies to that session and any child processes it starts. Run `Add` again in a fresh terminal. You can also call `.\livecontrol\.venv\Scripts\livecontrol.exe` directly from the repository root.

```powershell
.\livecontrol\path.ps1 Add     # Put this checkout's LiveControl first on PATH
.\livecontrol\path.ps1 Status  # Show whether it is installed and which command PowerShell finds
.\livecontrol\path.ps1 Remove  # Remove this checkout's LiveControl entry
```

Download and extract [AbletonOSC at revision `0ca68214bd62c9b5cb641ca34006cfd70ba94430`](https://github.com/ideoforms/AbletonOSC/archive/0ca68214bd62c9b5cb641ca34006cfd70ba94430.zip). Rename the extracted folder to `AbletonOSC` and place it in `Remote Scripts` under your Live User Library. The default library is under `Documents\Ableton\User Library`. For a custom library, use the location configured in Live. Restart Live, open **Settings > Link, Tempo & MIDI**, and choose **AbletonOSC** in a free **Control Surface** row. The MIDI input and output for that row can be left at **None**. [Ableton’s remote script installation guide](https://help.ableton.com/hc/en-us/articles/209072009-Installing-third-party-remote-scripts)

LiveControl uses UDP on `127.0.0.1`, sends to port `11000` and binds port `11001` for replies. Run one OSC client at a time. If `doctor` times out, check that Live is open and the Control Surface is enabled. Use `livecontrol --timeout 5 doctor --json` to allow five seconds per query. [AbletonOSC protocol](https://github.com/ideoforms/AbletonOSC/tree/0ca68214bd62c9b5cb641ca34006cfd70ba94430#usage)

## Inspect, read and create

Track names are exact and must be unique in the Set. Scene numbers start at 1. `inspect` lists the tempo, scenes and each track’s slot occupancy. These commands use a scratch Set with a MIDI track named `Drums`, a source clip in scene 1 and an empty slot in scene 2.

```powershell
livecontrol doctor --json
livecontrol inspect --json
livecontrol clip read --track "Drums" --scene 1 --json
livecontrol clip create --track "Drums" --scene 2 --notes .\livecontrol\examples\groove.json --dry-run --json
livecontrol clip create --track "Drums" --scene 2 --notes .\livecontrol\examples\groove.json --json
```

JSON mode writes one result object to stdout and diagnostics to stderr. Failures return a nonzero exit code and an `error` object. A dry run reports the resolved track and scene, clip length, and note count. Creation checks the slot again, verifies the empty clip before inserting notes, and returns the stored clip when verification succeeds. If a write cannot be verified, the CLI reports the affected slot and observed state. Inspect the slot in Live before retrying. Keep the scratch Set stable during a write because Live and the CLI can both change the Set between OSC calls.

## Audition a clip

Copy a Session clip into an empty slot on the same track with `livecontrol clip duplicate --track Piano --from-scene 1 --to-scene 2`. Add `--dry-run` to check the destination first. The command uses Live’s native copy for MIDI and audio clips, then checks destination occupancy and playback bounds.

Compare MIDI notes with `livecontrol clip diff --track Drums --from-scene 1 --to-scene 3 --bars 2 --json`. The window includes note starts from beat zero up to the end of the requested bars in the Set’s meter (exclusive). Omit `--bars` to compare all stored notes. Matching uses all five note fields and preserves duplicate counts. An edited note appears as one removal and one addition.

Run `livecontrol clip audition --track Drums --from-scene 1 --to-scene 3` to launch scene 1 for two bars, then switch to scene 3 and leave it playing. Use `--bars N` for another positive whole-bar count. Both clips need effective one-bar launch quantization. The CLI follows the song transport, so keep the timeline moving forward through the audition.

To audition the variation in Session View, run the first command and listen. Run the second when finished.

```powershell
livecontrol clip launch --track "Drums" --scene 3
livecontrol clip stop --track "Drums" --scene 3
```

Both commands target a single occupied clip. The `sent` result confirms local dispatch. Live controls launch timing through its quantization settings. Stopping the clip leaves the song transport running.

Run `livecontrol clip status --track "Drums" --scene 3 --json` to read Live’s `is_playing` and `is_triggered` flags. They are sampled in sequence and can change across a quantization boundary.

## Note file

`clip read` also returns `playback_region` (start and end markers, loop bounds and looping state) and `first_note_beat` beside the reusable `clip` payload.

To preview playing a captured take once from beat 0 through beat 24:

```powershell
livecontrol clip playback-region --track Piano --scene 3 --start 0 --end 24 --no-looping --dry-run --json
```

Remove `--dry-run` to apply the change and verify the bounds and note data. Use `--loop-start`, `--loop-end`, and `--looping` to set loop playback. All positions are in beats relative to clip beat zero.

Use `clip shift` to move all MIDI notes by a signed number of beats. Preview an earlier shift with:

```powershell
livecontrol clip shift --track Piano --scene 3 --beats -1 --dry-run --json
```

Use a positive offset to move later. Remove `--dry-run` to apply and verify the edit. Every shifted note must start inside the playback markers. Note durations and playback bounds stay fixed. AbletonOSC rebuilds the notes using the five fields below, so extra per-note data such as probability and expression may be lost.

Add `--chord 2` to move only the second group of notes played together. Groups are counted from the earliest stored onset. Each includes onsets within 0.25 beats of its first note; adjust this with `--chord-window` for a wider roll or tighter separation. Alternatively, use `--from-beat 7` for notes starting at beat offset 7 or later. A dry run lists the selected onset positions before the shift. Only selected notes are rebuilt.

`clip read` and a verified `clip create` return the musical payload in their `clip` property. Save that object as the note file for a subsequent create. The [two-bar example](examples/groove.json) uses this format:

```json
{
  "length_beats": 8,
  "notes": [
    {"pitch": 36, "start": 0, "duration": 0.125, "velocity": 110, "mute": false}
  ]
}
```

- `length_beats` is positive. Eight quarter-note beats are two bars in 4/4.
- `pitch` is an integer from 0 through 127. `velocity` is a number from 0 through 127. `mute` is a JSON boolean.
- `start` is an offset in beats from clip beat zero. `duration` is a positive length in beats. For creation, each note must start at or after zero and end at or before `length_beats`. An existing clip can contain notes outside those bounds. Adjust those notes before using its payload to create a clip.
- An empty notes array creates an empty MIDI clip. Dense note payloads must fit one UDP datagram.
- The payload covers clip length, pitch, start, duration, velocity and mute. Clip names, markers, note probability and other Live properties are outside this format.

## Scratch-Set workflow for Codex

Open a scratch Set in Session View. Name a MIDI track `Drums`, put a known drum clip in scene 1 and make sure another scene exists with an empty slot on that track. In a fresh Codex chat opened in this repository, use a prompt like this:

> Use the LiveControl CLI to inspect my scratch Set and read the MIDI clip on Drums in scene 1. Create an eight-beat variation in the next empty slot on that track. Show a dry run, then apply and verify it. Report the destination scene and what changed in the notes.

Open the new clip in Live’s MIDI editor and compare its length and notes against the returned `clip`. Repeat the create against that scene to confirm the CLI rejects the occupied slot. See the [archived v0.1.0 plan](docs/archive/v0.1.0-plan.md) for the original verification results and the [capability roadmap](docs/capabilities.md) for upcoming work.

## Run the automated checks

The tests use isolated loopback ports and can run while Live is open. From the repository root:

```powershell
$env:PYTHONPATH = (Resolve-Path .\livecontrol\src).Path
.\livecontrol\.venv\Scripts\python.exe -m unittest discover -s .\livecontrol\tests -v
```

See the [verification guide](docs/verification.md), [contributor instructions](AGENTS.md), and [Codex session skill](.agents/skills/livecontrol-session/SKILL.md).
