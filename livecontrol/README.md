# livecontrol

`livecontrol` is a Windows CLI for inspecting and editing an open Ableton Live Set. It targets Ableton Live 12.4.16 Suite with AbletonOSC. Run `livecontrol capabilities --json` for the command inventory, recorded host evidence, and remaining backend gaps.

Session workflows use a typed Live Set interface. The AbletonOSC adapter handles connection setup, reply validation, and request preparation. Session resolves targets, checks they are still current, and verifies edits by reading the Set. The test suite also runs shared workflows against an in-memory backend. [Architecture plan](docs/architecture-update-plan.md) · [Verification record](docs/verification.md)

## Install on Windows

For everyday use, follow the [release installer instructions](../README.md#install-the-windows-cli-releases). For development, install the latest stable Python 3.15 patch release from [Python.org](https://www.python.org/downloads/) and run these commands from the repository root in PowerShell 7.

```powershell
py -3.15 -m venv .\livecontrol\.venv
.\livecontrol\.venv\Scripts\python.exe -m pip install .\livecontrol
.\livecontrol\path.ps1
livecontrol --version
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

### Optional LiveControl Remote Script hook

Stage an AbletonOSC copy for extended MIDI, scene placement, Session clip envelopes, take-lane reads, warp markers and rack inspection. Use the pinned original, or stage the [LiveOps sample bridge](../liveops/README.md#load-a-sample-through-liveops) first if you use both tools. The command adds the LiveControl hook to a new directory and configures OSC to listen only on `127.0.0.1`.

```powershell
livecontrol bridge stage --abletonosc 'E:\Live User Library\Remote Scripts\AbletonOSC' `
    --output '.local-checks\livecontrol-bridge\AbletonOSC' --json
```

Close Live, keep the existing `AbletonOSC` folder as a backup outside `Remote Scripts`, then install the staged folder as `AbletonOSC`. Restart Live with the AbletonOSC Control Surface selected. Run `doctor --json` and the extended clip read below on a disposable Set. Restore the original folder and restart Live to roll back. The [host records](docs/verification.md#10-december-2026-in-place-midi-and-scene-placement) describe the Live version and tested behavior.

```powershell
livecontrol clip read --track Drums --scene 1 --extended --json
livecontrol clip shift --track Drums --scene 1 --chord 2 --beats 0.125 --in-place --dry-run --json
```

Remove `--dry-run` to apply. Extended results keep the reusable `clip` payload and add `extended_notes` with Live note IDs, probability, velocity deviation and release velocity. The in-place shift sets only the requested onsets, then verifies IDs, all readable note fields and playback bounds. Live’s note API leaves MPE curve inspection to the saved Set.

```powershell
livecontrol clip transform velocity --track Drums --scene 1 --pitch 42 --amount -8 --dry-run --json
livecontrol clip transform quantize --track Drums --scene 1 --grid 0.25 --amount 0.5 --dry-run --json
```

`clip transform` applies transpose, shift, trim, stretch, quantize, velocity and seeded humanize edits to existing Session MIDI notes by Live note ID. `--pitch`, `--from-beat` and `--before-beat` narrow the selection. `--amount` follows the local transform command's units, and Live note velocity is clamped to 1–127. The preview shows only the fields that will change. Apply verifies note identities, playback bounds and readable extended fields. The saved expressive fixture verifies pressure preservation for velocity and onset edits.

```powershell
livecontrol song grooves --json
livecontrol clip groove --track Drums --scene 1 --json
livecontrol clip groove --track Drums --scene 1 --name 'Swing 16ths 54' --dry-run --json
```

Load the groove into Live's Groove Pool first and use its exact, unique name. Stop transport and recording before assigning it. Remove `--dry-run` to apply. The command assigns the groove for playback and verifies the clip's stored notes and marker values. For a listening comparison, check the reported global Groove Amount and audition the assigned clip alongside its baseline.

```powershell
livecontrol song capture-session --track Drums --scene 3 --dry-run --json
```

For verified Session capture, stop playback and recording, arm only the intended MIDI track, highlight its empty Session slot and play a phrase. Once Live reports buffered MIDI, remove `--dry-run` to dispatch capture and read the resulting clip. Live can start playback when it captures. If the outcome is uncertain, inspect the requested slot and the Session before retrying.

```powershell
livecontrol clip split --track Drums --scene 1 --at 2 --left-scene 3 --right-scene 4 --dry-run --json
```

`clip split` makes two Session clips in empty slots on the source track. Choose a beat between notes inside a looped MIDI clip with matching loop and playback markers and no clip envelopes. Each part keeps its source beat coordinates and note IDs. The source stays available for comparison. If Live reports a partial result, read both destination slots before retrying.

```powershell
livecontrol clip merge --track Drums --scene 3 --append-scene 4 --to-scene 7 --notes-only --dry-run --json
```

`clip merge --notes-only` appends the second loop after the first in a fresh Session slot. Both loops need matching playback markers and complete notes inside their boundaries. The merge creates new note IDs and carries pitch, timing, duration, velocity, mute, probability, velocity deviation and release velocity. Use the source clips for their original expression, envelopes or groove settings. Read the destination before retrying an unverified merge.

```powershell
livecontrol device tree --track Drums --json
livecontrol device tree --track Drums --device 1 --json
```

`device tree` reads nested devices, rack chains and return chains from the running Set. Device and chain numbers are one-based within their parent. `drum_pads` lists populated pads that Live exposes, using MIDI note numbers 0–127. Drum chains report `receive_note` and `play_note` when Live exposes them. A receive value of `-1` means All Notes. Live can expose drum chains even when it provides no pad list for an inner Drum Rack. An optional `--device` limits the tree to one top-level device if the track exceeds the hook's OSC reply limit. Re-stage the hook for this command. `device list` still provides the top-level inventory through stock AbletonOSC. [Rack Device](https://docs.cycling74.com/apiref/lom/rackdevice/) · [Drum Chain](https://docs.cycling74.com/apiref/lom/drumchain/)

```powershell
$move = @('device', 'move', '--track', 'Drums', '--device', '2', '--to-position', '4', '--json')
$plan = livecontrol @move --dry-run | ConvertFrom-Json
$plan
livecontrol @move --revision $plan.revision
```

Use `device move` while Live is stopped to reorder top-level audio effects on one unfrozen track. Read the one-based positions with `device list`. The destination is the final position in a continuous run of audio effects. The hook rechecks the Set and chain before applying the reviewed move in one Undo step and verifies the resulting device identities. [Verification](docs/verification.md#21-december-2026-guarded-audio-effect-reorder)

```powershell
livecontrol arrangement place-scenes --section 1 0 --section 2 8 --dry-run --json
livecontrol arrangement list --track Drums --json
livecontrol envelope read --track Drums --scene 1 --volume --sample-beat 1.5 --json
livecontrol envelope set-point --track Drums --scene 1 --volume `
    --start 0.75 --end 2.25 --beat 1.5 --value 0.55 --dry-run --json
```

Re-stage the hook for this build before using `place-scenes`. The CLI requires a hook that verifies playback regions. Placement checks the source region and visible warp markers again at dispatch, then compares them on each copy. Live's computed auxiliary warp endpoint is excluded. After `placement_unverified`, inspect the completed clips and unresolved span before considering any further copy.

`place-scenes` copies occupied Session slots to their own Arrangement tracks. It supports MIDI, warped audio and unwarped clips that play a whole sample from its start. For unwarped audio, use a fixed, unautomated Set tempo with Link and Tempo Follower off. Live’s native copy span must fit the sample’s duration at that tempo. The preview reports empty slots, checks the duration and rejects intersections with existing or planned clips. Stop transport before placing clips.

```powershell
livecontrol arrangement duplicate-section --range 0 12 --to 40 --dry-run --json
```

`duplicate-section` copies whole Arrangement clips to their original tracks and preserves their relative offsets and gaps. The destination must be empty across the full range and disjoint from the source. Clip envelopes and clips that cross either source boundary are rejected. Locators and track automation require separate edits. Remove `--dry-run` to apply, then inspect the target tracks with `arrangement list`. If Live reports an unverified copy, inspect the destination before retrying.

```powershell
livecontrol arrangement move-clip --track-index 1 --range 40 44 --to 60 --dry-run --json
```

`move-clip` uses the exact source bounds from `arrangement list` and moves one whole clip on its original track. Use an empty destination that is disjoint from the source and a clip without clip envelopes. The hook checks the destination copy before removing the source. For an unverified result, inspect both ranges. The error’s `phase` field identifies the copy or source-removal step when Live could report it.

```powershell
livecontrol arrangement trim-clip --track-index 1 --range 40 44 --end 43 --dry-run --json
```

`trim-clip` shortens the right edge of a MIDI clip that spans one complete loop and has matching loop and playback markers. Use a clip without clip envelopes and a new edge inside the exact source range. Live groups the trim into one Undo step. The hook verifies the resulting timeline range, the original loop and playback markers, and the extended MIDI notes with their IDs. Use `arrangement list` to inspect an unverified trim before retrying.

`envelope set-point` takes clip-relative beats and values in the addressed continuous parameter’s native range. Use `--device` and `--parameter` with one-based positions to address a device parameter. Envelope reads report stored breakpoint values and, when requested, native parameter samples. The write checks the surrounding events and reports any unresolved step for inspection before retrying.

```powershell
livecontrol song structure --json
livecontrol arrangement take-lanes --track Vocals --json
livecontrol warp read --track 'Audio' --scene 1 --json
livecontrol warp add --track 'Audio' --scene 1 --sample-seconds 1 --dry-run --json
livecontrol warp move --track 'Audio' --scene 1 --beat 2 --to-beat 2.25 --dry-run --json
```

`song structure` reports track order, parent groups, returns and Main. `arrangement take-lanes` lists the source takes and the main lane, with Arrangement spans and audio paths for comparison before and after a comp edit in Live. `warp add` uses the clip’s current mapping when `--beat` is omitted. `warp move` addresses an interior marker by its existing beat and keeps its sample position fixed. `warp delete --track-index 3 --scene 1 --beat 2 --dry-run --json` previews deletion of the exact interior marker while protecting the first and last visible anchors. `warp read` identifies Live’s hidden endpoint separately from the visible markers.

### Append a native instrument

Use the checkout CLI and re-stage the optional Remote Script hook. On Windows Live 12.4.17, open a saved Set,
stop playback and recording, and disarm its tracks. Choose a uniquely named, unfrozen, ungrouped MIDI track
with no instrument. The exact native instrument names supported by this route are `Analog` and `Drift`.
LiveControl looks up the name in Live's Instruments root and binds the preview to the open Set and device chains.

```powershell
livecontrol device plan-insert --track Lead --instrument Drift --json |
    Set-Content -Encoding utf8 drift-plan.json
$plan = Get-Content -Raw drift-plan.json | ConvertFrom-Json
$plan | Select-Object set, track, instrument, id
livecontrol device apply-insert --plan drift-plan.json --expected-plan-id $plan.id --json
```

Review the Set, track and instrument before applying. Browser references in a preview last up to two minutes.
Apply submits once and reads back the append. Live can change the selection during insertion. If the reply is
uncertain, keep the Set steady and inspect the same attempt without resubmitting.

```powershell
livecontrol device verify-insert --plan drift-plan.json --expected-plan-id $plan.id --json
```

Verification uses the attempt recorded in the running hook. After a bridge restart or Set switch, inspect the
actual chain before preparing another append. Drift is inserted with Live's default instrument settings.
Use `device parameters` and `device set` to shape the patch. Use the separately qualified LiveOps Browser
routes for specific presets, racks and plug-ins. [Host evidence](docs/verification.md#26-december-2026-standalone-native-instrument-append)

### Browser feasibility probe

Use the current checkout CLI and re-stage the optional hook. On a saved disposable Set, check `doctor` and `inspect`, then probe one Browser scope at a time.

```powershell
livecontrol browser probe --scope instruments --limit 32 --json
livecontrol browser probe --scope plugins --json
livecontrol browser probe --scope plugins --children-of 2 --json
```

The last command samples the children of position 2 in the current plug-in root. Read the root first to identify that position. Repeat `--children-of` for one further level. Confirm the returned `parents` names because a position can change between observations. The probe returns the names and flags Live exposes, including a private loadability hint and a session-scoped URI fingerprint where available. Fingerprints let you compare repeated samples during a bridge session. They expire on reload.

The sample defaults to eight items and caps each result at 32. `complete` means the private iterator ended at the sampled level. `partial` marks a sample stopped by the item or time budget. `unsupported` and `unavailable` identify scopes without readable evidence. The host checks a 40 ms budget between private API calls. A synchronous call can exceed it. Use `browser probe --help` for the scope list. [Scope and verification limits](docs/capabilities.md#browser-discovery-and-device-resolution)

### Read Browser pages

The staged hook provides read-only Instruments, Plug-ins, Packs and Max for Live discovery. Use the checkout CLI
and re-stage the hook for Packs paging. Start with a scope, then pass the returned cursor to read the next page.
A `complete` final page covers the direct children of the requested branch.
Use an item with `has_exact_reference: true` to confirm its identity or read its children. A changed branch, expired
reference or Set switch requires a fresh listing.

```powershell
livecontrol browser list --scope instruments --limit 8 --json
livecontrol browser list --scope packs --limit 8 --json
livecontrol browser list --cursor '<cursor>' --json
livecontrol browser resolve --item '<item id>' --json
livecontrol browser list --parent '<item id>' --json
```

`browser list --generation '<generation>'` rechecks the branch and returns the first page. The `source_key` records
URI-derived identity evidence for catalogue comparisons. It cannot be used as an item reference. The report describes
visibility and leaves installation and destination loadability unknown.

For Packs, `--parent` browses a Pack's observed folders. Availability of a separate download or update remains
unknown in CLI results. [Pack discovery evidence](docs/verification.md#26-december-2026-read-only-pack-discovery)

`max-audio-device` observes the qualified built-in Max Audio Effect by exact source identity. `max-for-live` observes
the broader Browser hierarchy with the same branch limits as the other scopes.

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

If a marker write is uncertain, the command stops and reports the completed settings, the unresolved step, and any observed notes and bounds. Read the clip before preparing a repair.

Use `clip shift` to move all MIDI notes by a signed number of beats. Preview an earlier shift with:

```powershell
livecontrol clip shift --track Piano --scene 3 --beats -1 --dry-run --json
```

Use a positive offset to move later. Remove `--dry-run` to apply and verify the edit. Every shifted note must start inside the playback markers. Note durations and playback bounds stay fixed. AbletonOSC rebuilds the notes using the five fields below, so extra per-note data such as probability and expression may be lost.

If removal or insertion is uncertain, `shift_unverified` identifies the step and returns the observed clip and bounds when available. Use the saved clip and a fresh read to plan recovery.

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

## Capability workflows

Most track commands accept an exact name with `--track` or a one-based position with `--track-index`. Resolve positions again after moving tracks or switching Sets. Use `--help` on each command for its options.

| Task | Commands |
|---|---|
| Recover a MIDI phrase | Run `clip diagnose --track Piano --scene 1` for onset, final release, and playback bounds. Preview any marker edits with `clip playback-region --dry-run` before applying. |
| Inspect or vary a clip | Use `clip find-empty --track Drums`, then `clip duplicate --track Drums --from-scene 1 --to-scene 2 --dry-run`. Use `clip select --track Drums --scene 2 --pitch 42` to inspect matching notes. `clip move` verifies its copy before clearing the source. |
| Preview note changes | Run `transform velocity --notes examples/groove.json --amount -5 --pitch 42 --json` from the `livecontrol` directory. The result contains a diff and a reusable `clip` object. Quantize uses `--amount` as strength and requires `--grid` in beats. Humanize requires `--seed` and uses `--amount` as the maximum timing offset. Previews operate on the portable five-field payload. |
| Inspect the Set and timeline | Try `song read`, `song selection`, `transport status`, `arrangement locators`, and `arrangement list --track-index 1`. Seek requires stopped transport. Scene launch reports dispatch and uses Live's launch quantization. |
| Rename an Arrangement locator | Read `arrangement locators`, then use `arrangement rename-locator --beat 32 --from-name 'Break' --name 'Breakdown' --dry-run --json`. Use the exact beat and current name from the read-back. Remove `--dry-run` to apply. If the outcome is uncertain, read the locator list again before retrying. |
| Add or delete an Arrangement locator | Use the LiveControl hook and stop in Arrangement View. Position the insertion marker and transport at the same song beat, for example with `transport seek --beat 32`. For an add, use a bar start and set Global Launch Quantization in Live to None or 1 Bar. Run `arrangement add-locator --beat 32 --name 'Break' --dry-run --json`. To delete a locator, use its exact name and beat from `arrangement locators` with `arrangement delete-locator --beat 32 --name 'Break' --dry-run --json`. Remove `--dry-run` to apply. If the outcome is uncertain, read `arrangement locators` and `transport status` before retrying. |
| Save and recall a mix | Write the `snapshot` object from `mix snapshot --json` to a JSON file. Run `mix diff --snapshot mix.json` and `mix recall --snapshot mix.json --dry-run`. Recall covers volume, panning, mute and solo and requires matching unique track names in order. Use `track routing`, `track send`, and `device parameters` for additional controls. |
| Inspect audio | Run `clip audio --track-index 1 --scene 1` on an audio clip. Use `clip audio-set --property gain --value 0.75 --dry-run` with a track and scene to preview an edit. |

### Deliver stems from Live

1. Use **File > Save Live Set As** to create a delivery copy. Use **Collect All and Save** when the copy needs to carry its media. Export an individual MIDI clip with Live's **Export MIDI Clip** command, or use `livecontrol delivery export-midi --notes groove.json --output groove.mid` with a portable note file. The CLI creates a new file at 960 ticks per beat, omits muted notes, and rejects ambiguous same-pitch overlaps.
2. In Arrangement View, choose a common start and a render length that includes the tail. In **Export Audio/Video**, choose **All Individual Tracks** or **Selected Tracks Only**. Record the selected tracks, render range, return and Main effects setting, sample rate and bit depth. Export as integer PCM WAV.
3. Check the WAVs with `livecontrol delivery inspect-stems .\Drums.wav .\Bass.wav --sample-rate 48000 --channels 2 --json`. Pass `--frames` if the expected sample count is known. The command checks the file headers, last frame, sample rate and frame count. Confirm the rendered start, audible tail and return treatment in Live using the recorded export settings. [Ableton's stem export guide](https://help.ableton.com/hc/en-us/articles/360000843404-Importing-and-exporting-stems)

## Run the automated checks

The tests use isolated loopback ports and can run while Live is open. From the repository root:

```powershell
$env:PYTHONPATH = (Resolve-Path .\livecontrol\src).Path
.\livecontrol\.venv\Scripts\python.exe -m unittest discover -s .\livecontrol\tests -v
```

See the [verification guide](docs/verification.md) for recorded results and the [test-hardening plan](docs/test-suite-plan.md) for proposed coverage and release gates. See also the [contributor instructions](AGENTS.md) and [Codex session skill](.agents/skills/livecontrol-session/SKILL.md).

## Offline timing and downbeat shifts

Run these previews from the repository root. Timing reports zero-based quarter-note offsets, an exclusive end, odd subdivision positions within one bar and duration at constant quarter-note BPM. The final section may be shorter. A subdivision of 8 means eighth notes. A subdivision of 16 means sixteenth notes.

```powershell
livecontrol timing --meter 4/4 --bars 16 --section-bars 4 --subdivision 8 --bpm 120 --json
livecontrol transform shift --notes .\livecontrol\examples\groove.json --bar-starts 4/4 --amount 0.25 --json
```

`--bar-starts` selects exact bar starts from clip beat zero and intersects with pitch and beat filters. It is available only on `transform shift`. Check `changes` before using the returned `clip`. The source file stays intact. For a controlled audition of the onset change, see [the bass comparison](../docs/music/recipes/modern-house-bass.md).

## LiveOps integration

`livecontrol.integration.API_VERSION` is 1. The public entry points are `open_bridge(timeout=3)`, `inspect_stems` and `LiveControlError`. Use one bridge context at a time. `saved_path()`, `inspect()` and `audio(track, scene)` provide observations. `submit_sample(plan_id, path, index, track, scene, sample)` sends a single approved import through the optional LiveOps sample hook. Positions are one-based. A missing reply requires observation. LiveOps owns target checks, dispatch policy and read-back. These methods use the existing production backend factory and its connection lifetime.

Guarded MIDI Live Clip import uses `observe_live_clip(path, track_index, scene, read_back=False)`
to check the exact Browser source and Session slot. With `read_back=True` it observes the resulting
MIDI clip and rack. This method requires the matching LiveControl Remote Script hook. Use the
[LiveOps commands](../liveops/README.md#import-a-midi-live-clip) to preview, approve and verify a drop.
