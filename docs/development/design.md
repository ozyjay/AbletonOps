# Software design in AbletonOps

## Working principles

- Give each module a clear responsibility. Keep validation and workflow policy near the code that owns those decisions. Translate external formats, perform I/O, and handle protocol details at the boundary.
- Build for current use cases. Keep changes small and reversible. Share code when callers need to enforce the same rule, and let independent policies evolve separately.
- Use narrow interfaces in the caller's vocabulary. Pass dependencies at an existing composition point when a workflow needs controlled I/O or test substitution. Keep state transitions and ownership explicit.
- Preserve compatibility at the actual entry point, including CLI arguments, exit codes, JSON shape, indices and units, and previously saved data. Treat changes to these contracts as explicit decisions.
- Verify behavior with the affected component's existing tests. Add a focused regression test when existing coverage misses a meaningful failure or edge case. For multi-step writes, exercise partial completion and verify what a retry can safely do. Follow the component's host verification procedure when behavior depends on Live, Max, or hardware.
- Record decisions that cross components or change a public contract in the relevant architecture or verification document. Include the constraint driving the decision, the trade-off, and how the choice was verified.

## Patterns that fit the project

| Pattern | When to use it |
| --- | --- |
| Port and adapter | A workflow needs host operations with a stable meaning. LiveControl's session uses the [backend contract](../../livecontrol/src/livecontrol/backend.py), and its AbletonOSC adapter owns protocol translation. |
| Factory and dependency injection | A dependency has a lifecycle or tests need to control its behavior. Follow [LiveControl's existing backend factory](../../livecontrol/src/livecontrol/backends/__init__.py) for connection setup and teardown. |
| Separate calculation from I/O | A transformation can run on values alone. Keep timing, note, and selection rules independently testable and leave filesystem, network, or Max host interaction at the edge. See [LiveControl's note operations](../../livecontrol/src/livecontrol/notes.py). |
| Explicit workflow states | A multi-step operation can be rejected, sent, observed, or interrupted. Keep the ordering and recovery rules visible in the workflow and verify results through read-back where the host permits it. See the [LiveControl design and invariants](../../livecontrol/docs/architecture-update-plan.md#behaviour-and-safety-invariants). |

## What to look for in review

| Signal | Check |
| --- | --- |
| Long or heavily branched function | Can you name its distinct responsibilities and test them through the normal entry point? Keep ordered guards together when separating them would hide the write sequence. |
| Repeated edits across modules | Is one rule implemented in several places? Compare failure handling and edge cases before extracting it. |
| Tight coupling or a circular dependency | Do policy modules know about protocol values, storage details, or mutable host state? Trace the imports and calls to find the boundary that owns the detail. |
| Leaky or speculative abstraction | Does the interface expose internals or require callers to understand several layers to predict behavior? Check what it buys current callers. |
| Hidden state or temporal coupling | Can a caller use an operation out of order, reuse a stale reference, or repeat a mutation after an ambiguous reply? Look for explicit preconditions and observable recovery. |

Prioritize findings that can cause wrong output, data loss, or unsafe Live edits. For maintainability findings, tie the recommendation to a current change, a history of defects, or a concrete testing obstacle. When deferring a confirmed finding, add it to the affected component's existing plan or link a GitHub issue. Include the symbol and location, the impact, the smallest useful fix, and its verification. A metric alone is a candidate for investigation.

## Recurring review

Run the design-smell scan locally when reviewing changes. The [Design smells workflow](../../.github/workflows/design-smells.yml) is available by manual dispatch while automatic GitHub Actions runs are paused.

It scans LiveControl and LiveOps production Python plus the Articulation Stepper build script. Ruff flags cyclomatic complexity over 10, more than 12 branches, and more than 50 statements per function. The run summary lists candidates with file locations. Findings are advisory. Tool and configuration errors fail the scan. [Ruff rule reference](https://docs.astral.sh/ruff/rules/)

Use the [design-review skill](skills/design-review/SKILL.md) to inspect relevant findings before merging a change and triage reports from `main`. Review adjacent code and tests for changes to module boundaries, duplicated rules, and state handling. Review Max JavaScript, editable patchers, and release or PowerShell logic through the same checklist when they change. Use the [Articulation Stepper verification procedure](../../sdk/max-for-live/articulation-stepper/VERIFICATION.md) for host and device behavior.

Run the same scan locally from the repository root. Use the Ruff version pinned in the workflow.

```powershell
python -m pip install ruff==0.17.6
python -m ruff check --config .github/ruff-design-smells.toml --output-format concise --exit-zero livecontrol/src liveops/src sdk/max-for-live/articulation-stepper/build.py
```

For a hosted report, open **Actions → Design smells → Run workflow** and select the run to see its summary.

### Refactor review · 12 December 2026

The scan declined from 30 threshold crossings to 17. Both CLI modules pass all three thresholds. The [local comparator](../../tools/check-complexity.py) keys each existing exception by module, function and rule, so moving a function within the same file does not reset its score. Review new or increased scores before changing the [baseline](../../tools/complexity-baseline.json). Keep a smaller score when a finding is resolved. The hosted workflow remains advisory.

Remaining candidates include ordered Session guards, archive scans and retirement, configuration and asset validation. Retain the order of freshness checks, writes and read-back. Review those routines when their policies change and rerun the associated partial-write or stale-input cases. CLI parsing and dispatch stay in the two entry modules. `livecontrol.integration` owns the small shared host and WAV interface. The optional sample hook still requires a separate compatible Remote Script installation.

### Initial triage

The first scan on 6 December 2026 reported 23 threshold crossings. Some functions triggered several rules.

- **LiveControl CLI dispatch.** Clip creation now requires the explicit `create` action. Unhandled actions return a usage error before dispatching a write. The command matrix and regression tests cover the existing routes and the unknown-action case. [CLI dispatch](../../livecontrol/src/livecontrol/cli.py) · [Command matrix](../../livecontrol/tests/command-matrix.tsv)
- **LiveControl note shifts.** `Session.shift` crosses the complexity threshold. Its freshness check, removal, read-back, insertion, and partial-failure reporting form an ordered sequence. Retain that sequence together. If selection rules grow, consider extracting onset grouping and verify boundary beats alongside the existing write recovery cases. [Session workflow](../../livecontrol/src/livecontrol/session.py) · [Write recovery tests](../../livecontrol/tests/test_write_recovery.py)
