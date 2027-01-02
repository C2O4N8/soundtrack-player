// 声轨 · Soundtrack 原生桌面宿主（.NET Framework 4.x WinForms + 系统 WebView2）
// 相比 Python/pywebview 宿主内存占用更低，并可靠处理关闭 / 最小化 / 拖动 / 缩放 / 圆角。
// 编译：build.ps1（Windows 自带 csc.exe 即可，无需 Visual Studio / NuGet）。
using System;
using System.Drawing;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace SoundtrackHost
{
    internal sealed class MainForm : Form
    {
        [DllImport("user32.dll")] private static extern bool ReleaseCapture();
        [DllImport("user32.dll")] private static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);
        [DllImport("dwmapi.dll")] private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);
        [DllImport("user32.dll")] private static extern bool SetProcessDPIAware();

        private const int WM_NCLBUTTONDOWN = 0xA1;
        private const int WM_NCLBUTTONDBLCLK = 0xA3;
        private const int HTCAPTION = 2;
        private const int HTLEFT = 10, HTRIGHT = 11, HTTOP = 12, HTTOPLEFT = 13, HTTOPRIGHT = 14, HTBOTTOM = 15, HTBOTTOMLEFT = 16, HTBOTTOMRIGHT = 17;
        private const int DarkBg = 20, DarkBg2 = 18, DarkBg3 = 27;

        private WebView2 _web;
        private DesktopGlass _glass;
        private readonly string _url;
        private readonly string _userDataDir;
        private readonly string _boundsFile;
        private readonly string _debugPort = Environment.GetEnvironmentVariable("SOUNDTRACK_REMOTE_DEBUG_PORT") ?? "";
        private bool _dark = true;
        private string _iconTheme;
        private int _mixerRevision;
        private bool _mixerBusy;
        private bool _choosingFolder;
        private Icon _windowIcon;
        private bool _maximized;
        private Rectangle _restoreBounds;

        public MainForm(string url, string userDataDir, string boundsFile)
        {
            _url = url;
            _userDataDir = userDataDir;
            _boundsFile = boundsFile;

            Text = "声轨 · Soundtrack";
            SetThemeIcon("aurora");
            FormBorderStyle = FormBorderStyle.None;
            BackColor = Color.FromArgb(DarkBg, DarkBg2, DarkBg3);
            DoubleBuffered = true;
            StartPosition = FormStartPosition.CenterScreen;
            AutoScaleMode = AutoScaleMode.None;

            float scale = 1f;
            try { using (Graphics g = CreateGraphics()) scale = g.DpiX / 96f; } catch { }
            Size = new Size((int)(1320 * scale), (int)(850 * scale));
            MinimumSize = new Size((int)(1000 * scale), (int)(650 * scale));
            RestoreBoundsFromDisk(scale);

            Shown += OnShown;
            FormClosing += OnClosing;
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            _glass = new DesktopGlass(this);
            ApplyTheme();
        }

        protected override void OnHandleDestroyed(EventArgs e)
        {
            if (_glass != null) _glass.Dispose();
            _glass = null;
            base.OnHandleDestroyed(e);
        }

        private void DwmSet(int attr, int value)
        {
            try { int v = value; DwmSetWindowAttribute(Handle, attr, ref v, 4); } catch { }
        }

        // Read only embedded assets. Never resolve a browser message as a file path.
        private void SetThemeIcon(string theme)
        {
            if (theme == _iconTheme) return;
            switch (theme)
            {
                case "aurora": case "noir": case "ivory":
                case "ocean": case "forest": case "sunset": break;
                default: return;
            }
            using (Stream stream = typeof(MainForm).Assembly.GetManifestResourceStream(theme + ".ico"))
            {
                if (stream == null) return;
                Icon next = new Icon(stream, SystemInformation.IconSize);
                Icon old = _windowIcon;
                Icon = next;
                _windowIcon = next;
                _iconTheme = theme;
                if (old != null) old.Dispose();
            }
        }

        // Coalesce rapid theme changes. Snapshot WebView PIDs on the UI thread,
        // enumerate Core Audio on a worker, and retry once for new audio streams.
        private async void RefreshMixer()
        {
            _mixerRevision++;
            if (_mixerBusy) return;
            _mixerBusy = true;
            try
            {
                int revision;
                do
                {
                    revision = _mixerRevision;
                    foreach (int delay in new int[] { 100, 950 })
                    {
                        await Task.Delay(delay);
                        if (IsDisposed || _web == null || _web.IsDisposed) return;
                        if (revision != _mixerRevision) break;
                        var pids = new HashSet<uint>();
                        foreach (var info in _web.CoreWebView2.Environment.GetProcessInfos())
                            pids.Add((uint)info.ProcessId);
                        string file = "soundtrack" + (_iconTheme == "aurora" ? "" : "-" + _iconTheme) + ".ico";
                        string path = Path.GetFullPath(Path.Combine(Application.StartupPath, "..", "static", file));
                        if (File.Exists(path))
                            await Task.Run(delegate { AudioSessions.Update(pids, path); });
                    }
                } while (revision != _mixerRevision);
            }
            catch (Exception ex) { System.Diagnostics.Debug.WriteLine(ex.Message); }
            finally { _mixerBusy = false; }
        }

        protected override void Dispose(bool disposing)
        {
            base.Dispose(disposing);
            if (disposing && _windowIcon != null)
            {
                _windowIcon.Dispose();
                _windowIcon = null;
            }
        }

        private void ApplyTheme()
        {
            // 20 = 暗色标题栏（仅影响系统边框/阴影视觉）；33 = 圆角偏好；34 = 边框颜色
            DwmSet(20, _dark ? 1 : 0);
            DwmSet(33, _maximized ? 1 : 2); // DWMWCP_ROUND = 2（Win11）；最大化时不做圆角
            DwmSet(34, unchecked((int)0xFFFFFFFE));
        }

        private async void OnShown(object sender, EventArgs e)
        {
            try
            {
                // Allow WebView2 to select hardware compositing. The software path is opt-in.
                string args = "--renderer-process-limit=1 "
                    + "--disable-extensions --disable-background-networking --disable-sync --disable-component-update "
                    + "--disable-features=msWebOOUI,msPdfOOUI,msSmartScreenProtection "
                    + "--disk-cache-size=33554432 --disable-background-mode --disable-domain-reliability "
                    + "--disable-client-side-phishing-detection --disable-default-apps --no-first-run";
                if (Environment.GetEnvironmentVariable("SOUNDTRACK_SOFTWARE_RENDERING") == "1")
                    args += " --disable-gpu --enable-low-end-device-mode";
                if (_debugPort.Length > 0) args += " --remote-debugging-port=" + _debugPort;
                var options = new CoreWebView2EnvironmentOptions(args);
                var env = await CoreWebView2Environment.CreateAsync(null, _userDataDir, options);
                _web = new WebView2();
                _web.Dock = DockStyle.Fill;
                _web.DefaultBackgroundColor = Color.FromArgb(DarkBg, DarkBg2, DarkBg3);
                Controls.Add(_web);
                await _web.EnsureCoreWebView2Async(env);
                CoreWebView2 core = _web.CoreWebView2;

                TrySet(delegate { core.Settings.AreDefaultContextMenusEnabled = false; });
                TrySet(delegate { core.Settings.AreDevToolsEnabled = _debugPort.Length > 0; });
                TrySet(delegate { core.Settings.IsStatusBarEnabled = false; });
                TrySet(delegate { core.Settings.IsZoomControlEnabled = false; });
                TrySet(delegate { core.Settings.IsSwipeNavigationEnabled = false; });
                TrySet(delegate { core.Settings.IsBuiltInErrorPageEnabled = false; });
                TrySet(delegate { core.Settings.IsPasswordAutosaveEnabled = false; });
                TrySet(delegate { core.Settings.IsGeneralAutofillEnabled = false; });

                // Keep audio running while minimized, but let WebView2 discard caches.
                bool minimized = false;
                Resize += delegate
                {
                    bool next = WindowState == FormWindowState.Minimized;
                    if (minimized == next) return;
                    minimized = next;
                    TrySet(delegate {
                        core.MemoryUsageTargetLevel = next
                            ? CoreWebView2MemoryUsageTargetLevel.Low
                            : CoreWebView2MemoryUsageTargetLevel.Normal;
                    });
                };
                core.WebMessageReceived += OnWebMessage;
                TrySet(delegate { core.IsDocumentPlayingAudioChanged += delegate {
                    if (core.IsDocumentPlayingAudio) RefreshMixer();
                }; });
                core.NavigationCompleted += delegate { ApplyTheme(); };
                core.NewWindowRequested += delegate(object s, CoreWebView2NewWindowRequestedEventArgs ev)
                {
                    ev.Handled = true;
                    try { if (ev.Uri.StartsWith("http")) System.Diagnostics.Process.Start(ev.Uri); } catch { }
                };
                core.ProcessFailed += delegate { try { Close(); } catch { } };

                _web.Source = new Uri(_url);
            }
            catch (Exception ex)
            {
                MessageBox.Show("桌面窗口初始化失败：\n" + ex.Message, "声轨", MessageBoxButtons.OK, MessageBoxIcon.Error);
                Close();
            }
        }

        private static void TrySet(Action action)
        {
            try { action(); } catch { }
        }

        private void OnWebMessage(object sender, CoreWebView2WebMessageReceivedEventArgs e)
        {
            Uri origin;
            if (!Uri.TryCreate(e.Source, UriKind.Absolute, out origin) ||
                origin.GetLeftPart(UriPartial.Authority) != new Uri(_url).GetLeftPart(UriPartial.Authority)) return;
            string msg;
            try { msg = e.TryGetWebMessageAsString(); } catch { return; }
            if (string.IsNullOrEmpty(msg)) return;
            if (msg == "minimize")
            {
                WindowState = FormWindowState.Minimized;
            }
            else if (msg == "toggle-maximize" || msg == "maximize")
            {
                ToggleMaximize();
            }
            else if (msg == "close")
            {
                Close();
            }
            else if (msg == "drag")
            {
                if (_maximized)
                {
                    _maximized = false;
                    Bounds = _restoreBounds;
                    ApplyTheme();
                }
                NativeDrag(HTCAPTION);
            }
            else if (msg.StartsWith("resize:"))
            {
                string edge = msg.Substring(7);
                int code = 0;
                if (edge == "left") code = HTLEFT;
                else if (edge == "right") code = HTRIGHT;
                else if (edge == "top") code = HTTOP;
                else if (edge == "top-left") code = HTTOPLEFT;
                else if (edge == "top-right") code = HTTOPRIGHT;
                else if (edge == "bottom") code = HTBOTTOM;
                else if (edge == "bottom-left") code = HTBOTTOMLEFT;
                else if (edge == "bottom-right") code = HTBOTTOMRIGHT;
                if (code != 0)
                {
                    if (_maximized)
                    {
                        _maximized = false;
                        Bounds = _restoreBounds;
                        ApplyTheme();
                    }
                    NativeDrag(code);
                }
            }
            else if (msg == "pick-download-dir" && !_choosingFolder)
            {
                // Show modal UI after returning from the WebView2 event callback.
                _choosingFolder = true;
                BeginInvoke(new Action(delegate
                {
                    try
                    {
                        using (var dialog = new FolderBrowserDialog())
                        {
                            dialog.Description = "选择声轨的下载位置";
                            if (dialog.ShowDialog(this) == DialogResult.OK && !IsDisposed &&
                                _web.Source.GetLeftPart(UriPartial.Authority) == origin.GetLeftPart(UriPartial.Authority))
                                _web.CoreWebView2.PostWebMessageAsString("download-dir:" + dialog.SelectedPath);
                        }
                    }
                    finally { _choosingFolder = false; }
                }));
            }
            else if (msg == "glass:on" || msg == "glass:off")
            {
                if (_glass != null) _glass.Request(_web, msg == "glass:on");
            }
            else if (msg == "audio-started")
            {
                RefreshMixer();
            }
            else if (msg.StartsWith("theme:"))
            {
                string theme = msg.Substring(6);
                if (theme == "glass") theme = "ivory";
                if (_iconTheme == theme) return;
                SetThemeIcon(theme);
                RefreshMixer();
                _dark = _iconTheme != "ivory";
                ApplyTheme();
            }
        }

        private void NativeDrag(int hitCode)
        {
            ReleaseCapture();
            SendMessage(Handle, WM_NCLBUTTONDOWN, (IntPtr)hitCode, IntPtr.Zero);
        }

        private void ToggleMaximize()
        {
            if (!_maximized)
            {
                _restoreBounds = Bounds;
                Rectangle wa = Screen.FromControl(this).WorkingArea;
                _maximized = true;
                Bounds = wa;
            }
            else
            {
                _maximized = false;
                Rectangle rb = _restoreBounds;
                if (rb.Width >= MinimumSize.Width && rb.Height >= MinimumSize.Height) Bounds = rb;
                else Bounds = new Rectangle(rb.X, rb.Y, MinimumSize.Width, MinimumSize.Height);
            }
            ApplyTheme();
        }

        protected override void WndProc(ref Message m)
        {
            if (_glass != null) _glass.OnMessage(m);
            if (m.Msg == WM_NCLBUTTONDBLCLK && m.WParam.ToInt64() == HTCAPTION)
            {
                // 自定义标题栏双击：自行切换最大化，避免 DefWindowProc 额外处理
                ToggleMaximize();
                m.Result = IntPtr.Zero;
                return;
            }
            base.WndProc(ref m);
        }

        private void RestoreBoundsFromDisk(float scale)
        {
            try
            {
                if (!File.Exists(_boundsFile)) return;
                string[] parts = File.ReadAllText(_boundsFile).Trim().Split(',');
                if (parts.Length != 4) return;
                int l = int.Parse(parts[0]), t = int.Parse(parts[1]), w = int.Parse(parts[2]), h = int.Parse(parts[3]);
                var candidate = new Rectangle(l, t, w, h);
                bool visible = false;
                foreach (Screen s in Screen.AllScreens)
                {
                    Rectangle inter = Rectangle.Intersect(s.WorkingArea, candidate);
                    if (inter.Width >= 320 && inter.Height >= 200) { visible = true; break; }
                }
                if (!visible) return;
                Rectangle wa = Screen.FromRectangle(candidate).WorkingArea;
                if (w < MinimumSize.Width) w = MinimumSize.Width;
                if (h < MinimumSize.Height) h = MinimumSize.Height;
                if (w > wa.Width) w = wa.Width;
                if (h > wa.Height) h = wa.Height;
                if (l + w > wa.Right) l = wa.Right - w;
                if (t + h > wa.Bottom) t = wa.Bottom - h;
                if (l < wa.Left) l = wa.Left;
                if (t < wa.Top) t = wa.Top;
                StartPosition = FormStartPosition.Manual;
                Location = new Point(l, t);
                Size = new Size(w, h);
            }
            catch { }
        }

        private void OnClosing(object sender, FormClosingEventArgs e)
        {
            try
            {
                Rectangle b = _maximized ? _restoreBounds : Bounds;
                if (b.Width >= 200 && b.Height >= 200)
                    File.WriteAllText(_boundsFile, b.X + "," + b.Y + "," + b.Width + "," + b.Height);
            }
            catch { }
            try { if (_web != null) _web.Dispose(); } catch { }
        }

        [STAThread]
        private static void Main(string[] args)
        {
            try { SetProcessDPIAware(); } catch { }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            if (args.Length < 3)
            {
                MessageBox.Show("用法：SoundtrackHost.exe <url> <userDataDir> <boundsFile>", "声轨");
                return;
            }
            try { Directory.CreateDirectory(args[1]); } catch { }
            Application.Run(new MainForm(args[0], args[1], args[2]));
        }
    }
}
