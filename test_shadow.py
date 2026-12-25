"""Timing and playback checks with known stereo signals."""
from array import array
import io
import json
import math
from pathlib import Path
import shutil
import tempfile
import unittest
import wave

import shadow
from test_booth import server


def activity(seconds, *spans):
    return [any(a <= i / 100 < b for a, b in spans) for i in range(seconds * 100)]


def stereo(model, mic):
    buffer = io.BytesIO()
    tone = array('h', (int(10000 * math.sin(i * math.pi / 48)) for i in range(480)))
    quiet = array('h', [0] * 480)
    frames = {}
    for left in (False, True):
        for right in (False, True):
            pair = array('h', [0] * 960)
            pair[::2] = tone if left else quiet
            pair[1::2] = tone if right else quiet
            frames[left, right] = pair.tobytes()
    with wave.open(buffer, 'wb') as out:
        out.setparams((2, 2, 48000, 0, 'NONE', ''))
        out.writeframes(b''.join(frames[pair] for pair in zip(model, mic)))
    return buffer.getvalue()


class ShadowTest(unittest.TestCase):
    def test_shadow_timing(self):
        cues = [dict(id='01', start=0, end=2), dict(id='02', start=2.6, end=4.6)]
        model = activity(6, (0, 2), (2.6, 4.6))
        mic = activity(6, (.03, .08), (.5, 2.5), (3.1, 4), (4.4, 5.1))
        report = shadow.analyze(model, mic, cues, False)
        self.assertAlmostEqual(report['lag'], .5, delta=.05)
        self.assertEqual([line['you']['pauses'] for line in report['lines']], [0, 1])
        for line in report['lines']:
            self.assertAlmostEqual(line['you']['seconds'], 2, delta=.1)
        self.assertEqual(shadow.find_lag(model, model), 0)
        silent = shadow.analyze(model, activity(6), cues, False)
        self.assertIsNone(silent['lag'])
        self.assertIsNone(silent['lines'][0]['you'])
        self.assertEqual(silent['lines'][0]['model']['seconds'], 2)

    def test_repeat_timing(self):
        cues = [dict(id='01', start=0, end=2), dict(id='02', start=5, end=7)]
        report = shadow.analyze(activity(10, (0, 2), (5, 7)), activity(10, (2.5, 4)), cues, True)
        self.assertIsNone(report['lag'])
        self.assertEqual(report['lines'][0]['you']['seconds'], 1.5)
        self.assertIsNone(report['lines'][1]['you'])

    def test_offset_speed_and_early_stop(self):
        cues = [dict(id='01', start=0, end=1), dict(id='02', start=1.6, end=3),
                dict(id='03', start=4, end=5)]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'shadow.wav'
            path.write_bytes(stereo(activity(4, (.3, 1.55), (2.3, 4)), activity(4, (.8, 2.05))))
            lines = {'01': dict(text='今日', spoken='きょう'), '02': dict(text='明日')}
            result = shadow.report(path, cues, lines, 'Kyoko', .8, 'shadow')
            self.assertEqual(result['cues'], [
                dict(id='01', text='今日', spoken='きょう', start=.3, end=1.55),
                dict(id='02', text='明日', spoken=None, start=2.3, end=4)])
            self.assertAlmostEqual(result['lag'], .5, delta=.05)

    def test_processed_practice(self):
        try:
            import compare  # noqa: F401
        except ImportError:
            self.skipTest('Install requirements.txt to test processing')
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'test.md'
            script.write_text('01. こんにちは')
            with server(script) as (request, folder):
                data = stereo(activity(2, (.1, 1)), activity(2, (.6, 1.5)))
                name = json.loads(request('/shadow/01', data))['name']
                raw = request('/practice/' + name + '?mode=Raw')
                channels = []
                for mode in ('Raw', 'Drier', 'Light'):
                    wav = request('/practice/' + name + '?mode=' + mode)
                    with wave.open(io.BytesIO(wav)) as clip:
                        self.assertEqual(clip.getnframes(), 96000)
                        frames = array('h', clip.readframes(96000))
                        channels.append(frames[1::2].tobytes())
                        if mode == 'Raw':
                            left = frames[::2]
                        else:
                            self.assertEqual(left, frames[::2])
                            self.assertFalse(any(frames[1:48000:2]))
                self.assertEqual(len(set(channels)), 3)
                path = folder / 'practice' / name
                self.assertEqual(path.read_bytes(), raw)
                path.with_suffix('.json').unlink()
                old = json.loads(request('/practice/' + path.with_suffix('.json').name))
                self.assertEqual(old['model'], [[.1, 1]])
                self.assertEqual(old['mic'], [[.6, 1.5]])
                self.assertNotIn('step', old)

    @unittest.skipUnless(shutil.which('say'), 'Needs macOS speech')
    def test_saved_script_survives_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'test.md'
            script.write_text('01. 今日\n<!-- spoken: きょう -->\n02. 明日')
            with server(script, '--voice', 'Kyoko') as (request, folder):
                request('/repeat-section/02', b'')
                data = stereo(activity(10, (.2, 1), (3, 4)), activity(10, (1.5, 2)))
                saved = json.loads(request('/shadow/01', data, {'X-Step': 'repeat', 'X-Speed': '0.8'}))
            script.write_text('01. Edited')
            with server(script) as (request, folder):
                report = json.loads(request('/practice/' + saved['name'].replace('.wav', '.json')))
                self.assertEqual((report['voice'], report['speed'], report['step']), ('Kyoko', .8, 'repeat'))
                self.assertEqual([c['text'] for c in report['cues']], ['今日', '明日'])
                self.assertEqual(report['cues'][0]['spoken'], 'きょう')
                self.assertTrue(report['recorded'])
