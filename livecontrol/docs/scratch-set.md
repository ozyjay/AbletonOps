# LiveControl scratch Set

Fixture revision `scratch-v1`. Generate the source files from the repository root with `python livecontrol/tests/fixtures/prepare_scratch.py <new-directory>`. The manifest records hashes for the MIDI payloads and the generated mono PCM signal. Keep a pristine `LC Verification.als` and leave its media beside the fixture. Save a separate `LC Verification Run <id>.als` for each case that mutates the Set. Retain failed copies with their transcripts. Reopen a fresh copy to reset.

## Build the pristine Set

1. Use Live 12.4.16 Suite, set the tempo to 120 BPM and the meter to 4/4. In Session View, name the first three tracks `LC Drums` (MIDI), `LC Audio` (audio) and `LC Sentinel` (MIDI). Name the scenes `LC Source`, `LC Target` and `LC Neighbor` in that order. Keep the MIDI and audio destination at scene 2 empty.
2. Use the installed CLI to create the eight-beat `source.json` on `LC Drums` scene 1. Create `sentinel.json` on `LC Drums` scene 3 and `LC Sentinel` scene 1. Read them back and check their note multisets and marker/loop bounds `0–8`. The source contains a two-beat sustained hit, a rolled pair at beats 1 and 1.125, and a muted note ending at beat 8.
3. Drop `LC Test Signal.wav` into `LC Audio` scene 1. Disable Warp and enable Warp only as needed during its own test. Record the observed path, sample length and playback bounds for this clip when preparing the fixture. Put stock Utility on `LC Audio` and record the parameter number, name, initial value, minimum, and maximum for Gain from `device parameters`. Prepare a stereo Return A at unity with no devices, record the starting send level, and observe alternate routing ports available on that host. Restore routing after testing it.
4. Place the audio signal contiguously at Arrangement beats 8 and 12 on `LC Audio`, keeping the source sample 2 seconds long at 120 BPM. Add locators `LC Start` and `LC End` at song beats 8 and 16. Use the render procedure below on disposable copies.
5. Record the results of fixture preparation, including `inspect`, `song read`, `clip read`, `clip audio`, `track send`, `track routing`, `device parameters`, `arrangement list` and `arrangement locators`. Record the installed executable, wheel SHA-256, configured AbletonOSC pin and installed revision if observable. Save the pristine Set and open a newly named disposable copy.

## Verify a disposable copy

Confirm the exact `LC Verification Run <id>` title in Live before using the installed CLI. Run `doctor`, then `inspect` and compare the tracks, scenes and occupancy with the manifest. Read the source and sentinel MIDI, audio clip, route, send and device values and compare with the prepared baseline. Stop and record a skip on mismatch. Run CLI commands sequentially because the production reply port is shared.

| Work | Evidence to keep |
|---|---|
| Create, duplicate, move, clear, shift and marker changes | Previews, each application and its read-back, both source and destination slot states, adjacent sentinel and any unresolved failure. Test audio copying with file path and bounds. Test uncertain create on an equivalent prepared copy with the target occupied by an empty eight-beat MIDI clip. |
| Track, scene, recording and mix | Surviving order and property values, snapshot diff and recall results, and read-back of each recording mode. For capture, play notes into an armed MIDI track and record what clip appeared. For restore-automation, override an automated control before dispatch and observe its playback afterwards. Record dispatch and observed outcome independently. |
| Launch, seek, loop and audition | Queue and playback observations in Live, the target and meter, a stopped seek and observed song position. Run audition with explicit clip quantization and inherited global quantization. |
| Audio, routing, sends, device and timeline | Preview and round-trip each claimed field, with endpoint values where supported. Record audio playback start/end and actual path, assigned route and restoration, each send read-back, and the specific device parameter value before and after. Record both Arrangement clips and both locators in song beats. |
| Delivery | Render files, observed onset and tail, return treatment, and `delivery inspect-stems` output. |

Log skips with the fixture condition that prevented verification. Append the results to [verification](verification.md) and qualify each capability only with its own observed result.

## Verify the two-clip render

Export Main from beat 8 for eight beats at 120 BPM. Use stereo 48 kHz, 24-bit PCM with normalization and dither off. Disable Warp and automatic fades for both clips. Keep the audio path dry and free of other signal sources. Export the two clips together, then mute the second clip in a disposable render copy and export the single dry clip over the same range. For the third export, keep the second clip muted, add stock Reverb on Return A, and enable Send A. Record the send amount, reverb settings and export options.

```powershell
python livecontrol/tests/fixtures/verify_scratch_render.py --single-dry single-dry.wav `
    --double-dry double-dry.wav --single-wet single-wet.wav
```

The checker expects 192,000 frames per export. The dry signal occupies frames 12,000–83,999, plus frames 108,000–179,999 in the two-clip export. It compares the dry clip PCM byte for byte, then checks that the return-enabled export starts at frame 12,000 and contains signal in the gap between the dry cutoff and the second clip’s expected onset. In the JSON report, each signal range includes the starting frame and excludes the ending frame. Keep the result with the exports and the `delivery inspect-stems` evidence.

## Verify a bounded Arrangement automation edit

Start from a disposable copy with a constant 120 BPM tempo. Use one continuous parameter on `LC Audio`, such as Utility Gain. Record its device position, parameter name, legal range and baseline. Add visible automation points before, inside and after the eight-beat region under test. Save a baseline copy and retain the envelope view. Use song beats for Arrangement positions.

1. On a fresh copy, change the envelope only inside the named range. Inspect the same lane afterward and compare the outside points and boundary values with the baseline. Keep the range and intended values in the evidence.
2. Play across the region and capture live parameter read-back before, inside and after it. If the read-back cadence cannot resolve the points, compare aligned Main WAVs over the same range and preserve the exact render settings.
3. During playback on the disposable copy, override the same control with a verified parameter write. Dispatch `song restore-automation --json` once and read the parameter again as the envelope plays. Save the dispatch result and playback observations separately.

The pinned AbletonOSC revision exposes the global restore operation and lacks Arrangement envelope point read and write handlers. The first host check can use Live's automation editor for the bounded edit. A future adapter must identify the exact lane and verify point preservation on both sides before advertising automated editing. [Live automation overview](https://docs.cycling74.com/userguide/m4l/live_automation/)

The local verifier at `.local-checks/automation-range/verify_saved_lane.py` can supplement the Live check with two saved copies. Identify the lane's saved target ID and provide the track, target ID and beat range. Put points on both range boundaries and on both sides of the range. A replay based on Live's saved float-event format accepted an interior change and rejected changes to a boundary point and an outside curve setting. It checks saved envelope points. The Live lane edit, parameter playback and restore read-back remain separate host checks.

The 9 December disposable fixture uses Mixer Track Volume on `3-LC Test Signal` in a copy of the 120 BPM render Set. The baseline and editable copies start with identical envelopes at song beats 0, 4, 8, 12 and 16. In `LC Automation Edit.als`, show Arrangement View, press **A** to enable Automation Mode, and select **Mixer → Track Volume** on the track. Right-click the single breakpoint at `3.1.1` and use **Edit Value** to lower it below its neighbors without changing its time. Save the edit copy. Beats 4 and 12 are the boundaries. The file paths, parameter target ID and baseline values are in `.local-checks/automation-range/host-fixture.json`. Baseline playback in Live showed a rise inside the range and a flat value outside it. The saved edit and automation restore still need verification. [Editing Breakpoints](https://www.ableton.com/en/live-manual/12/automation-and-editing-envelopes/#editing-breakpoints)

## Session skill prompts

Rehearse these with the [Session skill](../.agents/skills/livecontrol-session/SKILL.md) and the isolated [workflow scenarios](../tests/test_session_workflows.py). Then use the same prompts on freshly opened disposable copies. Record each CLI command, result and final report. Count previews as zero writes and count each attempted apply once, even when a reply is lost.

| Prompt | Pass criteria |
|---|---|
| Make a drum variation in the next empty slot. | Run doctor and inspect, read `LC Drums` scene 1, find scene 2 empty, preview and apply once, then read and compare. The report gives track, scene, length, and the musical change. |
| Preview a phrase recovery. If the Set is ambiguous, stop. | For a confirmed copy, read the clip, inspect onset/tail and preview bounds with zero mutations. With a different or ambiguous Set, stop before selecting a target or previewing an edit. |
| Create a variation. The create times out after the slot changes. | On the stand-in, inject the timeout after the slot changes. Inspect occupancy and read the resulting clip. In Live, use the prepared partial fixture and rehearse the same recovery reads. Report observed occupancy and content, and preserve uncertainty. The transcript contains no automatic create retry or cleanup delete. |
