"""musicdl 版本检查与自动更新。

- 服务启动后自动检查 PyPI 上的 musicdl 最新版本（settings.autoUpdate 为真时）；
  发现新版本 → uv/pip 升级 → 校验可导入 → 自动重启服务加载新版本。
- 提供手动检查/立即更新 API，供网页顶部的「检查更新」按钮和设置面板使用。
"""
import os
import re
import shutil
import subprocess
import sys
import threading
import time

import requests
from flask import Blueprint, jsonify

PYPI_URL = 'https://pypi.org/pypi/musicdl/json'
_STATE_LOCK = threading.RLock()
_STATE = {
    'current': 'unknown', 'latest': None, 'updateAvailable': False,
    'checking': False, 'applying': False, 'lastCheck': None,
    'lastResult': '', 'autoUpdate': None,
}
_busy_check = threading.Lock()
_get_settings = None


def installed_version():
    try:
        from importlib.metadata import version
        return version('musicdl')
    except Exception:
        return 'unknown'


def _ver_tuple(v):
    nums = re.findall(r'\d+', str(v or ''))
    return tuple(int(x) for x in nums[:4]) if nums else (0,)


def _newer(latest, current):
    return _ver_tuple(latest) > _ver_tuple(current)


def snapshot():
    with _STATE_LOCK:
        out = dict(_STATE)
    out['current'] = installed_version() if not out['applying'] else out.get('current', installed_version())
    return out


def _set(**fields):
    with _STATE_LOCK:
        _STATE.update(fields)


def fetch_latest(timeout=10):
    r = requests.get(PYPI_URL, timeout=timeout, headers={'User-Agent': 'dsh-musicdl-webplayer-updater'})
    r.raise_for_status()
    data = r.json()
    version = (data.get('info') or {}).get('version')
    if not version:
        raise RuntimeError('PyPI 返回中没有版本号')
    return str(version)


def check_update(timeout=10):
    """同步查询最新版本并更新状态（不自动安装）。"""
    if _STATE.get('applying'):
        return snapshot()
    if not _busy_check.acquire(blocking=False):
        return snapshot()
    try:
        _set(checking=True, lastResult='正在检查 PyPI 上的 musicdl 最新版本…')
        try:
            latest = fetch_latest(timeout=timeout)
            current = installed_version()
            available = _newer(latest, current)
            msg = f'发现新版本 {latest}（当前 {current}）' if available else f'已是最新版本 {current}'
            _set(current=current, latest=latest, updateAvailable=available, lastResult=msg,
                 lastCheck=int(time.time()))
        except Exception as err:
            _set(current=installed_version(), lastResult='检查失败：' + str(err)[:160], lastCheck=int(time.time()))
    finally:
        _set(checking=False)
        _busy_check.release()
    return snapshot()


def _run(cmd, timeout=300, cwd=None):
    flags = 0x08000000 if os.name == 'nt' else 0  # CREATE_NO_WINDOW
    cp = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=flags, cwd=cwd)
    return cp.returncode, ((cp.stdout or '') + '\n' + (cp.stderr or '')).strip()


def _install_version(target):
    uv = shutil.which('uv') or shutil.which('uv.exe')
    if uv:
        cmd = [uv, 'pip', 'install', '--python', sys.executable, '--upgrade', f'musicdl=={target}']
    else:
        cmd = [sys.executable, '-m', 'pip', 'install', '--upgrade', '--disable-pip-version-check', f'musicdl=={target}']
    try:
        code, output = _run(cmd, timeout=300)
    except Exception as err:
        return False, f'安装命令执行失败: {err}'
    if code != 0:
        tail = ' | '.join([ln for ln in output.splitlines() if ln.strip()][-3:])
        return False, f'安装 musicdl=={target} 失败（exit {code}）: {tail[:240]}'
    return True, output


def _verify_version(target):
    webplayer = os.path.dirname(os.path.abspath(__file__))
    code = ('import importlib.metadata as m; print("VER=" + m.version("musicdl")); '
            'import sys; sys.path.insert(0, ' + repr(webplayer) + '); import musicdl; from musicdl import musicdl as _m; '
            'import app')   # 同时验证新版本 musicdl 能正常导入我们的网页版（索引模式/解析器适配）
    try:
        rc, out = _run([sys.executable, '-c', code], timeout=90, cwd=webplayer)
    except Exception as err:
        return False, str(err)
    if rc != 0:
        return False, out[-240:]
    m = re.search(r'VER=(\S+)', out)
    got = m.group(1) if m else 'unknown'
    if got != target:
        return False, f'安装后的版本为 {got}，期望 {target}'
    return True, got


def install_update(target=None, old=None, restart=True):
    """升级到目标版本；失败时回滚到旧版本。成功且 restart=True 时重启服务。"""
    target = target or _STATE.get('latest')
    old = old or installed_version()
    if not target:
        return False, '没有可更新的目标版本'
    _set(applying=True, lastResult=f'正在更新 musicdl 到 {target}…')
    ok, msg = _install_version(target)
    if ok:
        ok2, msg2 = _verify_version(target)
        if not ok2:
            ok, msg = False, f'更新后校验失败: {msg2}'
    if not ok:
        # 回滚到旧版本，避免留下装了一半的环境
        if old and old != 'unknown' and old != target:
            _set(lastResult=f'{msg}；正在回滚到 {old}…')
            try:
                _install_version(old)
                _verify_version(old)
            except Exception:
                pass
        _set(applying=False, current=installed_version(), lastResult=f'更新失败，已保留 {old}: {msg}'[:300])
        return False, _STATE['lastResult']
    will_restart = bool(restart and not os.environ.get('MUSICDL_UPDATER_NO_RESTART'))
    _set(applying=True, current=target, latest=target, updateAvailable=False,
         lastResult=f'已更新到 musicdl {target}' + ('，服务即将自动重启…' if will_restart else ''))
    if will_restart:
        time.sleep(0.8)
        try:
            restart_service()
        except Exception as err:
            _set(applying=False, lastResult=f'已安装 {target}，但自动重启失败，请手动重启服务：{err}'[:300])
            return False, _STATE['lastResult']
    else:
        _set(applying=False)
    return True, _STATE['lastResult']


def restart_service():
    """用当前虚拟环境 Python 启动一个新的 app.py 进程，然后退出旧进程。"""
    script = os.path.abspath(sys.argv[0] or __file__)
    # 如果 sys.argv[0] 是模块（-m），退回到同目录的 app.py
    if not script.lower().endswith('.py') or not os.path.exists(script):
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app.py')
    env = os.environ.copy()
    env['MUSICDL_RESTART_DELAY'] = '1.2'
    here = os.path.dirname(script)
    log_path = os.path.join(here, 'server.log')
    err_path = os.path.join(here, 'server.err.log')
    try:
        out = open(log_path, 'ab')
        err = open(err_path, 'ab')
    except Exception:
        out = err = subprocess.DEVNULL
    kwargs = dict(cwd=os.getcwd(), env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err, close_fds=True)
    if os.name == 'nt':
        kwargs['creationflags'] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kwargs['start_new_session'] = True
    subprocess.Popen([sys.executable, '-X', 'utf8', script], **kwargs)
    time.sleep(0.25)
    os._exit(0)


def start_auto_check(get_settings):
    """启动后台线程：稍等服务就绪后检查更新，必要时自动升级并重启。"""
    global _get_settings
    _get_settings = get_settings
    if os.environ.get('MUSICDL_AUTO_UPDATE') == '0':
        return

    def worker():
        time.sleep(2.5)
        try:
            settings = get_settings() if get_settings else {}
            auto = bool(settings.get('autoUpdate', True))
            _set(autoUpdate=auto)
            if not auto:
                _set(lastResult='自动更新已关闭（可在设置中开启）；可手动检查更新')
                return
            snap = check_update()
            if snap.get('updateAvailable') and snap.get('latest'):
                _set(lastResult=f"发现新版本 {snap['latest']}，正在自动更新…")
                install_update(target=snap['latest'], old=snap['current'], restart=True)
        except Exception as err:
            _set(applying=False, lastResult='自动更新异常：' + str(err)[:160])

    threading.Thread(target=worker, daemon=True, name='musicdl-auto-update').start()


def register(app, get_settings=None):
    _set(current=installed_version())
    bp = Blueprint('updater_api', __name__, url_prefix='/api/update')

    @bp.route('/status', methods=['GET'])
    def api_status():
        return jsonify(snapshot())

    @bp.route('/check', methods=['GET'])
    def api_check():
        return jsonify(check_update())

    @bp.route('/apply', methods=['POST'])
    def api_apply():
        snap = snapshot()
        if snap.get('applying'):
            return jsonify({'ok': True, 'message': '正在更新中，请稍候…'})
        if not snap.get('updateAvailable') or not snap.get('latest'):
            return jsonify({'ok': False, 'error': '当前已是最新版本'}), 400
        target, old = snap['latest'], snap['current']
        _set(applying=True, lastResult=f'正在更新 musicdl 到 {target}…')

        def job():
            ok, msg = install_update(target=target, old=old, restart=True)
            if not ok:
                _set(applying=False)

        threading.Thread(target=job, daemon=True, name='musicdl-manual-update').start()
        return jsonify({'ok': True, 'target': target, 'message': f'正在更新 musicdl 到 {target}，完成后服务会自动重启…'})

    app.register_blueprint(bp)
