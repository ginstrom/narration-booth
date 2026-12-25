"""Prepare matched local narration comparisons. Requires numpy, scipy, pyloudnorm."""
from pathlib import Path
import json
import numpy as np
import pyloudnorm as pyln
from scipy import signal
from scipy.io import wavfile
from scipy.ndimage import gaussian_filter



fs = 48000
meter = pyln.Meter(fs)


def clean(x, strong):
    # Estimate late energy from preceding frames in each frequency band.
    # Limit attenuation and smooth the mask to preserve syllable endings.
    x = signal.sosfilt(signal.butter(2, 75, 'highpass', fs=fs, output='sos'), x)
    for freq, gain, q in [(240, -2.8 if strong else -1.7, .85), (2200, 2.3 if strong else 1.5, .75)]:
        a = 10**(gain/40)
        w = 2*np.pi*freq/fs
        d = np.sin(w)/(2*q)
        x = signal.lfilter([1+d*a, -2*np.cos(w), 1-d*a], [1+d/a, -2*np.cos(w), 1-d/a], x)
    opts = dict(fs=fs, nperseg=1920, noverlap=1440)
    _, _, z = signal.stft(x, **opts)
    power = gaussian_filter(abs(z)**2, (1.6, .8))
    history = signal.lfilter([.24], [1, -.76], power, axis=1)
    late = np.pad(history, ((0,0),(5,0)))[:, :power.shape[1]]
    ratio = late / (power + 1e-12)
    attenuation = np.minimum(10*np.log10(1 + (.42 if strong else .17)*ratio), 10 if strong else 5)
    mask = 10**(-gaussian_filter(attenuation, (2,1.4))/20)
    return signal.istft(z*mask, **opts)[1][:len(x)]


def match(x, target=-19):
    if len(x) < fs*.4 or not np.any(x):
        return x
    loudness = meter.integrated_loudness(x)
    return x*10**((target-loudness)/20) if np.isfinite(loudness) else x


def render(root, selected):
    tracks = {'Original': [], 'Light': [], 'Drier': []}
    starts = {}
    ends = {}
    cursor = 0
    for key, name in sorted(selected.items()):
        sr, raw = wavfile.read(root/name)
        assert sr == fs and raw.ndim == 1 and raw.dtype == np.int16
        x = raw.astype(float)/32768
        levels = np.mean(x[:len(x)//480*480].reshape(-1,480)**2, axis=1)
        active = np.where(np.convolve((levels > 10**(-48/10)).astype(int), np.ones(9), 'same') >= 6)[0]
        if len(active):
            x = x[max(0, active[0]-22)*480:(active[-1]+16)*480]
        fade = np.linspace(0,1,min(960,len(x)//2))
        x[:len(fade)] *= fade
        x[-len(fade):] *= fade[::-1]
        starts[key] = cursor
        ends[key] = cursor + len(x)
        cursor = ends[key] + 7200
        for label, y in zip(tracks, (x, clean(x, False), clean(x, True))):
            tracks[label].extend([match(y), np.zeros(7200)])

    mixes = {label: match(np.concatenate(parts)) for label,parts in tracks.items()}
    gain = .83/max(.83, *(np.max(abs(x)) for x in mixes.values()))
    return {label: np.round(x*gain*32767).astype(np.int16) for label,x in mixes.items()}, starts, ends


def process_shadow(path, mode):
    """Clean only the mic, without moving either channel or trimming silence."""
    rate, pair = wavfile.read(path)
    if rate != fs or pair.ndim != 2 or pair.shape[1] != 2 or pair.dtype != np.int16:
        raise ValueError('Expected stereo 48 kHz PCM')
    mic = pair[:, 1].astype(float) / 32768
    # Limit the STFT working set. Keep context around each block for the filters.
    for start in range(0, len(mic), 10 * fs):
        end = min(start + 10 * fs, len(mic))
        left = max(0, start - fs)
        block = pair[left:end + fs, 1].astype(float) / 32768
        if len(block) >= 1920:
            mic[start:end] = clean(block, mode == 'Drier')[start-left:end-left]
    mic = match(mic)
    mic *= .95 / max(.95, np.max(abs(mic)))
    pair[:, 1] = np.round(mic * 32767).astype(np.int16)
    return pair


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recordings', type=Path, help='Folder containing choices.json and WAV takes')
    root = parser.parse_args().recordings.expanduser()
    out = root / 'comparison'
    out.mkdir(exist_ok=True)
    (out/'index.html').write_bytes(Path(__file__).with_name('compare.html').read_bytes())
    mixes, starts, _ = render(root, json.loads((root/'choices.json').read_text()))
    for label, x in mixes.items():
        file = out / (label+'.wav')
        wavfile.write(file, fs, x)
        _, y = wavfile.read(file)
        y = y.astype(float)/32768
        print(label, len(y)/fs, 'seconds', round(meter.integrated_loudness(y),2), 'LUFS',
              round(20*np.log10(np.max(abs(y))),2), 'dBFS peak')
    (out/'starts.json').write_text(json.dumps({k:v/fs for k,v in starts.items()}))
