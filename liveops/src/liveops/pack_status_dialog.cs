using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Windows.Automation;
using System.Windows.Forms;

internal static partial class RenderDialog
{
    private static readonly Regex PackGroup =
        new Regex(@"^(?:(\d+) )?(Updates?|Available Packs?)$", RegexOptions.CultureInvariant);
    private const string PackDownloadLabel = ", press Enter to start downloading";

    [DllImport("user32.dll")] private static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr window, out int processId);

    private static AutomationElement ForegroundPacks(out IntPtr handle)
    {
        handle = GetForegroundWindow();
        var window = AutomationElement.FromHandle(handle);
        if (!window.Current.IsEnabled || !window.Current.Name.EndsWith(SuiteSuffix, StringComparison.Ordinal))
            throw new InvalidOperationException("Bring the Live Suite Set window to the foreground.");
        RequireLive12417(window, "Pack status reads");
        return PacksInWindow(window);
    }

    private static AutomationElement PacksInWindow(AutomationElement window)
    {
        var browser = Required(window, "ContentBrowser");
        var lists = browser.FindAll(TreeScope.Descendants,
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Tree));
        var packs = lists.Cast<AutomationElement>().SingleOrDefault(list =>
            list.Current.Name.StartsWith("Packs List, ", StringComparison.Ordinal) && !list.Current.IsOffscreen);
        if (packs == null)
            throw new InvalidOperationException("Show the Browser and select Packs before reading its status.");
        var search = Required(browser, "ContentBrowser.KeywordEditorSplitter.BrowserToolbar.SearchField");
        if (!String.IsNullOrWhiteSpace(Value(search)))
            throw new InvalidOperationException("Clear the Browser search before reading Pack status.");
        return packs;
    }

    private static AutomationElement PackStatusWindow()
    {
        var processes = Process.GetProcessesByName("Ableton Live 12 Suite");
        try
        {
            var ids = new HashSet<int>(processes.Select(process => process.Id));
            var handles = new List<IntPtr>();
            if (!EnumWindows((handle, unused) =>
            {
                int id;
                if (IsWindowVisible(handle) && !IsIconic(handle) && GetAncestor(handle, RootOwner) == handle &&
                    GetWindowThreadProcessId(handle, out id) != 0 && ids.Contains(id))
                    handles.Add(handle);
                return true;
            }, IntPtr.Zero))
                throw new InvalidOperationException("Could not enumerate Live windows on the Windows desktop.");

            var windows = handles.Select(AutomationElement.FromHandle).Where(window => window.Current.IsEnabled &&
                window.Current.Name.EndsWith(SuiteSuffix, StringComparison.Ordinal)).ToArray();
            if (windows.Length == 0)
                throw new InvalidOperationException("Open or unminimize the Live Suite Set window.");
            var foreground = GetForegroundWindow();
            var chosen = windows.SingleOrDefault(window => new IntPtr(window.Current.NativeWindowHandle) == foreground)
                ?? (windows.Length == 1 ? windows[0] : null);
            if (chosen == null)
                throw new InvalidOperationException("More than one Live Suite Set window is open. Bring the intended one to the foreground.");
            RequireLive12417(chosen, "Pack status reads");
            return chosen;
        }
        finally
        {
            foreach (var process in processes) process.Dispose();
        }
    }

    private static void ReadPackStatus()
    {
        var window = PackStatusWindow();
        var packs = PacksInWindow(window);
        var evidence = ReadPackGroups(packs);
        if (!window.Current.IsEnabled || !Automation.Compare(packs, PacksInWindow(window)))
            throw new InvalidOperationException("The Live window or Packs list changed during the read.");
        Console.WriteLine(Json.Serialize(evidence));
    }

    private static Dictionary<string, object> ReadPackGroups(AutomationElement packs)
    {
        string listName = packs.Current.Name;
        var evidence = new Dictionary<string, object>();
        foreach (AutomationElement row in packs.FindAll(TreeScope.Children,
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.TreeItem)))
        {
            var match = PackGroup.Match(row.Current.Name);
            if (!match.Success || row.Current.IsOffscreen) continue;
            string key = match.Groups[2].Value.StartsWith("Update", StringComparison.Ordinal) ? "updates" : "downloads";
            var entries = row.FindAll(TreeScope.Children,
                new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.DataItem));
            int count;
            evidence.Add(key, new {
                count = Int32.TryParse(match.Groups[1].Value, out count) ? (int?)count : null,
                labels = entries.Cast<AutomationElement>().Where(entry => !entry.Current.IsOffscreen)
                    .Select(entry => entry.Current.Name).ToArray()
            });
        }
        if (packs.Current.Name != listName)
            throw new InvalidOperationException("The Packs list changed during the read.");
        return evidence;
    }

    private static AutomationElement FindPackOffer(AutomationElement packs, string pack)
    {
        var groups = packs.FindAll(TreeScope.Children,
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.TreeItem));
        var group = groups.Cast<AutomationElement>().SingleOrDefault(row =>
            !row.Current.IsOffscreen && Regex.IsMatch(row.Current.Name, @"^\d+ Updates?$"));
        if (group == null)
            throw new InvalidOperationException("Show the Updates group in Live's Packs Browser.");
        var rows = group.FindAll(TreeScope.Children,
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.DataItem));
        int expected = Int32.Parse(group.Current.Name.Split(' ')[0]);
        if (rows.Count != expected)
            throw new InvalidOperationException("Expand Updates and expose its entries before reviewing a download.");
        var offer = rows.Cast<AutomationElement>().SingleOrDefault(row => row.Current.Name == pack + PackDownloadLabel);
        if (offer == null || offer.Current.IsOffscreen || !offer.Current.IsEnabled)
            throw new InvalidOperationException("The exact Pack update is not visible and ready to download.");
        return offer;
    }

    private static Dictionary<string, string> PackWindowEvidence(IntPtr handle)
    {
        var window = AutomationElement.FromHandle(handle);
        using (var process = Process.GetProcessById(window.Current.ProcessId))
        {
            return new Dictionary<string, string> {
                {"window", handle.ToInt64().ToString()},
                {"process", process.Id.ToString()},
                {"started", process.StartTime.ToUniversalTime().Ticks.ToString()}
            };
        }
    }

    private static Dictionary<string, string> PackOfferEvidence(IntPtr handle, AutomationElement offer)
    {
        object selection;
        if (!offer.Current.IsKeyboardFocusable || !offer.TryGetCurrentPattern(SelectionItemPattern.Pattern, out selection))
            throw new InvalidOperationException("The Pack update row does not expose selection and keyboard focus.");
        var evidence = PackWindowEvidence(handle);
        evidence.Add("row", String.Join(".", offer.GetRuntimeId()));
        evidence.Add("label", offer.Current.Name);
        return evidence;
    }

    private static void PreviewPackDownload(string pack)
    {
        IntPtr handle;
        var packs = ForegroundPacks(out handle);
        var evidence = PackOfferEvidence(handle, FindPackOffer(packs, pack));
        if (GetForegroundWindow() != handle)
            throw new InvalidOperationException("The foreground Live window changed during the preview.");
        Console.WriteLine(Json.Serialize(evidence));
    }

    private static bool PackOfferHasFocus(AutomationElement offer)
    {
        var focused = AutomationElement.FocusedElement;
        for (int depth = 0; focused != null && depth < 3; depth++)
        {
            if (Automation.Compare(offer, focused)) return true;
            focused = TreeWalker.RawViewWalker.GetParent(focused);
        }
        return false;
    }

    private static void FocusReviewedPackOffer(IntPtr handle, AutomationElement packs, string pack,
                                                Dictionary<string, string> expected)
    {
        var offer = FindPackOffer(packs, pack);
        if (GetForegroundWindow() != handle || !SameEvidence(PackOfferEvidence(handle, offer), expected))
            throw new InvalidOperationException("The reviewed Pack update row or Live window changed.");
        var selected = (SelectionItemPattern)offer.GetCurrentPattern(SelectionItemPattern.Pattern);
        selected.Select();
        offer.SetFocus();
        offer = FindPackOffer(packs, pack);
        if (GetForegroundWindow() != handle || !SameEvidence(PackOfferEvidence(handle, offer), expected) ||
            !((SelectionItemPattern)offer.GetCurrentPattern(SelectionItemPattern.Pattern)).Current.IsSelected ||
            !PackOfferHasFocus(offer))
            throw new InvalidOperationException("Could not confirm keyboard focus on the reviewed Pack update.");
    }

    private static void DispatchPackDownload(string pack)
    {
        var expected = Json.Deserialize<Dictionary<string, string>>(Console.ReadLine());
        IntPtr handle;
        var packs = ForegroundPacks(out handle);
        FocusReviewedPackOffer(handle, packs, pack, expected);
        submitted = true;
        SendKeys.SendWait("{ENTER}");
        Console.WriteLine(Json.Serialize(new { status = "submitted" }));
    }

    private static void ObservePackDownload()
    {
        IntPtr handle;
        var packs = ForegroundPacks(out handle);
        var session = PackWindowEvidence(handle);
        var groups = ReadPackGroups(packs);
        if (GetForegroundWindow() != handle)
            throw new InvalidOperationException("The foreground Live window changed during the read.");
        Console.WriteLine(Json.Serialize(new { session, groups }));
    }
}
