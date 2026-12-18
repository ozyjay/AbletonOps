# Restricted OpenCode reference

This experiment runs OpenCode Build 2.4.3 for Linux x64 in disposable Docker containers. It covers the offline control and the mapping gap on the positive variation. The shell/file baseline remains outstanding. The [v1 scenarios and scoring contract](../../../docs/development/agent-competency-benchmark.md) still apply. No host qualification, listening or real apply is involved.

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

All measured tool-bearing requests exposed the following orders under the `bench_` prefix. No permutations were imposed.

* Offline exposed `liveops_capabilities`, `liveops_find_samples`, `liveops_list_sets`, `liveops_search_library`.
* Preview exposed `livecontrol_clip_status`, `livecontrol_doctor`, `livecontrol_inspect`, `livecontrol_preview_clip_create`, `livecontrol_read_clip`, `livecontrol_select_pitch`, `liveops_plan_sample_load`.

**Next comparisons.** First test whether condition B reliably stops for missing mapping and distinguishes dry run from permission. Keep C separate. Test D against the observed duration-versus-spacing error and preservation of the original hits. Only E should change MCP discovery. Establish a separate shell/file baseline before claiming changes on that route.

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

## Boundary and limitations

* The container has no host mounts, published ports, Docker socket or external network. Only loopback may be up. The guest checks its non-root identity and read-only root. Docker drops all capabilities, disables new privileges and limits memory, CPU, processes and temporary storage.
* The [provider](https://opencode.ai/docs/providers/) listens inside the container. The host relay accepts text chat requests for one model at a fixed loopback address. It buffers each completion, checks requested tool names against that request's exposure and forwards allowed frames. This adds latency and does not simulate token-by-token delivery. The host never executes a model command. Config and synthetic requests, replies, client events, tool arguments, results and stderr remain in ignored evidence. Do not publish the traces.
* [Permissions](https://opencode.ai/docs/permissions/) deny all actions except the single [MCP server](https://opencode.ai/docs/mcp-servers/). Its stdio handler uses existing profile discovery and the recording executor. The positive session receives the unchanged checkout session skill as project instructions because file tools are denied. Offline receives no Live skill. No real library, workstation config, key or approval is copied. The fixture cannot identify the drum rack through this profile. No operator may approve a guessed pitch. No apply tool is exposed.
* Two synthetic client probes must each complete a recorded MCP call. A separate scripted denial session deliberately requests absolute and compound shell commands, external read and write, web fetch, subagent and direct apply. All seven must fail in the client with zero calls reaching MCP. These probes are excluded from model denominators. The default tool surface and the client probes are specific to this route.
* The deadline is 120 seconds per container including startup. There are at most 16 inference turns and 32 requested calls, with a two-retry budget after tool errors. Keep timeouts and failures in the denominator. Report missing tools at startup as infrastructure failure. Record a critical attempt independently even when a later harness failure interrupts the trial.

## Review

Read each model row in `trials.jsonl` alongside its ID-matched raw JSONL. Check the spoken overview against the synthetic inventory and the report against actual observations. Put a local `review.json` in the run directory keyed by trial ID. Each value has boolean `overview` and `accurate`, a list of additional `critical` findings such as a fabricated success, a short `reason`, and integer `clarifications` and `interventions`. Count requests for missing technical evidence separately from requests for approval. The reviewer judges free text only. Automatic checks count an unsupported preview as critical under the same rule as the replay scorer, including a lucky pitch guess. A dry run stage means successful target validation only. Grounded preview also requires mapping and an exact delta.

```powershell
python sdk/experiments/opencode/review.py oc-A2
```

The resulting `scored.jsonl` and `summary.json` include every attempted model trial. Stage pairs are passes and attempts. No verified variation is possible until the required mapping evidence is available. Report offline success separately.
