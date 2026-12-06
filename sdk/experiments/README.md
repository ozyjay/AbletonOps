# Two-bar house groove prototype

Run from the repository root with Python 3.15. The experiment writes a new portable LiveControl note file without connecting to Live.

```powershell
py -3.15 sdk/experiments/house_groove.py house-test.json --swing 62 --hat-variation 8 --seed 17
py -3.15 -m unittest discover -s sdk/experiments -v
```

The pattern spans two bars of 4/4 with a quarter-note pulse. Kick anchors at all eight beats and clap anchors on beats 2 and 4 of each bar. The default MIDI pads are kick 36, clap 39 and closed hat 42. The mapping accepts distinct integers from 0 to 127. Confirm the actual pad mapping in the rack. The audible offbeat hats stay halfway between kicks. Each ghost hat starts in the second sixteenth of that offbeat half-beat. Swing ranges from 50 to 66 percent of the half-beat, placing ghost hats at 0.75 to 0.83 beats after each kick. Set velocity variation from 0 to 16 MIDI points around ghost velocity 52. The seed is an integer from 0 to 4,294,967,295. Use 110–140 BPM, starting at the default 124. Set tempo separately in Live because the portable note format stores time in beats.

The pattern has 28 events, with a maximum of two simultaneous notes at the kick/clap anchors. Tests verify repeatability, changes with another seed, pitch mapping, and timing and velocity bounds at maximum swing. Both checked-in examples export as eight-beat MIDI files. Compare [straight](../../examples/music/modern-house-bass/generated-straight.json) with [62% swing](../../examples/music/modern-house-bass/generated-swing.json) using the same rack, tempo and bass loop. The ghost offsets change by 0.06 beats, about 29 ms at 124 BPM. All velocities and other onsets stay fixed. For a separate accent test, keep swing fixed and compare two seeds with the same nonzero variation. Listening results are pending.

## LiveOps and LiveControl MCP prototype

Configure an MCP client to launch Python 3.15 with `sdk/experiments/abletonops_mcp.py` and the following arguments, using absolute paths to both installed Windows executables and a LiveOps library configuration:

```powershell
python sdk/experiments/abletonops_mcp.py --liveops E:\tools\liveops.exe --livecontrol E:\tools\livecontrol.exe --config E:\library.toml
```

The local stdio server implements MCP `2025-06-18` initialization and exposes four read-only tools by default. Use `liveops_capabilities` and `livecontrol_capabilities` to see available operations and recorded verification, `liveops_search_library` to search the configured index, and `livecontrol_inspect` for the current Set inventory. Capability reports and search work without Live and independently of the mutex. Cooperating server processes in the same Windows session use a named mutex for Live operations. If another process holds it for two seconds, the call returns `bridge_busy`. Direct LiveControl calls use the existing AbletonOSC port ownership check. Set lifecycle writes and holding the mutex through a full open, load, edit and save operation remain pending. [MCP stdio transport](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports) · [Tool discovery](https://modelcontextprotocol.io/specification/2025-06-18/server/tools)

To authorize one reviewed render plan, launch the server with `--approved-render-plan <absolute JSON path>` and `--approved-render-id <id from that plan>`. The resulting `liveops_render_apply` tool accepts that same `plan_id`. LiveOps checks the ID against the file it actually loads and performs its normal dialog, collision and recovery checks. The server holds the mutex until the CLI returns, and LiveOps owns the adapter deadlines. A guided handoff and replacement-plan rejection passed through installed executables. A Live dispatch through MCP remains to be checked. [Preparing a LiveOps render plan](../../liveops/README.md#render-a-main-wav)
