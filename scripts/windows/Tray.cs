using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyFileVersion("1.0.1.0")]

internal sealed class Tray : ApplicationContext
{
    private readonly NotifyIcon icon = new NotifyIcon();
    private readonly ContextMenuStrip menu = new ContextMenuStrip();
    private readonly ToolStripItem status, open, restart, quit;
    private readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
    private readonly Icon logo = CreateLogo();
    private Process launcher;
    private Process cloud;
    private Process cpuWorker;
    private Process gpuProbe;
    private Process gpuSession;
    private ToolStripItem gpuToggle, gpuStatus;
    private volatile string gpuMessage;
    private bool gpuSharing;
    private ToolStripItem gpuTest, gpuWork, gpuStop, gpuBenchmark;
    private readonly StringBuilder gpuOutput = new StringBuilder();
    private ToolStripItem cpuStatus, cpuToggle;
    private volatile string cpuMessage;
    private ToolStripItem cloudStatus, activate, disable;
    private volatile string cloudMessage;
    private volatile bool observer;
    private bool cloudInitialized;
    private static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    private static readonly bool Pilot = File.Exists(Path.Combine(Root, "pilote.flag")) ||
        File.Exists(Path.Combine(Root, "OpenCompute-Pilote.exe"));
    private static readonly bool Portable = File.Exists(Path.Combine(Root, "portable.flag"));
    private static readonly string Consent = Path.Combine(Pilot || Portable
        ? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), Pilot ? "OCN-Pilote" : "OCN-Portable", "desktop")
        : Root, "cloud-consent.txt");
    private volatile bool ready;
    private volatile bool contributor;
    private volatile bool compute;
    private volatile bool stopping;
    private bool restarting;
    private bool dualNext;
    private string pendingModel;
    private ToolStripItem dual;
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
        open.Visible = !Pilot;
        bool installed = File.Exists(Path.Combine(Root, "python", "python.exe"));
        if (installed && !Pilot)
        {
            menu.Items.Add("Gestionnaire de modèles IA…", null, delegate
            {
                try
                {
                    if (observer)
                    {
                        using (var file = new OpenFileDialog { Filter = "Modèle GGUF de confiance|*.gguf", Title = "Activer l’IA locale au prochain démarrage" })
                        {
                            if (file.ShowDialog() != DialogResult.OK) return;
                            if (gpuProbe != null || cpuWorker != null || gpuSession != null || stopping)
                            {
                                MessageBox.Show("Arrêtez les contributions et diagnostics avant de redémarrer.");
                                return;
                            }
                            if (MessageBox.Show("Redémarrer OCN avec ce modèle local ?", "IA locale", MessageBoxButtons.YesNo) != DialogResult.Yes) return;
                            pendingModel = file.FileName;
                            Stop(true);
                        }
                        return;
                    }
                    Process.Start(new ProcessStartInfo(Path.Combine(Root, "python", "python.exe"),
                        "-B -X utf8 -u scripts\\windows\\model_manager.py")
                        { WorkingDirectory = Root, UseShellExecute = true });
                }
                catch (Win32Exception error) { MessageBox.Show(error.Message, "Modèles IA"); }
            });
            dual = menu.Items.Add("IA privée · essayer deux GPU Vulkan…", null, delegate
            {
                if (gpuProbe != null || cpuWorker != null || gpuSession != null)
                {
                    MessageBox.Show("Arrêtez les contributions et diagnostics avant de redémarrer.");
                    return;
                }
                if (MessageBox.Show("Redémarrer les services pour cette session ? Terminez vos échanges avant de poursuivre. Les couches du modèle seront réparties sur deux GPU locaux. Ce mode expérimental peut être plus lent. En cas d’échec, relancez OCN normalement.",
                    "Deux GPU locaux", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
                dualNext = true;
                Stop(true);
            });
        }
        if (installed)
        {
            var azure = new ToolStripMenuItem("Observatoire public Azure");
            menu.Items.Add(azure);
            cloudStatus = azure.DropDownItems.Add("Partage désactivé");
            cloudStatus.Enabled = false;
            azure.DropDownItems.Add("Copier mon empreinte d’inscription", null, delegate { CopyInvitation(); });
            activate = azure.DropDownItems.Add("Activer / réessayer…", null, delegate { SetSharing(true); });
            disable = azure.DropDownItems.Add("Désactiver le partage", null, delegate { SetSharing(false); });
            disable.Enabled = false;
            azure.DropDownItems.Add("Portail Azure · mon compte Entra", null, delegate
            {
                try { Process.Start("https://icy-mud-0a447fc03.3.azurestaticapps.net/membres/#beta"); }
                catch (Win32Exception error) { MessageBox.Show(error.Message, "Portail Azure"); }
            });
            azure.DropDownItems.Add("Voir le réseau", null, delegate
            {
                try { Process.Start("https://icy-mud-0a447fc03.3.azurestaticapps.net/membres/"); }
                catch (Win32Exception error) { MessageBox.Show(error.Message, "Observatoire Azure"); }
            });
        }
        if (installed && !Pilot)
        {
            gpuTest = menu.Items.Add("Diagnostic GPU local…", null, delegate { TestGpu(); });
            var distributed = new ToolStripMenuItem("Calcul GPU distribué");
            menu.Items.Add(distributed);
            gpuWork = distributed.DropDownItems.Add("HTTPS sans VPN (par défaut)…", null, delegate { ContributeGpu(); });
            gpuBenchmark = distributed.DropDownItems.Add("Comparer les GPU en local…", null, delegate
            {
                if (MessageBox.Show("Comparer les GPU Intel et NVIDIA disponibles, seuls puis ensemble ? Six matrices fixes par mode. Sans envoi réseau ni contrôle thermique Intel.",
                    "Comparaison locale", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
                RunGpu(CloudCommand("--benchmark --confirm", "gpu_worker.py"));
                gpuStop.Enabled = gpuProbe != null;
            });
            gpuStop = distributed.DropDownItems.Add("Arrêter le calcul local", null, delegate { StopGpu(); });
            gpuStop.Enabled = false;
            distributed.DropDownItems.Add("VPN privé + mTLS · instructions…", null, delegate
            {
                try { Process.Start(Path.Combine(Root, "GPU-Pair.txt")); }
                catch (Win32Exception error) { MessageBox.Show(error.Message, "Guide GPU privé"); }
            });
            var gpu = new ToolStripMenuItem("Disponibilité GPU · simulation");
            menu.Items.Add(gpu);
            gpuStatus = gpu.DropDownItems.Add("Désactivée");
            gpuStatus.Enabled = false;
            gpuToggle = gpu.DropDownItems.Add("Configurer et démarrer…", null, delegate
            {
                if (gpuSession == null) StartGpuSession();
                else StopGpuSession();
            });
            gpu.DropDownItems.Add("Historique énergétique local · 24 h", null, delegate
            {
                try
                {
                    using (var history = Process.Start(CloudCommand("--history", "gpu_session.py")))
                    {
                        string output = history.StandardOutput.ReadToEnd();
                        string error = history.StandardError.ReadToEnd();
                        history.WaitForExit();
                        MessageBox.Show(history.ExitCode == 0 ? output : error, "GPU · périodes mesurées uniquement");
                    }
                }
                catch (Win32Exception error) { MessageBox.Show(error.Message, "Historique GPU"); }
            });
            var cpu = new ToolStripMenuItem("Calcul public CPU · bêta");
            menu.Items.Add(cpu);
            cpuStatus = cpu.DropDownItems.Add("Désactivé");
            cpuStatus.Enabled = false;
            cpuToggle = cpu.DropDownItems.Add("Contribuer pour cette session…", null, delegate
            {
                if (cpuWorker == null) StartCpu();
                else StopCpu();
            });
        }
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
        open.Enabled = available && !contributor && !observer;
        if (dual != null) dual.Enabled = open.Enabled;
        restart.Enabled = available;
        quit.Enabled = !stopping;
    }

    private static ProcessStartInfo CloudCommand(string action, string script = "cloud_agent.py")
    {
        return new ProcessStartInfo(Path.Combine(Root, "python", "python.exe"),
            "-B -X utf8 -u scripts\\windows\\" + script + " " + action)
        {
            WorkingDirectory = Root, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
        };
    }

    private void StartGpuSession()
    {
        string[] labels = { "Début (heure locale)", "Fin (heure exclue)", "Inactivité (minutes)", "Réserve VRAM (Gio)", "Seuil (°C)", "Seuil (W)", "Tarif (centimes €/kWh)" };
        string[] keys = { "start", "end", "idle", "reserve", "temp", "power", "cents" };
        int[] min = { 0, 0, 1, 1, 40, 10, 0 }, max = { 23, 23, 120, 128, 75, 75, 999 }, defaults = { 22, 7, 5, 4, 70, 60, 25 };
        var inputs = new NumericUpDown[keys.Length];
        using (var form = new Form { Text = "Simulation GPU · cette session", ClientSize = new Size(430, 395),
            FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false, StartPosition = FormStartPosition.CenterScreen })
        {
            form.Controls.Add(new Label { Left = 16, Top = 12, Width = 398, Height = 60,
                Text = "Aucun calcul distant. Seuils de simulation uniquement, sans limite matérielle. Énergie de la carte entière enregistrée localement sur 24 h pendant la session, même hors plage." });
            for (int i = 0; i < keys.Length; i++)
            {
                int y = 74 + i * 31;
                form.Controls.Add(new Label { Left = 16, Top = y + 3, Width = 240, Text = labels[i] });
                inputs[i] = new NumericUpDown { Left = 270, Top = y, Minimum = min[i], Maximum = max[i], Value = defaults[i] };
                form.Controls.Add(inputs[i]);
            }
            var share = new CheckBox { Left = 16, Top = 293, Width = 398, Height = 52, Enabled = cloud != null,
                Text = "Partager avec l’administration Azure la VRAM proposée (0 si indisponible) et les Wh sur 24 h. Dernier relevé conservé. Tarif et horaires locaux uniquement." };
            form.Controls.Add(share);
            var cancel = new Button { Text = "Annuler", Left = 190, Top = 355, DialogResult = DialogResult.Cancel };
            form.Controls.Add(cancel);
            form.CancelButton = cancel;
            form.Controls.Add(new Button { Text = "Démarrer", Left = 285, Top = 355, Width = 105, DialogResult = DialogResult.OK });
            if (form.ShowDialog() != DialogResult.OK || stopping) return;
            if (inputs[0].Value == inputs[1].Value) { MessageBox.Show("Choisir deux heures différentes."); return; }
            if (share.Checked && (cloud == null || cloud.HasExited)) { MessageBox.Show("Activer l’observatoire Azure avant le partage."); return; }
            gpuSharing = share.Checked;
            string args = gpuSharing ? "--share" : "";
            for (int i = 0; i < keys.Length; i++) args += " --" + keys[i] + " " + (int)inputs[i].Value;
            var child = new Process { StartInfo = CloudCommand(args, "gpu_session.py") };
            gpuMessage = "Mesure…";
            DataReceivedEventHandler capture = delegate(object sender, DataReceivedEventArgs e)
            {
                if (!String.IsNullOrWhiteSpace(e.Data)) gpuMessage = e.Data;
            };
            child.OutputDataReceived += capture;
            child.ErrorDataReceived += capture;
            try { child.Start(); }
            catch (Win32Exception error) { child.Dispose(); MessageBox.Show(error.Message, "Simulation GPU"); return; }
            gpuSession = child;
            gpuToggle.Text = gpuSharing ? "Arrêter la simulation et le partage Azure" : "Arrêter la simulation locale";
            child.BeginOutputReadLine();
            child.BeginErrorReadLine();
        }
    }

    private void StopGpuSession()
    {
        if (gpuSession == null) return;
        gpuSession.StandardInput.Close();
        if (!gpuSession.WaitForExit(2000)) gpuSession.Kill();
        gpuSession.WaitForExit();
        gpuSession.Dispose();
        gpuSession = null;
        gpuSharing = false;
        gpuToggle.Text = "Configurer et démarrer…";
        gpuStatus.Text = "Désactivée";
    }

    private void TestGpu()
    {
        if (MessageBox.Show("Détecter CUDA et Vulkan et tester quatre lots de matrices fixes sur une seule carte NVIDIA ? Arrêt aux contrôles si 75 °C, 75 W ou 50 % de charge sont atteints. Pas de plafond matériel ni de calcul public.",
            "Test GPU ponctuel", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
        bool share = MessageBox.Show("Partager une seule fois avec l’administration Azure le nombre de périphériques CUDA/Vulkan, la durée, la puissance et l’énergie estimée ? Le dernier diagnostic reste associé à ce PC. Non = test local uniquement.",
            "Diagnostic GPU", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) == DialogResult.Yes;
        RunGpu(CloudCommand(share ? "--share" : "", "gpu_probe.py"));
    }

    private void ContributeGpu()
    {
        using (var dialog = new Form { Text = "Calcul GPU · HTTPS sortant", ClientSize = new Size(460, 340),
            StartPosition = FormStartPosition.CenterScreen, FormBorderStyle = FormBorderStyle.FixedDialog })
        {
            var job = new TextBox { Left = 12, Top = 40, Width = 430 };
            var vendor = new ComboBox { Left = 12, Top = 73, DropDownStyle = ComboBoxStyle.DropDownList };
            vendor.Width = 420;
            vendor.Items.AddRange(new object[] { "Automatique · NVIDIA et Intel disponibles · 8 lots", "NVIDIA · une moitié", "Intel · une moitié", "Sonceboz · inactivité uniquement · NVIDIA · 8 lots" });
            vendor.SelectedIndex = 0;
            var start = new NumericUpDown { Left = 210, Top = 166, Width = 60, Maximum = 23, Value = 22, Enabled = false };
            var end = new NumericUpDown { Left = 335, Top = 166, Width = 60, Maximum = 23, Value = 7, Enabled = false };
            vendor.SelectedIndexChanged += delegate { start.Enabled = end.Enabled = vendor.SelectedIndex == 3; };
            var cancel = new Button { Text = "Annuler", Left = 350, Top = 300, Width = 90, DialogResult = DialogResult.Cancel };
            dialog.Controls.AddRange(new Control[] {
                new Label { Text = "Identifiant de la tâche GPU du portail OCN :", Left = 12, Top = 12, Width = 430 },
                job, vendor,
                new Label { Text = "Une tâche fixe, 120 s maximum. Azure reçoit l’identité du PC, les résultats et, en automatique, le fabricant et les durées des noyaux. Pas de contrôle thermique Intel. Accord de votre organisation requis.", Left = 12, Top = 105, Width = 435, Height = 52 },
                new Label { Text = "Inactivité · de (heure locale)", Left = 12, Top = 169, Width = 195 },
                start, new Label { Text = "à", Left = 290, Top = 169, Width = 30 }, end,
                new Label { Text = "Mode inactivité : tâche automatique, 60 s sans clavier ni souris dans les 120 s disponibles. Arrêt à la reprise avant le prochain bloc ou envoi. NVIDIA < 70 °C et < 60 W, CPU et GPU < 50 %, au moins 5 Gio de VRAM et 1 Gio de RAM libres. Seuils contrôlés, pas de plafonds matériels. Horaires et activité restent locaux.", Left = 12, Top = 198, Width = 435, Height = 96 },
                new Button { Text = "Autoriser une fois", Left = 185, Top = 300, Width = 150, DialogResult = DialogResult.OK }, cancel });
            dialog.CancelButton = cancel;
            if (dialog.ShowDialog() != DialogResult.OK) return;
            Guid id;
            if (!Guid.TryParseExact(job.Text.Trim(), "D", out id)) { MessageBox.Show("Identifiant de tâche invalide."); return; }
            if (start.Enabled && start.Value == end.Value) { MessageBox.Show("Choisir deux heures différentes."); return; }
            string choice = new string[] { "auto", "nvidia", "intel", "auto" }[vendor.SelectedIndex];
            if (vendor.SelectedIndex == 3) choice += " --idle-window " + (int)start.Value + " " + (int)end.Value;
            RunGpu(CloudCommand("--confirm --job " + id + " --vendor " + choice, "gpu_worker.py"));
            gpuStop.Enabled = gpuProbe != null;
        }
    }

    private void RunGpu(ProcessStartInfo command)
    {
        var child = new Process { StartInfo = command };
        gpuOutput.Clear();
        DataReceivedEventHandler capture = delegate(object sender, DataReceivedEventArgs e)
        {
            if (!String.IsNullOrWhiteSpace(e.Data)) lock (gpuOutput) gpuOutput.AppendLine(e.Data);
        };
        child.OutputDataReceived += capture;
        child.ErrorDataReceived += capture;
        try { child.Start(); }
        catch (Win32Exception error) { child.Dispose(); MessageBox.Show(error.Message, "Diagnostic GPU"); return; }
        gpuProbe = child;
        gpuBenchmark.Enabled = gpuWork.Enabled = gpuTest.Enabled = false;
        child.BeginOutputReadLine();
        child.BeginErrorReadLine();
    }

    private void StopGpu()
    {
        if (gpuProbe == null) return;
        if (!gpuProbe.HasExited) gpuProbe.Kill();
        gpuProbe.WaitForExit();
        gpuProbe.Dispose();
        gpuProbe = null;
        gpuStop.Enabled = false;
        gpuBenchmark.Enabled = gpuWork.Enabled = gpuTest.Enabled = true;
    }

    private void StartCpu()
    {
        if (MessageBox.Show("Autoriser pour cette session le comptage de nombres premiers pour la bêta Entra ? Un seul fil CPU, sans GPU, fichier utilisateur ni code distant. Azure reçoit l’identité de la sonde et le résultat numérique. Arrêt possible à tout moment depuis ce menu.",
            "Calcul public CPU", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
        var child = new Process { StartInfo = CloudCommand("", "cpu_worker.py") };
        cpuMessage = "Connexion…";
        child.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e)
        {
            if (!String.IsNullOrWhiteSpace(e.Data)) cpuMessage = e.Data;
        };
        child.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e)
        {
            if (!String.IsNullOrWhiteSpace(e.Data)) cpuMessage = e.Data;
        };
        try { child.Start(); }
        catch (Win32Exception error) { child.Dispose(); cpuStatus.Text = error.Message; return; }
        cpuWorker = child;
        cpuToggle.Text = "Arrêter la contribution CPU";
        child.BeginOutputReadLine();
        child.BeginErrorReadLine();
    }

    private void StopCpu()
    {
        if (cpuWorker == null) return;
        cpuWorker.StandardInput.Close();
        if (!cpuWorker.WaitForExit(1500)) cpuWorker.Kill();
        cpuWorker.WaitForExit();
        cpuWorker.Dispose();
        cpuWorker = null;
        cpuStatus.Text = "Désactivé";
        cpuToggle.Text = "Contribuer pour cette session…";
    }

    private void CopyInvitation()
    {
        try
        {
            using (var invite = Process.Start(CloudCommand("invite")))
            {
                if (!invite.WaitForExit(10000))
                {
                    invite.Kill();
                    throw new IOException("Délai de création de l’empreinte dépassé.");
                }
                string digest = invite.StandardOutput.ReadToEnd().Trim();
                if (invite.ExitCode != 0 || !System.Text.RegularExpressions.Regex.IsMatch(digest, "^[a-f0-9]{64}$"))
                    throw new IOException("Empreinte indisponible. Vérifiez votre profil Windows.");
                Clipboard.SetText(digest);
                MessageBox.Show("Empreinte copiée. Connectez-vous au portail Azure avec votre compte Entra. Transmettez uniquement cette empreinte à l’administrateur OCN pour approbation dans Administration → Ordinateurs. Puis choisissez Activer / réessayer. Ne partagez jamais le fichier agent.dpapi.", "Inscription OCN");
            }
        }
        catch (ExternalException error) { MessageBox.Show(error.Message, "Inscription OCN"); }
        catch (IOException error) { MessageBox.Show(error.Message, "Inscription OCN"); }
    }

    private void SetSharing(bool enable, bool firstRun = false)
    {
        string mode = "off";
        if (enable)
        {
            if (MessageBox.Show("À chaque lancement d’OCN, publier sur Azure toutes les 20 s les charges CPU/GPU, RAM, VRAM, température et puissance ? Le dernier rapport est conservé. Les agrégats publics peuvent refléter votre seul PC. Aucun nom, pays, question ou réponse.",
                "Consentement matériel", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes)
            {
                if (!firstRun) return;
            }
            else mode = !firstRun && !Pilot && MessageBox.Show("Inclure aussi le total des tokens et le débit moyen des générations locales terminées sur 24 h ?",
                "Statistiques facultatives", MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) == DialogResult.Yes ? "tokens" : "hardware";
        }
        StopCloud();
        try { File.WriteAllText(Consent, mode); }
        catch (IOException error) { MessageBox.Show("Choix non enregistré : " + error.Message, "Azure"); return; }
        catch (UnauthorizedAccessException error) { MessageBox.Show("Choix non enregistré : " + error.Message, "Azure"); return; }
        StartCloud();
    }

    private void StartCloud()
    {
        cloudInitialized = true;
        string mode;
        try { mode = File.Exists(Consent) ? File.ReadAllText(Consent) : "off"; }
        catch (IOException error) { cloudStatus.Text = error.Message; return; }
        catch (UnauthorizedAccessException error) { cloudStatus.Text = error.Message; return; }
        disable.Enabled = mode != "off";
        activate.Enabled = true;
        cloudStatus.Text = "Partage désactivé";
        if (mode == "off") return;
        if (mode != "hardware" && (Pilot || mode != "tokens")) { cloudStatus.Text = "Consentement invalide — envoi bloqué"; return; }
        cloudMessage = "Connexion…";
        var child = new Process { StartInfo = CloudCommand(mode == "tokens" ? "tray --tokens" : "tray") };
        child.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e)
        {
            if (e.Data == "OCN_CLOUD_OK") cloudMessage = mode == "tokens" ? "PC approuvé · matériel et tokens" : "PC approuvé · matériel seul";
            if (e.Data == "OCN_CLOUD_RETRY") cloudMessage = "Réseau indisponible · nouvel essai prévu";
            if (e.Data == "OCN_CLOUD_HARDWARE") cloudMessage = "PC approuvé · statistiques locales indisponibles";
        };
        child.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e)
        {
            if (!String.IsNullOrWhiteSpace(e.Data)) cloudMessage = e.Data;
        };
        try { child.Start(); }
        catch (Win32Exception error) { child.Dispose(); cloudStatus.Text = error.Message; return; }
        cloud = child;
        activate.Enabled = false;
        child.BeginOutputReadLine();
        child.BeginErrorReadLine();
    }

    private void StopCloud()
    {
        if (gpuSharing) StopGpuSession();
        if (cloud == null) return;
        cloud.StandardInput.Close();
        if (!cloud.WaitForExit(2000)) cloud.Kill();
        cloud.WaitForExit();
        cloud.Dispose();
        cloud = null;
        activate.Enabled = true;
        cloudStatus.Text = "Sonde arrêtée";
    }

    private void Start()
    {
        lastError = null;
        ready = stopping = restarting = contributor = compute = observer = false;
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
        if (dualNext) info.Arguments += " --dual";
        dualNext = false;
        launcher = new Process { StartInfo = info };
        launcher.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e)
        {
            if (e.Data == "OCN_READY") ready = true;
            if (e.Data == "OCN_OBSERVER") { observer = true; ready = true; }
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
        if (gpuSession != null)
        {
            if (gpuSession.HasExited)
            {
                StopGpuSession();
                gpuStatus.Text = "Arrêt · " + gpuMessage;
                icon.ShowBalloonTip(6000, "Simulation GPU", gpuMessage, ToolTipIcon.Warning);
            }
            else gpuStatus.Text = gpuMessage;
        }
        if (gpuProbe != null && (gpuProbe.HasExited || DateTime.Now - gpuProbe.StartTime > TimeSpan.FromSeconds(gpuStop.Enabled ? 120 : 75)))
        {
            bool timedOut = !gpuProbe.HasExited;
            bool ok = !timedOut && gpuProbe.ExitCode == 0;
            StopGpu();
            MessageBox.Show(timedOut ? "Délai dépassé." : gpuOutput.ToString(),
                ok ? "Opération GPU terminée" : "Opération GPU interrompue");
        }
        if (cpuWorker != null)
        {
            if (cpuWorker.HasExited)
            {
                StopCpu();
                cpuStatus.Text = "Arrêt · " + cpuMessage;
                icon.ShowBalloonTip(6000, "Calcul CPU", cpuMessage, ToolTipIcon.Warning);
            }
            else cpuStatus.Text = cpuMessage;
        }
        if (cloudStatus != null && !cloudInitialized && (!Pilot || observer) && (!Portable || ready))
        {
            cloudInitialized = true;
            if (Portable && !File.Exists(Consent)) SetSharing(true, true);
            else StartCloud();
        }
        if (cloud != null)
        {
            if (cloud.HasExited)
            {
                bool failed = cloud.ExitCode != 0;
                StopCloud();
                if (failed)
                {
                    cloudStatus.Text = "Arrêt · " + cloudMessage;
                    icon.ShowBalloonTip(6000, "Observatoire Azure", cloudMessage, ToolTipIcon.Warning);
                }
            }
            else cloudStatus.Text = cloudMessage;
        }
        if (launcher == null) { Start(); return; }
        if (launcher.HasExited)
        {
            launcher.WaitForExit();
            if (launcher.ExitCode != 0) { Fail(lastError ?? "Le lanceur s’est arrêté."); return; }
            if (!restarting) { ExitThread(); return; }
            launcher.Dispose();
            if (pendingModel != null)
            {
                var info = CloudCommand("--configure coordinator \"\" \"" + pendingModel + "\"", "launch.py");
                pendingModel = null;
                info.RedirectStandardOutput = info.RedirectStandardError = false;
                try
                {
                    using (var setup = Process.Start(info))
                    {
                        setup.WaitForExit();
                        if (setup.ExitCode != 0) MessageBox.Show("Configuration impossible. Vérifiez le modèle et le pilote GPU.", "IA locale");
                    }
                }
                catch (Win32Exception error) { MessageBox.Show(error.Message, "IA locale"); }
            }
            Start();
        }
        else if (stopping && quit.Enabled) SetStatus("Arrêt en cours…", false);
        else if (ready && !stopping && !restart.Enabled)
            SetStatus(Pilot ? "Observatoire uniquement" : observer ? "Communauté · calcul manuel" : contributor ? (compute ? "Sonde et calcul activés" : "Sonde activée") : "En service", true);
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing)
        {
            timer.Dispose();
            StopGpuSession();
            StopGpu();
            StopCpu();
            StopCloud();
            icon.Visible = false;
            icon.Dispose();
            menu.Dispose();
            logo.Dispose();
            if (launcher != null) launcher.Dispose();
        }
        base.Dispose(disposing);
    }
}
