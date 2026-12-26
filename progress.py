"""Count each solo recording once and keep fixed practice prompts on disk."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import coach


def local_day(timestamp):
    return datetime.fromisoformat(timestamp).astimezone().date()


def trends(data):
    months = defaultdict(Counter)
    phrases = {}
    skipped = 0
    # Include previous solo diagnoses and new rehearsals, skipping runs and drills.
    recordings = list(data.glob('*.wav'))
    if not (data / 'solo').is_symlink():
        recordings.extend((data / 'solo').glob('*.wav'))
    for wav in sorted(recordings, key=lambda p: p.name.split('-')[-1]):
        path = wav.with_suffix('.json')
        if not re.fullmatch(r'\d+-\d+\.wav', wav.name) or not path.exists():
            continue
        if path.is_symlink() or wav.is_symlink():
            continue
        try:
            log = json.loads(path.read_text())
            if log['step'] != 'solo' or not log['diagnoses']:
                continue
            latest = log['diagnoses'][-1]
            coach.validate_report(dict(summary=latest['summary'], issues=latest['issues']))
            month = local_day(log['recorded']).isoformat()[:7] if log['recorded'] else 'Undated'
            issues = {(v['type'], v['phrase'].strip()): v for v in latest['issues']}
            target = log['cues'][0]
            if not all(isinstance(v, str) for v in (target['text'], target['target'], log['voice'])):
                raise ValueError
        except (KeyError, IndexError, ValueError, TypeError, OSError, OverflowError):
            skipped += 1
            continue
        months[month]['takes'] += 1
        months[month].update({kind for kind, phrase in issues})
        for key, issue in issues.items():
            phrase = key[1]
            reading = target['target'] if phrase == target['text'] else phrase
            phrases[key] = dict(issue, phrase=phrase, target=reading, voice=log['voice'],
                                count=phrases.get(key, {}).get('count', 0) + 1)
    return dict(months=months, types=coach.TYPES, skipped=skipped,
                phrases=sorted(phrases.values(), key=lambda v: -v['count']))


def exercise(folder):
    path = folder / 'prompt.json'
    if folder.parent.is_symlink() or folder.is_symlink() or path.is_symlink():
        raise ValueError('Invalid exercise path')
    prompt = json.loads(path.read_text())
    fields = ('step', 'source', 'text', 'target', 'voice', 'note')
    if (not isinstance(prompt, dict) or not all(isinstance(prompt.get(k), str) for k in fields)
            or prompt['step'] not in ('monthly', 'drill')):
        raise ValueError('Invalid exercise')
    return prompt


def schedule(prompt, recordings, today):
    if not recordings:
        return dict(due=True, next=None)
    last = local_day(recordings[-1]['recorded'])
    if prompt['step'] == 'monthly':
        due = (last.replace(day=28) + timedelta(days=4)).replace(day=1)
    else:
        due = last + timedelta(days=3)
    return dict(due=today >= due, next=due.isoformat())


def exercises(root):
    if root.is_symlink():
        raise ValueError('Invalid practice folder')
    for folder in sorted(root.glob('*')):
        if not folder.name.isdecimal() or not folder.is_dir():
            continue
        prompt = exercise(folder)
        recordings = []
        for wav in sorted(folder.glob('01-*.wav')):
            meta = wav.with_suffix('.json')
            if wav.is_symlink() or meta.is_symlink() or not meta.is_file():
                continue
            log = json.loads(meta.read_text())
            recordings.append(dict(name=wav.name, recorded=log['recorded'],
                                   latest=log['diagnoses'][-1] if log['diagnoses'] else None))
        yield dict(prompt, id=folder.name, recordings=recordings,
                   **schedule(prompt, recordings, date.today()))


def add(data, lines, voice, request):
    root = data / 'exercises'
    if root.is_symlink():
        raise ValueError('Invalid practice folder')
    if request['step'] == 'monthly':
        line = lines[request['key']]
        prompt = dict(step='monthly', text=line['text'], target=line.get('spoken', line['text']),
                      voice=voice, source=line['id'], note='')
    elif request['step'] == 'drill':
        issue = next((v for v in trends(data)['phrases'] if v['type'] == request['type']
                      and v['phrase'] == request['phrase']), None)
        if not issue:
            raise ValueError('This issue has changed. Refresh the list.')
        prompt = dict(step='drill', text=issue['phrase'], target=issue['target'],
                      voice=issue['voice'], source=issue['type'], note=issue['suggestion'])
    else:
        raise ValueError('Unknown exercise')
    for existing in exercises(root):
        if all(existing[k] == prompt[k] for k in ('step', 'source', 'text', 'target', 'voice')):
            return existing['id']
    root.mkdir(exist_ok=True)
    name = str(time.time_ns())
    with TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp) / name
        folder.mkdir()
        path = folder / 'prompt.json'
        path.write_text(json.dumps(prompt, ensure_ascii=False, indent=2))
        folder.replace(root / name)
    return name
