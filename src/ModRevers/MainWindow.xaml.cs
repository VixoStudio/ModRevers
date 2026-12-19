using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;
using Microsoft.Win32;
using ModRevers.Services;

namespace ModRevers
{
    public sealed class QueueItem : INotifyPropertyChanged
    {
        private string _status = "ожидает";
        public string Path { get; set; }
        public string Name => System.IO.Path.GetFileName(Path);
        public string Status
        {
            get => _status;
            set
            {
                _status = value;
                PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nameof(Status)));
            }
        }
        public event PropertyChangedEventHandler PropertyChanged;
    }

    public partial class MainWindow : Window
    {
        private sealed class LogEntry
        {
            public string Time { get; set; }
            public string Message { get; set; }
            public Brush Brush { get; set; }
        }

        private sealed class Config
        {
            public string OutDir { get; set; }
            public string Mc { get; set; } = "1.21.11";
            public bool Remap { get; set; } = true;
            public bool Decompile { get; set; } = true;
            public bool Deobf { get; set; } = true;
            public bool Postprocess { get; set; } = true;
            public bool RuntimeDecoder { get; set; } = true;
            public bool Deep { get; set; } = true;
            public bool OpenAfter { get; set; } = true;
            public string Mode { get; set; } = "auto";
            public List<string> Recent { get; set; } = new();
        }

        private static readonly string ConfigPath = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
            "ModRevers", "config.json");

        private static readonly string[] Modes = { "auto", "mod", "java" };
        private static readonly Dictionary<string, string> ModeLabels = new()
        {
            ["auto"] = "Авто (умный выбор)",
            ["mod"] = "Minecraft-мод",
            ["java"] = "Обычный Java",
        };
        private static readonly string[] SupportedExt =
            { ".jar", ".zip", ".war", ".ear", ".class", ".7z", ".rar", ".tar", ".gz", ".tgz" };

        private static bool IsSupported(string f) =>
            SupportedExt.Any(e => f.EndsWith(e, StringComparison.OrdinalIgnoreCase));

        private readonly ObservableCollection<LogEntry> _log = new();
        private readonly ObservableCollection<QueueItem> _queue = new();
        private readonly EngineClient _engine = new();
        private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(1) };
        private CancellationTokenSource _cts;
        private string _jar;
        private JsonElement? _lastResult;
        private Config _cfg;
        private bool _running;
        private bool _cancelled;
        private bool _batch;
        private bool _runOk;
        private int _lastScore;
        private DateTime _runStart;

        public MainWindow()
        {
            InitializeComponent();
            LogList.ItemsSource = _log;
            QueueList.ItemsSource = _queue;
            _engine.Log += (k, m) => Dispatcher.Invoke(() => AppendLog(k, m));
            _engine.Progress += (p, s) => Dispatcher.Invoke(() => OnProgress(p, s));
            _engine.Done += r => Dispatcher.Invoke(() => OnDone(r));
            _engine.Failed += (m, t) => Dispatcher.Invoke(() => OnFailed(m, t));
            _timer.Tick += (_, __) =>
            {
                if (_running)
                    StatusText.Text = $"Идёт разбор · {(DateTime.Now - _runStart).TotalSeconds:F0} с · {Path.GetFileName(_jar ?? "")}";
            };
            LoadConfig();
            RenderRecent();
            UpdateJavaBadge();
            Closing += (_, __) => SaveConfig();
            Loaded += (_, __) => EnsureOnScreen();
            AppendLog("info", "ModRevers запущен. Перетащите .jar — всё остальное сделаю сам.");
            if (!EngineClient.HasJava)
                AppendLog("warn", "Встроенная Java не найдена — положите папку runtime рядом с приложением.");
            if (!File.Exists(EngineClient.EnginePath))
                AppendLog("warn", "Движок не найден рядом с приложением.");

            var args = Environment.GetCommandLineArgs();
            var jars = args.Skip(1)
                .Where(IsSupported).ToList();
            if (jars.Count > 1)
            {
                Dispatcher.BeginInvoke(new Action(async () =>
                {
                    AddToQueue(jars);
                    await RunQueueAsync();
                }));
            }
            else if (jars.Count == 1)
            {
                var path = jars[0];
                Dispatcher.BeginInvoke(new Action(() =>
                {
                    SetJar(path);
                    StartRun();
                }));
            }
        }

        // ------------------------------------------------------------ конфиг

        private void LoadConfig()
        {
            _cfg = new Config();
            try
            {
                if (File.Exists(ConfigPath))
                    _cfg = JsonSerializer.Deserialize<Config>(File.ReadAllText(ConfigPath)) ?? new Config();
            }
            catch { }
            _cfg.Recent ??= new List<string>();
            if (string.IsNullOrWhiteSpace(_cfg.OutDir))
                _cfg.OutDir = Path.Combine(EngineClient.BaseDir, "ModReversOutput");
            OutBox.Text = _cfg.OutDir;
            McBox.Text = _cfg.Mc;
            ToggleRemap.IsChecked = _cfg.Remap;
            ToggleDecomp.IsChecked = _cfg.Decompile;
            ToggleDeobf.IsChecked = _cfg.Deobf;
            TogglePost.IsChecked = _cfg.Postprocess;
            ToggleRuntime.IsChecked = _cfg.RuntimeDecoder;
            ToggleDeep.IsChecked = _cfg.Deep;
            ToggleOpen.IsChecked = _cfg.OpenAfter;
            if (!Modes.Contains(_cfg.Mode)) _cfg.Mode = "auto";
            BtnMode.Content = "Режим: " + ModeLabels[_cfg.Mode];
        }

        private void SaveConfig()
        {
            try
            {
                _cfg.OutDir = OutBox.Text;
                _cfg.Mc = string.IsNullOrWhiteSpace(McBox.Text) ? "1.21.11" : McBox.Text.Trim();
                _cfg.Remap = ToggleRemap.IsChecked == true;
                _cfg.Decompile = ToggleDecomp.IsChecked == true;
                _cfg.Deobf = ToggleDeobf.IsChecked == true;
                _cfg.Postprocess = TogglePost.IsChecked == true;
                _cfg.RuntimeDecoder = ToggleRuntime.IsChecked == true;
                _cfg.Deep = ToggleDeep.IsChecked == true;
                _cfg.OpenAfter = ToggleOpen.IsChecked == true;
                Directory.CreateDirectory(Path.GetDirectoryName(ConfigPath)!);
                File.WriteAllText(ConfigPath, JsonSerializer.Serialize(_cfg,
                    new JsonSerializerOptions { WriteIndented = true }));
            }
            catch { }
        }

        private void AddRecent(string dir)
        {
            if (string.IsNullOrWhiteSpace(dir)) return;
            _cfg.Recent.RemoveAll(p => string.Equals(p, dir, StringComparison.OrdinalIgnoreCase));
            _cfg.Recent.Insert(0, dir);
            while (_cfg.Recent.Count > 8) _cfg.Recent.RemoveAt(_cfg.Recent.Count - 1);
            SaveConfig();
            RenderRecent();
        }

        private void RenderRecent()
        {
            if (RecentList == null) return;
            RecentList.Children.Clear();
            if (_cfg?.Recent == null || _cfg.Recent.Count == 0)
            {
                RecentList.Children.Add(new TextBlock
                {
                    Text = "Пока пусто — разберите мод, и он появится здесь.",
                    FontSize = 11.5,
                    Foreground = (Brush)FindResource("DimBrush"),
                });
                return;
            }
            foreach (var dir in _cfg.Recent)
            {
                var b = new Button
                {
                    Content = dir,
                    Style = (Style)FindResource("BaseButton"),
                    HorizontalAlignment = HorizontalAlignment.Left,
                    HorizontalContentAlignment = HorizontalAlignment.Left,
                    Margin = new Thickness(0, 0, 0, 4),
                    ToolTip = "Открыть папку",
                };
                var target = dir;
                b.Click += (_, __) => OpenPath(target);
                RecentList.Children.Add(b);
            }
        }

        private void EnsureOnScreen()
        {
            var wa = SystemParameters.WorkArea;
            if (Left < wa.Left - 40 || Top < wa.Top - 40 ||
                Left + Width > wa.Right + 40 || Top + Height > wa.Bottom + 40)
            {
                WindowState = WindowState.Normal;
                Width = Math.Min(Width, wa.Width - 20);
                Height = Math.Min(Height, wa.Height - 20);
                Left = wa.Left + (wa.Width - Width) / 2;
                Top = wa.Top + (wa.Height - Height) / 2;
            }
        }

        private void UpdateJavaBadge()
        {
            if (EngineClient.HasJava)
            {
                JavaBadgeText.Text = "Java · встроенная";
                JavaBadgeText.Foreground = (Brush)FindResource("OkBrush");
            }
            else
            {
                JavaBadgeText.Text = "Java не найдена";
                JavaBadgeText.Foreground = (Brush)FindResource("ErrBrush");
            }
        }

        // ------------------------------------------------------------ окно

        private void BtnMin_Click(object sender, RoutedEventArgs e) => WindowState = WindowState.Minimized;
        private void BtnMax_Click(object sender, RoutedEventArgs e) =>
            WindowState = WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized;
        private void BtnClose_Click(object sender, RoutedEventArgs e) => Close();

        // ------------------------------------------------------------ drag&drop

        private void Window_DragOver(object sender, DragEventArgs e)
        {
            e.Effects = e.Data.GetDataPresent(DataFormats.FileDrop) ? DragDropEffects.Copy : DragDropEffects.None;
            e.Handled = true;
        }

        private void Window_Drop(object sender, DragEventArgs e)
        {
            if (!e.Data.GetDataPresent(DataFormats.FileDrop)) return;
            var files = (string[])e.Data.GetData(DataFormats.FileDrop);
            var jars = files?.Where(IsSupported).ToList();
            if (jars == null || jars.Count == 0)
            {
                AppendLog("warn", "Перетащены не .jar файлы.");
                return;
            }
            if (jars.Count > 1)
            {
                AddToQueue(jars);
                return;
            }
            SetJar(jars[0]);
            StartRun();
        }

        private void DropCard_Click(object sender, MouseButtonEventArgs e) => PickJar();

        private void BtnPick_Click(object sender, RoutedEventArgs e) => PickJar();

        private void PickJar()
        {
            var dlg = new OpenFileDialog
            {
                Title = "Выберите jar мода",
                Filter = "Все поддерживаемые|*.jar;*.zip;*.war;*.ear;*.class;*.7z;*.rar;*.tar;*.gz;*.tgz|Minecraft mod (*.jar)|*.jar|Архивы (*.zip;*.7z;*.rar;*.tar;*.gz)|*.zip;*.7z;*.rar;*.tar;*.gz|Class (*.class)|*.class|Все файлы (*.*)|*.*",
            };
            if (dlg.ShowDialog(this) == true) SetJar(dlg.FileName);
        }

        private void SetJar(string path, bool inspect = true)
        {
            _jar = path;
            DropIdle.Visibility = Visibility.Collapsed;
            DropLoaded.Visibility = Visibility.Visible;
            DropTitle.Text = Path.GetFileName(path);
            double mb = new FileInfo(path).Length / 1024.0 / 1024.0;
            DropSub.Text = $"{mb:F1} МБ · нажмите «Запустить разбор»";
            InspectChips.Children.Clear();
            StatusText.Text = $"Выбран: {Path.GetFileName(path)}";
            if (inspect && !_running) _ = Task.Run(() => InspectAsync(path));
        }

        private async void InspectAsync(string path)
        {
            if (_running) return;
            try
            {
                var client = new EngineClient();
                bool got = false;
                client.Inspect += data => Dispatcher.Invoke(() =>
                {
                    got = true;
                    RenderPreview(data);
                });
                client.Log += (k, m) => { };
                await client.RunAsync(new[] { "--inspect", path }, CancellationToken.None);
                if (!got)
                    AppendLog("warn", "Не удалось быстро прочитать метаданные jar.");
            }
            catch (Exception ex)
            {
                AppendLog("warn", "Предпросмотр не удался: " + ex.Message);
            }
        }

        private void RenderPreview(JsonElement d)
        {
            InspectChips.Children.Clear();
            var loader = Str(d, "loader");
            var mc = Str(d, "mc");
            int classes = Int(d, "class_count");
            AddChip(loader == "unknown" ? "неизвестный загрузчик" : loader.ToUpperInvariant(), "Accent2Brush");
            if (!string.IsNullOrEmpty(mc)) AddChip("MC " + mc, "Accent2Brush");
            AddChip(classes + " классов", "MutedBrush");
            int prot = d.TryGetProperty("protections", out var p) && p.ValueKind == JsonValueKind.Array
                ? p.GetArrayLength() : 0;
            if (prot > 0) AddChip("защита: " + prot, "WarnBrush");
            else AddChip("защита не найдена", "OkBrush");
            if (Int(d, "enc_strings") > 0) AddChip(Int(d, "enc_strings") + " шифр. строк", "WarnBrush");
            var title = Str(d, "mod_name");
            if (!string.IsNullOrWhiteSpace(title))
            {
                DropTitle.Text = $"{title} · {Path.GetFileName(_jar ?? "")}";
            }
            AppendLog("ok", $"Анализ: {loader}{(string.IsNullOrEmpty(mc) ? "" : " · MC " + mc)} · " +
                            $"{classes} классов · защита: {(prot > 0 ? prot.ToString() : "нет")} · " +
                            $"шифр. строк: {Int(d, "enc_strings")}");
        }

        private void BtnInspect_Click(object sender, RoutedEventArgs e)
        {
            if (_running)
            {
                AppendLog("warn", "Дождитесь завершения текущего разбора.");
                return;
            }
            if (string.IsNullOrWhiteSpace(_jar))
            {
                PickJar();
                if (string.IsNullOrWhiteSpace(_jar)) return;
            }
            AppendLog("stage", "Быстрый анализ: " + Path.GetFileName(_jar));
            _ = Task.Run(() => InspectAsync(_jar));
        }

        private void AddChip(string text, string brushKey)
        {
            var tb = new TextBlock
            {
                Text = text,
                FontSize = 10.5,
                Foreground = (Brush)FindResource(brushKey),
                Margin = new Thickness(0, 0, 8, 0),
            };
            var b = new Border
            {
                Background = (Brush)FindResource("Surface2Brush"),
                CornerRadius = new CornerRadius(6),
                Padding = new Thickness(8, 3, 8, 3),
                Margin = new Thickness(0, 0, 6, 4),
                Child = tb,
            };
            InspectChips.Children.Add(b);
        }

        // ------------------------------------------------------------ папка

        private void BtnMode_Click(object sender, RoutedEventArgs e)
        {
            int i = Array.IndexOf(Modes, _cfg.Mode ?? "auto");
            var next = Modes[(i + 1) % Modes.Length];
            _cfg.Mode = next;
            BtnMode.Content = "Режим: " + ModeLabels[next];
            SaveConfig();
            AppendLog("info", "Режим разбора: " + ModeLabels[next]);
        }

        private void BtnOut_Click(object sender, RoutedEventArgs e)
        {
            var dlg = new OpenFolderDialog
            {
                Title = "Куда сохранять исходники",
                InitialDirectory = Directory.Exists(OutBox.Text) ? OutBox.Text : EngineClient.BaseDir,
            };
            if (dlg.ShowDialog(this) == true)
            {
                OutBox.Text = dlg.FolderName;
                SaveConfig();
            }
        }

        // ------------------------------------------------------------ запуск

        private void BtnStart_Click(object sender, RoutedEventArgs e) => StartRun();

        private async void StartRun()
        {
            if (_running) return;
            if (string.IsNullOrWhiteSpace(_jar))
            {
                PickJar();
                if (string.IsNullOrWhiteSpace(_jar)) return;
            }
            await RunOneAsync(_jar);
        }

        private async Task<bool> RunOneAsync(string jar)
        {
            if (_running || string.IsNullOrWhiteSpace(jar)) return false;
            if (!File.Exists(EngineClient.EnginePath))
            {
                MessageBox.Show(this, "Движок ModReversEngine.exe не найден рядом с приложением.",
                    "ModRevers", MessageBoxButton.OK, MessageBoxImage.Error);
                return false;
            }

            var outDir = OutBox.Text?.Trim();
            if (string.IsNullOrWhiteSpace(outDir))
                outDir = Path.Combine(EngineClient.BaseDir, "ModReversOutput");
            try { Directory.CreateDirectory(outDir); }
            catch (Exception ex)
            {
                MessageBox.Show(this, "Не удалось создать папку:\n" + outDir + "\n\n" + ex.Message,
                    "ModRevers", MessageBoxButton.OK, MessageBoxImage.Error);
                return false;
            }
            OutBox.Text = outDir;
            SaveConfig();

            var args = new List<string> { "--run", jar, "--out", outDir, "--mc",
                (string.IsNullOrWhiteSpace(McBox.Text) ? "1.21.11" : McBox.Text.Trim()) };
            if (ToggleRemap.IsChecked != true) args.Add("--no-remap");
            if (ToggleDecomp.IsChecked != true) args.Add("--no-decompile");
            if (ToggleDeobf.IsChecked != true) args.Add("--no-deobf");
            if (TogglePost.IsChecked != true) args.Add("--no-postprocess");
            if (ToggleRuntime.IsChecked != true) args.Add("--no-runtime-decoder");
            if (ToggleDeep.IsChecked == true) args.Add("--deep");
            args.Add("--mode");
            args.Add(_cfg.Mode ?? "auto");

            _jar = jar;
            _log.Clear();
            _lastResult = null;
            _cancelled = false;
            _runOk = false;
            _lastScore = 0;
            ResetReport();
            SetRunning(true);
            _runStart = DateTime.Now;
            _timer.Start();
            AppendLog("stage", (_batch ? "Очередь · " : "") + "Старт разбора: " + Path.GetFileName(jar));
            _cts = new CancellationTokenSource();
            try
            {
                await _engine.RunAsync(args, _cts.Token);
            }
            catch (Exception ex)
            {
                OnFailed(ex.Message, ex.ToString());
            }
            finally
            {
                _timer.Stop();
                SetRunning(false);
            }
            return _runOk;
        }

        // ------------------------------------------------------------ очередь

        private void AddToQueue(IEnumerable<string> jars)
        {
            int added = 0;
            foreach (var j in jars)
            {
                if (_queue.Any(q => string.Equals(q.Path, j, StringComparison.OrdinalIgnoreCase))) continue;
                _queue.Add(new QueueItem { Path = j });
                added++;
            }
            AppendLog("info", added > 0 ? $"В очередь добавлено: {added}" : "Эти файлы уже в очереди.");
            MainTabs.SelectedIndex = 1;
        }

        private void BtnQueueAdd_Click(object sender, RoutedEventArgs e)
        {
            var dlg = new OpenFileDialog
            {
                Title = "Добавить jar в очередь",
                Filter = "Все поддерживаемые|*.jar;*.zip;*.war;*.ear;*.class;*.7z;*.rar;*.tar;*.gz;*.tgz|Minecraft mod (*.jar)|*.jar|Все файлы (*.*)|*.*",
                Multiselect = true,
            };
            if (dlg.ShowDialog(this) == true) AddToQueue(dlg.FileNames);
        }

        private void BtnQueueRemove_Click(object sender, RoutedEventArgs e)
        {
            if (_running) return;
            foreach (var item in QueueList.SelectedItems.Cast<QueueItem>().ToList())
                _queue.Remove(item);
        }

        private void BtnQueueClear_Click(object sender, RoutedEventArgs e)
        {
            if (_running) return;
            _queue.Clear();
            AppendLog("info", "Очередь очищена.");
        }

        private async void BtnQueueStart_Click(object sender, RoutedEventArgs e) => await RunQueueAsync();

        private async Task RunQueueAsync()
        {
            if (_running) return;
            var pending = _queue.Where(q => q.Status == "ожидает").ToList();
            if (pending.Count == 0)
            {
                AppendLog("warn", "В очереди нет файлов со статусом «ожидает».");
                return;
            }
            _batch = true;
            _cancelled = false;
            string lastOut = null;
            try
            {
                int n = 0;
                foreach (var item in pending)
                {
                    n++;
                    if (_cancelled) break;
                    item.Status = "в работе…";
                    AppendLog("stage", $"Очередь {n}/{pending.Count}: {item.Name}");
                    SetJar(item.Path, inspect: false);
                    bool ok = await RunOneAsync(item.Path);
                    if (_cancelled)
                    {
                        item.Status = "остановлено";
                        break;
                    }
                    item.Status = ok ? $"готово · {_lastScore}/100" : "ошибка";
                    if (ok) lastOut = Str(_lastResult ?? default, "out");
                }
            }
            finally
            {
                _batch = false;
                StatusText.Text = "Очередь завершена";
                if (ToggleOpen.IsChecked == true && lastOut != null) OpenPath(lastOut);
            }
        }

        private void BtnCancel_Click(object sender, RoutedEventArgs e)
        {
            _cancelled = true;
            _cts?.Cancel();
            StatusText.Text = "Останавливаю разбор…";
            _engine.Cancel();
            AppendLog("warn", "Разбор остановлен.");
        }

        private void SetRunning(bool running)
        {
            _running = running;
            BtnStart.IsEnabled = !running;
            BtnStart.Content = running ? "Идёт разбор…" : "Запустить разбор  (F5)";
            BtnCancel.Visibility = running ? Visibility.Visible : Visibility.Collapsed;
            BtnQueueAdd.IsEnabled = !running;
            BtnQueueRemove.IsEnabled = !running;
            BtnQueueClear.IsEnabled = !running;
            BtnQueueStart.IsEnabled = !running;
            if (running)
            {
                StatusText.Text = "Идёт разбор · " + Path.GetFileName(_jar ?? "");
                Progress.Value = 0;
                PercentText.Text = "0%";
                StageText.Text = "Анализ";
                UpdateStages(0);
            }
            if (!running) _cts = null;
        }

        private void OnProgress(int pct, string stage)
        {
            Progress.Value = pct;
            PercentText.Text = pct + "%";
            if (!string.IsNullOrWhiteSpace(stage)) StageText.Text = stage;
            UpdateStages(pct);
        }

        private void UpdateStages(int pct)
        {
            var labels = new[] { Stage0, Stage1, Stage2, Stage3, Stage4 };
            var names = new[] { "Анализ", "Ремап", "Декомпиляция", "Деобфускация", "Проверки" };
            int idx = pct < 12 ? 0 : pct < 30 ? 1 : pct < 58 ? 2 : pct < 85 ? 3 : 4;
            Brush ok = (Brush)FindResource("OkBrush");
            Brush acc = (Brush)FindResource("AccentBrush");
            Brush dim = (Brush)FindResource("DimBrush");
            for (int i = 0; i < labels.Length; i++)
            {
                if (pct >= 100 || i < idx)
                {
                    labels[i].Text = names[i];
                    labels[i].Foreground = ok;
                }
                else if (i == idx)
                {
                    labels[i].Text = names[i];
                    labels[i].Foreground = acc;
                }
                else
                {
                    labels[i].Text = names[i];
                    labels[i].Foreground = dim;
                }
            }
        }

        private void OnFailed(string message, string trace)
        {
            if (_cancelled)
            {
                StageText.Text = "Остановлено";
                StatusText.Text = "Остановлено пользователем";
                Progress.Value = 0;
                PercentText.Text = "0%";
                UpdateStages(0);
                AppendLog("warn", "Разбор прерван — можно запустить заново.");
                return;
            }
            AppendLog("err", "ОШИБКА: " + message);
            StageText.Text = "Ошибка";
            StatusText.Text = "Ошибка разбора";
            Progress.Value = 0;
            if (!string.IsNullOrWhiteSpace(trace))
                foreach (var line in trace.Split('\n').Take(6))
                    AppendLog("muted", line.Trim());
            if (!_batch)
                MessageBox.Show(this, "Не удалось разобрать мод:\n\n" + message,
                    "ModRevers", MessageBoxButton.OK, MessageBoxImage.Error);
        }

        // ------------------------------------------------------------ результат

        private void OnDone(JsonElement result)
        {
            _runOk = true;
            _lastScore = result.TryGetProperty("score", out var s) ? s.GetInt32() : 0;
            _lastResult = result.Clone();
            Progress.Value = 100;
            PercentText.Text = "100%";
            UpdateStages(100);
            var outDir = Str(result, "out");
            int score = _lastScore;
            var secs = (DateTime.Now - _runStart).TotalSeconds;
            StageText.Text = $"Готово · {score}/100 · {secs:F0} с";
            StatusText.Text = "Готово · " + outDir;
            AppendLog("verdict", $"ВЕРДИКТ: {VerdictRu(result)} · {score}/100");
            RenderReport(result);
            if (!_batch)
            {
                MainTabs.SelectedIndex = 2;
                if (ToggleOpen.IsChecked == true) OpenPath(outDir);
            }
            AddRecent(outDir);
        }

        private static string VerdictRu(JsonElement result)
        {
            if (result.TryGetProperty("verdict", out var v) &&
                v.TryGetProperty("verdict_ru", out var ru))
                return ru.GetString() ?? "";
            return "";
        }

        private void ResetReport()
        {
            VerdictScore.Text = "—";
            VerdictScore.Foreground = (Brush)FindResource("MutedBrush");
            VerdictText.Text = "Идёт разбор…";
            VerdictSub.Text = "Отчёт появится после завершения.";
            VerdictCard.Background = (Brush)FindResource("Surface2Brush");
            ChecksList.Children.Clear();
            SecurityList.Children.Clear();
            ProtectionList.Children.Clear();
            DangerList.Children.Clear();
            NativeList.Children.Clear();
            UrlList.Children.Clear();
            FilesList.Children.Clear();
            ModFields.Children.Clear();
        }

        private void RenderReport(JsonElement result)
        {
            RenderVerdict(result);
            if (result.TryGetProperty("info", out var info)) RenderInfo(info);
            if (result.TryGetProperty("verdict", out var verdict)) RenderVerdictChecks(verdict);
            RenderFiles(result);
        }

        private void RenderVerdict(JsonElement result)
        {
            var verdict = result.GetProperty("verdict");
            int score = verdict.GetProperty("score").GetInt32();
            var ru = verdict.TryGetProperty("verdict_ru", out var r) ? r.GetString() : "";
            var code = verdict.TryGetProperty("verdict", out var c) ? c.GetString() : "";

            VerdictScore.Text = score.ToString();
            VerdictText.Text = ru ?? "";
            VerdictSub.Text = "Проверки построены по готовым исходникам: имена, строки, архивы.";
            string bg, fg;
            switch (code)
            {
                case "FULL": bg = "#16342B"; fg = "OkBrush"; break;
                case "PARTIAL": bg = "#3A2F1B"; fg = "WarnBrush"; break;
                default: bg = "#3A1F1F"; fg = "ErrBrush"; break;
            }
            VerdictCard.Background = (Brush)new BrushConverter().ConvertFromString(bg);
            VerdictScore.Foreground = (Brush)FindResource(fg);
            VerdictText.Foreground = (Brush)FindResource(fg);
        }

        private void RenderInfo(JsonElement info)
        {
            ModFields.Children.Clear();
            ModFields.RowDefinitions.Clear();
            int row = 0;
            void Add(string label, string value)
            {
                ModFields.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
                var l = new TextBlock
                {
                    Text = label,
                    Foreground = (Brush)FindResource("MutedBrush"),
                    FontSize = 11.5,
                    Margin = new Thickness(0, 3, 10, 3),
                };
                var v = new TextBlock
                {
                    Text = string.IsNullOrWhiteSpace(value) ? "—" : value,
                    FontSize = 12,
                    TextWrapping = TextWrapping.Wrap,
                    Margin = new Thickness(0, 3, 0, 3),
                };
                Grid.SetRow(l, row);
                Grid.SetRow(v, row);
                Grid.SetColumn(v, 1);
                ModFields.Children.Add(l);
                ModFields.Children.Add(v);
                row++;
            }
            Add("Название", Str(info, "mod_name"));
            Add("ID", Str(info, "mod_id"));
            Add("Загрузчик", Str(info, "loader"));
            Add("Версия", Str(info, "mod_version"));
            Add("Minecraft", Str(info, "mc"));
            Add("Классов", Int(info, "class_count") + " / ресурсов " + Int(info, "resource_count"));
            var sha = Str(info, "sha1");
            Add("SHA-1", sha.Length > 20 ? sha.Substring(0, 20) + "…" : sha);
            Add("Байткод", info.TryGetProperty("java_version", out var jv) && jv.ValueKind == JsonValueKind.String
                ? "Java " + jv.GetString() : "—");
            Add("Подпись", info.TryGetProperty("signed", out var sg) && sg.ValueKind == JsonValueKind.True
                ? "есть" : "нет");

            ProtectionList.Children.Clear();
            int protCount = info.TryGetProperty("protections", out var p) && p.ValueKind == JsonValueKind.Array
                ? p.GetArrayLength() : 0;
            if (protCount > 0)
            {
                foreach (var pEl in p.EnumerateArray())
                {
                    var name = Str(pEl, "name");
                    var kind = Str(pEl, "kind");
                    int hits = Int(pEl, "hits");
                    ProtectionList.Children.Add(Line(name + " — " + kind + " (" + hits + ")", "WarnBrush"));
                }
            }
            else
            {
                ProtectionList.Children.Add(Line("Явных сигнатур протекторов не найдено", "OkBrush"));
            }
            int sc = Int(info, "scrambled_count");
            ProtectionList.Children.Add(Line(
                sc > 0 ? $"Скрембл-имена классов: {sc}" : "Скрембл-имен классов нет",
                sc > 0 ? "WarnBrush" : "OkBrush"));
            int es = Int(info, "enc_strings");
            ProtectionList.Children.Add(Line(
                es > 0 ? $"Строк, похожих на шифр: {es}" : "Шифрованных строк не найдено",
                es > 0 ? "WarnBrush" : "OkBrush"));

            DangerList.Children.Clear();
            if (info.TryGetProperty("danger_api", out var da) && da.ValueKind == JsonValueKind.Object)
            {
                foreach (var prop in da.EnumerateObject())
                    DangerList.Children.Add(Line($"{prop.Name} — {prop.Value.GetInt32()} классов", "MutedBrush"));
                if (!da.EnumerateObject().Any())
                    DangerList.Children.Add(Line("не найдены", "DimBrush"));
            }
            else DangerList.Children.Add(Line("не найдены", "DimBrush"));

            NativeList.Children.Clear();
            if (info.TryGetProperty("native_libs", out var nl) && nl.ValueKind == JsonValueKind.Array)
            {
                foreach (var n in nl.EnumerateArray().Take(6))
                    NativeList.Children.Add(Line(n.GetString(), "WarnBrush"));
                if (!nl.EnumerateArray().Any())
                    NativeList.Children.Add(Line("нет", "DimBrush"));
            }

            UrlList.Children.Clear();
            bool anyUrl = false;
            if (info.TryGetProperty("urls", out var urls) && urls.ValueKind == JsonValueKind.Array)
                foreach (var u in urls.EnumerateArray().Take(16))
                {
                    UrlList.Children.Add(Line(u.GetString(), "MutedBrush"));
                    anyUrl = true;
                }
            if (info.TryGetProperty("socials", out var soc) && soc.ValueKind == JsonValueKind.Array)
                foreach (var u in soc.EnumerateArray().Take(10))
                {
                    UrlList.Children.Add(Line(u.GetString(), "MutedBrush"));
                    anyUrl = true;
                }
            if (!anyUrl) UrlList.Children.Add(Line("Адресов не найдено.", "DimBrush"));
        }

        private void RenderVerdictChecks(JsonElement verdict)
        {
            ChecksList.Children.Clear();
            SecurityList.Children.Clear();
            if (verdict.TryGetProperty("checks", out var checks))
                foreach (var c in checks.EnumerateArray())
                    ChecksList.Children.Add(CheckRow(Str(c, "name"), Str(c, "value"), Str(c, "status")));
            if (verdict.TryGetProperty("security", out var sec))
                foreach (var c in sec.EnumerateArray())
                    SecurityList.Children.Add(CheckRow(Str(c, "name"), Str(c, "value"), Str(c, "status")));
        }

        private UIElement CheckRow(string name, string value, string status)
        {
            string brushKey = status switch
            {
                "ok" => "OkBrush",
                "fail" => "ErrBrush",
                "warn" => "WarnBrush",
                _ => "MutedBrush",
            };
            var dot = new System.Windows.Shapes.Ellipse
            {
                Width = 7,
                Height = 7,
                Fill = (Brush)FindResource(brushKey),
                VerticalAlignment = VerticalAlignment.Top,
                Margin = new Thickness(0, 6, 8, 0),
            };
            var nameBlock = new TextBlock { Text = name, FontSize = 11.5, Width = 170, TextWrapping = TextWrapping.Wrap };
            var valueBlock = new TextBlock
            {
                Text = value,
                FontSize = 11,
                Foreground = (Brush)FindResource("MutedBrush"),
                TextWrapping = TextWrapping.Wrap,
            };
            var right = new StackPanel();
            right.Children.Add(valueBlock);
            var grid = new Grid { Margin = new Thickness(0, 3, 0, 3) };
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(178) });
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            grid.Children.Add(dot);
            Grid.SetColumn(nameBlock, 1);
            grid.Children.Add(nameBlock);
            Grid.SetColumn(right, 2);
            grid.Children.Add(right);
            return grid;
        }

        private TextBlock Line(string text, string brushKey) => new TextBlock
        {
            Text = text,
            FontSize = 11.5,
            Foreground = (Brush)FindResource(brushKey),
            TextWrapping = TextWrapping.Wrap,
            Margin = new Thickness(0, 2, 0, 2),
        };

        private void RenderFiles(JsonElement result)
        {
            FilesList.Children.Clear();
            void Item(string label, string path)
            {
                var grid = new Grid { Margin = new Thickness(0, 4, 0, 4) };
                grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(150) });
                grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
                var l = new TextBlock { Text = label, Foreground = (Brush)FindResource("MutedBrush"), FontSize = 11.5 };
                var p = new TextBlock
                {
                    Text = path,
                    FontSize = 11.5,
                    TextWrapping = TextWrapping.Wrap,
                    Foreground = (Brush)FindResource("TextBrush"),
                };
                Grid.SetColumn(p, 1);
                grid.Children.Add(l);
                grid.Children.Add(p);
                FilesList.Children.Add(grid);
            }
            Item("Папка", Str(result, "out"));
            Item("Отчёт", Str(result, "report"));
            Item("Вердикт", Str(result, "verdict_file"));
            var src = Str(result, "sources");
            if (!string.IsNullOrEmpty(src)) Item("Исходники", src);
            var dsrc = Str(result, "sources_deobf");
            if (!string.IsNullOrEmpty(dsrc)) Item("После деобфускации", dsrc);
        }

        // ------------------------------------------------------------ кнопки результатов

        private void BtnResult_Click(object sender, RoutedEventArgs e)
        {
            if (_lastResult is JsonElement r) OpenPath(Str(r, "out"));
            else OpenPath(OutBox.Text);
        }

        private void BtnVerdict_Click(object sender, RoutedEventArgs e)
        {
            if (_lastResult is JsonElement r) OpenPath(Str(r, "verdict_file"));
            else MessageBox.Show(this, "Вердикт появится после разбора мода.",
                "ModRevers", MessageBoxButton.OK, MessageBoxImage.Information);
        }

        private void BtnOpenOut_Click(object sender, RoutedEventArgs e)
        {
            if (_lastResult is JsonElement r) OpenPath(Str(r, "out"));
            else OpenPath(OutBox.Text);
        }

        private void BtnOpenReport_Click(object sender, RoutedEventArgs e)
        {
            if (_lastResult is JsonElement r) OpenPath(Str(r, "report"));
        }

        private void BtnOpenVerdictFile_Click(object sender, RoutedEventArgs e)
        {
            if (_lastResult is JsonElement r) OpenPath(Str(r, "verdict_file"));
        }

        private void BtnOpenSources_Click(object sender, RoutedEventArgs e)
        {
            if (_lastResult is JsonElement r)
            {
                var src = Str(r, "sources");
                if (string.IsNullOrEmpty(src)) src = Str(r, "out");
                OpenPath(src);
            }
        }

        private static void OpenPath(string path)
        {
            try
            {
                if (string.IsNullOrWhiteSpace(path)) return;
                if (File.Exists(path) || Directory.Exists(path))
                    Process.Start(new ProcessStartInfo(path) { UseShellExecute = true });
            }
            catch { }
        }

        // ------------------------------------------------------------ лог

        private void AppendLog(string kind, string message)
        {
            if (_log.Count > 800) _log.RemoveAt(0);
            var brush = kind switch
            {
                "stage" => (Brush)FindResource("AccentBrush"),
                "ok" => (Brush)FindResource("OkBrush"),
                "warn" => (Brush)FindResource("WarnBrush"),
                "err" => (Brush)FindResource("ErrBrush"),
                "verdict" => (Brush)FindResource("Accent2Brush"),
                "tool" => (Brush)FindResource("DimBrush"),
                "muted" => (Brush)FindResource("DimBrush"),
                _ => (Brush)FindResource("TextBrush"),
            };
            _log.Add(new LogEntry
            {
                Time = DateTime.Now.ToString("HH:mm:ss") + "  ",
                Message = message,
                Brush = brush,
            });
            if (_log.Count > 0) LogList.ScrollIntoView(_log[_log.Count - 1]);
        }

        private void BtnClear_Click(object sender, RoutedEventArgs e) => _log.Clear();

        private void BtnCopyLog_Click(object sender, RoutedEventArgs e)
        {
            if (_log.Count == 0) return;
            try
            {
                Clipboard.SetText(string.Join(Environment.NewLine,
                    _log.Select(x => x.Time + x.Message)));
                AppendLog("info", "Лог скопирован в буфер обмена.");
            }
            catch (Exception ex)
            {
                AppendLog("warn", "Не удалось скопировать лог: " + ex.Message);
            }
        }

        private void BtnSaveLog_Click(object sender, RoutedEventArgs e)
        {
            if (_log.Count == 0)
            {
                AppendLog("warn", "Лог пуст — сохранять нечего.");
                return;
            }
            var dlg = new SaveFileDialog
            {
                Title = "Сохранить лог",
                Filter = "Текст (*.txt)|*.txt|Все файлы (*.*)|*.*",
                FileName = $"modrevers-log-{DateTime.Now:yyyyMMdd-HHmmss}.txt",
            };
            if (dlg.ShowDialog(this) != true) return;
            try
            {
                File.WriteAllLines(dlg.FileName, _log.Select(x => x.Time + x.Message), Encoding.UTF8);
                AppendLog("ok", "Лог сохранён: " + dlg.FileName);
            }
            catch (Exception ex)
            {
                AppendLog("warn", "Не удалось сохранить лог: " + ex.Message);
            }
        }

        private void Window_PreviewKeyDown(object sender, KeyEventArgs e)
        {
            if (e.Key == Key.F5 && !_running)
            {
                StartRun();
                e.Handled = true;
            }
            else if (e.Key == Key.O && Keyboard.Modifiers == ModifierKeys.Control)
            {
                PickJar();
                e.Handled = true;
            }
            else if (e.Key == Key.Escape && _running)
            {
                BtnCancel_Click(sender, e);
                e.Handled = true;
            }
        }

        // ------------------------------------------------------------ утилиты

        private static string Str(JsonElement e, string name) =>
            e.ValueKind == JsonValueKind.Object && e.TryGetProperty(name, out var v) &&
            v.ValueKind == JsonValueKind.String ? v.GetString() : "";

        private static int Int(JsonElement e, string name) =>
            e.ValueKind == JsonValueKind.Object && e.TryGetProperty(name, out var v) &&
            v.ValueKind == JsonValueKind.Number ? v.GetInt32() : 0;
    }
}
