using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

internal static class SoundtrackLauncher
{
    [STAThread]
    private static void Main()
    {
        string root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
        string pythonw = Path.Combine(root, ".venv", "Scripts", "pythonw.exe");
        string desktop = Path.Combine(root, "webplayer", "desktop.py");
        string setup = Path.Combine(root, "setup.cmd");

        if (!File.Exists(desktop))
        {
            MessageBox.Show("文件不完整，请将整个 Soundtrack 文件夹解压到同一目录。", "声轨 · Soundtrack", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return;
        }

        if (!File.Exists(pythonw))
        {
            DialogResult result = MessageBox.Show("尚未安装运行依赖。是否现在打开 setup.cmd？", "声轨 · Soundtrack", MessageBoxButtons.YesNo, MessageBoxIcon.Information);
            if (result == DialogResult.Yes && File.Exists(setup))
            {
                Process.Start(new ProcessStartInfo { FileName = setup, WorkingDirectory = root, UseShellExecute = true });
            }
            return;
        }

        try
        {
            Process.Start(new ProcessStartInfo
            {
                FileName = pythonw,
                Arguments = "-X utf8 \"" + desktop + "\"",
                WorkingDirectory = Path.Combine(root, "webplayer"),
                UseShellExecute = false,
                CreateNoWindow = true,
                WindowStyle = ProcessWindowStyle.Hidden
            });
        }
        catch (Exception ex)
        {
            MessageBox.Show("启动失败：" + ex.Message, "声轨 · Soundtrack", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
