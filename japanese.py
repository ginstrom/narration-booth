"""Local reading aids for Japanese cues."""
from array import array
import hashlib
import inspect
import io
import os
import shutil
import tomllib
from pathlib import Path
import re
import subprocess
import tempfile
import wave
from threading import Lock


def readings(lines):
    try:
        from sudachipy import dictionary
        tokenizer = dictionary.Dictionary().tokenizer()
    except (ImportError, OSError):
        return {}
    return {key: ruby(tokenizer, cue['text']) for key, cue in lines.items()}


def ruby(tokenizer, text):
    parts = []
    for token in tokenizer.tokenize(text):
        surface = token.surface()
        kana = ''.join(chr(ord(c) - 96) if 'ァ' <= c <= 'ヶ' else c
                       for c in token.reading_form())
        if not re.search('[一-鿿々]', surface) or not re.fullmatch('[ぁ-ゖー]+', kana):
            parts.append((surface, ''))
            continue
        # Leave kana prefixes and okurigana on the baseline.
        start, end = 0, len(surface)
        while len(kana) > 1 and surface[start] == kana[0]:
            start += 1
            kana = kana[1:]
        while len(kana) > 1 and surface[end-1] == kana[-1]:
            end -= 1
            kana = kana[:-1]
        if start:
            parts.append((surface[:start], ''))
        parts.append((surface[start:end], kana))
        if end < len(surface):
            parts.append((surface[end:], ''))
    return parts if ''.join(s for s, _ in parts) == text else [(text, '')]


speech_lock = Lock()
RENDERER = Path(__file__).with_name('render_voice.py')
DEFAULT_VOICE = 'ja_bobcat-a'


def office_audio():
    home = Path(os.getenv('OFFICE_SPECIES_HOME', RENDERER.resolve().parents[1] / 'office-species'))
    return home.expanduser().resolve() / 'audio'


def cast(root):
    if not (root / 'voices.toml').is_file():
        return {}
    with (root / 'voices.toml').open('rb') as file:
        voices = tomllib.load(file)
    return {name: voice for name, voice in voices.items()
            if name.startswith('ja_') and voice.get('engine') == 'chatterbox_multilingual'}


def voice_error(voice):
    if not voice.startswith('ja_'):
        return '' if shutil.which('say') else 'System voices require macOS say.'
    root = office_audio()
    voices = cast(root)
    if not voices:
        return 'Set OFFICE_SPECIES_HOME to your Office Species checkout.'
    if voice not in voices:
        return 'Unknown Japanese voice. Choose from ' + ', '.join(voices)
    if not (root / voices[voice]['clips']['neutral']).is_file():
        return 'The reference clip is missing from Office Species.'
    return '' if shutil.which('uv') else 'Install uv to render Japanese readings.'


def run(command, text=''):
    result = subprocess.run(command, input=text.encode(), timeout=600)
    print(command[0], 'exit_code', result.returncode, flush=True)
    result.check_returncode()


def reference(data, text, voice):
    cache = data / 'references'
    digest = hashlib.sha256((voice + '\0' + text).encode())
    if voice.startswith('ja_'):
        root = office_audio()
        clip = root / cast(root)[voice]['clips']['neutral']
        for file in (root / 'audio.toml', root / 'voices.toml', clip, RENDERER):
            digest.update(file.read_bytes())
        # The renderer runs Sudachi in its own uv environment. Only these two
        # functions affect its input, not the section playback or cache code.
        for convert in (ruby, spoken):
            digest.update(inspect.getsource(convert).encode())
    key = digest.hexdigest()
    audio = cache / (key + '.wav')
    with speech_lock:
        if cache.is_symlink() or audio.is_symlink():
            raise RuntimeError('Invalid reference path')
        if audio.is_file():
            return audio
        cache.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            wav = Path(tmp) / 'line.wav'
            if voice.startswith('ja_'):
                run(['uv', 'run', '--script', RENDERER, root, voice, wav], text)
            else:
                source = Path(tmp) / 'line.aiff'
                run(['say', '-v', voice, '-o', source], text)
                run(['ffmpeg', '-v', 'error', '-i', source, '-ac', '1', '-ar', '24000', wav])
            if wav.stat().st_size < 1000:
                raise RuntimeError('Empty reading')
            wav.replace(audio)
    return audio


def samples16(path):
    """Read a mono WAV as 16-bit samples. The model voices are saved as 24-bit."""
    with wave.open(str(path)) as clip:
        width, rate = clip.getsampwidth(), clip.getframerate()
        if clip.getnchannels() != 1 or width not in (2, 3):
            raise RuntimeError('Unexpected audio format in ' + str(path))
        data = clip.readframes(clip.getnframes())
    if width == 3:
        top = bytearray(len(data) // 3 * 2)
        top[::2], top[1::2] = data[1::3], data[2::3]
        data = bytes(top)
    return array('h', data), rate


def trim(samples, rate):
    """Drop the silence around a reading so the pause between lines is ours to set."""
    loud = [i for i in range(0, len(samples), 48) if max(map(abs, samples[i:i + 48])) > 200]
    if not loud:
        return samples
    margin = rate // 20
    return samples[max(0, loud[0] - margin):loud[-1] + 48 + margin]


def join(readings, repeat=False):
    """Join (id, text, WAV path) readings. Return the WAV and each line's start in seconds."""
    joined, cues, rate, pause = array('h'), [], None, 0
    for key, text, path in readings:
        samples, found = samples16(path)
        if rate not in (None, found):
            raise RuntimeError('The readings do not share one sample rate')
        rate = found
        joined.extend(array('h', bytes(2 * int(rate * pause))))
        cues.append(dict(id=key, start=round(len(joined) / rate, 3)))
        phrase = trim(samples, rate)
        joined.extend(phrase)
        cues[-1]['end'] = round(len(joined) / rate, 3)
        if repeat:
            # Include the last turn even when there is no next line.
            joined.extend(array('h', bytes(2 * (len(phrase) + rate // 2))))
        pause = .6 if text.rstrip('」』）)"”').endswith(('。', '！', '？', '.', '!', '?')) else .35
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as out:
        out.setparams((1, 2, rate, 0, 'NONE', ''))
        out.writeframes(joined.tobytes())
    return buffer.getvalue(), cues


def spoken(tokenizer, text):
    """Convert kanji to kana for the voice model.

    The model expects a space before a kanji word read は or へ. Without it, the
    kana sounds like a particle: 見ないで話して comes out as "nai de wa nashite".
    An honorific お or ご stays attached to its word.
    """
    result = ''
    for surface, kana in ruby(tokenizer, text):
        if kana.startswith(('は', 'へ')) and result and result[-1] not in 'おご ':
            result += ' '
        result += kana or surface
    return result
