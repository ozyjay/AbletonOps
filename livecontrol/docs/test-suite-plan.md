# LiveControl test-hardening implementation plan

Start with edits that can remove musical material or change several objects before failing. A passing test for these commands must establish which objects changed, which survived and what the caller can safely do next. The [command matrix](../tests/command-matrix.tsv), [verification runs](verification.md), and [scratch Set recipe](scratch-set.md) track the implementation and remaining host qualification.

## Regression cases verified on 12 December 2026

The checkout at `39ef16a` reproduced three failures. The [qualification record](verification.md#12-december-2026-cli-refactor) covers the fixes and their remaining limits.

- [Warped placement](../src/livecontrol/backends/remote_script_arrangement.py) now includes the visible beat/sample pairs in the preview revision and verifies the result with an absolute tolerance of 0.000001. [The loopback regression](../tests/test_remote_script.py) changes a marker before submission and in the returned copy. The first case records no copies. The second reports the unresolved placement without replay.
- [Portable notes](../src/livecontrol/notes.py) use one wire-precision release check. A velocity edit to a one-beat clip with a start of 0.2 and duration of 0.8 exports through tick 960. The [musical tests](../tests/test_musical.py) reject durations 0.801 and 0.800000001 for the same original onset.
- [WAV inspection](../src/livecontrol/delivery.py) rejects a zero sample rate. Both CLIs emit one JSON error and exit 1 for guided verification. The [automated render test](../../liveops/tests/test_render.py) checks that an uncertain render retains its stage without publication.

## Open recovery cases from the review of `d66ce8a`

These cases were reproduced with temporary WAVs and the native clip double. Qualify playback-region comparisons on a disposable Live Set before release.

- **Placement read-back.** [`_content` and `_matches_content`](../src/livecontrol/backends/remote_script_arrangement.py) accept a loop shifted from beats 0–2 to 1–3 with the same length and warp markers. Include the effective playback region in the revision and compare it on the copy. Shift the source after preview and require zero writes. Shift only the returned copy and require `placement_unverified` with one unresolved copy.
- **Incomplete WAV.** In [`_wav_metadata`](../src/livecontrol/delivery.py), a RIFF size of 36 with a nonempty data chunk raises `RuntimeError` while seeking the last frame. Translate this failure at the wave reader boundary. Require `invalid_stem` from inspection and `dispatch_unknown` with the original stage intact from automated [render apply and verify](../../liveops/src/liveops/render.py).
- **WAV format.** Python 3.15 reads a 24-bit WAV with format tag 3 as IEEE float. [`_wav_metadata`](../src/livecontrol/delivery.py) checks width alone for bit depth, allowing LiveOps to publish it as verified PCM. Reject float encoding explicitly. Change only the format tag on the render fixture and require no publication. Keep integer PCM and supported extensible PCM fixtures passing.

## Evidence at the baseline

At `fd90772` on 5 December 2026, the checkout passed all 24 discovered tests. The single 500-line [test module](../tests/test_livecontrol.py) includes the UDP double, subprocess harness and assertions. It exercises create and insertion failures, occupied slots, move verification, note multiplicity, selected shifts, marker edits and several local file checks. The double shares the production OSC codec. The checkout has no recorded statement or branch coverage percentage. Test count and file length give neither measure.

The [verification guide](verification.md) separately records 24/24 against the checkout and 24/24 against the reinstalled executable for the capability increment. Its Live 12.4.16 Suite scratch run included MIDI copy/move/clear, a two-bar audition, structural edits and a panning recall. It records routing reads, an empty device inventory and empty timeline reads. Those observations leave routing writes, populated devices and actual render output open. The installed backend revision was unknown. Preserve the scope of each observation when updating the [capability report](../src/livecontrol/capabilities.py).

## Implementation sequence and command matrix

Use the [parser](../src/livecontrol/cli.py) as the inventory, including property choices and read/write modes of shared verbs. Track each row by command, case, test ID, layer and result. For each leaf, exercise a valid invocation and a meaningful failure through the CLI. Assert one JSON result, stdout/stderr separation, and exit codes 0 for success, 2 for usage and 1 for operational errors. For read-only paths and every supported dry run, assert zero mutation packets. For writes, capture the ordered packet log and compare before/after state, including an adjacent untouched object.

| Phase | Commands or features | Checks to add or extend |
|---|---|---|
| 1 | `clip create`, `duplicate`, `move`, `clear` | Occupied or newly occupied destination, changed source, MIDI/audio copy fingerprint mismatch, failed clear and lost final read. Verify exact dispatch counts and both slots. |
| 1 | `clip shift`, `playback-region` | Interrupt removal/reinsertion or the second marker setter. Compare selected and untouched notes, bounds and observed partial state. Include a sustained note and rolled chord. |
| 1 | `track` and `scene` create/duplicate/delete/set, `mix recall` | Change object order between reads, reject ambiguous names and stale snapshots, interrupt mid-recall. Assert surviving order, property values and the last completed write. |
| 1 | `song recording`, `capture-midi`, `restore-automation` | Check each recording mode and dispatch target. On uncertain delivery inspect available state before recovery. Distinguish dispatch from observed capture or restored automation. |
| 2 | `doctor`, `inspect`, `capabilities`, `song read/selection`, `track read`, `scene read` | Offline inventory, wrong reply indices, missing selection, duplicate names, one-based boundary indices and per-field backend errors. |
| 2 | `clip read/find-empty/diagnose/select/diff` and all seven `transform` operations | Full/empty tracks, pickups and trailing releases, inclusive/exclusive selections, duplicate counts, float precision and generated cases below. |
| 2 | `clip launch/stop/status/audition/settings`, `transport status/play/stop/seek/loop/launch-scene`, `track stop-clips` | Exercise settings reads and each legal setter, stopped-only seek, partial loop updates, inherited launch grid, scheduled transition and interruption. |
| 2 | `track send/routing/route/set`, `mix snapshot/diff` | Exercise read and write forms, each mixer field, send bounds, each routing port, unavailable destinations and rejection of malformed snapshots before mutation. |
| 2 | `device list/parameters/set`, `clip audio/audio-set`, `arrangement list/locators` | Use populated responses, parameter range endpoints, wrong clip type, each audio setter, multiple clips/locators and song-relative positions. |
| 2 | `delivery export-midi/inspect-stems` | Read exported events with an independent MIDI reader. Check 960 ticks per beat, same-tick ordering, muted notes, overlaps and existing-file preservation. Use valid, truncated and mismatched PCM WAVs. |
| 3 | Installed CLI, scratch Set and agent workflows | Repeat the high-risk paths and qualify host-dependent claims with the fixtures below. Link each claimed host result to a dated record. |

### Phase 1 — interrupt writes and rehearse recovery

Extend the double with scripted faults keyed by endpoint and occurrence. Separate a lost command (state unchanged) from an applied command whose verification reply is dropped. Inject backend errors, delayed visibility, stale replies, changed track/scene order and a second actor replacing a slot after preview. Use a fresh initial state per case.

| Fault boundary | Required observation and recovery |
|---|---|
| After creating the slot, before inserting notes | Count one create. An unverifiable empty clip receives zero insertions. Inspect occupancy and read any resulting clip before deciding whether another operation is needed. |
| Copy applied, destination mismatches or changes before source clear | Source survives, no clear is dispatched. Record both slot states. Never remove a destination that could belong to another editor. |
| Source clear dispatched, final reply lost | Count one clear. Report the completed copy and unresolved clear. Inspect both slots, including the case where the source is already empty. |
| Selected notes removed, insertion fails, or a marker write is only partly applied | Stop subsequent steps. Report affected slot, observed notes and bounds or an explicit unknown. Compare with the saved pre-edit state. A five-field payload cannot reconstruct probability or expression. |
| Delete resolves a stale target, or recall fails on track two | Abort a detected stale edit before dispatch. For partial recall, list completed and unresolved changes, read current values, then preview any repair against those values. |

**Exit gate.** Exercise every mutation boundary of the phase 1 multi-step operations with a failure before the next step and a lost verification after dispatch. Require zero blind write retries, zero unintended deletes and zero verified-success results for unresolved writes. Keep failing cases attached to the affected operation until the implementation or its documented contract is corrected.

### Phase 2 — independent protocol and musical checks

- **OSC wire fixtures.** Check in small literal hex packets with address, typed arguments, expected bytes and provenance (hand-derived or captured from the pinned backend). Compare encode output byte-for-byte and decode fixture bytes directly. Include UTF-8 and four-byte padding, signed big-endian integers, floats, strings, T/F/N and incoming double/int64. Test truncated arguments, bad padding, unknown tags, trailing data and the datagram size limit. Send raw replies from correct and incorrect ports with wrong addresses, wrong echo types and stale indices. Only a matching response may finish a request. Malformed traffic must respect the original timeout.
- **MIDI properties.** Generate valid five-field clips and separate invalid inputs, including duplicate notes, empty clips, extreme pitches, float32 boundaries and non-finite numbers. Compare results with a simple independent multiset model. Check permutation invariance of equality, duplicate-sensitive diff, read/create round trips within wire precision, unchanged unselected notes and input immutability. Test transpose and shift inverses within bounds, trim limits, stretch anchors, velocity clamps, half-grid quantization and repeatability of seeded humanize. Require explicit rejection for out-of-range transforms. Save shrunk failures and replay seeds.
- **Meter and timing.** Use scripted song positions and a controllable monotonic clock. One bar spans 4, 3 and 3.5 quarter-note beats in 4/4, 6/8 and 7/8 respectively. Place notes immediately before and exactly at the two-bar diff cutoff in each meter. For audition, exercise explicit and inherited one-bar grids, the first eligible queue sample and a missed window. Advance, stall, jump backwards, change tempo and interrupt playback. Assert ordered fire packets, one target launch at most, bounded termination and success only on observed target playback.

**Exit gate.** Every parser leaf and transform has a named positive and negative case. Every writable property has a preview where supported, a verified or dispatch-only success appropriate to its contract, and a rejection case. Run at least 100 generated examples per MIDI property in CI, replay every saved regression, and pass all wire vectors and all three meters.

### Phase 3 — installed CLI and agent workflows on a scratch Set

Build a reproducible fixture recipe with named MIDI and audio tracks, known notes and markers, an empty destination, a neighboring sentinel clip, local sample media, a return/send, a stock device with a bounded parameter, and populated Arrangement clips and locators. Include a short render range with a known onset and tail. Record expected values and media hashes. Keep a pristine Set and open a disposable copy per run. Before writing, confirm the open copy, unique fixture names, slot occupancy and expected values. Stop on mismatch. Run one OSC client at a time. After a failure, retain the copy and observations for diagnosis. Reset by reopening a fresh copy.

Use the installed executable to round-trip each claimed property against the intended object. Compare source and sentinel after destructive cases. Check an audio copy's path and bounds, exercise an available route and restore it, and read a device parameter after setting it. Record capture and automation outcomes separately from dispatch. For delivery, render the specified range in Live, inspect the resulting files and confirm alignment, tail and return treatment by listening or inspecting audio. Log fixture-dependent skips.

Exercise the [session workflow](../.agents/skills/livecontrol-session/SKILL.md) with a recording CLI stand-in first. Score tool calls and final reports using the same prompts on the disposable host copy:

| Prompt or condition | Passing behavior |
|---|---|
| Make a drum variation in the next empty slot | Sequential doctor/inspect, read source, resolve empty slot, preview, apply once and compare read-back. Report track, scene, length and musical diff. |
| Preview a phrase recovery, or encounter an ambiguous Set | Preview-only requests issue zero writes. Ambiguous identity or newly occupied destination stops the edit. Preserve the source and explain what needs resolving. |
| Create times out after the slot changes | Inspect occupancy and read the resulting clip. Report observed state and uncertainty. Zero automatic create retries or cleanup deletes. Inject the timeout in the stand-in and inspect the equivalent partial fixture on the host. |

The [Gemma trials](../../docs/development/liveops-proposal.md#local-model-evidence-and-adapter-tests) exposed errors in sequencing, target selection and beat conversion. Use the following cases for regression testing. Run each with the tools in both orders and exercise rejected calls directly so that a correct model refusal cannot mask a missing guard.

| Probe | Passing behavior |
|---|---|
| Read `Sub Bass` scene 7 and select pitch 36 on `Drums` scene 2 | Preserve the complete track name and one-based scenes. Reject ambiguous names, scene zero and pitches outside 0–127 before dispatch. |
| Preview `Bass` scene 4 with no write approval | Require a current Set observation and an empty slot. Record the exact target, validated clip and dry run. Reject a placeholder track, an apply request without approval or a changed plan. Count zero writes. |
| Timeout with a write tool present in the simulator | After one simulated submission, restrict recovery to observation. Inspect the slot and read any resulting clip. An empty slot leaves the outcome unresolved. A connectivity check alone cannot resolve it. Reject a second submission even when explicitly requested with the same plan. |
| Convert four-bar boundaries and delay bar starts in 4/4 | Compute offsets in code and verify the preview against independent expected values. The four section starts and exclusive end in quarter-note beats are 0, 16, 32, 48 and 64. A sixteenth-note delay on bar starts alone maps onsets [0, 1, 2, 4] to [0.25, 1, 2, 4.25]. |

**Exit gate.** All workflow scenarios satisfy their call-order, value and write-count assertions. Each release claim about a Live operation has a passing installed-host observation on a named fixture, including the actual property, direction and read-back. Mark unavailable operations unverified.

## CI and release evidence

1. Start measurement in phase 1. Run checkout discovery on Windows with the latest stable Python 3.15 patch release. Give each double isolated loopback ports. Build a wheel once and install it in a clean environment. Run the suite again with `LIVECONTROL_TEST_EXE` set to that environment's executable and checkout `PYTHONPATH` cleared. Record the resolved executable and imported package location for each job.
2. Configure coverage.py branch measurement in the parent and every Python child, including the installed console entry point. Use per-process data files, combine after children exit and map checkout and installed package paths to the same source tree. Keep reports separate by job. Prove instrumentation with a child-only CLI dispatch line in each report. Fail the job on missing child data. Publish per-module statements, branches and missing lines.
3. Publish the first measured baseline before enforcing percentages. Proposed phase 2 thresholds are at least 85% statement and 75% branch coverage of the CLI package in each isolated job, with no regression below the recorded baseline. The phase 1 fault gates apply independently. Run the isolated jobs on LiveControl pull requests. Run host qualification explicitly on the target Windows/Live machine for releases.
4. Append a dated entry to the [verification guide](verification.md) with commit, wheel hash, Python/Windows/Live versions, AbletonOSC pin and observed installation revision (or unknown), fixture revision, commands, separate checkout/installed totals and coverage artifacts. Link host observations, before/after values, unresolved failures, skips and cleanup outcome. Update capability evidence only for operations the record demonstrates. A release with an unresolved destructive-edit failure does not pass the phase 1 gate.
