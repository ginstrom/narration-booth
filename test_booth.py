"""Exercise the local server with generated audio and temporary recordings."""
from contextlib import contextmanager
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import wave

HERE = Path(__file__).resolve().parent


@contextmanager
def server(*args, entry=HERE / 'booth.py', **env):
    settings = {k: v for k, v in os.environ.items() if not k.startswith('BOOTH_')}
    with subprocess.Popen([sys.executable, str(entry), *args], env=dict(settings, BOOTH_PORT='0', **env),
                          stdout=subprocess.PIPE, text=True) as process:
        try:
            address, folder = process.stdout.readline().strip().split(' ', 1)
            def request(path, body=None, headers=None):
                with request.open(path, body, headers) as response:
                    return response.read()
            request.open = lambda path, body=None, headers=None: urlopen(
                Request(address + path, data=body, headers={'X-Booth': '1', **(headers or {})}), timeout=15)
            yield request, Path(folder)
        finally:
            if process.poll() is None:
                process.terminate()
            print('server exit_code', process.wait())


def audio():
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as clip:
        clip.setparams((1, 2, 48000, 0, 'NONE', ''))
        clip.writeframes((b'\x00\x10' * 48 + b'\x00\xf0' * 48) * 500)
    return buffer.getvalue()


class BoothTest(unittest.TestCase):
    def test_record_and_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp).resolve() / 'my script.md'
            script.write_text('## Start\n01. Hello\n*Note*\n02. Goodbye\n')
            with server(script) as (request, folder):
                self.assertEqual(folder, script.with_suffix('.booth'))
                self.assertEqual(json.loads(request('/state'))['lines'][0]['note'], 'Note')
                first = json.loads(request('/record/01', audio()))
                self.assertEqual(json.loads(request('/record/01', audio())), first)
                request('/compose/Raw', b'')
                self.assertIn('Hello', request('/preview.srt').decode())
                self.assertTrue(request('/preview.wav').startswith(b'RIFF'))
            with server(script) as (request, folder):
                self.assertEqual(json.loads(request('/state'))['selected'], first)

    def test_processed_take(self):
        try:
            import compare  # noqa: F401
        except ImportError:
            self.skipTest('Install requirements.txt to test processing')
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'script.md'
            script.write_text('01. Hello')
            with server(script) as (request, folder):
                name = json.loads(request('/record/01', audio()))['01']
                saved = (folder / name).read_bytes()
                results = {mode: request(f'/{name}?mode={mode}') for mode in ('Raw', 'Light', 'Drier')}
                self.assertEqual(results['Raw'], saved)
                self.assertEqual(len(set(results.values())), 3)
                for result in results.values():
                    with wave.open(io.BytesIO(result)) as clip:
                        self.assertEqual(clip.getframerate(), 48000)
                        self.assertGreater(clip.getnframes(), 0)
                self.assertEqual((folder / name).read_bytes(), saved)
                for path, code in ((f'/{name}?mode=Loud', 400), ('/01-0.wav?mode=Drier', 404)):
                    with self.assertRaises(HTTPError) as error:
                        request(path)
                    error.exception.close()
                    self.assertEqual(error.exception.code, code)

    def test_episode(self):
        with tempfile.TemporaryDirectory() as tmp:
            episode = Path(tmp).resolve() / '02'
            (episode / 'docs').mkdir(parents=True)
            (episode / 'docs/02-narration.md').write_text('01. Hello')
            with server(episode) as (request, folder):
                self.assertEqual(folder, episode / 'booth')
                self.assertEqual(json.loads(request('/state'))['episode'], '02')
