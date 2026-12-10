# Modern house bassline A/B

Compare bass attacks that reinforce the start of each bar with the same attacks one sixteenth later. Listen for pulse, kick definition and how the bass phrase answers the drums. The checked-in notes are original.

## Setup and design

- Use two bars of 4/4 at 124 BPM and an A minor harmony or pedal for this example. For an existing session, read the meter, confirm the harmonic context and use the session tempo.
- Keep a four-on-the-floor kick. On a separate MIDI track use your own loop or the [one-bar drum pattern](../../../examples/music/modern-house-bass/straight-drums.json). It uses kick `36` on every beat, clap `39` on beats 2 and 4, and closed hat `42` on the offbeats. Check the rack's actual pad mapping.
- Use the same bass track, patch, gain, effects and drum loop in both passes. Start with a short release and no clip groove on the test bass clips. The files use scale pitches A, C and E, spelled as MIDI pitches 33, 36 and 40. Bass is monophonic and every note stays inside the eight-beat loop.
- [A: Downbeat](../../../examples/music/modern-house-bass/downbeat.json) places two root attacks at beats 0 and 4. [B: Delayed answer](../../../examples/music/modern-house-bass/delayed-answer.json) places those attacks at 0.25 and 4.25. Keep all eight pitches, note lengths, velocities and mute values identical. This is a change of sixteenth-note placement.

For a variation of an existing phrase, read the bass and kick MIDI and inspect the source playback region. Use actual kick positions, omit muted events when checking intended audible onsets, and preserve the motif and relevant harmony. For audio kicks, mark the heard or visible transients in Live. Compare both attacks and tails. Bass MIDI duration alone cannot establish how long the instrument rings. Chord tones are a starting point for harmonic anchors. Decide on passing tones, gate length and octave changes in later comparisons.

## Reusable 124 BPM scratch template

The local `AbletonOps Bass A-B Template.als` uses 124 BPM, 4/4 and one-bar global launch quantization. The `Drums` track has the stock 909 Core Kit and the four-beat drum loop in scene 1. The `Bass` track has Drift's Deep Bass preset with Env 1 attack at 0.10 ms and release at 40.9 ms. Its first two slots are empty. Scene 1 is **A - Downbeat** and scene 2 is **B - Delayed answer**.

Open the template and save a new Set using **Save Live Set As** before applying the commands below. Switch with the individual clips on the Bass track so the drum loop keeps playing.

To rebuild the template, load both stock instruments in Live, name the tracks `Drums` and `Bass`, and set the global tempo, meter and launch quantization as above. Use `clip create --track Drums --scene 1 --notes .\examples\music\modern-house-bass\straight-drums.json --dry-run --json` to check the drum destination, then apply and read back the four-beat loop. The repository carries the recipe and note files. The saved Sets and stock instrument assets are local.

## Create and compare in Session View

Start in a disposable Set. Set 124 BPM and 4/4 in Live, prepare the playing drum loop, and identify a MIDI track named `Bass` with a loaded instrument and two empty slots. The commands below assume scenes 1 and 2 are empty on that track. Use an inspected destination and existing scene numbers in a real Set. Run commands sequentially from the repository root.

```powershell
livecontrol capabilities --json
livecontrol doctor --json
livecontrol inspect --json
livecontrol song read --json
livecontrol clip find-empty --track Bass --from-scene 1 --json
livecontrol clip find-empty --track Bass --from-scene 2 --json
livecontrol clip create --track Bass --scene 1 --notes .\examples\music\modern-house-bass\downbeat.json --dry-run --json
livecontrol clip create --track Bass --scene 2 --notes .\examples\music\modern-house-bass\delayed-answer.json --dry-run --json
```

Once the intended previews succeed, run the two create commands without `--dry-run` when the task calls for creating the clips. Stop on a command failure and recheck occupancy and any observed clip before retrying. Read both clips and compare the returned `clip` and `playback_region` values with the files and an eight-beat loop. The portable payload covers five note fields. Use a fresh destination when adapting a clip with properties outside that payload, and account for what would need manual recreation, such as note probability or expression.

```powershell
livecontrol clip read --track Bass --scene 1 --json
livecontrol clip read --track Bass --scene 2 --json
livecontrol clip diff --track Bass --from-scene 1 --to-scene 2 --json
```

Expect six matching notes, with two removals and two additions for the shifted roots. For A/B playback, launch the drum clip once and leave it looping. Switch between the bass clips only so the kick remains fixed. With effective one-bar launch quantization on both bass clips and a forward-moving transport, the CLI can switch bass clips after two bars. The second clip stays playing. Use Live's clip launch controls if you need a manual comparison.

```powershell
livecontrol clip launch --track Drums --scene 1 --json
livecontrol clip audition --track Bass --from-scene 1 --to-scene 2 --bars 2 --json
livecontrol clip status --track Bass --scene 2 --json
```

Without a connected Set, use the files as portable note references or export them individually with `livecontrol delivery export-midi --notes <file> --output <new-file.mid> --json`. Set the tempo in Live and check that both imported loops start at beat zero and span eight beats. For a manual hardware exercise, use the [existing Move and Push 2 lab](../../live/house-groove-lab-move-push2-live12.md).

## Listening check

Compare at a comparable level with the drums playing, then reverse the order. Can you still locate the downbeat easily? Is the kick easier to pick out? Does the delayed bass sound like an answer or leave too much space? Do the patch tails blur the seam? Record `preferred variant or tie | BPM and patch | audible difference | next variable`. If both sound crowded, compare one shorter gate or release setting in a separate pass.

The [source review](../sources.md) explains the evidence behind keeping a baseline and testing one change. Ableton's lessons cover bassline and chord fundamentals, and PML gives production examples of rhythmic gaps and articulation. The proposed late root is a listening hypothesis for this loop. [Ableton Learning Music](https://learningmusic.ableton.com/) · [PML bassline breakdown](https://www.productionmusiclive.com/blogs/news/bassline-patterns)

## Closed-hat accents

Compare the [straight drum loop](../../../examples/music/modern-house-bass/straight-drums.json) with [alternating closed-hat accents](../../../examples/music/modern-house-bass/accented-hats.json) at 124 BPM. The four pitch-42 notes at beats 0.5, 1.5, 2.5 and 3.5 change velocity from 74 to 82, 66, 82 and 66. The four kicks, two claps and all timing and durations stay fixed. Use the same 909 Core Kit and a single bass variant throughout. Launch each drum clip on a bar boundary and listen for whether the alternating hats make the two-beat grouping easier to hear. The pattern pair is ready for audition, and the bass and hat preferences are open.

## Verification record

On 5 December 2026, the checkout CLI previewed, created and read back both examples against the isolated AbletonOSC test backend. The read-back matched all five note fields and both eight-beat loops. The diff matched the expected six unchanged notes and two shifts. Independent inspection of both exported MIDI files confirmed the intended note-on and note-off events and the eight-beat end of track.

In a subsequent run on 5 December 2026, the installed CLI connected to Live 12.4.16 Suite through AbletonOSC and created both eight-beat bass loops in the audition copy. The Live read-back matched the two expected onset changes from beats 0 and 4 to 0.25 and 4.25. The CLI switched from A to B after two bars and reported B and the drum clip playing. Live showed signal on the Drums, Bass and Main meters. The listener's preference is open. [LiveControl host verification record](../../../livecontrol/docs/verification.md)

On 10 December 2026, saved-file inspection of the local `AbletonOps Bass A-B Audition.als` found that its two bass clips had diverged in pitch. Version A used MIDI pitches 44, 47 and 51, and B used 45, 48 and 52. Rebuild the pair from the checked-in payloads in a fresh template copy for the timing comparison. A hash-verified copy with empty destinations for bass, accented hats and both groove variants is staged under `.local-checks/roadmap-music-host-20261210`.
