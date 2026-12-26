# LiveOps

LiveOps inventories saved Ableton Live Projects and Sets and searches indexed library folders. It runs offline on Windows with Python 3.15 and has no runtime dependencies.

Run `liveops capabilities --json` to see which commands operate on disk, which support guided Live actions, and which host checks have been recorded. The report is available with Live closed.

For everyday use, follow the [release installer instructions](../README.md#install-the-windows-cli-releases). To work on LiveOps itself, run these commands from the AbletonOps repository root in PowerShell.

```powershell
py -3.15 -m venv .\liveops\.venv
.\liveops\.venv\Scripts\python.exe -m pip install .\liveops
.\liveops\path.ps1
liveops --version
liveops list-sets --root 'E:\Data\AbletonProjects' --json
```

The [PATH script](path.ps1) applies to the current PowerShell session and its child processes. Run it again in a fresh terminal. Use `./liveops/path.ps1 Status` to check which command PowerShell finds and `./liveops/path.ps1 Remove` to remove this checkout's LiveOps entry.

Omit `--json` for indented JSON. Pass `--include-backups` to list Sets from each Project's top-level `Backup` folder.

### Compatibility with LiveControl

Inventory, indexing, search and archive operations work with LiveOps alone. Automated sample loading, in-place Save and WAV verification require LiveControl integration API 1 in the same environment. Install both packages from the same checkout for these operations. The original LiveControl 0.3.0 release predates that API. Compare the [integration contract](../livecontrol/README.md#liveops-integration) when pairing independently built wheels.

## Output

| Field | Meaning |
| --- | --- |
| `root` | Absolute scan path, resolved when accessible. Relative input is resolved from the current directory. |
| `status` | `complete`, `partial`, or `error`. |
| `projects` | Folders identified by a real `Ableton Project Info` directory. Each entry has its `path`, `sets`, and `backup_sets`. Empty Projects are included. |
| `loose_sets` | `.als` files without a Project ancestor inside the scan root. |
| `issues` | Affected `path`, `code`, and `message` for filesystem errors and skipped links. |

Each Set record includes its absolute `path`, `size_bytes`, and UTC `modified_at` timestamp. A Set belongs to its nearest Project ancestor inside the scan root. To see membership when a Set is stored in a Project subfolder, scan from the Project folder or above it. The scan reads filesystem metadata and skips Project Info contents, symlinks, and junctions. Results reflect saved files observed during the scan. Active Set state and media dependencies are outside this command's scope.

For the next phase, use the [guided Set lifecycle checklist](../docs/development/liveops-lifecycle-verification.md) to exercise Live's file commands against disposable Sets and verify saved files through LiveOps inventory.

Exit status `0` indicates a complete scan. Exit status `1` indicates a partial scan with findings retained, or an unusable root. Exit status `2` indicates an argument error. With `--json`, argument errors also return a JSON `error` object on stdout.

## Library index

Run `liveops library setup` from any folder to configure and index your Ableton User Library.

```powershell
liveops library setup --json
```

Without root options, the first run checks the most recently modified Live library preferences and falls back to `Documents\Ableton\User Library`. Pass `--user-library 'D:\Ableton\User Library'` to use the location shown in Live's **Settings → Library**. LiveOps saves the config to `%LOCALAPPDATA%\AbletonOps\LiveOps\library.toml` by default.

Pass root options to configure the directories you choose. Setup adds missing root tables and preserves existing entries. If a named root already uses a different path, edit the config to change it. Add `--dry-run` to preview the roots without writing any files.

```powershell
liveops library setup --json `
    --user-library 'D:\Ableton\User Library' `
    --core-library 'C:\ProgramData\Ableton\Live 12 Suite\Resources\Core Library' `
    --factory-packs 'D:\Ableton\Factory Packs' `
    --projects 'D:\Ableton\Projects'
```

On later runs, `liveops library setup --json` refreshes every configured root. Use `--config-only` to save the config and index it later. If a refresh fails, the config stays saved and the command returns the same status and root diagnostics as `library refresh`. Correct the reported issue and rerun setup. For earlier releases, use the [PowerShell setup script](setup-library.ps1).

Edit that UTF-8 TOML file to add other folders, or pass `--config PATH` to use a separate config. TOML single quotes preserve Windows backslashes. Relative paths start from the config directory.

```toml
[roots.user]
path = 'C:\Users\You\Documents\Ableton\User Library'
source = 'user_library'

[roots.samples]
path = 'E:\Samples'
source = 'samples'
```

The available sources are `user_library`, `samples`, `places`, `projects` and `templates`. Root names are case-sensitive. The index has the same basename as the config with a `.sqlite3` suffix. Keep it outside all configured roots and give each config in a directory a different basename. LiveOps records the full config filename in the index and rejects another config that resolves to the same index. Existing indexes stay readable. Their first refresh uses matching root names, paths and sources to establish ownership. If you need to change those values and ownership cannot be established, refresh with the previous root definitions first or use a new config basename.

```powershell
liveops library refresh --json
liveops library search 'closed hat' --type sample --json
liveops library refresh --root samples
liveops library search --root user --limit 20
```

Search matches a literal substring in filenames or relative paths, ignoring case. Omit the query to browse. Optional `--root` and `--type` narrow results. Use `next_offset` with `--offset` for the next page. Pages default to 100 results and support up to 1,000. Matches include the root and source, absolute and relative path, type, size, UTC modification time, last-seen time and freshness. Each response includes coverage for the selected roots.

| Type | File extensions |
| --- | --- |
| `sample` | `.wav`, `.aif`, `.aiff`, `.flac`, `.ogg`, `.mp3` |
| `preset`, `rack` | `.adv`, `.adg` |
| `max_for_live_device`, `clip`, `groove` | `.amxd`, `.alc`, `.agr` |
| `set`, `template` | `.als`. Files under a `templates` root or under a User Library's top-level `Templates` folder are classified as templates. |

The index identifies files by extension and reads filesystem metadata. Live Browser tags, installed devices and plug-ins, content inside Packs, and file loadability require a separate check. [Ableton file types](https://help.ableton.com/hc/en-us/articles/209769625-Live-specific-file-types) · [Template Sets](https://help.ableton.com/hc/en-us/articles/209067189-Default-Set-and-Template-Sets) · [Audio formats](https://help.ableton.com/hc/en-us/articles/211427589-Supported-Audio-File-Formats)

Refresh publishes one complete snapshot per root. A successful refresh incorporates additions, renames and removals. If a refresh fails, exceeds its entry limit or is interrupted, search retains the prior results as `stale`. A root with no complete snapshot is `unindexed`. A handled index error is recorded as `error` when the index remains writable. A `scanning` last-attempt status means the attempt has no recorded outcome yet, which can also occur after forced termination. Refresh again to confirm current coverage. Search does not access the roots, and its exit status is `0` even when results are stale or roots are unindexed.

Refresh skips symlinks and junctions and reports them. Descendant skips allow the rest of the root to publish. Roots reached through a link are unavailable to the scan. `--max-entries` defaults to 1,000,000 filesystem entries per root. Refresh reports all issue counts and up to 100 issue details per root. It exits `0` when all selected roots complete, `1` on incomplete scans or index errors, `2` on invalid usage or configuration, and `130` on Ctrl+C. Both commands print indented JSON by default and compact JSON with `--json`.

### Discover and search Live's Browser

With the LiveControl Browser discovery hook staged and Live running, refresh a complete scope into the same
config-owned SQLite index used for filesystem searches. Instruments covers the direct root entries. Plug-ins covers
observed VST and VST3 device leaves under explicitly identified format branches.

```powershell
liveops library browser-refresh --config library.toml --scope instruments --json
liveops library browser-refresh --config library.toml --scope plugins --json
liveops library browser-refresh --config library.toml --scope drift-bass --json
liveops library browser-refresh --config library.toml --scope max-audio-device --json
liveops library browser-search 'Ozone Imager' --config library.toml --scope plugins --json
liveops library search 'Analog' --config library.toml --include-browser --json
```

Both search routes work with Live closed. `browser-search --id '<catalogue ID>'` selects one recorded item.
Use `--profile` to name another host profile and `search --browser-profile` to select it in combined results.
In combined results, Browser pagination uses `--browser-offset`. A partial or unavailable refresh keeps the last
complete observations and marks them stale. Observed visibility, local installation and destination loadability are
reported separately. The Browser tables have their own schema version and are an additive extension of the existing
index. Older LiveOps builds that support index version 2 can still search and refresh filesystem snapshots in the
same file.

`browser-resolve --id '<catalogue ID>' --set-open-plan .\open.json` checks that a saved result still identifies
one current Browser item. To attach reviewed musical evidence, use the exact catalogue ID and a separate annotation
file. `--use` matches a curated suitability label. `--favorites` filters for an explicit favorite in the annotation.

```powershell
liveops library browser-annotate --config library.toml --id '<Drift catalogue ID>' `
    --evidence .\examples\music\modern-house-bass\drift-browser-evidence.json --json
liveops library browser-search --config library.toml --use 'modern house bass' --json
```

An annotation records its author, date, source and any audition result. A future refresh retains it when the same
exact catalogue identity is observed again. [Drift audition](../docs/music/recipes/house-arrangement.md#release-comparison)

### Append the qualified native instrument

The Windows Live 12.4.17 host check covers Analog on a stopped, disarmed Set and an ungrouped MIDI track with
no instrument. Start from an observed [saved Set open](#open-a-saved-set) and the exact Analog catalogue ID. Live
can select the destination track and appended device. The bridge restores the target's disarmed state if Live arms
it during insertion.

```powershell
liveops library plan-native-insert --config library.toml --item '<catalogue ID>' `
    --track 'Instrument MIDI' --set-open-plan .\open.json --json > .\analog-preview.json
liveops library apply-native-insert --config library.toml --plan .\analog-preview.json `
    --expected-plan-id '<reviewed ID>' --json
liveops library verify-native-insert --config library.toml --plan .\analog-preview.json `
    --expected-plan-id '<reviewed ID>' --json
```

Review the exact preview before submission. After `dispatch_unknown`, use `verify-native-insert` to inspect the
effect. Submissions are recorded in the config-owned index and a pending attempt blocks another append on that Set
within the same index. A bridge restart or Set switch requires independent reconciliation. Guided loads remain
available for assets outside the qualified routes. [Host verification](../livecontrol/docs/verification.md#20-december-2026-guarded-native-insertion)

### Import a MIDI or audio Live Clip

On Windows Live 12.4.17 Suite, LiveOps can drop an indexed `.alc` from Live's Browser into an exact
empty Session slot and verify the result. This route requires the [LiveControl hook](../livecontrol/README.md#optional-livecontrol-remote-script-hook)
and the [sample bridge](#load-a-sample-through-liveops) for saved Set identity. Both hooks must be active.

1. Open a saved Set using a [Set open plan](#open-a-saved-set). Stop playback and recording, disarm the
   tracks, and show Session View. Choose a uniquely named, ungrouped track matching the clip type
   with no Session or Arrangement clips or devices.
2. Use `liveops library search --type clip --json` to find the exact indexed relative path. Add its
   containing folder to Live's Browser Places with a distinct name, open that Place, and leave the
   file and destination slot visible in the foreground Live window.
3. Create and review the plan. Keep the Browser, window and Session layout steady between preview
   and apply. Submit the exact approved plan once.

```powershell
liveops library plan-live-clip-load 'Clip Imports\House Uplifting 127 bpm.alc' --root user `
  --set-open-plan open.json --track '5-MIDI' --scene 4 --json |
  Set-Content -Encoding utf8 live-clip-plan.json
$clipPlanId = (Get-Content -Raw live-clip-plan.json | ConvertFrom-Json).id
liveops library apply-live-clip-load --plan live-clip-plan.json --expected-plan-id $clipPlanId --json
liveops library verify-live-clip-load --plan live-clip-plan.json --expected-plan-id $clipPlanId --json
```

Pass the same `--config` to each command when using a custom index. The preview pins the source
file bytes, opened Set, track and slot identities, Browser Place and UI drop points. The MIDI
route supports one clip with a zero-based loop matching its playback markers, up to 512
notes, and either an empty device chain or one named native rack. Live can rename and arm the
destination track during the drop. Read-back checks the MIDI notes and their exposed extended
fields, loop bounds, top-level rack identity, and whether any other Session slot or top-level
chain changed. Rack settings, sample playback, envelopes and expression require separate checks.

The audio route supports one unlooped, unwarped clip with unity gain, an empty device chain and
one WAV collected in the clip Project’s `Samples` directory. Add the Project directory itself
as the Browser Place. The preview pins the WAV hash along with the `.alc`. The read-back
confirms the resolved audio path, sample frames, playback and loop markers in seconds, pitch,
warp state and unity gain. Audio import requires the LiveControl hook with audio Live Clip
support. [Audio verification](../livecontrol/docs/verification.md#21-december-2026-guarded-audio-live-clip-import)

After an uncertain apply, use `verify-live-clip-load` with the original plan and approval ID.
The recorded attempt prevents a second drop. If the preview rejects a source or destination
outside this route, use an operator-controlled Browser drop and inspect the result in Live.

### Check Pack downloads and updates

On Windows Live 12.4.17 Suite with the English UI, select **Packs** in Live's Browser. Clear the search,
scroll to the download and update groups, and expand the ones you want to inspect. Leave the Live window
open and unminimized. OpenCode or your terminal can have focus while you run:

```powershell
liveops library pack-status --json
```

The report gives each visible group's count and exposed entries. A collapsed or partly visible group
can have a count with partial coverage. An absent group is reported as unknown. LiveOps reads the
current Browser display without activating its rows. It makes no request to refresh Live's account
or catalogue data. [Ableton Pack management](https://help.ableton.com/hc/en-us/articles/360011720599-Managing-Packs)

### Download an installed Pack's update

In the same English Windows Packs view, expand **Updates** and show the exact entry Live offers to
download. Keep Live in the foreground for each command. Preview the exact Pack and review its name
and the plan ID before submitting.

```powershell
liveops library plan-pack-download --pack 'Granulator III' --json |
    Set-Content -Encoding utf8 pack-download.json
$planId = (Get-Content -Raw pack-download.json | ConvertFrom-Json).id
liveops library apply-pack-download --plan pack-download.json --expected-plan-id $planId --json
liveops library verify-pack-download --plan pack-download.json --expected-plan-id $planId --json
```

Apply rechecks the reviewed row and keyboard focus, then sends one download action. LiveOps records
the attempt in its local application data before dispatch. A lost reply or an unchanged Browser label
can leave the result unverified. Run verification on the same plan to read back an explicit download
state. An unresolved attempt blocks another submission for the same Pack in that Live window.
The command stops at downloading. Use Live's separate install action when Live reports it ready.

### Append a qualified Browser resource

LiveOps also covers the exact `Deep Bass.adv` Drift preset, `808 Drifter.adg` rack, Relay VST2, Ozone Imager VST3
and the built-in Max Audio Effect. Select the destination track and its last top-level device if the chain has devices.
Use an empty-instrument MIDI track for the preset or rack and an audio track for the effects. Review the plan with
the same stopped Set, disarmed tracks and selection. LiveControl rechecks these conditions at submission and verifies
the resulting append, including the tested preset or rack parameters when available.

```powershell
liveops library plan-browser-load --config library.toml --item '<catalogue ID>' `
    --track 'Instrument MIDI' --set-open-plan .\open.json --json > .\browser-preview.json
liveops library apply-browser-load --config library.toml --plan .\browser-preview.json `
    --expected-plan-id '<reviewed ID>' --json
liveops library verify-browser-load --config library.toml --plan .\browser-preview.json `
    --expected-plan-id '<reviewed ID>' --json
```

Use verification after an uncertain reply. LiveOps records native and Browser attempts in the same index, and an
unresolved attempt blocks another append in the same Set within that index. [Guarded route evidence](../livecontrol/docs/verification.md#20-december-2026-guarded-browser-appends)

For a verified preset or rack append, save the test Set and use `browser-link-file` to associate the Browser record
with an exact indexed filesystem asset. LiveOps checks the saved device's original file reference and Browser source
identity against the reviewed plan. The link records its evidence separately from both observations.

```powershell
liveops library browser-link-file --config library.toml --root core_drift_bass `
    --plan .\browser-preview.json --expected-plan-id '<verified ID>' 'Deep Bass.adv' --json
```

## Preview a guided library load

Use `library search` to get the root name and exact `relative_path`, then preview the intended Set and destination. Give samples an empty Session scene and use a compatible device chain for presets and racks.

```powershell
liveops library plan-load 'Drums/Kick.wav' --root samples --set-title 'Scratch' --track 'Audio' --scene 2 --json
```

The preview checks index freshness, file location and saved metadata. It reports the resolved asset, intended placement and `host_verified: false`. Before loading in Live, confirm the active Set title and compatible target, recheck the file and slot or chain, then read back the result. A changed file, unindexed root or incompatible placement returns `load_plan_unavailable`.

For a destination check, save a fresh `livecontrol inspect --json` result and pass it with the Set title visible when taking that inspection. The preview checks the title and unique track name, and for a sample rejects MIDI tracks, missing scenes and occupied slots. It records the observed track order and slot status so you can compare them immediately before loading. The title is supplied separately because the LiveControl inventory omits it.

```powershell
livecontrol inspect --json | Set-Content -Encoding utf8 .\scratch-inspect.json
liveops library plan-load 'Drums/Kick.wav' --root samples --set-title 'Scratch' --track 'Audio' --scene 2 --inspection .\scratch-inspect.json --observed-set-title 'Scratch' --json
```

Save the preview to a JSON file and retain the original inspection. After dragging the sample into the slot in Live, capture a new inspection and `livecontrol clip audio --track-index <position> --scene <scene> --json`. Verify those observations before retrying an uncertain load.

```powershell
liveops library verify-load --plan .\plan.json --before .\scratch-inspect.json --after .\after.json --clip .\clip-audio.json --observed-set-title 'Scratch' --json
```

Verification checks that the expected slot filled with the indexed source path and that the rest of the inspected Session inventory matches. It allows Live to rename the destination track after import. A discrepancy returns `load_unverified`.

After a timeout, keep the original preview and inspection. Check Live for pending work or dialogs and capture a fresh inventory. If the slot is empty, omit `--clip`. The verifier reports that the outcome is still unknown because Live may still complete the operation. If the slot fills, capture its audio read-back and run verification again with `--clip`. A verified result closes the original attempt without another load. All verification commands are read-only.

For an indexed rack or preset, retain the destination inspection used for the preview and save `livecontrol device list --track-index <position> --json` for every Session track before the load. Note the expected device name in Live. After the load, capture the Session inspection and the same device lists again. Repeat each chain option once per Session track.

```powershell
liveops library verify-device-load --plan .\rack-plan.json --before .\before.json --after .\after.json `
    --before-chain .\track-1-before.json --before-chain .\track-2-before.json `
    --after-chain .\track-1-after.json --after-chain .\track-2-after.json `
    --observed-set-title 'Scratch' --device-name 'MPE Invert' --json
```

The result `device_name_and_order` verifies a single append to the target chain, matching names and positions on the other Session tracks, and an unchanged Session inventory. The device evidence is limited to the top-level display names and positions returned by LiveControl. Unchanged chains leave a timed-out load unresolved until further observation.

For an indexed preset, add `--expect-parameter 'NAME=VALUE'` to `plan-load` for each parameter that distinguishes it. Use the exact name and numeric value reported by LiveControl. After the load, capture `livecontrol device parameters` for the appended device and pass that JSON to `verify-device-load --parameters`. The verifier checks the track and device position as well as the expected values. A matching result reports `device_name_order_and_parameters`.

For a native device, use the exact name and category visible in Live’s Browser. The plan records both the Session inspection and the device lists, and checks that instruments and MIDI effects target MIDI tracks. Confirm the Browser item is still present and Live permits the append at the end of that chain before loading.

```powershell
liveops library plan-native-device 'CC Control' --category 'MIDI Effects' `
    --set-title 'Scratch' --track '2-MIDI' --inspection .\before.json `
    --before-chain .\track-1-before.json --before-chain .\track-2-before.json `
    --observed-set-title 'Scratch' --json
```

Save the output as the plan for `verify-device-load` and omit `--device-name` to use the name recorded in the plan.

### Load a sample through LiveOps

Install LiveControl in the same Python environment as LiveOps. Stock AbletonOSC lacks the Session audio import endpoint. Stage a separate copy of the pinned AbletonOSC Remote Script with the LiveOps extension.

```powershell
liveops library stage-sample-bridge --abletonosc 'E:\Live User Library\Remote Scripts\AbletonOSC' --output '.local-checks\sample-bridge\AbletonOSC' --json
```

Keep the original script outside the Remote Scripts directory as a backup. With Live closed, install the staged folder as `AbletonOSC` in Remote Scripts, then reopen Live with AbletonOSC selected in Settings. The staged version listens on `127.0.0.1` only and requires Live's Remote Script API to expose the active Set path and audio clip creation. Restore the original folder and restart Live to roll back.

Refresh the index and identify the sample's root and relative path. Open or verify the target Set with a [Set open plan](#open-a-saved-set), then preview an empty slot on an audio track and apply the returned ID.

```powershell
liveops library plan-sample-load --config library.toml --root samples --set-open-plan open.json --track '4-Audio' --scene 1 --json -- 'Kick.wav' |
    Set-Content -Encoding utf8 sample.json
$sampleId = (Get-Content -Raw sample.json | ConvertFrom-Json).id
liveops library apply-sample-load --plan sample.json --expected-plan-id $sampleId --json
```

LiveOps rechecks the indexed file and live inventory. The Remote Script checks the exact saved Set path and empty destination in Live before importing. LiveOps then verifies the clip audio path and Session inventory. After an uncertain result, use `library verify-sample-load --plan sample.json --expected-plan-id $sampleId --json` to read the slot without another import.

## Snapshot and restore a saved Project

Use a saved Project folder with an `Ableton Project Info` directory. Put the source and destinations under one explicit root. Review the preview before applying it. Both destination directories must be new, with existing parents.

```powershell
$root = (Resolve-Path .\scratch).Path
$source = Join-Path $root 'Example Project'
$archive = Join-Path $root 'Example Snapshot'
$restored = Join-Path $root 'Restored Project'
$snapshot = liveops archive snapshot --root $root --source $source --destination $archive --json | ConvertFrom-Json
liveops archive snapshot --root $root --source $source --destination $archive --apply $snapshot.preview_id --json
$restore = liveops archive restore --root $root --source $archive --destination $restored --json | ConvertFrom-Json
liveops archive restore --root $root --source $archive --destination $restored --apply $restore.preview_id --json
```

A snapshot contains a `project` directory and `manifest.json` with the file sizes, SHA-256 hashes, and directory list. Restore verifies the snapshot and publishes a verified Project directory. A changed preview or a destination collision stops publication. LiveOps stages writes beside the destination and leaves the source in place. These are saved filesystem copies. Use Live's File Manager to review external media, Packs, and plug-in requirements. The preview and result report dependency status as `unknown` until you verify the Project in Live.

Record the references observed in Live with `archive dependencies`. Relative media paths resolve from the Project directory. Repeat `--media` and `--requires` as needed, and keep a report for each Set you inspect.

```powershell
liveops archive dependencies --project $restored --media 'Samples/Kick.wav' --media 'E:\Samples\Bass.wav' --requires 'plugin:Example Synth' --json
```

Repeat `--set` to inspect the saved file references in specific Sets within the Project. The report checks collected project-relative paths and recorded absolute paths independently. When testing portability, use it to identify the exact external path to make unavailable before reopening the restored copy.

```powershell
liveops archive dependencies --project $restored --set 'Song.als' --set 'Song v2.als' --json
```

Saved-path checks cover project-relative references observed in Live 12.4.16 and local absolute paths. Other saved path forms report `unknown`. A Set that cannot be read returns a nonzero exit status and preserves findings for the other requested Sets. Keep checking plug-ins, Packs and Max for Live devices in Live.

The report classifies supplied media as internal, external, missing, or unknown. Runtime requirements accept `plugin:NAME`, `pack:NAME`, and `max_for_live:NAME`, with availability reported as unknown. The supplied-reference report describes the inspected paths. Use Live's File Manager across all Sets for dependency coverage before moving or retiring a Project.

## Open a saved Set

On Windows with Live 12.4.16 Suite, use the Set's full path. LiveOps records a fresh checkpoint in Live's log and looks for the exact path followed by a completed document exchange. A successful result reports `open_observed` and describes the observed open at that checkpoint. The log is a historical record, so refresh live state before a subsequent edit.

```powershell
$live = 'C:\ProgramData\Ableton\Live 12 Suite\Program\Ableton Live 12 Suite.exe'
$log = Join-Path $env:APPDATA 'Ableton\Live 12.4.16\Preferences\Log.txt'
liveops set plan-open --root 'D:\Music' --set 'D:\Music\Demo Project\Demo.als' --log $log --json |
    Set-Content -Encoding utf8 .\open-plan.json
liveops set apply-open --plan .\open-plan.json --live-executable $live --json
```

Use the actual installed executable path and an interactive Windows session with access to Live’s normal profile. The executable route requires Live to be closed. If Live is already open, use the fresh plan, choose Open in Live and handle any Save or Cancel prompt there, then run `liveops set verify-open --plan .\open-plan.json --json`. An incomplete or different open returns `open_unverified`. If the log rotates, capture a fresh plan before the next attempt.

The prepared Open dialog adapter accepts English Live 12.4.16 and 12.4.17 Suite. Resolve any unsaved changes first, then open Live's Open Document dialog. Add `--from-set 'Current Set Title'` to `plan-open` and omit `--live-executable` when applying. LiveOps rechecks that exact dialog, submits the full path, and waits for the log to confirm the exchange. Handle any unexpected prompt directly in Live.

## Save an open Set in place

Use the Windows adapter with Live 12.4.16 Suite in English and an already-saved Set with unsaved edits. Install LiveControl in the same Python environment and enable the [loopback-only AbletonOps bridge](#load-a-sample-through-liveops) so LiveOps can check the open Set's full path.

```powershell
liveops set plan-save --root E:\Projects --set 'E:\Projects\Song Project\Song.als' --json |
    Set-Content -Encoding utf8 save.json
$saveId = (Get-Content -Raw save.json | ConvertFrom-Json).id
liveops set apply-save --plan save.json --expected-plan-id $saveId --json
```

Keep Live in the foreground for Apply. The plan identifies the active file, its saved SHA-256 and the Live window. Apply checks those again, then sends Live's normal Save shortcut for the current edits. Success reports the previous and new SHA-256 after reading the saved Set and confirming that the same window has cleared its unsaved marker. For a new filename, use Save As.

If the result is `dispatch_unknown`, inspect Live and run `liveops set verify-save --plan save.json --json`. LiveOps records each submission attempt so the same approved plan cannot dispatch twice. Reopen the saved file before issuing new Set observation IDs.

## Verify a guided Save As

With the source Set active in Live, preview a fresh version beside it. Choose an exact track name that should appear in the saved output. A track name added or changed during the edit gives the check a way to distinguish the new version.

```powershell
liveops set plan-save-as --root E:\Projects --source 'E:\Projects\Song Project\Song.als' --destination 'E:\Projects\Song Project\Song v2.als' --track-name 'Bass Edit' --json |
    Set-Content -Encoding utf8 save-as.json
liveops set verify-save-as --plan save-as.json --json
```

Between those commands, use **Save Live Set As** in Live and confirm the planned destination. Cancel if Live reports a collision. Verification reads the complete compressed Set, checks the expected track, confirms the source SHA-256 is unchanged, and reports the new file's SHA-256. Confirm the active title in Live and reopen the new file by full path when the next operation requires a fresh Set observation ID.

On Windows with Live 12.4.16 Suite in English, LiveOps can fill and submit the Save As dialog. Use the verified open plan for the source Set and pass the exact current Set title before the edition suffix, including `*` when Live shows unsaved changes. Add `--open-dialog` to open the dialog when Live is foreground. When the dialog is already open, omit that flag. LiveOps can identify the single Save As dialog owned by the reviewed Live window while another window has focus.

```powershell
liveops set plan-save-as --root E:\Projects --source 'E:\Projects\Song Project\Song.als' --destination 'E:\Projects\Song Project\Song v2.als' --track-name 'Bass Edit' --set-open-plan open.json --from-set 'Song*' --json |
    Set-Content -Encoding utf8 save-as.json
$saveId = (Get-Content -Raw save-as.json | ConvertFrom-Json).id
liveops set apply-save-as --plan save-as.json --expected-plan-id $saveId --json
```

New previews use schema 3 and report `save_as_plan_v3`. Older executables reject this format before dispatch. Use current LiveOps and the current MCP bridge together. For a schema 1 or 2 preview, inspect Live and run `verify-save-as` with the current CLI. If the save still needs to happen, resolve any pending dialog and prepare a fresh preview. Keep the old plan and receipt for diagnosis.

LiveOps exclusively reserves the plan ID under `%LOCALAPPDATA%\AbletonOps\LiveOps\save-as-attempts` before submission. Copies in other folders share the reservation for that user. A definite pre-submission refusal releases it. Success, an uncertain reply or interruption after submission keeps it. If the receipt exists, use read-only verification. Moving machines or deleting receipts loses that local history.

Apply rechecks the reviewed dialog's handle and owner and the source hash, submits the new file path, and verifies the saved file and active title in the same Live process. The adapter stops at a collision prompt. If dispatch is uncertain, inspect Live and use `verify-save-as` with the same plan. Reopen the version you want to edit before reusing Set-scoped selectors. For the reopen, `set plan-open` can use `--open-dialog` when the clean source window is foreground.

## Set Arrangement fades in a saved copy

```powershell
$fade = @('set', 'fade', '--root', 'E:\Projects', '--source', 'E:\Projects\Song.als',
          '--destination', 'E:\Projects\Song Fades.als', '--track-name', '5-Audio',
          '--start-beat', '12', '--end-beat', '16', '--fade-in-seconds', '0.25', '--fade-out-seconds', '0.75')
$preview = liveops @fade --json | ConvertFrom-Json
liveops @fade --apply $preview.id --json
```

Use exact clip bounds from `livecontrol arrangement list` and a new destination beside the source Set. The workflow supports an unlooped, unwarped clip with initialized fades in the verified Live 12.4 saved layout. Supply either or both fade lengths in seconds. Keep the Set files on a filesystem that supports hard links for atomic publication. Open the new copy in Live to audition the edit. [Verification](../livecontrol/docs/verification.md#21-december-2026-saved-arrangement-fades)

## Relink or replace a saved Arrangement sample

```powershell
$edit = @('set', 'sample-reference', '--root', 'E:\Projects', '--source', 'E:\Projects\Song.als',
          '--destination', 'E:\Projects\Song Relinked.als', '--track-name', '5-Audio',
          '--start-beat', '12', '--end-beat', '16', '--reference-track', '4-Audio',
          '--reference-scene', '2', '--mode', 'relink')
$preview = liveops @edit --json | ConvertFrom-Json
liveops @edit --apply $preview.id --json
```

Load the desired WAV into a Session slot, keep it in the Project’s `Samples` directory and save the Set before planning. Relink checks Live’s recorded size and checksum and compares both file hashes when the original WAV is available. Use `--mode replace` for different audio with matching frames, sample rate and WAV channel layout. The verified Set copy retains the Arrangement clip's timeline bounds, warp settings and fades. Open the copy and use `livecontrol arrangement take-lanes` to confirm its resolved path. [Verification](../livecontrol/docs/verification.md#21-december-2026-saved-arrangement-sample-references)

### Promote a whole audio take

```powershell
$edit = @('set', 'comp', '--root', 'E:\Projects', '--source', 'E:\Projects\Song.als',
  '--destination', 'E:\Projects\Song Comp.als', '--track-name', 'Guitar',
  '--start-beat', '12', '--end-beat', '16', '--take-lane', '3', '--json')
$preview = liveops @edit | ConvertFrom-Json
$preview
liveops @edit --apply $preview.id
```

Get the lane position and exact song-beat span from `livecontrol arrangement take-lanes`. The saved Set must contain a whole, unlooped and unwarped audio clip on each lane at those same bounds. The clips must have compatible saved IDs and no clip envelopes or crossfade. Keep the selected take’s WAV in the Project’s `Samples` directory. The copy retains the take lanes and puts the chosen take’s audio, markers and fades in the main lane. Open the copy in Live to audition the resulting comp. [Verification](../livecontrol/docs/verification.md#21-december-2026-saved-arrangement-take-promotion)

### Replace an Arrangement volume point

```powershell
$edit = @('set', 'volume-point', '--root', 'E:\Projects', '--source', 'E:\Projects\Song.als',
  '--destination', 'E:\Projects\Song Volume.als', '--track-name', 'Guitar',
  '--start-beat', '4', '--beat', '8', '--end-beat', '12', '--linear-gain', '0.25', '--json')
$preview = liveops @edit | ConvertFrom-Json
$preview
liveops @edit --apply $preview.id
```

Use the exact song beats of the three existing points in the Arrangement Track Volume lane. The middle point is replaced, and the immediate neighbors constrain the edit. Gain is a linear amplitude multiplier with 1 for unity and 0 for silence. Open the saved copy to audition the edited lane. [Verification](../livecontrol/docs/verification.md#21-december-2026-guarded-arrangement-volume-point)

### Reorder saved tracks

```powershell
$edit = @('set', 'track-order', '--root', 'E:\Projects', '--source', 'E:\Projects\Song.als',
  '--destination', 'E:\Projects\Song Ordered.als', '--track-name', 'Guitar',
  '--to-position', '4', '--json')
$preview = liveops @edit | ConvertFrom-Json
$preview
liveops @edit --apply $preview.id
```

Choose the track’s exact saved name and the final one-based position among the ordinary tracks. This workflow supports ungrouped, unlinked audio and MIDI tracks with standard external, Main or disabled routing. It copies all track material and leaves returns after the ordinary tracks. Live recomputes the numeric prefixes of automatic track names on reopen. Check the preview’s resulting names before applying. [Verification](../livecontrol/docs/verification.md#21-december-2026-saved-track-reorder)

### Verify a frozen and bounced delivery track

Save a MIDI source Set and make two additional copies in its Project. In Live, freeze the
ungrouped track in the first copy and save it. Use **Bounce Track in Place** on the frozen track
and save the result as the audio copy. Keep Live’s generated `Samples/Processed/Freeze` and
`Samples/Processed/Bounce` media in the Project.

```powershell
liveops set verify-bounce --root 'E:\Projects' --source 'E:\Projects\Piano MIDI.als' `
  --frozen 'E:\Projects\Piano Frozen.als' --bounced 'E:\Projects\Piano Audio.als' `
  --track-name 'Piano' --json
```

Verification compares the saved MIDI source and frozen notes, then compares the frozen and
bounced audio clips, playback bounds, warp anchors and WAV hashes. It checks the target track’s
output, volume and pan and the neighboring track identities. Keep the MIDI Set for further edits.
The result reports the verified track and its audio files. [Verification](../livecontrol/docs/verification.md#21-december-2026-guided-freeze-and-bounce-verification)

## Render a Main WAV

The Windows adapter dispatches from a prepared **Export Audio/Video** dialog in English Ableton Live 12.4.16 Suite. It uses the .NET Framework 4.x compiler and Windows UI Automation in the same interactive desktop as Live. Install LiveControl in the LiveOps environment to reuse its PCM verification.

```powershell
.\liveops\.venv\Scripts\python.exe -m pip install .\liveops .\livecontrol
```

Stop transport, show Arrangement View and confirm the intended clips, mixer and routing. Open the export dialog and set Main, the range, stereo PCM WAV, 48000 Hz, 24 bit, and No Dither. Turn off Render as Loop, Normalize, Create Analysis File, MP3 and video. Main includes active returns. LiveOps finds the prepared Export and WAV Save dialogs by their Live window owner if focus changes.

```powershell
New-Item -ItemType Directory -Force .\renders | Out-Null
liveops render plan --set 'LC Two Clip Render' --start-beat 8 --length-beats 8 `
    --constant-tempo 120 --output .\renders\double-dry.wav --json |
    Set-Content -Encoding utf8 .\render-plan.json
liveops render apply --plan .\render-plan.json --json
liveops render verify --plan .\render-plan.json --json
```

Use the exact Set title from Live, including an unsaved-change asterisk when displayed. Beats are zero-based quarter-note beats in sixteenth-note increments. The translation assumes 4/4 throughout the range. `--constant-tempo` asserts constant tempo across the export range. LiveOps checks the displayed tempo and signature. For this example the dialog shows start `3.1.1`, length `2.0.0`, and the plan expects 192,000 frames. Confirm musical playback, routing and automation in Live before planning.

Apply rechecks the window and dialog, invokes Export and Save, waits up to 120 seconds, verifies the staged WAV, and publishes with a no-overwrite rename. An interruption after Export is invoked can return `dispatch_unknown`. Inspect Live's dialog and run verify with the original plan. A complete staging file returns `verified_staged_wav`, including when a different file occupies the destination. Once Live finishes and the destination is clear, run `liveops render recover --plan <plan.json> --sha256 <verified digest> --json` with the `wav.sha256` from verify. This publishes the staged WAV without calling Live again. A new automated plan verifies the final output against the digest recorded in staging before publication. Older plan files can report WAV metadata with `provenance: "unrecorded"`. Keep the plan and staging directory for recovery.

With `--adapter guided`, plan works offline, apply prints the export handoff, and verify reads the file after a manual export. Omit `--constant-tempo` in guided mode when the expected frame count is unknown. [Host verification](../livecontrol/docs/verification.md#6-december-2026-liveops-main-wav-render)

## Export named stems

LiveOps uses one **Selected Tracks Only** export to render the named Arrangement tracks over a common
range. The Windows adapter was verified on English Live 12.4.17 Suite. The loopback sample bridge
and [saved Set open plan](#open-a-saved-set) identify the active document. Choose a fresh output
directory under an existing folder. Each selected track must have a distinct Windows-safe name.

1. In Arrangement View, stop transport and select the exact track headers. Enable Arrangement playback
   for the intended tracks. Open Export Audio/Video and choose **Selected Tracks Only**.
2. Set the shared start and length, allowing room for any required tails. Prepare stereo 48 kHz,
   24-bit PCM WAV with no dither, normalization, Render as Loop, analysis file, MP3 or video.
   Set **Include Return and Main Effects** explicitly. Assert the tempo only if it is constant
   throughout the range and the Set is in 4/4.
3. Review the plan JSON, then apply the exact plan ID. Use the visible Set title and include the
   trailing `*` if the Set has unsaved changes.

```powershell
liveops render plan-stems --set 'Scratch Mix' --set-open-plan open.json `
  --track Drums --track Bass --start-beat 0 --length-beats 16 --constant-tempo 124 `
  --effects off --out-dir .\exports\stems-v1 --json |
  Set-Content -Encoding utf8 stem-plan.json
$stemPlanId = (Get-Content -Raw stem-plan.json | ConvertFrom-Json).id
liveops render apply-stems --plan stem-plan.json --expected-plan-id $stemPlanId --json
liveops render verify-stems --plan stem-plan.json --json
```

LiveOps checks the exact output filenames and verifies the shared frame count, PCM format, and
SHA-256 of every WAV before publishing the entire directory. If dispatch is uncertain, run
`verify-stems` on the same plan. A complete staged bundle can be published with
`liveops render recover-stems --plan stem-plan.json --sha256 <bundle-sha256> --json`. Recovery
requires the digest returned by verification and an unoccupied destination. It makes no export call.

## Tests

The [command matrix](tests/command-matrix.tsv) ties each parser leaf to a success scenario. Every route also runs a process-level invalid argument check for JSON and exit status. Run the Windows tests from the repository root after installing LiveOps and LiveControl into the same environment.

```powershell
.\liveops\.venv\Scripts\python.exe -m unittest discover -s liveops/tests -v
```

## Retire a saved Project

Retirement renames an inactive Project to a fresh sibling directory. First snapshot the source, restore it separately and open every restored Set in Live. Check the media and runtime requirements for each Set and resolve any references to the source Project from other Projects. Close the source Project in Live before applying. Use `--confirm-reviewed` only after those checks pass. The CLI verifies the files on disk and relies on you for the Live and dependency checks.

```powershell
$retired = Join-Path $root 'Example Project (Retired)'
$retireArgs = @('--root', $root, '--source', $source, '--destination', $retired,
                '--archive', $archive, '--restored', $restored)
$retirement = liveops archive retire @retireArgs --json | ConvertFrom-Json
liveops archive retire @retireArgs --apply $retirement.preview_id --confirm-reviewed --json
```

The source, archive payload and reopened restore must match the snapshot manifest. LiveOps checks for changes to the verified entries immediately before renaming. Keep the source closed and avoid concurrent edits to all three folders through apply. If Live changed files in the restore during review, investigate those changes before proceeding. If the rename fails or its outcome is unclear, check both paths and verify the snapshot before issuing another apply. To undo retirement, close the retired Project in Live, confirm the original path is vacant, then rename the retired directory back.

## Render one Session clip for analysis

### Listen from the open Set

With Ableton Live 12.4.16 or 12.4.17 Suite on Windows, stop transport and save the
source Set in its Project. Use checkout builds of LiveControl and LiveOps and have
local Ollama running with `gemma4:12b`. Use an existing output folder outside the
source Project. An example for Live 12.4.17 follows.

```powershell
liveops audio listen-session --track Bass --scene 1 --root 'E:\Data\AbletonProjects' `
    --output-root .\listening-runs --log "$env:APPDATA\Ableton\Live 12.4.17\Preferences\Log.txt" --json
```

LiveOps checks that the saved Set is clean, copies the Project, verifies and bounces
the exact Session slot, saves the scratch copy when necessary, and reopens the
original Set before sending the WAV to Gemma. Windows may require you to bring Live
to the foreground. If restoration is uncertain, the JSON result identifies the
original Set and the run directory for inspection. If Gemma reports that it could
not hear the clip, the verified WAV is available for another analysis without
another bounce. The output folder keeps the disposable Project, WAV and receipts.
The [OpenCode Session audio profile](../sdk/experiments/opencode/README.md#listen-to-the-open-session-from-opencode)
exposes the same workflow as one action.

### Guided bounce

Use compatible checkout builds of LiveOps and LiveControl. In Live 12.2 or later, open
a disposable Project copy using a [Set-open plan](#open-a-saved-set). Stop transport,
show Session View and select only the intended clip. The first version supports an
active MIDI or warped audio clip with playback markers matching a loop that starts at
zero. Keep the loop under 30 seconds at the Set tempo.

```powershell
liveops render plan-session-clip --track Bass --scene 1 --set-open-plan .\open.json `
    --output .\Bass.wav --json |
    Set-Content -Encoding utf8 .\bass-bounce.json
$bounceId = (Get-Content -Raw .\bass-bounce.json | ConvertFrom-Json).id
```

Review the Set path, track, scene, and loop length. In the disposable Set, invoke
**Bounce to New Track** once from the selected Session clip. Live creates a track
below the source and deactivates the original clip in the copy.

```powershell
liveops render verify-session-clip --plan .\bass-bounce.json --expected-plan-id $bounceId --json |
    Set-Content -Encoding utf8 .\bass-receipt.json
$result = Get-Content -Raw .\bass-receipt.json | ConvertFrom-Json
```

If the result is `source_observed`, Live still holds the bounce WAV open. Save and
close the disposable Set, then publish from the receipt. Live can trim preallocated
space when it closes the file. LiveOps rechecks the same file and its audio frames.

```powershell
if ($result.status -eq 'source_observed') {
    $result = liveops render publish-session-clip --receipt .\bass-receipt.json `
        --expected-receipt-id $result.receipt_id --json | ConvertFrom-Json
}
if ($result.status -eq 'verified_output') {
    liveops audio analyze --wav $result.wav.path --expected-sha256 $result.wav.sha256 --json
}
```

Verification checks the saved Set identity, the added track and exact slot, and
the bounced WAV reference and frame count. When Live writes two passes, LiveOps
uses the loop markers to export the second pass. It preserves the sample format
and returns the output WAV's SHA-256. If verification fails, inspect the new track and file
before attempting another bounce. OpenCode can run the CLI steps with shell access.
Use the WAV and SHA-256 returned here for the opt-in audio MCP profile.

## Analyze a WAV with local Gemma

Run Ollama locally on its default port with the `gemma4:12b` model installed. Use an
existing PCM WAV up to 30 seconds long and 24 MiB. For a bass from the open Set, export a
short Arrangement range where the bass is playing with [named stems](#export-named-stems),
or [render a Session clip](#render-one-session-clip-for-analysis). Take the Bass WAV and
its SHA-256 from verification.

```powershell
liveops audio analyze --wav .\exports\stems-v1\Bass.wav --model gemma4:12b --json
```

The default question asks about bass timbre and complementary pad and lead patches. Use
`--prompt` to ask your own listening question or include tempo and harmony. Use
`--expected-sha256` to pin the input to the verified export. The result includes the WAV
path, digest and audio metadata alongside the model's answer. The answer reflects the
model's interpretation. Audition suggested patches against the original in Live.

The request sends the audio to Ollama at `127.0.0.1:11434`. The command works from the
saved WAV, so you can retry an inference failure with the same file. For OpenCode, see
the [opt-in audio MCP profile](../sdk/experiments/opencode/README.md#listen-to-a-verified-wav-from-opencode).

## Releases

Release Please tracks LiveOps separately, starting with `liveops-v0.1.0`. Use Conventional Commits such as `fix(liveops): handle a missing folder`. The release PR maintains the changelog and updates the version used by both `liveops --version` and the wheel metadata.

Use the [local PowerShell runner](../README.md#local-development-checks) for checkout and installed wheel checks. For a GitHub release, run **AbletonOps release** manually on `main` to prepare the release PR, then run it again after merging. It verifies the tagged wheel on Windows and attaches it and its SHA-256 checksum to the draft. To retry verification or upload, run it with the existing LiveOps draft tag as `release_tag`.
