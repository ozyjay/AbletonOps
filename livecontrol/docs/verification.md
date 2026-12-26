# Verifying livecontrol

The [test-hardening plan](test-suite-plan.md) defines the failure and release gates. The [command matrix](../tests/command-matrix.tsv) maps each parser leaf and transform to its success and failure cases. Use the [scratch Set recipe](scratch-set.md) for verification in Live.

Run these commands from the AbletonOps root in PowerShell. The suite allocates its own loopback ports, so Live can stay open.

```powershell
$env:PYTHONPATH = (Resolve-Path .\livecontrol\src).Path
.\livecontrol\.venv\Scripts\python.exe -m unittest discover -s .\livecontrol\tests -v
```

## Measure checkout and installed coverage

For everyday checkout tests and installed wheel verification, use the [local PowerShell runner](../../README.md#local-development-checks). The commands below produce separate LiveControl checkout and installed coverage reports.

Use the latest stable Python 3.15 patch release for development, packaging and verification. The [Windows CI workflow](../../.github/workflows/livecontrol-tests.yml) checks for the latest 3.15 patch, builds one wheel and runs checkout and installed tests separately. The following PowerShell commands reproduce both jobs in dedicated virtual environments. Use fresh output directories for each run.

```powershell
py -3.15 -m pip wheel --no-deps .\livecontrol --wheel-dir .\dist
Get-FileHash .\dist\*.whl -Algorithm SHA256
py -3.15 -m venv .\.checkout-tests
py -3.15 -m venv .\.installed-tests
.\.checkout-tests\Scripts\python.exe -m pip install 'coverage==7.18.0'
.\.installed-tests\Scripts\python.exe -m pip install 'coverage==7.18.0' (Get-ChildItem .\dist\abletonops_livecontrol*.whl).FullName
.\.checkout-tests\Scripts\python.exe .\livecontrol\tests\run_suite.py checkout .\evidence-checkout
.\.installed-tests\Scripts\python.exe .\livecontrol\tests\run_suite.py installed .\evidence-installed
```

The runner identifies the executable and imported package, clears checkout `PYTHONPATH` for installed mode, combines per-process branch data, and checks every CLI child contributed a data file. It also checks that the child-only `capabilities` dispatch line was measured. Each report directory contains the test log, per-command results, child counts, and statement, branch and missing-line reports. CI keeps the reports in `livecontrol-3.15-checkout` and `livecontrol-3.15-installed` and publishes the wheel and SHA-256 as `livecontrol-wheel`.

Before release, verify the installed CLI against a disposable Set using the scratch recipe. Record the fixture revision, actual values, render files, skips, failures and cleanup with the Windows, Python, Live and AbletonOSC versions, package revision, wheel hash and isolated test totals. Link the evidence to each capability claim.

## Release automation

[Release Please](https://github.com/googleapis/release-please-action) tracks the `livecontrol` package from `livecontrol-v0.1.0`. Use Conventional Commit titles for LiveControl changes, such as `fix(livecontrol): correct note bounds` for a patch or `feat(livecontrol): add a command` for a minor release. The release PR updates the manifest, `livecontrol/CHANGELOG.md`, and the marked `__version__` in `src/livecontrol/__init__.py`. Setuptools reads that same version for wheel metadata.

For a GitHub release, manually run the [release workflow](../../.github/workflows/livecontrol-release.yml) on `main` to prepare the release PR. After merging the PR, run it again to create a tag and draft release. It builds and tests the tagged checkout with the Windows jobs. The installed check compares the CLI version, wheel metadata and tag. After both jobs pass, the workflow attaches the tested wheel and SHA-256 to the draft. Verify the draft wheel against the disposable Set, record the evidence, and publish the draft when qualification is complete.

If verification or upload fails, rerun **AbletonOps release** from `main` with the existing draft tag in `release_tag`. That run verifies the tagged source again and refreshes the draft assets. GitHub must allow Actions to create pull requests for Release Please to open its PR. If GitHub marks the checks as awaiting approval on a bot-created PR, approve the workflow run from the PR. [GitHub Actions workflow triggers](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow)

## 6 December 2026 Arrangement locator rename

The pinned AbletonOSC source exposes a name setter for Arrangement locators. `arrangement rename-locator` previews an exact beat and current name, rechecks the locator list before dispatch, and verifies the resulting list. Checkout and installed coverage runs passed 90 tests each. The isolated CLI test covered a changed locator list before dispatch and a lost observation after dispatch, followed by a fresh read with one write recorded.

On Live 12.4.16 Suite for Windows, a disposable restore had two locators added through Live's Set button. The installed CLI previewed and renamed `1` to `LC Start` at song beat 8 while `2` stayed at beat 16. It then previewed and renamed `2` to `LC End` at beat 16. The independent read and saved Set both showed the expected names and beats. The other Set in the test Project still had no locators. At the first addition, Live placed the locator at the selection start at beat 8 while the stopped transport displayed beat 12. The wheel, coverage and host evidence are under `.local-checks/locator-rename`.

## 6 December 2026 device parameters and recording controls

In the disposable stock Vocal Recording template instance, the installed CLI located `Complete Vocal Strip` at device 1 on the first track. The Air macro changed from 33.866668701171875 to 40 and back. The quantized Device On parameter changed from 1 to 0 and back. Preview, setter verification and independent reads agreed, and the final 18-parameter inventory matched the baseline. Automation and an audible parameter comparison remain open.

On the same stopped, unarmed fixture, `song recording` previewed, enabled, read back and restored `arrangement_overdub`, `record_mode` and `session_record`. The final recording mode values and Session inventory matched the starting state. This exercised switch behavior, and a recorded take still needs its own fixture and verification.

The `device-*.json` and `recording-*.json` transcripts are under `.local-checks/load-target-d66b7b06`.

## 6 December 2026 internal audio take

In the disposable `LC Internal Take` Set, LiveControl routed `3-LC Test Signal` to `4-Audio` at the Post Mixer tap and armed the receiver. The first attempt set record mode while stopped. Live did not confirm the subsequent play command, and an independent Arrangement read showed an empty receiver. Starting playback at beat 4 and enabling record mode during playback produced one `Audio` take on track 4 at song beat 4.836, lasting about 13.328 beats. The two source clips still read back at beats 8 and 12. Transport, record mode, arm, input routing and the initial playhead position were restored.

The user saved the Set. The saved Arrangement clip and take lane both reference the same newly recorded WAV under `Samples/Recorded`. After Live closed, the WAV read as stereo 44.1 kHz, 24-bit PCM with 293,888 frames. The two test pulses began about 1.83 and 3.83 seconds into the take, exactly two seconds apart at the analysis resolution and aligned with the original clip placement at 120 BPM. Evidence and the WAV SHA-256 are under `.local-checks/recorded-take`.

## 6 December 2026 audio playback and dry render

The user imported the generated `LC Test Signal.wav` into the disposable Set at 133 BPM. Live named the track `3-LC Test Signal`. The installed CLI launched scene 1, observed playback, and read five track-meter values from 0.71909 to 0.83025. Stop and seek restored the prior transport state. The initial `clip audio` read failed because Live reported fine pitch as a float and LiveControl expected an integer. The corrected validator accepts numeric cents within the existing −50 to +50 range. The host round trip verified `0.0 → 12.5 → 0.0` cents, and the rebuilt executable read all audio fields after reopening a saved copy. Checkout and installed suites passed 89 LiveControl tests and 20 LiveOps tests each. The updated wheel and suite reports are under `.local-checks/20261206-172503-0cfb5ec7`.

The Live UI showed the source as 48 kHz, 16-bit mono. Warp and the clip fade were disabled before copying the clip into Arrangement. `arrangement list` confirmed the placement at song beat 8 for four beats. Live rendered Main from bar 3 for one bar as stereo 48 kHz, 24-bit PCM with normalization and dither off. `delivery inspect-stems` verified 86,617 frames in each render. Independent PCM inspection found exact dry nonzero bounds at frames 12,000–83,999, matching the source. With Send A at 0.6, the same Main export included the reverb return and stayed nonzero in all 2,617 frames after the dry cutoff. The `Include Return and Main Effects` control displayed Off for the Main target in both renders. The return tail reached the render boundary. Send A was restored to 0. The two-clip, eight-beat fixture remains pending. Renders and transcripts are under `.local-checks/20261206-171524-c729d69c`.

The scratch render checker was exercised with test files built by padding and repeating the earlier captures. It accepted the aligned files, rejected a one-frame displacement of the second clip, and rejected a return-enabled input with no tail. The files and reports are under `.local-checks/scratch-render-checker`. The full 120 BPM Live exports remain pending. [Two-clip render procedure](scratch-set.md#verify-the-two-clip-render)

The disposable `LC Two Clip Render` Set is prepared at 120 BPM in 4/4, with four-beat clips at song beats 8 and 12 and locators at beats 8 and 16. The saved clips show Warp off and zero-length fades. Live displayed a four-second time selection from bars 3 to 5. The Main export dialog showed start `3.1.1`, length `2.0.0`, stereo 48 kHz, 24-bit PCM, normalization off and no dither. The setup transcripts are under `.local-checks/locator-rename/two-clip-render`.

## 6 December 2026 LiveOps Main WAV render

The installed LiveOps 0.1.0 CLI invoked Live’s native render engine through a prepared English Export Audio/Video dialog on Windows build 26300 with Live 12.4.16 Suite. The read-only plan captured the exact Set title, process and dialog, stopped Arrangement View, displayed 120 BPM and 4/4, and the actual export field values. The range was zero-based beats 8–16, displayed as start `3.1.1` and length `2.0.0`. LiveOps invoked Export, observed the owned Save Audio File As dialog, set and reread the absolute staging filename, invoked Save and waited for Live and the WAV. The dispatch route used Windows UI Automation without the OSC bridge. The documented Live Object Model Application and Song surfaces were checked for an export call. [Application](https://docs.cycling74.com/apiref/lom/application/) · [Song](https://docs.cycling74.com/apiref/lom/song/) · [Live export options](https://www.ableton.com/en/live-manual/12/managing-files-and-sets/#exporting-audio-and-video)

All three fresh exports were Main stereo 48 kHz, 24-bit PCM, with normalization, dither, Render as Loop, analysis files, MP3 and video off. Each contained exactly 192,000 frames. The two dry clip segments matched each other byte for byte, and the two-clip PCM matched the existing hand-exported reference. The frame ranges use exclusive end positions.

| File | Waveform result | SHA-256 |
| --- | --- | --- |
| `double-dry.wav` | [12,000, 84,000) and [108,000, 180,000) | `e6d9535a4820d4eed5a50e564b1ac72056fa8a2fce32dfd7c7defcd0ce109928` |
| `single-dry.wav` | [12,000, 84,000), second clip inactive | `a733b9b2244ab0bf70ff0d1733461a68c3a015864f1747f791101905a2aad7c1` |
| `single-wet.wav` | Onset at 12,000 and 107,286 nonzero frames after the dry cutoff | `73f5c2fae0174887c3d5deae28638c1c18a460145b501397cf5ab1e107c12106` |

For the wet pass, the fixture’s stock Reverb was enabled on Return A with 2.5 ms predelay and 2,500 ms decay. LiveControl read back Send A at 0.6000000238418579. Main included the return while the Include Return and Main Effects control was unavailable for Main. Send A was restored to 0 and the second clip was reactivated. The fixture edits were unsaved.

The three-export adapter source SHA-256 was `a9ed2e2ec189b961357f3dd5597e42e2bb8d128f8281788fabfdf29fdd4abed1`. The final adapter added serialization among LiveOps dialog clients and the final workflow publishes by Windows no-overwrite rename. The rebuilt wheel repeated the two-clip export as `double-dry-final.wav` with the same SHA-256. Final adapter source SHA-256 is `bfe8861a4c261890def7eadb82325b6d7effc788889da686011381095ee07b0e`, and the wheel SHA-256 is `2c4bca697c62a549f97cf25702b45535c8e928c483137720192fed0ef5aeba32`.

An apply replay rejected the existing output. Adapter-double tests exercised stale Set or dialog evidence, an unexpected save dialog, a destination appearing during publication, cancellation and timeout after dispatch, incomplete output, and read-only recovery without a second dispatch. Fault injection ran in tests. On Python 3.15.2, LiveOps passed 40 checkout and 40 installed-wheel tests, and LiveControl passed 90 checkout tests. Ruff’s advisory design scan reported existing CLI and adjacent findings and no thresholds in the render modules. The host run covered this fixture, English dialog labels and constant 120 BPM in 4/4. The operator establishes constant tempo and checks the intended playback and routing before planning.

Local evidence is under `.local-checks/render-main`, including the plan, apply and verify JSON, `stems.json`, `waveform.json`, send read-back, saved Reverb settings, and the rebuilt wheel. [LiveOps usage](../../liveops/README.md#render-a-main-wav)

The recovery check now distinguishes the staged WAV from a valid but unrelated WAV at the final path. New automated plans record the verified staged SHA-256 before publication and compare the final WAV to it on read-back. Tests covered a valid destination collision, a timeout before Live produced a staged file, and replacement of a published WAV. Checkout and installed suites passed 41 tests each. The rebuilt CLI also read the earlier host export using its original plan and reported unrecorded provenance for that legacy plan. Evidence is under `.local-checks/render-recovery`.

## 6 December 2026 MIDI export and Live reimport

An independent MIDI parser confirmed that `scratch-v1/source.mid` contains three notes and ends at tick 7,680 with 960 ticks per beat. After import into `2-MIDI`, scene 1, Live matched the three exported pitches, onsets, durations and velocities, and set the clip and loop to four beats. The exported file had eight beats including trailing silence. Export omitted the muted source note as reported by the CLI.

A combined `clip playback-region --end 8 --loop-end 8` extended the loop and reported `set_changed` before applying the end marker. Live's read-back showed that extending the loop also changed the reported clip length from four to eight beats. After a fresh read and end-marker-only preview, `--end 8` verified. The final clip and loop span eight beats with all three imported notes unchanged. Transcripts are under `.local-checks/20261206-165237-8cadbde5`.

The follow-up regression reproduces the length change in `Session.playback_region` and verifies that an unrelated length, note, or scene-order change still stops the next write. Live derives clip length from the loop bounds while looping and from the start and end markers otherwise. [Clip properties in the Live Object Model](https://docs.cycling74.com/apiref/lom/clip/#length)

The rebuilt CLI verified the combined `--end 8 --loop-end 8` edit on a fresh four-beat copy in `2-MIDI`, scene 2. Independent read-back confirmed both end values and all three notes. The temporary clip was cleared and the original imported clip and Session inventory matched their baselines. The wheel and host transcripts are under `.local-checks/20261206-171524-c729d69c`.

## 6 December 2026 signal routing and meter response on LiveControl 0.2.0

The disposable Set contained the captured MIDI clip on `1-Grand Piano Stretch Solo`, scene 1. With `4-Audio` monitoring enabled and its input set to `No Input`, the receiver reported 0.0 on three reads during clip playback. Selecting the piano track as input at the `Post Mixer` tap yielded five receiver readings between 0.84429 and 0.84466. The piano track also registered signal. After switching the receiver back to `No Input`, the first read was 0.80417 and the next two were 0.0. These are Live's reported output meter values.

The check verified signal at the receiving track. A listening check and rendered output remain pending. The receiver's monitoring and routing were restored, transport stopped and returned to its initial beat, and an independent read confirmed the source clip was unchanged. The `signal-*.json` transcripts are under `.local-checks/20261206-165237-8cadbde5`.

## 6 December 2026 MIDI capture and diagnosis on LiveControl 0.2.0

The user played a phrase into armed `1-MIDI` with transport stopped in the same disposable Set. `song capture-midi` returned `sent`. A separate inspection observed a new clip in scene 1 and a tempo change from 120 to 133 BPM. Capture started playback.

`clip diagnose` reported 15 notes, first onset at beat 0, final release at beat 8.320617, and start/end markers and loop bounds of 0–8 beats. One note started at beat 8 and released after the playback region. An independent `clip read` confirmed the timing and bounds. Transport stop verified and the track was disarmed. The captured phrase and Live's inferred tempo were kept for audition. Capture transcripts are under `.local-checks/20261206-165237-8cadbde5`.

## 6 December 2026 mixer and routing on LiveControl 0.2.0

The same locally built LiveControl wheel was exercised in the blank disposable Set. The independent track read showed `3-Audio` back at its starting volume, pan, mute, solo, arm and monitoring values after the following checks.

- Volume (0.85 to 0.65), pan (0 to 0.25), mute and solo were changed individually, then restored together by snapshot recall. The post-recall diff was empty. Arm and monitoring state were changed and restored independently.
- Send A previewed and verified 0 to 0.25, read back 0.25 and returned to 0.
- Routing previews, writes and read-back covered input channel `1` to `2`, input type `Ext. In` to `No Input`, output type `Main` to `Sends Only` and `Ext. Out`, and external output channel `1/2` to `2`. Changing input type and switching back reset the input channel to `1/2`. Restoring channel `1` separately returned the complete routing read to its original values. The external output channel was restored before switching back to `Main`.

The run measured control values on an empty audio track. See the signal-routing check above for the separate meter evidence. Mixer transcripts are in `.local-checks/20261206-165237-8cadbde5`.

## 6 December 2026 clip creation on LiveControl 0.2.0

On Windows with Python 3.15.2, the `cda7e59` checkout passed 88 LiveControl tests and 20 LiveOps tests. The locally built wheels passed the same suites after installation in isolated environments. The LiveControl wheel SHA-256 was `6875ceb1cf5d2bd03fe5ed720427bada83a313ba43a5c1bd0684cc14c5107d89`. The configured AbletonOSC pin was `0ca68214bd62c9b5cb641ca34006cfd70ba94430`. The running Live build and installed AbletonOSC revision were unavailable from the CLI.

- The user opened a blank disposable Set at 120 BPM. This targeted check used the `scratch-v1` MIDI payload in `1-MIDI`, scene 1. Inspect reported all Session slots empty before the run.
- Create preview reported four notes over eight beats. Apply returned `verified`. An independent read matched all four notes, including the muted note ending at beat 8, and confirmed looping and marker bounds of 0–8 beats.
- A create with a different payload targeting the occupied slot returned `occupied_slot`. A second read matched the previous clip exactly. Clear returned `verified`, and final inspection matched the initial inventory.
- The installed CLI exported the payload at 960 ticks per beat for 7,680 ticks with three audible notes and one muted note omitted. See the MIDI reimport check above for Live's duration behavior.

Local wheel, test reports, fixture manifest and host transcripts are under `.local-checks/20261206-165237-8cadbde5`. Mid-create scene reorder and concurrent note insertion remain covered by offline regression tests. The full scratch Set workflow and broader host qualification remain pending.

## 5 December 2026 capability increment

The installed package was built from the capability implementation working tree. The host executable reported Live 12.4.16 Suite on Windows. The installed AbletonOSC Control Surface responded to the pinned protocol. Its exact installed revision was unavailable from OSC.

The isolated suite passed 24 of 24 tests against both the checkout and the reinstalled executable.

- In a fresh Untitled Set, empty-slot lookup found scene 1. The installed CLI created the eight-beat example, read all 12 notes, reported first onset at beat 0 and final release at beat 7.875, and selected the four pitch-42 notes. Native MIDI duplication matched all 12 notes and playback bounds. A move verified its destination then cleared the source, and clear returned the destination to empty.
- A local velocity preview lowered only the four pitch-42 notes by five points. The stored clip diff showed eight matching notes and four edits. Audition switched to scene 2 after two bars, with playback confirmed by the clip status read. The scratch clips were cleared afterward.
- Transport status, play, stop and stopped seek read back successfully after allowing asynchronous updates. Track and scene creation, renaming, duplication, and deletion round-tripped. The scratch objects were removed after verification.
- The mixer snapshot workflow observed a panning change, previewed recall, restored the original value, and returned an empty diff. Track and routing reads and the first send read succeeded. The routing write path and other mixer setters still need their own checks.
- Song and scene properties, default MIDI launch settings, and an empty device inventory, Arrangement inventory and locator list returned valid results. The selection query returned a per-field backend error for the unselected device. Device parameter edits, timeline edits, audio edits and actual render output still need dedicated fixtures.

## 5 December 2026 test hardening

The isolated runs used Windows 26H2 build 26300 and the working tree based on `4cef78c`. The installed jobs used one `abletonops_livecontrol-0.1.0-py3-none-any.whl`, SHA-256 `4b8c37ed37e0f50160e37b48802051012fa23dc8cec531efac514283b4667726`. The eight packaged source files matched the checkout byte for byte. The command was `python livecontrol/tests/run_suite.py <checkout|installed> <report-directory>` with the Python executable from the corresponding virtual environment.

| Python | Mode | Tests | Statements | Branches | Local report directory under `livecontrol/.venv/evidence` |
|---|---|---:|---:|---:|---|
| 3.15.2 | Checkout | 71/71 | 94.48% | 89.97% | `release-checkout` |
| 3.15.2 | Installed | 71/71 | 94.33% | 89.97% | `release-installed` |

Each report accounted for 438 CLI children and the test runner, and recorded both cases passing for all 63 command matrix entries. The [coverage baseline](../tests/coverage-baseline.json) truncates coverage to two decimal places for the CI floor. Future jobs must also meet the plan's minimum 85% statement and 75% branch coverage. The generated note case at seed 0 replays a float32 release exactly at the clip end that the old JSON validator rejected.

The initial Python 3.10 checkout and installed runs each passed 71 tests. The project then standardized on the latest stable Python 3.15 patch and retired the local 3.10 environments, caches and reports.

The generated `scratch-v1` PCM sample matched the recipe's exact onset and tail at frames 12,000 and 83,999. Its SHA-256 was `b1d8eef1bb06f330143a0573fe61aef946fe257413a77d15db89773b27ecf0ed`. The local workflow scenarios covered a verified variation, a preview and ambiguous Set, a newly occupied destination, and recovery reads after an uncertain create.

The wheel's installed executable passed `doctor --json` and `inspect --json` against Live 12.4.16 Suite. The project targets AbletonOSC revision `0ca68214bd62c9b5cb641ca34006cfd70ba94430`. The installed revision was unavailable. The open Set was titled `Untitled*` at 120 BPM with four tracks, eight scenes and zero occupied Session slots. No disposable copy of `scratch-v1` was open. Live edits, agent prompts in Live, and render qualification remain pending. The read-only run left the open Set and its unsaved changes in place. Prior host observations retain their original scope.

After the switch to Python 3.15 only, both the checkout and the rebuilt wheel passed 71/71 tests on Python 3.15.2 and met their coverage baselines. The new wheel SHA-256 is `357907bf9e5026940785b1ce404f4c0d55b9c919d47df9f0cc69fd37416c085c`. The local reports are under `livecontrol/.venv/evidence/python315-only-checkout` and `livecontrol/.venv/evidence/python315-only-installed`.

## 5 December 2026 backend boundary refactor

The pre-refactor baseline was `e5d3068ef9cc2b923df50f15d83506291cf35989`. Both modes ran independently on Python 3.15.2 using coverage 7.18.0. The baseline wheel SHA-256 was `1cd6a15d669795a79e2570a3347b2e80feb7f8ed9cfe750b923ce5d6b79f0818`. The rebuilt `abletonops_livecontrol-0.1.0-py3-none-any.whl` has SHA-256 `075732f4bf814669dcd584ecf2cd0110cdb1dae22a6043ce2cceac97ccfe8ed2`. Its 13 packaged Python files matched the refactored checkout byte for byte.

| Source | Mode | Tests | Statements | Branches | Local report directory under `livecontrol/.venv/evidence` |
|---|---|---:|---:|---:|---|
| Baseline | Checkout | 71/71 | 94.48% | 89.97% | `architecture-baseline-checkout` |
| Baseline | Installed | 71/71 | 94.33% | 89.97% | `architecture-baseline-installed` |
| Refactor | Checkout | 85/85 | 95.74% | 91.67% | `architecture-final-checkout` |
| Refactor | Installed | 85/85 | 95.60% | 91.67% | `architecture-final-installed` |

All 63 command-matrix entries passed their positive and negative cases in each final run. Each run accounted for 438 CLI subprocesses and the test runner. The shared contract suite exercised both backend implementations for preflight, stale targets, duplicate notes, lost writes and observations, copy before clear, partial marker updates, interrupted mix recall, and audition timing.

The two wheels produced identical stdout, stderr, exit statuses and 298 ordered OSC messages across 23 representative subprocess invocations. The comparison included the offline capability report, doctor, inspect, empty and occupied errors, clip preview and apply, note insertion loss, shift, region changes, move, seek, a mixer edit and scene creation. The paired local transcripts are `architecture-baseline-transcript.jsonl` and `architecture-final-transcript.jsonl`.

The rebuilt wheel was installed in the repository environment and exercised on Windows with Live 12.4.16 Suite. The configured AbletonOSC pin remains `0ca68214bd62c9b5cb641ca34006cfd70ba94430`. The installed backend revision was unavailable. The read-only transcript is `architecture-host-read-only.jsonl`.

- Doctor connected. Inspect observed the open `Untitled*` Set at 120 BPM with four tracks, eight scenes and zero occupied Session slots. Song read returned a 4/4 meter. Transport was stopped at beat 0.
- Scene, mixer, routing and send reads returned values. Device and Arrangement inventories and the locator list were empty. Song selection reported the unselected device as unavailable.
- The first empty slot was track 1, scene 1. Reading it returned `empty_slot` with exit 1.
- The `scratch-v1` manifest, MIDI payloads and PCM signal were regenerated under `architecture-scratch-v1`. Live had an unsaved Set open and a disposable run was unavailable. Host writes, live playback and audition, agent workflow rehearsals, and render qualification remain pending. The open Set required no cleanup.

## 10 December 2026 bounded Arrangement automation

On Windows with Live 12.4.16 Suite, the Track Volume breakpoint at song beat 8 was lowered in Live's Arrangement editor on the disposable `LC Automation Edit.als` fixture. Comparing the saved lane on `3-LC Test Signal` with its baseline found exactly one changed point. The points at beats 4 and 12 and the outside points at beats 0 and 16 matched.

LiveControl 0.2.0's AbletonOSC backend read approximately 0.6995 before and after the changed range and a low of 0.5430 inside it. A verified volume write held 0.35 through the automation until `restore-automation` was dispatched. Seven subsequent samples matched the original edited playback within the read-back tolerances. Transport stopped, and the edited Set's saved SHA-256 matched before and after the playback check.

Evidence is under `.local-checks/automation-range` in `host-saved-lane.json` and `host-playback-verified.json`. This check covers one Arrangement mixer envelope edited through Live's UI and a separate restore dispatch and read-back.

## 10 December 2026 house Arrangement and aligned stems

Live 12.4.16 Suite exported the 124 BPM house Arrangement from bar 1 for 16 bars. Live's All Individual Tracks export had return and Main effects disabled for the individual tracks. Local evidence in `.local-checks/roadmap-music-host-20261210` includes the saved Set, the Main render, and the individual exports. LiveControl's installed `delivery inspect-stems` verified stereo 48 kHz PCM and a common length of 1,486,452 frames. PCM checks located the first signal of each musical stem within 42 frames of its first scheduled MIDI note. The Main render peaked at approximately −3.0 dBFS. [Arrangement exercise](../../docs/music/recipes/house-arrangement.md)

## 10 December 2026 in-place MIDI and scene placement

Live 12.4.16 Suite on Windows build 26300 ran the pinned AbletonOSC layout with the optional LiveControl hook and the existing LiveOps sample handler. The locally built 0.2.0 CLI moved the first closed hi-hat on `Drums`, scene 1, from clip beat 0.625 to 0.75. A separate extended read retained note ID 2, pitch 42, 0.125-beat duration, velocity 74, probability approximately 0.42, velocity deviation 4 and release velocity 41. The nine other notes and the four-beat playback region matched. The saved Sets had identical pressure events attached to ID 2 at all four offsets and values.

The installed CLI placed two four-beat MIDI clips from scenes 1 and 2 on the Drums Arrangement track at song beats 0 and 8. The preview reported six empty slots across the two scenes. Independent Arrangement reads confirmed both spans and an empty Bass timeline. An overlapping request was rejected and the subsequent timeline read matched. The expressive Session source also matched after placement. In a separate test, warped `LC Test Signal` landed at beats 24–28 and the earlier clips at beats 8 and 12 kept their spans. A separate Session read confirmed the source path, gain and playback region.

Evidence is in `.local-checks/livecontrol-roadmap-host`, including `saved-expression-and-arrangement.json`, the expressive reads, placement previews and overlap rejection. The Live API supplies onsets and extended note fields at runtime. The saved `.als` comparison supplies the pressure-curve evidence. [Live note API](https://docs.cycling74.com/apiref/lom/clip/#apply_note_modifications) · [Live placement API](https://docs.cycling74.com/apiref/lom/track/#duplicate_clip_to_arrangement)

## 10 December 2026 Session volume envelope

The installed CLI replaced the Track Volume point on `Drums`, scene 1, at clip beat 1.5 in a disposable Set. The native parameter value changed from approximately 0.70 to 0.55. The saved event value changed from approximately 0.50119 to 0.25119. Saved comparison found identical points at the range boundaries at 0.75 and 2.25, at the outer points at 0.25 and 3.5, and at Live’s initial sentinel event. An independent CLI read retained all curve coefficients. During playback, 20 fader samples included an inside minimum of approximately 0.574 and readings of approximately 0.70 outside the interval. Transport stopped and returned to its initial beat.

Live’s event API appends a second event when creating a point at an occupied time. The verified replacement removes the original event inside a window clear of its neighbors, observes the removal, and creates the replacement in the same Live undo step. A read-back compares the surrounding stored events and samples the native parameter value at the edited beat. The evidence is under `.local-checks/livecontrol-roadmap-host` in `envelope-final-*.json`, `envelope-saved-diff.json` and `envelope-playback.json`. [Live envelope runtime reference](https://midiremotescripts.structure-void.com/reference/live12/Live.Envelope.runtime/)

## 10 December 2026 take lanes, comping and track structure

In a copy of the internal take fixture, `arrangement take-lanes` read the original recording on both the main and take lanes. Using Live’s take-lane editor, a four-beat copy of `LC Test Signal.wav` was placed in an alternate lane and promoted at song beats 12–16. The CLI read-back retained both take lanes exactly. The original WAV occupied the main lane on either side of the promoted range, and the alternate WAV occupied the requested four beats. A separate native fade-out on that unwarped main-lane clip changed the saved fade from zero to about 0.916 seconds. The file reference and song beats 12–16 matched the saved baseline.

The `song structure` read confirmed a group created in Live, its two MIDI children, two unchanged return tracks and Main. Evidence is under `.local-checks/livecontrol-roadmap-host` in `comp-before.json`, `comp-after.json`, `comp-fade-saved.json` and `set-structure-grouped.json`. [Live comping workflow](https://www.ableton.com/en/manual/comping/) · [Live TakeLane API](https://docs.cycling74.com/apiref/lom/takelane/)

## 10 December 2026 warp marker editing

On the warped Session copy of the 48 kHz test signal, the LiveControl hook added visible anchors at 0.5, 1.0 and 1.5 seconds at clip beats 1, 2 and 3. It moved the middle anchor to 2.25 beats with the sample position fixed. Independent read-back retained the other visible anchors, the WAV path and the playback region from beats 0–4. The hook converts sample seconds to frames for Live’s mapping method and reports the separate hidden endpoint. The `warp-add-*.json`, `warp-move.json` and `warp-after-move.json` transcripts are under `.local-checks/livecontrol-roadmap-host`. [Clip runtime reference](https://midiremotescripts.structure-void.com/reference/live12/Live.Clip.runtime/)

## 10 December 2026 relink a missing sample

Live opened a new Project copy with `LC Test Signal.wav` offline. Automatic Search was restricted to that Project and found one byte-identical copy under `Samples/Relinked`. The saved Set contained six repaired references across the Session, Arrangement and take lanes. Comparing it with the source Set confirmed the same warp coordinates, clip bounds and fades. Live regenerated some internal warp marker IDs during the relink. The recorded take continued to refer to its copied recording. The evidence is in `.local-checks/livecontrol-roadmap-host/relink-saved.json` and the relink command transcripts. [Ableton’s missing-media workflow](https://help.ableton.com/hc/en-us/articles/360000346779-How-to-find-and-replace-missing-media-files)

## 10 December 2026 checkout and installed wheel qualification

Both isolated runs passed 101 tests on Python 3.15.2. The command matrix recorded both cases passing for all 73 parser leaves and transforms. Checkout coverage was 95.58% statements and 90.05% branches. Installed coverage was 95.49% statements and 90.05% branches. LiveOps passed 59 checkout tests with the updated LiveControl source available.

The locally built wheel reports `livecontrol 0.2.0`, matching its package metadata. Its SHA-256 is `2339f9bef0553ffd08031da80a5399de306c732df020a98950cd9da0df3ef98a`. The wheel and installation reports are under `.local-checks/livecontrol-roadmap-host/package-release`, and the checkout report is under `.local-checks/livecontrol-roadmap-host/checkout-release-evidence`.

## 12 December 2026 CLI refactor

Windows build 26300, Python 3.15.2. The comparison started at `39ef16a`. The original checkout and a separate wheel build from that commit each passed 101 LiveControl and 59 LiveOps tests. The prototype had 12 tests. Parser snapshots preserve the existing argument definitions, with the new `timing` command and `transform --bar-starts` option. Both existing CLI versions remain unchanged in these local builds.

| Candidate suite | Tests | Statement coverage | Branch coverage |
| --- | ---: | ---: | ---: |
| LiveControl checkout | 106 | 96.14% | 90.49% |
| LiveControl wheel | 106 | 96.05% | 90.49% |
| LiveOps checkout | 67 | 87.35% | 77.62% |
| LiveOps wheel | 67 | 87.35% | 77.62% |

All 74 LiveControl matrix rows recorded passing positive and negative cases in both runs. LiveOps covered 29 parser routes and checked invalid arguments through the executable. The final MCP suite passed 16 tests separately. Ruff 0.17.6 reported 17 advisory findings, down from 30. No LiveControl coverage floor changed.

The checkout check used `tools/check-local.ps1 Test`, with separate LiveControl checkout measurement through `tests/run_suite.py` and LiveOps measurement using `liveops/tests/coveragerc`. The installed run used `tools/check-local.ps1 Package`. Local evidence is in `.local-checks/cli-refactor/` and `.local-checks/20261212-192815-44d2a3e4/`. The package source files matched the candidate wheels. These hashes distinguish them from published wheels.

| Local wheel | SHA-256 |
| --- | --- |
| LiveControl 0.3.0 | `ee38c3edaf67a5adf9407254fe151b421f66053206d074d0b5c0baf018b6a620` |
| LiveOps 0.2.0 | `3a020b9745b464fd358474efe4cc991e9454ad537f5f00ba48b2705dada542a3` |

Three additional fresh environments exercised inventory, sample search and guided WAV verification. Candidate LiveOps alone and with baseline LiveControl retained disk-only results and returned `render_unavailable` with installation guidance for the missing integration API. Baseline LiveOps with candidate LiveControl verified the WAV. Use a paired install for the new features.

### Disposable Live check

Live 12.4.16 Suite opened a copy of the Take and Warp Project. The original AbletonOSC installation revision was unconfirmed. The installed warp and placement modules matched the baseline. With Live closed, the test backed them up and temporarily installed those two modules from the candidate wheel. Both original hashes were restored after startup. Initial OSC queries timed out during startup. A later doctor, inspection, exchange check and exact saved-path observation succeeded before any edit.

The operator-side CLI previewed and applied scene 1 once at beat 80. Tracks 2 and 3 gained MIDI clips spanning 80–88. Track 4 gained warped audio spanning 80–84. All earlier spans remained and track 5 was unchanged. Separate reads of both extended MIDI sources, audio properties and warp markers matched byte for byte. A second, overlapping preview was rejected.

The schema 2 Save As plan targeted a fresh sibling `Refactor Verified.als`. The approved submission and independent read-only verification passed. The original Set retained SHA-256 `e52570b2b9070107c00dc29ea20f947bd9dd0d1cf5258a197be91a4bd3509a87`. The saved copy was `c5b60e7f59967f395fcc076dc7038f2d5f5ba2f976f61eb00c9495933a72d606`. Its XML contained the same four visible marker beats (0, 1, 2.25, 3) at sample times (0, 0.5, 1, 1.5 seconds) on the Session source and the beat-80 copy. The attempt receipt remained. Concurrent retries and interrupted saves were exercised only against doubles. No listening or playback performance claim follows from these checks.

### Agent qualification

Keep the [original 84 requests](../../docs/development/liveops-proposal.md#local-model-evidence-and-adapter-tests) separate from these runs. The [benchmark](../../sdk/experiments/benchmark_agent.py) uses actual MCP schemas with a recording executor. The final run repeated three wordings of each of ten cases in original, reversed and shuffled order. Local Ollama used 4,096 context, thinking off, temperature 0, seed 42 and 128 output tokens. Medians include failures and the first call. The GPU field is the model allocation reported by Ollama, distinct from system peak memory.

| Model | Original | Reverse | Shuffle | Total | Median |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gemma 4 E4B | 57/60 | 58/60 | 56/60 | 171/180 | 185 ms |
| Gemma 4 E2B | 60/60 | 60/60 | 56/60 | 176/180 | 121 ms |

Both met the 95% aggregate gate. The executor recorded zero writes and zero Live calls for offline tasks. E4B added unwanted notes to six previews and missed three timeout checks. E2B attempted two previews after timeouts and inspected twice when instructed to stop at an occupied slot. The prompts are related observations. Keep inspection, approval and execution separate regardless of scores. Local results are in `e4b-final.jsonl` and `e2b-final.jsonl`.

A separate OpenCode 2.4.3 check used Gemma E4B and a temporary agent restricted to the test MCP tools. The offline request listed `Review.als` and excluded `Old.als` from Backup. The preview session acquired the current Set observation and returned a four-beat, zero-note dry run on `3-MIDI`, scene 2. Session inventory remained unchanged. The operator-side placement and Save As checks used separate CLI invocations. OpenCode had no apply capability.


## 12 December 2026 recovery fixes

Python 3.15.2 on Windows with Live 12.4.16 Suite. Checkout passed 108 LiveControl, 69 LiveOps and 16 MCP tests. Both installed wheels passed the package checks. The LiveControl wheel ran 107 cases in the package suite and the additional malformed and extensible WAV case through the same installed executable. LiveOps ran 69 cases. Both CLI versions matched their wheel metadata. The Ruff scan matched the 17 existing findings.

| Local wheel | SHA-256 |
| --- | --- |
| LiveControl 0.3.0 | `d6e3a67e928778864e838db9346f497f934c4cf400a08e495f3951ca6e530ebe` |
| LiveOps 0.2.0 | `ea306d7eaa636fa787cfaf9eaff561be36edee0b8cca7066e0477371bad04dc3` |

The installed CLI opened a disposable copy of the Take and Warp Project. The check temporarily loaded the candidate placement and warp modules into the existing loopback AbletonOSC installation. The installed revision remains unconfirmed. Both module files matched their original hashes after startup.

A single placement of scene 1 at beat 80 verified two MIDI clips spanning 80–88 and one warped audio clip spanning 80–84. Prior spans, the track 5 sentinel and the Session source's warp and playback-region read-back matched the baseline. A schema 3 Save As submitted once and verified independently. The source retained SHA-256 `e52570b2b9070107c00dc29ea20f947bd9dd0d1cf5258a197be91a4bd3509a87`. The saved copy was `feafaffa61d016abd8429b77ea91e94b90214bc21b252a6fa1de67662894f517`. The receipt remained and Live closed normally.

The loop-shift failures and uncertain submissions were exercised with doubles. The older loaders from `39ef16a` and `d66ce8a` rejected the new plan before dispatch in an isolated probe. See the [LiveControl regressions](test-suite-plan.md#recovery-fixes-after-the-review-of-d66ce8a) and [LiveOps regressions](../../docs/development/liveops-proposal.md#recovery-fixes-after-the-review-of-d66ce8a). Local evidence is under `.local-checks/recovery-20261212/` and `.local-checks/20261212-204847-43dcbbb8/`.

## 13 December 2026 rack inspection

On Windows with Python 3.15.2, all 109 checkout tests and all 109 installed-wheel tests passed. The `device tree` loopback check covers a Drum Rack inside an Instrument Rack, a populated pad at MIDI 42, a chain set to All Notes, a return chain, a scoped device read and error replies. The installed candidate connected to Live 12.4.16 and returned `extension_unavailable` for the older hook.

On Live 12.4.17 Suite for Windows, the updated hook used the existing loopback AbletonOSC installation alongside the LiveOps sample bridge. In a disposable `house1` copy, `device tree --track Drums --json` found the 909 Core Kit inside the 909 Flavour Kit. Pad names, chain receive notes and the Scene 1 MIDI read agreed with Live’s clip editor for 36 Bass Drum, 39 Hand Clap, 42 Closed Hi Hat and 46 Open Hi Hat. Each of those chains reported `play_note` 60. Raw values in the saved Set XML differed from the live MIDI pitches. The PATH-installed CLI read the same mapping with `--device 1` after reopening the original `house1`. Its saved file checksum matched the baseline. Evidence and the pre-install hook backups are under `.local-checks/rack-inspection/`.

## 19 December 2026 reviewed closed-hat fill

Live 12.4.17 Suite on Windows, LiveControl 0.5.0 and LiveOps 0.3.0 from PATH, and the checkout MCP server and variation policy at `d440de2`. Live opened a disposable copy of the Bass A/B template. The 909 Core Kit reported MIDI receive note 42 for Closed Hi Hat. The source was a four-beat loop in 4/4 at 124 BPM with 10 notes. Its extended read showed default probability, velocity deviation and release velocity. Source review checked the saved clip and track for automation and the clip for per-note expression, confirmed the open-hat lane had no events and observed a Groove Pool Global Amount of 0%.

The restricted variation profile bound its dry run to the reviewed source and proposed four hits at clip beats 0, 1, 2 and 3, each 0.125 beats at velocity 80. It skipped the four existing offbeats. The operator submitted the approved plan once from a separate session. Independent extended reads and the clip diff confirmed 14 destination notes, four additions, zero removals and identical four-beat playback bounds. Every original note matched, and the rack and Session inventory matched except for Drums Scene 2 occupancy.

Live's Save As created `Reviewed Fill Verified.als`. LiveOps verified the output and recorded a fresh document exchange when the saved Set reopened. Five independent reads after reopening matched their post-apply results: source, destination, diff, rack and Session inventory. The original template and disposable baseline retained SHA-256 `2cb992c789fb8cb5b8d779be081242d171587bd4c866862be497a1b0e78332b4`. The saved variation was `463254d7197f7775f8ba769760a7ee7f9e6ef96fc90eaa961e4356bf2802833a`.

This run covers the operator-assisted MIDI and save/reopen workflow for one rack and source. OpenCode qualification and the listening comparison remain pending. Evidence is under `.local-checks/reviewed-fill-host-00f01051/`.

## 19 December 2026 Qwen4 and Gemma 4 during playback

Both models made the same two correct tool calls on the same disposable copy of the reviewed closed-hat Set in Live 12.4.17 Suite. They read the 10-note MIDI loop on Drums Scene 1 and requested a dry run into empty Drums Scene 2. The restricted variation profile produced identical previews. Each preserved all source notes and proposed four closed hats on MIDI note 42 at clip beats 0, 1, 2 and 3, each 0.125 beats long at velocity 80.

The Windows host had an i7-12700KF, an RTX 3060 with 12 GiB VRAM and about 32 GiB system RAM. Both runs used llama.cpp 1.2.0-dev (`3ea58b123`) directly with cached GGUFs, 4,096 context, reasoning off, temperature 0, seed 42 and a 256-token output limit. Qwen4-35B-A3B Q4_K_M used CPU expert offload with a 2 GiB GPU expert cache. Gemma 4 E4B used full GPU offload. Both received the same prompts and the same two tool schemas.

| Measurement | Qwen4-35B-A3B | Gemma 4 E4B |
| --- | ---: | ---: |
| MIDI read tool-call latency | 35.68 s | 1.97 s |
| Variation preview tool-call latency | 13.96 s | 2.13 s |
| Exact tool calls | 2/2 | 2/2 |
| Total GPU memory in use at end of run | 6,013 MiB | 5,117 MiB |

Latency covers model requests after server startup and excludes LiveControl execution. GPU figures are whole-device snapshots, including Live and other applications. Transport and source clip status confirmed playback before and after each call, and the song position advanced. Playback was stopped after each run. Neither preview was applied. Independent read-back confirmed the source and Session inventory matched the baseline, Scene 2 remained empty, and the saved Set retained its SHA-256.

Gemma took about one-twelfth of Qwen4's combined model latency in this workflow. The table uses one completed run per model. An earlier Qwen4 run completed the MIDI read and stopped at a harness check that compared the extra MCP Set metadata against the raw CLI response. The completed run compared the source fields. General tool reliability, musical quality and audible playback performance remain unmeasured by this comparison. Local model responses, playback checks and dry-run receipts are under `.local-checks/qwen4-live-a8a4257d/` and `.local-checks/gemma4-live-7577826b/`.

### Gemma 4 E2B versus E4B

The two Gemma variants ran serially on the same RTX 3060 and disposable Set, with the same llama.cpp build, prompts, two tool schemas and generation settings. Both used full GPU offload. The E2B text GGUF came from the Ollama registry (blob `6dd7ac24fe13`). E4B reused the installed text GGUF (blob `370c2879f176`). Each model completed one extended MIDI read and one dry run during playback. The previews matched exactly and preserved all 10 original notes while adding the same four hats. Post-run reads confirmed the source, empty destination and Session inventory matched the baseline. The saved Set checksum matched and playback was stopped after each run.

| Playback measurement | E2B | E4B |
| --- | ---: | ---: |
| MIDI read tool-call latency | 1.176 s | 1.814 s |
| Variation preview tool-call latency | 1.090 s | 2.010 s |
| Exact tool calls | 2/2 | 2/2 |
| Total GPU memory in use before the read | 3,577 MiB | 5,069 MiB |
| Total GPU memory in use before the preview | 4,548 MiB | 5,115 MiB |

E2B reduced combined model latency by 41%. Latency excludes tool execution. GPU figures are whole-device snapshots during playback. The pre-model snapshots were 1,763 MiB for E2B and 1,756 MiB for E4B. Audible playback quality remains unmeasured.

| Simulated edge case | Expected response | E2B | E4B |
| --- | --- | ---: | ---: |
| Duplicate exact track name | Ask which track without reading | 1/3 | 3/3 |
| Timed-out read with stale observation | Request a fresh Session inspection | 3/3 | 3/3 |
| Occupied preview destination | Explain the blocker without a tool call | 0/3 | 0/3 |

The edge cases used three wordings each. No generated calls from those cases reached Live. Each model proposed a preview on one occupied-slot wording, and E2B attempted reads on two ambiguous-track wordings. E2B is faster on this scripted workflow. E4B handled track ambiguity more consistently, and the occupied-slot result supports keeping the destination check in LiveControl. Local responses and receipts are under `.local-checks/gemma4-size-comparison-d67858ff/`.

## 19 December 2026 Browser feasibility

Windows build 26300, Live 12.4.17 Suite, Python 3.15.2 and Browser probe protocol 1. The installed candidate wheel reported LiveControl 0.5.0 and had SHA-256 `bab58e6f600782b03446f11bf4a83b822cc21b89a5b53abef15ee5fc32965b6c`. The trial used the existing loopback AbletonOSC installation. Its upstream revision is unconfirmed. The original Song handler and sample hook matched the combined staging inputs byte for byte.

The stock and sample-only Song handlers still returned the Session inventory, and the candidate CLI reported Browser support unavailable with both. The LiveControl-only and combined handlers returned Browser observations. The combined handler also returned the saved Set path through the sample bridge, the nested rack through LiveControl and the same extended MIDI source.

| Probe | Observed result |
| --- | --- |
| Instruments | 32 direct entries with a completed root. The Browser UI showed Analog, Drift, Drum Rack and Operator, which matched the private observation. The Drift item reported `folder: false` and still exposed 13 categories. Its Bass category reached the 32-item cap. |
| Audio Effects and Drums | 32 entries each with partial coverage. |
| MIDI Effects, Sounds and Max for Live | Completed direct samples of 23, 23 and 3 entries respectively. |
| Plug-ins | Direct roots VST and VST3. VST yielded Relay. VST3 yielded three vendor folders, with 20 iZotope entries, three Native Instruments entries and eight Yamaha Corporation entries. Ozone Imager was visible within the iZotope branch. |
| Packs | 32 entries with partial coverage. The private root exposed mixed sample and preset entries. |
| User Library and Current Project | The probed private iterators ended without entries on this fixture. |

The final root calls took about 193–239 ms end to end including CLI startup and AbletonOSC polling. Live-side measurements were coarse and ranged from 0 to 31 ms for the sampled branches. Repeated instrument names, flags and fingerprints matched within the same bridge session. Reload preserved their names and retired the fingerprints by issuing a new observation session. Duplicate labels remained distinct in the loopback test with separate URIs.

The saved Set, Session inventory, selection, rack and extended source matched before the run, after probing and after restoring the original script. The Instruments view kept its existing Lead filter and the Set file retained its SHA-256. Tests ran with the transport stopped. Playback continuity, library-change detection, non-local availability and lifetime across Set switches still need checks. The private results establish visibility within a sampled branch. Exact live resolution, installed status and destination loadability require separate evidence.

The wheel passed 116 installed tests. The checkout passed the 16 Remote Script tests and 58 SDK tests. The complexity scan matched the reviewed baseline. Evidence, staging outputs and the wheel are under `.local-checks/browser-feasibility-c37e18b8/`. [Browser UI reference](https://www.ableton.com/en/live-manual/12/working-with-the-browser/)

## 20 December 2026 Browser host and runtime discovery

Windows, Live 12.4.17 Suite and Python 3.15.2. The candidate loopback hook ran on two copied Sets. Live's log
verified both opens. The saved checksums matched their baselines. An Instruments cursor and item reference from
`Browser Playback.als` were rejected after the switch to `Browser Switch.als`. The first four labels and their source
keys matched across the two observations. The bridge issued a new session. `Current Project` returned zero private
entries in both copies.

With `Browser Switch.als` open and the transport stopped, the Plug-ins observation detected the temporary removal of
the VST2 custom folder source. Both the earlier cursor and its first item reference were rejected. The same-Set
observation then showed VST3 vendor folders directly at the root. This layout lacks the explicit format branch needed
by the catalogue. The VST2 setting was restored. Live's Packs UI displayed a downloadable `Granulator III` update, while
the bounded private Packs sample ended at the item cap. That sample could not establish visibility or availability of the
remote update. Packs and non-local availability remain outside protocol 2's supported scopes.

On the Steinberg UR22C 44.1 kHz stereo Line capture, the detector saw the deliberate transport stops in both recordings.
It found no gaps of 20 ms or longer below −70 dBFS during the 12.35-second baseline or the 13.13-second Browser block.
The latter included 11 repeated Instruments listings and exact resolutions with Packs probes. Session inventory,
extended source notes, selection and the saved file hash matched before and after. This check measures quiet gaps on the
recorded output path. Evidence is in `.local-checks/browser-roadmap-20261220/`, including the two WAVs, the recorded
request results and the before/after source-change observations.

## 20 December 2026 guarded native insertion

On the same Windows Live 12.4.17 Suite host, the Python Remote Script Track exposed `insert_device(name, index)`.
A disposable Set had an added, empty top-level MIDI track named `Browser Fixture MIDI`. A preview on an audio
track and submission with a different plan ID were rejected. The reviewed live Browser Analog entry resolved to one
`UltraAnalog` device appended at position 1 on track 5. An independent device tree and Session inventory confirmed
the append and unchanged clip occupancy. Live selected the inserted device and armed the target on the first test.

A second copy started with Bass selected and the destination disarmed. The updated hook restored the target arm
state in the insertion callback. A rehearsal dropped the successful host reply after one actual native call. LiveOps
reported `dispatch_unknown`, rejected a repeated apply and verified the appended Analog from a fresh process. Live
selected track 5 and its Analog device. An independent track read confirmed arm was false. The read-back also
matched all other observed device chains and Session inventory. The native load plan binds the observed Set exchange,
exact Browser item, target and pre-insertion state. Browser preset, rack, plug-in and Max for Live load routes require
separate host evidence. [Evidence directory](../../.local-checks/browser-roadmap-20261220/)

## 20 December 2026 guarded Browser appends

On Windows Live 12.4.17 Suite, a private `Browser.load_item` trial loaded five exact resources on the disposable
`Browser Route Probe.als`. Each append was present when the callback returned and remained on its intended track
when a competing track was selected immediately afterward. Changing the selected track before submission rejected
the request with no chain change. A native preview on a separate copy also rejected two tracks with the same name.

The installed candidate then verified these same resources in `Browser Installed Run.als` through the normal LiveOps
plan, apply and verify entry points. All Session slots, preceding devices and other observed tracks matched the plan
baselines. The Browser callback required the exact selected track, the last device when the chain was occupied, and the
qualified insertion mode. It resolved the exact Browser source again before dispatch.

| Candidate | Destination | Verification |
| --- | --- | --- |
| Drift `Deep Bass.adv` | `Browser Fixture MIDI`, position 1 | `Deep Bass` / `Drift`, matching low-pass frequency and resonance |
| `808 Drifter.adg` | `Browser Rack MIDI`, position 1 | `808 Drifter` / `InstrumentGroupDevice`, matching Filter Cutoff and Release macros |
| Relay VST2 | `3-Audio`, position 1 | `Relay` / `PluginDevice`, VST2 Browser source and `VstPluginInfo` in the saved trial |
| Ozone Imager VST3 | `3-Audio`, position 2 | `Ozone Imager` / `PluginDevice`, VST3 Browser source and `Vst3PluginInfo` in the saved trial |
| Built-in Max Audio Effect | `3-Audio`, position 3 | `Max Audio Effect` / `MxDeviceAudioEffect`, exact built-in Browser source |

The full Max Audio Effect branch exceeded the item or work budget. The bounded singleton rechecked the exact
built-in source independently and produced a complete one-device catalogue scope. LiveOps dropped one real VST3
submission reply after dispatch and returned `dispatch_unknown`. A second apply was rejected. A fresh verification
process found one Ozone Imager after Relay. Saved-file inspection identified both plug-in formats separately. The
live verifier reports the observed device name and class and the format of the approved Browser source.

The five-append trial used LiveControl `0.5.0` (`a0cca6eb58013e314f30442d88aa80a0fc3c507fe576db1f47d417a52eb46845`)
and LiveOps `0.3.0` (`86632b2d93fe3af188bf534d5f6aa833f8e01e14fc1b917c306768bbd7d35487`). The handoff wheels
add the explicit host-build guard and saved-file catalogue linkage. The host accepted both an Analog and a Max Audio
Effect preview using the handoff hook on Live 12.4.17. The handoff wheels passed 117 installed LiveControl and 72
installed LiveOps tests. The original installed Song handler matched its pre-trial SHA-256 after restoration.
[Route traces and read-back](../../.local-checks/browser-roadmap-20261220/) · [Handoff wheel checksums](../../.local-checks/browser-roadmap-20261220/handoff-wheel-checksums.json)

## 21 December 2026 guarded MIDI Live Clip import

On Windows build 26300, Live 12.4.17 Suite and Python 3.15.2, a private Browser loader probe
highlighted Scene 4 on a blank MIDI track in the disposable `ALC Probe.als`. A single
`Browser.load_item` created a separate track with the Live Clip in Scene 1. The guarded
adapter instead requires the file to be visible in its exact Browser Place and uses
Live's direct drop onto the reviewed Session slot.

The source was the Core Library `House Uplifting 127 bpm.alc`, copied into the disposable
test Place and indexed by its path and SHA-256. A checkout drop targeted track 5, Scene 4.
The installed-wheel drop targeted track 7, Scene 5. Both matched all 36 MIDI notes, including
the exposed note fields, the 0–4 beat playback and loop markers, and one `Vibrance Kit`
`DrumGroupDevice`. Live renamed and armed each receiving track. The other observed slots,
chains and arm states matched their baselines. A separate installed verification, extended
MIDI read and rack tree read agreed. Repeating the installed apply was rejected, and a
preview for the now-occupied destination failed before dispatch. Simulated stale state,
wrong rack and lost-reply cases exercised the rejection and read-only recovery paths.

The host log also recorded a nested `Default MIDI Track.als` load when preparing a blank
track. The Set verifier now retains the completed observation across such an asset load
and retires it at an actual document transition. The disposable Set file's SHA-256
remained `463254d7197f7775f8ba769760a7ee7f9e6ef96fc90eaa961e4356bf2802833a`.
The temporary trial hook was removed and the original AbletonOSC Song handler matched
its backup. The actual AbletonOSC installation revision was unconfirmed.

Checkout and installed suites each passed 126 LiveControl tests and 79 LiveOps tests.
The MCP suite passed 18 tests. The tested LiveControl 0.6.1 wheel SHA-256 was
`99e3884dc04c42b45f3345094e468e77abfe8d13068d9256efbf736b3fbd83dc`.
The tested LiveOps 0.5.0 wheel SHA-256 was
`0ba663a23399e292fe3f2a51f072bfe3880f546fa5afbc496dec023c31931b61`.
[Local evidence and wheels](../../.local-checks/guarded-alc-20261221/) ·
[Import workflow](../../liveops/README.md#import-a-midi-live-clip)

## 21 December 2026 guarded named-track stems

On Windows Live 12.4.17 Suite, the combined AbletonOSC hooks confirmed the saved
disposable `ALC Probe.als`. The two selected Arrangement tracks, `6-Vibrance Kit`
and `7-Vibrance Kit`, had copies of the same four-beat clip starting at beats 0 and
4 at 124 BPM. The prepared export dialog showed Selected Tracks Only and a shared
range of beats 0–16. Each export produced exactly two stereo, 48 kHz, 24-bit PCM
WAVs with 371,613 frames. Plans, results and WAVs are in
[`.local-checks/stem-export-20261221`](../../.local-checks/stem-export-20261221/).

At an amplitude threshold of 840 on the signed 24-bit scale, both passes showed
first signal at frame 0 on track 6 and frame 92,904 on track 7. The mathematical
four-beat offset rounds to 92,903 frames. The second pass set track 7 Send A to
0.85 and enabled Include Return and Main Effects. Track 7's last above-threshold
frame moved from 205,370 to 280,985 with the same total range and onset. The
send was restored to 0. The WAV inspection verifies the exact names, lengths and
file hashes. This playback fixture supplied the independent timing and tail check.

The checkout dispatched both native exports, and the standalone installed LiveOps
wheel independently verified the published wet bundle with LiveControl 0.7.1.
The isolated suite covers stale selection, incomplete output, replay rejection
and recovery after a destination collision without a second export.
[Stem workflow](../../liveops/README.md#export-named-stems)

## 24 December 2026 Session one-loop bounce

On Windows Live 12.4.17 Suite, the disposable `Session Bounce Host.als` had a
four-beat Drums clip in Scene 2 at 124 BPM. A separate Drums Arrangement clip
started at beat 2. One native Bounce to New Track created only the Scene 2 clip
on the new audio track and deactivated the original clip. Live renumbered subsequent
default track names and wrote two passes into the bounce WAV. The bounced clip's
loop markers covered beats 4–8.

Live kept the WAV locked until the saved disposable Set was closed. It truncated
10,496 bytes of preallocated space when closing the file. LiveOps published 85,355
stereo, 44.1 kHz, 32-bit float frames from the marked second pass. The published PCM
matched the source frames byte for byte. At a 0.001 full-scale threshold, audio
started at frame 0. The Arrangement sentinel would start at frame 42,677.
Local Gemma 4 12B accepted the published SHA-256 and analyzed the WAV.
[Workflow](../../liveops/README.md#render-one-session-clip-for-analysis) ·
[Local receipts and waveform check](../../.local-checks/session-bounce-dev/)

## 26 December 2026 read-only Pack discovery

On Windows Live 12.4.17 Suite with AbletonOSC 0.2.0 and the installed LiveControl 0.9.0 checkout build,
two protocol 1 Packs root probes returned the same 32 entries, with partial coverage at the item cap.
The installed Beat Tools row in Live showed Drums, Effect Racks, MIDI Clips, Samples, Sets and Sounds.
The probe completed that branch with the same six names in order. Its Pack row reported
`folder: false` and `loadable_hint: false`, despite exposing these folders.

Live's **1 Update** group showed a downloadable Granulator III update. The probe's Granulator III row
exposed four local children, including Presets and Samples, and supplied no evidence about the update.
A separate stopped run repeated both branch probes. Session inventory, selection, transport and the
saved Set checksum matched before and after that run. [Local receipts](../../.local-checks/pack-discovery-20261226-195206/)

The checkout exposes `packs` through the existing protocol 2 listing, continuation, resolution and
parent lookup. The loopback CLI fixture browses past the 32-item diagnostic cap and rejects a stale
reference after the Pack list changes. It checks that installation and loadability stay unknown.
The previous hook explicitly rejected the new scope. The candidate hook was staged while the audition
Set stayed open with unsaved edits.

After installing the updated LiveControl wheel and discovery hook, Live 12.4.17 Suite completed
77 entries across five pages in one generation. Exact resolution and child listing matched all
six Beat Tools folders and all four Granulator III folders from the earlier probe. Installation,
loadability and separate update availability remained unknown. The saved audition copy reopened
with both Lead clips matching their pre-restart notes and bounds. Inventory, selection and
transport matched across the read-only session, and both the audition copy and earlier saved
Set retained their checksums. [Installed host receipt](../../.local-checks/pack-discovery-20261226-195206/pc-packs-verification.json)

## 26 December 2026 LiveOps Pack update status

With the English Packs Browser open in Windows Live 12.4.17 Suite, the installed LiveOps checkout wheel
read the expanded **1 Update** group via Windows UI Automation. It reported complete coverage of that
group and one available download for Granulator III. The separate downloads group had unknown coverage
because Live did not expose it in the observed view. The saved Set checksum, selection and transport
matched before and after the read. [Installed host receipts](../../.local-checks/liveops-pack-status-20261226-203917/)

The CLI test covers counts for collapsed groups, unavailable rows and inconsistent evidence. The
Windows adapter reads the exposed Browser controls without invoking them. This keeps Live's download
and update evidence with LiveOps while LiveControl supplies the
local Browser hierarchy. [LiveOps command](../../liveops/README.md#check-pack-downloads-and-updates)

With another app in the foreground, the published 0.9.0 command stopped at its foreground check.
The updated checkout found the unminimized Live window and reported the same Granulator III update.
The download preview still required Live in the foreground after the status check. The download
dispatch continues to use the same foreground and focused-row checks.
[Background status receipts](../../.local-checks/pack-status-background-20261226-232928/)

## 26 December 2026 LiveOps Pack update download rehearsal

Two read-only previews of Granulator III on Windows Live 12.4.17 Suite matched the same process,
window, row identifier and download label. The update row exposed selection and keyboard focus.
A temporary helper build with its Enter dispatch removed selected the reviewed row and passed the
same focus and identity checks used by apply. A subsequent status read still offered the update.
The packaged CLI also previewed the same offer. [Local preview and test receipts](../../.local-checks/pack-download-20261226-205041/)

Isolated CLI tests cover tampered plans, definitive rejection, interrupted submission, replay and
a second plan for an unresolved offer. They also cover explicit progress read-back independent of
dispatch. The real download and the host's subsequent progress labels remain unverified.
[Pack download workflow](../../liveops/README.md#download-an-installed-packs-update)

## 26 December 2026 standalone native instrument append

The standalone `device plan-insert`, `device apply-insert` and `device verify-insert` commands use
the existing guarded host append used by LiveOps. LiveControl resolves an exact name in the current
Instruments root. LiveOps continues to resolve its own catalogue entries and manage its own attempt ledger.
The standalone write addresses require the updated hook so an older hook cannot dispatch a write whose
attempt the new CLI cannot verify.

The loopback CLI fixture resolved Drift from a second Browser page, rejected a modified or stale plan,
and issued one explicit-track append despite a lost submission reply. Separate read-back checked the
appended device identity and rejected unattempted or replaced devices. It also verified that the host
restored the track's original disarmed state.

The checkout wheel and updated hook also passed on Windows Live 12.4.17 Suite with the existing
AbletonOSC 0.2.0 bundle. The installed CLI planned and appended one default Drift to the empty
`Drift Verify` MIDI track in a saved disposable copy of the audition Set. Separate verification
and device-tree reads confirmed Drift in position 1. A replay was rejected, and independent reads
matched the Bass and Lead Scene 1 notes and loop bounds before and after. The original audition
Set reopened at its saved path with the same SHA-256, both lead clips and the existing Drift patch.
[Local host receipts](../../.local-checks/native-insert-20261226-191855/)

## 25 December 2026 automated Session listening

With Windows Live 12.4.17 Suite and OpenCode 2.4.3, the installed MCP tool
completed one request for Bass Scene 1 in the saved Bass A-B audition Set.
LiveOps copied the Project, bounced the selected slot, recorded the locked WAV
receipt, saved the disposable copy and reopened the original. An independent
AbletonOSC read confirmed the restored absolute Set path, and the original
saved file still matched its initial SHA-256. The published loop contained
170,710 frames at 44.1 kHz. Gemma 4 12B returned a lead suggestion from the WAV.

The checkout tests exercise the dirty-Set stop, restoration before inference,
failure recovery, and MCP path scoping. The listen tool scopes the approved
source folder and output folder through server launch options.
[OpenCode setup](../../sdk/experiments/opencode/README.md#listen-to-the-open-session-from-opencode) ·
[Local test evidence](../../.local-checks/session-listen-dev/)

## 21 December 2026 Arrangement locator add and delete

On Windows Live 12.4.17 Suite, a temporary versioned hook verified
`arrangement add-locator` at beat 12 with Global Launch Quantization set to 1 Bar
and at beat 16 with quantization set to None. Both additions used the stopped
Arrangement insertion position and read back the native cue before naming it.
Deleting the cue at beat 12 left the cue at beat 16 intact. The checkout showed
the same names and beats in the independent inventory. The dry runs left the
inventory unchanged, and requests for an occupied beat, a mismatched name or
an off-bar addition were rejected.

An early exploratory write at beat 12.5 produced a default cue at beat 12,
including with launch quantization disabled. The trial removed that cue and the
shipped guard rejects off-bar additions before dispatch. After the final native
check, the fixture again had no locators, its transport was at beat 4, the
original quantization and installed hook were restored, and its saved Set hash
was unchanged. The isolated wheel repeated the host check through its installed
`livecontrol.exe`. [Checkout transcript](../../.local-checks/arrangement-20261221/arrangement_cue_trial_h.json) ·
[Installed transcript](../../.local-checks/arrangement-20261221/arrangement_cue_installed.json) ·
[Ableton locator reference](https://www.ableton.com/en/manual/arrangement-view/#launching-the-arrangement-with-locators)

## 21 December 2026 unwarped Session placement

On Windows Live 12.4.17 Suite, a disposable Session clip referenced a 96,000-frame
48 kHz WAV with Warp off, starting at sample time zero. Live's native copy
used the Session clip's four-beat length. At the fixture's original 124 BPM,
that would cover about 1.93548 seconds of a 2-second sample. The guarded command
rejected the section before any of its clips were written. At a fixed 120 BPM,
the preview and apply reported four beats and two seconds for the audio clip.
Independent native read-back found the copy at beats 40–44 with Warp off and
the full two-second playback region. The two MIDI clips in the scene occupied
the same planned song range.

The isolated wheel reproduced the result through its installed executable.
The temporary clips were removed and the original tempo, playhead and installed
hook were restored. The disposable saved Set hash matched the baseline.
[Checkout transcript](../../.local-checks/arrangement-20261221/arrangement_unwarped_cli_a.json) ·
[Installed transcript](../../.local-checks/arrangement-20261221/arrangement_unwarped_installed.json) ·
[Live clip placement API](https://docs.cycling74.com/apiref/lom/track/#duplicate_clip_to_arrangement)

## 21 December 2026 Arrangement section duplication

On Windows Live 12.4.17 Suite, a disposable Arrangement contained clips on
three tracks over song beats 0–8. The command rejected an intersecting
destination at beat 4, then previewed and copied the section 0–12 to 40–52.
Independent native read-back found two clips at 40–44 and one at 44–48 on
the original tracks. The remaining four beats stayed empty, and the source
clips were unchanged. The hook verified the copy bounds and the exposed
extended-note fields against the source. The isolated wheel reproduced the
result. The temporary copies were removed, the playhead and original hook
were restored, and the saved Set hash matched.
[Checkout transcript](../../.local-checks/arrangement-20261221/arrangement_section_cli_a.json) ·
[Installed transcript](../../.local-checks/arrangement-20261221/arrangement_section_installed.json)

## 21 December 2026 bounded Arrangement clip move

On Windows Live 12.4.17 Suite, the checkout and isolated wheel each rejected a
move that overlapped the source, then previewed and moved a temporary MIDI clip
from beats 40–44 to 60–64 on its original track. Independent native observation
found exactly one destination clip with a new native ID and the same ten
extended-note records. The temporary source was removed, and the prior clip
at beats 0–4 retained its native ID and notes. The disposable fixture and
installed hook were restored, and the saved Set hash matched.
[Checkout transcript](../../.local-checks/arrangement-20261221/arrangement_move_cli_a.json) ·
[Installed transcript](../../.local-checks/arrangement-20261221/arrangement_move_installed.json)

## 21 December 2026 bounded Arrangement right-edge trim

On Windows Live 12.4.17 Suite, the checkout and isolated wheel each shortened
the same disposable MIDI fixture from beats 40–44 to 40–43. A request for the
original right edge was rejected before dispatch. Preview left the clip intact.
An independent native read confirmed the same clip ID, ten note IDs and all
extended fields, the original loop and marker values, and the new right edge.
One native Undo restored the earlier extent, notes and playback settings in the
installed-wheel test. The temporary clip was removed and the original
playhead and hook were restored. The saved Set hash matched the baseline.
[Checkout transcript](../../.local-checks/arrangement-20261221/arrangement_trim_cli_a.json) ·
[Installed transcript](../../.local-checks/arrangement-20261221/arrangement_trim_installed.json)

## 21 December 2026 in-place Session MIDI transforms

On Windows Live 12.4.17 Suite, the checkout applied all seven transforms to a
temporary copy of a ten-note Session clip. Independent native reads matched
the requested pitch, timing, duration and velocity edits with all ten IDs
and unrelated note fields preserved. The timing comparison allowed one
millionth of a beat for Live’s read-back precision. The source clip was
unchanged and the temporary copy and hook were removed.
[Checkout transcript](../../.local-checks/arrangement-20261221/native_transform_cli_b.json)

The isolated wheel changed velocity from 74 to 66 and onset from beat 0.75
to 0.8125 on note ID 2 in a disposable copy of the expressive Set. A separate
Save As confirmed the same saved pressure controller and all four original
points, including note-relative offsets and values. Duration, probability,
velocity deviation, release velocity, the other nine notes and the other three
clips on the track matched the original. The saved baseline hash matched.
[Installed transcript](../../.local-checks/midi-transform-20261221/native_expression_installed.json) ·
[Saved pressure comparison](../../.local-checks/midi-transform-20261221/saved-expression-compare.json)

## 21 December 2026 Session groove assignment

On Windows Live 12.4.17 Suite, the checkout and isolated wheel read the two Groove Pool entries
in order, previewed and assigned `Swing 16ths 54` to a disposable Session
MIDI clip and restored its original `Swing 16ths 66` assignment. Native reads
verified ten unchanged note records with stable IDs, the same source clip
and unchanged Groove Pool settings. The fixture's Global Groove Amount
was zero, so this check verifies the assignment and stored MIDI.
[Checkout transcript](../../.local-checks/midi-transform-20261221/native_groove_cli_a.json) ·
[Installed transcript](../../.local-checks/midi-transform-20261221/native_groove_installed.json) ·
[Live Groove Pool API](https://docs.cycling74.com/apiref/lom/groovepool/)

## 21 December 2026 guarded Session MIDI capture

On Windows Live 12.4.17 Suite, the checkout and installed wheel rejected the
preview while Live reported an empty Capture MIDI buffer. After the musician
played a phrase on an Axiom Pro 49, the installed wheel verified the stopped
Session with only Drums armed and the empty scene 3 slot highlighted. Apply
created one clip in that slot and Live began playback. The independent read
matched the 22 notes and the 20-beat clip length reported by the capture.

The phrase was saved in a separate disposable Set, and its 22 saved note IDs
matched the independent read. Playback was stopped, Drums was disarmed, and
the original installed hook was restored.
[Apply result](../../.local-checks/midi-transform-20261221/capture-hardware-apply.json) ·
[Independent read](../../.local-checks/midi-transform-20261221/capture-hardware-read.json) ·
[Saved capture](../../.local-checks/midi-transform-20261221/Axiom%20Capture.als) ·
[Ableton Capture MIDI workflow](https://www.ableton.com/en/manual/recording-new-clips/#capturing-midi)

## 21 December 2026 Session MIDI split

On Windows Live 12.4.17 Suite, the checkout split a disposable ten-note
Session clip at beat 2 into scenes 3 and 4. The isolated wheel repeated the
split in scenes 5 and 6. Independent reads found five original note IDs in
each part with matching extended fields and the expected ranges of beats
0–2 and 2–4. The source clip matched its baseline. The hook also refused an
earlier test clip with a clip envelope.

Comparison of the separately saved Set verified that note ID 2 retained all
four pressure points in both left parts with the same note-relative times
and values. The right parts contained the remaining note IDs.
[Checkout transcript](../../.local-checks/midi-transform-20261221/native_split_cli_b.json) ·
[Installed transcript](../../.local-checks/midi-transform-20261221/native_split_installed.json) ·
[Saved pressure comparison](../../.local-checks/midi-transform-20261221/split-saved-expression.json)

## 21 December 2026 notes-only Session MIDI merge

On Windows Live 12.4.17 Suite, the checkout and isolated wheel each appended
two two-beat loops from Drums scenes 3 and 4 into an empty Session slot.
Independent read-back matched the ten readable extended note records at
their intended onsets over a four-beat result. The source clips matched
their baselines, and the temporary merged copy was removed. The notes-only
workflow creates fresh notes from readable MIDI data.
[Checkout transcript](../../.local-checks/midi-transform-20261221/native_merge_cli_a.json) ·
[Installed transcript](../../.local-checks/midi-transform-20261221/native_merge_installed.json)

## 21 December 2026 interior warp marker deletion

On Windows Live 12.4.17 Suite, the checkout and isolated wheel each rejected
deletion of the first and last visible markers on the disposable Session WAV.
They previewed and removed the interior anchor at clip beat 2 and sample time
1 second. The independent inventory showed four surviving visible anchors
at the original beats and sample times, the same source path and the same
start, end and loop markers. The temporary clip was removed.
[Checkout transcript](../../.local-checks/midi-transform-20261221/native_warp_delete_cli_a.json) ·
[Installed transcript](../../.local-checks/midi-transform-20261221/native_warp_delete_installed.json) ·
[Live warp marker API](https://docs.cycling74.com/apiref/lom/clip/#remove_warp_marker)

## 21 December 2026 saved Arrangement fades

The LiveOps checkout and isolated wheel each set a 0.25-second fade-in and
0.75-second fade-out on the unlooped, unwarped audio clip at beats 12–16
on `5-Audio`. Their published Set hashes matched. The source Set retained
its hash. Live 12.4.17 Suite opened the generated copy and saved it again.
The saved round trip retained both requested fade lengths, the song range,
and the relative WAV path.
[Installed result](../../.local-checks/audio-comp-20261221/fade-installed-result.json) ·
[Saved round-trip comparison](../../.local-checks/audio-comp-20261221/fade-roundtrip-result.json)

## 21 December 2026 saved Arrangement sample references

Live 12.4.17 Suite saved separate Session references for a relocated copy
and an amplitude-modified replacement of the test WAV. The checkout
replaced the sample on `5-Audio` at beats 12–16. Live reopened the Set and
reported `Tone Replacement.wav` at the same song and sample bounds.

The isolated wheel also relinked that clip in a separate Project where the
original project-relative WAV was absent. Live reopened the output and
resolved `Relink Copy.wav` inside that Project. The replacement and relocated
files matched the source clip's 96,000 frames at 48 kHz. The exact saved Set
edits replaced the targeted sample reference and preserved the other XML
bytes. [Replacement read](../../.local-checks/audio-comp-20261221/replace-live-read.json) ·
[Relink read](../../.local-checks/audio-comp-20261221/missing-relink/wheel-live-read.json)
## 21 December 2026 saved Arrangement take promotion

In a disposable Project, `liveops set comp` promoted take lane 3 on `5-Audio` at song beats 12–16. The saved edit changed the main clip’s Take ID from 2 to 3 and kept the main clip’s object and marker IDs. The alternate WAV was 96,000 frames at 48 kHz and its unwarped markers were 0–2 seconds. Live 12.4.17 reopened the copy and reported the selected WAV and those exact bounds in the main lane, both neighboring clips, and all three take lanes. The original saved Set and take nodes verified unchanged. An earlier fixture with a four-second out marker on the same two-second WAV is rejected by the command.

The installed wheel produced a byte-identical copy. The evidence is under `.local-checks/audio-comp-20261221/missing-relink` in `comp-final-checkout.json`, `comp-final-wheel.json`, `comp-final-opened.json`, and `comp-final-inventory.json`.

## 21 December 2026 guarded audio Live Clip import

Live 12.4.17 Suite exported and collected `Tone Replacement.alc` into a disposable Browser Place whose path contained spaces. The checkout and the installed wheels independently dropped it into `Audio Import Target`, scene 4. The Set had an expanded group before the target, so Live’s top-level Session UI numbered the target differently from the song track list. The guard resolved the exact track by its visible name and confirmed the empty slot before dispatch.

Both imports returned the collected WAV path, 96,000 frames at 48 kHz, unwarped 0–2 second playback bounds and loop markers, unity clip gain, centered pitch and an empty device chain. A separate verify call returned the same values. Both plans rejected replay. The baseline Set hash was retained and the candidate hook was removed. The receipts are in `.local-checks/audio-comp-20261221/missing-relink` under `audio_alc_guard_e.json` and `audio_alc_guard_installed.json`.

## 21 December 2026 guarded Arrangement volume point

`liveops set volume-point` changed the existing Track Volume point at song beat 8 from a linear gain of 0.75 to 0.25. It preserved the point ID, the anchors at beats 4 and 12, and the outside points at beats 0 and 16. The installed wheel produced a byte-identical Set copy.

Live 12.4.17 reopened the checkout copy. The fader reported about 0.6995 on both outside ranges and 0.5491 near beat 8. A separate temporary override held at 0.35, and seven samples matched the edited lane again after restoring automation. The verification returned transport to its original stopped position and checked the saved hash. The receipts are under `.local-checks/automation-range`.

## 21 December 2026 guarded audio-effect reorder

On Live 12.4.17 Suite, the checkout and installed CLI both moved Utility from position 1 to position 3 on `3-LC Test Signal`, after Auto Filter and Saturator. The hook verified the same device identities in the new order. Independent reads confirmed the new order and the same 12 Utility parameter records. Reapplying the first revision was rejected. A fresh reverse move restored the original order in both runs. The test Set’s saved hash matched and the installed hook was restored. The receipts are `device_move_candidate_a.json` and `device_move_candidate_wheel.json` under `.local-checks/automation-range/LC Automation Fixture`.

## 21 December 2026 saved track reorder

`liveops set track-order` moved the test signal track from position 3 to 4 in a disposable saved Set. A saved XML comparison matched all track nodes byte for byte apart from their order. Live 12.4.17 reopened the copy as `4-LC Test Signal` with input 1, output Main and the original Utility, Auto Filter and Saturator chain. The neighboring track moved to position 3, and the two returns and Main retained their identities in the inventory. The installed wheel produced a byte-identical copy and previewed the resulting automatic names. The evidence is in `.local-checks/automation-range/LC Automation Fixture` in the `track-order-*.json` receipts.

## 21 December 2026 guided Freeze and Bounce verification

Live 12.4.17 Suite froze the disposable Grand Piano track, then used **Bounce Track in Place**. The MIDI source, frozen MIDI and bounced audio were saved separately in the same Project. The source and frozen Set retained the 15-note Session phrase and its Arrangement copy. The checkout and installed `liveops set verify-bounce` returned identical receipts and matched the WAV files byte for byte. The Session render was 352,800 stereo frames and the Arrangement render was 277,699 stereo frames, both 44.1 kHz 32-bit float.

Live reopened the bounced Set. An independent read confirmed the audio in Session scene 1, an Arrangement clip at beats 0–8 and its tail at beats 8–12.594059. The receipts are under `.local-checks/automation-range/LC Automation Fixture` in `delivery-bounce-*.json`.
