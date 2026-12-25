"""Offline checks for practice mode. No ChatGPT account required."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import coach
import japanese
from test_booth import server, audio


class PracticeTest(unittest.TestCase):
    def test_ruby(self):
        text = '今日は 日本語を読みます。'
        result = japanese.readings({'01': {'text': text}})
        if not result:
            self.skipTest('Install requirements.txt to test furigana')
        self.assertIn(('今日', 'きょう'), result['01'])
        self.assertIn(('読', 'よ'), result['01'])
        self.assertEqual(''.join(word for word, _ in result['01']), text)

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

    def test_wrong_take(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'test.md'
            script.write_text('01. 今日\n02. 明日')
            with server(script) as (request, folder):
                name = json.loads(request('/record/01', audio()))['01']
                for path in ['/diagnose/02/' + name, '/diagnose/01/01-0.wav', '/reference/99']:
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
            dict(method='item/completed', params=dict(item=dict(type='agentMessage', text='Try again'))),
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
        self.assertEqual(answer, 'Try again')
        self.assertEqual(process.messages[-2]['params']['model'], 'gpt-6.3-astra')
        self.assertEqual(process.messages[-1]['params']['input'][1:], [
            dict(type='localAudio', path='model.wav'), dict(type='localAudio', path='take.wav')])

    async def test_no_api_billing(self):
        process = FakeServer('apiKey')
        with self.assertRaisesRegex(RuntimeError, 'ChatGPT'):
            await coach.compare(process, '/tmp', '今日', 'model.wav', 'take.wav')
        self.assertEqual(process.messages[-1]['method'], 'account/read')
