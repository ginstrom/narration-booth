from datetime import date
import json
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError

import progress
from test_booth import audio, server
from test_practice import fake_coach


class ProgressTest(unittest.TestCase):
    def test_count_takes_not_diagnoses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            issue = dict(type='pitch', phrase='今日', suggestion='Listen again')
            match = dict(summary='Good', issues=[])
            flags = dict(summary='Try again', issues=[issue, issue, dict(issue, phrase='今日です')])
            for n, (day, reports) in enumerate([
                    ('2026-01-05', [flags, flags]), ('2026-01-07', [flags, match]),
                    ('2026-02-04', [flags]), ('2026-02-05', [])]):
                path = root / f'01-{n}.wav'
                path.touch()
                log = dict(recorded=day + 'T12:00:00', diagnoses=reports, step='solo',
                           cues=[dict(text='今日です', target='きょうです')], voice='Kyoko')
                path.with_suffix('.json').write_text(json.dumps(log))
            (root / '01-9.wav').touch()
            (root / '01-9.json').write_text('{')
            result = progress.trends(root)
            self.assertEqual(result['skipped'], 1)
            self.assertEqual(result['months'], {'2026-01': {'takes': 2, 'pitch': 1},
                                                '2026-02': {'takes': 1, 'pitch': 1}})
            self.assertEqual([p['count'] for p in result['phrases']], [2, 2])
            self.assertEqual([p['target'] for p in result['phrases']], ['今日', 'きょうです'])

    def test_due_dates(self):
        recordings = [dict(recorded='2026-12-28T12:00:00')]
        for step, day in [('drill', date(2026, 12, 31)), ('monthly', date(2027, 1, 1))]:
            self.assertTrue(progress.schedule(dict(step=step), [], day)['due'])
            self.assertFalse(progress.schedule(dict(step=step), recordings, date(2026, 12, 30))['due'])
            self.assertEqual(progress.schedule(dict(step=step), recordings, day),
                             dict(due=True, next=day.isoformat()))

    def test_fixed_exercises(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'script.md'
            script.write_text('03. 今日\n<!-- spoken: きょう -->')
            entry = fake_coach(Path(tmp))
            with server(script, '--voice', 'Kyoko', entry=entry) as (request, folder):
                selected = json.loads(request('/record/03', audio()))
                request('/diagnose/03/' + selected['03'], b'')
                for item in [dict(step='monthly', key='03'), dict(step='drill', phrase='今日', type='pitch')]:
                    body = json.dumps(item).encode()
                    first = request('/exercises', body)
                    self.assertEqual(first, request('/exercises', body))
            script.write_text('04. 明日')
            with server(script, '--voice', 'Other', entry=entry) as (request, folder):
                data = json.loads(request('/progress'))
                self.assertEqual(len(data['exercises']), 2)
                for task in data['exercises']:
                    path = '/study/' + task['id'] + '/'
                    state = json.loads(request(path + 'state'))
                    self.assertEqual(state['voice'], 'Kyoko')
                    self.assertEqual(state['lines'][0]['spoken'], 'きょう')
                    name = json.loads(request(path + 'record/01', audio()))['name']
                    self.assertTrue(request(path + name + '?mode=Raw').startswith(b'RIFF'))
                    result = json.loads(request(path + 'diagnose/01/' + name, b''))
                    self.assertEqual(result['step'], task['step'])
                    self.assertIn('今日/きょう/Kyoko', result['diagnoses'][0]['summary'])
                    with self.assertRaises(HTTPError) as error:
                        request(path + 'choose/01', name.encode())
                    error.exception.close()
                updated = json.loads(request('/progress'))
                self.assertTrue(all(not t['due'] and t['recordings'][0]['latest'] for t in updated['exercises']))
                self.assertEqual(updated['months'], data['months'])
                self.assertEqual(json.loads(request('/state'))['selected'], selected)
