"""网页版设置持久化：启用的音乐源、搜索深度/时长、自动更新开关。

存放在 webplayer/settings.json，跨浏览器、跨重启生效。
"""
import copy
import json
import os
import threading

from flask import Blueprint, jsonify, request

from download_paths import checked_dir
from sources_config import SUPPORTED_SOURCES, SOURCE_ORDER

# 默认只启用这 10 个源（其余 42 个仍保留在设置里，可随时勾选启用）。
DEFAULT_ENABLED = [
    'QQMusicClient', 'KugouMusicClient', 'SodaMusicClient', 'NeteaseMusicClient',
    'BilibiliMusicClient', 'YouTubeMusicClient', 'AppleMusicClient',
    'XimalayaMusicClient', 'LRTSMusicClient', 'QingtingMusicClient',
]
DEFAULT_SETTINGS = {
    'enabledSources': list(DEFAULT_ENABLED),
    'search': {'timeout': 50, 'perSource': 50},
    'indexMode': True,
    'autoUpdate': True,
    'downloadDir': '',
}

_lock = threading.RLock()
_file = None
_data = None


def _clamp_int(v, lo, hi, default):
    try:
        n = int(round(float(v)))
    except Exception:
        return default
    return max(lo, min(hi, n))


def _normalize(raw, base=None):
    base = copy.deepcopy(base or DEFAULT_SETTINGS)
    if not isinstance(raw, dict):
        return base
    out = copy.deepcopy(base)
    if isinstance(raw.get('downloadDir'), str) and raw['downloadDir']:
        path = raw['downloadDir']
        if os.path.isabs(path):
            out['downloadDir'] = path
    if 'enabledSources' in raw and isinstance(raw['enabledSources'], list):
        seen, cleaned = set(), []
        for sid in raw['enabledSources']:
            if isinstance(sid, str) and sid in SUPPORTED_SOURCES and sid not in seen:
                seen.add(sid)
                cleaned.append(sid)
        if cleaned:
            out['enabledSources'] = cleaned
    if isinstance(raw.get('search'), dict):
        s = raw['search']
        out['search']['timeout'] = _clamp_int(s.get('timeout', out['search']['timeout']), 5, 300, out['search']['timeout'])
        out['search']['perSource'] = _clamp_int(s.get('perSource', out['search']['perSource']), 1, 200, out['search']['perSource'])
    if isinstance(raw.get('indexMode'), bool):
        out['indexMode'] = raw['indexMode']
    if isinstance(raw.get('autoUpdate'), bool):
        out['autoUpdate'] = raw['autoUpdate']
    return out


def _load_from_disk():
    try:
        with open(_file, 'r', encoding='utf-8') as fp:
            raw = json.load(fp)
        return _normalize(raw)
    except Exception:
        return copy.deepcopy(DEFAULT_SETTINGS)


def _save_to_disk(data):
    saved = dict(data)
    if saved['downloadDir'] == DEFAULT_SETTINGS['downloadDir']:
        saved['downloadDir'] = ''
    tmp = _file + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fp:
        json.dump(saved, fp, ensure_ascii=False, indent=2)
    os.replace(tmp, _file)


def get():
    with _lock:
        return copy.deepcopy(_data)


def update(patch):
    """合并并校验部分更新；返回最新设置。"""
    with _lock:
        global _data
        new = _normalize(patch, base=_data)
        if 'downloadDir' in patch:
            value = patch['downloadDir']
            if not isinstance(value, str):
                raise ValueError('下载目录必须是字符串')
            new['downloadDir'] = checked_dir(value or DEFAULT_SETTINGS['downloadDir'], probe=True)
        _save_to_disk(new)
        _data = new
        return copy.deepcopy(_data)


def register(app, settings_path):
    global _file, _data
    _file = settings_path
    DEFAULT_SETTINGS['downloadDir'] = os.path.abspath(os.path.join(os.path.dirname(_file), 'downloads'))
    _data = _load_from_disk()
    bp = Blueprint('settings_api', __name__, url_prefix='/api')

    @bp.route('/settings', methods=['GET'])
    def api_get_settings():
        return jsonify({'settings': get(), 'defaults': copy.deepcopy(DEFAULT_SETTINGS)})

    @bp.route('/settings', methods=['POST'])
    def api_post_settings():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({'ok': False, 'error': '请提交 JSON 设置对象'}), 400
        with _lock:
            before = copy.deepcopy(_data)
            # 若请求里包含 enabledSources 且为空列表，则拒绝（至少保留一个源）
            if 'enabledSources' in payload:
                ids = payload['enabledSources']
                if not isinstance(ids, list) or not any(isinstance(s, str) and s in SUPPORTED_SOURCES for s in ids):
                    return jsonify({'ok': False, 'error': '至少需要启用一个音乐源'}), 400
            try:
                after = update(payload)
            except ValueError as err:
                return jsonify({'ok': False, 'error': str(err)}), 400
            except OSError:
                return jsonify({'ok': False, 'error': '无法保存设置，请检查项目目录权限'}), 500
            return jsonify({'ok': True, 'settings': after, 'previousAutoUpdate': before.get('autoUpdate')})

    app.register_blueprint(bp)
