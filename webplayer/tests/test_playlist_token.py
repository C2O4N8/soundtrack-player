"""Offline playlist recovery test with a temporary catalog and no remote requests."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from flask import Flask
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import playlists


class PlaylistTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        f = Path(tmp.name) / 'playlists.json'
        items = [
            dict(id='part', sourceKey='BilibiliMusicClient', biliRaw={'bvid': 'demo', '_part_cid': 2}),
            dict(id='generic', sourceKey='example', indexRaw={'id': 'test'}),
            dict(id='remote', title='Demo', artist='Tester', remote={'url': 'https://example.invalid/asset'}),
            dict(id='stale'),
        ]
        f.write_text(json.dumps({'playlists': [dict(id='p', items=items)]}), encoding='utf-8')
        app = Flask(__name__)
        playlists.register(app, str(f))
        self.client = app.test_client()
        self.url = '/api/playlists/p/items/{}/token'
        local = patch.object(playlists.local_library, 'list_items', return_value=[])
        self.local = local.start()
        self.addCleanup(local.stop)

    def test_reorder(self):
        add = lambda name: self.client.post('/api/playlists', json={'name': name}).get_json()['playlist']['id']
        a, b = add('A'), add('B')
        ids = ['p', a, b]
        def save(order):
            return self.client.post('/api/playlists/reorder', json={'expected': ids, 'order': order})
        for invalid in (['p', b], [a, a, b], ['p', a, 'other'], [None, a, b]):
            self.assertEqual(save(invalid).status_code, 400)
        with patch.object(playlists, '_save', side_effect=OSError):
            self.assertEqual(save(ids[::-1]).status_code, 500)
        self.assertEqual(save(ids[::-1]).status_code, 200)
        self.assertEqual(save(ids).status_code, 409)
        playlists.init(playlists._file)
        self.assertEqual([pl['id'] for pl in playlists._data['playlists']], ids[::-1])
        self.assertEqual(playlists._find('p')['items'][0]['id'], 'part')

    def test_recovery(self):
        with patch.object(playlists.search_engine, 'REGISTRY') as registry, \
             patch.object(playlists.source_index, 'is_index_source', return_value=True), \
             patch.object(playlists.source_index, 'build_stub_from_raw', return_value=object()):
            registry.add_index.return_value = 'part'
            registry.add_generic_index.return_value = 'generic'
            registry.add_snapshot.return_value = 'remote'
            for item in ('part', 'generic', 'remote'):
                self.assertEqual(self.client.post(self.url.format(item)).get_json(), {'token':item})
                self.assertEqual(self.client.get('/api/playlist/stream/p/' + item).location, '/api/stream/' + item)
            self.assertEqual(registry.add_index.call_args.args[0]['_part_cid'], 2)
            for item in ('stale', 'missing'):
                self.assertEqual(self.client.post(self.url.format(item)).status_code, 404)

    def test_local(self):
        self.local.return_value = [dict(id='abc', song_name='Demo', singers='Tester')]
        with patch.object(playlists.search_engine, 'REGISTRY') as registry:
            res = self.client.post(self.url.format('remote'))
            self.assertEqual(res.status_code, 409)
            self.assertTrue(res.get_json()['downloaded'])
            self.assertEqual(self.client.get('/api/playlist/stream/p/remote').location, '/api/local/abc')
            registry.add_snapshot.assert_not_called()

    def test_atomic_creation_and_input_validation(self):
        for name in [None, ' ', [], '曲' * 61]:
            self.assertEqual(self.client.post('/api/playlists', json=dict(name=name)).status_code, 400)
            self.assertEqual(self.client.patch('/api/playlists/p', json=dict(name=name)).status_code, 400)
        self.assertEqual(self.client.post('/api/playlists', json=['demo']).status_code, 400)
        for body, status in [({}, 400), ({'localId': []}, 400), ({'token': 1}, 400),
                             ({'localId': 'x', 'token': 't'}, 400),
                             ({'localId': '../song.mp3'}, 404), ({'localId': 'deleted'}, 404)]:
            self.assertEqual(self.client.post('/api/playlists/p/items', json=body).status_code, status)
        self.assertEqual(self.client.post('/api/playlists', json={'name': 'New', 'localId': 'deleted'}).status_code, 404)
        self.assertEqual(len(self.client.get('/api/playlists').json['playlists']), 1)
        with patch.object(playlists.search_engine, 'REGISTRY') as reg:
            reg.get.return_value = {'song_info': SimpleNamespace(song_name='Song', singers='Artist')}
            pl = self.client.post('/api/playlists', json={'name': 'New', 'token': 'test'}).json['playlist']
            self.assertEqual(pl['items'][0]['title'], 'Song')
            self.local.return_value = [dict(id='x', song_name='Song', singers='Artist')]
            self.assertTrue(self.client.post('/api/playlists/' + pl['id'] + '/items', json={'localId':'x'}).json['duplicate'])


class LocalPlaylistIntegrationTest(unittest.TestCase):
    def test_pinned_recording_persistence_and_removal(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(playlists.local_library, '_ffprobe_duration', return_value=''):
            root = Path(tmp)
            library = root / 'downloads'
            library.mkdir()
            external = root / 'outside'
            external.mkdir()
            path = str(root / 'playlists.json')
            app = Flask(__name__)
            playlists.local_library.register(app, str(library))
            playlists.register(app, path)
            c = app.test_client()
            ids = []
            for i, folder in enumerate([library, external]):
                f = folder / 'clip.wav'
                f.write_bytes(b'fixture' + bytes([i]))
                meta = SimpleNamespace(song_name='Same', singers='Artist', lyric='marker-' + str(i))
                ids.append(playlists.local_library.remember(str(f), meta))
            other = external / 'private.wav'
            other.write_bytes(b'not registered')
            created = c.post('/api/playlists', json={'name': '本地歌单', 'localId': ids[1], 'title': 'forged'})
            self.assertEqual(created.status_code, 200)
            pl = created.json['playlist']
            self.assertEqual(pl['items'][0]['title'], 'Same')
            self.assertNotIn(str(external), Path(path).read_text(encoding='utf-8'))
            playlist = '/api/playlists/' + pl['id']
            add = playlist + '/items'
            self.assertEqual(c.post(add, json={'localId': ids[1]}).status_code, 409)
            self.assertEqual(c.post(add, json={'localId': str(other)}).status_code, 404)
            self.assertEqual(c.post(add, json={'localId': ids[0]}).status_code, 200)
            playlists.init(path)
            items = c.get('/api/playlists').json['playlists'][0]['items']
            self.assertEqual([it['localId'] for it in items], ids[::-1])
            self.assertTrue(all(it['downloaded'] for it in items))
            ref = pl['id'] + '/' + items[0]['id']
            stream = '/api/playlist/stream/' + ref
            self.assertEqual(c.get(stream).location, '/api/local/' + ids[1])
            self.assertEqual(c.get('/api/playlist/lyric/' + ref).json, {'lyric': 'marker-1'})
            self.assertEqual(c.post(add + '/' + items[0]['id'] + '/token').status_code, 409)
            self.assertEqual(c.delete('/api/library/' + ids[1]).status_code, 200)
            self.assertEqual(c.get(stream).status_code, 404)
            self.assertFalse(c.get('/api/playlists').json['playlists'][0]['items'][0]['downloaded'])
            self.assertEqual(c.delete(add + '/' + items[0]['id']).status_code, 200)
            self.assertEqual(c.delete(playlist).status_code, 200)
            self.assertTrue((library / 'clip.wav').exists() and other.exists())


if __name__ == '__main__':
    unittest.main()
