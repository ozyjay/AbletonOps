# AbletonOps

Personal Ableton knowledge base and workspace for future Live integrations, SDK experiments and music-making tools.

Repository: https://github.com/ozyjay/AbletonOps

## Install the Windows CLI releases

Install [Python 3.15](https://www.python.org/downloads/) and run the [release installer](tools/install-releases.ps1) from the repository root in PowerShell 7.

```powershell
.\tools\install-releases.ps1
```

The installer downloads the latest stable LiveControl and LiveOps wheels from [GitHub Releases](https://github.com/ozyjay/AbletonOps/releases), verifies both SHA-256 checksums, and installs the wheels under `%LOCALAPPDATA%\Programs\AbletonOps\.venv`. It adds that environment's `Scripts` directory to your user `PATH` and removes entries for this checkout. Run the same installer to upgrade. Use `-PythonExecutable 'C:\path\to\python.exe'` if your Python 3.15 installation has no `py` launcher.

Open a fresh PowerShell to check both commands.

```powershell
Get-Command livecontrol, liveops | Select-Object Name, Source
livecontrol --version
liveops --version
```

For the first LiveControl connection, follow the [AbletonOSC setup](livecontrol/README.md#install-on-windows). For saved Sets, see the [LiveOps examples](liveops/README.md). To configure and index your Ableton User Library, run `liveops library setup --json`. See [LiveOps library setup](liveops/README.md#library-index) to include the Core Library, factory Packs, or project folders.

## Local development checks

Run the [local check script](tools/check-local.ps1) from the repository root in PowerShell 7 with Python 3.15.

```powershell
.\liveops\.venv\Scripts\python.exe -m pip install ruff==0.17.6
.\tools\check-local.ps1 All
```

`All` runs `Test` (both checkout suites) followed by `Package` (build, version checks and installed tests in fresh environments). Either mode can also run separately. Both run the MCP tests and compare Ruff findings with the [reviewed baseline](tools/complexity-baseline.json) when the pinned Ruff is available in either CLI environment. Missing Ruff produces a warning. Keep expanded complexity findings out of the baseline until reviewed. Wheels, SHA-256 checksums and coverage reports for both packages stay in `.local-checks/` alongside the test environments. The script uses a repo-local Python environment when present or `py -3.15`. Pass `-PythonExecutable` to select a different Python 3.15 executable.

Package checks fetch build and coverage dependencies through pip. For an offline run, set `PIP_NO_INDEX=1` and `PIP_FIND_LINKS` to a local directory containing compatible dependency wheels. Use the [disposable Set procedure](livecontrol/docs/verification.md) for checks that need Ableton Live.

GitHub Actions workflows are manual for now. Pushes and pull requests do not start tests, review scans, or release preparation.

## Start here

- [Musical knowledge base and production roadmap](docs/music/README.md)
- [M-Audio Axiom Pro 49: HyperControl, devices and Rack Macros in Live 12](docs/live/axiom-pro-49-hypercontrol-live12.md)
- [House groove lab: Move, Push 2 and Live 12 (PML-informed)](docs/live/house-groove-lab-move-push2-live12.md)

- [Move drum kits: inventory, limitations and house audition guide](docs/move/drum-kits.md)
- [Groove programming](docs/move/groove-programming.md)
- [Modern groovy bass lines — Move and Live companion](docs/move/groovy-bass-lines.md)
- [17 bass patterns — video-derived timestamped notes](docs/move/17-bass-patterns-video-notes.md)
- [House 01 visual drum grid](docs/move/patterns/house-01.md)
- [Move workflow](docs/move/workflow.md)
- [Development roadmap and API boundaries](docs/development/roadmap.md)
- [Software design practices and recurring design-smell review](docs/development/design.md)
- [Connect this repository to the Ableton project](docs/integrations/chatgpt-project.md)

## Live, integrations and development

- [livecontrol CLI subproject](livecontrol/README.md)
- [LiveOps offline Project and Set inventory](liveops/README.md)
- [Live 12 Suite setup and reusable templates](docs/live/setup-and-templates.md)
- [House drums, bass and learning references](docs/live/house-workflow.md)
- [Move as a Live controller](docs/move/control-live.md)
- [MIDI control and routing](docs/live/midi-control.md)
- [Producer Pal: setup, local evidence and local-model option](docs/integrations/producer-pal.md)
- [Max for Live and coding boundaries](docs/development/max-for-live.md)
- [Articulation Stepper: Max for Live MIDI Effect, setup and tests](sdk/max-for-live/articulation-stepper/README.md)
- [Axiom Pro 49: HyperControl and Live 12](docs/live/axiom-pro-49-hypercontrol-live12.md)
- [Chat review, evidence labels and access limits — 1 November 2026](docs/research/chat-review-2026-11-01.md)

The review found an empty Ableton cloud project and consolidated the related accessible chats outside it, plus local Ableton chats. Historical session reports and unverified experiments are labelled separately from documented guidance.

## Layout

```text
docs/
  move/             Drum kits, groove recipes and hardware workflows
  live/             Live knowledge and workflows
  music/            Musical principles, evidence and production recipes
  integrations/     Connections to other tools and projects
  development/      Roadmap, API boundaries and Max for Live
  research/         Chat provenance, corrections and access limits
sdk/
  control-surface/   Future controller integrations
  max-for-live/      Future Max for Live devices
  experiments/       Future Extensions SDK and other prototypes
examples/            Original, reproducible musical examples
tools/               Release installer and supporting scripts
```

Articulation Stepper includes editable source, a generated unfrozen Max for Live MIDI Effect, and automated tests. Live/Max host and Axiom hardware acceptance remain pending. The other SDK folders are reserved for future work.

## Knowledge conventions

Date source checks; link primary documentation for product facts. Label community inventories, uncertain transcriptions, subjective audition ideas and on-device observations separately. Record firmware, Live version and kit pad mappings with listening notes. Do not treat a historical catalogue as the inventory installed on a particular Move.

Keep proprietary factory samples, downloaded SDK packages, credentials and large Live Sets outside Git unless their licensing and storage are explicitly addressed. No repository license is assumed.
