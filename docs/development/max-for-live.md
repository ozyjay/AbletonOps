# Max for Live and coding boundaries

Source check: 1 November 2026. Established API guidance below; proposed exercises are unimplemented.

## Choose the right route

[Max for Live](https://www.ableton.com/en/live/max-for-live/) supports custom instruments, effects and MIDI devices inside Live. For a continuous sequencer or MIDI effect, start here. For a discrete Set or clip transformation, compare the [Extensions SDK roadmap](roadmap.md). For external assistant control, use the existing [Producer Pal integration](../integrations/producer-pal.md).

These routes do not establish a native Move SDK or allow arbitrary Live devices to run on Move. Keep Move experiments behind separately verified MIDI or content-transfer boundaries.

## Live API essentials

The [Live Object Model](https://docs.cycling74.com/apiref/lom/) defines classes, relationships, properties and functions. The retrieved reference identifies Live 12.4.5; confirm each required operation against the target Live/Max versions.

| Max object | Role |
| --- | --- |
| `live.path` | Resolve a path to a Live object ID |
| `live.object` | Read/write properties or call functions |
| `live.observer` | Observe supported property changes |
| `live.thisdevice` | Initialize after the Live device is ready |

Use `live.thisdevice` rather than assuming `loadbang` means the Live API is ready. Selection-dependent paths can point to a different object after the user changes selection; refresh the target before writing. Follow notification/defer guidance when chaining observations into API calls. Source: [Cycling '74, Live API Overview](https://docs.cycling74.com/userguide/m4l/live_api_overview/).

## Proposed first exercise

Under `sdk/max-for-live/`, build a read-only inspector for the selected track and clip. Record Live and Max versions, device type, expected selection and supported properties. Only after that works, add an explicit action that creates a two-bar clip in a known empty slot.

For shared groove code, use a deterministic representation: tempo, meter, length in beats, note number, start, duration, velocity, and optional seed. Define whether timing already includes swing so an adapter cannot apply it twice. MIDI note numbers and pad roles must be explicit; kit names are insufficient mappings.

Test malformed input, velocity limits, notes crossing loop boundaries, deterministic output, target changes, and the imported/created clip in Live. Check actual undo behavior for the chosen API. For Python Remote Scripts, first research the target Live version and supported interface; no stable general Python SDK is asserted here. No SDK, script, patch or dependency was installed by this review.
