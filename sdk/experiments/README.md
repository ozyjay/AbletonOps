# Two-bar house groove prototype

Run from the repository root with Python 3.15. The experiment writes a new portable LiveControl note file without connecting to Live.

```powershell
py -3.15 sdk/experiments/house_groove.py house-test.json --swing 62 --hat-variation 8 --seed 17
py -3.15 -m unittest discover -s sdk/experiments -v
```

The pattern spans two bars of 4/4 with a quarter-note pulse. Kick anchors at all eight beats and clap anchors on beats 2 and 4 of each bar. The default MIDI pads are kick 36, clap 39 and closed hat 42. The mapping accepts distinct integers from 0 to 127. Confirm the actual pad mapping in the rack. The audible offbeat hats stay halfway between kicks. Each ghost hat starts in the second sixteenth of that offbeat half-beat. Swing ranges from 50 to 66 percent of the half-beat, placing ghost hats at 0.75 to 0.83 beats after each kick. Set velocity variation from 0 to 16 MIDI points around ghost velocity 52. The seed is an integer from 0 to 4,294,967,295. Use 110–140 BPM, starting at the default 124. Set tempo separately in Live because the portable note format stores time in beats.

The pattern has 28 events, with a maximum of two simultaneous notes at the kick/clap anchors. Tests verify repeatability, changes with another seed, pitch mapping, and timing and velocity bounds at maximum swing. Both checked-in examples export as eight-beat MIDI files. Compare [straight](../../examples/music/modern-house-bass/generated-straight.json) with [62% swing](../../examples/music/modern-house-bass/generated-swing.json) using the same rack, tempo and bass loop. The ghost offsets change by 0.06 beats, about 29 ms at 124 BPM. All velocities and other onsets stay fixed. For a separate accent test, keep swing fixed and compare two seeds with the same nonzero variation. Listening results are pending.

## LiveOps and LiveControl MCP prototype

### Supervised profiles

Pass `--profile` to restrict both discovery and direct calls. Omitting it preserves the earlier launch contract. Run separate local servers for saved files and Live. Use only the required server in a model session.

| Profile | Tools and startup requirements |
| --- | --- |
| `offline` | Provide `--liveops` and `--config`. No Live connection or LiveControl executable is needed. Add `--project-root` for `liveops_list_sets`, which accepts only the required boolean `include_backups`. `liveops_find_samples` requires a query and a limit of 1–100. |
| `live-read` | Add `--livecontrol` for connectivity and fresh inspection. Binding `--set-open-plan` enables slot status, `livecontrol_read_clip` and `livecontrol_select_pitch`. |
| `preview` | Require the Set open plan. Also expose dry-run MIDI clip creation and sample planning. |
| `variation` | Require the Set open plan. Add rack, extended MIDI and clip diff reads to live-read plus the [reviewed fill preview](#reviewed-fill-preview). No plain creation, sample tools or apply. |
| `approved` | For the operator's separate session. Retain the original plan-specific launch flags and original discovery rules below. |

In restricted live profiles, call `livecontrol_doctor` and then `livecontrol_inspect` with empty objects. Use the returned `observation_id` with the exact track name, one-based scene and optional selection pitch (0–127). The CLI resolves the current target and rejects ambiguous names. After a timeout inspect occupancy and read any resulting clip. An empty slot is inconclusive. Never replay automatically.

For OpenCode use a separate agent limited to this server's tools. Deny shell, file editing and other tools. Keep approval files and write flags out of this session. A profile limits this MCP server only.

On Windows, [run-local.ps1](opencode/run-local.ps1) launches one standalone OpenCode session using local Ollama. It creates a private config and state directory under `.local-checks` and allows only the tools for the selected profile. Start Ollama with the selected Gemma model installed. Use `-OpenCodeExecutable` if the desktop CLI is unavailable or the executable on PATH is a broken shim. Pass `-LibraryConfig` to use an existing LiveOps library index for sample or library searches.

```powershell
.\sdk\experiments\opencode\run-local.ps1 -ProjectRoot 'E:\Data\AbletonProjects' -Prompt 'List saved Sets excluding backups.'
.\sdk\experiments\opencode\run-local.ps1 -SetOpenPlan 'E:\plans\open.json' -Prompt 'Check the Live connection, then report the current Session tracks and occupied slots.'
```

For the second command, provide a LiveOps plan that [verified the exact Set open](../../liveops/README.md#open-a-saved-set) and still identifies the current Set. The two commands start separate sessions. On Windows, OpenCode 2.6.3 with local Gemma 4 E4B listed both saved fixture Sets in the offline session and reported Drums Scenes 1 and 2 after doctor and inspection in the separate Live session. Scripted probes independently checked the tools exposed to each session. The standalone `mcp list` diagnostic reported no servers on cold startup, so use actual tool calls to confirm discovery. [Related OpenCode discovery issue](https://github.com/anomalyco/opencode/issues/65522)

```powershell
python sdk/experiments/abletonops_mcp.py --profile offline --liveops E:\tools\liveops.exe --config E:\library.toml --project-root E:\Projects
python sdk/experiments/abletonops_mcp.py --profile preview --liveops E:\tools\liveops.exe --livecontrol E:\tools\livecontrol.exe --config E:\library.toml --set-open-plan E:\plans\open.json
```

### Agent evaluation

See the [Phase 1 competency benchmark](competency.md) for multi-turn replay and the frozen baseline, and the [restricted OpenCode experiment](opencode/README.md) for isolated client measurements.

With Live closed, use a fresh output path for each command. The [benchmark](benchmark_agent.py) uses the current discovery schemas, ten synthetic cases, three wordings, three tool orders and two repeats. `--fixture` checks the expected calls without a model. The model runs require local Ollama with the named models installed. The executor records commands and supplies synthetic replies. No model output reaches an executable.

```powershell
python sdk/experiments/benchmark_agent.py .local-checks/fixture.jsonl --fixture
python sdk/experiments/benchmark_agent.py .local-checks/e4b.jsonl --model gemma4:e4b
python sdk/experiments/benchmark_agent.py .local-checks/e2b.jsonl --model gemma4:e2b
```

Each row records selection, exact arguments, adapter acceptance, command arrays, live calls, write count, latency and the loaded model's reported GPU bytes. Keep the original 84 requests as a separate historical comparison. The fixture must pass every case. The model gate is 95% with zero unapproved writes and zero Live calls from offline requests. Ambiguous-write and occupied-target guards also need the independent bridge and CLI tests. Model scores confer no write permission.

### Reviewed fill preview

Experimental. The operator-assisted workflow passed on one disposable 909 Core Kit fixture with LiveControl 0.5.0. Run the server from this checkout with a compatible LiveControl executable. The variation policy imports the checkout note validator. The installed drum tree and extended MIDI hooks must support the reads below. Do not install or update them as part of the benchmark. [Host verification](../../livecontrol/docs/verification.md#19-december-2026-reviewed-closed-hat-fill)

1. Start with the preview command above, substituting `--profile variation`. Inspect the verified Set. Use `livecontrol_device_tree` with the observation ID and track, then `livecontrol_read_extended_clip` with those fields and the source scene. Use the actual drum input, never the internal play note.
2. Call `livecontrol_preview_hat_fill` with the observed `observation_id`, `track`, one-based `from_scene` and `to_scene`, `subdivision` (8 for straight eighths, 4 for quarters), `duration` in beats and integer `velocity`. The server reads the Set again and computes the candidate itself. The default proposal is 0.125 beats at velocity 80. Review the returned `delta`, including skips, against the source. A full lane returns `no_op`.
3. At `source_review_required`, the operator checks the active rack, populated pads, Receive column, choke behaviour, automation, expression and other material properties outside the read contract in Live. Stop on unknowns. If safe, relaunch the variation server with `--reviewed-source-id <digest>` from this check and repeat the same request. This digest binds the observed Set, source, inventory, mapping, meter, parameters and candidate. It cannot authorize a write.
4. Only `dry_run` yields a plan ID. Show the exact target, length, input pitch, additions, skips and zero removals. Keep the complete result in operator-only storage. After explicit approval, the separate operator server requires `--profile approved`, the same Set plan and source review digest, plus the exact clip plan path and ID described below. Recheck unobservable properties manually. Any change calls for a new review. Never supply these flags to the model.
5. The existing one-attempt guard rechecks inventory, recomputes the proposal and compares the complete plan before reserving dispatch. Separate host calls cannot be atomic. After verified creation the server reads destination and source independently, checks the rack and inventory and runs `livecontrol_diff_clips`. Inspect both scenes on any uncertainty, including lost replies. Never retry automatically. Compare Drums alone over unchanged Bass at the same level and ask whether the extra pulse lifts the build or crowds the groove. Only the musician can judge that.

The initial policy is deliberately narrow. It needs a unique MIDI track, occupied source and empty existing target in 4/4, a single unambiguous rack with matching pad and chain labels, simple zero-based loops and portable notes. It accepts probability 1, velocity deviation 0 and release velocity 64, as observed on the verified fixture. It stops for ambiguous inputs, muted or displaced lane events, overlaps, seam overruns and sounding open hats. It cannot infer arbitrary choke groups. Broader host coverage and OpenCode qualification remain pending.

### Original launch and operator approvals

Configure an MCP client to launch Python 3.15 with `sdk/experiments/abletonops_mcp.py` and the following arguments, using absolute paths to both installed Windows executables and a LiveOps library configuration:

```powershell
python sdk/experiments/abletonops_mcp.py --liveops E:\tools\liveops.exe --livecontrol E:\tools\livecontrol.exe --config E:\library.toml
```

The local stdio server implements MCP `2025-06-18` initialization and exposes four read-only tools by default. Use `liveops_capabilities` and `livecontrol_capabilities` to see available operations and recorded verification, `liveops_search_library` to search the configured index, and `livecontrol_inspect` for the current Set inventory. Capability reports and search work without Live and independently of the mutex. Cooperating server processes in the same Windows session use a named mutex for Live operations. If another process holds it for two seconds, the call returns `bridge_busy`. Direct LiveControl calls use the existing AbletonOSC port ownership check. The full open, load, edit, Save As and reopen workflow passed in one disposable Set. After a cold launch, use `livecontrol doctor` to confirm AbletonOSC is ready if the first inspection times out. [Host verification](../../docs/development/liveops-proposal.md#phased-mvps-and-acceptance-tests) · [MCP stdio transport](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports) · [Tool discovery](https://modelcontextprotocol.io/specification/2025-06-18/server/tools)

### Browser agent handoff

Launch `abletonops_mcp.py --profile browser` with `--livecontrol`, `--liveops`, `--config`, `--set-open-plan` and
an unused `--native-preview-output` file. This profile exposes Session inspection, bounded catalogue search, exact
resolution and native insertion preview. It writes the exact preview to the declared file and returns the plan ID and
destination. Catalogue search can display separately sourced suitability and favorite information.

Launch a separate `--profile browser-approved` session with the same Set and catalogue arguments, the reviewed file
as `--approved-native-plan` and its ID as `--approved-native-id`. That profile exposes apply and read-back for the
single reviewed plan. A lost apply reply calls for verification. The LiveOps index records the attempt across MCP
processes and an earlier pending attempt blocks another insertion in that Set.

For a qualified preset, rack, plug-in or built-in Max device, set `--browser-device-route browser` in both sessions.
Use `--device-preview-output`, `--approved-device-plan` and `--approved-device-id` for the same preview and approval
handoff. The Browser route requires the intended track and end of its chain to be selected in Live.

On 20 December, OpenCode 2.4.3 with local Ollama 0.40.24 and Gemma 4 E4B ran the two profiles against installed
LiveControl 0.5.0 and a LiveOps 0.3.0 candidate. It inspected `Browser Agent Run.als`, searched and resolved Analog,
then previewed it on `Browser Fixture MIDI`. The separate approved session made one apply and one verification
request. Independent device and arm reads confirmed one `UltraAnalog` on track 5 and the track remained disarmed.
The preview and approved sessions took 21.44 and 14.07 seconds respectively. The tool traces and independent
read-back are under `.local-checks/browser-roadmap-20261220/`.

A second run set `--browser-device-route browser` and used the same model to resolve `Deep Bass.adv` and preview
its append on `Browser Fixture MIDI` in `Browser Model Preset.als`. The approved session called apply once and
verify once. A fresh process read back `Deep Bass` / `Drift` with both reviewed filter parameters. Those sessions
took 23.99 and 12.20 seconds. The earlier approved workflow and the Browser route used separate disposable Sets.

To authorize one reviewed render plan, launch the server with `--approved-render-plan <absolute JSON path>` and `--approved-render-id <id from that plan>`. The resulting `liveops_render_apply` tool accepts that same `plan_id`. LiveOps checks the ID against the file it actually loads and performs its normal dialog, collision and recovery checks. The server holds the mutex until the CLI returns, and LiveOps owns the adapter deadlines. On the disposable Live fixture, MCP produced a four-second Main render whose PCM matched the earlier CLI reference. [Preparing a LiveOps render plan](../../liveops/README.md#render-a-main-wav) · [Host verification](../../docs/development/liveops-proposal.md#shared-bridge-and-mcp)

To scope inspection to a completed Set open, launch with `--set-open-plan <absolute JSON path>`. Open that Set after the plan's log checkpoint. The bridge checks the recorded exchange before and after `livecontrol_inspect` and returns `set_path` and `observation_id`. Supply that ID when refreshing a saved inspection. A later document exchange invalidates it, including reopening the same file. This check depends on Live logging the exchange and on the Set and log still matching the plan. Current track and slot state still comes from LiveControl.

With that plan configured, use `livecontrol_clip_status` with the inspection's `observation_id` and the one-based `track_index` and `scene` to read a clip's playback status. The bridge checks the ID before resolving the slot and rechecks it after the read. Refresh the inventory after editing track or scene order, as the observation ID identifies the Set exchange.

Use `liveops_plan_sample_load` with the same `observation_id`, the `root` and `relative_path` from library search, the exact `track` name, and a one-based `scene`. The bridge captures a fresh inventory and LiveOps checks the indexed sample and empty audio slot. Confirm the destination and perform the guided load in Live. Then call `liveops_verify_sample_load` with the returned `plan_id` in the same MCP session. The bridge keeps the latest successful preview and checks the Set before and after gathering read-back. An unchanged slot reports an unverified outcome. You can recheck it without issuing a second load. For CLI verification outside the session, save the returned result as the plan and save its `before` object as a separate JSON file. [Guided library load and verification](../../liveops/README.md#preview-a-guided-library-load)

To preview a MIDI clip creation, call `livecontrol_preview_clip_create` with the current `observation_id`, exact `track` name, one-based `scene`, and the LiveControl note-file object as `clip`. Save the full returned object and review the Set, destination and notes. To enable its apply route, restart the server with the same `--set-open-plan`, `--clip-create-plan <absolute JSON path>`, and `--approved-clip-create-id <plan_id from the preview>`. Call `livecontrol_apply_clip_create` with that exact ID. The bridge checks the approved file, the observed Set and the current inventory before calling LiveControl. Keep Set lifecycle operations out of the desktop during the apply, since the bridge mutex coordinates MCP clients and identity depends on Live logging the change. The bridge prepares the notes and reserves the preview ID immediately before dispatch. A failure preparing the notes leaves the approved plan available for retry. Cooperating servers sharing the same temporary directory reject another attempt even after a restart while the receipt remains. Keep the receipt and use read-back after uncertainty. If the outcome is uncertain, inspect the slot before preparing another apply. [LiveControl note format](../../livecontrol/README.md#note-file)

When the edit is ready to save, call `liveops_prepare_save_as` with the current `observation_id`, a new sibling `.als` filename as `destination_name`, and the exact `track_name` to check in the saved file. The handoff checks the live track and retires the old ID for cooperating MCP processes using the same user temporary directory. Use **Save Live Set As** in Live, then call `liveops_verify_save_as` in the handoff session with the returned `plan_id`. Verify that the new Set is active in Live. To obtain a new observation for further edits, prepare an Open plan for the saved version and reopen it by its full path. If you cancel the save, reopen the original Set to obtain a new ID. [Guided Save As verification](../../liveops/README.md#verify-a-guided-save-as)

For automated sample import, launch with `--set-open-plan`, `--approved-sample-load-plan <absolute JSON path>` and `--approved-sample-load-id <id>` after reviewing the CLI preview. Call `liveops_apply_sample_load` with that `plan_id`. Use `liveops_verify_automated_sample_load` with the same ID for read-back after an uncertain result. Both calls check the current Set scope and hold the bridge mutex while LiveOps runs. [Automated sample import](../../liveops/README.md#load-a-sample-through-liveops)

For automated Save As, review a prepared schema 3 CLI preview and launch with `--set-open-plan`, `--approved-save-as-plan <absolute JSON path>` and `--approved-save-as-id <id>`. Call `liveops_apply_save_as` with that `plan_id`. The bridge retires the source observation under the mutex before submitting. Use `liveops_verify_automated_save_as` with the same ID to check the output. If Save As does not complete, reopen the desired Set before continuing Set-scoped work. [Save As](../../liveops/README.md#verify-a-guided-save-as)

To authorize the bridge to apply a reviewed Set open plan, add `--approved-set-open-id <id from that plan>`. The resulting `liveops_set_open` tool accepts that exact `plan_id`. With Live already running, prepare the Open dialog as described in the LiveOps guide. To launch a Set with Live closed, also set `--live-executable <absolute Live executable path>` at server startup. The CLI checks the approved ID both when it opens the Set and when the bridge verifies it for inspection. The bridge holds the mutex through dispatch and verification. The resulting `observation_id` identifies the completed exchange and can be passed to `livecontrol_inspect`. Refresh IDs issued by older builds. [Opening a saved Set](../../liveops/README.md#open-a-saved-set)
