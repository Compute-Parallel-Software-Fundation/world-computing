using System;
using System.Drawing;
using System.IO;
using System.Management;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: System.Reflection.AssemblyVersion("2.9.0.2")]
[assembly: System.Reflection.AssemblyInformationalVersion("2.9.0-preview.2")]

sealed partial class Client : Form
{
    const string Endpoint = "https://xcskxczqvbpkureanrmc.supabase.co/rest/v1/rpc/";
    static readonly string Folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "WorldComputingNetwork");
    static readonly string Identity = Path.Combine(Folder, "device.bin");
    readonly TextBox code = new TextBox { UseSystemPasswordChar = true, MaxLength = 128 };
    readonly Button start = new Button { Text = "Activer le partage pour cette session" };
    readonly Button stop = new Button { Text = "Arrêter et retirer les capacités publiées" };
    readonly Label state = new Label { Text = "Hors ligne. Aucun envoi automatique." };
    readonly Timer timer = new Timer { Interval = 300000 };
    readonly Button cpu = new Button { Text = "Autoriser un lot CPU · nombres premiers", Enabled = false, BackColor = Color.Firebrick };
    readonly Button gpu = new Button { Text = "Autoriser un lot GPU · matrices NVIDIA", Enabled = false, BackColor = Color.Firebrick };
    readonly Label progress = new Label { Text = "CPU : 1 thread avec pauses, calcul limité à 10 s." };
    System.Threading.CancellationTokenSource work;
    bool busy;

    static int GiB(long bytes) { return (int)Math.Round(bytes / 1073741824.0); }

    static int[] Probe()
    {
        int cores = 0, cards = 0;
        long ram = 0, video = 0;
        using (var cpu = new ManagementObjectSearcher("SELECT NumberOfCores FROM Win32_Processor"))
            foreach (ManagementObject item in cpu.Get()) using (item) cores += Convert.ToInt32(item["NumberOfCores"]);
        using (var memory = new ManagementObjectSearcher("SELECT TotalPhysicalMemory FROM Win32_ComputerSystem"))
            foreach (ManagementObject item in memory.Get()) using (item) ram = Convert.ToInt64(item["TotalPhysicalMemory"]);
        using (var gpu = new ManagementObjectSearcher("SELECT PNPDeviceID, ConfigManagerErrorCode FROM Win32_VideoController"))
            foreach (ManagementObject item in gpu.Get()) using (item)
            {
                string id = Convert.ToString(item["PNPDeviceID"]);
                if (!id.StartsWith(@"PCI\", StringComparison.OrdinalIgnoreCase) || Convert.ToInt32(item["ConfigManagerErrorCode"]) != 0) continue;
                cards++;
                const string root = @"HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\";
                string driver = Registry.GetValue(root + @"Enum\" + id, "Driver", null) as string;
                if (driver != null)
                    video += Convert.ToInt64(Registry.GetValue(root + @"Control\Class\" + driver, "HardwareInformation.qwMemorySize", 0L));
            }
        if (cores < 1 || GiB(ram) < 1) throw new InvalidOperationException("Détection CPU ou RAM impossible.");
        return new[] { cores, cards, GiB(ram), GiB(video) };
    }

    static string Summary(int[] m)
    {
        return String.Format("{0} cœurs CPU · {1} GPU PCI · {2} Gio RAM · {3} Gio VRAM détectée", m[0], m[1], m[2], m[3]);
    }

    static string NewToken()
    {
        var bytes = new byte[32];
        using (var rng = RandomNumberGenerator.Create()) rng.GetBytes(bytes);
        return BitConverter.ToString(bytes).Replace("-", "").ToLowerInvariant();
    }

    static string LoadToken()
    {
        return Encoding.ASCII.GetString(ProtectedData.Unprotect(File.ReadAllBytes(Identity), null, DataProtectionScope.CurrentUser));
    }

    static bool Report(string token, string replacement, int[] m)
    {
        string body = "";
        if (replacement != null) body += ",\"replacement\":\"" + replacement + "\"";
        if (m != null) body += String.Format(",\"cores\":{0},\"cards\":{1},\"memory_gib\":{2},\"video_gib\":{3}", m[0], m[1], m[2], m[3]);
        string result = Rpc("windows_report", token, body);
        if (result != "true" && result != "false") throw new InvalidOperationException("Réponse inattendue du service.");
        return result == "true";
    }

    static string Rpc(string method, string token, string fields)
    {
        if (!Regex.IsMatch(token, @"\A[0-9a-f]{64}\z")) throw new InvalidOperationException("Code non valide.");
        byte[] bytes = Encoding.UTF8.GetBytes("{\"token\":\"" + token + "\"" + fields + "}");
        var request = (HttpWebRequest)WebRequest.Create(Endpoint + method);
        request.Method = "POST";
        request.AllowAutoRedirect = false;
        request.Timeout = request.ReadWriteTimeout = 15000;
        request.ContentType = "application/json";
        using (var key = new StreamReader(typeof(Client).Assembly.GetManifestResourceStream("publishable")))
            request.Headers["apikey"] = key.ReadToEnd().Trim();
        request.ContentLength = bytes.Length;
        using (var output = request.GetRequestStream()) output.Write(bytes, 0, bytes.Length);
        using (var response = (HttpWebResponse)request.GetResponse())
        using (var input = new StreamReader(response.GetResponseStream()))
        {
            string result = input.ReadToEnd().Trim();
            if (response.StatusCode != HttpStatusCode.OK)
                throw new InvalidOperationException("Réponse inattendue du service.");
            return result;
        }
    }

    static int CountPrimes(int batch, System.Threading.CancellationToken cancel)
    {
        if (batch < 0 || batch > 3) throw new ArgumentOutOfRangeException("batch");
        const int size = 250000;
        int low = batch * size, high = low + size, count = 0;
        var composite = new bool[size];
        for (int d = 2; d * d < high; d++)
        {
            if (d % 16 == 0 && cancel.WaitHandle.WaitOne(15)) cancel.ThrowIfCancellationRequested();
            int first = Math.Max(d * d, (low + d - 1) / d * d);
            for (int n = first; n < high; n += d) composite[n - low] = true;
        }
        for (int n = Math.Max(2, low); n < high; n++)
            if (!composite[n - low]) count++;
        cancel.ThrowIfCancellationRequested();
        return count;
    }

    async Task Compute(bool graphics)
    {
        if (work != null) { work.Cancel(); cpu.Enabled = gpu.Enabled = false; return; }
        if (busy || !timer.Enabled) return;
        string method = graphics ? "gpu_job" : "cpu_job";
        Button active = graphics ? gpu : cpu;
        string caption = active.Text;
        cpu.Enabled = !graphics;
        gpu.Enabled = graphics;
        busy = true;
        stop.Enabled = false;
        work = new System.Threading.CancellationTokenSource();
        active.Text = graphics ? "Annuler le lot GPU" : "Annuler le lot CPU";
        progress.Text = "Réservation d’un seul lot…";
        try
        {
            string token = LoadToken();
            string reply = await Task.Run(() => Rpc(method, token, ",\"action\":\"consent_one\""));
            if (reply == "\"empty\"") { progress.Text = "Aucun lot disponible ou projet terminé."; return; }
            if (reply == "\"busy\"") { progress.Text = "Lot déjà réservé. Attendez une minute."; return; }
            var match = Regex.Match(reply, "\\A\"([0-3]):([0-9a-f-]{36})\"\\z");
            Guid ticket;
            if (!match.Success || !Guid.TryParseExact(match.Groups[2].Value, "D", out ticket))
                throw new InvalidOperationException("Réservation refusée. Vérifiez le partage et l’association.");
            int batch = match.Groups[1].Value[0] - '0';
            string lease = ",\"lease\":\"" + ticket + "\"";
            progress.Text = "Calcul du lot " + (batch + 1) + " sur 4…";
            work.CancelAfter(10000);
            int count = 0, micros = 0;
            string fields = null, reason = "Lot annulé";
            try
            {
                if (graphics)
                {
                    string data = await Task.Run(() => Gpu.Run(batch, work.Token, out micros));
                    fields = ",\"matrix\":\"" + data + "\",\"kernel_us\":" + micros;
                }
                else
                {
                    count = await Task.Run(() => CountPrimes(batch, work.Token));
                    fields = ",\"answer\":" + count;
                }
            }
            catch (OperationCanceledException) { reason = "Annulation ou délai dépassé"; }
            catch (DllNotFoundException) { reason = "Pilote NVIDIA ou OpenCL absent"; }
            catch (EntryPointNotFoundException) { reason = "Pilote incompatible"; }
            catch (InvalidOperationException ex) { reason = ex.Message; }
            active.Enabled = false;
            if (work.IsCancellationRequested || fields == null)
            {
                reply = await Task.Run(() => Rpc(method, token, lease + ",\"action\":\"cancel\""));
                progress.Text = reason + (reply == "\"cancelled\"" ? " · lot libéré." : " · libération non confirmée.");
                return;
            }
            progress.Text = "Validation par le serveur…";
            reply = await Task.Run(() => Rpc(method, token, lease + ",\"action\":\"submit\"" + fields));
            progress.Text = reply == "\"verified\"" ? String.Format("Lot {0}/4 validé : {1}.", batch + 1, graphics ? micros + " µs GPU" : count + " nombres premiers") : "Résultat refusé ou réservation expirée.";
        }
        catch (WebException ex) { if (ex.Response != null) ex.Response.Close(); progress.Text = "Service indisponible. Validation non confirmée."; }
        catch (IOException) { progress.Text = "Erreur de lecture. Validation non confirmée."; }
        catch (CryptographicException) { progress.Text = "Impossible de lire l’identité protégée."; }
        catch (UnauthorizedAccessException) { progress.Text = "Accès à l’identité refusé."; }
        catch (InvalidOperationException ex) { progress.Text = ex.Message; }
        finally
        {
            work.Dispose();
            work = null;
            busy = false;
            stop.Enabled = true;
            active.Text = caption;
            gpu.Enabled = cpu.Enabled = timer.Enabled;
            UpdateTray();
        }
    }

    void Failed(string reason)
    {
        state.Text = "Envois suspendus : " + reason + ". Si nécessaire, révoquez l’association sur le portail.";
    }

    async Task Send(bool withdraw)
    {
        if (busy) return;
        timer.Stop();
        busy = true;
        start.Enabled = stop.Enabled = code.Enabled = cpu.Enabled = gpu.Enabled = false;
        state.Text = "Envoi en cours…";
        try
        {
            bool pairing = !File.Exists(Identity);
            string token = pairing ? code.Text.Trim() : LoadToken();
            string replacement = pairing ? NewToken() : null;
            if (pairing) Directory.CreateDirectory(Folder);
            int[] sample = withdraw ? null : await Task.Run(() => Probe());
            if (sample != null) hardware = sample;
            bool ok = await Task.Run(() => Report(token, replacement, sample));
            if (!ok)
            {
                if (!pairing) File.Delete(Identity);
                state.Text = "Association refusée, expirée ou révoquée. Créez un nouveau code sur le portail.";
                return;
            }
            if (pairing)
            {
                File.WriteAllBytes(Identity, ProtectedData.Protect(Encoding.ASCII.GetBytes(replacement), null, DataProtectionScope.CurrentUser));
                code.Clear();
            }
            if (!withdraw) timer.Start();
            state.Text = withdraw ? "Partage arrêté et capacités retirées." : "Partage actif · dernier envoi : " + DateTime.Now.ToShortTimeString();
        }
        catch (WebException ex) { if (ex.Response != null) ex.Response.Close(); Failed("service inaccessible ou refus de l’envoi"); }
        catch (IOException) { Failed("erreur de lecture ou écriture"); }
        catch (UnauthorizedAccessException) { Failed("accès local refusé"); }
        catch (CryptographicException) { Failed("protection Windows indisponible"); }
        catch (ManagementException) { Failed("détection matérielle impossible"); }
        catch (InvalidOperationException ex) { Failed(ex.Message); }
        finally
        {
            busy = false;
            code.Enabled = !File.Exists(Identity);
            start.Enabled = !timer.Enabled;
            gpu.Enabled = cpu.Enabled = timer.Enabled;
            stop.Enabled = !code.Enabled;
            UpdateTray();
        }
    }

    Client(bool background)
    {
        Text = "World Computing Network · 2.9.0-preview.2";
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(540, 665);
        AutoScroll = true;
        Font = new Font("Segoe UI", 10);
        BackColor = Color.FromArgb(22, 25, 31);
        ForeColor = Color.White;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        hardware = Probe();
        var info = new Label { Text = Summary(hardware) + "\nVRAM dédiée connue uniquement ; 0 peut signifier inconnue." };
        var help = new Label { Text = "Créez un code Windows dans Mes ordinateurs et collez-le ci-dessous au premier partage. Ne le communiquez à personne." };
        var consent = new Label { Text = "Partage : ces capacités et votre présence sont envoyées toutes les 5 min. Totaux publics même si vous êtes seul. La croix masque la fenêtre sans arrêter le partage. Menu près de l’horloge pour suspendre ou quitter." };
        var limits = new Label { Text = "GPU : 1,5 Mio de matrices, arrêt à 80 °C, délai cible 10 s. Envoi du résultat et du temps GPU. Aucun calcul automatique." };
        code.Enabled = !File.Exists(Identity);
        stop.Enabled = !code.Enabled;
        start.BackColor = Color.Firebrick;
        stop.BackColor = Color.DarkSlateGray;
        int y = 16;
        foreach (Control c in new Control[] { info, help, code, consent, start, stop, state, cpu, limits, gpu, progress })
        {
            c.SetBounds(20, y, 500, c == consent ? 80 : c == code ? 30 : c == state ? 64 : 45);
            Controls.Add(c);
            y += c.Height + 10;
        }
        start.Click += async delegate { await Send(false); };
        stop.Click += async delegate { await Send(true); };
        cpu.Click += async delegate { await Compute(false); };
        gpu.Click += async delegate { await Compute(true); };
        timer.Tick += async delegate { await Send(false); };
        SetupTray(background);
    }

    static int TestGpu()
    {
        using (var timeout = new System.Threading.CancellationTokenSource(10000))
        {
            try
            {
                int micros;
                string data = Gpu.Run(0, timeout.Token, out micros);
                Console.WriteLine("65536 FP32 OK, {0} us", micros);
                using (var sha = SHA256.Create()) Console.WriteLine(BitConverter.ToString(sha.ComputeHash(Convert.FromBase64String(data))).Replace("-", ""));
                return 0;
            }
            catch (InvalidOperationException ex) { Console.WriteLine(ex.Message); }
            catch (DllNotFoundException ex) { Console.WriteLine(ex.Message); }
            catch (EntryPointNotFoundException ex) { Console.WriteLine(ex.Message); }
            catch (OperationCanceledException) { Console.WriteLine("Délai dépassé."); }
            return 5;
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
        if (args.Length == 1 && args[0] == "--test-gpu") return TestGpu();
        if (args.Length == 1 && args[0] == "--test-cpu")
        {
            int[] expected = { 22044, 19494, 18700, 18260 };
            for (int i = 0; i < 4; i++)
            {
                int actual = CountPrimes(i, System.Threading.CancellationToken.None);
                Console.WriteLine(actual);
                if (actual != expected[i]) return 3;
            }
            try { CountPrimes(0, new System.Threading.CancellationToken(true)); }
            catch (OperationCanceledException) { return 0; }
            return 4;
        }
        if (args.Length == 1 && args[0] == "--diagnostic")
        {
            Console.WriteLine(Summary(Probe()));
            return 0;
        }
        bool created;
        using (var mutex = new System.Threading.Mutex(false, @"Local\WorldComputingNetwork.Public", out created))
        {
            if (!created) return 1;
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try
            {
                using (var client = new Client(args.Length == 1 && args[0] == "--tray"))
                    Application.Run(client);
            }
            catch (ManagementException ex) { MessageBox.Show(ex.Message); return 2; }
            catch (UnauthorizedAccessException ex) { MessageBox.Show(ex.Message); return 2; }
            catch (InvalidOperationException ex) { MessageBox.Show(ex.Message); return 2; }
        }
        return 0;
    }
}
