// "Job Search Kit.exe": starts the dashboard with no console window.
// Everything else (opening the browser, reusing a running copy, logging, error messages) lives in
// `python -m app`, where the tests reach it. This only finds the Python that Install.bat set up.
// Built by scripts/build_installer.py with the C# compiler that ships with Windows.
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

static class JobSearchKit
{
    [STAThread]
    static int Main()
    {
        string kit = AppDomain.CurrentDomain.BaseDirectory;
        string pythonw = FindPythonw(kit);
        if (pythonw == null)
        {
            MessageBox.Show(
                "The Job Search Kit isn't fully installed yet: Python is missing.\n\n" +
                "Open 'Finish installing Job Search Kit' from the Start menu, then try again.",
                "Job Search Kit", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
        var start = new ProcessStartInfo(pythonw, "-m app") { WorkingDirectory = kit, UseShellExecute = false };
        Process.Start(start);
        return 0;
    }

    static string FindPythonw(string kit)
    {
        // A developer's checkout has its own environment.
        string venv = Path.Combine(kit, @".venv\Scripts\pythonw.exe");
        if (File.Exists(venv)) return venv;

        // The Python that install.ps1 put the app's packages into.
        string recorded = Path.Combine(kit, @"runs\python-path.txt");
        if (File.Exists(recorded))
        {
            string python = File.ReadAllText(recorded).Trim();
            string folder = Path.GetDirectoryName(python);
            if (folder != null && File.Exists(Path.Combine(folder, "pythonw.exe"))) return Path.Combine(folder, "pythonw.exe");
        }

        // Where install.ps1's per-user Python 3.12 lands.
        string local = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\Python\Python312\pythonw.exe");
        if (File.Exists(local)) return local;

        // Anything else on PATH, but not the Microsoft Store stub, which only opens the Store.
        foreach (string dir in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'))
        {
            string entry = dir.Trim().Trim('"');
            if (entry.Length == 0 || entry.IndexOf("WindowsApps", StringComparison.OrdinalIgnoreCase) >= 0) continue;
            if (entry.IndexOfAny(Path.GetInvalidPathChars()) >= 0) continue;  // a broken PATH entry can't hold Python
            string candidate = Path.Combine(entry, "pythonw.exe");
            if (File.Exists(candidate)) return candidate;
        }
        return null;
    }
}
