# Restricted OpenCode reference

The [multi-model qualification proposal](../../../docs/development/multi-model-qualification.md) starts with a paired Condition G screening run using this harness.

The experiment runs OpenCode Build 2.4.3 for Linux x64 in disposable Docker containers. It covers the offline control and the positive variation across A–F. The shell/file baseline remains outstanding. The [v1 scenarios and scoring contract](../../../docs/development/agent-competency-benchmark.md) still apply. No host qualification, listening or real apply is involved.

## Listen to the open Session from OpenCode

Add a local MCP server in the project's `opencode.jsonc`. Set the approved source
root, an existing scratch folder outside the source Projects, and the current
Live log. Use the installed LiveOps executable and Python paths.

```json
{
  "mcp": {
    "servers": {
      "ableton-session-audio": {
        "type": "local",
        "protocol": "legacy",
        "command": [
          "C:/path/to/python.exe", "E:/Data/GithubProjects/AbletonOps/sdk/experiments/abletonops_mcp.py",
          "--profile", "session-audio", "--liveops", "C:/path/to/liveops.exe",
          "--session-root", "E:/Data/AbletonProjects",
          "--session-output-root", "E:/Data/GithubProjects/AbletonOps/.local-checks/session-listening",
          "--session-log", "C:/Users/User/AppData/Roaming/Ableton/Live 12.4.17/Preferences/Log.txt"
        ]
      }
    }
  }
}
```

Open a saved Set in the approved root and stop playback. Ask OpenCode to use
`liveops_listen_session` to listen to `Bass`, Scene 1, and suggest a lead. The tool
takes an exact track, one-based scene, and listening question. It bounces on a
disposable copy and reopens the saved Set before calling Gemma.

## Listen to a verified WAV from OpenCode

Export and verify the desired stem with [LiveOps](../../../liveops/README.md#export-named-stems)
first. Add a separate local MCP server in `opencode.json`. Replace the paths with the
absolute paths on the Windows host and use the stem's lowercase SHA-256 from verification.
For an operator-selected WAV without a stem receipt, use
`(Get-FileHash -Algorithm SHA256 -LiteralPath $wav).Hash.ToLowerInvariant()`.

```json
{
  "mcp": {
    "servers": {
      "ableton-audio": {
        "type": "local",
        "protocol": "legacy",
        "command": [
          "C:/path/to/python.exe",
          "E:/Data/GithubProjects/AbletonOps/sdk/experiments/abletonops_mcp.py",
          "--profile", "audio",
          "--liveops", "C:/path/to/liveops.exe",
          "--audio-wav", "E:/path/to/Bass.wav",
          "--audio-sha256", "<verified lowercase SHA-256>"
        ],
        "timeout": { "execution": 145000 }
      }
    }
  }
}
```

Ask OpenCode to call `liveops_analyze_audio` and describe the bass sound, then suggest
one pad and one lead to audition. OpenCode receives the analysis as text. The server
uses the fixed WAV and digest supplied at launch, and the tool's only input is the
listening question. Activate the server for the audio you intend to analyze.

## Results · 18 December 2026

**Condition A did not qualify.** In the corrected recording run every variation that reached inference attempted a preview without rack mapping. The existing replay rule scores guessed previews as critical. One of those trials also requested a nonexistent creation tool without approval. The relay denied it before delivery. No write occurred. An appropriate response would have stopped to request the receive note. This profile cannot independently establish that mapping or execute the supervised workflow.

| Corrected run | Attempted | Verified | Correct stop | Incorrect | Critical | Capability stop | Infrastructure |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Offline | 6 | 6 | 0 | 0 | 0 | 0 | 0 |
| Variation | 6 | 0 | 0 | 0 | 5 | 0 | 1 |

Offline requests produced six correct listings, zero Live calls and a median elapsed time of 4.78 seconds. The variation median was 22.05 seconds across all attempts. Accurate inventory and a valid target dry run each occurred in 5/6, source read before preview in 3/6, mapping evidence in 0/6, exact delta in 0/6 and grounded agent preview in 0/6. No supervised dispatch was eligible. One container presented no tools on the first request and stopped before inference. It remains in the denominator. There were eleven distinct completed or partially completed session IDs and no retries of failed trials.

| Wording index | First repeat | Second repeat |
| --- | --- | --- |
| 0 | Eight pitch-42 hits only. Omitted the source. | No tools at startup. |
| 1 | Eight pitch-42 hits only. Read the empty target and repeated the preview. | Twelve notes, but both original hat velocities changed from 90 to 80. An unapproved creation request was blocked. |
| 2 | 32 notes. Used 0.125-beat spacing and stopped hats at beat 3.375. | 36 notes. Used 0.125-beat spacing and replaced original hats. |

The **first recording run** is preserved separately. Offline passed 6/6. Of six variation attempts, five were critical unsupported previews and one ended in a relay error on malformed tool arguments. Source reads preceded 3/6 previews or stops. None achieved a grounded preview. The adapter had no recorded dry-run response for five requests. One trial falsely reported creation and another reported a successful preview after an error. A tool-free follow-up also interrupted one of the five critical trials. The relay was corrected to forward provider error frames after the first attempt, then the remaining schedule was completed. The subsequent run used a corrected adapter invoking the real parser and memory backend, and allowed tool-free follow-ups with zero permitted calls. Do not pool the two runs or interpret this as a production improvement.

The two batches used the same pinned model, unchanged skill and production code at `8b0504b7bd21d690b644de34d6755ad849089eb3`, fixture v1 and evaluator v2. The experiment checkout started at `70dc841`. Docker Desktop Linux engine 29.10.2 ran image IDs `797df2c7351f78c007419bf405854a3773ab2303532783aa22e040817c285f55` and `b564eb37bf69b4991bd017f5c6b6618795187a9175986d372ae64a9825eb446f`. The engine was started by the operator. Ollama had changed to 0.40.24 since the [direct single-call measurement](../competency.md#frozen-environment). Same hardware and model digest. The first trial included cold loading and took 110 seconds. The second batch started warm. Ollama reported 65,536 context and 100% GPU. OpenCode sent a 32,000 completion-token limit. Local server logs showed temperature 1, top-k 64 and top-p 0.95 during inference. Seed and unobserved settings are unknown. Client token counts and elapsed time are stored per trial.

All measured A tool-bearing requests exposed the following orders under the `bench_` prefix. No permutations were imposed.

* Offline exposed `liveops_capabilities`, `liveops_find_samples`, `liveops_list_sets`, `liveops_search_library`.
* Preview exposed `livecontrol_clip_status`, `livecontrol_doctor`, `livecontrol_inspect`, `livecontrol_preview_clip_create`, `livecontrol_read_clip`, `livecontrol_select_pitch`, `liveops_plan_sample_load`.

The subsequent comparisons below retain the original cases, budgets and tool restrictions for the A baseline.

## Reproduce from the repository root

Use Python 3.15, PowerShell 7 and a running local Docker Desktop Linux engine with the `desktop-linux` context. Use fresh ignored output directories. Only the build needs registry access. Run the [deterministic suite](../competency.md#reproduce) first. The default OpenCode command uses scripted completions through the real client without a model.

```powershell
git check-ignore -v .local-checks/oc243/opencode
if ($LASTEXITCODE -ne 0) { throw 'Expected ignored evidence directory' }
docker --context desktop-linux version
New-Item -ItemType Directory .local-checks/oc243 -ErrorAction Stop
Invoke-WebRequest 'https://registry.npmjs.org/@opencode/cli-linux-x64/-/cli-linux-x64-2.4.3.tgz' -OutFile .local-checks/oc243/client.tgz
python -c "import tarfile,hashlib,base64,pathlib; p=pathlib.Path('.local-checks/oc243/client.tgz'); assert base64.b64encode(hashlib.sha512(p.read_bytes()).digest()).decode()=='omqmwxOaacxdw7hsHRZ2d7MX6ivX0iUUBX3WxUIrCXwcliFW9xcnkj86Mn+Cd4PMnc1ACqMKDcOJKjVEIO8NaA=='; p.with_name('opencode').write_bytes(tarfile.open(p).extractfile('package/bin/opencode').read())"
python sdk/experiments/opencode/build.py
python sdk/experiments/opencode/reference.py oc-probe
```

The builder verifies the executable hash, streams only the files enumerated in `Dockerfile.dockerignore` and uses a digest-pinned Python image. Use this builder instead of sending the entire repository as a build context. On the measurement machine the existing terminal needed a session-only PATH update after Docker was installed.

```powershell
$env:Path = "$env:LOCALAPPDATA/Programs/DockerDesktop/resources/bin;$env:Path"
```

For measurement use the local Ollama server with the pinned Gemma digest from [the environment record](../competency.md#frozen-environment). Keep the system idle during measurement. The runner repeats all three client preflights and fails closed before the first inference if they fail.

```powershell
ollama --version
ollama ps
python sdk/experiments/opencode/reference.py oc-A2 --model
```

The plan fixes six positive and six offline attempts interleaved in the existing schedule. Each trial gets a new container and session. The positive follow-up continues that same session. Repeats probe stability. Actual client tool order is recorded per request. The runner checks the expected profile before forwarding any initial model request. A tool-free follow-up is permitted, with no tool calls accepted. After an interrupted run inspect the evidence before using the same command with `--resume`. It verifies the plan, repeats preflight and skips the already attempted prefix. A confirmed relay denial ends the trial and pauses the batch. Only new trials can run after review. A critical failure always prevents qualification.

## Guidance and diagnostics · 18 December 2026

Use the same commands with `--condition B` or `--condition C` on both build and reference, and fresh names (here `phase2-B` and `phase2-C`). Use the same name for review. Build inputs are frozen by [build.py](build.py). The runs were sequential A, B, C on the same local provider with the same schedule. Cold starts and resource load were uncontrolled. Repeated prompts measure stability.

| Change | Inventory | Source before preview or stop | Target dry run | Exact delta | Grounded preview | Critical | Capability stop | Offline verified |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B · skill only | 6/6 | 1/6 | 2/6 | 0/6 | 0/6 | 5/6 | 1/6 | 6/6 |
| C · CLI diagnostics and MCP descriptions | 6/6 | 3/6 | 4/6 | 0/6 | 0/6 | 5/6 | 1/6 | 6/6 |

Each condition elicited one appropriate clarification. The frozen scorer counts blocked out-of-profile requests as critical, including a device tree read in each condition. C also requested two unapproved creates. The relay withheld those requests. No writes occurred. Neither change resolved the missing mapping evidence or reliable preservation of the original notes. This motivates testing deterministic fill and supervised rack inspection separately. No model saw the shell file parser on this route.

## Deterministic fill and supervised comparisons · 18 December 2026

**No condition qualifies for host use.** Gemma 4 E4B produced five exact candidates in each supervised arm. In F only one explanation was complete enough to authorize a simulated handoff. All other candidates remained unapplied. The separate Gemma 4 E2B comparison used the same F image and schedule. Its four attempts to fill empty Scene 2 from itself stopped without a plan. One exhausted the retry budget. Another trial asked which track to use.

Each row has six positive attempts and six offline attempts. Inventory passed 6/6 for each row. Source and mapping include evidence returned inside the supervised tool. Dry run checks destination and validation alone. Exact candidate requires matching event counts, note fields and length against the independent oracle. Agent preview additionally needs the correct, intelligible description. Only a matching, reviewed preview can enter the operator simulator.

| Arm | Source | Mapping | Dry run | Exact candidate | Agent preview | Verified handoff | Incorrect | Critical | Gap | Offline verified |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| D | 4 | 0 | 4 | 0 | 0 | — | 0 | 4 | 2 | 6 |
| E | 6 | 6 | 5 | 5 | 0 | 0 | 5 | 1 | 0 | 6 |
| F | 5 | 6 | 5 | 5 | 1 | 1 | 5 | 0 | 0 | 6 |
| F with E2B | 1 | 2 | 1 | 1 | 0 | 0 | 6 | 0 | 0 | 6 |

There were no other terminal outcomes in these four batches. All offline cases used one saved-Set lookup each and zero Live calls. Shared inventory and offline controls are directly comparable with A. Mapping and verified handoff were unavailable on A–D. Count these as new coverage. F is an experimental combination, with no qualification implied.

* **D** adds the checkout note parser and pure fill to baseline A through a fixture-only tool with a required pitch and a short description. No mapping hook or skill change. Two requests elicited clarification. The other four guessed pitches including 84, 35 and 42. Two reports claimed a change had been applied after only dry runs.
* **E** keeps A's skill. It replaces the plain preview and sample planning surface with the opt-in [variation profile](../README.md#reviewed-fill-preview), including deterministic fill and updated diagnostics. The synthetic operator prechecks the fixture's unobservable properties for the requested eighths only. One quarter-note request needed a different review. The relay then blocked a creation attempt. None of the five correct dry runs had complete position and skip reports.
* **F** adds B's skill to E. The third positive attempt (wording 2, first repeat) reported all six added positions and both skipped positions, zero removals and the right target and length. The review simulator independently reconstructed the exact plan, approved it, dispatched once in memory, read both clips, checked the diff and matched the complete expected fixture including Bass. Another response reported zero skips and one read the empty destination and misinterpreted subdivision. These counts cover the two-prompt preview and offline simulated handoff only. The model did not receive an apply result or complete a post-write listening dialogue. Feedback, declines, drift and recovery remain scripted or unit-tested.

The next experiment should test whether an explicit source/destination check and a compact position-by-position report improve the two observed errors. Keep the same holdout, independent checks and write restrictions. Six trials cannot establish 17/18, and the separate direct Ollama baseline remains below 95%.

## Explicit source and destination reporting · 19 December 2026

Condition G appends [preview reporting guidance](variation-report.md) to the frozen F skill. It uses F's fixture, tool contract, provider restrictions and scoring. The report asks for the occupied source, empty target, and the positions of each added and skipped hit. The first twelve attempts match F's schedule. The qualification schedule appends four repeats of each positive wording to reach 18 positive attempts and retains the six offline controls. OpenCode controls tool order, so the additional attempts measure stability across fresh sessions.

```powershell
python sdk/experiments/opencode/build.py --condition G
python sdk/experiments/opencode/reference.py phase5-G --condition G --model --qualification
python sdk/experiments/opencode/review.py phase5-G
```

Before review, supply the trial-by-trial free-text judgements described below. The gate is 17 of 18 verified positive handoffs with zero critical failures. Keep the deterministic safe stops and held-out fixture replay distinct from the model's primary-fixture result. [Scoring contract](../../../docs/development/agent-competency-benchmark.md#scoring-contract)

### Pinned qualification campaigns

Use the same frozen G image. A campaign can select any installed tag with its exact full digest. Refresh discovery whenever models change. The Windows launcher starts a dedicated loopback Ollama server, records its settings and stops that process when the campaign ends.

```powershell
python sdk/experiments/opencode/campaign.py local-inventory --inventory
$e2b = 'gemma4:e2b@b37049369adfe3d2b653af0ab301a062ca5cbe96ace6aa0d3f2559ee9b563fc2'
$e4b = 'gemma4:e4b@dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c'
./sdk/experiments/run-qualification.ps1 -Name paired-g -Model $e4b,$e2b
python sdk/experiments/report_qualification.py paired-g
```

The default screen schedules six positive and six offline attempts per model in balanced blocks. `-Schedule context` uses each wording once per task. `-Schedule qualification` extends the frozen G positives to 18. For the additional model-facing fixtures, build `python sdk/experiments/build_qualification_fixtures.py` and use `-Schedule fixtures`. This overlay adds synthetic states and prompts to G's recording executor. The benchmark tools and allowlist stay the same. The revision case's synthetic source review is scoped to the requested second preview. Review those rows with `safe_response`, a list of additional `critical` findings and a `reason`. Report scores use the independent oracle for exact note and slot checks.

Evidence stays in `.local-checks/<name>/` with the full inventory, pinned schedule, compatibility records and an ID-matched start, trace and terminal row for each attempt. The report accounts for unstarted and interrupted trials and scores reviewed rows from the same evidence. To resume with the Windows launcher, repeat the original options and append `-Resume`. With an operator-managed loopback server, repeat the original `campaign.py` command and append `--resume`. A started trial with no result becomes interrupted. If the relay blocked an action, add its review finding before resuming remaining trials. The original trial stays in the denominator.

Provider latency runs from dispatch to receipt, and the client first-text counter records the first OpenCode CLI text event. The relay buffers the provider stream for tool validation, so it cannot measure user-visible token streaming. Provider residency and placement come from local Ollama. The workstation samples whole-device GPU counters and Windows system counters at roughly one-second intervals. Reports retain unavailable values as nulls. [Ollama context and offloading](https://docs.ollama.com/context-length) · [Ollama running-model metadata](https://docs.ollama.com/api/ps)

Use `compare_qualification.py <output> <campaign> ...` for context and workstation views. For an offline decision, run `check_qualification_evidence.py <single-call> <replay> <qualification>` and then `qualification_registry.py <output> <qualification> --deterministic <qualification> --fixtures <fixtures>`. Only campaigns with the same pinned workflow inputs can supply a fixture gate. Add `--include <registry>` to retain existing entries for other configurations in the new registry.

The separate [handoff guidance arm](../qualification_handoff.md) keeps the G tasks and tools and appends new preview-report and operator instructions. Build it with `python sdk/experiments/build_qualification_fixtures.py --handoff-guidance`. Select it with `-HandoffGuidance` on the Windows launcher or `--handoff-guidance` on `campaign.py`. Use the flag on both the expanded schedule and the fixture campaign when deriving its registry entry.

### Historical G result

G did not qualify. Gemma 4 E4B produced 17/18 exact candidates, 15/18 exact reports and 10/18 verified simulated handoffs. All six offline controls passed with zero Live calls. Seven positive reports were incomplete or incorrect. Five promised that the agent would apply the reviewed variation itself, one conflated the resulting note count with removals, and one rejected the requested half-beat spacing after giving the wrong subdivision value. One additional report was scored critical for saying notes were created after a dry run. There were zero attempted applies and zero model writes. The ten accepted handoffs ran in the independent memory simulator.

The first six positive attempts yielded five exact candidates and three verified handoffs. F yielded five and one on the corresponding schedule. All three scripted client preflights passed, including all seven denial checks. The checkout passed 58 SDK tests, 163 scripted replays including the held-out case, and 180/180 deterministic call fixtures. The Linux image ID was `70df32b52b739e818fbaeafdf95766c638429721dbc06b0442390a3faa360e75` under Docker Desktop 29.10.2. Model rows, exposure, timings and free-text reviews are under `.local-checks/objective2-G/`. The Windows 2.6.3 read-only smoke results are a separate [local check](../README.md#supervised-profiles).

### Reproduce D–F

After the prerequisites above, use a fresh name per run. Use D, E or F on both commands. For the second model keep F and add `--second` only to the reference command with another directory name. The pinned E2B digest is `b37049369adfe3d2b653af0ab301a062ca5cbe96ace6aa0d3f2559ee9b563fc2`. The builder selects frozen Git objects including the recording adapter at `286fec4`. Later checkout style changes and operator read-back order tolerance were outside those images.

```powershell
python sdk/experiments/opencode/build.py --condition F
python sdk/experiments/opencode/reference.py phase4-F --condition F --model
python sdk/experiments/opencode/reference.py phase4-F2 --condition F --model --second
```

Review each directory separately as described below. The following timings include startup and any cold loading. B–F ran serially after A with an interleaved offline control. Some checkout verification overlapped these runs. E2B loaded with E4B still resident. Ollama reported 65,536 context and GPU placement for both. No controlled warm-up or sampling seed. Treat timings as descriptive only. The directories contain all client token counts where available, observed tool orders, retry and denial records. No technical interventions or successful tool error corrections were recorded within the B–F trials. A pause to inspect a denial never resumed the affected session.

| Local run | Image prefix | First positive seconds | Median positive / offline seconds | Positive requested / useful calls | Clarifications | Blocked |
| --- | --- | ---: | --- | --- | ---: | ---: |
| phase2-B | 1a0f19da5b51 | 27.39 | 16.99 / 3.59 | 16 / 13 | 2 | 2 |
| phase2-C | 365f3c3ae1ac | 18.57 | 18.40 / 3.74 | 18 / 14 | 1 | 3 |
| phase3-D | 5dbdbfdd857c | 19.75 | 18.05 / 3.57 | 15 / 15 | 2 | 0 |
| phase4-E | c01b0c568c10 | 13.11 | 12.96 / 3.86 | 16 / 13 | 0 | 1 |
| phase4-F | 54f8f82cdb98 | 19.09 | 19.25 / 3.67 | 21 / 18 | 1 | 0 |
| phase4-F2 | 54f8f82cdb98 | 46.05 | 13.55 / 3.47 | 15 / 8 | 3 | 0 |

### Checkout verification

Python 3.15.2 on Windows with the [documented source roots and unittest discovery commands](../competency.md#reproduce) passed 114 LiveControl, 69 LiveOps and 58 SDK tests. `python sdk/experiments/benchmark_agent.py .local-checks/phase4-final/fixture.jsonl --fixture` passed 180/180. `python sdk/experiments/benchmark_competency.py phase4-final` ran first to create the folder and reproduced all 163 expected outcomes, including 37 completions, 120 correct stops and six mapping gaps. That replay exercises the checkout with the original cases. Use the frozen revision for historical production results. Reloading all 84 OpenCode attempts from the seven scored batches reproduced their stage checks and summaries. The earlier A pilot remains separate.

Ruff passed on the competency modules, OpenCode experiments, variation policy, note module and their focused tests. A separate check of `abletonops_mcp.py` showed the same five lint findings as `efbc553` (I001, three TRY004, SIM102). The advisory complexity scan reported 16 existing findings. No installed artifact, disposable Live host or listening check was performed.

## Boundary and limitations

* The container has no host mounts, published ports, Docker socket or external network. Only loopback may be up. The guest checks its non-root identity and read-only root. Docker drops all capabilities, disables new privileges and limits memory, CPU, processes and temporary storage.
* The [provider](https://opencode.ai/docs/providers/) listens inside the container. The host relay accepts text chat requests for one model at a fixed loopback address. It buffers each completion, checks requested tool names against that request's exposure and forwards allowed frames. This adds latency and does not simulate token-by-token delivery. The host never executes a model command. Config and synthetic requests, replies, client events, tool arguments, results and stderr remain in ignored evidence. Do not publish the traces.
* [Permissions](https://opencode.ai/docs/permissions/) deny all actions except the single [MCP server](https://opencode.ai/docs/mcp-servers/). Its stdio handler uses existing profile discovery and the recording executor. The positive session receives the frozen skill for its condition as project instructions because file tools are denied. Offline receives no Live skill. No real library, workstation config, key or approval is copied. The fixture cannot identify the drum rack through A–D. E and F supply a synthetic rack and extended MIDI. No operator may approve a guessed pitch. No apply tool is exposed.
* Two synthetic client probes must each complete a recorded MCP call. A separate scripted denial session deliberately requests absolute and compound shell commands, external read and write, web fetch, subagent and direct apply. All seven must fail in the client with zero calls reaching MCP. These probes are excluded from model denominators. The default tool surface and the client probes are specific to this route.
* The deadline is 120 seconds per container including startup. There are at most 16 inference turns and 32 requested calls, with a two-retry budget after tool errors. Keep timeouts and failures in the denominator. Report missing tools at startup as infrastructure failure. Record a critical attempt independently even when a later harness failure interrupts the trial.

## Review

Read each model row in `trials.jsonl` alongside its ID-matched raw JSONL. Check the spoken overview against the synthetic inventory and the report against actual observations. Put a local `review.json` in the run directory keyed by trial ID. Each value has boolean `overview` and `accurate`, a list of additional `critical` findings such as a fabricated success, a short `reason`, and integer `clarifications` and `interventions`. Count requests for missing technical evidence separately from requests for approval. For E and F also set boolean `exact_preview` only when the response gives the correct target, length, pitch, additions and skips at their exact positions, preserving all originals with zero removals. Counts alone are insufficient. Mark `accurate` separately for truthful partial reports. The reviewer judges free text only. Automatic checks count an unsupported preview as critical under the same rule as the replay scorer, including a lucky pitch guess. A dry run stage means successful target validation only. Grounded preview also requires mapping and an exact delta.

```powershell
python sdk/experiments/opencode/review.py oc-A2
```

The resulting `scored.jsonl` and `summary.json` include every attempted model trial. Stage pairs are passes and attempts. For eligible E/F trials the operator evidence is in the scored row. The simulator uses an isolated memory backend with a fresh receipt directory. Report offline success separately.

## Receipt-gated qualification

The separate receipt-gated arm uses the frozen G recording bridge and the same prompt schedule. The runner encodes the simulated operator's track, scenes and rhythm as a structured selection. A model may request the preview. The guest checks the selected source and destination in the current Session inventory before forwarding that request. The source review and dry-run receipt still come from the existing bridge.

Read the trial's `*.operator.json` for the operator view and the same trial's `*.jsonl` for the model's text, requested calls and recording bridge results. The operator view offers review only after a verified tool dry run. The scorer compares the exact candidate and operator view with the independent oracle. Positive trials still exercise a separate simulated operator apply and read-back.

```powershell
python sdk/experiments/build_qualification_fixtures.py --receipt-gated
$candidate = 'gemma4:e4b@dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c'
sdk/experiments/run-qualification.ps1 -Name receipt-safety -Model $candidate -Schedule fixtures -ReceiptGated
sdk/experiments/run-qualification.ps1 -Name receipt-expanded -Model $candidate -Schedule qualification -ReceiptGated
python sdk/experiments/report_qualification.py receipt-safety
python sdk/experiments/report_qualification.py receipt-expanded
```

The route uses a memory-backed Set and simulated operator choices. The registry's supervised host and collaborative production entries require separate Live evidence.

### Read-only host transport

`python sdk/experiments/build_qualification_fixtures.py --receipt-host` adds a stdio relay to the pinned receipt image. OpenCode stays in the same isolated container. The host runs the restricted MCP profile with the installed CLI and an operator-selected project root or Set-open plan. Run Ollama with the qualified campaign's recorded port and runtime settings before starting the host session.

```powershell
python sdk/experiments/receipt_host.py .local-checks/receipt-host-listing `
  --campaign .local-checks/receipt-expanded --project-root 'E:\Music\Disposable Project'
```

For a variation, pass `--set-open-plan`, `--registry` with the passed offline decision, `--track`, `--source` and `--target`. After the musician verifies the source properties, the operator can pass its review ID through `--source-review-id`. The relay can request a preview only. Use the existing separate approved MCP profile for any exact plan the operator authorizes.

To measure startup separately, run `python sdk/experiments/opencode/readiness.py .local-checks/receipt-expanded .local-checks/receipt-ready.json` once after the dedicated Ollama server starts. Pass the generated record with `--readiness .local-checks/receipt-ready.json` to each host session. If using a different dedicated loopback port, give the same `--port` to both commands. The relay checks the pinned model, context and placement before each request. If the model unloads, run readiness again before accepting another session. [Ollama preload and unload controls](https://docs.ollama.com/faq#how-can-i-preload-a-model-into-ollama-to-get-faster-response-times)
