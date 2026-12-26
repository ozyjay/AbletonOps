using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Forms;

internal static partial class RenderDialog
{
    private const uint MouseDown = 0x0002;
    private const uint MouseUp = 0x0004;

    [StructLayout(LayoutKind.Sequential)]
    private struct ScreenPoint
    {
        public int X, Y;
    }

    [DllImport("user32.dll")] private static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] private static extern bool GetCursorPos(out ScreenPoint point);
    [DllImport("user32.dll")] private static extern IntPtr WindowFromPoint(ScreenPoint point);
    [DllImport("user32.dll")] private static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll")] private static extern void mouse_event(uint flags, uint x, uint y, uint data, UIntPtr extra);
    [DllImport("user32.dll")] private static extern bool SetProcessDPIAware();

    private static AutomationElement LiveClipWindow(string title)
    {
        var window = AutomationElement.FromHandle(GetForegroundWindow());
        var name = window.Current.Name;
        if (!window.Current.IsEnabled || (name != title + SuiteSuffix && name != title + "*" + SuiteSuffix))
            throw new InvalidOperationException("Bring the reviewed Live Set window to the foreground.");
        RequireLive12417(window, "Live Clip drops");
        return window;
    }

    private static void RequireLive12417(AutomationElement window, string operation)
    {
        using (var process = Process.GetProcessById(window.Current.ProcessId))
        {
            var executable = process.MainModule.FileVersionInfo;
            if (Path.GetFileName(executable.FileName) != "Ableton Live 12 Suite.exe" || executable.FileVersion != "12.4.17")
                throw new InvalidOperationException(operation + " require Windows Live 12.4.17 Suite.");
        }
    }

    private static AutomationElement ExactElement(AutomationElement root, Condition condition, TreeScope scope)
    {
        var items = root.FindAll(scope, condition);
        if (items.Count != 1)
            throw new InvalidOperationException("The prepared Browser item or Session drop target is missing or ambiguous.");
        return items[0];
    }

    private static ScreenPoint DropPoint(AutomationElement element, IntPtr handle)
    {
        var bounds = element.Current.BoundingRectangle;
        if (element.Current.IsOffscreen || bounds.IsEmpty || bounds.Width < 10 || bounds.Height < 8)
            throw new InvalidOperationException("Show the entire Browser item and target slot in Live.");
        var point = new ScreenPoint { X = (int)(bounds.Left + bounds.Width / 2), Y = (int)(bounds.Top + bounds.Height / 2) };
        var item = AutomationElement.FromPoint(new Point(point.X, point.Y));
        for (int depth = 0; item != null && depth < 12; depth++)
        {
            if (Automation.Compare(element, item) && GetAncestor(WindowFromPoint(point), 2) == handle)
                return point;
            item = TreeWalker.RawViewWalker.GetParent(item);
        }
        throw new InvalidOperationException("Another control or window covers the drop point.");
    }

    private static Dictionary<string, string> ObserveLiveClipDrop(AutomationElement window, Dictionary<string, string> target)
    {
        var browser = Required(window, "ContentBrowser");
        var prefix = target["place"] + " List, ";
        var lists = browser.FindAll(TreeScope.Descendants,
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Tree));
        var list = lists.Cast<AutomationElement>().SingleOrDefault(el =>
            el.Current.Name.StartsWith(prefix, StringComparison.Ordinal));
        if (list == null)
            throw new InvalidOperationException("Open the exact Browser Place with the .alc file visible.");
        var file = ExactElement(list,
            new PropertyCondition(AutomationElement.NameProperty, target["file"]), TreeScope.Children);

        var headers = window.FindAll(TreeScope.Descendants, new AndCondition(
            new PropertyCondition(AutomationElement.NameProperty, target["track"]),
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.DataItem)));
        const string titleSuffix = ".TitleBar";
        var headerIds = headers.Cast<AutomationElement>().Select(el => el.Current.AutomationId)
            .Where(id => id.StartsWith("SessionView.Track[", StringComparison.Ordinal) &&
                         id.EndsWith(titleSuffix, StringComparison.Ordinal)).ToArray();
        if (headerIds.Length != 1)
            throw new InvalidOperationException("Show the exact reviewed Session track in Live.");
        var trackId = headerIds[0].Substring(0, headerIds[0].Length - titleSuffix.Length);
        var slotId = trackId + ".Slot[" + target["scene_offset"] + "]";
        var slot = ExactElement(window, new PropertyCondition(AutomationElement.AutomationIdProperty, slotId),
            TreeScope.Descendants);
        var emptyName = "in track " + target["track"] + ", scene " + target["scene"];
        var slotName = slot.Current.Name;
        if (!(slotName == emptyName || slotName.StartsWith(emptyName + " ", StringComparison.Ordinal)))
            throw new InvalidOperationException("The Live UI does not show the reviewed empty Session slot.");

        var handle = new IntPtr(window.Current.NativeWindowHandle);
        var source = DropPoint(file, handle);
        var destination = DropPoint(slot, handle);
        return new Dictionary<string, string> {
            {"handle", handle.ToString()}, {"title", window.Current.Name},
            {"process", window.Current.ProcessId.ToString(CultureInfo.InvariantCulture)},
            {"source_x", source.X.ToString(CultureInfo.InvariantCulture)}, {"source_y", source.Y.ToString(CultureInfo.InvariantCulture)},
            {"slot_x", destination.X.ToString(CultureInfo.InvariantCulture)}, {"slot_y", destination.Y.ToString(CultureInfo.InvariantCulture)}
        };
    }

    private static bool MouseOrModifiersPressed(bool includeLeft)
    {
        return (includeLeft && GetAsyncKeyState(1) < 0) || GetAsyncKeyState(2) < 0 || GetAsyncKeyState(4) < 0 ||
            GetAsyncKeyState(16) < 0 || GetAsyncKeyState(17) < 0 || GetAsyncKeyState(18) < 0 ||
            GetAsyncKeyState(91) < 0 || GetAsyncKeyState(92) < 0;
    }

    private static void DragLiveClip(Dictionary<string, string> state)
    {
        var handle = new IntPtr(long.Parse(state["handle"], CultureInfo.InvariantCulture));
        var source = new ScreenPoint { X = int.Parse(state["source_x"]), Y = int.Parse(state["source_y"]) };
        var target = new ScreenPoint { X = int.Parse(state["slot_x"]), Y = int.Parse(state["slot_y"]) };
        RequireDragPoint(handle, source, true);
        submitted = true;
        mouse_event(MouseDown, 0, 0, 0, UIntPtr.Zero);
        try
        {
            Thread.Sleep(70);
            RequireDragPoint(handle, target, false);
            Thread.Sleep(180);
            ScreenPoint pointer;
            if (GetForegroundWindow() != handle || GetAncestor(WindowFromPoint(target), 2) != handle ||
                !GetCursorPos(out pointer) || GetAsyncKeyState(1) >= 0 ||
                pointer.X != target.X || pointer.Y != target.Y || MouseOrModifiersPressed(false))
                throw new InvalidOperationException("The pointer or Live focus changed during the drop.");
        }
        catch
        {
            SendKeys.SendWait("{ESC}");
            throw;
        }
        finally
        {
            mouse_event(MouseUp, 0, 0, 0, UIntPtr.Zero);
        }
    }

    private static void RequireDragPoint(IntPtr handle, ScreenPoint point, bool includeLeft)
    {
        if (GetForegroundWindow() != handle || GetAncestor(WindowFromPoint(point), 2) != handle ||
            MouseOrModifiersPressed(includeLeft) || !SetCursorPos(point.X, point.Y))
            throw new InvalidOperationException("The foreground, pointer or modifier keys changed.");
    }

    private sealed class LiveClipRequest
    {
        public Dictionary<string, string> target { get; set; }
        public Dictionary<string, string> window { get; set; }
    }

    private static void RunLiveClip(string title, bool apply)
    {
        SetProcessDPIAware();
        var expected = Json.Deserialize<LiveClipRequest>(Console.ReadLine());
        var window = LiveClipWindow(title);
        var state = ObserveLiveClipDrop(window, expected.target);
        if (apply)
        {
            if (!SameEvidence(state, expected.window))
                throw new InvalidOperationException("The reviewed Browser item, Set window or slot moved.");
            DragLiveClip(state);
        }
        Console.WriteLine(Json.Serialize(state));
    }
}
