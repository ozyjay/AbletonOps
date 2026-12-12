# Working on livecontrol

Use the [README](README.md) for the CLI contract and the [capability roadmap](docs/capabilities.md) for upcoming work, and the [verification guide](docs/verification.md) for release checks. Commands in the README assume the AbletonOps repository root.

Keep parsing and JSON output in `cli.py`, workflow guards, ordering, verification and recovery in `session.py`, and portable note and file operations in `notes.py` and `delivery.py`. Use the Live Set operations in `backend.py`. Keep AbletonOSC addresses, reply validation, backend-specific preflight and wire conversions in `backends/abletonosc.py`, and keep the codec and UDP transport in `osc.py`. Preserve one-based scene numbers at the CLI boundary and the single JSON result on stdout.

Use the production factory in `backends/__init__.py` for backend lifecycle. Observations and prepared writes use positional references from the current Set order. Keep backend substitutions in tests and preserve the separation between dispatch and read-back verification.

Use the latest stable Python 3.15 patch release for development, packaging and tests. Run the isolated tests against the checkout after changing command or protocol behavior. For release testing, reinstall the checkout before exercising the installed executable. Record the two results separately. See [verification](docs/verification.md).

For requests to operate the open Set, use the [livecontrol-session skill](.agents/skills/livecontrol-session/SKILL.md).

When updating the session skill, carry the same workflow changes into the copy OpenCode loads from `E:/Data/AbletonProjects/.agents/skills/livecontrol-session/SKILL.md`. Keep the absolute AbletonOps documentation links in the OpenCode copy and verify both copies after editing.
