using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Text;
using System.Windows.Forms;
using Microsoft.Win32;

sealed partial class Client
{
    const string PublicSite = "https://opensource4manufacturing.github.io/world-computing/";
    const string StartupPath = @"Software\Microsoft\Windows\CurrentVersion\Run";
    const string StartupName = "WorldComputingNetwork.Public";
    static readonly string Dashboard = Path.Combine(Folder, "dashboard.html");
    static readonly string PortalAddress = Path.Combine(Folder, "portal.url");
    static readonly string PortalScript = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "portal.py");
    static readonly string PortalRuntime = Path.Combine(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "python"), "pythonw.exe");
    static readonly string ApplicationIcon = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "wcn.ico");
    readonly Icon applicationIcon = LoadApplicationIcon();
    readonly NotifyIcon tray = new NotifyIcon();
    readonly ContextMenuStrip menu = new ContextMenuStrip();
    readonly ToolStripMenuItem status = new ToolStripMenuItem { Enabled = false };
    readonly ToolStripMenuItem startup = new ToolStripMenuItem("Démarrer avec Windows (sans partage)");
    readonly ToolStripMenuItem pause = new ToolStripMenuItem("Suspendre les envois");
    int[] hardware;
    string template;
    bool quitting;

    void ShowControls(Control target)
    {
        Show();
        WindowState = FormWindowState.Normal;
        Activate();
        if (target.Enabled) target.Focus();
    }

    void SetupTray(bool background)
    {
        menu.Items.Add(status);
        menu.Items.Add("Ouvrir le tableau de bord local", null, delegate { OpenDashboard(); });
        menu.Items.Add("Observatoire mondial", null, delegate { OpenPage(PublicSite + "#observatoire"); });
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Association et partage…", null, delegate { ShowControls(code.Enabled ? (Control)code : start.Enabled ? start : stop); });
        menu.Items.Add("Calcul CPU…", null, delegate { ShowControls(cpu); });
        menu.Items.Add("Calcul GPU…", null, delegate { ShowControls(gpu); });
        menu.Items.Add(pause);
        pause.Click += delegate {
            if (busy) return;
            timer.Stop();
            cpu.Enabled = gpu.Enabled = false;
            start.Enabled = true;
            state.Text = "Envois suspendus. Les capacités restent publiées.";
            UpdateTray();
        };
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add(startup);
        startup.Click += delegate { ConfigureStartup(true); };
        ConfigureStartup(false);
        menu.Items.Add("Quitter", null, delegate {
            if (busy)
            {
                if (work != null) work.Cancel();
                MessageBox.Show("Opération en cours. Attendez sa fin puis quittez à nouveau.", Text);
                return;
            }
            quitting = true;
            Close();
        });
        tray.ContextMenuStrip = menu;
        tray.DoubleClick += delegate { OpenDashboard(); };
        state.TextChanged += delegate { UpdateTray(); };
        progress.TextChanged += delegate { UpdateTray(); };
        UpdateTray();
        tray.Visible = true;
        if (background)
        {
            ShowInTaskbar = false;
            WindowState = FormWindowState.Minimized;
            Shown += delegate { Hide(); ShowInTaskbar = true; };
        }
        FormClosing += delegate(object sender, FormClosingEventArgs e) {
            if (!quitting && e.CloseReason == CloseReason.UserClosing)
            {
                e.Cancel = true;
                Hide();
                tray.ShowBalloonTip(3000, "World Computing Network", "Le client reste actif. Clic droit sur l’icône pour quitter.", ToolTipIcon.Info);
            }
        };
        FormClosed += delegate {
            timer.Dispose();
            tray.Visible = false;
            tray.Dispose();
            menu.Dispose();
            if (template != null) WriteDashboard("Client fermé", false);
        };
    }

    void ConfigureStartup(bool toggle)
    {
        string pythonw = Path.Combine(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "python"), "pythonw.exe");
        string launcher = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "launch_client.py");
        string command = File.Exists(pythonw) && File.Exists(launcher)
            ? "\"" + pythonw + "\" -I \"" + launcher + "\""
            : "\"" + Application.ExecutablePath + "\" --tray";
        try
        {
            using (var key = toggle ? Registry.CurrentUser.CreateSubKey(StartupPath) : Registry.CurrentUser.OpenSubKey(StartupPath))
            {
                if (key == null && !toggle) return;
                if (key == null) throw new IOException("Paramètres Windows non accessibles.");
                if (toggle)
                {
                    if (startup.Checked) key.DeleteValue(StartupName, false);
                    else key.SetValue(StartupName, command);
                }
                startup.Checked = command.Equals(key.GetValue(StartupName));
            }
        }
        catch (UnauthorizedAccessException ex) { StartupError(ex); }
        catch (System.Security.SecurityException ex) { StartupError(ex); }
        catch (IOException ex) { StartupError(ex); }
    }

    void StartupError(Exception ex)
    {
        startup.Enabled = false;
        startup.Text = "Démarrage avec Windows indisponible";
        MessageBox.Show(ex.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Warning);
    }

    void UpdateTray()
    {
        string mode = busy ? "Opération en cours" : timer.Enabled ? "Partage actif" : "Partage inactif";
        status.Text = mode;
        tray.Text = "World Computing Network · " + mode;
        if (applicationIcon != null) tray.Icon = applicationIcon;
        pause.Enabled = timer.Enabled && !busy;
        if (template != null) WriteDashboard(mode, true);
    }

    static Icon LoadApplicationIcon()
    {
        try
        {
            if (File.Exists(ApplicationIcon)) return new Icon(ApplicationIcon);
            return Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        }
        catch (IOException) { return SystemIcons.Application; }
        catch (ArgumentException) { return SystemIcons.Application; }
    }

    void OpenPage(string address)
    {
        try { Process.Start(new ProcessStartInfo(address) { UseShellExecute = true }); }
        catch (Win32Exception ex) { MessageBox.Show(ex.Message, Text); }
    }

    void OpenDashboard()
    {
        if (File.Exists(PortalScript) && File.Exists(PortalRuntime))
        {
            if (!OpenPortal()) StartPortal();
            return;
        }
        if (template == null)
        {
            using (var reader = new StreamReader(typeof(Client).Assembly.GetManifestResourceStream("dashboard")))
                template = reader.ReadToEnd();
        }
        if (WriteDashboard(status.Text, true)) OpenPage(Dashboard);
    }

    bool OpenPortal()
    {
        try
        {
            string address = File.ReadAllText(PortalAddress, Encoding.ASCII).Trim();
            Uri target;
            if (!Uri.TryCreate(address, UriKind.Absolute, out target) ||
                target.Scheme != Uri.UriSchemeHttp ||
                !IPAddress.IsLoopback(IPAddress.Parse(target.Host)))
                return false;
            OpenPage(address);
            return true;
        }
        catch (IOException) { return false; }
        catch (UnauthorizedAccessException) { return false; }
        catch (FormatException) { return false; }
    }

    void StartPortal()
    {
        try
        {
            var start = new ProcessStartInfo(PortalRuntime)
            {
                Arguments = "-I \"portal.py\"",
                WorkingDirectory = AppDomain.CurrentDomain.BaseDirectory,
                UseShellExecute = false,
                CreateNoWindow = true
            };
            Process.Start(start);
            for (int attempt = 0; attempt < 40; attempt++)
            {
                System.Threading.Thread.Sleep(125);
                if (OpenPortal()) return;
            }
            MessageBox.Show("Le portail n’a pas démarré. Utilisez « World Computing Network 2.6 » dans le menu Démarrer.", Text);
        }
        catch (Win32Exception ex) { MessageBox.Show(ex.Message, Text); }
        catch (InvalidOperationException ex) { MessageBox.Show(ex.Message, Text); }
    }

    bool WriteDashboard(string mode, bool running)
    {
        string html = template.Replace("{{refresh}}", running ? "<meta http-equiv=\"refresh\" content=\"5\">" : "")
            .Replace("{{mode}}", mode)
            .Replace("{{time}}", DateTime.Now.ToString("dd/MM/yyyy HH:mm:ss"))
            .Replace("{{cpu}}", hardware[0].ToString()).Replace("{{gpu}}", hardware[1].ToString())
            .Replace("{{ram}}", hardware[2].ToString()).Replace("{{vram}}", hardware[3].ToString())
            .Replace("{{state}}", running ? WebUtility.HtmlEncode(state.Text) : "Envois arrêtés. Les capacités déjà publiées restent visibles.")
            .Replace("{{progress}}", running ? WebUtility.HtmlEncode(progress.Text) : "Aucun calcul actif.");
        try
        {
            Directory.CreateDirectory(Folder);
            string temp = Dashboard + ".tmp";
            File.WriteAllText(temp, html, Encoding.UTF8);
            if (File.Exists(Dashboard)) File.Replace(temp, Dashboard, null);
            else File.Move(temp, Dashboard);
            return true;
        }
        catch (IOException ex) { MessageBox.Show(ex.Message, "Tableau de bord indisponible"); }
        catch (UnauthorizedAccessException ex) { MessageBox.Show(ex.Message, "Tableau de bord indisponible"); }
        template = null;
        return false;
    }
}
