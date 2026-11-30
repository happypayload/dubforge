// DubForge Setup.exe: one file to send to a friend. Carries DubForge as an
// embedded zip, installs it per user (no admin rights), adds shortcuts and an
// entry under Settings > Apps. Build: installer\build_setup.cmd
//
//   DubForge Setup.exe                  install (window; "Change…" picks the folder)
//   ... /quiet [/dir:<folder>] [/noshortcuts] [/from:<old folder>  (moved: clean up the old one)]
//   ... /uninstall [/quiet] [/dir:<folder>]
//
// Uninstalling removes only the files Setup put there. Projects and add-ons
// (%LOCALAPPDATA%\DubForge) and packs in the game folder are left alone.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Win32;

static class Setup
{
    const string Version = "1.0.0";
    const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\DubForge";
    const string Manifest = "installed.txt";
    const string UninstallerName = "Uninstall DubForge.exe";

    // English, Русский, Deutsch, Español, Français, Italiano, Português (Brasil)
    static readonly string[] LangCodes = { "en", "ru", "de", "es", "fr", "it", "pt" };
    static readonly Dictionary<string, string[]> Tx = new Dictionary<string, string[]>
    {
        { "title", new[] { "DubForge Setup", "Установка DubForge", "DubForge-Setup", "Instalación de DubForge", "Installation de DubForge", "Installazione di DubForge", "Instalação do DubForge" } },
        { "sub", new[] { "Make Dub Together packs from any video.", "Паки для Dub Together из любого видео.", "Dub-Together-Packs aus jedem Video.", "Packs de Dub Together desde cualquier vídeo.", "Des packs Dub Together à partir de n'importe quelle vidéo.", "Pack di Dub Together da qualsiasi video.", "Packs do Dub Together a partir de qualquer vídeo." } },
        { "found", new[] { "Dub Together found", "Dub Together найден", "Dub Together gefunden", "Dub Together encontrado", "Dub Together trouvé", "Dub Together trovato", "Dub Together encontrado" } },
        { "notfound", new[] { "Dub Together not found. Install it through Steam to use DubForge.", "Dub Together не найден. Установите его через Steam, чтобы пользоваться DubForge.", "Dub Together nicht gefunden. Installiere es über Steam, um DubForge zu nutzen.", "No se encontró Dub Together. Instálalo desde Steam para usar DubForge.", "Dub Together introuvable. Installez-le via Steam pour utiliser DubForge.", "Dub Together non trovato. Installalo tramite Steam per usare DubForge.", "Dub Together não encontrado. Instale-o pela Steam para usar o DubForge." } },
        { "installsto", new[] { "Installs to {0}", "Папка установки: {0}", "Wird installiert nach {0}", "Se instala en {0}", "Installation dans {0}", "Installa in {0}", "Instala em {0}" } },
        { "change", new[] { "Change…", "Изменить…", "Ändern…", "Cambiar…", "Modifier…", "Cambia…", "Alterar…" } },
        { "pick", new[] { "Choose where to install DubForge. A DubForge folder is created inside the folder you pick.", "Выберите, куда установить DubForge. Внутри выбранной папки будет создана папка DubForge.", "Wähle, wohin DubForge installiert wird. Im gewählten Ordner wird ein Ordner DubForge angelegt.", "Elige dónde instalar DubForge. Se creará una carpeta DubForge dentro de la que elijas.", "Choisissez où installer DubForge. Un dossier DubForge est créé dans le dossier choisi.", "Scegli dove installare DubForge. Nella cartella scelta verrà creata una cartella DubForge.", "Escolha onde instalar o DubForge. Uma pasta DubForge será criada dentro da pasta escolhida." } },
        { "desktop", new[] { "Desktop shortcut", "Ярлык на рабочем столе", "Desktop-Verknüpfung", "Acceso directo en el escritorio", "Raccourci sur le bureau", "Collegamento sul desktop", "Atalho na área de trabalho" } },
        { "install", new[] { "Install", "Установить", "Installieren", "Instalar", "Installer", "Installa", "Instalar" } },
        { "installing", new[] { "Installing…", "Установка…", "Wird installiert…", "Instalando…", "Installation…", "Installazione…", "Instalando…" } },
        { "cancel", new[] { "Cancel", "Отмена", "Abbrechen", "Cancelar", "Annuler", "Annulla", "Cancelar" } },
        { "installed", new[] { "Installed.", "Установлено.", "Installiert.", "Instalado.", "Installé.", "Installato.", "Instalado." } },
        { "open", new[] { "Open DubForge", "Открыть DubForge", "DubForge öffnen", "Abrir DubForge", "Ouvrir DubForge", "Apri DubForge", "Abrir DubForge" } },
        { "close", new[] { "Close", "Закрыть", "Schließen", "Cerrar", "Fermer", "Chiudi", "Fechar" } },
        { "inuse", new[] { "Could not write all files. Close DubForge if it is open, then try again.", "Не удалось записать все файлы. Закройте DubForge, если он открыт, и попробуйте снова.", "Nicht alle Dateien konnten geschrieben werden. Schließe DubForge, falls es offen ist, und versuche es erneut.", "No se pudieron escribir todos los archivos. Cierra DubForge si está abierto e inténtalo de nuevo.", "Impossible d'écrire tous les fichiers. Fermez DubForge s'il est ouvert, puis réessayez.", "Impossibile scrivere tutti i file. Chiudi DubForge se è aperto e riprova.", "Não foi possível gravar todos os arquivos. Feche o DubForge se estiver aberto e tente de novo." } },
        { "noaccess", new[] { "Windows doesn't allow installing there without administrator rights. Pick a folder on another drive or in your user folder.", "Windows не разрешает установку туда без прав администратора. Выберите папку на другом диске или в папке пользователя.", "Windows erlaubt dort keine Installation ohne Administratorrechte. Wähle einen Ordner auf einem anderen Laufwerk oder in deinem Benutzerordner.", "Windows no permite instalar ahí sin derechos de administrador. Elige una carpeta en otra unidad o en tu carpeta de usuario.", "Windows n'autorise pas l'installation à cet endroit sans droits d'administrateur. Choisissez un dossier sur un autre lecteur ou dans votre dossier utilisateur.", "Windows non consente l'installazione lì senza diritti di amministratore. Scegli una cartella su un'altra unità o nella tua cartella utente.", "O Windows não permite instalar ali sem direitos de administrador. Escolha uma pasta em outra unidade ou na sua pasta de usuário." } },
        { "notinstalled", new[] { "DubForge is not installed here.", "DubForge здесь не установлен.", "DubForge ist hier nicht installiert.", "DubForge no está instalado aquí.", "DubForge n'est pas installé ici.", "DubForge non è installato qui.", "O DubForge não está instalado aqui." } },
        { "askremove", new[] { "Remove DubForge from this PC?", "Удалить DubForge с этого компьютера?", "DubForge von diesem PC entfernen?", "¿Quitar DubForge de este PC?", "Supprimer DubForge de ce PC ?", "Rimuovere DubForge da questo PC?", "Remover o DubForge deste PC?" } },
        { "removed", new[] { "DubForge was removed.", "DubForge удалён.", "DubForge wurde entfernt.", "DubForge se ha quitado.", "DubForge a été supprimé.", "DubForge è stato rimosso.", "O DubForge foi removido." } },
    };

    static string L(string key)
    {
        string lang = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName;
        int i = Array.IndexOf(LangCodes, lang);
        return Tx[key][i < 0 ? 0 : i];
    }

    // where DubForge is installed already (an update goes to the same place), if anywhere
    static string InstalledDir()
    {
        try
        {
            using (var k = Registry.CurrentUser.OpenSubKey(UninstallKey))
            {
                var d = k == null ? null : k.GetValue("InstallLocation") as string;
                if (!string.IsNullOrEmpty(d) && File.Exists(Path.Combine(d, Manifest))) return d;
            }
        }
        catch (Exception) { }
        return null;
    }

    static string DefaultDir()
    {
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\DubForge");
    }

    static string FindGame()
    {
        var roots = new List<string>();
        foreach (var k in new[] { @"HKEY_CURRENT_USER\Software\Valve\Steam|SteamPath",
                                  @"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node\Valve\Steam|InstallPath",
                                  @"HKEY_LOCAL_MACHINE\SOFTWARE\Valve\Steam|InstallPath" })
        {
            var parts = k.Split('|');
            var v = Registry.GetValue(parts[0], parts[1], null) as string;
            if (!string.IsNullOrEmpty(v)) roots.Add(v.Replace('/', '\\'));
        }
        roots.Add(@"C:\Program Files (x86)\Steam");
        roots.Add(@"C:\Program Files\Steam");
        var cands = new List<string>();
        cands.Add(Environment.GetEnvironmentVariable("DUBTOGETHER_DIR"));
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

    // ------------------------------------------------------------ install

    static void Install(string dir, bool integrate)
    {
        dir = Path.GetFullPath(dir).TrimEnd('\\');
        Directory.CreateDirectory(dir);
        var files = new List<string>();
        using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
        using (var zip = new ZipArchive(s, ZipArchiveMode.Read))
        {
            foreach (var e in zip.Entries)
            {
                if (string.IsNullOrEmpty(e.Name)) continue;
                string target = Path.GetFullPath(Path.Combine(dir, e.FullName));
                if (!target.StartsWith(dir + "\\", StringComparison.OrdinalIgnoreCase)) continue;
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                e.ExtractToFile(target, true);
                files.Add(target.Substring(dir.Length + 1));
            }
        }
        // files of an older version that this one no longer has
        string man = Path.Combine(dir, Manifest);
        if (File.Exists(man))
            foreach (var old in File.ReadAllLines(man))
                if (old.Length > 0 && !files.Contains(old) && old != UninstallerName)
                    TryDelete(Path.Combine(dir, old));
        string me = Assembly.GetExecutingAssembly().Location;
        string un = Path.Combine(dir, UninstallerName);
        if (!string.Equals(Path.GetFullPath(me), un, StringComparison.OrdinalIgnoreCase))
            File.Copy(me, un, true);
        files.Add(UninstallerName);
        File.WriteAllLines(man, files);

        if (!integrate) return;
        string exe = Path.Combine(dir, "DubForge.exe");
        MakeShortcut(StartMenuLink(), exe, dir);
        using (var k = Registry.CurrentUser.CreateSubKey(UninstallKey))
        {
            k.SetValue("DisplayName", "DubForge");
            k.SetValue("DisplayVersion", Version);
            k.SetValue("Publisher", "DubForge");
            k.SetValue("DisplayIcon", exe);
            k.SetValue("InstallLocation", dir);
            k.SetValue("UninstallString", "\"" + un + "\" /uninstall");
            k.SetValue("QuietUninstallString", "\"" + un + "\" /uninstall /quiet");
            k.SetValue("NoModify", 1, RegistryValueKind.DWord);
            k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            k.SetValue("EstimatedSize", 1024, RegistryValueKind.DWord);
        }
    }

    // after moving DubForge to another folder: remove its own files from the old one
    // (only what the manifest lists; anything else there stays)
    static void RemoveOldInstall(string oldDir, string newDir)
    {
        if (string.IsNullOrEmpty(oldDir)) return;
        oldDir = Path.GetFullPath(oldDir).TrimEnd('\\');
        if (string.Equals(oldDir, Path.GetFullPath(newDir).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase)) return;
        string man = Path.Combine(oldDir, Manifest);
        if (!File.Exists(man)) return;
        string me = Path.GetFullPath(Assembly.GetExecutingAssembly().Location);
        foreach (var rel in File.ReadAllLines(man))
        {
            if (rel.Length == 0) continue;
            string f = Path.GetFullPath(Path.Combine(oldDir, rel));
            if (f.StartsWith(oldDir + "\\", StringComparison.OrdinalIgnoreCase) && !string.Equals(f, me, StringComparison.OrdinalIgnoreCase))
                TryDelete(f);
        }
        TryDelete(man);
        RemoveEmptyDirs(oldDir);
    }

    static string StartMenuLink()
    {
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "DubForge.lnk");
    }

    static string DesktopLink()
    {
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "DubForge.lnk");
    }

    static void MakeShortcut(string link, string target, string workdir)
    {
        Type t = Type.GetTypeFromProgID("WScript.Shell");
        object sh = Activator.CreateInstance(t);
        object lnk = t.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, sh, new object[] { link });
        Type lt = lnk.GetType();
        lt.InvokeMember("TargetPath", BindingFlags.SetProperty, null, lnk, new object[] { target });
        lt.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, lnk, new object[] { workdir });
        lt.InvokeMember("IconLocation", BindingFlags.SetProperty, null, lnk, new object[] { target + ",0" });
        lt.InvokeMember("Description", BindingFlags.SetProperty, null, lnk, new object[] { "Make Dub Together packs from any video" });
        lt.InvokeMember("Save", BindingFlags.InvokeMethod, null, lnk, null);
    }

    // ------------------------------------------------------------ uninstall

    static int Uninstall(string dir, bool quiet)
    {
        if (dir == null)
        {
            using (var k = Registry.CurrentUser.OpenSubKey(UninstallKey))
                dir = k == null ? null : k.GetValue("InstallLocation") as string;
            if (dir == null) dir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
        }
        dir = Path.GetFullPath(dir).TrimEnd('\\');
        string man = Path.Combine(dir, Manifest);
        if (!File.Exists(man))
        {
            if (!quiet) MessageBox.Show(L("notinstalled"), "DubForge", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return 1;
        }
        if (!quiet && MessageBox.Show(L("askremove"), "DubForge",
                MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
            return 1;
        string me = Path.GetFullPath(Assembly.GetExecutingAssembly().Location);
        bool selfInside = false;
        foreach (var rel in File.ReadAllLines(man))
        {
            if (rel.Length == 0) continue;
            string f = Path.GetFullPath(Path.Combine(dir, rel));
            if (!f.StartsWith(dir + "\\", StringComparison.OrdinalIgnoreCase)) continue;
            if (string.Equals(f, me, StringComparison.OrdinalIgnoreCase)) { selfInside = true; continue; }
            TryDelete(f);
        }
        TryDelete(man);
        foreach (var link in new[] { StartMenuLink(), DesktopLink() })
            if (File.Exists(link) && LinkPointsInto(link, dir)) TryDelete(link);
        try { Registry.CurrentUser.DeleteSubKeyTree(UninstallKey); } catch (Exception) { }
        RemoveEmptyDirs(dir);
        if (selfInside)
        {
            // a running exe can't delete itself: let cmd do it a moment later
            var psi = new ProcessStartInfo("cmd.exe", "/c ping 127.0.0.1 -n 3 > nul & del /f /q \"" + me + "\" & rmdir \"" + dir + "\"");
            psi.CreateNoWindow = true;
            psi.WindowStyle = ProcessWindowStyle.Hidden;
            psi.UseShellExecute = false;
            Process.Start(psi);
        }
        if (!quiet) MessageBox.Show(L("removed"), "DubForge", MessageBoxButtons.OK, MessageBoxIcon.Information);
        return 0;
    }

    static bool LinkPointsInto(string link, string dir)
    {
        try
        {
            Type t = Type.GetTypeFromProgID("WScript.Shell");
            object sh = Activator.CreateInstance(t);
            object lnk = t.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, sh, new object[] { link });
            string target = lnk.GetType().InvokeMember("TargetPath", BindingFlags.GetProperty, null, lnk, null) as string;
            return target != null && target.StartsWith(dir + "\\", StringComparison.OrdinalIgnoreCase);
        }
        catch (Exception) { return false; }
    }

    static void TryDelete(string f)
    {
        try { if (File.Exists(f)) File.Delete(f); } catch (Exception) { }
    }

    static void RemoveEmptyDirs(string dir)
    {
        if (!Directory.Exists(dir)) return;
        foreach (var d in Directory.GetDirectories(dir)) RemoveEmptyDirs(d);
        try { if (Directory.GetFileSystemEntries(dir).Length == 0) Directory.Delete(dir); } catch (Exception) { }
    }

    // ------------------------------------------------------------ window

    static Form Window(string dir)
    {
        var f = new Form();
        f.Text = L("title");
        f.FormBorderStyle = FormBorderStyle.FixedDialog;
        f.MaximizeBox = false;
        f.MinimizeBox = false;
        f.StartPosition = FormStartPosition.CenterScreen;
        f.ClientSize = new Size(480, 250);
        f.Font = new Font("Segoe UI", 9.5f);
        f.BackColor = Color.FromArgb(22, 23, 30);
        f.ForeColor = Color.FromArgb(232, 233, 240);
        try { f.Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location); } catch (Exception) { }

        var title = new Label();
        title.Text = "DubForge " + Version;
        title.Font = new Font("Segoe UI Semibold", 16f);
        title.AutoSize = true;
        title.Location = new Point(24, 20);
        f.Controls.Add(title);

        var sub = new Label();
        sub.Text = L("sub");
        sub.ForeColor = Color.FromArgb(160, 164, 180);
        sub.AutoSize = true;
        sub.Location = new Point(26, 58);
        f.Controls.Add(sub);

        string game = FindGame();
        var gameLbl = new Label();
        gameLbl.Text = game != null ? L("found") : L("notfound");
        gameLbl.ForeColor = game != null ? Color.FromArgb(120, 210, 140) : Color.FromArgb(255, 150, 110);
        gameLbl.AutoSize = false;
        gameLbl.Size = new Size(430, 22);
        gameLbl.Location = new Point(26, 96);
        f.Controls.Add(gameLbl);

        var where = new Label();
        where.Text = string.Format(L("installsto"), dir);
        where.ForeColor = Color.FromArgb(160, 164, 180);
        where.AutoSize = false;
        where.AutoEllipsis = true;
        where.Size = new Size(320, 22);
        where.Location = new Point(26, 126);
        f.Controls.Add(where);
        var tip = new ToolTip();
        tip.SetToolTip(where, dir);

        var change = new Button();
        change.Text = L("change");
        change.Size = new Size(104, 30);
        change.Location = new Point(352, 120);
        change.FlatStyle = FlatStyle.Flat;
        change.FlatAppearance.BorderColor = Color.FromArgb(60, 63, 78);
        change.BackColor = Color.FromArgb(32, 34, 44);
        change.Click += delegate
        {
            using (var dlg = new FolderBrowserDialog())
            {
                dlg.Description = L("pick");
                dlg.ShowNewFolderButton = true;
                string parent = Path.GetDirectoryName(dir);
                if (!string.IsNullOrEmpty(parent) && Directory.Exists(parent)) dlg.SelectedPath = parent;
                if (dlg.ShowDialog(f) != DialogResult.OK || string.IsNullOrEmpty(dlg.SelectedPath)) return;
                string chosen = dlg.SelectedPath;
                // never spill files loose into a drive or a shared folder: always a DubForge folder of its own
                if (!string.Equals(Path.GetFileName(chosen.TrimEnd('\\')), "DubForge", StringComparison.OrdinalIgnoreCase))
                    chosen = Path.Combine(chosen, "DubForge");
                dir = chosen;
                where.Text = string.Format(L("installsto"), dir);
                tip.SetToolTip(where, dir);
            }
        };
        f.Controls.Add(change);

        var desk = new CheckBox();
        desk.Text = L("desktop");
        desk.Checked = true;
        desk.AutoSize = true;
        desk.Location = new Point(28, 152);
        f.Controls.Add(desk);

        var go = new Button();
        go.Text = L("install");
        go.Size = new Size(130, 36);
        go.Location = new Point(326, 196);
        go.FlatStyle = FlatStyle.Flat;
        go.FlatAppearance.BorderSize = 0;
        go.BackColor = Color.FromArgb(255, 106, 61);
        go.ForeColor = Color.White;
        go.Font = new Font("Segoe UI Semibold", 10f);
        f.Controls.Add(go);
        f.AcceptButton = go;

        var cancel = new Button();
        cancel.Text = L("cancel");
        cancel.Size = new Size(100, 36);
        cancel.Location = new Point(216, 196);
        cancel.FlatStyle = FlatStyle.Flat;
        cancel.FlatAppearance.BorderColor = Color.FromArgb(60, 63, 78);
        cancel.BackColor = Color.FromArgb(32, 34, 44);
        cancel.Click += delegate { f.Close(); };
        f.Controls.Add(cancel);
        f.CancelButton = cancel;

        bool done = false;
        go.Click += delegate
        {
            string exe = Path.Combine(dir, "DubForge.exe");
            if (done)
            {
                Process.Start(new ProcessStartInfo(exe) { WorkingDirectory = dir });
                f.Close();
                return;
            }
            go.Enabled = cancel.Enabled = desk.Enabled = change.Enabled = false;
            go.Text = L("installing");
            f.Refresh();
            string before = InstalledDir();
            try
            {
                Install(dir, true);
                if (desk.Checked) MakeShortcut(DesktopLink(), exe, dir);
                RemoveOldInstall(before, dir);
            }
            catch (UnauthorizedAccessException)
            {
                MessageBox.Show(f, L("noaccess"), "DubForge", MessageBoxButtons.OK, MessageBoxIcon.Error);
                go.Text = L("install");
                go.Enabled = cancel.Enabled = desk.Enabled = change.Enabled = true;
                return;
            }
            catch (IOException ex)
            {
                MessageBox.Show(f, L("inuse") + "\n\n" + ex.Message, "DubForge", MessageBoxButtons.OK, MessageBoxIcon.Error);
                go.Text = L("install");
                go.Enabled = cancel.Enabled = desk.Enabled = change.Enabled = true;
                return;
            }
            catch (Exception ex)
            {
                MessageBox.Show(f, ex.Message, "DubForge", MessageBoxButtons.OK, MessageBoxIcon.Error);
                go.Text = L("install");
                go.Enabled = cancel.Enabled = desk.Enabled = change.Enabled = true;
                return;
            }
            done = true;
            gameLbl.Text = L("installed");
            gameLbl.ForeColor = Color.FromArgb(120, 210, 140);
            go.Text = L("open");
            go.Enabled = game != null;
            cancel.Text = L("close");
            cancel.Enabled = true;
        };
        return f;
    }

    [STAThread]
    static int Main(string[] args)
    {
        bool uninstall = false, quiet = false, shortcuts = true;
        string dir = null, from = null;
        foreach (var a in args)
        {
            string l = a.ToLowerInvariant();
            if (l == "/uninstall") uninstall = true;
            else if (l == "/quiet") quiet = true;
            else if (l == "/noshortcuts") shortcuts = false;
            else if (l.StartsWith("/dir:")) dir = a.Substring(5).Trim('"');
            else if (l.StartsWith("/from:")) from = a.Substring(6).Trim('"');
        }
        Application.EnableVisualStyles();
        if (uninstall) return Uninstall(dir, quiet);
        if (dir == null) dir = InstalledDir() ?? DefaultDir();
        if (quiet)
        {
            try
            {
                string before = from ?? (shortcuts ? InstalledDir() : null);
                Install(dir, shortcuts);
                RemoveOldInstall(before, dir);
                return 0;
            }
            catch (Exception ex) { Console.Error.WriteLine(ex.Message); return 2; }
        }
        Application.Run(Window(dir));
        return 0;
    }
}
