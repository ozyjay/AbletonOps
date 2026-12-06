# UK garage two-step and hat timing

Build a two-bar loop at 130 BPM in 4/4. Start with a short kick, a dry clap and a closed hat, plus a separate bass synth and a short polyphonic keys patch. The quarter-note pulse gives the listener a reference while syncopated kicks leave room for the bass. The backbeat stays at beats 2 and 4 in both bars.

## Listening references

- In Wookie featuring Lain’s *Battle*, listen for the repeated backbeat and the small changes in kick placement across the phrase. The arrangement also provides a reference for how a bass entry can change the feel of an established drum pattern. [Attack Magazine track breakdown and listening excerpts](https://www.attackmagazine.com/technique/the-breakdown/wookie-feat-lain-battle/)
- In MJ Cole’s *Sincere*, listen for how harmony and a vocal phrase can carry the track over the rhythmic foundation. Cole’s interview describes the influences behind his approach to two-step. [MJ Cole production interview](https://www.musicradar.com/music-tech/i-didnt-know-garage-very-well-so-i-made-a-slightly-skewed-version-of-this-sound-which-is-what-ended-up-being-my-usp-mj-cole-on-the-making-of-ukg-classic-sincere)

Sources checked 6 December 2026. MusicRadar’s production exercise gives a separate example of skipped kick beats, shuffled hats, bass and stabs. The exercises below use original MIDI. [MusicRadar two-step production example](https://www.musicradar.com/how-to/uk-garage-tutorial)

## Original two-bar sketch

| Layer | Starting point |
| --- | --- |
| [Straight drums](../../../examples/music/uk-garage/drums-straight.json) | Kick 36 at clip beats 0, 2.75, 4, 5.75 and 6.5. Clap 39 at 1, 3, 5 and 7. Closed hat 42 supplies the offbeat pulse and quieter sixteenth-note pickups. Confirm pad mapping in the chosen rack. |
| [Bass](../../../examples/music/uk-garage/bass.json) | D2 answers the first kick at beat 0.375. A1 leads into bar 2, where B♭1 establishes the new harmony. F2 and a short D2 pickup answer the second bar’s kick pattern. Use a short, monophonic patch and listen to the gap after each kick. |
| [Chord stabs](../../../examples/music/uk-garage/chords.json) | F3–A3–C4–E4 over D implies Dm9 in bar 1. F3–A3–B♭3–D4 over B♭ implies B♭maj7 in bar 2. The two shared tones stay in the same register. The second bar answers with a different stab placement. |

Start with the full two-bar phrase. To sketch an eight-bar section, begin with two bars of drums and bass, bring in the keys at bar 3, and omit the keys in bar 8 to hear the pickup lead back to the start. Sound choice, chord extensions and density are flexible. Keep the backbeat and pulse as anchors while testing them one at a time.

## Audition the hat timing

Compare the straight drum clip with [late hats](../../../examples/music/uk-garage/drums-late-hats.json). Only five quiet closed hats move, from clip beats 0.75, 3.75, 4.75, 6.75 and 7.75 to 0.8125, 3.8125, 4.8125, 6.8125 and 7.8125. That is 0.0625 beats, about 29 ms at 130 BPM. Kick, clap, other hats, velocities, durations, bass and harmony stay fixed.

In a disposable Live Set, load the two drum files into empty slots on one MIDI track, with bass and chords on separate tracks. Use LiveControl’s create preview and read-back to confirm the eight-beat bounds. Leave the clip groove unset so the stored starts drive the comparison. Launch only the drum clips on a bar boundary and leave bass and keys looping. Play each version for four bars at comparable level, then reverse the order. Listen for whether the pickups pull toward the next anchor or make the backbeat feel late. Record a preference or tie and the affected part of the phrase.

All four note files were validated offline and exported as eight-beat MIDI files. The drum comparison changes only the five intended starts, and the bass notes stay monophonic inside the loop. Live audition and listener preference remain open.
