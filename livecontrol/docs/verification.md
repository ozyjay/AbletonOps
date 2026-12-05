# Verifying livecontrol

The [test-hardening implementation plan](test-suite-plan.md) tracks proposed failure cases, scratch-Set fixtures and acceptance gates for future runs.

Run these commands from the AbletonOps root in PowerShell. The suite allocates its own loopback ports, so Live can stay open.

```powershell
$env:PYTHONPATH = (Resolve-Path .\livecontrol\src).Path
.\livecontrol\.venv\Scripts\python.exe -m unittest discover -s .\livecontrol\tests -v
```

For installed-package verification, use a fresh terminal so the checkout's `PYTHONPATH` cannot shadow the installation. Reinstall with the command in the [README](../README.md), then run its scratch-Set workflow. Check the source clip before and after creation, compare the new clip with the intended variation, and confirm a second create returns an occupied-slot error. Record the Live version, AbletonOSC revision, CLI revision or working-tree changes, and observed results in a dated release entry in this guide.

## 5 December 2026 capability increment

The installed package was built from the capability implementation working tree. The host executable reported Live 12.4.16 Suite on Windows. The installed AbletonOSC Control Surface responded to the pinned protocol. Its exact installed revision was unavailable from OSC.

The isolated suite passed 24 of 24 tests against both the checkout and the reinstalled executable.

- In a fresh Untitled Set, empty-slot lookup found scene 1. The installed CLI created the eight-beat example, read all 12 notes, reported first onset at beat 0 and final release at beat 7.875, and selected the four pitch-42 notes. Native MIDI duplication matched all 12 notes and playback bounds. A move verified its destination then cleared the source, and clear returned the destination to empty.
- A local velocity preview lowered only the four pitch-42 notes by five points. The stored clip diff showed eight matching notes and four edits. Audition switched to scene 2 after two bars, with playback confirmed by the clip status read. The scratch clips were cleared afterward.
- Transport status, play, stop and stopped seek read back successfully after allowing asynchronous updates. Track and scene creation, renaming, duplication, and deletion round-tripped. The scratch objects were removed after verification.
- The mixer snapshot workflow observed a panning change, previewed recall, restored the original value, and returned an empty diff. Track and routing reads and the first send read succeeded. The routing write path and other mixer setters still need their own checks.
- Song and scene properties, default MIDI launch settings, and an empty device inventory, Arrangement inventory and locator list returned valid results. The selection query returned a per-field backend error for the unselected device. Device parameter edits, timeline edits, audio edits and actual render output still need dedicated fixtures.
