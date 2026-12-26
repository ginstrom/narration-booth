"""Record a Markdown manuscript one cue at a time."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from pathlib import Path
import asyncio, shutil
import coach, japanese, shadow, runs, progress
import argparse, io, json, os, re, subprocess, time, wave, webbrowser

HERE = Path(__file__).resolve().parent
try:
    from compare import render, process_shadow
except ImportError:
    render = None

def manuscript(path):
    lines = {}
    chapter = ''
    key = None
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.startswith('## '):
            chapter = line[3:]
            key = None
        elif match := re.fullmatch(r'(\d+)\. (.+)', line):
            key, text = match.groups()
            if key in lines:
                raise ValueError(f'Duplicate cue {key} in {path}')
            lines[key] = dict(id=key, chapter=chapter, text=text, note='')
        elif key and (match := re.fullmatch(r'<!-- spoken: (.+?) -->', line)):
            lines[key]['spoken'] = match[1]
        elif key and line.startswith('*'):
            lines[key]['note'] = line.strip('*')
    if not lines:
        raise ValueError(f'No numbered cues in {path}')
    return lines


def section(key):
    """Return the unbroken run of cues around key that share its heading."""
    keys = list(lines)
    first = last = keys.index(key)
    chapter = lines[key]['chapter']
    while first and lines[keys[first - 1]]['chapter'] == chapter:
        first -= 1
    while last + 1 < len(keys) and lines[keys[last + 1]]['chapter'] == chapter:
        last += 1
    return keys[first:last + 1]


def reading(key):
    return japanese.reference(DATA, lines[key].get('spoken', lines[key]['text']), voice)


def choices():
    return json.loads(CHOICES.read_text()) if CHOICES.exists() else {}


def takes(key, folder=None):
    folder = folder or DATA
    if folder.is_symlink():
        return []
    return sorted(p.name for p in folder.glob(f'{key}-*.wav') if not p.is_symlink())


def take_log(folder, key, name, step):
    path = (folder / name).with_suffix('.json')
    if path.is_symlink():
        raise ValueError('Invalid practice log path')
    if path.exists():
        log = json.loads(path.read_text(encoding='utf-8'))
        cue = log['cues'][0]
        if (log['step'] != step or cue['id'] != key or not isinstance(cue['text'], str)
                or not isinstance(cue['target'], str) or not isinstance(log['voice'], str)
                or not isinstance(log['diagnoses'], list)):
            raise ValueError('Invalid practice log')
        for report in log['diagnoses']:
            if not isinstance(report['diagnosed'], str):
                raise ValueError('Invalid diagnosis date')
            coach.validate_report(dict(summary=report['summary'], issues=report['issues']))
        return log
    if step != 'solo':
        raise ValueError('Missing exercise log')
    # Older recordings have no snapshot. Keep that distinction even after diagnosis.
    return solo_snapshot(key, recorded=None)


def solo_snapshot(key, recorded):
    line = lines[key]
    cue = dict(id=key, text=line['text'], spoken=line.get('spoken'),
               target=line.get('spoken', line['text']))
    return dict(step='solo', recorded=recorded, voice=voice, speed=1, cues=[cue], diagnoses=[])


def write_log(wav, log):
    with TemporaryDirectory(dir=wav.parent) as folder:
        temp = Path(folder) / 'log.json'
        temp.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding='utf-8')
        temp.replace(wav.with_suffix('.json'))


def shadows():
    folder = DATA / 'practice'
    if folder.is_symlink():
        return []
    return sorted((p.name for p in folder.glob('*.wav')
                   if re.fullmatch(r'\d+-\d+\.wav', p.name) and not p.is_symlink()), reverse=True)


def stamp(samples):
    s, ms = divmod(round(samples / 48), 1000)
    m, s = divmod(s, 60)
    return f'00:{m:02}:{s:02},{ms:03}'


def compose(selected, mode):
    if mode == 'Raw':
        captions = raw_preview(selected)
    else:
        mixes, starts, ends = render(DATA, selected)
        with wave.open(str(DATA / 'preview.tmp'), 'wb') as out:
            out.setparams((1, 2, 48000, 0, 'NONE', ''))
            out.writeframes(mixes[mode].tobytes())
        captions = [
            f"{n}\n{stamp(start)} --> {stamp(ends[k])}\n{lines[k]['text']}\n\n"
            for n, (k, start) in enumerate(starts.items(), 1)
        ]
    (DATA / 'preview.tmp').replace(DATA / 'preview.wav')
    (DATA / 'preview.srt').write_text(''.join(captions))
    (DATA / 'edit.json').write_text(json.dumps(
        [dict(cue, file=selected.get(k), processing=mode) for k, cue in lines.items()], ensure_ascii=False, indent=2))


def processed_take(folder, name, mode):
    mixes, _, _ = render(folder, {name.split('-')[0]: name})
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as out:
        out.setparams((1, 2, 48000, 0, 'NONE', ''))
        out.writeframes(mixes[mode].tobytes())
    return buffer.getvalue()


def raw_preview(selected):
    samples, captions = 0, []
    with wave.open(str(DATA / 'preview.tmp'), 'wb') as out:
        out.setparams((1, 2, 48000, 0, 'NONE', ''))
        for key, cue in lines.items():
            if key not in selected:
                continue
            if samples:
                gap = 33600 if previous != cue['chapter'] else 14400
                out.writeframes(bytes(2 * gap))
                samples += gap
            previous = cue['chapter']
            start = samples
            with wave.open(str(DATA / selected[key])) as clip:
                out.writeframes(clip.readframes(clip.getnframes()))
                samples += clip.getnframes()
            captions.append(f"{len(captions)+1}\n{stamp(start)} --> {stamp(samples)}\n{cue['text']}\n\n")
    return captions


class Booth(BaseHTTPRequestHandler):
    def reply(self, data, mime='application/json', status=200, **headers):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Cache-Control', 'no-store')
        for name, value in headers.items():
            self.send_header(name.replace('_', '-'), value)
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        return self.headers.get('Host') == host and self.headers.get('Origin', url) == url

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        path, _, query = self.path.partition('?')
        if path == '/progress':
            try:
                return self.reply(dict(progress.trends(DATA), exercises=list(progress.exercises(DATA / 'exercises'))))
            except (OSError, ValueError, KeyError, TypeError):
                return self.reply(dict(error='Could not read the exercise folder.'), status=422)
        if match := re.fullmatch(r'/study/(\d+)/(.+)', path):
            return self.study(*match.groups(), query=query)
        if path in ('/runs.js', '/progress.js'):
            return self.reply((HERE / path[1:]).read_bytes(), 'text/javascript; charset=utf-8')
        if path in ('/', '/practice', '/practice/cues'):
            return self.reply((HERE / 'index.html').read_bytes(), 'text/html; charset=utf-8')
        if path == '/bear.png' and icon:
            return self.reply(Path(icon).read_bytes(), 'image/png')
        if match := re.fullmatch(r'/practice/(\d+-\d+)\.(wav|json)', path):
            if match[1] + '.wav' not in shadows():
                return self.send_error(404)
            file = DATA / path[1:]
            if match[2] == 'json':
                if file.is_symlink():
                    return self.send_error(404)
                # Old stereo recordings predate the timing report.
                return self.reply(file.read_bytes() if file.is_file() else shadow.report(file.with_suffix('.wav')))
            if query and not re.fullmatch(r'mode=(Raw|Light|Drier)', query):
                return self.send_error(400)
            return self.audition(file, query[5:] or 'Raw', practice=True)
        if match := re.fullmatch(r'/(log|solo/log|solo)/((\d+)-\d+\.wav)', path):
            route, name, key = match.groups()
            folder = DATA if route == 'log' else DATA / 'solo'
            if key not in lines or name not in takes(key, folder):
                return self.send_error(404)
            if route == 'solo':
                if query and not query.startswith('mode='):
                    return self.send_error(400)
                return self.audition(folder / name, query[5:] or 'Raw')
            return self.read_log(folder, key, name, 'solo')
        if path == '/runs':
            folder = DATA / 'runs'
            return self.reply([] if folder.is_symlink() else sorted(
                (p.stem for p in folder.glob('*.json') if p.stem.isdecimal() and not p.is_symlink()),
                reverse=True))
        if match := re.fullmatch(r'/runs/(\d+)(?:/(audio|\d+))?', path):
            return self.run_review(*match.groups())
        if path in ('/state', '/solo/state'):
            rehearsal = path == '/solo/state'
            folder = DATA / 'solo' if rehearsal else DATA
            return self.reply(dict(lines=[dict(v, takes=takes(k, folder), ruby=furigana.get(k)) for k,v in lines.items()],
                                   selected={} if rehearsal else choices(), shadows=shadows(), episode=episode, title=os.getenv('BOOTH_TITLE', 'Narration booth'),
                                   voice=voice, voiceError=voice_error, codex=bool(shutil.which("codex")),
                                   icon=bool(icon), folder=str(folder), processing=bool(render)))
        if re.fullmatch(r'/(?:\d+-\d+\.wav|preview\.wav|preview\.srt|edit\.json)', path):
            file = DATA / path[1:]
            if match := re.fullmatch(r'mode=(\w+)', query):
                return self.audition(file, match[1])
            if file.is_file():
                return self.reply(file.read_bytes(), 'audio/wav' if path.endswith('.wav') else 'text/plain; charset=utf-8')
        self.send_error(404)

    def study(self, ident, route, query=None):
        folder = DATA / 'exercises' / ident
        try:
            prompt = progress.exercise(folder)
        except (ValueError, OSError):
            return self.send_error(404)
        key = '01'
        cue = dict(id=key, text=prompt['text'], spoken=prompt['target'], note=prompt['note'],
                   chapter='Monthly comparison' if prompt['step'] == 'monthly' else prompt['source'])
        names = sorted(p.name for p in folder.glob('01-*.wav')
                       if re.fullmatch(r'01-\d+\.wav', p.name) and not p.is_symlink())
        if query is not None:
            if route == 'state':
                return self.reply(dict(lines=[dict(cue, takes=names, ruby=japanese.readings({key: cue}).get(key))],
                                       selected={}, shadows=[], episode=episode + ' · ' + prompt['step'],
                                       title=cue['chapter'], voice=prompt['voice'],
                                       voiceError=japanese.voice_error(prompt['voice']),
                                       codex=bool(shutil.which('codex')), icon=bool(icon),
                                       folder=str(folder), processing=bool(render)))
            if route in names:
                if not re.fullmatch(r'mode=(Raw|Drier|Light)', query):
                    return self.send_error(400)
                return self.audition(folder / route, query[5:])
            if route.startswith('log/') and route[4:] in names:
                return self.read_log(folder, key, route[4:], prompt['step'])
        elif route in ('reference/01', 'repeat/01'):
            try:
                if error := japanese.voice_error(prompt['voice']):
                    return self.reply(dict(error=error), status=503)
                audio = japanese.reference(DATA, prompt['target'], prompt['voice'])
                if route == 'repeat/01':
                    data, cues = japanese.join([(key, cue['text'], audio)], repeat=True)
                    return self.reply(data, 'audio/wav', X_Cues=json.dumps(cues))
                return self.reply(audio.read_bytes(), 'audio/wav')
            except (OSError, subprocess.SubprocessError, RuntimeError, KeyError):
                return self.reply(dict(error='Could not render this exercise.'), status=503)
        elif route == 'record/01':
            with self.lock:
                return self.save(folder, prompt)
        elif route.startswith('diagnose/01/') and (name := route.removeprefix('diagnose/01/')) in names:
            return self.diagnose(key, name, folder, prompt['step'])
        return self.send_error(404)

    def read_log(self, folder, key, name, step):
        try:
            log = take_log(folder, key, name, step)
            return self.reply(dict(log, voiceError=japanese.voice_error(log['voice'])))
        except (ValueError, OSError, KeyError, IndexError, TypeError):
            return self.reply(dict(error='Could not read the practice log for this take.'), status=422)

    def run_review(self, name, part, mark=False):
        folder = DATA / 'runs'
        wav, log = folder / (name + '.wav'), folder / (name + '.json')
        if folder.is_symlink() or any(p.is_symlink() or not p.is_file() for p in (wav, log)):
            return self.send_error(404)
        report = json.loads(log.read_text())
        if not part:
            return self.reply(report)
        if part == 'audio':
            self.send_response(200)
            self.send_header('Content-Type', 'audio/wav')
            self.send_header('Content-Length', str(wav.stat().st_size))
            self.end_headers()
            with wav.open('rb') as audio:
                shutil.copyfileobj(audio, self.wfile)
            return
        cue = next((c for c in report['cues'] if c['id'] == part), None)
        if not cue:
            return self.send_error(404)
        if mark:
            cue['weak'] = not cue['weak']
            write_log(wav, report)
            return self.reply(cue)
        buffer = io.BytesIO()
        with wave.open(str(wav)) as clip, wave.open(buffer, 'wb') as out:
            rate = clip.getframerate()
            out.setparams(clip.getparams())
            clip.setpos(round(cue['start'] * rate))
            out.writeframes(clip.readframes(round(cue['end'] * rate) - clip.tell()))
        return self.reply(buffer.getvalue(), 'audio/wav')

    def audition(self, file, mode, practice=False):
        if mode not in ('Drier', 'Light', 'Raw') or not re.fullmatch(r'\d+-\d+\.wav', file.name):
            return self.send_error(400)
        if not file.is_file():
            return self.send_error(404)
        if mode == 'Raw':
            return self.reply(file.read_bytes(), 'audio/wav')
        if not render:
            return self.send_error(503)
        try:
            if practice:
                buffer = io.BytesIO()
                with wave.open(buffer, 'wb') as out:
                    out.setparams((2, 2, 48000, 0, 'NONE', ''))
                    out.writeframes(process_shadow(file, mode).tobytes())
                audio = buffer.getvalue()
            else:
                audio = processed_take(file.parent, file.name, mode)
        except (ValueError, AssertionError) as error:
            print('Could not process', file.name, error, flush=True)
            return self.send_error(422)
        return self.reply(audio, 'audio/wav')

    lock = Lock()

    def do_POST(self):
        if not self.allowed() or self.headers.get('X-Booth') != '1':
            return self.send_error(403)
        if match := re.fullmatch(r'/study/(\d+)/(.+)', self.path):
            return self.study(*match.groups())
        if self.path == '/exercises':
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 64000:
                return self.send_error(400)
            try:
                with self.lock:
                    ident = progress.add(DATA, lines, voice, json.loads(self.rfile.read(size)))
                return self.reply(dict(id=ident))
            except (OSError, ValueError, KeyError, TypeError):
                return self.reply(dict(error='Could not add the exercise. Refresh and try again.'), status=422)
        if match := re.fullmatch(r'/(solo/)?diagnose/(\d+)/(\d+-\d+\.wav)', self.path):
            solo, key, name = match.groups()
            folder = DATA / 'solo' if solo else DATA
            if key not in lines or name not in takes(key, folder):
                return self.send_error(400)
            return self.diagnose(key, name, folder, 'solo')
        if match := re.fullmatch(r'/(reference|section|repeat|repeat-section)/(\d+)', self.path):
            return self.practice(*match.groups())
        with self.lock:
            self.save()

    diagnosing = Lock()
    prepared = {}  # Immutable manuscript and voice for the lifetime of this server.

    def practice(self, action, key):
        if key not in lines:
            return self.send_error(400)
        if voice_error:
            return self.reply(dict(error=voice_error), status=503)
        try:
            if action in ('section', 'repeat', 'repeat-section'):
                keys = [key] if action == 'repeat' else section(key)
                audio, cues = japanese.join([(k, lines[k]['text'], reading(k)) for k in keys],
                                             repeat=action != 'section')
                if action != 'repeat':
                    step = 'shadow' if action == 'section' else 'repeat'
                    self.prepared[keys[0], step] = cues
                return self.reply(audio, 'audio/wav', X_Cues=json.dumps(cues))
            audio = reading(key)
            return self.reply(audio.read_bytes(), 'audio/wav')
        except (OSError, subprocess.SubprocessError, RuntimeError, KeyError):
            return self.reply(dict(error='Could not render the reading. Check the booth terminal for details.'), status=503)

    def diagnose(self, key, name, folder, step):
        if not self.diagnosing.acquire(blocking=False):
            return self.reply(dict(error='A diagnosis is already running.'), status=409)
        try:
            try:
                log = take_log(folder, key, name, step)
            except (ValueError, OSError, KeyError, IndexError, TypeError):
                return self.reply(dict(error='Could not read the practice log for this take.'), status=422)
            cue = log['cues'][0]
            if error := japanese.voice_error(log['voice']):
                return self.reply(dict(error=error), status=503)
            try:
                audio = japanese.reference(DATA, cue['target'], log['voice'])
            except (OSError, subprocess.SubprocessError, RuntimeError, KeyError):
                return self.reply(dict(error='Could not render the saved reading.'), status=503)
            try:
                result = asyncio.run(coach.diagnose(cue['text'], audio, folder / name))
            except asyncio.TimeoutError:
                return self.reply(dict(error='Astra timed out. Try again.'), status=504)
            except (RuntimeError, OSError, ValueError, KeyError) as error:
                return self.reply(dict(error=f'Diagnosis failed. {error}'), status=503)
            log['diagnoses'].append(dict(result, model=coach.MODEL,
                                         diagnosed=datetime.now(timezone.utc).isoformat()))
            try:
                write_log(folder / name, log)
            except OSError:
                return self.reply(dict(error='Could not save the diagnosis. Check the booth folder.'), status=500)
            return self.reply(log)
        finally:
            self.diagnosing.release()

    def save(self, exercise_folder=None, prompt=None):
        if self.path == '/runs':
            folder = DATA / 'runs'
            size = int(self.headers.get('Content-Length', 0))
            if folder.is_symlink() or not 0 < size <= 400_000_000:
                return self.send_error(400)
            try:
                return self.reply(dict(name=runs.save(folder, self.rfile, size, lines)))
            except (ValueError, TypeError, KeyError, OverflowError, wave.Error):
                return self.reply(dict(error='Invalid run audio or cue times.'), status=422)
        if match := re.fullmatch(r'/runs/(\d+)/(\d+)', self.path):
            return self.run_review(*match.groups(), mark=True)
        solo = re.fullmatch(r'/solo/record/(\d+)', self.path)
        selected = {} if prompt or solo else choices()
        if self.path in ('/compose', '/compose/Drier', '/compose/Light', '/compose/Raw') and selected:
            mode = self.path.split('/')[-1] if self.path != '/compose' else ('Drier' if render else 'Raw')
            if not render and mode != 'Raw':
                return self.send_error(503)
            compose(selected, mode)
            return self.reply(dict(count=len(selected), mode=mode))
        if prompt or solo:
            action, key = 'record', '01' if prompt else solo[1]
        else:
            action, _, key = self.path[1:].partition('/')
        size = int(self.headers.get('Content-Length', 0))
        if (not prompt and key not in lines) or not 0 <= size <= 16_000_000:
            return self.send_error(400)
        body = self.rfile.read(size)
        if action in ('record', 'shadow'):
            practice = action == 'shadow'
            folder = DATA / 'practice' if practice else (exercise_folder or DATA)
            if solo:
                folder = DATA / 'solo'
                if folder.is_symlink():
                    return self.send_error(400)
                folder.mkdir(exist_ok=True)
            if practice:
                if folder.is_symlink() or section(key)[0] != key:
                    return self.send_error(400)
                step = self.headers.get('X-Step', 'shadow')
                speed = self.headers.get('X-Speed', '1')
                if step not in ('repeat', 'shadow') or speed not in ('0.7', '0.8', '0.9', '1', '1.1'):
                    return self.send_error(400)
                timings = self.prepared.get((key, step), [])
                if 'X-Step' in self.headers and not timings:
                    return self.reply(dict(error='The section has not been prepared.'), status=409)
                folder.mkdir(exist_ok=True)
            name = f'{key}-{time.time_ns()}.wav'
            temp = folder / 'incoming.tmp'
            if temp.is_symlink():
                return self.send_error(400)
            result = subprocess.run(['ffmpeg','-v','error','-y','-protocol_whitelist','pipe',
                '-i','pipe:0','-t','310' if practice else '120',
                *([] if practice else ['-ac','1']),'-ar','48000','-f','wav',str(temp)], input=body)
            print('ffmpeg exit_code', result.returncode, flush=True)
            if result.returncode or temp.stat().st_size < 1000:
                return self.send_error(422)
            if practice:
                try:
                    details = shadow.report(temp, timings, lines, voice, float(speed), step)
                except (ValueError, wave.Error) as error:
                    temp.unlink()
                    return self.reply(dict(error=str(error)), status=422)
                metadata = (folder / name).with_suffix('.json')
                metadata.write_text(json.dumps(details, ensure_ascii=False, indent=2))
                temp.replace(folder / name)
                return self.reply(dict(name=name))
            recorded = datetime.now(timezone.utc).isoformat()
            if prompt:
                cue = dict(id=key, text=prompt['text'], target=prompt['target'])
                log = dict(step=prompt['step'], recorded=recorded, voice=prompt['voice'],
                           speed=1, cues=[cue], diagnoses=[])
            else:
                log = solo_snapshot(key, recorded)
            with wave.open(str(temp)) as clip:
                log['duration'] = clip.getnframes() / clip.getframerate()
            try:
                write_log(folder / name, log)
            except OSError:
                return self.reply(dict(error='Could not save the practice log. Check the booth folder.'), status=500)
            temp.replace(folder / name)
            if prompt or solo:
                return self.reply(dict(name=name))
            selected.setdefault(key, name)
        elif action == 'choose' and body.decode() in takes(key):
            selected[key] = body.decode()
        elif action == 'skip':
            selected.pop(key, None)
        else:
            return self.send_error(400)
        temp = CHOICES.with_suffix('.tmp')
        temp.write_text(json.dumps(selected, indent=2))
        temp.replace(CHOICES)
        self.reply(selected)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', nargs='?', type=Path, help='Markdown file or numbered episode directory')
    parser.add_argument('--data', type=Path, default=os.getenv('BOOTH_DIR'))
    parser.add_argument('--episode', help='Label displayed beside the booth title')
    parser.add_argument('--list-voices', action='store_true', help='List Japanese Office Species voices')
    parser.add_argument('--voice', default=os.getenv('BOOTH_VOICE', japanese.DEFAULT_VOICE),
                        help='Office Species voice (default ja_bobcat-a) or macOS voice name')
    parser.add_argument('--open', action='store_true', help='Open a browser on a free port')
    args = parser.parse_args()
    if args.list_voices:
        names = japanese.cast(japanese.office_audio())
        if not names:
            parser.error('Set OFFICE_SPECIES_HOME to your Office Species checkout.')
        for name in names:
            print(name, '(default)' if name == japanese.DEFAULT_VOICE else '')
        parser.exit()
    if args.project is None:
        parser.error('Provide a manuscript or episode directory.')
    project = args.project.expanduser().resolve()
    if project.is_dir():
        script = project / 'docs' / f'{project.name}-narration.md'
        default_data = project / 'booth'
        episode = args.episode or project.name
    else:
        script = project
        default_data = script.with_suffix('.booth')
        episode = args.episode or script.stem
    DATA = (args.data or default_data).expanduser().resolve()
    CHOICES = DATA / 'choices.json'
    try:
        lines = manuscript(script)
        DATA.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    voice = args.voice
    voice_error = japanese.voice_error(voice)
    furigana = japanese.readings(lines)
    icon = os.getenv('BOOTH_ICON')
    opening = args.open
    port = int(os.getenv('BOOTH_PORT', '0' if opening else '8765'))
    server = ThreadingHTTPServer(('127.0.0.1', port), Booth)
    host = f'127.0.0.1:{server.server_port}'
    url = 'http://' + host
    print(url, DATA, flush=True)
    if opening:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
