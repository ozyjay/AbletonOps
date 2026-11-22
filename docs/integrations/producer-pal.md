# Producer Pal: installation, local evidence and workflow

Reviewed 1 November 2026. Status labels distinguish documentation from observations. This review did not connect to or modify a running Live Set.

## Components and verified local evidence

Producer Pal uses a Max for Live device inside a Live Set and, for the npx route, a separate stdio-to-HTTP MCP bridge. The cached package README confirms this architecture and Live 12.3+ with Max for Live; the [upstream guide](https://producer-pal.org/guide) describes the available interfaces.

| Item | Evidence on review date |
| --- | --- |
| Device copy | `E:\Data\AbletonProjects\Producer_Pal.amxd` exists, 10,605,147 bytes |
| Cached bridge package | `C:\Users\User\AppData\Local\npm-cache\_npx\6400f48a80d4a151\node_modules\producer-pal` exists; package.json reports 2.5.0 |
| Device version / loaded state | Not inspected; bridge version does not establish device version |
| User Library installation | Not verified; earlier chat's suggested default location was a guess |

npx cache folders are disposable, not permanent installation paths. An earlier chat reported bridge 2.4.0; today's package evidence supersedes that cached-version claim. The desktop MCP configuration was not changed or fully re-audited.

## Documented setup

Current [Producer Pal desktop installation instructions](https://producer-pal.org/installation/chatgpt-app) recommend Live 12.4+ and Node.js 22+ for that client route (the bridge itself needs Node 20+).

1. Load `Producer_Pal.amxd` onto a MIDI track; check for **Producer Pal Running**.
2. Use **Finish installation** to install its remote script, restart Live, then select **Producer Pal** as a Control Surface with Input and Output **None**. Current guidance recommends this for automation, undo/redo and plug-in loading; the historical chat's device-only recipe was incomplete for those features.
3. For an MCP client, configure STDIO command `npx` and separate arguments `-y`, `producer-pal@latest`. The package's cached README also documents this configuration. Check the current client UI rather than assuming old mode labels still match.
4. Read the Set before editing. Save the Set, and optionally include the device in a [named template](../live/setup-and-templates.md).

Documentation describes capabilities; a listed tool does not establish a working local connection. Verify the handshake and installed device/script versions before relying on them.

## Local-model option and switching assistants

The [Ollama guide](https://producer-pal.org/installation/ollama) documents a tool-capable local model, optional **Small Model Mode**, and the built-in Chat UI configured with provider **Ollama (local)** and `http://localhost:11434` when both run on this PC.

**Historical report, not reverified:** **Locate Producer Pal** records the user's choice `gemma4:e4b`, Ollama under `E:\Programs\Ollama`, models under `D:\Ollama\Models`, and a successful earlier model test. The final Chat UI selection was left for the user. Do not infer that it is currently configured. Earlier hardware-fit and model-size estimates are not retained as benchmarks.

**Unverified experiment:** alternate the MCP assistant and local Chat UI against the same device. Let one finish, then have the other reread the Set. Simultaneous editing and conflict recovery have not been validated; no concurrency guarantee was established.

Suggested first request: “Read the current Set's tempo, tracks, devices and selected clip; make no changes.” Then test one small edit on a disposable Set and verify the result in Live. The docs review itself authorizes no musical edits.

See [review provenance](../research/chat-review-2026-11-01.md) and [API route selection](../development/roadmap.md).
