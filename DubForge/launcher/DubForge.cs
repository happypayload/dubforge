// DubForge.exe: starts the DubForge app (dubforge_app.py) with Dub Together's
// bundled Python, without a console window. Build: launcher\build.cmd
using System;
using System.Diagnostics;
using System.IO;
using System.Text.RegularExpressions;
using System.Windows.Forms;

static class DubForgeLauncher
{
    static string FindGame(string here)
    {
        var cands = new System.Collections.Generic.List<string>();
        cands.Add(Environment.GetEnvironmentVariable("DUBTOGETHER_DIR"));
        cands.Add(Path.GetDirectoryName(here));
        var roots = new System.Collections.Generic.List<string>();
        // Steam may live on any drive; it records where in the registry
        foreach (var k in new[] { @"HKEY_CURRENT_USER\Software\Valve\Steam|SteamPath",
                                  @"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Valve\Steam|InstallPath",
                                  @"HKEY_LOCAL_MACHINE\SOFTWARE\Valve\Steam|InstallPath" })
        {
            var parts = k.Split('|');
            var v = Microsoft.Win32.Registry.GetValue(parts[0], parts[1], null) as string;
            if (!string.IsNullOrEmpty(v)) roots.Add(v.Replace('/', '\\'));
        }
        roots.Add(@"C:\Program Files (x86)\Steam");
        roots.Add(@"C:\Program Files\Steam");
        foreach (var root in roots)
        {
            cands.Add(Path.Combine(root, @"steamapps\common\Dub Together"));
            var vdf = Path.Combine(root, @"steamapps\libraryfolders.vdf");
            if (!File.Exists(vdf)) continue;
            foreach (Match m in Regex.Matches(File.ReadAllText(vdf), "\"path\"\\s+\"([^\"]+)\""))
                cands.Add(Path.Combine(m.Groups[1].Value.Replace(@"\\", @"\"), @"steamapps\common\Dub Together"));
        }
        foreach (var c in cands)
            if (!string.IsNullOrEmpty(c) && File.Exists(Path.Combine(c, @"bin\python\pythonw.exe")))
                return c;
        return null;
    }

    [STAThread]
    static int Main()
    {
        string here = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        string app = Path.Combine(here, "dubforge_app.py");
        if (!File.Exists(app))
        {
            MessageBox.Show("dubforge_app.py is missing next to DubForge.exe.", "DubForge", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        string game = FindGame(here);
        if (game == null)
        {
            MessageBox.Show("Dub Together was not found.\n\nInstall it through Steam, or set the environment variable DUBTOGETHER_DIR to the game folder.",
                            "DubForge", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
        var psi = new ProcessStartInfo(Path.Combine(game, @"bin\python\pythonw.exe"),
                                       "-X utf8 \"" + app + "\" --game \"" + game + "\"");
        psi.UseShellExecute = false;
        psi.CreateNoWindow = true;
        psi.WorkingDirectory = here;
        Process.Start(psi);
        return 0;
    }
}
