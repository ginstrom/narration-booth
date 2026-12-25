"""Measure a stereo practice recording in 10 ms frames without optional dependencies."""
from array import array
from datetime import datetime, timezone
from math import sqrt
from operator import mul
import wave


def energy(samples):
    # Sample every fourth point in each 480-sample window for the energy estimate.
    power = []
    for i in range(0, len(samples) - 479, 480):
        frame = samples[i:i + 480:4]
        power.append(sum(map(mul, frame, frame)) / len(frame))
    return power


def speaking(power):
    if not power:
        return []
    threshold = max(32768**2 * 1e-6, sorted(power)[int(.95 * len(power))] / 1000)
    active = [p > threshold for p in power]
    # Drop isolated clicks, and bridge single-frame breaks.
    return [a + b + c >= 2 for a, b, c in zip([False] + active, active, active[1:] + [False])]


def find_lag(model, voice):
    """Cross-correlate speech activity at delays up to 2.5 seconds."""
    if min(sum(model), sum(voice)) < 10:
        return None
    # Use one bit per frame so counting overlaps stays cheap on five-minute sections.
    def bits(active):
        return int(''.join('1' if x else '0' for x in reversed(active)), 2)
    a, b = bits(model), bits(voice)
    n = max(len(model), len(voice))
    x, y = sum(model), sum(voice)
    scale = sqrt(x * (n - x) * y * (n - y))
    if not scale:
        return None
    scores = [((a << k & b).bit_count() * n - x * y) / scale for k in range(min(n, 251))]
    best = max(range(len(scores)), key=scores.__getitem__)
    return best if scores[best] >= .2 else None


def measure(active):
    found = [i for i, on in enumerate(active) if on]
    if len(found) < 10:
        return None
    return dict(seconds=(found[-1] - found[0] + 1) / 100,
                pauses=sum(b - a > 25 for a, b in zip(found, found[1:])))


def analyze(model, voice, cues, gaps):
    lag = None if gaps else find_lag(model, voice)
    lines = []
    start_voice = 0
    for i, cue in enumerate(cues):
        start, end = round(cue['start'] * 100), round(cue['end'] * 100)
        after = round(cues[i + 1]['start'] * 100) if i + 1 < len(cues) else None
        if gaps:
            window = voice[end:after]
        else:
            # Split the inter-line pause halfway so neighboring lines don't overlap.
            boundary = (end + after) // 2 + (lag or 0) if after is not None else len(voice)
            window = voice[max(start_voice, start + (lag or 0) - 20):boundary]
            start_voice = boundary
        lines.append(dict(id=cue['id'], model=measure(model[start:end]), you=measure(window)))
    return dict(lag=None if lag is None else lag / 100, lines=lines)


def phrases(active):
    spans = []
    for i, on in enumerate(active):
        if not on:
            continue
        if not spans or i - spans[-1][1] >= 25:
            spans.append([i, i + 1])
        else:
            spans[-1][1] = i + 1
    return [(start / 100, end / 100) for start, end in spans if end - start >= 8]


def report(path, timings=(), lines=None, voice=None, speed=1, step=None):
    with wave.open(str(path)) as clip:
        if clip.getnchannels() != 2 or clip.getframerate() != 48000 or clip.getsampwidth() != 2:
            raise ValueError('Practice requires a stereo recording at 48 kHz.')
        # Bound memory use by reading one second at a time.
        model, mic = [], []
        while data := clip.readframes(48000):
            samples = array('h', data)
            for ch, active in enumerate((model, mic)):
                active.extend(energy(samples[ch::2]))
        duration = clip.getnframes() / 48000
    model, mic = speaking(model), speaking(mic)
    tracks = dict(duration=duration, model=phrases(model), mic=phrases(mic))
    if step is None:
        return tracks
    offset = model.index(True) / 100 if any(model) else 0
    cues = []
    for cue in timings:
        start = offset + cue['start'] / speed
        if start >= duration:
            break
        line = lines[cue['id']]
        cues.append(dict(id=cue['id'], text=line['text'], spoken=line.get('spoken'),
                         start=round(start, 3), end=round(min(duration, offset + cue['end'] / speed), 3)))
    return dict(tracks, **analyze(model, mic, cues, step == 'repeat'), cues=cues, voice=voice,
                step=step, speed=speed, recorded=datetime.now(timezone.utc).isoformat())
