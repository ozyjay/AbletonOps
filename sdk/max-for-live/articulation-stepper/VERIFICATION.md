# Verification record and provenance

Date: 22 November 2026 (Australia/Brisbane).

## Repository context

Inspected local README and Axiom Pro guide plus remote `ozyjay/AbletonOps` tree at `6fc36888db73369f58529faee60c024928c5c378` and its development roadmap. No `AGENTS.md` appeared in either the local workspace inventory or remote tree. Followed README conventions: dated primary sources, no factory samples/SDK bundles, no assumed repository license. The original OneDrive workspace was a partial file copy without `.git`; no commit, branch, PR, or remote update was made during initial implementation.

## Completed

- Python build succeeds using standard library only.
- Eleven automated test groups pass, including 512 relative decoder cases; both endpoints; reverse direction; accelerated magnitude; neutral consumption; channel/CC filtering; notes and non-CC pass-through; running status; real-time interleaving; system messages; generated-note release/retrigger/flush; old channel release before configuration change; silent pre-ready restore; explicit resync; throttle; configuration bounds; instance isolation; container framing/JSON agreement; patch references and parameter inventory.
- Tests execute the exact runtime file in a simulated Max environment. Task scheduling and Live parameter restoration are simulated or statically inspected, not certified by these tests.
- Inspected the installed `E:\Programs\Ableton\Live 12 Suite\Resources\Misc\Max Devices\Max MIDI Effect.amxd` framing: `ampf`, 4, `mmmm`, `meta`, 4, 0, `ptch`, payload size (little endian), JSON plus NUL. Generated container uses that observed MIDI-effect framing; no undocumented binary format stability is assumed.

## Host attempt and limits

Live 12 Suite and its bundled Max executable are installed. Max launched to its Welcome screen, but window automation returned inconsistent focus/cached-element results. After an attempted file open, no patch window was observed and Max windows disappeared from the available inventory; the cause is unknown. A separate process launch failed with Windows `{Illegal System DLL Relocation}`. No successful patch render, Max Console inspection, or in-host MIDI execution was established. Do not interpret this attempt as a pass or a confirmed device-specific crash.

The existing Live Set contains a Cello Solo Rack with Legato, Staccato and Pizzicato chains and an Articulation Macro; its note/CC switching map was not established. The device was not installed in that Set. Its hypothetical default keyswitches must not be described as a verified mapping for this Rack.

## Pending acceptance

| Check | Status / observation |
| --- | --- |
| Installed Live exact version and Max exact version | Not recorded; Welcome screen identified Max 9 |
| `.amxd` accepted and JS dependency resolved | Pending |
| Device Presentation layout | Pending visual QA |
| Actual Max JS and Task test harness | Pending |
| Live MIDI Monitor note and CC output | Pending |
| Live Set state/configuration recall | Pending |
| Frozen standalone dependency packaging | Pending |
| Axiom firmware, custom patch, input/output ports | Pending |
| Hardware detents, acceleration, direction, endpoints | Pending |
| Instrument map and audible articulations | Pending |

Use the ordered acceptance procedure in README.md and replace pending entries with measured observations, including failures.

## Sources checked

Primary documentation, accessed 22 November 2026:

- [Cycling '74 — Creating MIDI Effects](https://docs.cycling74.com/userguide/m4l/live_midieffects/): MIDI track signal path, `midiin` and `midiout`.
- [Cycling '74 — Creating Max for Live Devices](https://docs.cycling74.com/userguide/m4l/live_creatingdevices/): template-based authoring workflow.
- [Cycling '74 — Freezing Max for Live Devices](https://docs.cycling74.com/userguide/m4l/live_freezing/): packaging runtime dependencies.
- [Cycling '74 — js reference](https://docs.cycling74.com/reference/js/): classic JavaScript object.
- [Cycling '74 — Task API](https://docs.cycling74.com/apiref/js/task/): deferred release scheduling and cancellation.
- [Cycling '74 — pattr reference](https://docs.cycling74.com/reference/pattr/): inspected persistence options; final patch uses Live parameter UI objects instead of a custom pattr blob.
- [Ableton — Live 12 Max for Live manual](https://www.ableton.com/en/live-manual/12/max-for-live/): device workflow and dependencies.
- [M-Audio — Axiom Pro User Guide](https://static.bhphotovideo.com/lit_files/75902.pdf): manufacturer-authored historical manual hosted by a retailer; printed control assignment list/endless encoders discussion, PDF pages 31–37, and HyperControl customization context. Establishes available relative modes, not a measured byte capture from this keyboard.
- [AbletonOps roadmap](https://github.com/ozyjay/AbletonOps/blob/6fc36888db73369f58529faee60c024928c5c378/docs/development/roadmap.md): Max for Live boundary for continuous MIDI effects.

No proprietary samples, factory patch content, credentials or third-party code are included. No license is inferred for AbletonOps; choose a project license before external distribution if required.

## Local clone migration — 22 November 2026

Transferred the project and its Axiom companion guide to the existing local clone at E:\Data\GithubProjects\AbletonOps (origin https://github.com/ozyjay/AbletonOps.git, branch main, HEAD 3098dd80810e4b7801f2bfadb192e0258521f39b). All ten transferred files were hash-verified before rebuilding. Existing uncommitted work was preserved; README received additive project links and a corrected implementation-status paragraph. Build and all eleven automated test groups pass in the local clone. Host and hardware checks remain pending. No commit, pull, checkout, or remote update was performed.

## Actual Max testing and Live load failure — 22 November 2026

- Automated test suite rerun successfully before host tests.
- Added a separate empty MIDI track in the existing unsaved Live Set and added the local Stepper folder to Live's browser. The existing Cello Solo track was not intentionally modified.
- Loading the initial generated AMXD immediately triggered Live's serious program error notice. The crash report contains an access violation in MaxPlug.dll; this identifies the failing module, not a proven root cause.
- Preserved CrashRecoveryInfo.cfg, CrashDetection.cfg, Undo, Crash, BaseFiles and Log.txt under E:\Data\Ableton\Migration Backups\2026-11-22-stepper-load-recovery. These local diagnostics stay outside Git. Live was restarted and offered Set recovery; automated controls could not activate the startup modal. User was asked to click Yes. Successful recovery has not yet been observed.
- Opened Stepper Test.maxpat in the actual bundled Max 9 standalone runtime. Console confirmed input CC20 value 65 steps states 0 -> 1 -> 2 -> 2, with CC32 outputs 25 and 26 only on changes. Value 63 steps 2 -> 1 -> 0 -> 0, with outputs 25 and 24 only on changes.
- In that same actual Max runtime, switched to keyswitch mode and sent state 0. Console confirmed bytes 144,24,100 followed by 128,24,0. This verifies the Task callback executes; exact release timing was not measured.
- The original full MAXPAT opened and rendered in standalone Max. Corrected generated AMXD project metadata to include the complete empty project structure from the installed MIDI template, normalized object IDs to obj-N, and specified object inlet/outlet counts. In particular, live.menu has three outlets, as shown in the installed Cycling '74 help patch; the previous generated control metadata incorrectly declared two.
- The rebuilt AMXD opened as an additional Articulation Stepper Presentation window in standalone Max. These combined corrections have not yet been isolated individually to prove which caused the Live failure.
- Added a regression group checking canonical box IDs, explicit port counts, connection bounds, menu enums, button mode and required device project fields. Twelve automated test groups now pass, including 512 decoder cases.

Remaining: finish user-assisted Set recovery; load the corrected AMXD in a saved/disposable Live test Set; verify its UI controls, MIDI pass-through/output, Set recall and frozen dependency packaging; then test the Axiom encoder. Do not describe the current AMXD as Live-verified yet.

## Automated rerun on 9 December 2026

The existing test suite passed all 13 groups with portable Node.js 24.23.0 on Windows, including 512 decoder cases, SysEx recovery and the generated device checks. The transcript is in `.local-checks/live-extensions-runtime-24.23.0/articulation-stepper-tests.txt`. The Live device and Axiom hardware checks remain deferred.
