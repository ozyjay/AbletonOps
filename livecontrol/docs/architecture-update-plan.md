# LiveControl architecture update plan — backend independence

**Status:** implemented and verified in isolation. Disposable Set qualification is pending.

**Date:** 5 December 2026  
**Scope:** behaviour-preserving refactor for Live 12; migration readiness for Live 13

## Decision

Make the core of LiveControl independent of AbletonOSC while keeping AbletonOSC as the only production backend. Continue delivering features and fixes against Live 12.4.16 Suite. Defer all Extensions SDK implementation, experiments, dependencies and SDK-specific design decisions until Live 13 is officially released and the released SDK can be assessed.

The goal is to replace the Live integration without replacing the CLI, agent workflows, musical data model or safety policy. This is not a commitment that the Extensions SDK will replace every OSC operation.

## Original architecture and baseline

Before the refactor, the modules had these responsibilities:

- [cli.py](../src/livecontrol/cli.py) owns argument parsing, command dispatch, JSON output and exit status. It opens `Connection` directly, constructs `Session(osc)` and implements the `/live/test` doctor probe itself.
- [session.py](../src/livecontrol/session.py) owns Live object operations, musical workflows, target resolution, preconditions, verification and recovery. It also embeds OSC paths, echo validation, encoded packets, protocol-specific limits and dispatch/read-back details. In particular, `create` pre-encodes both packets before touching the Set, verifies an empty clip before inserting notes, and reports uncertainty rather than replaying writes.
- [osc.py](../src/livecontrol/osc.py) owns the OSC codec, fixed-port UDP connection and request/reply matching, but also defines the shared `LiveControlError` type.
- [notes.py](../src/livecontrol/notes.py) owns portable musical payloads, transforms and comparison; [delivery.py](../src/livecontrol/delivery.py) handles local MIDI/WAV file workflows. Keep these independent of a Live connection.
- [capabilities.py](../src/livecontrol/capabilities.py) reports the command inventory, fixed AbletonOSC target, historical host evidence and known limitations. [AGENTS.md](../AGENTS.md) describes the present module ownership.

The [verification record](verification.md) documents the historical test-hardening runs and the fresh pre-refactor baseline. The installed AbletonOSC revision was unavailable. Host evidence covers the scenarios listed in that record.

## Backend boundary

```mermaid
flowchart TD
    Agent[Agent / Codex] --> CLI[CLI and JSON contract]
    CLI --> Core[Session workflows and safety policy]
    CLI --> Local[Local transforms and delivery]
    Core --> Port[Backend-neutral operation interface]
    CLI --> Factory[Backend selection and lifecycle]
    Factory --> OSC[AbletonOSC adapter]
    OSC -. implements .-> Port
    OSC --> Wire[OSC codec and UDP transport]
    Wire --> Live[Ableton Live 12]
    Fake[In-memory test backend] -. implements .-> Port
```

The future Extensions SDK adapter is deliberately absent from the implementation diagram. Its eventual placement, process model and communication mechanism depend on the released SDK.

### Module ownership

| Component | Responsibility |
| --- | --- |
| `cli.py` | Existing parser, command dispatch, user-facing results, exit codes. Obtain the backend via one composition point. |
| `session.py` | Retain Session as the application service. Resolve selectors, plan edits, enforce preconditions, orchestrate operations and verify outcomes. |
| `backend.py` | Typed Live Set operations, positional references, observations and capability evidence types. |
| `errors.py` | Shared error contract, including CLI codes, messages and details. |
| `backends/__init__.py` | Production composition point with a context-managed backend factory. |
| `backends/abletonosc.py` | Translate Live Set operations into OSC paths, indices, wire values and reply semantics. Handle backend-specific preparation, validation and lifecycle. |
| `osc.py` | Retain codec, socket transport, request/reply matching and OSC-only error translation as needed. |
| `notes.py`, `delivery.py` | Portable musical transformations and local file operations; no connection required. |
| `capabilities.py` | Assemble the offline command inventory and the evidence in `backends/abletonosc_metadata.py`. |

The factory defaults to AbletonOSC. Tests substitute a backend by passing a factory to CLI dispatch or by constructing Session with a test backend.

### Backend contract design

Use a Python Protocol (or comparably small structural interface) with operations in the vocabulary of Live Sets rather than generic `request(address)` and `send(packet)`. Derive the interface from real Session call sites; group related operations only where useful. Illustrative operations (not a frozen API):

| Area | Neutral operations |
| --- | --- |
| Connection | Open/close lifecycle, health probe, backend identity |
| Set/structure | List tracks and scenes, inspect selection, create/copy/delete tracks and scenes, read/set properties |
| Session clips | Inspect slots, read clip type and bounds, prepare/create MIDI clips, add/remove notes, copy/clear slots, read/write clip properties |
| Transport | Read position and state, start/stop/seek, trigger clips/scenes, observe playback and launch state |
| Mixing/devices | Read/write mixer fields and sends, enumerate routing choices, read/write device parameters |
| Arrangement | Read clips and locators |
| Capabilities | Supported operations, fidelity constraints, dispatch/read-back semantics and evidence provenance |

Use typed values for selectors, target references, musical time (quarter-note beats), note payloads, clip regions and observations. Preserve one-based CLI selectors; translate OSC indexing inside the adapter or at a single explicitly defined boundary. Never imply persistent object identifiers when the backend can provide only positional references. Preserve freshness checks for mutable track/scene order and slot fingerprints; avoid pretending multi-call operations are atomic.

Avoid both extremes: a thin wrapper around OSC addresses would leave the application coupled to OSC, while a single backend method for each whole CLI workflow would duplicate safety/orchestration in every backend. The interface should expose meaningful read and mutation primitives, plus backend-specific preflight of the full intended payload before any mutation. The adapter must be able to prepare/validate both create and insertion operations before the first write; do not weaken the existing datagram-size guard. Keep float32 wire conversion in the adapter boundary where practical, while retaining existing comparison tolerances and portable five-field note semantics until a separately approved contract change.

### Behaviour and safety invariants

- Preserve CLI command names, options, defaults, exact-name and one-based selector conventions, output structure, error codes and exit codes (0 success, 2 usage, 1 operational error). Preserve stdout as one JSON result in JSON mode and diagnostics on stderr.
- Preserve the existing offline behaviour of capabilities, transforms and delivery. Health checks use the adapter; they must not mutate the Set.
- Preserve dry-run validation, no-mutation semantics and backend feasibility checks. Do not introduce a new flag or silently change defaults.
- Distinguish dispatch-only success (`sent`), observed/verified success, rejection before dispatch and uncertain/partial application. Backend acknowledgement alone must not be treated as read-back verification.
- Retain guarded writes, destination verification before source clear, no blind mutation retries, and actionable uncertainty reporting. Never simulate missing backend operations by destructive fallback.
- Preserve OSC wire behaviour, message ordering, echo matching, source/port checks, timeouts, packet limits and one-client constraints. Keep audition timing and existing meter handling intact.
- Preserve limitations around five-field MIDI note reconstruction (including probability/expression loss), audio copy fingerprints and currently unqualified host operations. Do not promote historical OSC evidence to another backend or imply capabilities not exercised.

## Staged implementation

Progress and wheel identities are recorded in [verification](verification.md). The CLI and Session use zero-based positional references internally. Session converts the one-based CLI selectors when it resolves a target, and the AbletonOSC adapter uses the same positions on the wire.

| Workflow | Operations and ordering |
| --- | --- |
| Doctor | The backend probes connectivity inside its context. A failed probe closes the reply socket. |
| Create | Prepare the empty-clip write and full note insertion, recheck order and occupancy, create, then observe an empty MIDI clip before inserting. Recovery observes slot occupancy independently of the write path. |
| Shift | Resolve the musical selection and compare normalized onsets with playback bounds. Prepare removal and insertion, verify the original fingerprint, dispatch removal, verify all untouched notes, then insert and verify the full clip. |
| Copy, move and clear | Check the source fingerprint and destination vacancy, then verify the copy against the fingerprint. Move rechecks source and destination before clearing and reads both slot states on uncertain clear. |
| Playback regions | Normalize bounds before planning the edit. Apply setters in an order that keeps each interval valid and verify notes and markers. Return completed and unresolved steps after partial application. |
| Track and scene structure | Recheck names in order before a single dispatch. Compare the new list with the expected order and count. |
| Audition | Resolve inherited launch quantization, observe source playback and song position, then launch the target inside the existing meter-dependent window and observe it playing. |
| Mixer recall | Verify unique ordered track names and check freshness before each setter. Keep completed changes and the unresolved field when observation fails. |

### Phase 0 — establish baseline and interface inventory

- [x] Record HEAD, Python version, wheel hash, command matrix and coverage baselines. Run checkout and installed verification independently using the existing guide.
- [x] Map Session and CLI OSC call sites to neutral operations; identify ordered write boundaries, preflight requirements, errors and fidelity limits. Include `doctor`, `create`, `shift`, `move`, `playback_region`, structural edits, audition and mix recall.
- [x] Capture representative success/error JSON and dispatch sequences from the existing subprocess and UDP tests. Document where observations are already uncertain.

Gate: reproducible baseline and inventory; no runtime changes.

### Phase 1 — extract shared error and composition boundary

- [x] Extract the shared error contract without changing observable behaviour; retain internal import compatibility during transition where necessary.
- [x] Define a minimal backend protocol and an AbletonOSC adapter with explicit context-managed lifecycle and health probe. Keep the default fixed to AbletonOSC; inject alternatives only for tests.
- [x] Move CLI construction and the doctor probe to the composition boundary. Keep offline commands entirely offline.
- [x] Add lifecycle tests including close on failure and verify existing subprocess output.

Gate: CLI and protocol regression suite passes; no new external dependencies or user-visible configuration.

### Phase 2 — migrate Session incrementally

- [x] Move read-only Set/track/scene/clip and Arrangement operations first, retaining validation of reply shapes within the adapter.
- [x] Migrate simple mixer, device and transport setters; retain existing dispatch/read-back semantics.
- [x] Migrate multi-step clip operations and structural edits, then mix recall and audition. Transfer packet building and preflight to the adapter while leaving workflow guards, musical invariants and recovery in Session. Run mutation fault cases at each increment.
- [x] Remove direct OSC imports, paths, encodings, socket/UDP assumptions and protocol-specific reply parsing from Session and CLI once all call sites migrate. Confirm that any protocol-specific error text exposed for compatibility is mapped deliberately.
- [x] Separate backend capability metadata from the command inventory without changing the existing default capability response. Update internal ownership documentation and agent skill only where necessary.

Gate: no direct OSC operations in core/CLI; existing commands and external contract unchanged; only the AbletonOSC implementation ships.

### Phase 3 — backend contract testing

- [x] Add a lightweight in-memory test backend that implements neutral operations and records calls, state, failures and uncertainty. This is a test double, not a second production backend.
- [x] Use shared workflow/contract scenarios for the in-memory double and the AbletonOSC adapter backed by the existing UDP double. Retain independent literal OSC wire fixtures; the neutral double does not replace those tests.
- [x] Check no mutation in dry runs; stale targets, duplicate notes, occupied destinations, MIDI fidelity, preflight rejection, lost writes vs applied writes with missing observations, partial marker updates, failed copy/clear, interrupted recall and timing boundaries.
- [x] Assert untouched adjacent objects, ordered writes, no blind retries and useful recovery observations. Add architecture checks preventing new direct transport dependencies from the core.
- [x] Maintain [command-matrix.tsv](../tests/command-matrix.tsv), coverage gates, checkout and installed CI jobs. Measure both modes against the committed baselines, not just the older 85% statement/75% branch minimums. Add coverage for newly extracted code rather than lowering the threshold.

Gate: all existing positive/negative cases and new contract tests pass; coverage does not regress below the configured gates; no unqualified capability claims.

### Phase 4 — host qualification and documentation

- [x] Build and reinstall the wheel; record source/package identity and hash. Follow [verification.md](verification.md) and [scratch-set.md](scratch-set.md).
- [ ] Exercise doctor, inspect and representative read, preview, create, duplicate, move, shift, playback, transport, mix, device and structural operations against a disposable Set, as applicable. Record actual before/after state, skips, failures, cleanup and backend revision if known.
- [x] Record unresolved host gaps separately; do not overwrite historical evidence. Keep the existing installation, agent invocation and OSC setup working.
- [x] Update README, AGENTS, capability roadmap and verification record to describe the completed architecture and its real qualification status.

Gate: no behaviour regressions, recorded scratch qualification for affected workflows, documentation consistent with implementation. Use small reversible commits; if a gate fails, repair or revert that increment before proceeding.

## Live 13 decision gate — explicitly deferred

Only after the official release of Live 13, consult the released [Extensions SDK documentation](https://ableton.github.io/extensions-sdk/) and Ableton release information. Evaluate actual support on Windows and the relevant Live edition:

- External/agent-initiated invocation, execution lifecycle and permissions; whether a user must initiate every operation.
- Read/write access to all required objects, operation semantics, stable identity, timing, event observation and cancellation.
- Data fidelity (including extended MIDI notes), error and partial-write reporting, preflight, verification, and any execution/sandbox restrictions.
- Installation, packaging, authentication/security and whether a separate Python-to-SDK bridge is required.
- Capability parity against the existing command matrix, including dispatch-only vs verified operations, transport/audition and recovery tests.

Build a capability/evidence comparison only at that point. Then decide whether to add an Extensions SDK adapter, keep OSC for uncovered functionality, or remain on OSC. Do not remove OSC until the replacement satisfies the agreed compatibility and host-safety gates. Do not claim SDK compatibility based on beta documentation or on the existence of a neutral interface.

## Acceptance criteria for this architecture update

1. Existing CLI, JSON, agent workflow and default Live 12/AbletonOSC behaviour are unchanged.
2. The application layer uses neutral musical operations and does not construct OSC paths or packets; backend-specific communication lives behind the adapter.
3. Backend substitution is demonstrable by tests without changing CLI command handlers or Session workflow policy.
4. The current command matrix, independent wire fixtures, coverage baselines, write-recovery checks and documented host verification remain intact or are strengthened.
5. No Extensions SDK code, placeholder implementation, experiments, dependencies, or assumptions about release API behaviour are introduced.
6. The resulting architecture is useful even if the SDK cannot replace AbletonOSC.

## Related documents

- [Current CLI contract](../README.md)
- [Capability roadmap](capabilities.md)
- [Test-hardening implementation plan](test-suite-plan.md)
- [Verification guide](verification.md)
- [Scratch Set recipe](scratch-set.md)
