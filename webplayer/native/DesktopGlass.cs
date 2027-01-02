using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Win32;
using Microsoft.Web.WebView2.WinForms;

namespace SoundtrackHost
{
    // One blur for the top-level window. WebView2 draws the theme tint and the UI.
    internal sealed class DesktopGlass : IDisposable
    {
        [StructLayout(LayoutKind.Sequential)]
        private struct Accent { public int State, Flags, Color, Animation; }
        [StructLayout(LayoutKind.Sequential)]
        private struct Attribute { public int Key; public IntPtr Data; public UIntPtr Size; }
        [DllImport("user32.dll")]
        private static extern bool SetWindowCompositionAttribute(IntPtr hwnd, ref Attribute attr);
        [DllImport("dwmapi.dll")]
        private static extern int DwmIsCompositionEnabled(out bool ready);
        [DllImport("user32.dll")]
        private static extern IntPtr RegisterPowerSettingNotification(IntPtr hwnd, ref Guid id, uint flags);
        [DllImport("user32.dll")]
        private static extern bool UnregisterPowerSettingNotification(IntPtr token);

        // Windows 11 reports standard Energy Saver separately from legacy Battery Saver.
        private static readonly Guid Energy = new Guid("550e8400-e29b-41d4-a716-446655440000");
        private static readonly Guid Battery = new Guid("e00958c0-c213-4ace-ac77-fecced2eeea5");
        private readonly Form _window;
        private readonly int _build;
        private readonly Color _base;
        private readonly IntPtr _notification;
        private readonly Guid _setting;
        private bool _saving, _active, _requested;
        private string _reported;
        private WebView2 _web;

        public DesktopGlass(Form window)
        {
            _window = window;
            _base = window.BackColor;
            try
            {
                int.TryParse(Registry.GetValue(@"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Windows NT\CurrentVersion",
                    "CurrentBuildNumber", "") as string, out _build);
                Guid id = _build >= 26100 ? Energy : Battery;
                _setting = id;
                _notification = RegisterPowerSettingNotification(window.Handle, ref id, 0);
            }
            catch (Exception) { /* Unavailable APIs keep the opaque surface. */ }
        }

        private bool SetBlur(bool on)
        {
            var accent = new Accent();
            if (on)
            {
                // Acrylic on Windows 11 requires nonzero alpha. Windows 10 uses blur behind.
                accent.State = _build >= 22000 ? 4 : 3;
                if (accent.State == 4) accent.Color = 0x01000000;
            }
            int size = Marshal.SizeOf(typeof(Accent));
            var attr = new Attribute { Key = 19, Size = (UIntPtr)size, Data = Marshal.AllocHGlobal(size) };
            try
            {
                Marshal.StructureToPtr(accent, attr.Data, false);
                return SetWindowCompositionAttribute(_window.Handle, ref attr);
            }
            finally { Marshal.FreeHGlobal(attr.Data); }
        }

        private string Availability()
        {
            if (!_requested) return "off";
            if (_saving) return "energy";
            if (SystemInformation.HighContrast) return "contrast";
            if (SystemInformation.TerminalServerSession) return "remote";
            if (Convert.ToInt32(Registry.GetValue(
                @"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "EnableTransparency", 1)) == 0) return "transparency";
            bool ready;
            if (_build < 10240 || _notification == IntPtr.Zero ||
                DwmIsCompositionEnabled(out ready) != 0 || !ready) return "unavailable";
            return "ready";
        }

        private void Opaque()
        {
            _active = false;
            _window.BackColor = _base;
            try { _web.DefaultBackgroundColor = _base; }
            finally { SetBlur(false); }
        }

        public void Request(WebView2 web, bool enabled)
        {
            _web = web;
            _requested = enabled;
            _reported = null; // A reload also needs the current state.
            Refresh();
        }

        public void Refresh()
        {
            if (_web == null || _web.IsDisposed || _web.CoreWebView2 == null || !_window.IsHandleCreated) return;
            string state;
            try
            {
                state = Availability();
                if (state == "ready" && !_active)
                {
                    if (SetBlur(true))
                    {
                        _active = true;
                        _window.BackColor = Color.Black;
                        _web.DefaultBackgroundColor = Color.Transparent;
                    }
                    else state = "unavailable";
                }
                else if (state != "ready" && _active) Opaque();
            }
            catch (Exception)
            {
                state = "unavailable";
                if (_active) try { Opaque(); } catch (Exception) { }
            }
            if (state == _reported) return;
            try
            {
                _web.CoreWebView2.PostWebMessageAsString("glass:" + state);
                _reported = state;
            }
            catch (InvalidOperationException) { /* Navigation or shutdown. */ }
        }

        public void OnMessage(Message message)
        {
            // WM_POWERBROADCAST / PBT_POWERSETTINGCHANGE, followed by a DWORD.
            if (message.Msg == 0x218 && message.WParam.ToInt64() == 0x8013 && message.LParam != IntPtr.Zero)
            {
                IntPtr data = message.LParam;
                if ((Guid)Marshal.PtrToStructure(data, typeof(Guid)) != _setting ||
                    Marshal.ReadInt32(data, 16) != 4) return;
                _saving = Marshal.ReadInt32(data, 20) != 0;
            }
            else if (message.Msg != 0x1A && message.Msg != 0x31A && message.Msg != 0x31E &&
                     message.Msg != 0x7E) return; // Settings, theme, composition or display change.
            if (_requested && _window.IsHandleCreated && !_window.Disposing)
                _window.BeginInvoke(new Action(Refresh));
        }

        public void Dispose()
        {
            _web = null;
            if (_notification != IntPtr.Zero) UnregisterPowerSettingNotification(_notification);
        }
    }
}
