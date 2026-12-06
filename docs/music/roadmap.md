# Musical knowledge roadmap

Keep compositional guidance and examples in AbletonOps. Run portable note transformations and supported Set operations through LiveControl. Use the [development roadmap](../development/roadmap.md) and [LiveControl capability roadmap](../../livecontrol/docs/capabilities.md) for new execution requirements.

| Order | Work | Acceptance |
| --- | --- | --- |
| 1 | Audition the [modern house bass and hat comparisons](recipes/modern-house-bass.md). | The bass A/B was verified in Live at 124 BPM with 909 Core Kit and Drift. The alternate hat pattern preserves the kick and changes four velocities. Both listening preferences are open. |
| 2 | Audition the [harmony and motif comparisons](recipes/harmony-motif.md). | Original two-bar examples and their chord spellings and contour are documented. Confirm which changes the listener hears. |
| 3 | Run the [Session-to-Arrangement exercise](recipes/house-arrangement.md). | The 16-bar section map, level-matched release procedure and validated four-track MIDI fixture are ready. Place the layers in Live, verify the locators and record the listening result. |
| 4 | Audition the [deterministic two-bar house prototype](../../sdk/experiments/README.md). | Offline checks covered 28 events, timing and velocity bounds, two-voice polyphony, pad mapping, and a seed change. Compare the straight and swung examples in Live. |
| 5 | Audition the [UK garage two-step comparison](recipes/uk-garage-two-step.md). | The second-style recipe, recording references, original drum, bass and chord files, and offline MIDI verification are available. Record the hat timing preference after audition. |

The scratch MIDI export and Live reimport preserved the audible notes. Check trailing silence and loop duration on import and restore the intended bounds if Live shortens the clip. [Round-trip verification](../../livecontrol/docs/verification.md#6-december-2026-midi-export-and-live-reimport) For groove assignment, extended-note editing, arrangement placement or rendering, track separate operation-specific acceptance in the relevant LiveControl or SDK roadmap.

Move work is deferred, including the on-device kit inventory, pad maps, listening comparisons and handoff. When it resumes, qualify the transfer method against the actual hardware and firmware.
