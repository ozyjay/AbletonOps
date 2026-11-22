# MIDI control and routing

Source check: 1 November 2026. Documented guidance; no MIDI settings changed or hardware tests performed.

## Choose the connection's purpose

| Purpose | Live setting / route |
| --- | --- |
| Play and record notes | Track input; choose the MIDI input on the instrument track |
| Send notes to external gear | Track output and the intended destination/channel |
| Synchronize MIDI clock | Sync in the required direction |
| Map a knob or pad to a Live control | Remote input, then MIDI Map Mode |
| Use Move's built-in Live integration | Control Live Mode and its control-surface configuration |

For note input, monitoring must be **In**, or **Auto** with the track armed. A recognized MIDI signal alone does not prove that monitoring or instrument routing is correct. Enable only required ports; avoid enabling Sync both ways on the same connection without a deliberate routing reason. Source: [Ableton, Live's MIDI Settings](https://help.ableton.com/hc/en-us/articles/209774205-Live-s-MIDI-Settings).

Manual mapping can consume a note that would otherwise play an instrument. Use MIDI Map Mode to select a destination and move the intended controller, then leave mapping mode and test. Check mapping ranges and takeover behavior if values jump. Source: [Live manual, MIDI and Key Remote Control](https://www.ableton.com/en/live-manual/12/midi-and-key-remote-control/).

## Move-specific boundaries

In Control Live Mode, external MIDI input through Move's USB-A port is forwarded as **Ableton Move (External Port)**; MIDI output through USB-A is disabled. This is distinct from the control surface's Live port. Source: [Ableton's Move controller guide](https://help.ableton.com/hc/en-us/articles/14661553738524-Using-Move-to-control-Ableton-Live).

Standalone MIDI behavior has different limits. The [Move manual, Connecting MIDI Devices](https://www.ableton.com/en/move/manual/#4-1-3-connecting-midi-devices) documents In Only / Out Only operation and no MIDI CC or MIDI mapping support there. Do not infer arbitrary standalone parameter control from Move's ability to control Live devices.

For troubleshooting, record mode, firmware, Live version, input/output port, channel, Track/Sync/Remote states, track monitoring and the observed result. Start with one source and one destination. See [Move controls](../move/control-live.md) and [Max for Live](../development/max-for-live.md).
