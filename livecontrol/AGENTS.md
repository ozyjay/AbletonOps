# Working on livecontrol

Use the [README](README.md) for the CLI contract and the [capability roadmap](docs/capabilities.md) for upcoming work, and the [verification guide](docs/verification.md) for release checks. Commands in the README assume the AbletonOps repository root.

Keep OSC encoding and transport in `osc.py`, Live object operations in `session.py`, musical payload validation in `notes.py`, and command parsing and output in `cli.py`. Preserve one-based scene numbers at the CLI boundary and the single JSON result on stdout.

Use the latest stable Python 3.15 patch release for development, packaging and tests. Run the isolated tests against the checkout after changing command or protocol behavior. For release testing, reinstall the checkout before exercising the installed executable. Record the two results separately. See [verification](docs/verification.md).

For requests to operate the open Set, use the [livecontrol-session skill](.agents/skills/livecontrol-session/SKILL.md).
