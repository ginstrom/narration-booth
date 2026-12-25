"""Local reading aids for Japanese cues."""
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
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


def reference(data, text, voice):
    cache = data / 'references'
    key = hashlib.sha256((voice + '\0' + text).encode()).hexdigest()
    audio = cache / (key + '.wav')
    with speech_lock:
        if cache.is_symlink() or audio.is_symlink():
            raise RuntimeError('Invalid reference path')
        if audio.is_file():
            return audio
        cache.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            source = Path(tmp) / 'line.aiff'
            wav = Path(tmp) / 'line.wav'
            for command in (['say', '-v', voice, '-o', source],
                            ['ffmpeg', '-v', 'error', '-i', source, '-ac', '1', '-ar', '24000', wav]):
                result = subprocess.run(command, input=text.encode() if command[0] == 'say' else b'',
                                        timeout=60)
                print(command[0], 'exit_code', result.returncode, flush=True)
                result.check_returncode()
            if wav.stat().st_size < 1000:
                raise RuntimeError('Empty reading. Check the Japanese voice in macOS settings.')
            wav.replace(audio)
    return audio
