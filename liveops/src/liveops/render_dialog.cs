using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Automation;
using System.Windows.Forms;

internal static partial class RenderDialog
{
    private const string ExportName = "Export Audio/Video";
    private const string SaveName = "Save Audio File As:";
    private const string OpenName = "Open Document:";
    private static readonly string[] SetSaveAsNames = { "Save Live Set As:", "Save Live Set As", "Save Document As:" };
    private const string SuiteSuffix = " - Ableton Live 12 Suite";
    private const uint RootOwner = 3;
    private static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
    private static bool submitted;

    private delegate bool WindowCallback(IntPtr window, IntPtr state);

    [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] private static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] private static extern IntPtr GetAncestor(IntPtr window, uint flags);
    [DllImport("user32.dll")] private static extern bool EnumWindows(WindowCallback callback, IntPtr state);
    [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr window);

    private static AutomationElement Find(AutomationElement root, AutomationProperty property, object value,
                                          TreeScope scope = TreeScope.Descendants)
    {
        return root.FindFirst(scope, new PropertyCondition(property, value));
    }

    private static AutomationElement Required(AutomationElement root, string id)
    {
        var item = Find(root, AutomationElement.AutomationIdProperty, id);
        if (item == null) throw new InvalidOperationException("Missing control: " + id);
        return item;
    }

    private static string Value(AutomationElement item)
    {
        object value;
        if (item.TryGetCurrentPattern(ValuePattern.Pattern, out value))
            return ((ValuePattern)value).Current.Value;
        if (item.TryGetCurrentPattern(RangeValuePattern.Pattern, out value))
            return ((RangeValuePattern)value).Current.Value.ToString(CultureInfo.InvariantCulture);
        if (item.TryGetCurrentPattern(TogglePattern.Pattern, out value))
            return ((TogglePattern)value).Current.ToggleState.ToString();
        if (item.TryGetCurrentPattern(SelectionPattern.Pattern, out value))
            return ((SelectionPattern)value).Current.GetSelection().Single().Current.Name;
        throw new InvalidOperationException("Cannot read: " + item.Current.Name);
    }

    private static AutomationElement MainWindow(string title, bool openingSet)
    {
        string expected = title + SuiteSuffix;
        var windows = AutomationElement.RootElement.FindAll(TreeScope.Children,
            new PropertyCondition(AutomationElement.NameProperty, expected));
        if (windows.Count > 1) throw new InvalidOperationException("Expected one exact Live Set window.");
        var window = windows.Count == 1 ? windows[0] : NativeMainWindow(expected);
        using (var process = Process.GetProcessById(window.Current.ProcessId))
        {
            var executable = process.MainModule.FileVersionInfo;
            bool supportedVersion = executable.FileVersion == "12.4.16" ||
                (openingSet && executable.FileVersion == "12.4.17");
            if (executable.FileName == null || Path.GetFileName(executable.FileName) != "Ableton Live 12 Suite.exe"
                || !supportedVersion)
                throw new InvalidOperationException(openingSet
                    ? "Expected Ableton Live 12.4.16 or 12.4.17 Suite."
                    : "Expected Ableton Live 12.4.16 Suite.");
        }
        return window;
    }

    private static AutomationElement NativeMainWindow(string expected)
    {
        var processes = Process.GetProcessesByName("Ableton Live 12 Suite");
        try
        {
            var matches = processes.Where(process => process.MainWindowTitle == expected &&
                process.MainWindowHandle != IntPtr.Zero).ToArray();
            if (matches.Length == 1)
            {
                var process = matches[0];
                var handle = process.MainWindowHandle;
                var window = AutomationElement.FromHandle(handle);
                if (window.Current.Name == expected && window.Current.ProcessId == process.Id &&
                    new IntPtr(window.Current.NativeWindowHandle) == handle)
                    return window;
            }
            throw new InvalidOperationException("Expected one exact Live Set window.");
        }
        finally
        {
            foreach (var process in processes) process.Dispose();
        }
    }

    private static AutomationElement Named(AutomationElement root, string name)
    {
        return Find(root, AutomationElement.NameProperty, name);
    }

    private static AutomationElement ActiveDialog(AutomationElement owner, string name)
    {
        var dialog = AutomationElement.FromHandle(GetForegroundWindow());
        if (dialog.Current.Name != name || !OwnedBy(dialog, owner))
            throw new InvalidOperationException("Expected foreground Live dialog: " + name);
        return dialog;
    }

    private static bool OwnedBy(AutomationElement dialog, AutomationElement owner)
    {
        return dialog.Current.ProcessId == owner.Current.ProcessId &&
            GetAncestor(new IntPtr(dialog.Current.NativeWindowHandle), RootOwner).ToInt64() == owner.Current.NativeWindowHandle;
    }

    private static bool MatchesDialog(AutomationElement dialog, AutomationElement owner, string[] titles)
    {
        return titles.Contains(dialog.Current.Name) && OwnedBy(dialog, owner) && dialog.Current.IsEnabled;
    }

    private static AutomationElement FindOwnedDialog(AutomationElement owner, params string[] titles)
    {
        var ownerHandle = new IntPtr(owner.Current.NativeWindowHandle);
        var handles = new List<IntPtr>();
        if (ownerHandle == IntPtr.Zero || !EnumWindows((handle, unused) =>
        {
            if (handle != ownerHandle && IsWindowVisible(handle) && GetAncestor(handle, RootOwner) == ownerHandle)
                handles.Add(handle);
            return true;
        }, IntPtr.Zero))
            throw new InvalidOperationException("Could not enumerate windows owned by the reviewed Live Set.");
        var dialogs = handles.Select(AutomationElement.FromHandle)
            .Where(dialog => MatchesDialog(dialog, owner, titles)).ToArray();
        if (dialogs.Length > 1)
            throw new InvalidOperationException("More than one matching dialog belongs to the reviewed Live Set.");
        return dialogs.SingleOrDefault();
    }

    private static AutomationElement ObserveSaveAs(AutomationElement owner)
    {
        var dialog = FindOwnedDialog(owner, SetSaveAsNames);
        if (dialog == null)
            throw new InvalidOperationException("Expected one open Save As dialog owned by the reviewed Live Set.");
        return dialog;
    }

    private static AutomationElement ObserveExport(AutomationElement owner)
    {
        var dialog = FindOwnedDialog(owner, ExportName);
        if (dialog == null)
            throw new InvalidOperationException("Expected one open Export Audio/Video dialog owned by the reviewed Live Set.");
        return dialog;
    }

    private static AutomationElement ReviewedSaveAs(AutomationElement owner, Dictionary<string, string> expected)
    {
        int handle;
        string identity;
        if (expected == null || !expected.TryGetValue("dialog", out identity) || !Int32.TryParse(identity, out handle))
            throw new InvalidOperationException("The Save As preview has no valid dialog handle.");
        var dialog = AutomationElement.FromHandle(new IntPtr(handle));
        if (!MatchesDialog(dialog, owner, SetSaveAsNames))
            throw new InvalidOperationException("The reviewed Live Save As dialog changed or is closed.");
        return dialog;
    }

    private static void RequireForeground(AutomationElement window)
    {
        if (!window.Current.IsEnabled ||
            !Automation.Compare(window, AutomationElement.FromHandle(GetForegroundWindow())))
            throw new InvalidOperationException("Bring the reviewed Live Set window to the foreground.");
    }

    private static void FocusForSessionAudio(AutomationElement window)
    {
        if (!window.Current.IsEnabled)
            throw new InvalidOperationException("Close Live's current dialog before listening.");
        var handle = new IntPtr(window.Current.NativeWindowHandle);
        if (GetForegroundWindow() != handle) SetForegroundWindow(handle);
        RequireForeground(window);
    }

    private static bool SessionVisible(AutomationElement window)
    {
        var view = Find(window, AutomationElement.AutomationIdProperty, "SessionView");
        return view != null && !view.Current.IsOffscreen;
    }

    private static void RunSessionAudio(string[] args)
    {
        var window = MainWindow(args[1], true);
        if (args[0] == "session-save-observe" || args[0] == "session-save-apply")
        {
            RunSave(args, window);
            return;
        }
        if (args[0] == "session-focus" || args[0] == "session-view")
        {
            FocusForSessionAudio(window);
            if (args[0] == "session-view" && !SessionVisible(window))
            {
                SendKeys.SendWait("{TAB}");
                if (!SessionVisible(window))
                    throw new InvalidOperationException("Live did not show Session View.");
            }
        }
        if (args[0] == "session-bounce")
        {
            var slot = Json.Deserialize<Dictionary<string, int>>(Console.ReadLine());
            FocusForSessionAudio(window);
            if (!SessionVisible(window) || Value(Required(window, "Transport.Play")) != "Off")
                throw new InvalidOperationException("Show Session View and stop transport before bouncing.");
            Required(window, String.Format("SessionView.Track[{0}].Slot[{1}]",
                slot["track_index"] - 1, slot["scene"] - 1));
            if (window.Current.Name != args[1] + SuiteSuffix)
                throw new InvalidOperationException("The disposable Set changed before bounce.");
            RequireForeground(window);
            submitted = true;
            SendKeys.SendWait("^b");
        }
        Console.WriteLine(Json.Serialize(new Dictionary<string, string> {
            {"title", window.Current.Name}, {"enabled", window.Current.IsEnabled.ToString()}
        }));
    }

    private static void PrepareDocumentDialog(AutomationElement window, bool save)
    {
        RequireForeground(window);
        SendKeys.SendWait(save ? "^+s" : "^o");
        var watch = Stopwatch.StartNew();
        while (watch.Elapsed.TotalSeconds < 5)
        {
            string title = AutomationElement.FromHandle(GetForegroundWindow()).Current.Name;
            if (save ? SetSaveAsNames.Contains(title) : title == OpenName) return;
            Thread.Sleep(75);
        }
        throw new InvalidOperationException("Live did not show the expected document dialog.");
    }

    private static Dictionary<string, string> Observe(AutomationElement window, AutomationElement dialog)
    {
        var evidence = new Dictionary<string, string>();
        evidence["title"] = window.Current.Name;
        evidence["process"] = window.Current.ProcessId.ToString();
        using (var process = Process.GetProcessById(window.Current.ProcessId))
            evidence["process_started"] = process.StartTime.ToUniversalTime().Ticks.ToString();
        evidence["window"] = dialog.Current.NativeWindowHandle.ToString();
        evidence["tempo"] = Value(Required(window, "Transport.Tempo"));
        evidence["numerator"] = Value(Required(window, "Transport.TimeSignature.Numerator"));
        evidence["denominator"] = Value(Required(window, "Transport.TimeSignature.Denominator"));
        evidence["playing"] = Value(Required(window, "Transport.Play"));
        var arrangement = Required(window, "ArrangementView");
        if (arrangement.Current.IsOffscreen) throw new InvalidOperationException("Show Arrangement View.");
        evidence["arrangement"] = arrangement.Current.Name;
        foreach (string id in Settings)
            evidence[id] = Value(Required(dialog, "Base." + id));
        return evidence;
    }

    private static readonly string[] Settings = {
        "RenderedTrack",
        "RenderStartBox.RenderStart.Bars", "RenderStartBox.RenderStart.Beats", "RenderStartBox.RenderStart.Subdivisions",
        "RenderLengthBox.RenderLength.Bars", "RenderLengthBox.RenderLength.Beats", "RenderLengthBox.RenderLength.Subdivisions",
        "RenderAsLoopBox.RenderAsLoop", "ConvertToMonoBox.ConvertToMono", "NormalizeBox.Normalize",
        "AnalysisFileBox.CreateAnalysisFile", "SampleRateBox.SampleRate", "EncodePcmBox.EncodePcm", "FileTypeBox.FileType",
        "FileTypeOptionsBox.FileTypeOptionsCardView.BitDepthBox.BitDepth",
        "FileTypeOptionsBox.FileTypeOptionsCardView.DitherTypeBox.DitherType",
        "EncodeMp3Box.EncodeMp3", "VideoOptionsCardView.CreateVideoBox.CreateVideo"
    };

    private static void Invoke(AutomationElement item)
    {
        ((InvokePattern)item.GetCurrentPattern(InvokePattern.Pattern)).Invoke();
    }

    private static AutomationElement DocumentFilename(AutomationElement dialog)
    {
        var fields = dialog.FindAll(TreeScope.Descendants, new AndCondition(
            new OrCondition(
                new PropertyCondition(AutomationElement.AutomationIdProperty, "1148"),
                new PropertyCondition(AutomationElement.AutomationIdProperty, "1001")),
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Edit),
            new PropertyCondition(AutomationElement.NameProperty, "File name:")));
        if (fields.Count != 1) throw new InvalidOperationException("Expected one editable File name field.");
        return fields[0];
    }

    private static Dictionary<string, string> ObserveDocumentDialog(AutomationElement window, AutomationElement dialog)
    {
        var state = new Dictionary<string, string>();
        state["title"] = window.Current.Name;
        state["process"] = window.Current.ProcessId.ToString();
        using (var process = Process.GetProcessById(window.Current.ProcessId))
            state["process_started"] = process.StartTime.ToUniversalTime().Ticks.ToString();
        state["window"] = window.Current.NativeWindowHandle.ToString();
        state["dialog"] = dialog.Current.NativeWindowHandle.ToString();
        state["filename"] = Value(DocumentFilename(dialog));
        return state;
    }

    private static bool SameEvidence(Dictionary<string, string> actual, Dictionary<string, string> expected)
    {
        return expected != null && actual.Count == expected.Count &&
            actual.All(entry => expected.ContainsKey(entry.Key) && expected[entry.Key] == entry.Value);
    }

    private static void RunSave(string[] args, AutomationElement window)
    {
        Dictionary<string, string> state;
        using (var process = Process.GetProcessById(window.Current.ProcessId))
        {
            state = new Dictionary<string, string> {
                {"title", window.Current.Name},
                {"process", window.Current.ProcessId.ToString()},
                {"process_started", process.StartTime.ToUniversalTime().Ticks.ToString()},
                {"window", window.Current.NativeWindowHandle.ToString()},
                {"enabled", window.Current.IsEnabled.ToString()},
            };
        }
        if (args[0] == "save-apply" || args[0] == "session-save-apply")
        {
            var expected = Json.Deserialize<Dictionary<string, string>>(Console.ReadLine());
            if (!args[1].EndsWith("*", StringComparison.Ordinal) || !SameEvidence(state, expected) ||
                window.Current.Name != args[1] + SuiteSuffix)
                throw new InvalidOperationException("The reviewed dirty Live Set window changed.");
            RequireForeground(window);
            submitted = true;
            SendKeys.SendWait("^s");
        }
        Console.WriteLine(Json.Serialize(state));
    }

    private static void RunDocumentDialog(string[] args, AutomationElement window, bool save)
    {
        if (!save && args[1].EndsWith("*", StringComparison.Ordinal))
            throw new InvalidOperationException("Resolve unsaved changes in Live before applying an Open plan.");
        string buttonName = save ? "Save" : "Open";
        bool apply = args[0].EndsWith("-apply", StringComparison.Ordinal);
        var expected = apply ? Json.Deserialize<Dictionary<string, string>>(Console.ReadLine()) : null;
        if (args[0].EndsWith("-prepare", StringComparison.Ordinal)) PrepareDocumentDialog(window, save);
        Func<AutomationElement> resolveDialog;
        if (!save)
            resolveDialog = () => ActiveDialog(window, OpenName);
        else if (apply)
            resolveDialog = () => ReviewedSaveAs(window, expected);
        else
            resolveDialog = () => ObserveSaveAs(window);
        var dialog = resolveDialog();
        var state = ObserveDocumentDialog(window, dialog);
        if (apply)
        {
            if (!SameEvidence(state, expected))
                throw new InvalidOperationException("Live Set or document dialog evidence changed.");
            var filename = (ValuePattern)DocumentFilename(dialog).GetCurrentPattern(ValuePattern.Pattern);
            var button = dialog.FindFirst(TreeScope.Descendants, new AndCondition(
                new PropertyCondition(AutomationElement.AutomationIdProperty, "1"),
                new PropertyCondition(AutomationElement.NameProperty, buttonName),
                new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Button)));
            if (button == null) throw new InvalidOperationException("Expected the " + buttonName + " button.");
            var target = args[2];
            if (!Path.IsPathRooted(target) || (save ? File.Exists(target) || Directory.Exists(target) : !File.Exists(target)) ||
                !Automation.Compare(dialog, resolveDialog()))
                throw new InvalidOperationException("The planned destination or Live dialog changed.");
            filename.SetValue(target);
            if (filename.Current.Value != target || window.Current.Name != state["title"] ||
                (save && (File.Exists(target) || Directory.Exists(target))) ||
                !Automation.Compare(dialog, resolveDialog()))
                throw new InvalidOperationException("The file selection or Live dialog changed.");
            submitted = true;
            Invoke(button);
        }
        Console.WriteLine(Json.Serialize(state));
    }

    private static AutomationElement WaitForSave(AutomationElement window)
    {
        var deadline = Stopwatch.StartNew();
        while (deadline.Elapsed.TotalSeconds < 5)
        {
            var save = FindOwnedDialog(window, SaveName);
            if (save != null) return save;
            Thread.Sleep(100);
        }
        throw new InvalidOperationException("Live did not open the WAV save dialog.");
    }

    private static void SubmitExport(AutomationElement window, AutomationElement dialog, string title,
                                     string stage, bool stems)
    {
        var exportButton = Required(dialog, "Base.FinalButtonsBox.ExportButton");
        submitted = true;
        Invoke(exportButton);
        var save = WaitForSave(window);
        var field = stems ? DocumentFilename(save) : Required(save, "1001");
        var filename = (ValuePattern)field.GetCurrentPattern(ValuePattern.Pattern);
        filename.SetValue(stage);
        var button = save.FindFirst(TreeScope.Descendants, new AndCondition(
            new PropertyCondition(AutomationElement.AutomationIdProperty, "1"),
            new PropertyCondition(AutomationElement.NameProperty, "Save"),
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Button)));
        if (button == null) throw new InvalidOperationException("Expected the Save button.");
        var currentSave = FindOwnedDialog(window, SaveName);
        if (filename.Current.Value != stage || File.Exists(stage) || Directory.Exists(stage) ||
            (stems && Directory.EnumerateFileSystemEntries(Path.GetDirectoryName(stage)).Any()) ||
            window.Current.Name != title || currentSave == null || !Automation.Compare(save, currentSave))
            throw new InvalidOperationException("The staging filename, Live Set or save dialog changed.");
        Invoke(button);
    }

    private static void Dispatch(AutomationElement window, AutomationElement dialog, string title, string stage)
    {
        SubmitExport(window, dialog, title, stage, false);
        // Live can retain the export or progress dialog until the file is closed.
        while (true)
        {
            Thread.Sleep(150);
            if (window.Current.IsEnabled && Named(window, ExportName) == null && File.Exists(stage))
            {
                try
                {
                    using (File.Open(stage, FileMode.Open, FileAccess.Read, FileShare.None)) { }
                    return;
                }
                catch (IOException) { }
            }
        }
    }

    private static Dictionary<string, string> ObserveStems(AutomationElement window, AutomationElement dialog)
    {
        var state = Observe(window, dialog);
        state["Base.RenderStemsBox.RenderStems"] = Value(Required(dialog, "Base.RenderStemsBox.RenderStems"));
        var headers = Required(window, "ArrangementView.ArrangerHeaderManager");
        var tracks = new List<string>();
        foreach (AutomationElement row in headers.FindAll(TreeScope.Children, Condition.TrueCondition))
        {
            object value;
            if (!row.TryGetCurrentPattern(SelectionItemPattern.Pattern, out value) ||
                !((SelectionItemPattern)value).Current.IsSelected) continue;
            if (!row.Current.AutomationId.StartsWith("ArrangementView.Track[", StringComparison.Ordinal))
                throw new InvalidOperationException("Select regular Arrangement tracks for the stem export.");
            tracks.Add(row.Current.Name);
        }
        if (tracks.Count == 0)
            throw new InvalidOperationException("Live did not expose the selected Arrangement track headers.");
        state["selected_tracks"] = Json.Serialize(tracks);
        return state;
    }

    private static void RunStems(string[] args)
    {
        var window = MainWindow(args[1], true);
        var dialog = ObserveExport(window);
        var state = ObserveStems(window, dialog);
        if (args[0] == "stems-apply")
        {
            var expected = Json.Deserialize<Dictionary<string, string>>(Console.ReadLine());
            var stage = args[2];
            var folder = Path.GetDirectoryName(stage);
            if (!SameEvidence(state, expected) || !Automation.Compare(dialog, ObserveExport(window)) ||
                !Directory.Exists(folder) || Directory.EnumerateFileSystemEntries(folder).Any())
                throw new InvalidOperationException("The Set, selection, export dialog or empty staging folder changed.");
            int count = Json.Deserialize<string[]>(state["selected_tracks"]).Length;
            SubmitExport(window, dialog, state["title"], stage, true);
            while (true)
            {
                Thread.Sleep(150);
                var outputs = Directory.GetFiles(folder, "*.wav");
                if (window.Current.IsEnabled && FindOwnedDialog(window, ExportName, SaveName) == null &&
                    outputs.Length >= count &&
                    outputs.All(CanReadCompleteFile)) break;
            }
        }
        Console.WriteLine(Json.Serialize(state));
    }

    private static bool CanReadCompleteFile(string output)
    {
        try
        {
            using (File.Open(output, FileMode.Open, FileAccess.Read, FileShare.None)) { }
            return true;
        }
        catch (IOException) { return false; }
    }

    private static void Run(string[] args)
    {
        if (args[0] == "pack-status")
        {
            ReadPackStatus();
            return;
        }
        if (args[0] == "pack-download-preview")
        {
            PreviewPackDownload(args[1]);
            return;
        }
        if (args[0] == "pack-download-apply")
        {
            DispatchPackDownload(args[1]);
            return;
        }
        if (args[0] == "pack-download-observe")
        {
            ObservePackDownload();
            return;
        }
        if (args[0].StartsWith("session-", StringComparison.Ordinal))
        {
            RunSessionAudio(args);
            return;
        }
        if (args[0] == "live-clip-observe" || args[0] == "live-clip-apply")
        {
            RunLiveClip(args[1], args[0] == "live-clip-apply");
            return;
        }
        if (args[0] == "stems-observe" || args[0] == "stems-apply")
        {
            RunStems(args);
            return;
        }
        bool openingSet = args[0] == "open-observe" || args[0] == "open-apply" || args[0] == "open-prepare";
        var window = MainWindow(args[1], openingSet);
        if (openingSet)
        {
            RunDocumentDialog(args, window, false);
            return;
        }
        if (args[0] == "save-as-observe" || args[0] == "save-as-apply" || args[0] == "save-as-prepare")
        {
            RunDocumentDialog(args, window, true);
            return;
        }
        if (args[0] == "save-as-active")
        {
            using (var process = Process.GetProcessById(window.Current.ProcessId))
            {
                Console.WriteLine(Json.Serialize(new Dictionary<string, string> {
                    {"process", window.Current.ProcessId.ToString()},
                    {"process_started", process.StartTime.ToUniversalTime().Ticks.ToString()},
                    {"enabled", window.Current.IsEnabled.ToString()},
                }));
            }
            return;
        }
        if (args[0] == "save-observe" || args[0] == "save-apply")
        {
            RunSave(args, window);
            return;
        }
        var dialog = ObserveExport(window);
        var state = Observe(window, dialog);
        if (args[0] == "apply")
        {
            var expected = Json.Deserialize<Dictionary<string, string>>(Console.ReadLine());
            if (!SameEvidence(state, expected) ||
                !Automation.Compare(dialog, ObserveExport(window)))
                throw new InvalidOperationException("Live Set or Export dialog evidence changed.");
            Dispatch(window, dialog, state["title"], args[2]);
        }
        Console.WriteLine(Json.Serialize(state));
    }

    [STAThread]
    private static int Main(string[] args)
    {
        Console.OutputEncoding = new System.Text.UTF8Encoding(false);
        Console.InputEncoding = new System.Text.UTF8Encoding(false);
        try
        {
            using (var gate = new Mutex(false, @"Local\AbletonOps.LiveOps.RenderDialog"))
            {
                bool acquired;
                try { acquired = gate.WaitOne(0); }
                catch (AbandonedMutexException) { acquired = true; }
                if (!acquired) throw new InvalidOperationException("Another LiveOps operation owns the Live dialog.");
                try { Run(args); }
                finally { gate.ReleaseMutex(); }
            }
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.Message);
            return submitted ? 2 : 1;
        }
    }
}
