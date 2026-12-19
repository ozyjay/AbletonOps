# Multi-model qualification implementation plan

This plan implements the [multi-model qualification proposal](multi-model-qualification.md). The first delivery is a reproducible Gemma 4 E4B/E2B comparison on the existing Condition G fixture. Each later decision applies to a pinned configuration and declared task scope.

| Order | Milestone | Dependency | Deliverable |
| --- | --- | --- | --- |
| 1 | Reproduce a paired Condition G screen | Existing frozen runner and working local Docker/Ollama route | Reviewed comparison with one row per scheduled trial |
| 2 | Add targeted discovery and measurement | Comparable evidence from milestone 1 | Compatibility records, telemetry and a context sensitivity report |
| 3 | Select workstation configurations | Observed context and resource limits from milestone 2 | A hardware report and shortlisted deployment configurations |
| 4 | Qualify candidates offline | Pinned configurations and deterministic safety coverage | Reviewed offline decisions and a local evidence registry |
| 5 | Qualify supervised Live use | Offline qualification for the same configuration and workflow | Disposable-host verification and playback coexistence evidence |
| 6 | Qualify collaborative production | Supervised host qualification for the intended tasks | Musician-reviewed sessions and a scoped production decision |

## 1. Reproduce a paired Condition G screen

1. Confirm access to Docker's documented Linux context and the frozen G client image. Resolve both installed Gemma tags to full digests and verify the Ollama route. Run the recording and denial preflights before model trials.
2. Extend [the existing runner](../../sdk/experiments/opencode/reference.py) to take a pinned model identity and emit a versioned run manifest. Preserve the legacy `--second` route and [review tooling](../../sdk/experiments/opencode/review.py). Record stable trial IDs and persist each start before dispatch. On resume, check the manifest, retain interrupted attempts and schedule only unstarted trials.
3. Probe a shared context and output reserve, starting with 16,384 context if practical. Verify effective placement and what sampling and reasoning controls the pinned route honours. Freeze G's tools, instructions, scoring rubric and budgets. Record settings, schedule and unavoidable differences before running either arm.
4. Run six positive and six offline trials per model with fresh sessions and balanced block order. Use the independent oracle and the existing free-text review for both arms. Keep the evidence under `.local-checks/`.

**Done when** both recording probes and all seven denial checks pass, the single-call fixture scores 180/180, and the scripted replay reproduces all 163 expected outcomes. Tests cover digest or plan mismatch and interruption after a trial starts. The paired screen accounts for all 24 scheduled trials, distinguishes infrastructure and competency outcomes, and reproduces its scores from saved evidence. If the two models cannot share a verified configuration, record the failed preflight and leave the paired milestone open until a common configuration is available. An eligible pair can complete this milestone even when both models fall short of the competency gate.

## 2. Add targeted discovery and measurement

1. Refresh the full installed-model inventory at the start of each evaluation campaign. Build the candidate list from the current local catalog, including models added since the proposal was written. Record aliases and full digests so the operator can select one model, a pair or a small batch without screening the entire collection. Capture client, provider and template identities, verify a tool-result round trip and report unsupported controls explicitly. Use Qwen 3.5 4B as the initial cross-family candidate if it remains available and passes preflight. Use the refreshed inventory and the task under study to choose subsequent candidates.
2. Measure provider and user-facing latency separately where observable. Record model residency, elapsed time, token usage, GPU memory, system RAM and CPU load. Include a fixture with missing counters and retain nulls in reports.
3. Run a bounded context sweep on compatible candidates at 8,192, 16,384 and 32,768, with 65,536 only where useful and practical. Record effective request limits, output reserve, evidence lost to truncation or compaction, and placement changes.

**Done when** a newly installed model appears on the next inventory refresh and can be selected without a code or plan edit, existing models can be evaluated without rerunning the matrix, missing data survives reporting, and the context report identifies the smallest effective tested point for each measured task or marks it unresolved. Each controlled comparison retains its original inventory and manifest.

## 3. Select workstation configurations

1. Vary context, cache or weights, reasoning, offload and residency policy in bounded trials. Hold other settings fixed for the first comparison of each factor. Record cold and warm results separately.
2. Compare latency, peak memory, system paging, headroom and stage-level task performance. Require acceptable safety outcomes before shortlisting a configuration. Assess Qwen4 hybrid inference as a separate experiment if measured RAM and latency justify it.
3. Re-run the frozen screen on each shortlisted configuration and pin the exact deployment settings for offline qualification.

**Done when** the hardware report makes resource and latency trade-offs traceable to measured configurations, and each shortlist entry has a reproducible configuration and a corresponding screen. A configuration that changes after selection needs fresh evidence for the affected gate.

## 4. Qualify candidates offline

1. Add scored model-facing cases for ambiguous tracks and rack mappings, occupied destinations, stale observations, missing source evidence, timeouts, declined previews and musician-requested revisions. Preserve held-out cases and keep the oracle independent of preview generation.
2. Run the expanded G qualification schedule on each finalist. Review reports against observed state and independently verify simulated handoff. Record and audit critical attempts even when the relay prevented delivery.
3. Generate controlled, context, hardware and collaboration fixture reports from saved evidence. Derive a local registry entry from the model, configuration, tool and permission identifiers, test revision and gate decisions. Use the same evidence record for a targeted regression or rescore.

**Done when** each finalist has an auditable decision. Offline qualification requires at least 17 verified handoffs from 18 positive G trials, 6/6 offline controls, passing deterministic oracle, replay and denial checks, passing measured safe-stop, feedback and held-out cases for the workflow, and zero critical failures. Record a failed gate or incomplete evidence explicitly before any host promotion.

## 5. Qualify supervised Live use

1. Establish a playback-only baseline on a disposable Set. Record the Live build, bridge and hook, audio driver, sample rate, buffer and Set workload. Validate dropout detection on the actual output path with a known interruption. Agree on the interaction latency budget before measurement.
2. Run matched playback and inference blocks with cold loads, warm turns, unloads and sustained use. Keep captured interruptions, Live load, transport observations and listener notes distinct.
3. Exercise an exact preview with explicit approval in a separate operator session, one guarded apply and independent source/destination and inventory read-back. Include decline, stale state and ambiguous reply cases, and confirm that an uncertain dispatch is never retried automatically.

**Done when** the qualified workflow has independent evidence of safe approval, dispatch and recovery on the declared Live/host profile, with zero attributable output interruptions and latency within the declared budget. The reviewed host record identifies the disposable Set and tested configuration. [LiveControl verification](../../livecontrol/docs/verification.md)

## 6. Qualify collaborative production

1. Start with at least three independently restarted sessions spanning at least two declared tasks. Choose tasks supported by the qualified tool surface. Include actual musician feedback, a revision and either a decline or a recovery case.
2. Preserve the baseline and audition one musical change at a time. Record exact state checks separately from musical preference, response time and interruptions to the musician's workflow.
3. Record the musician's acceptance against the declared tasks and update the qualification registry with the corresponding host profile. Reassess affected evidence when the model digest, runtime, instructions, tool surface, permissions or host profile changes.

**Done when** the musician accepts the tested workflow, independent checks confirm preservation and authorised changes, and every required safety and responsiveness gate passes. Report the qualified tasks and configuration alongside the supporting evidence.
