using System;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using System.Diagnostics;
using System.Collections.Generic;

namespace ModRevers.Services
{
    /// <summary>Запускает ModReversEngine.exe и разбирает JSON-события.</summary>
    public sealed class EngineClient
    {
        private Process _proc;

        public event Action<string, string> Log;          // kind, message
        public event Action<int, string> Progress;        // percent, stage
        public event Action<JsonElement> Inspect;
        public event Action<JsonElement> Done;
        public event Action<string, string> Failed;       // message, trace

        public bool IsRunning => _proc != null && !_proc.HasExited;

        public static string BaseDir => AppContext.BaseDirectory;

        public static string EnginePath
        {
            get
            {
                var direct = Path.Combine(BaseDir, "engine", "ModReversEngine.exe");
                if (File.Exists(direct)) return direct;
                // режим разработки: ищем рядом с исходниками
                var d = new DirectoryInfo(BaseDir);
                for (int i = 0; i < 6 && d != null; i++, d = d.Parent)
                {
                    var p = Path.Combine(d.FullName, "engine_src", "dist", "ModReversEngine", "ModReversEngine.exe");
                    if (File.Exists(p)) return p;
                    var p2 = Path.Combine(d.FullName, "ModRevers", "engine_src", "dist", "ModReversEngine", "ModReversEngine.exe");
                    if (File.Exists(p2)) return p2;
                }
                return direct;
            }
        }

        public static string JavaPath
        {
            get
            {
                var direct = Path.Combine(BaseDir, "runtime", "jre", "bin", "java.exe");
                if (File.Exists(direct)) return direct;
                var d = new DirectoryInfo(BaseDir);
                for (int i = 0; i < 6 && d != null; i++, d = d.Parent)
                {
                    var p = Path.Combine(d.FullName, "runtime", "jre", "bin", "java.exe");
                    if (File.Exists(p)) return p;
                    var p2 = Path.Combine(d.FullName, "ModRevers", "runtime", "jre", "bin", "java.exe");
                    if (File.Exists(p2)) return p2;
                }
                return direct;
            }
        }

        public static bool HasJava => File.Exists(JavaPath);

        public Task RunAsync(IEnumerable<string> args, CancellationToken ct)
        {
            var psi = new ProcessStartInfo
            {
                FileName = EnginePath,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8,
                WorkingDirectory = Path.GetDirectoryName(EnginePath) ?? BaseDir,
            };
            foreach (var a in args) psi.ArgumentList.Add(a);
            if (HasJava)
            {
                psi.ArgumentList.Add("--java");
                psi.ArgumentList.Add(JavaPath);
            }

            _proc = new Process { StartInfo = psi, EnableRaisingEvents = true };
            _proc.Start();

            var stdoutTask = Task.Run(() => PumpStdout(ct));
            var stderrTask = Task.Run(() => PumpStderr(ct));

            return Task.Run(() =>
            {
                _proc.WaitForExit();
                try { stdoutTask.Wait(2000); } catch { }
                try { stderrTask.Wait(2000); } catch { }
                if (ct.IsCancellationRequested)
                    Failed?.Invoke("Разбор остановлен пользователем", "");
            });
        }

        private void PumpStdout(CancellationToken ct)
        {
            string line;
            while ((line = _proc.StandardOutput.ReadLine()) != null)
            {
                if (ct.IsCancellationRequested) break;
                if (string.IsNullOrWhiteSpace(line)) continue;
                try
                {
                    using var doc = JsonDocument.Parse(line);
                    var root = doc.RootElement;
                    var type = root.TryGetProperty("type", out var t) ? t.GetString() : "";
                    switch (type)
                    {
                        case "log":
                            Log?.Invoke(Str(root, "kind"), Str(root, "msg"));
                            break;
                        case "progress":
                            Progress?.Invoke(root.GetProperty("pct").GetInt32(), Str(root, "stage"));
                            break;
                        case "inspect":
                            Inspect?.Invoke(root.GetProperty("data"));
                            break;
                        case "done":
                            Done?.Invoke(root.GetProperty("result"));
                            break;
                        case "error":
                            Failed?.Invoke(Str(root, "msg"), Str(root, "trace"));
                            break;
                    }
                }
                catch
                {
                    Log?.Invoke("tool", line);
                }
            }
        }

        private void PumpStderr(CancellationToken ct)
        {
            string line;
            while ((line = _proc.StandardError.ReadLine()) != null)
            {
                if (ct.IsCancellationRequested) break;
                if (string.IsNullOrWhiteSpace(line)) continue;
                if (line.StartsWith("INFO:")) continue;
                Log?.Invoke("tool", line);
            }
        }

        private static string Str(JsonElement e, string name) =>
            e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : "";

        public void Cancel()
        {
            try
            {
                if (_proc != null && !_proc.HasExited) _proc.Kill(true);
            }
            catch { }
        }
    }
}
