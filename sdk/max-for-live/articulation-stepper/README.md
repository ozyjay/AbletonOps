# Articulation Stepper

Built 22 November 2026 for Ableton Live 12 Suite / Max for Live. **Automated and isolated Max checks pass. The initial full-device load crashed Live; the corrected container opens in standalone Max, but Live retesting and Axiom hardware acceptance remain pending.**

A relative encoder steps **Legato → Staccato → Pizzicato** clockwise and reverses anticlockwise. The index clamps at 0 and 2. Every non-neutral matching MIDI message moves one state, even if acceleration encodes a larger amount. Another turn at an endpoint produces no output. This is one step per received message, not one step for an entire continuous turn.

## Files and installation

- `Articulation Stepper.amxd`: generated, unfrozen MIDI Effect container.
- `articulation_stepper.js`: required runtime dependency; keep beside the `.amxd`.
- `Articulation Stepper.maxpat`: editable patch source.
- `Stepper Test.maxpat`: isolated engine test in Max, with console output and no hardware MIDI output.
- `build.py`, `test.js`: reproducible build and automated tests; no third-party dependencies.
- [Verification and sources](VERIFICATION.md).

Keep the whole folder together. In a test Live Set, drag `Articulation Stepper.amxd` **before** a keyswitch/CC-capable instrument on a MIDI track. Set the track input to the Axiom's performance port and use Monitor In, or Auto with recording armed. Enable Track input on that port. Max for Live uses `midiin` and `midiout` to receive and forward MIDI inside the track ([Cycling '74](https://docs.cycling74.com/userguide/m4l/live_midieffects/)).

Open the device's Max editor and check the Max Console for missing objects/scripts. If the generated container is rejected, open Live's **Max MIDI Effect** template, click Edit, open the supplied `.maxpat` in Max, copy its entire patch into the template replacing its contents, enable Presentation view, and Save As `Articulation Stepper.amxd` in this folder. This is the official template-based authoring route ([Cycling '74](https://docs.cycling74.com/userguide/m4l/live_creatingdevices/)).

After the host checks pass, **Freeze Device**, confirm the JS dependency is included, and Save As a separate distributable copy. Freezing packages dependencies; the supplied build is deliberately unfrozen for inspection ([Cycling '74 freezing guide](https://docs.cycling74.com/userguide/m4l/live_freezing/)). Do not distribute the `.amxd` by itself before freezing it.

## Axiom Pro 49 setup

Save the current keyboard patch first. This device needs **raw CC input**, rather than a HyperControl assignment to a Macro or device parameter.

1. Use a dedicated custom keyboard patch. In Edit → 0, use HyperControl **Transport** when you need to free the encoders for custom assignments. This affects the other controls too; retain the saved Normal setup for regular HyperControl work.
2. In Edit → 2 (Control), select the intended encoder. Set Type to **Rel. Bin Offset**, CC# to **20**, and its channel to **1**. Return to Performance mode and save the controller patch. These are proposed assignments, not a verified factory preset.
3. Route that encoder's performance MIDI into the track. Exact USB port labels depend on the system. Leave its CC unmapped in Live's MIDI Map Mode and outside any active surface script's encoder ownership. Remote is unnecessary for raw track CC processing; Track is required.
4. Set Encoder CC = 20, Input ch = 0 (any), Relative format = Binary offset, Reverse direction = 0, and Min step interval = 0.
5. Turn slowly and watch the incoming CC readout: the intended baseline is clockwise **65**, anticlockwise **63**, neutral **64**. Match CC number and actual values before testing sound. If motion is reversed, set Reverse direction = 1.

The manufacturer documents the Axiom **Pro** relative assignment types and control menus in its [User Guide, control assignment list and endless encoders discussion](https://static.bhphotovideo.com/lit_files/75902.pdf). The historical guide is not certification of a current Live/OS/firmware combination. Also see the repository's [HyperControl notes](../../../docs/live/axiom-pro-49-hypercontrol-live12.md).

Supported decoder contracts (decimal MIDI data values):

| Device format | Increase | Decrease | Neutral |
| --- | --- | --- | --- |
| Binary offset | 65–127 | 0–63 | 64 |
| 2s complement | 1–63 | 65–127 | 0, 64 |
| Signed bit 1 | 65–127 | 1–63 | 0, 64 |
| Signed bit 2 | 1–63 | 65–127 | 0, 64 |

The ambiguous two's-complement half-range value 64 is deliberately ignored. RPN, NRPN, Single Step -/+, absolute CC, and automatic format detection are not implemented. Do not infer a relative format by comparing successive absolute values.

## Choose the instrument output

The three value fields mean **MIDI note numbers** in Keyswitch mode, or **CC values** in CC mode. The defaults are examples, not an articulation map for your library.

| Setting | Default | Meaning |
| --- | --- | --- |
| Output mode | Keyswitch | One note-on followed by a timed note-off |
| Legato / Staccato / Pizzicato | 24 / 25 / 26 | Replace with the instrument's actual switch notes or CC values |
| Output channel | 1 | 1–16 before any downstream Live routing conversion |
| Output CC | 32 | Used only in CC mode; choose the instrument's documented CC |
| Keyswitch velocity / length | 100 / 30 ms | Applies only to keyswitches |
| Min step interval | 0 ms | Optional lockout after an accepted directional message; try 80–150 ms for fast bursts |

For example, a library explicitly configured for CC32 values 0, 64, 127 can use CC mode with those three values. Output CC32 ordinarily means Bank Select LSB; it has **no universal articulation meaning**. Configure the destination explicitly. Notes 24–26 can be audible notes in other instruments. Use keyswitches outside the playable range and avoid physically playing those same notes while they are used as switches.

**Send** explicitly resends the selected articulation; use it after loading, changing output settings, or changing the instrument's patch. Loading restores the UI state without deliberately sending a keyswitch. Select the articulation directly in the menu or use Previous/Next for testing. **Release** releases only the last generated keyswitch, leaving performance notes alone. Each new switch releases an unfinished previous switch before retriggering, so very fast changes can shorten its duration.

Settings and state use Live parameter objects. Set save/recall and the menu's feedback updates require the host acceptance check below. Output settings can be edited without emitting a new articulation; a pending generated note is released before they change. Changes while a note is sounding affect subsequent playing according to the instrument's behavior.

Ordinary notes, note-off velocity, other CCs, pressure, pitch bend and program changes pass through. Only the selected encoder CC on the selected input channel(s) is consumed, including neutral values. Running status is expanded to explicit statuses; byte-for-byte wire identity is not promised. The parser also handles real-time and system-common messages, but Live itself may filter or normalize input (notably channels and SysEx). Input ch = 0 avoids assuming preserved hardware channels. Start with output channel 1. This is not an MPE channel-preservation device.

The Stepper forwards complete SysEx frames up to 1,024 bytes including the start and end bytes. It discards larger or interrupted frames and continues handling real-time bytes and subsequent MIDI messages.

**A Rack Macro is a separate destination.** Sending notes/CC inside a track does not directly turn a Rack's Chain Selector or Articulation Macro, and Live's ordinary MIDI mappings do not automatically receive a device's downstream MIDI. For the Cello Solo Rack, inspect its actual switching mechanism; do not assume these sample notes/CCs control it. This version targets instruments that themselves accept keyswitches or CC articulations. Direct Rack parameter mapping would require an additional Live API mapping feature.

## Verification

From this folder:

```powershell
python build.py
node test.js
```

Python 3 builds the patch and container; Node runs only the tests. Neither is needed during music making. Build overwrites generated artifacts; edit `build.py` to preserve layout changes. The runtime uses Max's classic `js` and `Task` APIs with no packages or network access. It runs on Max's scheduler and does not promise sample-accurate keyswitch timing. If your library requires switching before a note, select its articulation before playing the note.

### Isolated Max check

Open `Stepper Test.maxpat` in Max and lock the patch. Open the Max Console. Click Initialize, then Use CC output, then Clockwise repeatedly. Expected MIDI byte triples: `176 32 25`, `176 32 26`, then silence at the upper endpoint. Anticlockwise produces `176 32 25`, then `176 32 24`, then silence. Console prints each byte separately. Resend repeats the current triple. Switch to keyswitch output and resend: note-on followed by note-off about 30 ms later. This checks the actual Max JS engine and Task implementation without sending to a physical MIDI output.

### Live and hardware acceptance checklist

Record exact Live/Max versions, Axiom firmware, port names, controller patch and instrument/library version with results in [VERIFICATION.md](VERIFICATION.md).

1. Load the `.amxd` with its sibling JS present. Confirm all controls fit inside the device view and the Max Console has no object or script errors.
2. Put Live's MIDI Monitor **after** the Stepper and before a suitable instrument. Press Next twice and again: Staccato, Pizzicato, Pizzicato. Previous twice and again: Staccato, Legato, Legato. Check that endpoint presses produce no extra output.
3. Confirm notes 25 and 26 trigger at velocity 100 with matching note-offs, approximately 30 ms later. Try rapid direction reversal, Send and Release. No generated note should remain held. Repeat with output channel 1 and a compatible other-channel destination.
4. Set CC output, Output CC = 32, and the three values = 0/64/127. Press Send at Legato, then Next twice: monitor must show CC32 values 0, 64, 127. No keyswitch notes should be generated.
5. Play the Axiom; confirm its raw CC number and values in the device readout. Test slow and fast turns, both endpoints, inversion and optional throttle. Matching encoder CCs must disappear from the downstream monitor. Change Input ch to the channel actually visible in Live and test filtering separately.
6. Play notes, release velocities, sustain, mod wheel, pitch bend and pressure; check they still reach the instrument. Confirm no unintended HyperControl/Remote mapping also responds to the encoder.
7. Save the Set with Staccato and non-default settings; close/reopen it. Confirm state and all settings restore, no load-time keyswitch is emitted, and pressing Send emits the restored output. Turn the encoder once in each direction to confirm restoration reached the engine, not just the UI.
8. Load two copies with distinct encoder CCs and verify independence. Bypass/re-enable and remove the device only after pending switch notes have released. A crash, forced removal, or device bypass can prevent a pending Task note-off; use the instrument's panic if necessary.
9. Configure the target instrument's real articulation map, select each state, and play fresh notes to verify the sound by ear. Freeze/save a distribution copy, move it into a separate folder without the sibling JS, and repeat load/Send/Next tests to verify packaged dependency resolution.

If the incoming CC monitor is blank, troubleshoot port/Track/monitoring/script ownership first. If the name changes but sound does not, inspect downstream MIDI and the instrument map. If it jumps two styles on a fast turn, those may be two input messages; increase the interval if wanted. If reopen restores the UI but not the engine, retain the failed result and inspect parameter initialization before using it in performance.
