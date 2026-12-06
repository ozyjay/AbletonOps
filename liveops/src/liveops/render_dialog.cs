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

internal static class RenderDialog
{
    private const string ExportName = "Export Audio/Video";
    private const string SaveName = "Save Audio File As:";
    private const string SuiteSuffix = " - Ableton Live 12 Suite";
    private static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
    private static bool submitted;

    [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] private static extern IntPtr GetAncestor(IntPtr window, uint flags);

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

    private static AutomationElement MainWindow(string title)
    {
        var windows = AutomationElement.RootElement.FindAll(TreeScope.Children,
            new PropertyCondition(AutomationElement.NameProperty, title + SuiteSuffix));
        if (windows.Count != 1) throw new InvalidOperationException("Expected one exact Live Set window.");
        var window = windows[0];
        using (var process = Process.GetProcessById(window.Current.ProcessId))
        {
            var executable = process.MainModule.FileVersionInfo;
            if (executable.FileName == null || Path.GetFileName(executable.FileName) != "Ableton Live 12 Suite.exe"
                || executable.FileVersion != "12.4.16")
                throw new InvalidOperationException("Expected Ableton Live 12.4.16 Suite.");
        }
        return window;
    }

    private static AutomationElement Named(AutomationElement root, string name)
    {
        return Find(root, AutomationElement.NameProperty, name);
    }

    private static AutomationElement ActiveDialog(AutomationElement owner, string name)
    {
        var dialog = AutomationElement.FromHandle(GetForegroundWindow());
        if (dialog.Current.Name != name || dialog.Current.ProcessId != owner.Current.ProcessId ||
            GetAncestor(new IntPtr(dialog.Current.NativeWindowHandle), 3).ToInt64() != owner.Current.NativeWindowHandle)
            throw new InvalidOperationException("Expected foreground Live dialog: " + name);
        return dialog;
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

    private static AutomationElement WaitForSave(AutomationElement window)
    {
        var deadline = Stopwatch.StartNew();
        while (deadline.Elapsed.TotalSeconds < 5)
        {
            var foreground = AutomationElement.FromHandle(GetForegroundWindow());
            if (foreground.Current.Name != ExportName) return ActiveDialog(window, SaveName);
            Thread.Sleep(100);
        }
        throw new InvalidOperationException("Live did not open the WAV save dialog.");
    }

    private static void Dispatch(AutomationElement window, AutomationElement dialog, string stage)
    {
        Invoke(Required(dialog, "Base.FinalButtonsBox.ExportButton"));
        var save = WaitForSave(window);
        var filename = (ValuePattern)Required(save, "1001").GetCurrentPattern(ValuePattern.Pattern);
        filename.SetValue(stage);
        if (filename.Current.Value != stage || File.Exists(stage) || Directory.Exists(stage) ||
            !Automation.Compare(save, ActiveDialog(window, SaveName)))
            throw new InvalidOperationException("The staging filename or save dialog changed.");
        var button = save.FindFirst(TreeScope.Descendants, new AndCondition(
            new PropertyCondition(AutomationElement.AutomationIdProperty, "1"),
            new PropertyCondition(AutomationElement.NameProperty, "Save"),
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Button)));
        if (button == null) throw new InvalidOperationException("Expected the Save button.");
        submitted = true;
        Invoke(button);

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

    private static void Run(string[] args)
    {
        var window = MainWindow(args[1]);
        var dialog = ActiveDialog(window, ExportName);
        var state = Observe(window, dialog);
        if (args[0] == "apply")
        {
            var expected = Json.Deserialize<Dictionary<string, string>>(Console.ReadLine());
            if (state.Count != expected.Count || state.Any(entry =>
                !expected.ContainsKey(entry.Key) || expected[entry.Key] != entry.Value) ||
                !Automation.Compare(dialog, ActiveDialog(window, ExportName)))
                throw new InvalidOperationException("Live Set or Export dialog evidence changed.");
            Dispatch(window, dialog, args[2]);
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
                if (!acquired) throw new InvalidOperationException("Another LiveOps render owns the Export dialog.");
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
