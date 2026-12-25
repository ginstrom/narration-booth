import io
import json
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError
import wave

from test_booth import server, audio


class RunTest(unittest.TestCase):
    def test_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'script.md'
            script.write_text('## A\n01. First\n*Note*\n02. Second\n## B\n03. Third\n## A\n04. Last')
            def upload(times):
                return json.dumps(dict(target=60, notes=True, starts=times)).encode() + b'\n' + audio()
            with server(script) as (request, folder):
                for marks in ([0, .7, .2], [0, 4], [0, .2, .3, .4, .5]):
                    with self.assertRaises(HTTPError) as error:
                        request('/runs', upload(marks))
                    self.assertEqual(error.exception.code, 422)
                    error.exception.close()
                name = json.loads(request('/runs', upload([0, .25, .5, .75])))['name']
                path = '/runs/' + name
                self.assertEqual(json.loads(request('/state'))['selected'], {})
                self.assertEqual(json.loads(request('/runs')), [name])
                self.assertTrue(json.loads(request(path + '/02', b''))['weak'])
                with wave.open(io.BytesIO(request(path + '/02'))) as clip:
                    self.assertEqual(clip.getnframes(), 12000)
                with wave.open(io.BytesIO(request(path + '/audio'))) as clip:
                    self.assertEqual(clip.getnframes(), 48000)
            script.write_text('01. Edited')
            with server(script) as (request, _):
                saved = json.loads(request(path))
                self.assertEqual(saved['cues'][0]['note'], 'Note')
                self.assertTrue(saved['cues'][1]['weak'])
                self.assertEqual([s['end'] for s in saved['sections']], [.5, .75, 1])
                self.assertEqual(saved['target'], 60)
                self.assertFalse(json.loads(request(path + '/02', b''))['weak'])
