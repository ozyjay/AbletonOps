# LiveOps guided Set lifecycle verification

Use Live for the file commands and LiveOps for disk verification. Put the test Project under a fresh directory inside the workspace. Use a disposable source Set and a disposable template, with a recognizable track name in each. Record the Live edition, build and locale, plus `liveops --version`. Identify the active Set by its window title and by the track name after each switch. Treat unsaved edits according to the dialog and record the user's choice.

From PowerShell, create a fresh scratch root and take an inventory. Use the installed `liveops` executable or the repository virtual environment.

```powershell
$fixtureRoot = Join-Path (Resolve-Path .).Path ('.local-checks/lifecycle-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $fixtureRoot
liveops list-sets --root $fixtureRoot --json
```

Keep each inventory with the host observation. Hash any source files before and after a case that should preserve them. Check the full destination in Live's save dialog and use unique filenames for successful saves.

| Case | Action in Live | Verify |
| --- | --- | --- |
| New and first save | Create a new Set, add a recognizable track name, and save it to a new path under the scratch root. | Title and track name match. The inventory shows a Project marker and the saved Set as a member. |
| Save | Change the track name again and save the active Set. | Active title stays on the same Set. The file hash changes and reopening restores the second track name. |
| Save As | Save the active Set as a distinct filename in the same Project. | Active title switches to the new filename. Inventory shows both Sets and the previous file hash matches its baseline. |
| Save a Copy | Save a copy under a third filename. | Inventory shows the copy. Active title remains on the current Set. Open the copy afterward and check the track name. |
| Open | Open the original saved Set by its full path. | The title and expected track name identify the original. Existing file hashes match their baselines. |
| Template | Create a Set from the disposable template and save to a new path. | The template's track name appears in the new Set and the template source hash is unchanged. |
| Cancel an unsaved switch | Make an unsaved change and attempt to open a different Set. Cancel when prompted. | The current title and unsaved change remain visible. Source hashes are unchanged. |
| Save or discard an unsaved switch | On separate disposable copies, choose Save in one prompt and explicitly confirm Discard in another. | Save updates the original on disk before switching. Discard preserves the original hash. Verify the destination identity in both cases. |
| Collision or unexpected dialog | Attempt Save As at a name that already exists and cancel at the collision prompt. If another dialog appears during a run, record it and pause. | The existing file and active Set are preserved. Capture the dialog text and inventory before retrying. |

## Host checks on 6 December 2026

Windows and Live 12 Suite, English UI, with LiveOps `0.1.0` and LiveControl `0.2.0` through AbletonOSC. The fixture root was `.local-checks/lifecycle-51445cd32a674a96adceb9dea09aa7c1`.

- **Save As, Save a Copy and Open.** Save As changed the active title to `LC Audio Fixture` and created an `LC Audio Fixture Project` entry in LiveOps. The source Set's SHA-256 matched its baseline. Save a Copy added `LC Audio Fixture Copy.als` to the same Project and kept the original title active. Open switched to `LC Audio Fixture Copy`. The Arrangement clip still appeared at song beat 8 and the Session clip resolved to the original external WAV. The saved `LC Audio Fixture.als` hash remained unchanged.
- **New and first save.** New opened `Untitled` with empty Session slots. After naming the first track `LO Lifecycle Seed`, first save switched the title to `LO New Fixture`. LiveOps identified a distinct `LO New Fixture Project` containing the Set.
- **Save and reopen.** Renaming the track to `LO Lifecycle Saved` and using Save kept the same Set title and changed the file hash. A fresh Open restored the new name, which LiveControl verified.

- **Collision.** Save As to `LC Audio Fixture Copy.als` showed an overwrite prompt. Choosing No and then cancelling Save As kept `LO New Fixture` active. SHA-256 checks matched for all existing fixture Sets and the backup.
- **Cancel or save an unsaved switch.** Opening the audio fixture while the track name was `LO Unsaved Switch` prompted to save. Cancel kept `LO New Fixture*` open, preserved the rename in memory, and left saved file hashes unchanged. Choosing Yes when creating a new Set then changed the saved fixture's hash and opened `Untitled`.
- **Template.** Opening the stock `Vocal Recording.als` from Templates instantiated `Untitled` with the `Vocal` track at 105 BPM. A first save created the separate `LO Vocal Template Fixture` Project. LiveOps listed the saved instance, LiveControl read `Vocal`, and the installed template's SHA-256 matched its baseline. [Ableton template behavior](https://www.ableton.com/en/live-manual/12/managing-files-and-sets/#template-sets)

Host inventory and read-back transcripts are under `.local-checks/20261206-171524-c729d69c`. The [LiveOps development proposal](liveops-proposal.md#phased-mvps-and-acceptance-tests) defines the remaining acceptance criteria and later phases.

## Host checks on 9 December 2026

The operator quit Live without saving the disposable `LC Audio Fixture Copy`, which held the unsaved track rename `LO Discard Probe`. LiveOps cold-opened the exact sibling `LC Audio Fixture.als`. The log verified the new Set exchange, LiveControl read track 4 as `4-Audio`, and both saved SHA-256 values matched the pre-test values. Evidence is under `.local-checks/explicit-discard-host`.

For the in-app check, the operator opened `LO In-App Discard Destination.als` and confirmed choosing **Don't Save** for `LO In-App Discard Source`. LiveOps observed that exact Set exchange in the same Live process. Track 4 read back as `4-Audio`, the probe name was absent from the saved source, and both Set SHA-256 values matched their pre-test values. Evidence is under `.local-checks/in-app-discard-20261209-220754`.

The in-place Save command uses the active saved path from the loopback AbletonOSC bridge and the Windows window identity. It accepts one reviewed dirty Set, dispatches Live's Save shortcut and verifies the rewritten file in the same window. Checkout and installed tests cover rejection of a same-named Set at another path, an external file change and a second dispatch after an uncertain outcome. [Save in place](../../liveops/README.md#save-an-open-set-in-place)

In Live 12.4.16 Suite on Windows, the installed CLI saved `LO Save Check.als` in place after LiveControl renamed track 4 to `LO In-Place Save Proof`. An independent verify call found the same output hash and the clean window. LiveOps reopened the exact file, LiveControl read back the renamed track, and direct inspection found the name in the saved Set. The sibling reference Set kept its original hash. The wheel and transcripts are under `.local-checks/plain-save-host-20261209-022919`.

For the next phase, LiveOps refreshed a workspace sample root and a read-only Core Library rack root. Search resolved the generated `LC Test Signal.wav` and the installed `MPE Invert.adg` to distinct absolute paths with fresh coverage. These are candidates for verifying a guided sample or rack load and subsequent device or clip read-back. The `lifecycle-library-*.json` transcripts record the resolved paths.

## Prepared Open on Live 12.4.17

On Windows with English Live 12.4.17 Suite, the installed candidate LiveOps 0.3.0 observed the Open Document dialog owned by the disposable `house1 Qualification` window. The operator opened the dialog with Ctrl+O. The adapter submitted the exact reviewed path of `909 Qualification.als` once. The Live log confirmed the document exchange and a separate LiveControl inventory identified the 909 Set. The original and disposable source files matched their baseline copies. Evidence is in `.local-checks/qualification-supervised-house1/`.

Both the checkout and the candidate wheel passed all 69 LiveOps tests with LiveControl 0.5.0 available for the optional integration checks.

## 20 December 2026 Browser catalogue

The existing config-owned SQLite index retained its filesystem snapshot through Browser refreshes. On Windows Live
12.4.17 Suite, it recorded 32 direct Instruments entries, 32 VST2/VST3 devices, 34 Drift Bass presets and racks, and
one qualified built-in Max Audio Effect. Two Relay observations remained distinct by format. Temporarily hiding the
VST2 source exposed a different Plug-ins layout without explicit format folders. The partial attempt kept both Relay
rows and marked the previous snapshot stale. The original plug-in preference was restored.

After the guarded Deep Bass append was verified and saved, LiveOps matched the saved device's Browser origin to the
reviewed catalogue identity. The saved device also recorded the exact indexed Core Library `Deep Bass.adv` path.
Combined search returned both observations with their separate evidence and freshness. With Live closed, a Browser
refresh reported unavailable, the last complete Browser snapshot remained searchable, and the pre-Browser LiveOps
binary returned the same filesystem-only result as the handoff binary against the updated index.

The curated `modern house bass` search returned the reviewed Drift entry. A fresh live resolution found that exact
resource, and an independent track read showed Deep Bass running as Drift in the disposable Set. Offline verification
matched the two original stereo 48 kHz/24-bit recordings byte-for-byte to the A/B/B/A segment sequence in the
listening comparison. The earlier listener verdict and the audition settings remain attached to the durable ID.
[Audition recipe](../music/recipes/house-arrangement.md#release-comparison) · [Host and offline evidence](../../.local-checks/browser-roadmap-20261220/)
