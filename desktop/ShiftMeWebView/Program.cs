using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace ShiftMeWebView;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        // Production resolves only its adjacent engine and canonical user profile.
        // Fixture flags retain their separate hosted admission.
        bool background = args.Length == 1 && args[0] == "--background";
        if (args.Length == 1 && args[0] == "--remove-owned-startup")
        {
            try
            {
                string enginePath = Path.Combine(AppContext.BaseDirectory, "engine", "ShiftMeEngine.exe");
                if (!File.Exists(enginePath)) throw new InvalidOperationException();
                var start = new ProcessStartInfo(enginePath) { UseShellExecute = false, CreateNoWindow = true };
                start.ArgumentList.Add("--remove-owned-startup");
                using var process = Process.Start(start) ?? throw new InvalidOperationException();
                if (!process.WaitForExit(15000))
                {
                    process.Kill(entireProcessTree: true);
                    throw new TimeoutException();
                }
                Environment.ExitCode = process.ExitCode;
            }
            catch { Environment.ExitCode = 1; }
            return;
        }
        if (args.Length == 0 || background)
        {
            string? local = Environment.GetEnvironmentVariable("LOCALAPPDATA");
            string enginePath = Path.Combine(AppContext.BaseDirectory, "engine", "ShiftMeEngine.exe");
            if (String.IsNullOrWhiteSpace(local) || !Path.IsPathFullyQualified(local) || !File.Exists(enginePath))
            {
                Environment.ExitCode = 1;
                return;
            }
            ApplicationConfiguration.Initialize();
            using var productionWindow = new Dashboard(enginePath, Path.Combine(local, "ShiftMe"),
                true, false, production: true, background: background);
            Application.Run(productionWindow);
            return;
        }
        if (args.Length != 3 || args[0] is not ("--fixture" or "--fixture-mutations" or "--fixture-scheduler")) return;
        bool scheduler = args[0] == "--fixture-scheduler";
        bool mutations = scheduler || args[0] == "--fixture-mutations";
        if (mutations && (Environment.GetEnvironmentVariable("GITHUB_ACTIONS") != "true" ||
            Environment.GetEnvironmentVariable("RUNNER_ENVIRONMENT") != "github-hosted")) return;
        string engine = Path.GetFullPath(args[1]);
        string profile = Path.GetFullPath(args[2]);
        if (!File.Exists(engine) || Path.GetFileName(engine) != "ShiftMeEngine.exe" || !Directory.Exists(profile)) return;
        ApplicationConfiguration.Initialize();
        using var window = new Dashboard(engine, profile, mutations, scheduler);
        Application.Run(window);
    }
}

internal sealed class Dashboard : Form
{
    private const string Origin = "https://shiftme.local/index.html";
    private const int MaxRequest = 4096;
    private const int MaxResponse = 4 * 1024 * 1024;
    private readonly WebView2 web = new() { Dock = DockStyle.Fill,
        DefaultBackgroundColor = Color.FromArgb(7, 9, 20) };
    private readonly string engine, profile;
    private NativeStartupSurface? splash;
    private int splashPaints, splashDismissals;
    private readonly bool mutations, scheduler, production, background;
    private EventWaitHandle? activationEvent;
    private readonly System.Windows.Forms.Timer activationTimer = new() { Interval = 250 };
    private bool activationRequested, recoveryCommit;
    private int resumeRequests, pauseRequests, nativeBatches, scheduledApplications;
    private bool nativeBusy, browserWaiting, sessionNotifications, trayPending;
    private NotifyIcon? tray;
    private ContextMenuStrip? trayMenu;
    private Icon? trayIcon;
    private ToolStripMenuItem? trayHide, trayOpen, trayPause;
    private int trayHidden, trayRestored, trayPauseRequests;
    private bool trayPauseConfirmed;
    [DllImport("user32.dll")]
    private static extern bool DestroyIcon(IntPtr icon);
    private readonly HashSet<string> nativeEvents = new();
    private readonly System.Windows.Forms.Timer nativeTimer = new() { Interval = 250 };
    private const int NativeRequestId = int.MaxValue;
    [DllImport("wtsapi32.dll", SetLastError=true)]
    private static extern bool WTSRegisterSessionNotification(IntPtr hwnd, int flags);
    [DllImport("wtsapi32.dll", SetLastError=true)]
    private static extern bool WTSUnRegisterSessionNotification(IntPtr hwnd);
    [DllImport("user32.dll", SetLastError=true)]
    private static extern bool PostMessage(IntPtr hwnd, uint msg, IntPtr wParam, IntPtr lParam);
    private string? scheduledPhase;
    private Process? worker;
    private CoreWebView2Environment? environment;
    private readonly TaskCompletionSource browserExited = new(TaskCreationOptions.RunContinuationsAsynchronously);
    private bool closing;
    private bool busy, stopped, ready;
    private int stateRequests, previewRequests, navigations, saveRequests, auditionRequests;

    internal Dashboard(string engine, string profile, bool mutations, bool scheduler, bool production = false, bool background = false)
    {
        this.engine = engine;
        this.profile = profile;
        this.mutations = mutations;
        this.scheduler = scheduler;
        this.production = production;
        this.background = background;
        AutoScaleDimensions = new SizeF(96, 96);
        AutoScaleMode = AutoScaleMode.Dpi;
        Text = "ShiftMe — WebView2 preparación";
        StartPosition = FormStartPosition.CenterScreen;
        MinimumSize = new Size(680, 620);
        ClientSize = new Size(824, 680);
        BackColor = Color.FromArgb(7, 9, 20);
        Controls.Add(web);
        if (!background)
        {
            splash = new NativeStartupSurface();
            Controls.Add(splash);
            splash.BringToFront();
        }
        nativeTimer.Tick += async (_, _) => await DispatchNativeAsync();
        activationTimer.Tick += (_, _) => PollActivation();
        if (background) WindowState = FormWindowState.Minimized;
        Shown += async (_, _) => await InitializeAsync();
    }

    private void PollActivation()
    {
        if (closing || activationEvent is null) return;
        if (activationEvent.WaitOne(0))
        {
            activationRequested = true;
            if (ready) RestoreFromTray();
        }
    }

    private void DismissSplash()
    {
        if (splash is null) return;
        splashPaints = splash.PaintCount;
        Controls.Remove(splash);
        splash.Dispose();
        splash = null;
        splashDismissals++;
    }

    private async Task InitializeAsync()
    {
        try
        {
            splash?.Refresh();
            if (production)
            {
                StartEngine();
                string? name = await AdmitProductionAsync();
                if (closing) return;
                if (name is null)
                {
                    Close();
                    return;
                }
                const string prefix = @"Local\MichelLab.ShiftMe.Show.";
                if (!name.StartsWith(prefix, StringComparison.Ordinal) || name.Length != prefix.Length + 64 ||
                    !name[prefix.Length..].All(Uri.IsHexDigit)) throw new InvalidDataException();
                activationEvent = EventWaitHandle.OpenExisting(name);
                activationTimer.Start();
            }
            var env = await CoreWebView2Environment.CreateAsync(
                userDataFolder: Path.Combine(profile, production ? "webview" : "webview-fixture"));
            environment = env;
            env.BrowserProcessExited += (_, _) => browserExited.TrySetResult();
            await web.EnsureCoreWebView2Async(env);
            if (stopped) return;
            var core = web.CoreWebView2;
            web.ZoomFactor = 1.0;
            splash?.BringToFront();
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.IsZoomControlEnabled = false;
            core.SetVirtualHostNameToFolderMapping("shiftme.local",
                Path.Combine(AppContext.BaseDirectory, "frontend"), CoreWebView2HostResourceAccessKind.DenyCors);
            core.NavigationStarting += (_, e) => {
                if (!String.Equals(e.Uri, Origin, StringComparison.Ordinal)) e.Cancel = true;
                else navigations++;
            };
            core.FrameNavigationStarting += (_, e) => e.Cancel = true;
            core.NewWindowRequested += (_, e) => e.Handled = true;
            core.PermissionRequested += (_, e) => e.State = CoreWebView2PermissionState.Deny;
            core.DownloadStarting += (_, e) => e.Cancel = true;
            core.WebMessageReceived += Receive;
            core.ProcessFailed += (_, _) => {
                ready = false;
                DismissSplash();
                Text = "ShiftMe — WebView2 error";
            };
            if (!production) StartEngine();
            if (mutations) sessionNotifications = WTSRegisterSessionNotification(Handle, 0);
            core.Navigate(Origin);
        }
        catch
        {
            if (!stopped && !closing)
            {
                DismissSplash();
                Text = "ShiftMe — WebView2 error";
                if (production)
                {
                    StopWorker();
                    RestoreFromTray();
                    MessageBox.Show(this, "No se inició ShiftMe. Verifica el perfil o el entorno de ejecución. No se restablecieron tus datos.", "ShiftMe", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    Environment.ExitCode = 1;
                    Close();
                }
            }
        }
    }

    private async Task<string?> AdmitProductionAsync()
    {
        var process = worker ?? throw new InvalidOperationException("Engine unavailable");
        string? line = await process.StandardOutput.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(45));
        if (closing) return null;
        if (line is null || line.Length > MaxResponse) throw new InvalidDataException();
        using var first = JsonDocument.Parse(line);
        string? admission = first.RootElement.GetProperty("admission").GetString();
        if (admission == "reviewing")
        {
            Text = "ShiftMe — comprobando recuperación";
            RestoreFromTray();
            // Read-only discovery may scan large verified archives. Closing the
            // form is still allowed; no mutation has been confirmed.
            line = await process.StandardOutput.ReadLineAsync();
            if (closing) return null;
            if (line is null || line.Length > MaxResponse) throw new InvalidDataException();
            using var review = JsonDocument.Parse(line);
            if (review.RootElement.GetProperty("admission").GetString() != "recovery")
                throw new InvalidOperationException("No verified recovery");
            var choices = review.RootElement.GetProperty("choices");
            if (choices.ValueKind != JsonValueKind.Array || choices.GetArrayLength() > 35)
                throw new InvalidDataException();
            int? chosen = null;
            foreach (var item in choices.EnumerateArray())
            {
                int id = item.GetProperty("id").GetInt32();
                string kind = item.GetProperty("kind").GetString() ?? "";
                string label = item.GetProperty("label").GetString() ?? "";
                string theme = item.GetProperty("theme").GetString() ?? "";
                string times = String.Join(", ", item.GetProperty("times").EnumerateArray().Select(x => x.GetString()));
                int count = item.GetProperty("count").GetInt32();
                string description = kind switch {
                    "repair" => $"Reparar {count} imágenes derivadas de la colección activa.",
                    "settings" => "Restaurar preferencias históricas verificadas.",
                    "library" => $"Restaurar generación verificada de {count} colecciones.",
                    _ => throw new InvalidDataException()
                };
                var answer = MessageBox.Show(this,
                    $"{description}\n{label}\nTema: {theme}\nHorarios: {times}\n\nSe conservarán los originales y la automatización quedará pausada. ¿Confirmar esta opción?",
                    "ShiftMe — Recuperación explícita", MessageBoxButtons.YesNoCancel,
                    MessageBoxIcon.Question, MessageBoxDefaultButton.Button2);
                if (answer == DialogResult.Cancel) break;
                if (answer == DialogResult.Yes) { chosen = id; break; }
            }
            if (closing) return null;
            if (chosen is null)
            {
                await process.StandardInput.WriteLineAsync(JsonSerializer.Serialize(new { op = "cancel" }));
                await process.StandardInput.FlushAsync();
                string? acknowledgement = await process.StandardOutput.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(15));
                if (acknowledgement is null) throw new InvalidDataException();
                using var cancelled = JsonDocument.Parse(acknowledgement);
                if (cancelled.RootElement.GetProperty("admission").GetString() != "cancelled")
                    throw new InvalidDataException();
                return null;
            }
            // Confirmed writes are noncancellable. Never kill the owner because
            // a large, already-authorized restoration takes longer than a UI RPC.
            recoveryCommit = true;
            Text = "ShiftMe — restaurando perfil confirmado";
            try
            {
                await process.StandardInput.WriteLineAsync(JsonSerializer.Serialize(new { op = "recover", id = chosen.Value }));
                await process.StandardInput.FlushAsync();
                line = await process.StandardOutput.ReadLineAsync();
            }
            finally { recoveryCommit = false; }
            if (line is null || line.Length > MaxResponse) throw new InvalidDataException();
            using var result = JsonDocument.Parse(line);
            if (result.RootElement.GetProperty("admission").GetString() != "owner")
                throw new InvalidOperationException("Recovery did not complete");
            activationRequested = true;
            return result.RootElement.GetProperty("activation").GetString();
        }
        if (admission == "existing") return null;
        if (admission != "owner") throw new InvalidOperationException("Profile requires review");
        return first.RootElement.GetProperty("activation").GetString()
            ?? throw new InvalidDataException();
    }

    private void StartEngine()
    {
        var start = new ProcessStartInfo(engine) {
            UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true,
            RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8,
            WorkingDirectory = AppContext.BaseDirectory
        };
        if (production)
        {
            start.ArgumentList.Add("--production");
            if (background) start.ArgumentList.Add("--background");
        }
        else
        {
            start.ArgumentList.Add("--profile");
            start.ArgumentList.Add(profile);
            if (mutations) start.ArgumentList.Add("--exercise-mutations");
        }
        worker = Process.Start(start) ?? throw new InvalidOperationException("Engine unavailable");
        worker.ErrorDataReceived += (_, _) => { };
        worker.BeginErrorReadLine();
    }

    private async void Receive(object? sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        if (stopped || closing || !String.Equals(e.Source, Origin, StringComparison.Ordinal)) return;
        string json = e.WebMessageAsJson;
        if (Encoding.UTF8.GetByteCount(json) > MaxRequest - 1) return;
        int id;
        string? operation;
        try
        {
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;
            id = root.GetProperty("id").GetInt32();
            operation = root.GetProperty("op").GetString();
            if (id < 0 || id == NativeRequestId) return;
        }
        catch (Exception) { return; }
        if (operation == "startup_error")
        {
            if (!ready) { DismissSplash(); Text = "ShiftMe — WebView2 error"; }
            return;
        }
        if (operation == "ready")
        {
            if (!busy && worker is { HasExited: false } && !ready)
            {
                DismissSplash();
                ready = true;
                Text = "ShiftMe — WebView2 listo";
                if (mutations) InitializeTray();
                if (production)
                {
                    if (background && !activationRequested && tray is { Visible: true }) HideToTray();
                    else RestoreFromTray();
                }
                else if (scheduler) _ = ExerciseSchedulerUiAsync();
                else if (mutations) _ = ExerciseMutationUiAsync();
            }
            return;
        }
        if (operation == "open_releases")
        {
            try
            {
                using var doc = JsonDocument.Parse(json);
                if (!production || doc.RootElement.EnumerateObject().Count() != 2)
                    throw new InvalidDataException();
                if (Process.Start(new ProcessStartInfo("https://github.com/michels-lab/ShiftMe/releases") { UseShellExecute = true }) is null)
                    throw new InvalidOperationException();
                Reply(JsonSerializer.Serialize(new { id, ok = true, data = new { opened = true } }));
            }
            catch { Reply(JsonSerializer.Serialize(new { id, ok = false, error = "No se pudieron abrir las publicaciones oficiales." })); }
            return;
        }
        if (operation == "contact")
        {
            try
            {
                using var doc = JsonDocument.Parse(json);
                var root = doc.RootElement;
                if (root.EnumerateObject().Count() != 3) throw new InvalidDataException();
                OpenContact(root.GetProperty("network").GetString());
                Reply(JsonSerializer.Serialize(new { id, ok = true, data = new { opened = true } }));
            }
            catch
            {
                Reply(JsonSerializer.Serialize(new { id, ok = false, error = "No se pudo abrir el perfil oficial." }));
            }
            return;
        }
        if (nativeBusy || trayPending)
        {
            browserWaiting = true;
            // Browser commands retain their single-flight lane; a short native
            // notification is not a reason to reject the user's operation.
            var deadline = Stopwatch.StartNew();
            while ((nativeBusy || trayPending) && !closing && deadline.Elapsed < TimeSpan.FromSeconds(45))
                await Task.Delay(15);
            browserWaiting = false;
        }
        if (closing || nativeBusy || trayPending || busy || worker is null || worker.HasExited || (operation is not ("state" or "preview") && !(mutations && operation is ("save" or "audition" or "status" or "pause" or "resume")) && !(production && operation is ("startup_set" or "update_start" or "update_status" or "update_consent")) && !(mutations && operation is ("draft_begin" or "draft_pick" or "draft_clear" or "draft_swap" or "draft_batch" or "draft_undo" or "draft_cancel" or "draft_commit" or "collection_review" or "collection_commit" or "collection_cancel" or "collection_export" or "backup_export" or "backup_verify" or "backup_review" or "backup_restore" or "included_review"))))
        {
            Reply(JsonSerializer.Serialize(new { id, ok = false, error = "Solicitud no disponible." }));
            return;
        }
        busy = true;
        switch (operation) {
            case "state": stateRequests++; break;
            case "preview": previewRequests++; break;
            case "save": saveRequests++; break;
            case "audition": auditionRequests++; break;
            case "resume": resumeRequests++; break;
            case "pause": pauseRequests++; break;
        }
        try
        {
            if (operation == "draft_pick")
            {
                using var doc = JsonDocument.Parse(json);
                var root = doc.RootElement;
                string? phase = root.GetProperty("phase").GetString();
                if (root.EnumerateObject().Count() != 3 || phase is not ("midnight" or "dawn" or "day" or "noon" or "dusk" or "night"))
                {
                    Reply(JsonSerializer.Serialize(new { id, ok = false, error = "Fase inválida." }));
                    return;
                }
                using var picker = new OpenFileDialog { Title = "Elegir imagen para la fase",
                    Filter = "Imágenes (*.jpg;*.jpeg;*.png;*.bmp)|*.jpg;*.jpeg;*.png;*.bmp",
                    CheckFileExists = true, Multiselect = false, RestoreDirectory = true };
                if (picker.ShowDialog(this) != DialogResult.OK)
                {
                    Reply(JsonSerializer.Serialize(new { id, ok = true, data = new { cancelled = true } }));
                    return;
                }
                if (closing) return;
                json = JsonSerializer.Serialize(new { id, op = operation, phase, path = picker.FileName });
                if (Encoding.UTF8.GetByteCount(json) > MaxRequest - 1)
                {
                    Reply(JsonSerializer.Serialize(new { id, ok = false, error = "Ruta demasiado larga." }));
                    return;
                }
            }
            if (operation == "draft_batch")
            {
                using var doc = JsonDocument.Parse(json);
                if (doc.RootElement.EnumerateObject().Count() != 2)
                    throw new InvalidDataException("Unexpected batch arguments");
                var assignment = NativeBatchAssignment.Choose(this);
                if (assignment is null)
                {
                    Reply(JsonSerializer.Serialize(new { id, ok = true, data = new { cancelled = true } }));
                    return;
                }
                if (closing) return;
                json = JsonSerializer.Serialize(new { id, op = operation, assignment });
                if (Encoding.UTF8.GetByteCount(json) > MaxRequest - 1)
                {
                    Reply(JsonSerializer.Serialize(new { id, ok = false, error = "Las rutas seleccionadas son demasiado largas." }));
                    return;
                }
            }
            if (operation is "collection_review" or "collection_export" or "backup_export" or "backup_verify" or "backup_review")
            {
                using var doc = JsonDocument.Parse(json);
                var root = doc.RootElement;
                bool collection = operation == "collection_export";
                string? theme = null;
                if (root.EnumerateObject().Count() != (collection ? 3 : 2) ||
                    (collection && (!root.TryGetProperty("theme", out var selected) || selected.ValueKind != JsonValueKind.String)))
                {
                    Reply(JsonSerializer.Serialize(new { id, ok = false, error = "Selección inválida." }));
                    return;
                }
                if (collection) theme = root.GetProperty("theme").GetString();
                bool export = operation is "collection_export" or "backup_export";
                string extension = collection ? "shiftme" : "shiftmelibrary";
                using FileDialog picker = export
                    ? new SaveFileDialog { Filter = $"ShiftMe (*.{extension})|*.{extension}", DefaultExt = extension, AddExtension = true, OverwritePrompt = true }
                    : new OpenFileDialog { Filter = operation == "collection_review" ? "Colecciones ShiftMe (*.shiftme;*.zip)|*.shiftme;*.zip" : "Respaldo ShiftMe (*.shiftmelibrary)|*.shiftmelibrary", CheckFileExists = true, Multiselect = false };
                picker.RestoreDirectory = true;
                if (picker.ShowDialog(this) != DialogResult.OK)
                {
                    Reply(JsonSerializer.Serialize(new { id, ok = true, data = new { cancelled = true } }));
                    return;
                }
                if (closing) return;
                json = collection ? JsonSerializer.Serialize(new { id, op = operation, theme, path = picker.FileName })
                                  : JsonSerializer.Serialize(new { id, op = operation, path = picker.FileName });
                if (Encoding.UTF8.GetByteCount(json) > MaxRequest - 1)
                {
                    Reply(JsonSerializer.Serialize(new { id, ok = false, error = "Ruta demasiado larga." }));
                    return;
                }
            }
            // Archive operations may take longer than a preview RPC. Keep the
            // serialized owner alive until it acknowledges the exact operation.
            bool archiveOperation = operation is "draft_batch" or "draft_commit" or "collection_review" or "collection_commit" or "collection_export" or "backup_export" or "backup_verify" or "backup_review" or "backup_restore" or "included_review";
            if (archiveOperation) recoveryCommit = true;
            await worker.StandardInput.WriteLineAsync(json);
            await worker.StandardInput.FlushAsync();
            string? response = archiveOperation
                ? await worker.StandardOutput.ReadLineAsync()
                : await worker.StandardOutput.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(45));
            if (response is null || response.Length > MaxResponse) throw new InvalidDataException();
            using var parsed = JsonDocument.Parse(response);
            if (parsed.RootElement.GetProperty("id").GetInt32() != id) throw new InvalidDataException();
            Reply(response);
        }
        catch
        {
            StopWorker();
            Reply(JsonSerializer.Serialize(new { id, ok = false, error = "Motor no disponible. Reinicia la validación." }));
        }
        finally { recoveryCommit = false; busy = false; }
    }

    protected override void WndProc(ref Message m)
    {
        string? evt = m.Msg switch {
            0x007E => "display-change",
            0x0218 when m.WParam.ToInt64() is 0x0007 or 0x0012 => "system-resume",
            0x02B1 when m.WParam.ToInt64() == 0x0008 => "session-unlock",
            _ => null
        };
        if (evt is not null && mutations && ready && !closing)
        {
            nativeEvents.Add(evt);
            if (!nativeTimer.Enabled) nativeTimer.Start();
        }
        base.WndProc(ref m);
    }

    private async Task DispatchNativeAsync()
    {
        if (closing || stopped || nativeEvents.Count == 0) { nativeTimer.Stop(); return; }
        if (busy || nativeBusy || browserWaiting || trayPending) return;
        if (worker is null || worker.HasExited) { nativeTimer.Stop(); return; }
        nativeTimer.Stop();
        string[] events = nativeEvents.OrderBy(x => x, StringComparer.Ordinal).ToArray();
        nativeEvents.Clear();
        nativeBusy = true;
        try
        {
            string request = JsonSerializer.Serialize(new { id = NativeRequestId, op = "native_reconcile", events });
            await worker.StandardInput.WriteLineAsync(request);
            await worker.StandardInput.FlushAsync();
            string? response = await worker.StandardOutput.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(45));
            if (response is null || response.Length > MaxResponse) throw new InvalidDataException();
            using var doc = JsonDocument.Parse(response);
            if (doc.RootElement.GetProperty("id").GetInt32() != NativeRequestId ||
                !doc.RootElement.GetProperty("ok").GetBoolean()) throw new InvalidDataException();
            nativeBatches++;
        }
        catch
        {
            ready = false;
            Text = "ShiftMe — WebView2 error de reconciliación";
            StopWorker();
        }
        finally
        {
            nativeBusy = false;
            if (!closing && nativeEvents.Count != 0) nativeTimer.Start();
        }
    }

    // Native tray commands never depend on the renderer or reload its document.
    // Hide is available from the shell menu itself; normal minimize stays normal.
    private void InitializeTray()
    {
        try
        {
            using var bitmap = new Bitmap(Path.Combine(AppContext.BaseDirectory,
                "frontend", "branding", "horizon.png"));
            using var scaled = new Bitmap(bitmap, new Size(32, 32));
            IntPtr handle = scaled.GetHicon();
            try { trayIcon = (Icon)Icon.FromHandle(handle).Clone(); }
            finally { DestroyIcon(handle); }
            trayMenu = new ContextMenuStrip();
            trayOpen = new ToolStripMenuItem("Abrir ShiftMe", null, (_, _) => RestoreFromTray());
            trayHide = new ToolStripMenuItem("Ocultar en bandeja", null, (_, _) => HideToTray());
            trayPause = new ToolStripMenuItem("Pausar horario", null, async (_, _) => await TrayAutomationAsync("pause"));
            var resume = new ToolStripMenuItem("Activar horario", null, async (_, _) => await TrayAutomationAsync("resume"));
            var exit = new ToolStripMenuItem("Salir", null, (_, _) => Close());
            trayMenu.Items.AddRange(new ToolStripItem[] { trayOpen, trayHide, trayPause, resume,
                new ToolStripSeparator(), exit });
            trayMenu.Opening += (_, _) => {
                trayHide.Enabled = Visible && ready && !closing;
                trayOpen.Enabled = !closing;
                trayPause.Enabled = resume.Enabled = ready && !closing && !trayPending;
            };
            tray = new NotifyIcon { Icon = trayIcon, Text = "ShiftMe", ContextMenuStrip = trayMenu };
            tray.DoubleClick += (_, _) => RestoreFromTray();
            tray.Visible = true;
        }
        catch
        {
            DisposeTray();
            // The visible dashboard remains available if tray setup fails.
        }
    }

    private void HideToTray()
    {
        if (!ready || closing || tray is not { Visible: true } || !Visible) return;
        Hide();
        trayHidden++;
    }

    private void RestoreFromTray()
    {
        if (closing || stopped) return;
        bool wasHidden = !Visible;
        if (wasHidden) Show();
        if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
        Activate();
        if (wasHidden && Visible) trayRestored++;
    }

    private void DisposeTray()
    {
        if (tray is not null)
        {
            tray.Visible = false;
            tray.Dispose();
            tray = null;
        }
        trayMenu?.Dispose();
        trayMenu = null;
        trayIcon?.Dispose();
        trayIcon = null;
    }

    private async Task TrayAutomationAsync(string operation)
    {
        if (!ready || closing || stopped || trayPending || !mutations) return;
        trayPending = true;
        try
        {
            // Give the native user command precedence over new renderer polls,
            // but never interleave bytes with an already-started transaction.
            var deadline = Stopwatch.StartNew();
            while ((busy || nativeBusy) && !closing && deadline.Elapsed < TimeSpan.FromSeconds(45))
                await Task.Delay(15);
            if (closing) return;
            if (busy || nativeBusy || worker is null || worker.HasExited)
                throw new InvalidOperationException("Engine unavailable");
            string request = JsonSerializer.Serialize(new { id = NativeRequestId, op = operation });
            await worker.StandardInput.WriteLineAsync(request);
            await worker.StandardInput.FlushAsync();
            string? response = await worker.StandardOutput.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(45));
            if (response is null || response.Length > MaxResponse) throw new InvalidDataException();
            using var doc = JsonDocument.Parse(response);
            var result = doc.RootElement;
            if (result.GetProperty("id").GetInt32() != NativeRequestId) throw new InvalidDataException();
            if (!result.GetProperty("ok").GetBoolean())
            {
                RestoreFromTray();
                tray?.ShowBalloonTip(3000, "ShiftMe", "No se confirmó el cambio de horario.", ToolTipIcon.Warning);
                return;
            }
            var data = result.GetProperty("data");
            bool automatic = data.GetProperty("settings").GetProperty("automatic").GetBoolean();
            string? state = data.GetProperty("state").GetString();
            bool confirmed = operation == "pause" ? !automatic && state == "paused" :
                automatic && state == "resumed";
            if (operation == "pause")
            {
                pauseRequests++;
                trayPauseRequests++;
                trayPauseConfirmed = confirmed;
            }
            else resumeRequests++;
            if (!confirmed)
            {
                RestoreFromTray();
                tray?.ShowBalloonTip(3000, "ShiftMe", "El cambio de horario requiere revisión.", ToolTipIcon.Warning);
            }
        }
        catch
        {
            ready = false;
            // If another request is still in flight, let its owner finish;
            // never dispose its process from a competing timeout.
            if (!busy && !nativeBusy) StopWorker();
            RestoreFromTray();
            Text = "ShiftMe — error de bandeja";
        }
        finally { trayPending = false; }
    }

    private static void OpenContact(string? key)
    {
        string? host = key switch {
            "instagram" => "www.instagram.com", "facebook" => "www.facebook.com",
            "linkedin" => "www.linkedin.com", "github" => "github.com", _ => null
        };
        if (host is null && key != "email") throw new InvalidDataException();
        using var data = JsonDocument.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory,
            "frontend", "branding", "developer-profile.json")));
        string target = data.RootElement.GetProperty(key!).GetString() ?? throw new InvalidDataException();
        if (key == "email")
        {
            if (target.IndexOfAny(new[] {'?', '#', '\r', '\n', ':'}) >= 0 ||
                !System.Net.Mail.MailAddress.TryCreate(target, out var address) ||
                address.Address != target) throw new InvalidDataException();
            target = "mailto:" + target;
        }
        else
        {
            if (!Uri.TryCreate(target, UriKind.Absolute, out var uri) || uri.Scheme != Uri.UriSchemeHttps ||
                uri.Host != host || !uri.IsDefaultPort || uri.UserInfo.Length != 0 ||
                uri.Query.Length != 0 || uri.Fragment.Length != 0) throw new InvalidDataException();
        }
        if (Process.Start(new ProcessStartInfo(target) { UseShellExecute = true }) is null)
            throw new InvalidOperationException("Contact unavailable");
    }

    // Internal CI exercise: dispatch fixed DOM interactions through the
    // actual frontend handlers. No generic script/RPC from external callers.
    private async Task ExerciseMutationUiAsync()
    {
        try
        {
            var core = web.CoreWebView2;
            await core.ExecuteScriptAsync("document.querySelector('[data-page=schedule]').click(); document.querySelector('#time-dawn').value='05:00'; document.querySelector('#save').click();");
            await WaitForScriptAsync("document.querySelector('#status').dataset.result === 'saved'");
            await core.ExecuteScriptAsync("document.querySelector('[data-page=home]').click(); document.querySelector('[data-phase=night]').click();");
            await WaitForScriptAsync("!document.querySelector('#audition').disabled && document.querySelector('#preview').dataset.phase === 'night'");
            await core.ExecuteScriptAsync("document.querySelector('#audition').click()");
            await WaitForScriptAsync("document.querySelector('#status').dataset.result === 'applied'");
            await WaitForScriptAsync("document.querySelector('#automation-state').dataset.backup === 'verified'");
            Text = "ShiftMe — WebView2 acciones verificadas";
        }
        catch { if (!closing) Text = "ShiftMe — WebView2 error de acciones"; }
    }

    private async Task ExerciseSchedulerUiAsync()
    {
        try
        {
            var core = web.CoreWebView2;
            await CaptureAboutAsync(core);
            await core.ExecuteScriptAsync("document.querySelector('[data-page=library]').click(); const q=document.querySelector('#library-search'); q.value='Horario fixture'; q.dispatchEvent(new Event('input'));");
            await WaitForScriptAsync("document.querySelectorAll('#collections button:not([hidden])').length === 1");
            await core.ExecuteScriptAsync("document.querySelector('#library-search').value='no-result-fixture'; document.querySelector('#library-search').dispatchEvent(new Event('input'));");
            await WaitForScriptAsync("document.querySelectorAll('#collections button:not([hidden])').length === 0");
            await core.ExecuteScriptAsync("document.querySelector('#library-search').value=''; document.querySelector('#library-search').dispatchEvent(new Event('input')); document.querySelector('#draft-duplicate').click()");
            await WaitForScriptAsync("!document.querySelector('#draft-editor').hidden && document.querySelectorAll('#draft-images img').length === 6 && !document.querySelector('#draft-save').disabled");
            await core.ExecuteScriptAsync("document.querySelector('#draft-images .draft-slot button:last-child').click()");
            await WaitForScriptAsync("document.querySelectorAll('#draft-images img').length === 5 && !document.querySelector('#draft-undo').disabled");
            await core.ExecuteScriptAsync("document.querySelector('#draft-undo').click()");
            await WaitForScriptAsync("document.querySelectorAll('#draft-images img').length === 6 && document.querySelector('#draft-undo').disabled");
            await core.ExecuteScriptAsync("document.querySelector('#draft-cancel').click()");
            await WaitForScriptAsync("document.querySelector('#draft-editor').hidden && !document.querySelector('#draft-duplicate').disabled");
            await core.ExecuteScriptAsync("document.querySelector('[data-page=schedule]').click()");
            await WaitForScriptAsync("Array.from(document.querySelectorAll('#times small')).length === 6 && Array.from(document.querySelectorAll('#times small')).every(x=>x.textContent === '4 h 00 min')");
            await core.ExecuteScriptAsync("document.querySelector('#preset-default').click()");
            await WaitForScriptAsync("document.querySelector('#time-dawn').value==='06:00' && document.querySelector('#automation-toggle').disabled && [...document.querySelectorAll('#timeline .timeline-segment')].reduce((n,e)=>n+Number(e.dataset.minutes),0)===1440");
            await core.ExecuteScriptAsync("document.querySelector('#preset-reset').click()");
            await WaitForScriptAsync("!document.querySelector('#automation-toggle').disabled && Array.from(document.querySelectorAll('#times small')).every(x=>x.textContent === '4 h 00 min')");
            await core.ExecuteScriptAsync("document.querySelector('#automation-toggle').click();");
            await WaitForScriptAsync("document.querySelector('#automation-state').dataset.automatic === 'true' && document.querySelector('#automation-state').dataset.busy === 'false' && !!document.querySelector('#automation-state').dataset.phase");
            await WaitForScriptAsync("document.querySelector('#automation-state').dataset.backup === 'verified'");
            // Exercise the real WinForms message route, not a renderer RPC.
            // These are synthetic native notifications, not physical power or
            // monitor events. One debounced batch must reapply while active.
            var screen = Screen.PrimaryScreen?.Bounds ?? new Rectangle(0, 0, 1280, 720);
            var resolution = new IntPtr((screen.Height << 16) | (screen.Width & 0xffff));
            if (!PostMessage(Handle, 0x007E, new IntPtr(32), resolution) ||
                !PostMessage(Handle, 0x0218, new IntPtr(0x0012), IntPtr.Zero) ||
                !PostMessage(Handle, 0x02B1, new IntPtr(0x0008), IntPtr.Zero))
                throw new InvalidOperationException("Native fixture messages unavailable");
            await WaitForScriptAsync("Number(document.querySelector('#automation-state').dataset.applications)>=2 && Number(document.querySelector('#automation-state').dataset.reconciliations)>=1 && document.querySelector('#automation-state').dataset.busy === 'false'");
            scheduledApplications = JsonSerializer.Deserialize<int>(await core.ExecuteScriptAsync("Number(document.querySelector('#automation-state').dataset.applications)"));
            scheduledPhase = JsonSerializer.Deserialize<string>(await core.ExecuteScriptAsync("document.querySelector('#automation-state').dataset.phase"));
            // Exercise the same native menu callbacks used by the shell.
            // Pause must be durably acknowledged even with the window hidden.
            if (tray is not { Visible: true } || trayHide is null || trayPause is null || trayOpen is null)
                throw new InvalidOperationException("Native tray unavailable");
            int priorNavigations = navigations, priorPreviews = previewRequests;
            trayHide.PerformClick();
            if (Visible || trayHidden != 1) throw new InvalidOperationException("Tray hide failed");
            trayPause.PerformClick();
            var pauseDeadline = Stopwatch.StartNew();
            while (!trayPauseConfirmed && !closing && pauseDeadline.Elapsed < TimeSpan.FromSeconds(50))
                await Task.Delay(30);
            if (!trayPauseConfirmed || Visible || trayPauseRequests != 1)
                throw new InvalidOperationException("Hidden native pause not confirmed");
            trayOpen.PerformClick();
            if (!Visible || trayRestored != 1 || navigations != priorNavigations || previewRequests != priorPreviews)
                throw new InvalidOperationException("Tray restore recreated the dashboard");
            await WaitForScriptAsync("document.querySelector('#automation-state').dataset.automatic === 'false' && document.querySelector('#automation-state').dataset.busy === 'false'");
            await WaitForScriptAsync("document.querySelector('#automation-state').dataset.backup === 'verified'");
            Text = "ShiftMe — WebView2 programación verificada";
        }
        catch { if (!closing) Text = "ShiftMe — WebView2 error de programación"; }
    }

    private async Task CaptureAboutAsync(CoreWebView2 core)
    {
        await core.ExecuteScriptAsync("document.querySelector('#about-action').click()");
        foreach (var size in new[] { new Size(824, 680), new Size(680, 620) })
        {
            ClientSize = size;
            await WaitForScriptAsync($"Math.abs(innerWidth*devicePixelRatio-{web.ClientSize.Width}) <= 6 && Math.abs(innerHeight*devicePixelRatio-{web.ClientSize.Height}) <= 6");
            await WaitForScriptAsync("(() => {const region=document.querySelector('#about').getBoundingClientRect();const nodes=[document.querySelector('#about-action'),...document.querySelectorAll('#about .about-product img,#about .about-pair img,#about .about-pair strong,#about .about-pair small,#contacts button,#contacts img')];return nodes.length===18 && nodes.every(e=>{const r=e.getBoundingClientRect();const inside=e.id==='about-action'||(r.top>=region.top&&r.bottom<=region.bottom);return inside&&r.width>0&&r.height>0&&r.left>=0&&r.top>=0&&r.right<=innerWidth&&r.bottom<=innerHeight&&(!(e instanceof HTMLImageElement)||e.naturalWidth>0)&&(!(e instanceof HTMLButtonElement)||e.scrollWidth<=e.clientWidth+1);});})()");
            using var file = File.Create(Path.Combine(profile, $"webview-fixture-about-{size.Width}.png"));
            await core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, file);
        }
        ClientSize = new Size(824, 680);
    }

    private async Task WaitForScriptAsync(string predicate)
    {
        var watch = Stopwatch.StartNew();
        while (!closing && watch.Elapsed < TimeSpan.FromSeconds(50))
        {
            if (await web.CoreWebView2.ExecuteScriptAsync(predicate) == "true") return;
            await Task.Delay(80);
        }
        throw new TimeoutException("UI action was not confirmed");
    }

    private void Reply(string response)
    {
        if (!stopped && web.CoreWebView2 is { } core &&
            String.Equals(core.Source, Origin, StringComparison.Ordinal))
            core.PostWebMessageAsJson(response);
    }

    private void StopWorker()
    {
        if (worker is null) return;
        try
        {
            worker.StandardInput.Close();
            if (!worker.HasExited && !worker.WaitForExit(1000)) worker.Kill(entireProcessTree: true);
        }
        catch (InvalidOperationException) { }
        finally { worker.Dispose(); worker = null; }
    }

    private async Task DrainWorkerAsync()
    {
        if (worker is null) return;
        var process = worker;
        try
        {
            process.StandardInput.Close();
            if (production) await process.WaitForExitAsync();
            else await process.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(45));
            if (process.ExitCode != 0) throw new InvalidOperationException("Engine shutdown failed");
        }
        catch
        {
            if (!process.HasExited) process.Kill(entireProcessTree: true);
            throw;
        }
        finally { process.Dispose(); worker = null; }
    }

    protected override async void OnFormClosing(FormClosingEventArgs e)
    {
        if (stopped) { base.OnFormClosing(e); return; }
        e.Cancel = true;
        if (recoveryCommit) return;
        if (closing) return;
        closing = true;
        nativeTimer.Stop();
        activationTimer.Stop();
        activationEvent?.Dispose();
        activationEvent = null;
        nativeEvents.Clear();
        DisposeTray();
        if (sessionNotifications) WTSUnRegisterSessionNotification(Handle);
        Enabled = false;
        try
        {
            // No new RPC while draining the current engine call.
            var deadline = Stopwatch.StartNew();
            while ((busy || nativeBusy || trayPending) && deadline.Elapsed < TimeSpan.FromSeconds(46))
                await Task.Delay(20);
            if (busy || nativeBusy || trayPending) throw new TimeoutException("Engine did not drain");
            await DrainWorkerAsync();
            if (!production && ready && web.CoreWebView2 is { } core)
            {
                var geometry = JsonSerializer.Deserialize<JsonElement>(await core.ExecuteScriptAsync("({dpr:devicePixelRatio,width:innerWidth,height:innerHeight})"));
                File.WriteAllText(Path.Combine(profile, "webview-fixture-display.json"), JsonSerializer.Serialize(new {
                    splashPaints, splashDismissals, dpi=DeviceDpi, zoom=web.ZoomFactor,
                    width=web.ClientSize.Width, height=web.ClientSize.Height, geometry
                }));
            }
            DismissSplash();
            web.Dispose();
            if (environment is not null)
                await browserExited.Task.WaitAsync(TimeSpan.FromSeconds(20));
            if (!production) File.WriteAllText(Path.Combine(profile, "webview-fixture-metrics.json"), scheduler
                ? JsonSerializer.Serialize(new { ready, stateRequests, previewRequests, navigations, saveRequests, auditionRequests, resumeRequests, pauseRequests, scheduledPhase, nativeBatches, scheduledApplications, sessionNotifications, trayHidden, trayRestored, trayPauseRequests, trayPauseConfirmed })
                : JsonSerializer.Serialize(new { ready, stateRequests, previewRequests, navigations, saveRequests, auditionRequests }));
        }
        catch
        {
            Environment.ExitCode = 1;
        }
        finally
        {
            stopped = true;
            Close();
        }
    }
}

