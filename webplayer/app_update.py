"""Stage official Soundtrack releases; apply between desktop sessions only."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
from zipfile import ZipFile

import requests

VERSION = '0.3.0'
REPO = 'C2O4N8/soundtrack-player'
ASSET = 'Soundtrack-Windows-x64.zip'
ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / '.soundtrack-update'
LIMIT = 64 * 1024 * 1024
_lock = threading.Lock()
_state = dict(current=VERSION, busy=False, available=False, message='')


def version(tag):
    if not isinstance(tag, str) or not re.fullmatch(r'v?[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}', tag):
        raise ValueError('invalid release version')
    return tuple(map(int, tag.lstrip('v').split('.')))


def release():
    r = requests.get(f'https://api.github.com/repos/{REPO}/releases/latest',
                     headers={'Accept':'application/vnd.github+json'}, timeout=(6, 12))
    r.raise_for_status()
    data = r.json()
    tag = data['tag_name']
    if data.get('prerelease') or data.get('draft') or version(tag) <= version(VERSION):
        return None
    asset = next(a for a in data['assets'] if a['name'] == ASSET)
    digest = asset.get('digest') or ''
    if not re.fullmatch('sha256:[a-f0-9]{64}', digest):
        raise ValueError('missing GitHub checksum')
    return {'tag': tag, 'digest': digest[7:]}


def checked_files(archive):
    files = {}
    size = 0
    for info in archive.infolist():
        name = info.filename
        if not re.fullmatch(r'(Soundtrack\.exe|setup\.cmd|musicdl-(desktop|web)\.cmd|README(\.zh-CN)?\.md|SECURITY\.md|'
                            r'webplayer/([a-z_]+\.py|requirements\.txt|native/(SoundtrackHost\.exe|restore_sdk\.py)|'
                            r'static/[a-zA-Z0-9_-]+\.(css|html|js|ico|svg)))', name):
            raise ValueError('unexpected path')
        size += info.file_size
        dest = ROOT / name
        if size > LIMIT or dest in files or dest.resolve() != dest or dest.is_symlink():
            raise ValueError('invalid archive')
        files[dest] = info
    for key in ('Soundtrack.exe','webplayer/app.py','webplayer/app_update.py','webplayer/static/index.html',
                'webplayer/native/SoundtrackHost.exe'):
        if ROOT / key not in files:
            raise ValueError('incomplete release')
    return files


def download(meta, proxy):
    if (ROOT / '.git').exists() or not (ROOT / 'Soundtrack.exe').is_file():
        raise ValueError('source checkout')
    STAGE.mkdir(exist_ok=True)
    if STAGE.resolve() != STAGE:
        raise ValueError('invalid staging directory')
    url = f"https://github.com/{REPO}/releases/download/{meta['tag']}/{ASSET}"
    if proxy:
        url = 'https://gh-proxy.com/' + url
    with tempfile.TemporaryDirectory(dir=STAGE) as tmp:
        package = Path(tmp) / ASSET
        digest = sha256()
        with requests.get(url, stream=True, timeout=(8, 30)) as r, package.open('wb') as fp:
            r.raise_for_status()
            for chunk in r.iter_content(131072):
                if fp.tell() + len(chunk) > LIMIT:
                    raise ValueError('oversized release')
                digest.update(chunk)
                fp.write(chunk)
        if digest.hexdigest() != meta['digest']:
            raise ValueError('checksum mismatch')
        with ZipFile(package) as z:
            checked_files(z)
        marker = Path(tmp) / 'pending.json'
        marker.write_text(json.dumps(meta), encoding='utf8')
        package.replace(STAGE / ASSET)
        marker.replace(STAGE / marker.name)


def apply_pending():
    marker = STAGE / 'pending.json'
    package = STAGE / ASSET
    if not marker.is_file() or (ROOT / '.git').exists() or STAGE.resolve() != STAGE:
        return False
    try:
        meta = json.loads(marker.read_text(encoding='utf8'))
        if version(meta['tag']) <= version(VERSION):
            marker.unlink()
            return False
        if package.stat().st_size > LIMIT or sha256(package.read_bytes()).hexdigest() != meta['digest']:
            raise ValueError('damaged package')
        with ZipFile(package) as z, tempfile.TemporaryDirectory(dir=STAGE) as folder:
            files = checked_files(z)
            replaced = []
            try:
                for n, (dest, member) in enumerate(files.items()):
                    temp = Path(folder) / str(n)
                    temp.write_bytes(z.read(member))
                    backup = None
                    if dest.exists():
                        backup = temp.with_suffix('.bak')
                        shutil.copy2(dest, backup)
                    temp.replace(dest)
                    replaced.append((dest, backup))
            except Exception:
                for dest, backup in reversed(replaced):
                    if backup is None:
                        dest.unlink(missing_ok=True)
                    else:
                        backup.replace(dest)
                raise
        marker.unlink()
        package.unlink(missing_ok=True)
        return True
    except Exception:
        _state.update(message='声轨升级未完成，请关闭其他实例后重试。')
        return False


def check(install=False, proxy=False):
    if not _lock.acquire(False):
        return
    try:
        _state.update(busy=True, message='正在检查声轨版本…')
        meta = release()
        if not meta:
            _state.update(available=False, latest=VERSION, message='声轨已是最新版本')
            return
        tag = meta['tag']
        _state.update(available=True, latest=tag, message='发现声轨 ' + tag)
        if not install:
            return
        _state.update(message='正在下载声轨 ' + tag)
        download(meta, proxy)
        _state.update(available=False, message=tag + ' 已校验，重新打开声轨即可更新')
    except Exception:
        _state.update(message='无法获取或校验声轨更新，请稍后重试。')
    finally:
        _state.update(busy=False)
        _lock.release()


def register(app, settings):
    from flask import jsonify, request

    @app.get('/api/app-update/status')
    def status():
        return jsonify(dict(_state))

    @app.post('/api/app-update/check')
    def manual():
        data = request.get_json(silent=True) or {}
        check(data.get('download') is True, data.get('proxy') is True)
        return status()


def auto(settings):
    if (settings.get('appAutoUpdate', True) and os.getenv('SOUNDTRACK_AUTO_UPDATE') != '0'
            and not (ROOT / '.git').exists() and (ROOT / 'Soundtrack.exe').exists()
            and not (STAGE / 'pending.json').exists()):
        threading.Thread(target=check, args=(True, settings.get('appProxy', False)), daemon=True).start()
