"""Offline playlist recovery test with a temporary catalog and no remote requests."""
import json
from pathlib import Path
import sys
import tempfile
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


if __name__ == '__main__':
    unittest.main()
