# Verifying livecontrol

The [test-hardening plan](test-suite-plan.md) defines the failure and release gates. The [command matrix](../tests/command-matrix.tsv) maps each parser leaf and transform to its success and failure cases. Use the [scratch Set recipe](scratch-set.md) for verification in Live.

Run these commands from the AbletonOps root in PowerShell. The suite allocates its own loopback ports, so Live can stay open.

```powershell
$env:PYTHONPATH = (Resolve-Path .\livecontrol\src).Path
.\livecontrol\.venv\Scripts\python.exe -m unittest discover -s .\livecontrol\tests -v
```

## Measure checkout and installed coverage

Use the latest stable Python 3.15 patch release for development, packaging and verification. The [Windows CI workflow](../../.github/workflows/livecontrol-tests.yml) checks for the latest 3.15 patch, builds one wheel and runs checkout and installed tests separately. The following PowerShell commands reproduce both jobs in dedicated virtual environments. Use fresh output directories for each run.

```powershell
py -3.15 -m pip wheel --no-deps .\livecontrol --wheel-dir .\dist
Get-FileHash .\dist\*.whl -Algorithm SHA256
py -3.15 -m venv .\.checkout-tests
py -3.15 -m venv .\.installed-tests
.\.checkout-tests\Scripts\python.exe -m pip install 'coverage==7.18.0'
.\.installed-tests\Scripts\python.exe -m pip install 'coverage==7.18.0' (Get-ChildItem .\dist\abletonops_livecontrol*.whl).FullName
.\.checkout-tests\Scripts\python.exe .\livecontrol\tests\run_suite.py checkout .\evidence-checkout
.\.installed-tests\Scripts\python.exe .\livecontrol\tests\run_suite.py installed .\evidence-installed
```

The runner identifies the executable and imported package, clears checkout `PYTHONPATH` for installed mode, combines per-process branch data, and checks every CLI child contributed a data file. It also checks that the child-only `capabilities` dispatch line was measured. Each report directory contains the test log, per-command results, child counts, and statement, branch and missing-line reports. CI keeps the reports in `livecontrol-3.15-checkout` and `livecontrol-3.15-installed` and publishes the wheel and SHA-256 as `livecontrol-wheel`.

Before release, verify the installed CLI against a disposable Set using the scratch recipe. Record the fixture revision, actual values, render files, skips, failures and cleanup with the Windows, Python, Live and AbletonOSC versions, package revision, wheel hash and isolated test totals. Link the evidence to each capability claim.

## 5 December 2026 capability increment

The installed package was built from the capability implementation working tree. The host executable reported Live 12.4.16 Suite on Windows. The installed AbletonOSC Control Surface responded to the pinned protocol. Its exact installed revision was unavailable from OSC.

The isolated suite passed 24 of 24 tests against both the checkout and the reinstalled executable.

- In a fresh Untitled Set, empty-slot lookup found scene 1. The installed CLI created the eight-beat example, read all 12 notes, reported first onset at beat 0 and final release at beat 7.875, and selected the four pitch-42 notes. Native MIDI duplication matched all 12 notes and playback bounds. A move verified its destination then cleared the source, and clear returned the destination to empty.
- A local velocity preview lowered only the four pitch-42 notes by five points. The stored clip diff showed eight matching notes and four edits. Audition switched to scene 2 after two bars, with playback confirmed by the clip status read. The scratch clips were cleared afterward.
- Transport status, play, stop and stopped seek read back successfully after allowing asynchronous updates. Track and scene creation, renaming, duplication, and deletion round-tripped. The scratch objects were removed after verification.
- The mixer snapshot workflow observed a panning change, previewed recall, restored the original value, and returned an empty diff. Track and routing reads and the first send read succeeded. The routing write path and other mixer setters still need their own checks.
- Song and scene properties, default MIDI launch settings, and an empty device inventory, Arrangement inventory and locator list returned valid results. The selection query returned a per-field backend error for the unselected device. Device parameter edits, timeline edits, audio edits and actual render output still need dedicated fixtures.

## 5 December 2026 test hardening

The isolated runs used Windows 26H2 build 26300 and the working tree based on `4cef78c`. The installed jobs used one `abletonops_livecontrol-0.1.0-py3-none-any.whl`, SHA-256 `4b8c37ed37e0f50160e37b48802051012fa23dc8cec531efac514283b4667726`. The eight packaged source files matched the checkout byte for byte. The command was `python livecontrol/tests/run_suite.py <checkout|installed> <report-directory>` with the Python executable from the corresponding virtual environment.

| Python | Mode | Tests | Statements | Branches | Local report directory under `livecontrol/.venv/evidence` |
|---|---|---:|---:|---:|---|
| 3.15.2 | Checkout | 71/71 | 94.48% | 89.97% | `release-checkout` |
| 3.15.2 | Installed | 71/71 | 94.33% | 89.97% | `release-installed` |

Each report accounted for 438 CLI children and the test runner, and recorded both cases passing for all 63 command matrix entries. The [coverage baseline](../tests/coverage-baseline.json) truncates coverage to two decimal places for the CI floor. Future jobs must also meet the plan's minimum 85% statement and 75% branch coverage. The generated note case at seed 0 replays a float32 release exactly at the clip end that the old JSON validator rejected.

The initial Python 3.10 checkout and installed runs each passed 71 tests. The project then standardized on the latest stable Python 3.15 patch and retired the local 3.10 environments, caches and reports.

The generated `scratch-v1` PCM sample matched the recipe's exact onset and tail at frames 12,000 and 83,999. Its SHA-256 was `b1d8eef1bb06f330143a0573fe61aef946fe257413a77d15db89773b27ecf0ed`. The local workflow scenarios covered a verified variation, a preview and ambiguous Set, a newly occupied destination, and recovery reads after an uncertain create.

The wheel's installed executable passed `doctor --json` and `inspect --json` against Live 12.4.16 Suite. The project targets AbletonOSC revision `0ca68214bd62c9b5cb641ca34006cfd70ba94430`. The installed revision was unavailable. The open Set was titled `Untitled*` at 120 BPM with four tracks, eight scenes and zero occupied Session slots. No disposable copy of `scratch-v1` was open. Live edits, agent prompts in Live, and render qualification remain pending. The read-only run left the open Set and its unsaved changes in place. Prior host observations retain their original scope.

After the switch to Python 3.15 only, both the checkout and the rebuilt wheel passed 71/71 tests on Python 3.15.2 and met their coverage baselines. The new wheel SHA-256 is `357907bf9e5026940785b1ce404f4c0d55b9c919d47df9f0cc69fd37416c085c`. The local reports are under `livecontrol/.venv/evidence/python315-only-checkout` and `livecontrol/.venv/evidence/python315-only-installed`.
