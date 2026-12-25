"""Store continuous rehearsals separately from the takes used in previews."""
from datetime import datetime, timezone
import json
from math import isfinite
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
import wave


def timeline(settings, lines, duration):
    target, starts = settings['target'], settings['starts']
    if (type(target) is not int or not 1 <= target <= 7200
            or type(settings['notes']) is not bool or not isinstance(starts, list)
            or not 1 <= len(starts) <= len(lines) or starts[0] != 0):
        raise ValueError('Invalid run settings.')
    cues, sections = [], []
    for line, start, end in zip(lines.values(), starts, starts[1:] + [duration]):
        if (type(start) not in (float, int) or not isfinite(start)
                or type(end) not in (float, int) or not start < end <= duration):
            raise ValueError('Cue times must increase within the recording.')
        cues.append(dict(line, start=start, end=end, weak=False))
        if not sections or sections[-1]['chapter'] != line['chapter']:
            sections.append(dict(chapter=line['chapter'], start=start))
        sections[-1]['end'] = end
    return dict(step='run', recorded=datetime.now(timezone.utc).isoformat(), target=target,
                notes=settings['notes'], duration=duration, total=len(lines), cues=cues, sections=sections)


def save(folder, stream, size, lines):
    # A single length-bounded request keeps the timing marks and audio together.
    header = stream.readline(min(size, 1_000_000))
    if not header.endswith(b'\n'):
        raise ValueError('Missing run details.')
    settings = json.loads(header)
    folder.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp:
        source, wav = Path(tmp) / 'incoming', Path(tmp) / 'run.wav'
        remaining = size - len(header)
        with source.open('wb') as out:
            while remaining:
                data = stream.read(min(remaining, 1024 * 1024))
                if not data:
                    raise ValueError('Incomplete recording.')
                out.write(data)
                remaining -= len(data)
        with source.open('rb') as audio:
            result = subprocess.run(['ffmpeg', '-v', 'error', '-protocol_whitelist', 'pipe',
                                     '-i', 'pipe:0', '-t', '7210', '-ac', '1', '-ar', '48000',
                                     str(wav)], stdin=audio)
        print('ffmpeg exit_code', result.returncode, flush=True)
        if result.returncode:
            raise ValueError('Could not decode the run.')
        with wave.open(str(wav)) as clip:
            duration = clip.getnframes() / clip.getframerate()
        # A final advance can fall inside the encoder's last partial frame.
        starts = settings['starts']
        if isinstance(starts, list) and len(starts) > 1 and duration <= starts[-1] < duration + .15:
            starts.pop()
        report = timeline(settings, lines, duration)
        name = str(time.time_ns())
        details = Path(tmp) / 'run.json'
        details.write_text(json.dumps(report, ensure_ascii=False, indent=2))
        wav.replace(folder / (name + '.wav'))
        details.replace(folder / (name + '.json'))
        return name
