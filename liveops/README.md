# LiveOps

LiveOps inventories saved Ableton Live Projects and Sets from disk. It runs offline on Windows with Python 3.15 and has no runtime dependencies.

From the AbletonOps repository root in PowerShell, install LiveOps into its repository virtual environment and choose a folder to scan.

```powershell
py -3.15 -m venv .\liveops\.venv
.\liveops\.venv\Scripts\python.exe -m pip install .\liveops
.\liveops\path.ps1
liveops --version
liveops list-sets --root 'E:\Data\AbletonProjects' --json
```

The [PATH script](path.ps1) applies to the current PowerShell session and its child processes. Run it again in a fresh terminal. Use `./liveops/path.ps1 Status` to check which command PowerShell finds and `./liveops/path.ps1 Remove` to remove this checkout's LiveOps entry.

Omit `--json` for indented JSON. Pass `--include-backups` to list Sets from each Project's top-level `Backup` folder.

## Output

| Field | Meaning |
| --- | --- |
| `root` | Absolute scan path, resolved when accessible. Relative input is resolved from the current directory. |
| `status` | `complete`, `partial`, or `error`. |
| `projects` | Folders identified by a real `Ableton Project Info` directory. Each entry has its `path`, `sets`, and `backup_sets`. Empty Projects are included. |
| `loose_sets` | `.als` files without a Project ancestor inside the scan root. |
| `issues` | Affected `path`, `code`, and `message` for filesystem errors and skipped links. |

Each Set record includes its absolute `path`, `size_bytes`, and UTC `modified_at` timestamp. A Set belongs to its nearest Project ancestor inside the scan root. To see membership when a Set is stored in a Project subfolder, scan from the Project folder or above it. The scan reads filesystem metadata and skips Project Info contents, symlinks, and junctions. Results reflect saved files observed during the scan. Active Set state and media dependencies are outside this command's scope.

Exit status `0` indicates a complete scan. Exit status `1` indicates a partial scan with findings retained, or an unusable root. Exit status `2` indicates an argument error. With `--json`, argument errors also return a JSON `error` object on stdout.

## Tests

Run the Windows tests from the repository root after installing LiveOps.

```powershell
.\liveops\.venv\Scripts\python.exe -m unittest discover -s liveops/tests -v
```

## Releases

Release Please tracks LiveOps separately, starting with `liveops-v0.1.0`. Use Conventional Commits such as `fix(liveops): handle a missing folder`. The release PR maintains the changelog and updates the version used by both `liveops --version` and the wheel metadata.

After a release PR merges, **AbletonOps release** verifies the tagged wheel on Windows and attaches it and its SHA-256 checksum to the draft. To retry verification or upload, run the workflow from `main` with the existing LiveOps draft tag as `release_tag`.
