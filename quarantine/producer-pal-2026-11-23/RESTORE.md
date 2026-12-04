# Producer Pal quarantine

Removed on 2026-11-23 from the Ableton Live 12.4.16 setup.

## Device restoration

- Move `AbletonProjects-Producer_Pal.amxd` back to `E:\Data\AbletonProjects\Producer_Pal.amxd`.
- Move `UserLibrary-Producer_Pal.amxd` back to `E:\Programs\AbletonResources\User Library\Presets\MIDI Effects\Max MIDI Effect\Producer_Pal.amxd`.

## Codex MCP restoration

Add this block before `[desktop]` in `C:\Users\User\.codex\config.toml`:

```toml
[mcp_servers.producer-pal]
command = 'D:\Programs\nodejs\npx.cmd'
args = ["-y", "producer-pal@latest"]
```

No Ableton preferences, controller entries, Live Sets, other Max devices, or npm caches were changed.
