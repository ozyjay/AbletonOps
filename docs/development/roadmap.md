# Development roadmap

Development routes checked 1 November 2026. See the milestones below for project status.

## Development routes

| Route | Intended work | Boundary |
| --- | --- | --- |
| Live Extensions SDK | Generate or transform MIDI clips and automate Set edits | Live 12 Suite Beta 12.4.5+ per Ableton; not Standard, Intro or Lite |
| Max for Live | Explore sequencers and continuous MIDI/audio devices | Separate from the Extensions SDK; confirm installed Live/Max licensing before work |
| Control surfaces | Investigate controller mapping and MIDI Remote Script integration | Research current supported interfaces before choosing an implementation |
| Move integrations | External MIDI and supported preset/Set transfer | Do not assume Live SDKs execute on Move |

The official [Extensions page](https://www.ableton.com/en/live/extensions/) and [FAQ](https://help.ableton.com/hc/en-us/articles/27303428331420-Ableton-Extensions-FAQ) currently require Suite Beta 12.4.5 or later. The FAQ lists Node.js 24.16.0 LTS or higher for development. Recheck these changing requirements when starting. The [SDK entry page](https://ableton.github.io/extensions-sdk/) directs users to the beta program for the SDK and documentation.

Extensions perform discrete operations on a Set; the FAQ excludes continuous real-time audio/MIDI processing, device-chain instruments and timing-critical playback work. It points to Max for Live for performance-oriented devices. This distinction matters when choosing where a groove generator belongs.

## Milestones

1. **Knowledge foundation:** complete an on-device kit inventory, pad maps and repeatable listening comparisons. Keep source dates with every version-sensitive claim.
2. **Standalone groove model:** design a deterministic two-bar pattern representation with tempo, pad mapping, velocity, swing and a reproducible random seed. Prototype under `sdk/experiments/`; keep demonstration patterns under `examples/`.
3. **MIDI export experiment:** generate a standard MIDI file for Live and verify duration, note mapping and velocity by importing it. Test timing bounds, reproducibility and malformed input. Do not claim direct Move MIDI-file import without a separately verified supported route.
4. **Live Extension:** after checking Suite Beta access and SDK terms, adapt the pattern model to create or modify a selected clip. Work in a disposable Set and verify musical output, undo behavior and clip boundaries.
5. **Interactive device or controller:** use Max for Live for continuous processing, or research controller integration under `sdk/control-surface/`. [Articulation Stepper](../../sdk/max-for-live/articulation-stepper/README.md) has a generated Max for Live MIDI Effect and passing automated tests. Further development is deferred as of 5 December 2026. Live/Max host and Axiom hardware acceptance remain pending.
6. **Move handoff:** audition the musical idea on Move through supported MIDI or compatible content transfer. Validate the actual route and hardware behavior before documenting it as supported.

Move's [manual](https://www.ableton.com/en/move/manual/) documents MIDI and Control Live Mode. Neither it nor the linked Live SDK documentation establishes a public native Move SDK. Community modifications should be documented separately from Ableton-supported interfaces.

## Design review follow-ups

Reviewed on 6 December 2026. The automated scan reported 23 threshold crossings across 14 functions. The follow-ups below come from tracing behavior and running focused checks.

1. **High · LiveControl clip creation.** Creation checks track and scene order before creating the clip, then inserts notes using the original positional reference after reading back the empty clip. In the in-memory backend, swapping two scenes as that read returned sent the notes to an existing neighboring clip. Subsequent verification reported failure after the mutation. Recheck the order and expected empty-clip state before dispatching insertion. Report uncertain partial creation when the target changes. Verify with a reorder between the two writes and assert that no insertion is dispatched. [Creation workflow](../../livecontrol/src/livecontrol/session.py#L792-L837) · [Backend contract tests](../../livecontrol/tests/test_backend_contract.py)
2. **Medium · LiveOps index ownership.** Config filenames with the same stem derive the same SQLite path. Refreshing `library.cfg` after `library.toml` with the same root name and a different folder replaced the first config's snapshot. Give each full config filename its own index identity or reject conflicting ownership before a write. Preserve access to existing indexes and verify isolation in both refresh orders. [Index path derivation](../../liveops/src/liveops/library.py#L49-L65) · [Snapshot replacement](../../liveops/src/liveops/library_index.py#L107-L117)
3. **Low · LiveOps refresh outcomes.** The refresh workflow records Ctrl+C but lets a handled SQLite staging failure leave the persisted attempt at `scanning`. Fault injection through the CLI confirmed that the previous snapshot survived as stale while the attempt had no terminal status. Record a failed outcome when the index remains writable, preserving the original error and the attempt-token check. Verify that search retains the previous snapshot and that a superseded attempt cannot overwrite a newer outcome. [Refresh orchestration](../../liveops/src/liveops/library.py#L85-L109) · [Attempt finalization](../../liveops/src/liveops/library_index.py#L132-L148)
4. **Low · Articulation Stepper SysEx buffering.** The MIDI parser retains the entire frame until its terminating byte and emits it in one loop. In the simulated Max host, a 64 KiB payload remained buffered and caused 65,538 outlet calls on termination. Keep buffering bounded or forward incrementally if the host supports it. Verify ordinary messages, interleaved real-time bytes, interrupted frames, and large frames in the simulator, then check SysEx behavior in Max and Live. [MIDI parser](../../sdk/max-for-live/articulation-stepper/articulation_stepper.js#L86-L108) · [Host verification](../../sdk/max-for-live/articulation-stepper/VERIFICATION.md)

Keep the ordered guards and read-back in LiveControl's note shift and playback-region writes together. Those steps preserve observable partial-failure behavior. The existing [CLI dispatch follow-up](design.md#initial-triage) still applies.

## Related implementation notes

The [LiveOps development proposal](liveops-proposal.md) covers library discovery and loading, Project and Set lifecycle, and potential bridge reuse alongside LiveControl.

The [musical knowledge roadmap](../music/roadmap.md) tracks composition recipes, portable examples and listening experiments. Use it to choose musical work and the [LiveControl capability inventory](../../livecontrol/docs/capabilities.md) to check execution options.

Use [Max for Live and coding boundaries](max-for-live.md) for Live API initialization and target selection, [MIDI routing](../live/midi-control.md) for hardware connections, and [Producer Pal](../integrations/producer-pal.md) for the existing assistant bridge. The [chat review](../research/chat-review-2026-11-01.md) records source and access limits.
