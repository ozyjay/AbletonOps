# Musical knowledge roadmap

Keep compositional guidance and examples in AbletonOps. Run portable note transformations and supported Set operations through LiveControl. Use the [development roadmap](../development/roadmap.md) and [LiveControl capability roadmap](../../livecontrol/docs/capabilities.md) for new execution requirements.

| Order | Work | Acceptance |
| --- | --- | --- |
| 1 | Audition the [modern house bass and hat comparisons](recipes/modern-house-bass.md). | Complete. Live verified both comparisons at 124 BPM with 909 Core Kit and Drift. The listener approved both comparisons. |
| 2 | Audition the [harmony and motif comparisons](recipes/harmony-motif.md). | Complete. Both Live clip switches passed on the same piano patch, and the listener approved both comparisons. |
| 3 | Run the [Session-to-Arrangement exercise](recipes/house-arrangement.md). | Complete. The four clip spans, notes and five locators were verified in Live. The listener liked both level-matched bass release settings and approved the final 16-bar mix after adjusting the bass register, filter Key and piano level. |
| 4 | Audition the [deterministic two-bar house prototype](../../sdk/experiments/README.md). | Complete. Offline checks covered note timing, bounds, mapping and seeded variation. Live switched from straight to swung, and the listener approved the comparison. |
| 5 | Audition the [UK garage two-step comparison](recipes/uk-garage-two-step.md). | Complete. Live switched between straight and late hats at 130 BPM while bass and chords kept playing. The listener approved the comparison. |

The scratch MIDI export and Live reimport preserved the audible notes. Check trailing silence and loop duration on import and restore the intended bounds if Live shortens the clip. [Round-trip verification](../../livecontrol/docs/verification.md#6-december-2026-midi-export-and-live-reimport) For groove assignment, extended-note editing, arrangement placement or rendering, track separate operation-specific acceptance in the relevant LiveControl or SDK roadmap.

Move work is deferred, including the on-device kit inventory, pad maps, listening comparisons and handoff. When it resumes, qualify the transfer method against the actual hardware and firmware.

## Live listening Set

The 10 December `Roadmap House Arrangement.als` in `.local-checks/roadmap-music-host-20261210` also contains the Session comparisons. LiveControl switched each A/B pair after two bars, confirmed the target and reference clips were playing, and observed a signal on the comparison track. The six results are in `session-playback.json`. The listener reported that the Session comparisons sounded good and did not select individual variants. To repeat a comparison, start from a stopped Set, launch only the named track for each A/B switch, and let the reference clips loop across the switch.

After the initial playback check, the listener chose a higher bass register in Arrangement. The saved Set now plays the Bass parts one octave above their original recipe pitches in both views. The revised Main WAV also uses the reduced Keys level.

| Comparison | Session slots | Reference |
| --- | --- | --- |
| Bass timing | Bass 1 and 2 | Drums 1 at 124 BPM |
| Hat accents | Drums 1 and 3 | Bass 1 at 124 BPM |
| Chord voicing | Keys 1 and 2 | Same piano at 124 BPM |
| Motif ending | Motif 1 and 2 | Bass 3 holds an A pedal under the same piano at 124 BPM |
| Ghost-hat swing | Drums 4 and 5 | Bass 1 at 124 BPM |
| UK garage hat timing | Drums 6 and 7 | Bass 6 and Keys 6 at 130 BPM |
