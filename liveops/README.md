# LiveOps

LiveOps inventories saved Ableton Live Projects and Sets and searches indexed library folders. It runs offline on Windows with Python 3.15 and has no runtime dependencies.

For everyday use, follow the [release installer instructions](../README.md#install-the-windows-cli-releases). To work on LiveOps itself, run these commands from the AbletonOps repository root in PowerShell.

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

## Library index

Save a UTF-8 TOML file at `%LOCALAPPDATA%\AbletonOps\LiveOps\library.toml`, or pass `--config PATH` to either library command. Edit the example paths to match your folders. TOML single quotes preserve Windows backslashes. Relative paths start from the config directory.

```toml
[roots.user]
path = 'C:\Users\You\Documents\Ableton\User Library'
source = 'user_library'

[roots.samples]
path = 'E:\Samples'
source = 'samples'
```

The available sources are `user_library`, `samples`, `places`, `projects` and `templates`. Root names are case-sensitive. The index has the same basename as the config with a `.sqlite3` suffix. Keep it outside all configured roots and give each config in a directory a different basename. LiveOps records the full config filename in the index and rejects another config that resolves to the same index. Existing indexes stay readable. Their first refresh uses matching root names, paths and sources to establish ownership. If you need to change those values and ownership cannot be established, refresh with the previous root definitions first or use a new config basename.

```powershell
liveops library refresh --json
liveops library search 'closed hat' --type sample --json
liveops library refresh --root samples
liveops library search --root user --limit 20
```

Search matches a literal substring in filenames or relative paths, ignoring case. Omit the query to browse. Optional `--root` and `--type` narrow results. Use `next_offset` with `--offset` for the next page. Pages default to 100 results and support up to 1,000. Matches include the root and source, absolute and relative path, type, size, UTC modification time, last-seen time and freshness. Each response includes coverage for the selected roots.

| Type | File extensions |
| --- | --- |
| `sample` | `.wav`, `.aif`, `.aiff`, `.flac`, `.ogg`, `.mp3` |
| `preset`, `rack` | `.adv`, `.adg` |
| `max_for_live_device`, `clip`, `groove` | `.amxd`, `.alc`, `.agr` |
| `set`, `template` | `.als`. Files under a `templates` root or under a User Library's top-level `Templates` folder are classified as templates. |

The index identifies files by extension and reads filesystem metadata. Live Browser tags, installed devices and plug-ins, content inside Packs, and file loadability require a separate check. [Ableton file types](https://help.ableton.com/hc/en-us/articles/209769625-Live-specific-file-types) · [Template Sets](https://help.ableton.com/hc/en-us/articles/209067189-Default-Set-and-Template-Sets) · [Audio formats](https://help.ableton.com/hc/en-us/articles/211427589-Supported-Audio-File-Formats)

Refresh publishes one complete snapshot per root. A successful refresh incorporates additions, renames and removals. If a refresh fails, exceeds its entry limit or is interrupted, search retains the prior results as `stale`. A root with no complete snapshot is `unindexed`. A handled index error is recorded as `error` when the index remains writable. A `scanning` last-attempt status means the attempt has no recorded outcome yet, which can also occur after forced termination. Refresh again to confirm current coverage. Search does not access the roots, and its exit status is `0` even when results are stale or roots are unindexed.

Refresh skips symlinks and junctions and reports them. Descendant skips allow the rest of the root to publish. Roots reached through a link are unavailable to the scan. `--max-entries` defaults to 1,000,000 filesystem entries per root. Refresh reports all issue counts and up to 100 issue details per root. It exits `0` when all selected roots complete, `1` on incomplete scans or index errors, `2` on invalid usage or configuration, and `130` on Ctrl+C. Both commands print indented JSON by default and compact JSON with `--json`.

## Tests

Run the Windows tests from the repository root after installing LiveOps.

```powershell
.\liveops\.venv\Scripts\python.exe -m unittest discover -s liveops/tests -v
```

## Releases

Release Please tracks LiveOps separately, starting with `liveops-v0.1.0`. Use Conventional Commits such as `fix(liveops): handle a missing folder`. The release PR maintains the changelog and updates the version used by both `liveops --version` and the wheel metadata.

Use the [local PowerShell runner](../README.md#local-development-checks) for checkout and installed wheel checks. For a GitHub release, run **AbletonOps release** manually on `main` to prepare the release PR, then run it again after merging. It verifies the tagged wheel on Windows and attaches it and its SHA-256 checksum to the draft. To retry verification or upload, run it with the existing LiveOps draft tag as `release_tag`.
