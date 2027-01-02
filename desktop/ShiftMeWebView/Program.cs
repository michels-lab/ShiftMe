using System.Diagnostics;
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
        // Internal fixture only, not an alternate edition or installable release.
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
    private readonly bool mutations, scheduler;
    private int resumeRequests, pauseRequests;
    private string? scheduledPhase;
    private Process? worker;
    private CoreWebView2Environment? environment;
    private readonly TaskCompletionSource browserExited = new(TaskCreationOptions.RunContinuationsAsynchronously);
    private bool closing;
    private bool busy, stopped, ready;
    private int stateRequests, previewRequests, navigations, saveRequests, auditionRequests;

    internal Dashboard(string engine, string profile, bool mutations, bool scheduler)
    {
        this.engine = engine;
        this.profile = profile;
        this.mutations = mutations;
        this.scheduler = scheduler;
        Text = "ShiftMe — WebView2 preparación";
        StartPosition = FormStartPosition.CenterScreen;
        MinimumSize = new Size(680, 620);
        ClientSize = new Size(824, 680);
        BackColor = Color.FromArgb(7, 9, 20);
        Controls.Add(web);
        Shown += async (_, _) => await InitializeAsync();
    }

    private async Task InitializeAsync()
    {
        try
        {
            var env = await CoreWebView2Environment.CreateAsync(
                userDataFolder: Path.Combine(profile, "webview-fixture"));
            environment = env;
            env.BrowserProcessExited += (_, _) => browserExited.TrySetResult();
            await web.EnsureCoreWebView2Async(env);
            if (stopped) return;
            var core = web.CoreWebView2;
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
                Text = "ShiftMe — WebView2 error";
            };
            var start = new ProcessStartInfo(engine) {
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true,
                RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8,
                WorkingDirectory = AppContext.BaseDirectory
            };
            start.ArgumentList.Add("--profile");
            start.ArgumentList.Add(profile);
            if (mutations) start.ArgumentList.Add("--exercise-mutations");
            worker = Process.Start(start) ?? throw new InvalidOperationException("Engine unavailable");
            worker.ErrorDataReceived += (_, _) => { };
            worker.BeginErrorReadLine();
            core.Navigate(Origin);
        }
        catch
        {
            if (!stopped) Text = "ShiftMe — WebView2 error";
        }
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
            if (id < 0) return;
        }
        catch (Exception) { return; }
        if (operation == "ready")
        {
            if (!busy && worker is { HasExited: false } && !ready)
            {
                ready = true;
                Text = "ShiftMe — WebView2 listo";
                if (scheduler) _ = ExerciseSchedulerUiAsync();
                else if (mutations) _ = ExerciseMutationUiAsync();
            }
            return;
        }
        if (busy || worker is null || worker.HasExited || (operation is not ("state" or "preview") && !(mutations && operation is ("save" or "audition" or "status" or "pause" or "resume"))))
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
            await worker.StandardInput.WriteLineAsync(json);
            await worker.StandardInput.FlushAsync();
            string? response = await worker.StandardOutput.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(45));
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
        finally { busy = false; }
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
            Text = "ShiftMe — WebView2 acciones verificadas";
        }
        catch { if (!closing) Text = "ShiftMe — WebView2 error de acciones"; }
    }

    private async Task ExerciseSchedulerUiAsync()
    {
        try
        {
            var core = web.CoreWebView2;
            await core.ExecuteScriptAsync("document.querySelector('[data-page=library]').click(); const q=document.querySelector('#library-search'); q.value='Horario fixture'; q.dispatchEvent(new Event('input'));");
            await WaitForScriptAsync("document.querySelectorAll('#collections button:not([hidden])').length === 1");
            await core.ExecuteScriptAsync("document.querySelector('#library-search').value='no-result-fixture'; document.querySelector('#library-search').dispatchEvent(new Event('input'));");
            await WaitForScriptAsync("document.querySelectorAll('#collections button:not([hidden])').length === 0");
            await core.ExecuteScriptAsync("document.querySelector('#library-search').value=''; document.querySelector('#library-search').dispatchEvent(new Event('input')); document.querySelector('[data-page=schedule]').click()");
            await WaitForScriptAsync("Array.from(document.querySelectorAll('#times small')).length === 6 && Array.from(document.querySelectorAll('#times small')).every(x=>x.textContent === '4 h 00 min')");
            await core.ExecuteScriptAsync("document.querySelector('#automation-toggle').click();");
            await WaitForScriptAsync("document.querySelector('#automation-state').dataset.automatic === 'true' && document.querySelector('#automation-state').dataset.busy === 'false' && !!document.querySelector('#automation-state').dataset.phase");
            scheduledPhase = JsonSerializer.Deserialize<string>(await core.ExecuteScriptAsync("document.querySelector('#automation-state').dataset.phase"));
            await core.ExecuteScriptAsync("document.querySelector('#automation-toggle').click()");
            await WaitForScriptAsync("document.querySelector('#automation-state').dataset.automatic === 'false' && document.querySelector('#automation-state').dataset.busy === 'false'");
            Text = "ShiftMe — WebView2 programación verificada";
        }
        catch { if (!closing) Text = "ShiftMe — WebView2 error de programación"; }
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
            await process.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(45));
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
        if (closing) return;
        closing = true;
        Enabled = false;
        try
        {
            // No new RPC while draining the current engine call.
            var deadline = Stopwatch.StartNew();
            while (busy && deadline.Elapsed < TimeSpan.FromSeconds(46))
                await Task.Delay(20);
            if (busy) throw new TimeoutException("Engine did not drain");
            await DrainWorkerAsync();
            web.Dispose();
            if (environment is not null)
                await browserExited.Task.WaitAsync(TimeSpan.FromSeconds(20));
            File.WriteAllText(Path.Combine(profile, "webview-fixture-metrics.json"), scheduler
                ? JsonSerializer.Serialize(new { ready, stateRequests, previewRequests, navigations, saveRequests, auditionRequests, resumeRequests, pauseRequests, scheduledPhase })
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

