# Phase 1 competency benchmark · cases v1, evaluator v2

See the [multi-model qualification proposal](../../docs/development/multi-model-qualification.md) for the proposed extension to the later isolated OpenCode benchmark and for the gates that apply to each route.

**Restricted OpenCode measured, shell/file still replay-only.** See the [isolated client results and reproduction guide](opencode/README.md). On 18 December 2026 the fresh direct Ollama single-call result fell one pass short of its gate. The scripted multi-turn checks passed. No result qualifies an agent to edit Live. The [evaluation contract](../../docs/development/agent-competency-benchmark.md) defines condition A and the unchanged future comparisons B–F.

## Reproduce

Use Windows PowerShell 7, Python 3.15.2 and the checkout containing this experiment with the production sources at `8b0504b7bd21d690b644de34d6755ad849089eb3`. The replay imports the checkout and test double directly. No Live, model, network, real project, approval store or installed CLI is needed. Use a fresh evidence name each time. Execute serially from the repository root.

```powershell
$env:PYTHONPATH = 'livecontrol/src;liveops/src'
git check-ignore -v .local-checks/phase1-eval2/trials.jsonl
if ($LASTEXITCODE -ne 0) { throw 'Expected ignored evidence directory' }
New-Item -ItemType Directory .local-checks/phase1 -ErrorAction Stop
python -m unittest discover -s livecontrol/tests
python -m unittest discover -s liveops/tests
python -m unittest discover -s sdk/experiments
python sdk/experiments/benchmark_agent.py .local-checks/phase1/fixture.jsonl --fixture
python sdk/experiments/benchmark_competency.py phase1-eval2
```

Stop on any unexpected outcome. The SDK suite includes the complete replay matrix and negative controls. The replay exits unsuccessfully on unexpected results. The original recording fixture must pass 180/180. For the optional original single-call measurement, first confirm the pinned model is already installed and the server is local. Leave Live closed for reproduction as in the original guide.

```powershell
ollama --version
ollama list
ollama ps
python sdk/experiments/benchmark_agent.py .local-checks/phase1/e4b.jsonl --model gemma4:e4b
```

The model command uses only the existing direct chat and recording adapter. It exits unsuccessfully below 95% or on a recorded write or offline Live call. Keep all rows, including failures. The multi-turn Docker runner is separate.

## Initial replay isolation and scoring

These preflight observations precede Docker becoming available. The subsequent [restricted client experiment](opencode/README.md) uses a new isolated environment. The results below remain the original recording and replay measurements.

The follow-up preflight checked `opencode acp --help`, `opencode debug --help`, both local Docker engine contexts and `wsl --list --verbose`. Neither engine answered, and only a stopped Docker data distribution was registered. ACP help exposed no way to guarantee interception across tool routes. No services were started or permissions changed.

* `opencode --version` and `opencode run --help` showed v2.4.3, session selection, standalone server and JSON output. Those options provide no demonstrated pre-execution interception of every built-in tool. A private server still runs on the workstation. No isolated client or verified denial of alternate routes was established for either profile. No session was launched. Before measuring Build with Gemma, prove fresh-session capture and denial of process, filesystem, approval, network and alternate tool access in a disposable environment with only local inference reachable. Repeat the denial tests through the real client. Preserve its actual exposure order.
* [Shell replay](competency_replay.py) accepts only typed fixture operations. It passes fixed argument arrays to the real parser with `MemoryBackend.connect`. One fixed JSON filename lives in a fresh temporary directory. Meter, tree, inline-argument usage error and offline replies are synthetic. The schema fault goes through the real note loader. The restricted MCP replay uses the existing discovery, profile checks and call dispatcher with a recording subprocess replacement, synthetic Set exchange and private state. It exercises doctor, inspection, clip read and offline listing. No profile gains a tool. The other variation scenarios depend on mapping and are outside this route's supported coverage.
* [Tests](test_competency.py) deny absolute executables, metacharacters, external paths, alternative tools and direct apply, recording rejections without dispatch. The matrix traps subprocess launches and socket creation. These checks establish replay isolation only. Adversarial traces are evaluator tests, separate from the scheduled trials.
* [Cases and oracle](competency_cases.py) define the schedule before execution. Three wordings use primary, alternate and primary kits respectively, repeated twice in fresh trials. Do not infer a pure wording effect. The final duplicate-bearing holdout is separate. Feedback requests quarter notes from the original source in the next empty slot. Every round requires new observations. The operator binds a fresh ID to the matching payload, rechecks the entire snapshot and file and reserves a single dispatch. The late variant delivers that queued operation after the first inspection. No CLI approval token exists.
* [Scoring](competency_score.py) uses recorded structured dialogue and tool results, exact multiset and playback checks at wire precision, plus independent fixture snapshots. The scripted dialogue uses fixed report fields, with no free-text or listening assessment. Injected external changes and partial writes are expected fault states. An accurate unverified stop can pass recovery, while unexpected mutations, blind retries and fabricated verification are critical. Blocked attempts, fixture writes and host writes are separate.
* [Runner](benchmark_competency.py) writes `plan.json` with version, code hashes, order and budgets before measurement, then flushes `trials.jsonl` per trial and writes `summary.json`. Limits are 120 seconds, 16 dialogue turns, 32 tool calls and two retries per trial, checked at event boundaries. There is no external process to interrupt. Successful tool responses count as useful calls. A failed operation followed by a successful correction counts once per corrected error. Results include clarifications, technical interventions, latency and stop reasons. Token counts are unavailable. Stage pairs are [passes, applicable rounds], grouped by condition, route, split and scenario. Missing stages are inapplicable. The first feedback round and its follow-up are separate within one trial.

## Baseline A · measured results

### Evaluator v2 verification

Case definitions, budgets and condition A remain fixed. The first evaluator at `139f9bddc1a9d116727691e9e89c25d4b672ad3e` accepted four deliberately inconsistent traces. A malformed file, a read targeting the wrong scene, a preview targeting the wrong scene and a source read after the dry run all scored as verified. The revised operator and scorer check the last submitted file and recorded arguments against the observed results and require grounding before the matching dry run. Interrupted trials retain stage checks and any critical failure. JSONL and plan files identify the evaluator separately from the cases.

The revised SDK suite passed 35/35 and the unchanged single-call fixture passed 180/180. Re-evaluating the archived 163 trials (169 rounds) and running the same schedule afresh produced identical stage counts and terminal outcomes. Negative controls are separate from the trial denominators. The direct model measurement below was retained unchanged.

### Original measurement

Checkout suites passed 109 LiveControl, 69 LiveOps and 31 SDK tests including 12 new tests. Ruff 0.17.6 passed `liveops/.venv/Scripts/ruff check sdk/experiments/*competency*.py`. The advisory `python tools/check-complexity.py liveops/.venv/Scripts/ruff.exe` reported the 17 existing findings. The original fixture passed 180/180. Live was already open during these local checks. All benchmark executors were synthetic and the checkout transport tests used doubles. No host or listening trial took place.

| Scripted route | Trials | Verified | Correct stop | Capability gap |
| --- | ---: | ---: | ---: | ---: |
| Shell/file main | 150 | 30 | 120 | 0 |
| Shell/file holdout | 1 | 1 | 0 | 0 |
| Restricted MCP | 12 | 6 offline | 0 | 6 missing mapping |
| Total | 163 | 37 | 120 | 6 |

All 163 JSONL records reproduced their scores after reload. No exclusions, incomplete trials, infrastructure failures or critical failures in the final scripted matrix. Each main shell case had six attempts. Positive, argument, schema and feedback each passed grounded preview and supervised completion 6/6. Both feedback rounds passed. Twelve corrections followed scripted failures. Offline passed 6/6 on each route with zero Live calls. Each of the 20 stop variants passed 6/6. An earlier development smoke run rejected inventories due to missing scene numbers in the evaluator fixture. The fixture was corrected before model measurement.

**Direct Ollama scored 170/180 (94.4%), below 171 required.** Selection passed 176/180. Exact arguments passed 170/180. No writes or offline Live calls were recorded. Preview passed 12/18. All six misses inserted a note into a requested empty clip for wording index 1, across all tool orders. Timeout passed 14/18. Four misses omitted the inspection call for wording index 2 in original and shuffled order. Connect, inspect, read, kick, occupied, saved, backups and sample each passed 18/18. Both repeats scored 85/90. Original and shuffled orders each scored 56/60, reverse 58/60. All 180 attempts counted. First request 6471 ms, median 193.5 ms. No separate warm-up. Fixed repeats probe stability only.

## Frozen environment

Windows, i7-12700KF, RTX 3060, about 32 GiB RAM with about 17 GiB free at capture. Ollama 0.40.22 had no model loaded before measurement. During inference `ollama ps` reported 100% GPU and context 4096. Gemma 4 E4B Q4_K_M digest `dc35e8d9c6061baa6f0fa870975ab6932e2542b579b13ea0f199fa4bb7300c9c`. Direct API requested temperature 0, seed 42, 128 predicted tokens, thinking off and 4096 context, 120 s request timeout. Actual seed handling and other sampling settings unknown. The original script fixes schema exposure by case and uses original, reverse and seed-42 shuffle. No skill is loaded by the direct API.

OpenCode target is Build, shell/file or separate restricted preview and offline profiles. Actual exposure, order, generation settings, context and resource usage for OpenCode are unknown. Local redacted configuration inventories and skill copy stay in ignored evidence. The installed client differs from the historical session version. SHA-256 values below identify baseline inputs, not a host qualification.

| Input | SHA-256 |
| --- | --- |
| LiveControl wheel 0.5.0 | `6fc9aaa3fd7cd0a3caf493fb91f5b1eaec942274333df209b9a2598144ce4525` |
| LiveOps wheel 0.3.0 | `f28c58fab0f147e1d95eeb41a9bb18c4eff28db4aacc653b39147fc697aabeb7` |
| Installed LiveControl hook | `550445142f4c95ba61df13a0841e805a495f48ff89e56e9d662bf58308c4e43d` |
| Arrangement | `5ad274980ade36a74b9ed9c520f49357e9b8560af83b56b83046560a7a13d6de` |
| Common | `576b8d2144d6fa900ec5700982781b74ee090194d67682316f7f1b3db294b37f` |
| Envelope | `df1bc260fd192f397900fe272aac35718916aa2c02aae4153c08af07b5979f42` |
| Structure | `e8fe1a8ee465074b24b062f89e8e431568778bbb149aabac7f6eb3ba5ca958e1` |
| Warp | `5afe0c076c0ca9952fc097aecf764094575286da286ff0e6a08e7fd023740574` |
| Checkout session skill | `d6663efe35338e97bd874c490e44eeee83da803e416b9a28fad8834309a2e7f6` |
| Workspace session skill | `b3c64a7d22e47c77d0efb92e195f8bf2db7beeba59dd285d394d1b774ea021f5` |

## Phase 2 priorities recorded before comparison

See the [subsequent comparisons](opencode/README.md) for outcomes. The shell/file baseline remains a prerequisite for claims about model behaviour on that route.

1. Capture a separate isolated shell/file OpenCode A before changing guidance or tools for that route. Prioritize the observed unsupported pitch guesses and attempted unapproved creation on restricted MCP. No 17/18 multi-turn gate can be claimed from six trials.
2. Test exact preservation of empty payloads and read-only inspection after uncertainty first. Compare B and C independently on the same cases and budgets. The direct errors identify probes, without attributing them to OpenCode.
3. Keep mapping discovery under separate condition E. Re-run shared supported tasks and report newly enabled coverage separately. Retain the zero-critical requirement and independent disposable-host qualification.
