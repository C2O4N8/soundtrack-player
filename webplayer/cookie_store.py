"""本地账号 Cookie 存储（可选）。

默认所有源都使用 musicdl 作者提供的公开 API；只有用户主动保存某个源的 Cookie 后，
该源的搜索/解析/下载客户端才会带上这些 Cookie（等价于账号登录）。

安全说明：Cookie 是登录凭证，本模块只保存在本机 webplayer/cookies.json（明文、权限
尽力收紧），绝不写入日志、播放列表或上送 GitHub。请阅读 README 的 Cookie 风险说明。
"""
import json
import os
import re
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'cookies.json')
_LOCK = threading.RLock()
MAX_TEXT = 32768
MAX_COOKIES = 120
_KEY_RE = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")

# 每个源的官网 / 登录入口（找不到对应官网的聚合站回退到必应搜索）
LOGIN_URLS = {
    'QQMusicClient': 'https://y.qq.com/', 'KugouMusicClient': 'https://www.kugou.com/',
    'StreetVoiceMusicClient': 'https://streetvoice.cn/', 'SodaMusicClient': 'https://music.douyin.com/',
    'FiveSingMusicClient': 'https://5sing.kugou.com/', 'NeteaseMusicClient': 'https://music.163.com/',
    'QianqianMusicClient': 'https://music.taihe.com/', 'MiguMusicClient': 'https://music.migu.cn/',
    'KuwoMusicClient': 'https://www.kuwo.cn/', 'BilibiliMusicClient': 'https://www.bilibili.com/',
    'BodianMusicClient': 'https://www.bodian.cn/', 'MOOVMusicClient': 'https://www.moov.hk/',
    'YouTubeMusicClient': 'https://music.youtube.com/', 'JooxMusicClient': 'https://www.joox.com/',
    'AppleMusicClient': 'https://music.apple.com/', 'JamendoMusicClient': 'https://www.jamendo.com/',
    'SoundCloudMusicClient': 'https://soundcloud.com/', 'DeezerMusicClient': 'https://www.deezer.com/',
    'QobuzMusicClient': 'https://www.qobuz.com/', 'SpotifyMusicClient': 'https://open.spotify.com/',
    'FMAMusicClient': 'https://freemusicarchive.org/', 'JioSaavnMusicClient': 'https://www.jiosaavn.com/',
    'OpenGameArtMusicClient': 'https://opengameart.org/', 'SunoMusicClient': 'https://suno.com/',
    'WikimediaCommonsMusicClient': 'https://commons.wikimedia.org/', 'AudiusMusicClient': 'https://audius.co/',
    'CCMixterMusicClient': 'https://ccmixter.org/', 'XimalayaMusicClient': 'https://www.ximalaya.com/',
    'LizhiMusicClient': 'https://www.lizhi.fm/', 'QingtingMusicClient': 'https://www.qtfm.cn/',
    'LRTSMusicClient': 'https://www.lrts.me/', 'ITunesMusicClient': 'https://podcasts.apple.com/',
}


def login_url(source_id, label=''):
    return LOGIN_URLS.get(source_id) or ('https://www.bing.com/search?q=' + urllib.parse.quote((label or source_id) + ' 官网 登录'))


def _load_raw():
    try:
        with open(FILE, 'r', encoding='utf-8') as fp:
            data = json.load(fp)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_raw(data):
    tmp = FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)
    os.replace(tmp, FILE)
    try:
        os.chmod(FILE, 0o600)
    except Exception:
        pass


def parse_cookies_text(text):
    """接受浏览器请求头格式（a=1; b=2）、JSON 对象或 Netscape cookies.txt 行。"""
    if isinstance(text, dict):
        pairs = list(text.items())
    else:
        if not isinstance(text, str):
            raise ValueError('Cookie 格式无效')
        if len(text) > MAX_TEXT:
            raise ValueError('Cookie 内容过长（上限 32KB）')
        s = text.strip()
        if not s:
            raise ValueError('Cookie 内容为空')
        if s.lower().startswith('cookie:'):
            s = s[7:].strip()
        if s.startswith('{'):
            try:
                obj = json.loads(s)
            except Exception:
                raise ValueError('JSON 格式无效')
            if not isinstance(obj, dict):
                raise ValueError('JSON 必须是 {"name": "value"} 对象')
            pairs = list(obj.items())
        else:
            pairs = []
            for line in s.splitlines():
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                if '\t' in line:
                    parts = line.split('\t')
                    if len(parts) >= 7:
                        pairs.append((parts[5], parts[6]))
                    continue
                for part in line.split(';'):
                    part = part.strip()
                    if not part or '=' not in part:
                        continue
                    k, v = part.split('=', 1)
                    pairs.append((k.strip(), v.strip()))
    cookies = {}
    for k, v in pairs:
        k = str(k).strip()
        if not k:
            continue
        if not _KEY_RE.match(k) or len(k) > 128:
            raise ValueError('Cookie 名称含非法字符：' + k[:30])
        if isinstance(v, (dict, list)) or v is None:
            raise ValueError('Cookie 值必须是字符串')
        vs = str(v).strip()
        if len(vs) > 8192:
            raise ValueError('Cookie 值过长')
        if '\r' in vs or '\n' in vs:
            raise ValueError('Cookie 值不能包含换行')
        cookies[k] = vs
    if not cookies:
        raise ValueError('没有解析到有效 Cookie，请使用 name=value; name2=value2 或 JSON 对象')
    if len(cookies) > MAX_COOKIES:
        raise ValueError('Cookie 数量过多（上限 120 个）')
    return cookies


def get_cookies(source_id):
    with _LOCK:
        entry = _load_raw().get(source_id)
        if isinstance(entry, dict) and isinstance(entry.get('cookies'), dict):
            return {str(k): str(v) for k, v in entry['cookies'].items()}
    return {}


def _status_from_entry(entry):
    if not isinstance(entry, dict) or not isinstance(entry.get('cookies'), dict) or not entry['cookies']:
        return {'configured': False, 'count': 0, 'names': [], 'updated_at': '', 'has_media_user_token': False}
    cookies = entry['cookies']
    return {'configured': True, 'count': len(cookies), 'names': sorted(str(k) for k in cookies.keys()),
            'updated_at': str(entry.get('updated_at') or ''), 'has_media_user_token': 'media-user-token' in cookies}


def status(source_id):
    with _LOCK:
        return _status_from_entry(_load_raw().get(source_id))


def set_cookies(source_id, text):
    cookies = parse_cookies_text(text)
    with _LOCK:
        data = _load_raw()
        data[source_id] = {'cookies': cookies, 'updated_at': time.strftime('%Y-%m-%d %H:%M:%S')}
        _save_raw(data)
        return _status_from_entry(data[source_id])


def clear(source_id):
    with _LOCK:
        data = _load_raw()
        if source_id in data:
            data.pop(source_id, None)
            _save_raw(data)
    return _status_from_entry(None)
