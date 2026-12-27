"""Run with the project's Python environment. No network or real library data needed."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import app
from search_engine import TrackRegistry


class CacheTest(unittest.TestCase):
    def test_recent_and_resolving_survive(self):
        registry = TrackRegistry()
        with patch('search_engine.time.monotonic', return_value=0) as clock:
            ids = [registry.add_snapshot(object(), 'mock') for _ in range(3100)]
            registry.get(ids[2])['resolve_state'] = 'resolving'
            clock.return_value = 700
            registry.touch([ids[0]])
            registry.get(ids[1])
            clock.return_value = 800
            registry.touch([ids[3]])
            self.assertEqual(set(registry._tracks), set(ids[:4]))
            self.assertEqual(set(registry._last_used), set(ids[:4]))
            registry.get(ids[2])['resolve_state'] = 'resolved'
            clock.return_value = 4000
            registry.touch([])
            self.assertFalse(registry._tracks)

    def test_request_validation(self):
        client = app.test_client()
        for data in ({}, [3], ['x'], ['a' * 16] * 20001):
            self.assertEqual(client.post('/api/tracks/touch', json=data).status_code, 400)
        self.assertEqual(client.post('/api/tracks/touch', json=['a' * 16]).status_code, 204)


if __name__ == '__main__':
    unittest.main()
