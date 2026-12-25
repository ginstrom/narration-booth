"""Offline checks for practice mode. No ChatGPT account required."""
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import wave

import coach
import japanese
from test_booth import server, audio


def fake_coach(folder):
    entry = folder / 'offline.py'
    entry.write_text(f"""
import runpy, sys
sys.path.insert(0, {str(Path(coach.__file__).parent)!r})
import coach, japanese
japanese.voice_error = lambda voice: ''
japanese.reference = lambda folder, target, voice: target + '/' + voice
count = 0
async def diagnose(text, reference, take):
    global count
    count += 1
    return dict(summary=text + '/' + reference + '/' + str(count),
                issues=[dict(type='pitch', phrase=text, suggestion='Listen again')])
coach.diagnose = diagnose
runpy.run_module('booth', run_name='__main__')
""")
    return entry


class PracticeTest(unittest.TestCase):
    def test_ruby(self):
        text = '今日は 日本語を読みます。'
        result = japanese.readings({'01': {'text': text}})
        if not result:
            self.skipTest('Install requirements.txt to test furigana')
        self.assertIn(('今日', 'きょう'), result['01'])
        self.assertIn(('読', 'よ'), result['01'])
        self.assertEqual(''.join(word for word, _ in result['01']), text)

    def test_spoken_particles(self):
        try:
            from sudachipy import dictionary
            tokenizer = dictionary.Dictionary().tokenizer()
        except ImportError:
            self.skipTest('Install requirements.txt to test readings')
        for text, expected in (
                ('文字を見ないで話してください。', 'もじをみないで はなしてください。'),
                ('部屋で変な音がした。', 'へやで へんなおとがした。'),
                ('これからお話しします。', 'これからおはなしします。'),
                ('今日は寒い。', 'きょうはさむい。')):
            self.assertEqual(japanese.spoken(tokenizer, text), expected)

    def test_cast_and_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'audio'
            root.mkdir()
            (root / 'audio.toml').write_text('sample_rate = 48000')
            (root / 'voices.toml').write_text(''.join(
                f'[{name}]\nengine="chatterbox_multilingual"\nclips.neutral="clip.flac"\n'
                for name in ('ja_bobcat-a', 'ja_bear')))
            clip = root / 'clip.flac'
            clip.write_bytes(b'first')
            script = root / 'script.md'
            script.write_text('01. 今日\n<!-- spoken: きょう -->')
            env = dict(OFFICE_SPECIES_HOME=tmp, BOOTH_VOICE='ja_bobcat-a')
            with server(script, '--voice', 'ja_bear', **env) as (request, _):
                state = json.loads(request('/state'))
                self.assertEqual(state['voice'], 'ja_bear')
                self.assertEqual(state['lines'][0]['spoken'], 'きょう')
                self.assertEqual(state['lines'][0]['text'], '今日')

            def render(command, text):
                self.assertEqual(command[:3], ['uv', 'run', '--script'])
                self.assertEqual(text, 'きょう')
                command[-1].write_bytes(audio())

            with patch.object(japanese, 'office_audio', return_value=root), patch.object(
                    japanese, 'run', side_effect=render) as run:
                first = japanese.reference(root, 'きょう', japanese.DEFAULT_VOICE)
                self.assertEqual(first, japanese.reference(root, 'きょう', 'ja_bobcat-a'))
                self.assertNotEqual(first, japanese.reference(root, 'きょう', 'ja_bear'))
                clip.write_bytes(b'second')
                self.assertNotEqual(first, japanese.reference(root, 'きょう', 'ja_bobcat-a'))
                self.assertEqual(run.call_count, 3)
                # Unrelated module edits must not invalidate every cached line.
                edited = root / 'japanese.py'
                edited.write_text(Path(japanese.__file__).read_text() + '\n# Playback change\n')
                with patch.object(japanese, '__file__', str(edited)):
                    cached = japanese.reference(root, 'きょう', 'ja_bobcat-a')
                    self.assertEqual(run.call_count, 3)

                def new_conversion(tokenizer, text):
                    return text

                with patch.object(japanese, 'spoken', new_conversion):
                    self.assertNotEqual(cached, japanese.reference(root, 'きょう', 'ja_bobcat-a'))
                    self.assertEqual(run.call_count, 4)

    def test_join(self):
        # The model voices are 24-bit and macOS speech is 16-bit. Both must work.
        for width, tone in ((2, b'\x00\x10'), (3, b'\x07\x00\x10')):
            with self.subTest(width=width), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'line.wav'
                with wave.open(str(path), 'wb') as clip:
                    clip.setparams((1, width, 48000, 0, 'NONE', ''))
                    clip.writeframes(bytes(width * 48000) + tone * 48000 + bytes(width * 48000))
                data, cues = japanese.join([('01', '今日は、', path), ('02', '晴れ。', path), ('03', '終わり', path)])
                with wave.open(io.BytesIO(data)) as clip:
                    seconds = clip.getnframes() / clip.getframerate()
                    clip.setpos(24000)
                    self.assertEqual(clip.readframes(1), b'\x00\x10')
                # One second of sound with 0.05 s either side, then a short or a full pause.
                self.assertEqual([cue['id'] for cue in cues], ['01', '02', '03'])
                for cue, start in zip(cues, (0, 1.45, 3.15)):
                    self.assertAlmostEqual(cue['start'], start, places=2)
                self.assertAlmostEqual(seconds, 4.25, places=2)

    @unittest.skipUnless(shutil.which('say'), 'Needs macOS speech')
    def test_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'test.md'
            script.write_text('## A\n01. 一。\n02. 二。\n## B\n03. 三。\n## A\n04. 四。')
            with server(script, '--voice', 'Kyoko') as (request, folder):
                for key, expected in (('02', ['01', '02']), ('03', ['03']), ('04', ['04'])):
                    with request.open('/section/' + key, b'') as response:
                        self.assertTrue(response.read().startswith(b'RIFF'))
                        cues = json.loads(response.headers['X-Cues'])
                    self.assertEqual([cue['id'] for cue in cues], expected)
                for path, ids in (('/repeat/02', ['02']), ('/repeat-section/02', ['01', '02'])):
                    with request.open(path, b'') as response:
                        cues = json.loads(response.headers['X-Cues'])
                        self.assertEqual([cue['id'] for cue in cues], ids)
                        self.assertTrue(all(cue['end'] > cue['start'] for cue in cues))
                        self.assertTrue(response.read().endswith(bytes(24000)))
                self.assertEqual(json.loads(request('/state'))['selected'], {})

    def test_repeat_gives_each_line_a_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'line.wav'
            path.write_bytes(audio())
            data, cues = japanese.join([('01', '一。', path), ('02', '二', path)], repeat=True)
            self.assertEqual(cues, [dict(id='01', start=0, end=1),
                                    dict(id='02', start=3.1, end=4.1)])
            with wave.open(io.BytesIO(data)) as clip:
                self.assertEqual(clip.getnframes(), 48000 * 5.6)
                clip.setpos(48000)
                self.assertFalse(any(clip.readframes(100800)))
                self.assertTrue(any(clip.readframes(48000)))
                self.assertFalse(any(clip.readframes(72000)))

    def test_shadow_is_separate_from_takes(self):
        stereo = io.BytesIO()
        frames = b'\x00\x10\x00\xf0' * 48000
        with wave.open(stereo, 'wb') as clip:
            clip.setparams((2, 2, 48000, 0, 'NONE', ''))
            clip.writeframes(frames)
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'script.md'
            script.write_text('## A\n01. 一。\n02. 二。')
            with server(script) as (request, folder):
                selected = json.loads(request('/record/01', audio()))
                request('/compose/Raw', b'')
                preview = request('/preview.wav')
                name = json.loads(request('/shadow/01', stereo.getvalue()))['name']
                for path, body, code in [('/shadow/02', stereo.getvalue(), 400),
                                         ('/shadow/01', audio(), 422),
                                         ('/choose/01', name.encode(), 400),
                                         ('/practice/../preview.wav', None, 404)]:
                    with self.assertRaises(HTTPError) as error:
                        request(path, body)
                    error.exception.close()
                    self.assertEqual(error.exception.code, code)
                self.assertEqual(request('/preview.wav'), preview)
            with server(script) as (request, folder):
                state = json.loads(request('/state'))
                self.assertEqual(state['shadows'], [name])
                self.assertEqual(state['selected'], selected)
                self.assertEqual(state['lines'][0]['takes'], [selected['01']])
                with wave.open(io.BytesIO(request('/practice/' + name))) as clip:
                    self.assertEqual(clip.getnchannels(), 2)
                    self.assertEqual(clip.readframes(48000), frames)

    def test_solo_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'test.md'
            script.write_text('01. 今日。\n<!-- spoken: きょう。 -->')
            with server(script, '--voice', 'Kyoko') as (request, folder):
                name = json.loads(request('/record/01', audio()))['01']
                log = json.loads(request('/log/' + name))
                self.assertEqual(log['step'], 'solo')
                self.assertEqual(log['duration'], 1)
                self.assertEqual(log['speed'], 1)
                self.assertTrue(log['recorded'])
                self.assertEqual(log['diagnoses'], [])
                self.assertEqual(log['cues'][0]['target'], 'きょう。')
                self.assertEqual(log['voice'], 'Kyoko')
            script.write_text('01. 明日。')
            entry = fake_coach(Path(tmp))
            sidecar = (folder / name).with_suffix('.json')
            with server(script, '--voice', 'Other', entry=entry) as (request, _):
                for n in (1, 2):
                    saved = json.loads(request('/diagnose/01/' + name, b''))
                    self.assertEqual(len(saved['diagnoses']), n)
                    self.assertEqual(saved['diagnoses'][-1]['summary'], f'今日。/きょう。/Kyoko/{n}')
                self.assertEqual(json.loads(sidecar.read_text()), saved)
            with server(script, entry=entry) as (request, _):
                self.assertEqual(json.loads(request('/log/' + name))['diagnoses'], saved['diagnoses'])
                sidecar.write_text('{')
                for path, body in [('/log/' + name, None), ('/diagnose/01/' + name, b'')]:
                    with self.assertRaises(HTTPError) as error:
                        request(path, body)
                    error.exception.close()
                    self.assertEqual(error.exception.code, 422)
                self.assertEqual(sidecar.read_text(), '{')
                sidecar.unlink()
                self.assertIsNone(json.loads(request('/log/' + name))['recorded'])
                old = json.loads(request('/diagnose/01/' + name, b''))
                self.assertIsNone(old['recorded'])
                self.assertEqual(old['cues'][0]['target'], '明日。')

    def test_wrong_take(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'test.md'
            script.write_text('01. 今日\n02. 明日')
            with server(script) as (request, folder):
                name = json.loads(request('/record/01', audio()))['01']
                for path in ['/diagnose/02/' + name, '/diagnose/01/01-0.wav', '/reference/99', '/section/99']:
                    with self.assertRaises(HTTPError) as error:
                        request(path, b'')
                    error.exception.close()
                    self.assertEqual(error.exception.code, 400)

    @unittest.skipUnless(shutil.which('say'), 'Needs macOS speech')
    def test_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'test.md'
            script.write_text('01. 今日はいい天気ですね。')
            with server(script, '--voice', 'Kyoko') as (request, folder):
                wav = request('/reference/01', b'')
                self.assertTrue(wav.startswith(b'RIFF'))
                self.assertEqual(wav, request('/reference/01', b''))
                self.assertEqual(len(list((folder / 'references').glob('*.wav'))), 1)
                state = json.loads(request('/state'))
                self.assertEqual(state['lines'][0]['takes'], [])
                self.assertEqual(state['selected'], {})


class FakeServer:
    def __init__(self, login):
        self.stdin = self
        self.stdout = self
        self.messages = []
        self.events = iter([
            dict(id=1, result={}),
            dict(id=2, result=dict(account=dict(type=login))),
            dict(id=3, result=dict(model=coach.MODEL, thread=dict(id='abc'))),
            dict(id=4, result={}),
            dict(method='item/completed', params=dict(item=dict(type='agentMessage', text=json.dumps(dict(summary='Try again', issues=[]))))),
            dict(method='turn/completed', params=dict(turn=dict(status='completed'))),
        ])

    def write(self, data):
        self.messages.append(json.loads(data))

    async def drain(self):
        pass

    async def readline(self):
        return json.dumps(next(self.events))


class CoachTest(unittest.IsolatedAsyncioTestCase):
    async def test_audio_order(self):
        process = FakeServer('chatgpt')
        answer = await coach.compare(process, '/tmp', '今日', 'model.wav', 'take.wav')
        self.assertEqual(answer, dict(summary='Try again', issues=[]))
        self.assertEqual(process.messages[-1]['params']['outputSchema'], coach.REPORT)
        self.assertEqual(process.messages[-2]['params']['model'], 'gpt-6.3-astra')
        self.assertEqual(process.messages[-1]['params']['input'][1:], [
            dict(type='localAudio', path='model.wav'), dict(type='localAudio', path='take.wav')])

    def test_structured_issues(self):
        issue = dict(type='vowel length', phrase='今日', suggestion='Hold the vowel.')
        report = dict(summary='One issue', issues=[issue])
        self.assertEqual(coach.validate_report(report), report)
        for invalid in ([dict(issue, type='other')], [dict(issue, phrase='')], [{}], [issue]*4, None):
            with self.assertRaises(ValueError):
                coach.validate_report(dict(report, issues=invalid))

    async def test_no_api_billing(self):
        process = FakeServer('apiKey')
        with self.assertRaisesRegex(RuntimeError, 'ChatGPT'):
            await coach.compare(process, '/tmp', '今日', 'model.wav', 'take.wav')
        self.assertEqual(process.messages[-1]['method'], 'account/read')
