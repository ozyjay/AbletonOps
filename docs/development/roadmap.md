# Development roadmap

See the [small-model music production proposal](agentic-music-production.md) for the Scene 1 variation investigation, supervised execution gaps and competency tests. The [Phase 1 benchmark](agent-competency-benchmark.md) froze the reference before the guidance, validation, deterministic fill and supervised MCP changes. See [restricted client results](../../sdk/experiments/opencode/README.md) for the remaining reporting and qualification gaps. The shell/file route has replay evidence only.

The [multi-model qualification proposal](multi-model-qualification.md) defines the evidence needed for model comparison, hardware tuning and production qualification. The [ordered implementation plan](multi-model-qualification-plan.md) starts with a pinned E4B/E2B screening pair on Condition G.

Roadmap updated 11 December 2026. Live Extensions SDK access was rechecked on 9 December 2026.

Use the [local PowerShell checks](../../README.md#local-development-checks) for development and wheel verification. Automatic GitHub Actions runs are paused.

## CLI refactor checklist · 12 December 2026

- [x] Record the `39ef16a` parser, installed wheel and simulated agent baselines.
- [x] Fix Save As replay and interruption handling, warped placement verification, MIDI round trips and invalid WAV metadata.
- [x] Split both dispatchers, preserve existing flags and add offline timing operations.
- [x] Isolate optional LiveControl integration and check standalone and mixed-version installations.
- [x] Restrict MCP discovery and execution, benchmark typed requests and qualify supervised OpenCode inspection and preview.
- [x] Run checkout and installed tests and verify the disposable Live copy and Save As. [Verification evidence](../../livecontrol/docs/verification.md#12-december-2026-cli-refactor)

These are checkout changes. For the next release, publish the integration-capable LiveControl before the dependent LiveOps build. Re-stage the hook for scene placement. Keep OpenCode in read or preview mode. The CLI refactor leaves Browser discovery and guarded resource loading on their existing roadmap.

## Current work and next milestones

| Workstream | Current status | Next milestone |
| --- | --- | --- |
| [LiveControl](../../livecontrol/docs/capabilities.md) | `livecontrol-v0.3.0` is tagged and includes the optional Remote Script hook. Live verified in-place MIDI editing with saved per-note pressure, MIDI and warped audio scene placement, a bounded Session volume edit, take-lane and group inspection, and warp marker editing. Guided comping, fade editing and missing-media relinking passed in disposable projects. | See the [capability inventory](../../livecontrol/docs/capabilities.md#capability-inventory), including [Browser discovery qualification before guarded loading](../../livecontrol/docs/capabilities.md#browser-discovery-and-device-resolution). |
| [LiveOps](liveops-proposal.md) | Verified the full MCP workflow through Open, indexed WAV import, a 28-note MIDI edit, Save As and reopen. A competing request returned busy during reopen, and stale Set references were rejected. The Main WAV rendered through MCP matched the CLI reference PCM. Explicit discard during an in-app Open preserved both Set hashes. Live checks also passed for in-place Save, `Fix 64` preset load, Ozone Imager VST3 restore and collected-media playback with the fallback unavailable. | [Browser catalogue and offline search in shared roadmap phase 3, followed by qualified load routes in phase 4](liveops-proposal.md#proposed-browser-catalogue-and-load-workflow). |
| [Musical knowledge](../music/roadmap.md) | Six Session comparisons passed clip-switch and meter checks in Live and received listener approval. The 16-bar house Arrangement, five locators and aligned stems were verified. The listener approved the final Main WAV and liked both RMS-matched bass release settings. | — |
| Live Extensions SDK | Deferred until 2027. Portable Node.js and npm are verified. | Confirm beta access and SDK terms when work resumes, then qualify the selected-clip prototype. |
| [Articulation Stepper](../../sdk/max-for-live/articulation-stepper/README.md) | Generated Max for Live MIDI Effect and automated tests are available. Further development is deferred. | Live/Max host and Axiom hardware acceptance remain pending when work resumes. |
| Move | Deferred. | The on-device kit inventory, pad maps, listening comparisons, integrations and handoff remain open when work resumes. |

## Environment discovery and resource resolution

**Status:** LiveControl's bounded probe now has paginated Instruments and Plug-ins observations and exact item resolution.
LiveOps can refresh those scopes into its existing index and search the committed snapshots offline. The
[disposable host checks](../../livecontrol/docs/verification.md#20-december-2026-browser-host-and-runtime-discovery)
record the tested layout, Set switch and source-change behavior. The [acceptance gates](liveops-proposal.md#environment-discovery-and-resource-resolution-roadmap) are the shared design contract.

| Phase | Owner | Milestone |
| --- | --- | --- |
| 1. Host feasibility | LiveControl | Windows Live 12.4.17 matched the installed Beat Tools folders. The Packs UI listed a Granulator III update. The probe reported the local branch and left update availability unresolved. [Pack check](../../livecontrol/docs/verification.md#26-december-2026-read-only-pack-discovery) |
| 2. Runtime discovery | LiveControl | Bounded pagination and exact session-scoped resolution for Instruments, Plug-ins and Packs. The installed Packs check completed 77 entries across five pages and matched both sampled branches. [Pack check](../../livecontrol/docs/verification.md#26-december-2026-read-only-pack-discovery) |
| 3. Catalogue integration | LiveOps | Config-owned SQLite Browser snapshots, freshness, offline search and verified links to indexed files. A layout without explicit plug-in formats preserves the preceding snapshot as stale. [Catalogue checks](liveops-lifecycle-verification.md#20-december-2026-browser-catalogue) |
| 4. Guarded loading | Both | Qualified Analog insertion and exact Browser appends for one preset, one rack, VST2, VST3 and the built-in Max Audio Effect. [Installed host checks](../../livecontrol/docs/verification.md#20-december-2026-guarded-browser-appends) |
| 5. Local agent integration | LiveOps | OpenCode completed native Analog and Browser Deep Bass previews, separate approved applies, and independent read-back. [Host runs](../../sdk/experiments/README.md#browser-agent-handoff) |
| 6. Musical knowledge | LiveOps / musical knowledge | Curated suitability, favourites and audition provenance are linked to durable IDs. The Drift recommendation resolved in Live and the saved A/B audio was rechecked. [Drift audition](../music/recipes/house-arrangement.md#release-comparison) |

The guarded Live Clip route uses a prepared Windows Browser-to-Session drop. MIDI verification
checks the notes and top-level rack. Audio verification checks the indexed Live Clip, its collected
WAV, and the clip in the planned Session slot.
[Live Clip workflow](../../liveops/README.md#import-a-midi-or-audio-live-clip)

The named-track stem export now publishes a verified directory from one selected-track render.
The disposable 12.4.17 Suite fixture passed dry and return-enabled waveform checks over the
same range. [Stem workflow](../../liveops/README.md#export-named-stems) ·
[Host checks](../../livecontrol/docs/verification.md#21-december-2026-guarded-named-track-stems)

The [LiveControl delivery order](../../livecontrol/docs/capabilities.md#delivery-order) links
the verified LiveOps and LiveControl workflows across all seven areas.

Start with native instruments/effects, recognised VST3/VST2 plug-ins, presets and racks. Packs and Max for Live follow where qualified; vendor-specific libraries are deferred. Browser visibility, local installation, current resolvability and verified loads are distinct observations. The existing [LiveControl capability inventory](../../livecontrol/docs/capabilities.md#browser-discovery-and-device-resolution) owns runtime details; LiveOps owns the durable catalogue and orchestration.

## Development routes

| Route | Intended work | Boundary |
| --- | --- | --- |
| Live Extensions SDK | Generate or transform MIDI clips and automate Set edits | Live 12 Suite Beta 12.4.5+ per Ableton; not Standard, Intro or Lite |
| Max for Live | Explore sequencers and continuous MIDI/audio devices | Separate from the Extensions SDK; confirm installed Live/Max licensing before work |
| Control surfaces | Investigate controller mapping and MIDI Remote Script integration | Research current supported interfaces before choosing an implementation |
| Move integrations | Deferred. External MIDI and supported preset/Set transfer remain future work. | Do not assume Live SDKs execute on Move |

The official [Extensions page](https://www.ableton.com/en/live/extensions/) and [FAQ](https://help.ableton.com/hc/en-us/articles/27303428331420-Ableton-Extensions-FAQ) currently require Suite Beta 12.4.5 or later. The FAQ lists Node.js 24.16.0 LTS or higher for development. Recheck these changing requirements when starting. The [SDK entry page](https://ableton.github.io/extensions-sdk/) directs users to the beta program for the SDK and documentation.

Extensions perform discrete operations on a Set; the FAQ excludes continuous real-time audio/MIDI processing, device-chain instruments and timing-critical playback work. It points to Max for Live for performance-oriented devices. This distinction matters when choosing where a groove generator belongs.

## Milestones

1. **Knowledge foundation:** continue repeatable listening comparisons in Live. The Move kit inventory, pad maps and on-device listening comparisons are deferred. Keep source dates with every version-sensitive claim.
2. **Standalone groove model (prototype verified).** The two-bar house generator has tempo, configurable pads, swung ghost hats and seeded velocity variation. Bounds, polyphony and repeatability passed offline checks. The straight and swung clips switched successfully in Live, and the listener approved the comparison. [Prototype](../../sdk/experiments/README.md)
3. **MIDI export round trip (verified with manual length restoration).** The exported notes reimported with matching timing, pitches and velocities. Live shortened the eight-beat file to a four-beat clip. The rebuilt CLI verified restoring both bounds together on a fresh four-beat copy. [Verification record](../../livecontrol/docs/verification.md#6-december-2026-midi-export-and-live-reimport)
4. **Live Extension (deferred until 2027).** The 9 December check verified portable Node.js 24.23.0 and npm in `.local-checks/live-extensions-runtime-24.23.0` against the published Windows archive checksum. The Live Suite Beta and SDK download links both led to Centercode sign-in. When work resumes, confirm beta access and SDK terms, then adapt the pattern model to create or modify a selected clip. Work in a disposable Set and verify musical output, undo behavior and clip boundaries. [SDK access](https://ableton.github.io/extensions-sdk/) · [Node.js release](https://nodejs.org/en/blog/release/v24.23.0)
5. **Interactive device or controller:** use Max for Live for continuous processing, or research controller integration under `sdk/control-surface/`. [Articulation Stepper](../../sdk/max-for-live/articulation-stepper/README.md) has a generated Max for Live MIDI Effect and passing automated tests. Further development is deferred as of 5 December 2026. Live/Max host and Axiom hardware acceptance remain pending.
6. **Move handoff (deferred):** when work resumes, audition the musical idea on Move through supported MIDI or compatible content transfer. Validate the actual route and hardware behavior before documenting it as supported.

Move's [manual](https://www.ableton.com/en/move/manual/) documents MIDI and Control Live Mode. Neither it nor the linked Live SDK documentation establishes a public native Move SDK. Community modifications should be documented separately from Ableton-supported interfaces.

## Design review follow-ups

Reviewed on 6 December 2026. The automated scan reported 23 threshold crossings across 14 functions. The confirmed findings now have fixes and offline regression coverage.

1. **LiveControl clip creation.** LiveControl rechecks Set order and the expected empty clip before inserting notes. Regression tests reorder scenes during read-back or add notes from another editor and verify that LiveControl stops after dispatching only the creation. Basic creation and occupied-slot rejection passed in Live. Mid-create scene reorder and concurrent insertion were exercised offline. [Creation workflow](../../livecontrol/src/livecontrol/session.py) · [Backend contract tests](../../livecontrol/tests/test_backend_contract.py)
2. **LiveOps index ownership.** LiveOps rejects a second config filename that resolves to an owned index. Legacy indexes remain readable, and a matching config can claim ownership during refresh. Tests cover both refresh orders and legacy ownership. [Index ownership](../../liveops/src/liveops/library_index.py) · [Library tests](../../liveops/tests/test_library.py)
3. **LiveOps refresh outcomes.** A handled SQLite failure records an error when the index is writable and preserves the previous snapshot. Fault injection verifies both the terminal status and protection for a newer attempt. [Refresh orchestration](../../liveops/src/liveops/library.py) · [Library tests](../../liveops/tests/test_library.py)
4. **Articulation Stepper SysEx buffering.** The parser limits complete frames to 1,024 bytes and discards oversized or interrupted frames. Simulated host tests cover the size limit, long frames, interleaved real-time messages, and recovery. Max and Live verification remains pending. [MIDI parser](../../sdk/max-for-live/articulation-stepper/articulation_stepper.js) · [Host verification](../../sdk/max-for-live/articulation-stepper/VERIFICATION.md)

Keep the ordered guards and read-back in LiveControl's note shift and playback-region writes together. Those steps preserve observable partial-failure behavior. The review also resolved the [CLI dispatch finding](design.md#initial-triage).

## Related implementation notes

The [LiveOps development proposal](liveops-proposal.md) covers library discovery and loading, Project and Set lifecycle, and potential bridge reuse alongside LiveControl.

The [LiveOps render command proposal](liveops-proposal.md#proposed-liveops-render-command) specifies CLI-driven Main WAV export, output verification and its Live fixture acceptance checks.

The [musical knowledge roadmap](../music/roadmap.md) tracks composition recipes, portable examples and listening experiments. Use it to choose musical work and the [LiveControl capability inventory](../../livecontrol/docs/capabilities.md) to check execution options.

Use [Max for Live and coding boundaries](max-for-live.md) for Live API initialization and target selection, [MIDI routing](../live/midi-control.md) for hardware connections, and [Producer Pal](../integrations/producer-pal.md) for the existing assistant bridge. The [chat review](../research/chat-review-2026-11-01.md) records source and access limits.
