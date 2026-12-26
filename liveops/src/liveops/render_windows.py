"""Windows UI Automation for English Live Suite, with version checks by operation."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


class DialogError(Exception):
    def __init__(self, message, *, uncertain=False):
        super().__init__(message)
        self.uncertain = uncertain


class WindowsLiveDialog:
    def _run(self, action, title, *, stage=None, evidence=None):
        if sys.platform != "win32":
            raise DialogError("Windows UI Automation requires an interactive Windows desktop.")
        framework = Path(os.environ["SystemRoot"]) / "Microsoft.NET" / "Framework64" / "v4.0.30319"
        compiler = framework / "csc.exe"
        if not compiler.is_file():
            raise DialogError("The Windows .NET Framework 4.x C# compiler is unavailable.")
        mutating = stage is not None or action in {
            "save-apply", "live-clip-apply", "session-bounce", "session-save-apply", "pack-download-apply",
        }
        with TemporaryDirectory(prefix="liveops-render-") as directory:
            helper = Path(directory) / "render-dialog.exe"
            try:
                result = subprocess.run(
                    [str(compiler), "/nologo", f"/out:{helper}",
                     *(f"/r:{framework / library}" for library in (
                         "WPF/UIAutomationClient.dll", "WPF/UIAutomationTypes.dll", "System.Web.Extensions.dll",
                         "System.Windows.Forms.dll", "WPF/WindowsBase.dll")),
                     *(str(Path(__file__).with_name(name)) for name in (
                         "render_dialog.cs", "live_clip_dialog.cs", "pack_status_dialog.cs"))],
                    check=False, capture_output=True, text=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW,
                )
            except subprocess.TimeoutExpired as error:
                raise DialogError("The Windows render adapter build timed out.") from error
            if result.returncode:
                raise DialogError(f"Could not compile the Windows render adapter. {result.stdout.strip()}")
            command = [str(helper), action, title]
            if stage is not None:
                command.append(str(stage))
            try:
                result = subprocess.run(command, check=False, input=json.dumps(evidence), capture_output=True, text=True,
                                        encoding="utf-8", errors="replace", timeout=120,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
            except (subprocess.TimeoutExpired, KeyboardInterrupt) as error:
                raise DialogError("Timed out or cancelled while waiting for Live. Observe the dialog before retrying.",
                                  uncertain=mutating) from error
            if result.returncode:
                raise DialogError(result.stderr.strip() or "The Windows render adapter exited unexpectedly.",
                                  uncertain=mutating and result.returncode != 1)
            try:
                return json.loads(result.stdout)
            except ValueError as error:
                raise DialogError("The Windows render adapter returned invalid evidence.",
                                  uncertain=mutating) from error

    def observe(self, title):
        return self._run("observe", title)

    def observe_pack_status(self):
        return self._run("pack-status", "")

    def preview_pack_download(self, pack):
        return self._run("pack-download-preview", pack)

    def submit_pack_download(self, pack, evidence):
        return self._run("pack-download-apply", pack, evidence=evidence)

    def observe_pack_download(self):
        return self._run("pack-download-observe", "")

    def dispatch(self, title, evidence, stage):
        self._run("apply", title, stage=stage, evidence=evidence)

    def observe_stems(self, title):
        return self._run("stems-observe", title)

    def dispatch_stems(self, title, evidence, stage):
        self._run("stems-apply", title, stage=stage, evidence=evidence)

    def observe_open(self, title):
        return self._run("open-observe", title)

    def prepare_open(self, title):
        return self._run("open-prepare", title)

    def dispatch_open(self, title, evidence, target):
        self._run("open-apply", title, stage=target, evidence=evidence)

    def observe_save_as(self, title):
        return self._run("save-as-observe", title)

    def prepare_save_as(self, title):
        return self._run("save-as-prepare", title)

    def dispatch_save_as(self, title, evidence, target):
        self._run("save-as-apply", title, stage=target, evidence=evidence)

    def active_saved_set(self, title):
        return self._run("save-as-active", title)

    def observe_save_window(self, title):
        return self._run("save-observe", title)

    def dispatch_save(self, title, evidence):
        self._run("save-apply", title, evidence=evidence)

    def observe_live_clip_drop(self, title, target):
        return self._run("live-clip-observe", title, evidence={"target": target})

    def dispatch_live_clip_drop(self, title, target, evidence):
        self._run("live-clip-apply", title, evidence={"target": target, "window": evidence})

    def session_window(self, title):
        return self._run("session-observe", title)

    def focus_session_window(self, title, *, show_session=False):
        self._run("session-view" if show_session else "session-focus", title)

    def bounce_session_slot(self, title, track_index, scene):
        self._run("session-bounce", title, evidence={"track_index": track_index, "scene": scene})

    def save_session_copy(self, title):
        evidence = self._run("session-save-observe", title)
        self._run("session-save-apply", title, evidence=evidence)


WindowsRenderDialog = WindowsLiveDialog
