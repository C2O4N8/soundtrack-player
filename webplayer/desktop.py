"""声轨 · 独立桌面窗口启动器。

窗口本身由原生宿主 native/SoundtrackHost.exe（.NET WinForms + 系统 WebView2）提供：
内存占用远低于 Python/pywebview 宿主，关闭按钮可靠退出。本文件只负责：
  1) 读取 / 随机选择高位端口（port.txt）
  2) 若本地服务未运行则以隐藏子进程启动 app.py，窗口关闭后结束它
  3) 启动原生宿主并等待其退出；宿主缺失时尝试用 native/build.ps1 编译，失败则回退浏览器
"""
import os
import random
import socket
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
NATIVE_DIR = os.path.join(HERE, 'native')
HOST_EXE = os.path.join(NATIVE_DIR, 'SoundtrackHost.exe')


def resolve_port():
    env = os.environ.get('PORT')
    if env:
        try:
            p = int(env)
            if 1024 <= p <= 65535:
                return p
        except Exception:
            pass
    pf = os.path.join(HERE, 'port.txt')
    try:
        with open(pf, 'r', encoding='utf-8') as fp:
            p = int(fp.read().strip())
        if 1024 <= p <= 65535:
            return p
    except Exception:
        pass
    for _ in range(30):
        p = random.randint(20000, 60000)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(('127.0.0.1', p))
            except OSError:
                continue
        try:
            with open(pf, 'w', encoding='utf-8') as fp:
                fp.write(str(p))
        except Exception:
            pass
        return p
    return 5000


def healthy(port, timeout=0.8):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/settings', timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def wait_healthy(port, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        if healthy(port, 0.6):
            return True
        time.sleep(0.35)
    return False


def ensure_host():
    if os.path.isfile(HOST_EXE):
        return True
    script = os.path.join(NATIVE_DIR, 'build.ps1')
    if not os.path.isfile(script):
        return False
    try:
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', script],
                       cwd=NATIVE_DIR, timeout=90, creationflags=flags,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    return os.path.isfile(HOST_EXE)


def main():
    port = resolve_port()
    url = f'http://127.0.0.1:{port}/?desktop=1'
    proc = None
    if not healthy(port):
        import app_update
        if app_update.apply_pending():
            os.execv(sys.executable, [sys.executable, '-X', 'utf8', __file__])
        env = os.environ.copy()
        tools = os.path.join(os.path.dirname(HERE), 'tools', 'bin')
        if os.path.isdir(tools):
            env['PATH'] = tools + os.pathsep + env.get('PATH', '')
        out = open(os.path.join(HERE, 'server.log'), 'ab')
        err = open(os.path.join(HERE, 'server.err.log'), 'ab')
        proc = subprocess.Popen(
            [sys.executable, '-X', 'utf8', os.path.join(HERE, 'app.py')],
            cwd=HERE, env=env, stdout=out, stderr=err,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        if not wait_healthy(port, 30):
            try:
                proc.terminate()
            except Exception:
                pass
            raise SystemExit('本地服务启动失败，请查看 server.err.log')

    try:
        if ensure_host():
            data_dir = os.path.join(HERE, 'webview_data')
            os.makedirs(data_dir, exist_ok=True)
            bounds_file = os.path.join(HERE, 'window_bounds.txt')
            # Limit WebView2 GPU memory by default. Explicit 0 lets the runtime
            # choose hardware compositing on high-refresh displays.
            host_env = os.environ.copy()
            host_env.setdefault('SOUNDTRACK_SOFTWARE_RENDERING', '1')
            subprocess.run([HOST_EXE, url, data_dir, bounds_file], cwd=NATIVE_DIR, env=host_env)
        else:
            import webbrowser
            print('未找到原生桌面宿主，已在默认浏览器打开：', url)
            webbrowser.open(url)
            if proc is not None:
                try:
                    proc.wait()
                except KeyboardInterrupt:
                    pass
    finally:
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


if __name__ == '__main__':
    main()
