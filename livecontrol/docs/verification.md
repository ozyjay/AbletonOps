# Verifying livecontrol

Run these commands from the AbletonOps root in PowerShell. The suite allocates its own loopback ports, so Live can stay open.

```powershell
$env:PYTHONPATH = (Resolve-Path .\livecontrol\src).Path
.\livecontrol\.venv\Scripts\python.exe -m unittest discover -s .\livecontrol\tests -v
```

For installed-package verification, use a fresh terminal so the checkout's `PYTHONPATH` cannot shadow the installation. Reinstall with the command in the [README](../README.md), then run its scratch-Set workflow. Check the source clip before and after creation, compare the new clip with the intended variation, and confirm a second create returns an occupied-slot error. Record the Live version, AbletonOSC revision, CLI revision or working-tree changes, and observed results in a dated release entry in this guide.
