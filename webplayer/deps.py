"""外部命令行依赖自检：FFmpeg / FFprobe / N_m3u8DL-RE / Node.js（以及可选 MP4Box、mp4decrypt）。"""
import os
import shutil
import subprocess
import sys
import time

from flask import Blueprint, jsonify

HERE = os.path.dirname(os.path.abspath(__file__))
LOCAL_BIN = os.path.join(os.path.dirname(HERE), 'tools', 'bin')

TOOLS = [
    {'name': 'ffmpeg', 'label': 'FFmpeg', 'required_by': '音频转码与重封装（musicdl 上游部分下载路径需要）', 'args': ['-version'], 'optional': False},
    {'name': 'ffprobe', 'label': 'FFprobe', 'required_by': '探测音频格式与时长（随 FFmpeg 一起安装）', 'args': ['-version'], 'optional': False},
    {'name': 'N_m3u8DL-RE', 'label': 'N_m3u8DL-RE', 'required_by': 'HLS/DASH 分片流下载（musicdl 上游部分源需要）', 'args': ['--version'], 'optional': False},
    {'name': 'node', 'label': 'Node.js', 'required_by': 'YouTube Music 客户端解密脚本', 'args': ['--version'], 'optional': False},
    {'name': 'mp4decrypt', 'label': 'mp4decrypt (Bento4)', 'required_by': 'musicdl 上游部分媒体处理路径的可选工具（需使用已授权账号，并遵循上游说明）', 'args': [], 'optional': True},
    {'name': 'MP4Box', 'label': 'MP4Box (GPAC)', 'required_by': '备用 MP4 重封装工具（可选）', 'args': ['-version'], 'optional': True},
]

_cache = {'at': 0.0, 'data': None}


def _which(name):
    path_env = os.environ.get('PATH', '') or ''
    search = (path_env + os.pathsep + LOCAL_BIN) if path_env else LOCAL_BIN
    return shutil.which(name, path=search) or shutil.which(name)


def _version(exe, args):
    flags = 0x08000000 if os.name == 'nt' else 0
    try:
        cp = subprocess.run([exe] + list(args), capture_output=True, text=True, timeout=8,
                            errors='replace', creationflags=flags)
        out = (cp.stdout or '') + '\n' + (cp.stderr or '')
        for line in out.splitlines():
            s = line.strip()
            if s:
                return s[:90]
    except Exception:
        pass
    return ''


def check(force=False):
    now = time.time()
    if not force and _cache['data'] is not None and now - _cache['at'] < 10:
        return _cache['data']
    items = []
    for tool in TOOLS:
        exe = _which(tool['name'])
        ver = _version(exe, tool['args']) if exe else ''
        items.append({
            'name': tool['name'], 'label': tool['label'], 'found': bool(exe), 'path': exe or '',
            'version': ver, 'required_by': tool['required_by'], 'optional': tool['optional'],
        })
    data = {'ok': all(it['found'] or it['optional'] for it in items), 'local_bin': LOCAL_BIN, 'items': items}
    _cache.update(at=now, data=data)
    return data


def register(app):
    bp = Blueprint('deps_api', __name__, url_prefix='/api')

    @bp.route('/deps', methods=['GET'])
    def api_deps():
        return jsonify(check())

    app.register_blueprint(bp)
