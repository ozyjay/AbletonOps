# Working on AbletonOps

For composition, groove, sound design or mixing requests, start with the [musical knowledge base](docs/music/README.md). Use the relevant recipe and sources alongside the user's musical intent. Preserve the baseline when proposing alternatives. State the variable being tested and how the musician can audition it.

For operations on an open Live Set, follow the [LiveControl instructions](livecontrol/AGENTS.md) and [session skill](livecontrol/.agents/skills/livecontrol-session/SKILL.md). Keep musical planning and examples in the knowledge base. Use the CLI capability report and recorded host checks to choose execution steps.

When adding music knowledge, follow the [evidence and attribution conventions](docs/music/README.md#evidence-and-attribution). Keep earlier hardware guides and historical observations as linked references.

## Software design and review

- Read the [development design guide](docs/development/design.md) before changing code. Trace the affected entry point, preserve caller contracts and existing data, and keep policy separate from I/O and host-specific details.
- Extend existing responsibilities and patterns when they fit. Introduce an abstraction when it isolates a real source of change or a shared invariant. Prefer a direct implementation when the use case is still local.
- Review changed code for avoidable coupling, duplication of rules, mixed responsibilities, and hard-to-follow control flow. Fix confirmed smells within the change's scope. Record consequential follow-up work with its location, impact, and proposed verification.
- Use the [design-review skill](docs/development/skills/design-review/SKILL.md) for architecture or contract changes, changes to write recovery, explicit design reviews, and triage of the [recurring design-smell scan](docs/development/design.md#recurring-review).

## Adding a supported tool

Include operational setup in the same change that introduces the tool. Use [LiveOps](liveops/README.md) and [LiveControl](livecontrol/README.md) as examples.

- **Install and first run.** Give the tool its own README with supported platforms and prerequisites, copyable installation commands, and a first-use example. For a Windows CLI installed into a repository virtual environment, provide a tool-local `path.ps1` with session-scoped `Add`, `Status`, and `Remove` commands. Document how to run the executable directly and verify that PATH changes affect only that tool's entry.
- **Version and release.** Give every packaged CLI a `--version` value from the same source as its package metadata. Register independently released packages as separate [Release Please components](release-please-config.json) with component-prefixed tags, changelogs, and draft releases. Follow the existing Conventional Commit scopes and document the release and retry commands.
- **Verification.** Run the checkout tests and exercise the installed artifact through its normal entry point. Wire the package into the [AbletonOps release workflow](.github/workflows/livecontrol-release.yml) to build from the tag, verify that the tag, package metadata, and reported version agree, and attach the tested artifact and SHA-256 checksum to the draft. For tools that operate on an open Live Set, record disposable host checks separately using the [LiveControl verification guide](livecontrol/docs/verification.md).
