# Musical knowledge base

Use this guide to plan a production edit, prepare an auditionable comparison and record what changed. Modern house is the first worked style. The musical concepts and recipe format apply across styles.

- [Modern house bassline A/B](recipes/modern-house-bass.md) compares a downbeat bass motif with a delayed answer.
- [House harmony and motif comparisons](recipes/harmony-motif.md) compares chord voicings and two endings for one motif.
- [House Session-to-Arrangement exercise](recipes/house-arrangement.md) maps a 16-bar sketch and a level-matched release comparison.
- [UK garage two-step and hat timing](recipes/uk-garage-two-step.md) adds a second style and an original two-bar comparison.
- [Sources and groove research](sources.md) explains which claims the references support.
- [Musical knowledge roadmap](roadmap.md) describes the next recipes and their acceptance checks.
- [Move, Push 2 and Live 12 groove lab](../live/house-groove-lab-move-push2-live12.md), [House 01 drum grid](../move/patterns/house-01.md), [groovy bass lines](../move/groovy-bass-lines.md) and [house workflow](../live/house-workflow.md) cover existing manual and hardware practice.

## Choose what to change

| Domain | Starting question | First experiment |
| --- | --- | --- |
| Rhythm and groove | Where is the pulse, and which accents, subdivisions or rests make the pattern feel different? | Hold kick and backbeat steady while varying hat accents or the placement of one percussion voice. |
| Bassline | How do bass attacks, note lengths and pitches relate to the kick and chords? | Compare a downbeat attack with an answer one sixteenth later. |
| Harmony | Which tones define the chord and where do the individual voices go next? | Keep common tones, then compare an inversion or move one voice to the nearest useful chord tone. |
| Melody and motifs | Which part of the motif lets you recognize it? | Keep its rhythm while changing the final interval, or keep its pitches while displacing one answer. |
| Arrangement | Which layer changes the energy or marks a phrase boundary? | Make a section map and compare a sparse entrance with the full loop. |
| Sound design | Is the difference in attack, sustain, brightness or modulation? | Play the same phrase through one patch and vary one envelope or filter setting. |
| Mixing | Can you hear both musical roles at the intended listening level? | Compare bass gate or release first, then test one level, EQ or dynamics change at comparable loudness. |
| Generative composition | What must remain fixed while an algorithm proposes alternatives? | Hold the pulse and pitch set fixed, then rotate one percussion pattern or change a seeded parameter. |

These are starting experiments. For modern house, a four-on-the-floor kick, backbeat and repeating bass motif give the listener a reference while another part changes. Use the actual session or reference track to choose tempo, harmony, density and feel.

## Work from intent to audition

1. Record the requested feel, meter, tempo, harmony or pitch set, source clips and instrument or pad mapping when relevant. If a value is unspecified, state a reversible assumption or inspect the Set when the task calls for it.
2. Choose a baseline, one musical variable and a comparison. State what should stay fixed. Use clip-relative quarter-note beats and explicit MIDI pitches for portable examples. Convert beat offsets to milliseconds at the audition tempo with `ms = beats × 60000 / BPM`.
3. Work offline until the plan and payload are ready. Check bounds, intended overlaps and events at the loop seam. Keep original examples in [examples/music](../../examples/music) using the [existing note-file format](../../livecontrol/README.md#note-file).
4. For requested Live operations, use the [session skill](../../livecontrol/.agents/skills/livecontrol-session/SKILL.md). Check the current CLI's `capabilities --json`, the [host verification record](../../livecontrol/docs/verification.md) and the target Set before creating variations in empty slots. Use the Live UI where the operation is available only there.
5. Verify the stored edits, then compare by ear with a consistent playback path and comparable levels. Record the variant, changed fields, setup, observed playback or listening result, and wanted next change. Leave the listening verdict pending when no one has auditioned it.

## Choose an execution route

| Task | Route |
| --- | --- |
| Inspect and compare Session MIDI | Use `clip read`, `clip select`, `clip create` and `clip diff`. The [Live verification record](../../livecontrol/docs/verification.md#5-december-2026-capability-increment) records earlier MIDI round trips and a same-track audition. The portable payload carries pitch, start, duration, velocity and mute. |
| Try note-level timing or velocity changes | Use offline `transform` for portable edits, `clip transform` for in-place Session MIDI edits and `clip groove` to assign an item already in Live’s Groove Pool. Use Live to extract or commit a groove. |
| Work on devices or a mix | Check `device parameters`, `device set` and the mix commands against the target build. The recorded panning snapshot and recall and empty device inventory do not qualify edits on a particular instrument or plug-in. |
| Develop an arrangement or render audio | Use `arrangement list` and `arrangement locators` for inventory. Work in Live for clip placement, automation editing and rendering. `delivery inspect-stems` checks properties of WAV files after export. |

See the [CLI workflows](../../livecontrol/README.md#capability-workflows) and [command matrix](../../livecontrol/tests/command-matrix.tsv) for the implemented commands and their isolated tests.

## Evidence and attribution

- **Theory** describes relationships such as meter, chord tones and voice leading. Cite a suitable textbook or official educational reference.
- **Research** records the stimuli, the outcome measured and the scope of the finding. A study can motivate a comparison. Use the musician's listening result to choose a variant.
- **Convention or heuristic** is a stylistic tendency or a production choice. Provide a starting point and an alternative the musician can try.
- **Product documentation** establishes behavior in the documented version of Live or Move. Record MIDI offsets, Live Groove Pool settings and Move Groove settings in their own units.
- **Execution evidence** identifies the command, test environment and scope. Offline validation, isolated backend tests, actual Live round trips, and listening results answer different questions. A clip's five stored note fields cannot establish the sound of a patch, the degree of masking or a listener's groove preference.

For new recipes, state the intent, inputs, baseline, variable, editable parameters, file or Live workflow, verification, listening criteria and source links. Add the check date for version-sensitive sources. Keep explanations and MIDI original. Link out to tutorials, course assets, transcriptions and recordings. If a future contribution adapts licensed material, check the specific item's rights and record the required attribution and license terms.
