# Development roadmap

Roadmap updated 6 December 2026. SDK routes were last checked separately on 1 November 2026.

Use the [local PowerShell checks](../../README.md#local-development-checks) for development and wheel verification. Automatic GitHub Actions runs are paused.

## Current work and next milestones

| Workstream | Current status | Next milestone |
| --- | --- | --- |
| [LiveControl](../../livecontrol/docs/capabilities.md) | `v0.2.0` is tagged. Earlier Live checks covered core Session clip edits and audition, basic track and scene edits, transport and mixer recall. The backend refactor has offline regression coverage and read-only host checks. | Verify writes on the current build in a disposable Set, starting with the 6 December clip-creation safeguards. Then qualify capture diagnosis and the remaining mix operations. [Verification record](../../livecontrol/docs/verification.md) |
| [LiveOps](liveops-proposal.md) | Phases 1 and 2 are implemented. Saved Project and Set inventory and configured library search work offline. | Phase 3 is guided Set lifecycle. Verify New, template, Open, Save, Save As and Save a Copy on disposable fixtures. Live library loads, dependency and archive workflows, and coordinated MCP work follow. |
| [Musical knowledge](../music/roadmap.md) | The modern house bass A/B was verified in Live. Listening preference is still open. | Record the preference and compare timing or accents on one drum voice with the kick held fixed. |
| [Articulation Stepper](../../sdk/max-for-live/articulation-stepper/README.md) | Generated Max for Live MIDI Effect and automated tests are available. Further development is deferred. | Live/Max host and Axiom hardware acceptance remain pending when work resumes. |
| Move | Deferred. | The on-device kit inventory, pad maps, listening comparisons, integrations and handoff remain open when work resumes. |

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
2. **Standalone groove model (planned).** Once more recipes establish the useful controls, design a deterministic two-bar pattern representation with tempo, pad mapping, velocity, swing and a reproducible random seed. Prototype under `sdk/experiments/` and keep demonstration patterns under `examples/`.
3. **MIDI export round trip (verification pending).** LiveControl already exports standard MIDI files from portable note data. Export an existing example, reimport it into Live, and verify duration, timing, note mapping and velocities. Check generated patterns the same way when the groove model is ready. [Delivery workflow](../../livecontrol/README.md#deliver-stems-from-live)
4. **Live Extension (planned).** After checking Suite Beta access and SDK terms, adapt the pattern model to create or modify a selected clip. Work in a disposable Set and verify musical output, undo behavior and clip boundaries.
5. **Interactive device or controller:** use Max for Live for continuous processing, or research controller integration under `sdk/control-surface/`. [Articulation Stepper](../../sdk/max-for-live/articulation-stepper/README.md) has a generated Max for Live MIDI Effect and passing automated tests. Further development is deferred as of 5 December 2026. Live/Max host and Axiom hardware acceptance remain pending.
6. **Move handoff (deferred):** when work resumes, audition the musical idea on Move through supported MIDI or compatible content transfer. Validate the actual route and hardware behavior before documenting it as supported.

Move's [manual](https://www.ableton.com/en/move/manual/) documents MIDI and Control Live Mode. Neither it nor the linked Live SDK documentation establishes a public native Move SDK. Community modifications should be documented separately from Ableton-supported interfaces.

## Design review follow-ups

Reviewed on 6 December 2026. The automated scan reported 23 threshold crossings across 14 functions. The confirmed findings now have fixes and offline regression coverage.

1. **LiveControl clip creation.** LiveControl rechecks Set order and the expected empty clip before inserting notes. Regression tests reorder scenes during read-back or add notes from another editor and verify that LiveControl stops after dispatching only the creation. Disposable Live verification remains pending. [Creation workflow](../../livecontrol/src/livecontrol/session.py) · [Backend contract tests](../../livecontrol/tests/test_backend_contract.py)
2. **LiveOps index ownership.** LiveOps rejects a second config filename that resolves to an owned index. Legacy indexes remain readable, and a matching config can claim ownership during refresh. Tests cover both refresh orders and legacy ownership. [Index ownership](../../liveops/src/liveops/library_index.py) · [Library tests](../../liveops/tests/test_library.py)
3. **LiveOps refresh outcomes.** A handled SQLite failure records an error when the index is writable and preserves the previous snapshot. Fault injection verifies both the terminal status and protection for a newer attempt. [Refresh orchestration](../../liveops/src/liveops/library.py) · [Library tests](../../liveops/tests/test_library.py)
4. **Articulation Stepper SysEx buffering.** The parser limits complete frames to 1,024 bytes and discards oversized or interrupted frames. Simulated host tests cover the size limit, long frames, interleaved real-time messages, and recovery. Max and Live verification remains pending. [MIDI parser](../../sdk/max-for-live/articulation-stepper/articulation_stepper.js) · [Host verification](../../sdk/max-for-live/articulation-stepper/VERIFICATION.md)

Keep the ordered guards and read-back in LiveControl's note shift and playback-region writes together. Those steps preserve observable partial-failure behavior. The review also resolved the [CLI dispatch finding](design.md#initial-triage).

## Related implementation notes

The [LiveOps development proposal](liveops-proposal.md) covers library discovery and loading, Project and Set lifecycle, and potential bridge reuse alongside LiveControl.

The [musical knowledge roadmap](../music/roadmap.md) tracks composition recipes, portable examples and listening experiments. Use it to choose musical work and the [LiveControl capability inventory](../../livecontrol/docs/capabilities.md) to check execution options.

Use [Max for Live and coding boundaries](max-for-live.md) for Live API initialization and target selection, [MIDI routing](../live/midi-control.md) for hardware connections, and [Producer Pal](../integrations/producer-pal.md) for the existing assistant bridge. The [chat review](../research/chat-review-2026-11-01.md) records source and access limits.
