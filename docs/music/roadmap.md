# Musical knowledge roadmap

Keep compositional guidance and examples in AbletonOps. Run portable note transformations and supported Set operations through LiveControl. Use the [development roadmap](../development/roadmap.md) and [LiveControl capability roadmap](../../livecontrol/docs/capabilities.md) for new execution requirements.

| Order | Work | Acceptance |
| --- | --- | --- |
| 1 | Record the listener's preference for the [modern house bass A/B](recipes/modern-house-bass.md), then compare timing or accents on one drum voice. | The bass A/B was verified in Live at 124 BPM with 909 Core Kit and Drift. For the drum comparison, preserve the kick and report exactly which events changed. |
| 2 | Add harmony and motif recipes with original two- or four-bar examples. | Compare two voicings of the same progression and two variants of one motif. Document chord spelling, common tones or contour, and confirm which changes the listener hears. |
| 3 | Describe a Session-to-Arrangement workflow and one sound design and mixing experiment. | Produce a phrase and layer map with section starts and one level-matched listening comparison. Use the Live UI for Arrangement placement. Check each device or mixer operation's available range and host evidence before scripting changes. |
| 4 | Add deterministic pattern generation once repeated recipes establish the required controls. | State the meter, pulse, anchors, parameter bounds and seed. Identical inputs produce identical note data. Test note bounds, intended polyphony, pad mapping, and at least one different seed. Use descriptive metrics such as event count or onset overlap. |
| 5 | Extend the recipe format to a second style selected from listening references. | Document the style's pulse, rhythmic anchors, bass and harmony roles, phrase behavior and source checks. Supply one original example and describe which choices are flexible. |

For MIDI file delivery, exercise `delivery export-midi` and reimport the result to check content and timing. For groove assignment, extended-note editing, arrangement placement or rendering, track separate operation-specific acceptance in the relevant LiveControl or SDK roadmap.

Move work is deferred, including the on-device kit inventory, pad maps, listening comparisons and handoff. When it resumes, qualify the transfer method against the actual hardware and firmware.
