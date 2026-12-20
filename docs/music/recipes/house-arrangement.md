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

The local import fixture `.local-checks/house-arrangement-midi/House Arrangement 124 BPM.mid` combines the straight drums, downbeat bass, close chord voicings and rising motif. The MIDI check verified all four tracks' note onsets, the 64-beat end and the five section markers. The file carries MIDI events and tempo. Assign the documented kit and patches in Live, then check the Arrangement positions and locators after import.

On 10 December 2026, the four parts were built from the same note files in Session View and copied to Arrangement in `Roadmap House Arrangement.als`. The Set uses 909 Core Kit, Drift Deep Bass, and Grand Piano Stretch Solo on Keys and Motif. LiveControl read back the five named locators at song beats 0, 16, 32, 48 and 64. The saved clip spans matched the section map, and the four saved note counts were 160, 48, 24 and 12. The Set and verification transcripts are under `.local-checks/roadmap-music-host-20261210`.

## Release comparison

Loop bars 5–9 and use identical MIDI, drum routing and bass effects for both passes. On the documented Drift patch, use the existing release as A and try a longer release as B. Read the patch's actual starting value and allowed range before setting it. If the same parameter cannot be identified in LiveControl, use the device UI. Keep attack and note gates fixed.

Use a separate output trim for the bass on B to match A by listening or by comparing the same four-bar measurement window. Leave the kick and master gain fixed. Listen for whether B fills gaps without obscuring the next kick or the loop seam. Compare in both orders and record the two release settings, trim and preference. Render both ranges with the same export settings if you need a repeatable comparison after closing Live.

The saved Set has the loop brace at bars 5–9. On 10 December, Live rendered the same Bass track with Drift Env 1 Release at 40.9 ms and 211 ms. Both passes retained the 0.10 ms attack and the same MIDI. The rendered bass for the 211 ms version received a +0.043 dB trim to match the shorter version's RMS over beats 16–32. Both comparison WAVs use the same drum PCM and common output gain. The saved Set uses the 40.9 ms release. The WAVs and measurement record are under `.local-checks/roadmap-music-host-20261210`. The listener reported that both release settings sounded great, with no preference stated. Background on subtractive arrangement, envelopes and kick/bass balance is in the [music source review](../sources.md).

For the release audition, listen around beat 3 of each bar in the loop. In the first 30 ms after those four kicks, the longer release left bass tails at approximately −79 to −74 dBFS RMS. The short release was below the measurement floor at those kicks. The measurements are in `release-kick-windows.json` alongside the WAVs. Compare how the bass fills the preceding gaps and whether the kicks still feel clear.

The [Drift Browser annotation](../../../examples/music/modern-house-bass/drift-browser-evidence.json) links this
comparison to the native instrument using the catalogue's exact Drift ID. It records the tested Deep Bass patch and
listener verdict. Search the curated `modern house bass` label, resolve the result in the current Set, then use the same
Drift patch for both releases. Compare the saved A and B WAVs in both orders. The annotation leaves the favorite
field unset.

The listener also heard a slight click on the bass. Drift's Env 1 Attack was 0.10 ms in both renders. To test whether the amp envelope contributes, audition 3 ms against the original attack on a copy. Keep the release, oscillator settings, MIDI and routing fixed. Listen first with the bass soloed, then with the kick, and check whether the click softens while the bass still enters clearly.

The click was harder to hear with the drums playing and still audible. The listener also found the bass register difficult to hear on their system and requested a two-octave lift throughout the Bass track. The saved listening Set now uses that register in Session and Arrangement. Saved read-back verified all seven occupied Session clips and the 48-note Arrangement clip at beats 16–64. The earlier WAVs document the original lower register. Compare attack times at the higher register to test the remaining click.

The listener subsequently lowered the Arrangement bass by one octave. The seven Session Bass clips were matched to that register, one octave above the original recipe pitches. The Keys fader was lowered from 0 to −6 dB. `House Arrangement - Revised Mix.wav` contains the updated 16-bar Main export at stereo 48 kHz and 24-bit PCM. The original WAV and release comparison preserve the earlier mix.

The listener identified the filter Key setting as the source of the perceived tuning issue and approved the new full mix. The saved Set at export had Drift Filter Key at 0.30, Env 1 Attack at 3 ms, and Keys at −12 dB. The approved render is `House Arrangement - Filter Key 0.30.wav`, a 16-bar stereo 48 kHz, 24-bit WAV peaking at −6.0 dBFS.
