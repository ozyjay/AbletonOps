# livecontrol capability roadmap

The goal is to let a musician describe an edit to a Live Set and let Codex assemble it from small, inspectable operations. The first target is Live 12.4.16 Suite on Windows with the pinned AbletonOSC Control Surface. This is a design inventory. The implementation and host checks for each operation are tracked separately.

Run `livecontrol capabilities --json` for current implementation status and the scope of recorded host checks. The workflows below remain the acceptance targets for each milestone. [CLI examples](../README.md#capability-workflows) · [Verification records](verification.md)

The offline report joins the CLI command inventory with the AbletonOSC target, fidelity limits, and operation-specific host evidence. The typed backend contract is exercised by isolated tests. Host checks apply to the recorded Live build and AbletonOSC setup. [Architecture plan](architecture-update-plan.md)

## Current implementation

The CLI connects, inspects the Set, reads and edits Session clips, previews note transforms and auditions alternatives. Empty-slot lookup, native clip duplication, and capture diagnosis (`clip diagnose`) are implemented. The CLI also supports basic track, scene, transport and mixer operations, device parameter reads and writes, Arrangement inventory, MIDI export and PCM stem inspection. See the verification record for the operations exercised in Live. [CLI reference](../README.md) · [Host verification](verification.md)

The portable MIDI payload covers pitch, start, duration, velocity and mute. The optional [LiveControl Remote Script hook](../README.md#optional-livecontrol-remote-script-hook) adds extended-note reads, shifts by note ID, native Session-to-Arrangement placement, and inspection and editing of single Session envelope points.

## How commands fit together

1. **Discover and address.** List resources and their supported operations. Use exact names or one-based positions for human input. Return typed references for scripts. Scope references to the open Set and resolve them again after structural changes. Where the backend supplies only indices, compare the expected track, clip and occupancy before writing.
2. **Read and select.** Return JSON that another command can consume. Select notes by pitch, onset range, duration, velocity or mute. Select clips by track, scene or timeline range. Read a property with its units, allowed values and whether it can be changed or observed.
3. **Transform and preview.** Compute musical edits locally when possible. A preview names affected objects, displays old and new values, and identifies fields the backend cannot preserve. Specify positions in quarter-note beats and label whether they are clip-relative or song-relative. Resolve bars using the applicable meter.
4. **Apply and verify.** Report dispatch, queued playback and observed playback separately. Compare the resulting object with the intended change. When several operations are involved, return each completed step and the first unresolved one. Re-read before retrying a write that timed out.
5. **Compose.** Begin with normal CLI calls, JSON files and PowerShell or Python. Add ordered JSON batches when repeated workflows justify them. A batch can reference the track or clip created by a previous step. Offer grouped undo only for operations whose backend supports it. A backup of five MIDI fields cannot restore an entire clip.

## Capability inventory

The last column gives the first implementation or investigation step. Each verb needs its own compatibility result on the target Live build. In particular, a readable object may expose only a subset of edits. Use the upstream handlers and the Live Object Model as the starting references. [Pinned AbletonOSC](https://github.com/ideoforms/AbletonOSC/tree/0ca68214bd62c9b5cb641ca34006cfd70ba94430) · [Live Object Model](https://docs.cycling74.com/apiref/lom/)

| Area | Operations to compose | First implementation or investigation |
|---|---|---|
| Set and selection | Inspect meter, tempo, scale, tuning, groove amount, selected track, clip, device and view. Snapshot a chosen subset and diff later. | Extend inspection with song and view queries. Track the scope and omissions of snapshots. |
| Transport and performance | Play, stop, seek, loop a song range, follow beat position, launch clips or scenes, stop a track, queue transitions on a musical boundary. | Build on the existing audition command. Test stopped transport, tempo changes and interrupted playback. |
| Tracks and scenes | Create, duplicate, rename, color, reorder and delete. Address audio, MIDI, return, group and master tracks as applicable. Read group membership and scene tempo or meter. | Start with create and enumerate. Verify each structural edit by inspecting the new order. Probe grouping and reordering separately. |
| Session slots | Find an empty destination, copy a whole clip, move it, clear a slot and inspect launch settings. | A Live scratch Set round-tripped empty-slot lookup, MIDI duplication, move and clear. Repeat on the current backend build and qualify additional clip types separately. |
| MIDI and groove | Filter notes, transpose, shift, trim, stretch, quantize by strength, change velocities, humanize with a seed, merge or split phrases. Read and preserve extended note fields. | The in-place shift passed Live with a pressure curve and non-default probability. Compare fields and saved expression before qualifying additional in-place transforms. |
| Capture and recording | Arm, monitor, record, overdub, capture MIDI, inspect take boundaries, diagnose misplaced playback markers and recover a phrase. | Run the implemented note and marker diagnosis on a captured piano phrase. Qualify capture, recording and take-lane operations individually. |
| Audio clips and samples | Inspect media path, gain, pitch and warp state. Import media, edit bounds, fades and warp markers, replace a sample or relink missing media. | Begin with metadata and exposed scalar properties. Verify file import, relinking and marker editing separately on copies. |
| Mixer and routing | Read and set gain, pan, sends, mute, solo and arm. Enumerate valid I/O destinations, route tracks, inspect meters and compare mix snapshots. | Start with track mixer handlers. Discover destination choices from Live and distinguish meter readings from rendered audio. |
| Devices, racks and library | Enumerate devices, parameters, chains, pads and macros. Set values, browse and load sounds, reorder devices, edit rack chains and map macros. | Start with exposed device parameters and legal ranges. Probe nested chains, plug-in parameter access and [Browser discovery/device resolution](#browser-discovery-and-device-resolution) separately. |
| Automation and modulation | Address a parameter, inspect envelopes, insert or clear points in a range, copy a curve, restore automation control. | One bounded Session Track Volume edit passed point and playback verification. Arrangement lane editing through the Live UI and CLI restore were verified separately. |
| Arrangement and composition | Inventory timeline clips and locators, rename locators, place Session material at a song beat, duplicate sections, move or trim clips, record a Session performance, edit take lanes and comp selections. | Two MIDI scene placements, warped audio placement and overlap rejection passed in Live. Take-lane read-back verified a guided comp selection. |
| Project files and delivery | Create or open a Set, save a copy, audit assets, collect media, freeze or flatten tracks, export MIDI, render a mix or stems. | Separate filesystem work from Live host operations. Qualify save and render on a disposable project. Verify resulting files, duration, channels and routing. |

## Browser discovery and device resolution

**Status:** planned; Browser traversal and automatic Browser-item loading have not been qualified. See the [shared six-phase roadmap](../../docs/development/roadmap.md#environment-discovery-and-resource-resolution) and [evidence, catalogue and acceptance contracts](../../docs/development/liveops-proposal.md#environment-discovery-and-resource-resolution-roadmap).

| Increment | Runtime responsibility | Qualification |
| --- | --- | --- |
| Read-only feasibility | Probe the available Browser categories, metadata, loadability hints and item identity using the existing Remote Script hook/typed backend. Distinguish native devices, recognised plug-ins, presets/racks, Packs and Max for Live. | Compare selected examples with the UI on the supported host; record unsupported categories, version, timing, non-local resources and unchanged Set/selection/playback. The documented Max LOM does not establish Python Browser traversal support. |
| Bounded discovery | Return a compact versioned page with session/observation identity, opaque continuation, scope, coverage and errors. Bound host-turn work, depth, time, entries and response bytes. | Exercise duplicate names, large libraries, partial observations, timeout and invalidated cursors. Do not claim complete coverage or an atomic snapshot without evidence. |
| Exact resolution | Resolve a selected resource against fresh host observations; issue ephemeral runtime references and reject ambiguity or stale sessions. | Restart/reconnect and library changes invalidate references. LiveOps owns durable IDs and persistence; no second persistent index in LiveControl. |
| Guarded loading | Qualify documented native insertion separately from private Browser-item loading, with explicit targets and supported insertion modes. Use guided fallback when unsupported. | Recheck resource and Set/track/chain/slot/selection, reject incompatible or stale targets, read back actual position/identity and unaffected neighbours. Distinguish dispatch from verification, including device-only vs preset identity. Test timeout after dispatch and recover without another write. |

The first target remains Windows Live 12.4.16 Suite with the pinned/staged adapter. Preserve the single-client, loopback and backend contract safeguards. Surface capability gaps rather than assuming Browser-visible items are installed or loadable. Existing guided and sample-loading verification records do not establish automatic Browser loading for other resource classes.

## Workflows that exercise the design

| User request | Composition | Acceptance check |
|---|---|---|
| Recover my captured piano phrase | Read note extent and markers → preview a shift or marker edit → apply → read back | Report the first onset, final release and loop in musical time. Retain the pickup and sustain requested by the player. |
| Make a drum variation and let me hear it | Find empty slot → duplicate clip → select hats → vary velocity → diff → audition | Source survives, selected hats account for every difference, destination is playing after two bars. |
| Bring the bass down only in the breakdown | Resolve timeline range and bass parameter → read envelope → preview points → apply → compare | Level changes across the specified range. Boundary values and surrounding automation are verified. |
| Build an arrangement from my scenes | Read scenes → map sections to bar ranges → place or record clips → add locators → inspect timeline | Section starts, durations and track assignments match the plan, including empty slots and meter changes. |
| Deliver stems for this version | Save a project copy → inventory routing and returns → render chosen ranges → inspect files | The expected tracks, return treatment, common start time and tail length are accounted for. |

## Delivery order

1. **Clip workflow.** Earlier scratch Set checks covered creation, empty-slot lookup, native MIDI duplication, note extents and the drum variation audition. MIDI capture and `clip diagnose` were verified on a played phrase. An in-place shift preserved the note ID, its readable extended fields and its saved per-note pressure. Further in-place transforms need their own preservation checks. [In-place shift](verification.md#10-december-2026-in-place-midi-and-scene-placement) · [Creation safeguards](../../docs/development/roadmap.md#design-review-follow-ups)
2. **Set structure and mix.** Earlier Live checks covered basic track and scene edits, play, stop, seek and a panning recall. The current build verified mixer recall, Send A and all four routing writes. A played piano clip drove the receiving audio track meter through the Post Mixer tap. LiveOps verified the single-clip dry, return-enabled and two-clip dry Main renders. [Render verification](verification.md#6-december-2026-liveops-main-wav-render)
3. **Arrangement, devices and automation.** Two MIDI scenes copied to their Arrangement beats with the source clips preserved. Replacing one Session Track Volume point preserved the surrounding lane events and changed playback in the specified range. Continuous and quantized device parameter writes were verified and restored. The bounded Arrangement volume check used Live’s editor and a separate LiveControl restore. [Scene placement](verification.md#10-december-2026-in-place-midi-and-scene-placement) · [Session envelope](verification.md#10-december-2026-session-volume-envelope) · [Arrangement envelope](verification.md#10-december-2026-bounded-arrangement-automation)
4. **Recording, audio and delivery.** An internal take passed saved-clip and waveform verification, and the house Arrangement stems passed common-length and alignment checks. The CLI now reads take lanes, comp spans, group membership, returns and Main. It also adds and moves warp markers. Guided comp selection, arrangement fades and missing-media relinking passed in Live. The inventory tracks further command automation. [Internal take](verification.md#6-december-2026-internal-audio-take) · [Comp and structure](verification.md#10-december-2026-take-lanes-comping-and-track-structure) · [Media relink](verification.md#10-december-2026-relink-a-missing-sample)

For each increment, test failure behavior with the isolated OSC double, then run the installed command on a scratch Set. Record the Live version, backend revision, supported operations and observed limitations. Reserve a capability status such as “host verified” for an actual round trip or inspected output. [Verification guide](verification.md)
