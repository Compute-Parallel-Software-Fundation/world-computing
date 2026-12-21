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

[assembly: System.Reflection.AssemblyVersion("2.3.0.0")]

sealed class Client : Form
{
    const string Endpoint = "https://xcskxczqvbpkureanrmc.supabase.co/rest/v1/rpc/windows_report";
    static readonly string Folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "WorldComputingNetwork");
    static readonly string Identity = Path.Combine(Folder, "device.bin");
    readonly TextBox code = new TextBox { UseSystemPasswordChar = true, MaxLength = 128 };
    readonly Button start = new Button { Text = "Activer le partage pour cette session" };
    readonly Button stop = new Button { Text = "Arrêter et retirer les capacités publiées" };
    readonly Label state = new Label { Text = "Hors ligne. Aucun envoi automatique." };
    readonly Timer timer = new Timer { Interval = 300000 };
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
        if (!Regex.IsMatch(token, @"\A[0-9a-f]{64}\z")) throw new InvalidOperationException("Code non valide.");
        string body = "{\"token\":\"" + token + "\"";
        if (replacement != null) body += ",\"replacement\":\"" + replacement + "\"";
        if (m != null) body += String.Format(",\"cores\":{0},\"cards\":{1},\"memory_gib\":{2},\"video_gib\":{3}", m[0], m[1], m[2], m[3]);
        byte[] bytes = Encoding.UTF8.GetBytes(body + "}");
        var request = (HttpWebRequest)WebRequest.Create(Endpoint);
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
            if (response.StatusCode != HttpStatusCode.OK || (result != "true" && result != "false"))
                throw new InvalidOperationException("Réponse inattendue du service.");
            return result == "true";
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
        start.Enabled = stop.Enabled = code.Enabled = false;
        state.Text = "Envoi en cours…";
        try
        {
            bool pairing = !File.Exists(Identity);
            string token = pairing ? code.Text.Trim() : LoadToken();
            string replacement = pairing ? NewToken() : null;
            if (pairing) Directory.CreateDirectory(Folder);
            bool ok = await Task.Run(() => Report(token, replacement, withdraw ? null : Probe()));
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
            stop.Enabled = !code.Enabled;
        }
    }

    Client()
    {
        Text = "World Computing Network · 2.3.0";
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(540, 445);
        Font = new Font("Segoe UI", 10);
        BackColor = Color.FromArgb(22, 25, 31);
        ForeColor = Color.White;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        var info = new Label { Text = Summary(Probe()) + "\nVRAM dédiée connue uniquement ; 0 peut signifier inconnue." };
        var help = new Label { Text = "Créez un code Windows dans Mes ordinateurs et collez-le ci-dessous au premier partage. Ne le communiquez à personne." };
        var consent = new Label { Text = "Activer envoie ces quatre valeurs et votre présence à Supabase toutes les 5 min. Les totaux sont publics, même si vous êtes seul. Fermer suspend les envois mais conserve les capacités. Aucun calcul." };
        code.Enabled = !File.Exists(Identity);
        stop.Enabled = !code.Enabled;
        start.BackColor = Color.Firebrick;
        stop.BackColor = Color.DarkSlateGray;
        int y = 16;
        foreach (Control c in new Control[] { info, help, code, consent, start, stop, state })
        {
            c.SetBounds(20, y, 500, c == consent ? 80 : c == code ? 30 : c == state ? 64 : 45);
            Controls.Add(c);
            y += c.Height + 10;
        }
        start.Click += async delegate { await Send(false); };
        stop.Click += async delegate { await Send(true); };
        timer.Tick += async delegate { await Send(false); };
        FormClosing += delegate(object sender, FormClosingEventArgs e) { if (busy && e.CloseReason == CloseReason.UserClosing) e.Cancel = true; };
    }

    [STAThread]
    static int Main(string[] args)
    {
        ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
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
            try { Application.Run(new Client()); }
            catch (ManagementException ex) { MessageBox.Show(ex.Message); return 2; }
            catch (UnauthorizedAccessException ex) { MessageBox.Show(ex.Message); return 2; }
            catch (InvalidOperationException ex) { MessageBox.Show(ex.Message); return 2; }
        }
        return 0;
    }
}
