# House Session-to-Arrangement exercise

Build a 16-bar sketch at 124 BPM in 4/4 from the [house drum and bass loops](modern-house-bass.md) and the [harmony and motif examples](harmony-motif.md). Use the straight drums and downbeat bass as the reproducible starting point. Choose the auditioned variants if you have a listening preference. Use the chords and the motif in different sections so each has room.

| Start bar | Song beat | Layers |
| --- | --- | --- |
| 1 | 0 | Straight drums |
| 5 | 16 | Drums and bass |
| 9 | 32 | Drums, bass and chord loop |
| 13 | 48 | Drums, bass and motif over the A minor pedal |
| 17 | 64 | End of sketch |

In a saved working copy, audition the layers in Session View. Copy the clips into the corresponding Arrangement tracks at the section starts, then extend their loops to the section boundaries. Add locators at bars 1, 5, 9, 13 and 17. Return playback to Arrangement and listen across each transition. Check that the kick keeps the same pulse, that the four-bar layers end on the grid, and that the final bar has the intended tail. Inspect the Arrangement inventory and locator positions where the host supports those reads.

The local import fixture `.local-checks/house-arrangement-midi/House Arrangement 124 BPM.mid` combines the straight drums, downbeat bass, close chord voicings and rising motif. The MIDI check verified all four tracks' note onsets, the 64-beat end and the five section markers. The file carries MIDI events and tempo. Assign the documented kit and patches in Live, then check the Arrangement positions and locators after import. The Live import and listening pass remain pending.

## Release comparison

Loop bars 5–9 and use identical MIDI, drum routing and bass effects for both passes. On the documented Drift patch, use the existing release as A and try a longer release as B. Read the patch's actual starting value and allowed range before setting it. If the same parameter cannot be identified in LiveControl, use the device UI. Keep attack and note gates fixed.

Use a separate output trim for the bass on B to match A by listening or by comparing the same four-bar measurement window. Leave the kick and master gain fixed. Listen for whether B fills gaps without obscuring the next kick or the loop seam. Compare in both orders and record the two release settings, trim and preference. Render both ranges with the same export settings if you need a repeatable comparison after closing Live.

The phrase map and experiment are ready to run. Arrangement placement, level matching and the listening comparison still need a Live pass. Background on subtractive arrangement, envelopes and kick/bass balance is in the [music source review](../sources.md).
