// Tiny launcher stub: runs the bundled Python with coach_launcher.py.
// Layout: <install>/AI Presentation Coach.exe, <install>/python/python.exe,
// <install>/launcher/coach_launcher.py. Falls back to "python" on PATH (dev).
// Built as a windowed exe (no console). The app shows its own desktop window;
// if the launcher fails, its error text is shown in a message box.
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Windows.Forms;

static class Program
{
    const string Title = "AI Presentation Coach";
    const int MaxErrorChars = 1500;

    [STAThread]
    static int Main(string[] args)
    {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string py = Path.Combine(root, "python", "python.exe");
        if (!File.Exists(py)) py = "python";
        string script = Path.Combine(root, "launcher", "coach_launcher.py");
        if (!File.Exists(script)) script = Path.Combine(root, "coach_launcher.py");

        var sb = new StringBuilder();
        sb.Append(Quote(script)).Append(" --root ").Append(Quote(root.TrimEnd('\\')));
        foreach (string a in args) sb.Append(' ').Append(Quote(a));

        var psi = new ProcessStartInfo(py, sb.ToString())
        {
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardError = true,
        };
        var err = new StringBuilder();
        try
        {
            using (Process p = Process.Start(psi))
            {
                p.ErrorDataReceived += (s, e) => { if (e.Data != null) lock (err) err.AppendLine(e.Data); };
                p.BeginErrorReadLine();
                p.WaitForExit();
                if (p.ExitCode != 0) ShowError(err.ToString(), p.ExitCode);
                return p.ExitCode;
            }
        }
        catch (Exception ex)
        {
            ShowError("Could not start the launcher: " + ex.Message, 1);
            return 1;
        }
    }

    static void ShowError(string text, int code)
    {
        text = text.Trim();
        if (text.Length == 0) text = "The app stopped with exit code " + code + ".";
        if (text.Length > MaxErrorChars) text = "..." + text.Substring(text.Length - MaxErrorChars);
        MessageBox.Show(text, Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
    }

    static string Quote(string s)
    {
        return "\"" + s.Replace("\"", "\\\"") + "\"";
    }
}
