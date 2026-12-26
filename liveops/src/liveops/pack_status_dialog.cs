using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Automation;

internal static partial class RenderDialog
{
    private static readonly Regex PackGroup =
        new Regex(@"^(?:(\d+) )?(Updates?|Available Packs?)$", RegexOptions.CultureInvariant);

    private static void ReadPackStatus()
    {
        var handle = GetForegroundWindow();
        var window = AutomationElement.FromHandle(handle);
        if (!window.Current.IsEnabled || !window.Current.Name.EndsWith(SuiteSuffix, StringComparison.Ordinal))
            throw new InvalidOperationException("Bring the Live Suite Set window to the foreground.");
        RequireLive12417(window, "Pack status reads");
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
        if (GetForegroundWindow() != handle || packs.Current.Name != listName)
            throw new InvalidOperationException("The foreground window or Packs list changed during the read.");
        Console.WriteLine(Json.Serialize(evidence));
    }
}
