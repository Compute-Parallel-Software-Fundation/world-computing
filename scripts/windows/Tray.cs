using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

internal sealed class Tray : ApplicationContext
{
    private readonly NotifyIcon icon = new NotifyIcon();
    private readonly ContextMenuStrip menu = new ContextMenuStrip();
    private readonly ToolStripItem status, open, restart, quit;
    private readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
    private readonly Icon logo = CreateLogo();
    private Process launcher;
    private volatile bool ready;
    private volatile bool contributor;
    private volatile bool compute;
    private volatile bool stopping;
    private bool restarting;
    private string lastError;

    [DllImport("user32.dll")]
    private static extern bool DestroyIcon(IntPtr handle);

    private static Icon CreateLogo()
    {
        using (var image = new Bitmap(32, 32))
        using (var g = Graphics.FromImage(image))
        using (var pen = new Pen(Color.Turquoise, 3))
        {
            g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
            g.FillEllipse(Brushes.MidnightBlue, 0, 0, 31, 31);
            var nodes = new[] { new Point(16, 6), new Point(6, 22), new Point(25, 22) };
            g.DrawPolygon(pen, nodes);
            foreach (Point p in nodes) g.FillEllipse(Brushes.White, p.X-3, p.Y-3, 6, 6);
            IntPtr handle = image.GetHicon();
            try { return (Icon)Icon.FromHandle(handle).Clone(); }
            finally { DestroyIcon(handle); }
        }
    }

    [STAThread]
    private static void Main()
    {
        bool first;
        using (var single = new Mutex(false, @"Local\OpenComputeNetwork.Tray", out first))
        {
            if (!first)
            {
                MessageBox.Show("OCN est déjà lancé. Utilisez son icône près de l’horloge.", "OpenCompute Network");
                return;
            }
            Application.EnableVisualStyles();
            using (var tray = new Tray()) Application.Run(tray);
        }
    }

    internal Tray()
    {
        status = menu.Items.Add("OCN");
        status.Enabled = false;
        menu.Items.Add(new ToolStripSeparator());
        open = menu.Items.Add("Ouvrir le tableau de bord", null, delegate { Send("o"); });
        var report = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "detection.txt");
        if (File.Exists(report))
            menu.Items.Add("Matériel détecté à l’installation", null, delegate
            {
                try { MessageBox.Show(File.ReadAllText(report), "OpenCompute Network"); }
                catch (IOException error) { MessageBox.Show(error.Message, "OpenCompute Network"); }
            });
        restart = menu.Items.Add("Redémarrer les services", null, delegate { Stop(true); });
        quit = menu.Items.Add("Arrêter OCN et quitter", null, delegate { Stop(false); });
        icon.Icon = logo;
        icon.ContextMenuStrip = menu;
        icon.DoubleClick += delegate { if (open.Enabled) open.PerformClick(); };
        SetStatus("Démarrage…", false);
        icon.Visible = true;
        timer.Interval = 250;
        timer.Tick += delegate { Update(); };
        timer.Start();
    }

    private void SetStatus(string message, bool available)
    {
        icon.Text = status.Text = "OCN · " + message;
        open.Enabled = available && !contributor;
        restart.Enabled = available;
        quit.Enabled = !stopping;
    }

    private void Start()
    {
        lastError = null;
        ready = stopping = restarting = contributor = compute = false;
        SetStatus("Démarrage…", false);
        var python = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "python", "python.exe");
        bool installed = File.Exists(python);
        var info = new ProcessStartInfo(installed ? python : "uv.exe",
            (installed ? "-B " : "run --no-project --python \">=3.12\" --with-requirements scripts\\windows\\requirements.txt python ") +
            "-u scripts\\windows\\launch.py --tray")
        {
            WorkingDirectory = AppDomain.CurrentDomain.BaseDirectory,
            UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
        };
        info.EnvironmentVariables["PYTHONUTF8"] = "1";
        launcher = new Process { StartInfo = info };
        launcher.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e)
        {
            if (e.Data == "OCN_READY") ready = true;
            if (e.Data == "OCN_AGENT" || e.Data == "OCN_WORKER")
            {
                contributor = true;
                compute = e.Data == "OCN_WORKER";
                ready = true;
            }
            if (e.Data == "OCN_STOPPING") stopping = true;
        };
        launcher.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e)
        {
            if (!String.IsNullOrWhiteSpace(e.Data)) lastError = e.Data;
        };
        try
        {
            launcher.Start();
            launcher.BeginOutputReadLine();
            launcher.BeginErrorReadLine();
        }
        catch (Win32Exception error)
        {
            Fail("Impossible de démarrer le lanceur : " + error.Message);
        }
    }

    private void Fail(string message)
    {
        timer.Stop();
        icon.Visible = false;
        MessageBox.Show(message + "\n\nDiagnostic : Demarrer-OCN.cmd --console",
            "OpenCompute Network", MessageBoxButtons.OK, MessageBoxIcon.Error);
        ExitThread();
    }

    private void Send(string command)
    {
        try { launcher.StandardInput.WriteLine(command); }
        catch (IOException error)
        {
            if (!launcher.HasExited) Fail("Communication avec le lanceur interrompue : " + error.Message);
        }
    }

    private void Stop(bool restartAfter)
    {
        restarting = restartAfter;
        stopping = true;
        SetStatus("Arrêt en cours…", false);
        if (launcher == null) ExitThread();
        else Send("q");
    }

    private void Update()
    {
        if (launcher == null) { Start(); return; }
        if (launcher.HasExited)
        {
            launcher.WaitForExit();
            if (launcher.ExitCode != 0) { Fail(lastError ?? "Le lanceur s’est arrêté."); return; }
            if (!restarting) { ExitThread(); return; }
            launcher.Dispose();
            Start();
        }
        else if (stopping && quit.Enabled) SetStatus("Arrêt en cours…", false);
        else if (ready && !stopping && !restart.Enabled)
            SetStatus(contributor ? (compute ? "Sonde et calcul activés" : "Sonde activée") : "En service", true);
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing)
        {
            timer.Dispose();
            icon.Visible = false;
            icon.Dispose();
            menu.Dispose();
            logo.Dispose();
            if (launcher != null) launcher.Dispose();
        }
        base.Dispose(disposing);
    }
}
