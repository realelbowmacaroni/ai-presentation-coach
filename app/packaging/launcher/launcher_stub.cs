// Tiny launcher stub: runs the bundled Python with coach_launcher.py.
// Layout: <install>/AI Presentation Coach.exe, <install>/python/python.exe,
// <install>/launcher/coach_launcher.py. Falls back to "python" on PATH (dev).
using System;
using System.Diagnostics;
using System.IO;
using System.Text;

static class Program
{
    static int Main(string[] args)
    {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string py = Path.Combine(root, "python", "python.exe");
        if (!File.Exists(py)) py = "python";
        string script = Path.Combine(root, "launcher", "coach_launcher.py");
        if (!File.Exists(script)) script = Path.Combine(root, "coach_launcher.py");

        var sb = new StringBuilder();
        sb.Append(Quote(script)).Append(" --root ").Append(Quote(root.TrimEnd('\\'))).Append(" --pause-on-error");
        foreach (string a in args) sb.Append(' ').Append(Quote(a));

        var psi = new ProcessStartInfo(py, sb.ToString()) { UseShellExecute = false };
        try
        {
            using (Process p = Process.Start(psi))
            {
                p.WaitForExit();
                return p.ExitCode;
            }
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine("Could not start the launcher: " + ex.Message);
            Console.Error.WriteLine("Press Enter to close...");
            Console.ReadLine();
            return 1;
        }
    }

    static string Quote(string s)
    {
        return "\"" + s.Replace("\"", "\\\"") + "\"";
    }
}
