"""The sound station: original music and effects made by a deterministic synthesizer, not invented in code by a builder.

Two kinds of clip. MUSIC: a short loop in three layers (bass, pad, lead) from a mood, a tempo, a scale and a seed, or
from an explicit score (layers of notes). EFFECT: a short sound for an event (shot, hit, explosion, warning, pickup,
boss_death, engine, countdown, ui, success, failure, thrust, alarm) from a recipe with a few knobs. Both are written as
16-bit PCM WAV files under assets/sound/ (what the product plays) or design/ (what the proposal lets the delegate hear),
with a JSON sidecar holding the recipe so a clip can be varied (same recipe, another seed, key or tempo) and so the
room's record says what was made. The station also computes the fingerprint the office's ear measures in the browser
(an AnalyserNode's byte dB bands, averaged over the clip: the same scale, the same eight geometric bands from 60 Hz to
16 kHz), so the maker knows before the check whether two stages sound different and the check can match what it hears
with the clips on disk.

The office that had no sound station heard, with its ear, a single-band drone at the headquarters of a space-race game
and silence at the title of a shooter whose brief asked for original music for every stage (21 and 22 December 2026).
An adversarial review of the first version (22 December) found the fingerprint on a linear scale the ear does not use,
recipes that did not replay, silent effects written to disk, an unbounded tempo and a memory blow-up from a long note:
all closed here.
"""
import hashlib
import io
import json
import math
import wave

import numpy as np

RATE = 44100
ROOM_CAP = 240                      # clips per room: a proposal's samples, a theme per stage, a bank of effects, their tries
DESIGN_TASK_CAP = 12                # clips one design task may make
ITEM_TASK_CAP = 8                   # clips one other task (or one run without a task) may make: a theme or a bank of effects and its tries
MAX_SECONDS = 90.0
MIN_SECONDS = 0.05
TEMPO = (40, 240)
MAX_LAYERS = 8
MAX_NOTES = 4000
MAX_BEATS = 64
OUTPUT_DIRS = ('assets', 'design')
KINDS = ('music', 'effect')
MOODS = ('calm', 'tense', 'triumphant', 'menacing', 'mysterious', 'playful', 'mournful', 'driving')
SCALES = {'major': (0, 2, 4, 5, 7, 9, 11), 'minor': (0, 2, 3, 5, 7, 8, 10), 'dorian': (0, 2, 3, 5, 7, 9, 10), 'phrygian': (0, 1, 3, 5, 7, 8, 10),
          'lydian': (0, 2, 4, 6, 7, 9, 11), 'pentatonic': (0, 2, 4, 7, 9), 'minor_pentatonic': (0, 3, 5, 7, 10), 'whole': (0, 2, 4, 6, 8, 10)}
WAVES = ('sine', 'square', 'saw', 'triangle', 'noise')
EFFECTS = ('shot', 'hit', 'explosion', 'warning', 'pickup', 'boss_death', 'engine', 'countdown', 'ui', 'success', 'failure', 'thrust', 'alarm')
KEYS = {'C': 60, 'C#': 61, 'Db': 61, 'D': 62, 'D#': 63, 'Eb': 63, 'E': 64, 'F': 65, 'F#': 66, 'Gb': 66, 'G': 67, 'G#': 68, 'Ab': 68, 'A': 69, 'A#': 70, 'Bb': 70, 'B': 71}
CLOSE = 0.03                        # distance under which two clips of one kind are said to sound the same
SILENT = 0.005                      # rms under which a clip is silence, and refused

# What a mood means in sound, so a maker names a mood and gets a coherent loop: scale, tempo range, waves per layer, note density.
MOOD = {
    'calm':       dict(scale='major', tempo=(66, 84), bass='sine', pad='triangle', lead='sine', density=0.35, swing=0.0, cutoff=1800, pad_level=0.5),
    'tense':      dict(scale='minor', tempo=(112, 132), bass='saw', pad='square', lead='square', density=0.7, swing=0.0, cutoff=2600, pad_level=0.35),
    'triumphant': dict(scale='major', tempo=(104, 124), bass='saw', pad='triangle', lead='square', density=0.6, swing=0.0, cutoff=3200, pad_level=0.45),
    'menacing':   dict(scale='phrygian', tempo=(80, 100), bass='square', pad='saw', lead='saw', density=0.45, swing=0.0, cutoff=1400, pad_level=0.5),
    'mysterious': dict(scale='whole', tempo=(72, 92), bass='sine', pad='triangle', lead='triangle', density=0.3, swing=0.0, cutoff=2200, pad_level=0.55),
    'playful':    dict(scale='pentatonic', tempo=(120, 144), bass='triangle', pad='square', lead='square', density=0.75, swing=0.12, cutoff=3600, pad_level=0.3),
    'mournful':   dict(scale='minor', tempo=(56, 72), bass='sine', pad='triangle', lead='sine', density=0.3, swing=0.0, cutoff=1600, pad_level=0.6),
    'driving':    dict(scale='dorian', tempo=(128, 150), bass='saw', pad='square', lead='saw', density=0.8, swing=0.0, cutoff=3000, pad_level=0.35),
}

NO_WAY = 'make_sound writes WAV files under assets/sound/ (what the product plays) or design/ (what the proposal lets the delegate hear): {path} is elsewhere.'
NOT_WAV = 'make_sound writes WAV files: give a path ending in .wav.'
BAD_KIND = 'kind is "music" (a loop from a mood or a score) or "effect" (a sound for an event: ' + ', '.join(EFFECTS) + ').'
BAD_MOOD = 'mood is one of ' + ', '.join(MOODS) + ' (or give a score).'
BAD_EFFECT = 'effect names an event: ' + ', '.join(EFFECTS) + '.'
BAD_SECONDS = f'seconds is between {MIN_SECONDS} and {MAX_SECONDS:.0f} (a music loop is whole bars, at least one).'
BAD_KEY = 'key is one of ' + ', '.join(KEYS) + '.'
BAD_TEMPO = f'tempo is between {TEMPO[0]} and {TEMPO[1]} beats a minute.'
BAD_SCORE = ('score is JSON: {"tempo": 120, "layers": [{"wave": "square", "level": 0.4, "cutoff": 2500, "notes": [[60, 1], [64, 1, 0.8], [0, 1]]}]}: 1 to 8 layers, each a list of notes '
             '[midi 0 to 127 (0 rests), beats 0.05 to 64, velocity 0 to 1], at most 4000 notes a layer.')
BAD_NUMBER = '{name} is a number ({what}).'
SILENCE = 'This recipe made silence (rms {rms}): nothing was written. Raise noise, pitch or level, or choose another recipe.'
CAP_REACHED = 'This room has made its {cap} clips. Reuse what is under assets/sound/ (list_files); the budget of sound is spent.'
TASK_CAP_REACHED = ('This task has made its {cap} clips, its share. A theme is one clip with its tries, a bank of effects one clip per event: finish the item with what is made '
                    'and report it; more clips are other items.')
OWN_ONLY = 'variation_of takes one of the room\'s own clips under assets/sound/ or design/ (a .wav with its .json recipe beside it); {path} is not one.'
NO_RECIPE = '{path} has no readable recipe beside it ({side}): a clip made at the station has one; a clip from elsewhere cannot be varied.'
OTHER_FILE = '{path} exists and this run did not make it: an item makes its own file ({file}); a clip of another item is varied into a new path.'
MADE = 'Made a clip at the sound station: {path} ({kind}, {seconds:.1f} s, RMS {rms:.3f}, bands {bands}) for {what}.'
SAME_AS = 'This clip sounds the same as {others} (distance under {close}): two stages or two events that must sound different need another mood, scale, key, tempo or recipe.'


def _tone(freq, seconds, wave_name, rate=RATE):
    n = max(1, int(seconds * rate)); t = np.arange(n) / rate
    if wave_name == 'noise':
        return np.random.default_rng(int(freq * 1000) % (2 ** 32)).uniform(-1, 1, n)
    phase = 2 * math.pi * freq * t
    if wave_name == 'sine': return np.sin(phase)
    if wave_name == 'square': return np.sign(np.sin(phase))
    if wave_name == 'saw': return 2 * ((freq * t) % 1.0) - 1
    if wave_name == 'triangle': return 2 * np.abs(2 * ((freq * t) % 1.0) - 1) - 1
    raise ValueError('wave is one of ' + ', '.join(WAVES))


def _adsr(n, attack, decay, sustain, release, rate=RATE):
    a = max(1, int(attack * rate)); d = max(1, int(decay * rate)); r = max(1, int(release * rate))
    s = max(0, n - a - d - r)
    env = np.concatenate([np.linspace(0, 1, a), np.linspace(1, sustain, d), np.full(s, sustain), np.linspace(sustain, 0, r)])
    return env[:n] if len(env) >= n else np.concatenate([env, np.zeros(n - len(env))])


def _lowpass(signal, cutoff, rate=RATE):
    """A soft low-pass by an exponential kernel: enough to tame squares and saws; cutoff in Hz."""
    if cutoff <= 0 or cutoff >= rate / 2 or len(signal) == 0: return signal
    rc = 1.0 / (2 * math.pi * cutoff); alpha = (1.0 / rate) / (rc + 1.0 / rate)
    kernel_len = int(min(len(signal), max(8, 6 * rc * rate)))
    k = np.exp(-np.arange(kernel_len) * alpha); k /= k.sum()
    return np.convolve(signal, k, mode='full')[:len(signal)]


def midi_to_hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def _scale_notes(root_midi, scale, low=-12, high=19):
    steps = SCALES[scale]
    notes = []
    for octave in range(-2, 3):
        for s in steps:
            m = root_midi + 12 * octave + s
            if root_midi + low <= m <= root_midi + high: notes.append(m)
    return sorted(set(notes))


def _number(value, name, low, high, what):
    try: v = float(value)
    except (TypeError, ValueError): raise ValueError(BAD_NUMBER.format(name=name, what=what))
    if not math.isfinite(v) or v < low or v > high: raise ValueError(BAD_NUMBER.format(name=name, what=what))
    return v


def music_from_mood(mood, seconds, seed, tempo=None, key='C', scale=None, layers=None):
    """A loop in three layers from a mood: deterministic for (mood, seconds, seed, tempo, key, scale). Whole bars, at least one, at most MAX_SECONDS."""
    if mood not in MOOD: raise ValueError(BAD_MOOD)
    if key not in KEYS: raise ValueError(BAD_KEY)
    seed = int(_number(seed, 'seed', 0, 2 ** 32 - 1, 'a whole number from 0 to 4294967295'))
    m = MOOD[mood]; rng = np.random.default_rng(seed)
    drawn = int(rng.integers(m['tempo'][0], m['tempo'][1] + 1))   # the draw always happens: a recipe with its tempo written replays the same clip
    tempo = int(_number(tempo if tempo else drawn, 'tempo', TEMPO[0], TEMPO[1], BAD_TEMPO)); scale = scale or m['scale']
    if scale not in SCALES: raise ValueError('scale is one of ' + ', '.join(SCALES))
    seconds = _number(seconds, 'seconds', MIN_SECONDS, MAX_SECONDS, BAD_SECONDS)
    root = KEYS[key]
    beat = 60.0 / tempo; bar = 4 * beat
    bars = max(1, min(int(round(seconds / bar)), int(MAX_SECONDS // bar))); total = bars * bar
    n = int(total * RATE); mix = np.zeros(n)
    want = set(layers or ('bass', 'pad', 'lead'))
    degrees = [int(x) for x in rng.choice(len(SCALES[scale]), size=4, replace=True)]
    chord_roots = [root + SCALES[scale][d] for d in degrees]
    if 'bass' in want:
        for b_ in range(bars):
            r = chord_roots[b_ % 4] - 12
            for b in range(4):
                if b == 0 or rng.random() < m['density']:
                    start = int((b_ * 4 + b) * beat * RATE); length = beat * (0.9 if b else 1.2)
                    tone = _tone(midi_to_hz(r), length, m['bass']) * _adsr(int(length * RATE), 0.01, 0.08, 0.6, 0.12)
                    tone = _lowpass(tone, m['cutoff'] * 0.6); end = min(n, start + len(tone)); mix[start:end] += 0.42 * tone[:end - start]
    if 'pad' in want:
        for b_ in range(bars):
            r = chord_roots[b_ % 4]; start = int(b_ * bar * RATE); length = bar
            chord = np.zeros(int(length * RATE))
            for interval in (0, SCALES[scale][2 % len(SCALES[scale])], 7):
                chord += _tone(midi_to_hz(r + interval), length, m['pad'])
            chord = _lowpass(chord / 3, m['cutoff'] * 0.5) * _adsr(len(chord), 0.4, 0.3, 0.8, 0.8)
            end = min(n, start + len(chord)); mix[start:end] += m['pad_level'] * 0.5 * chord[:end - start]
    if 'lead' in want:
        notes = _scale_notes(root + 12, scale, low=-5, high=14); current = len(notes) // 2
        for i in range(bars * 8):
            swing = m['swing'] * beat / 2 if i % 2 else 0.0
            if rng.random() > m['density'] and i % 8 not in (0, 4): continue
            current = int(np.clip(current + int(rng.choice([-2, -1, -1, 0, 1, 1, 2, 3, -3])), 0, len(notes) - 1))
            start = int((i * beat / 2 + swing) * RATE); length = beat / 2 * (1.8 if i % 8 == 7 else 0.95)
            tone = _tone(midi_to_hz(notes[current]), length, m['lead']) * _adsr(int(length * RATE), 0.005, 0.06, 0.5, 0.1)
            tone = _lowpass(tone, m['cutoff']); end = min(n, start + len(tone)); mix[start:end] += 0.3 * tone[:end - start]
    recipe = dict(kind='music', mood=mood, tempo=tempo, key=key, scale=scale, bars=bars, seconds=round(total, 3), seconds_asked=round(seconds, 3), seed=seed, layers=sorted(want))
    return _finish(mix), recipe


def check_score(score):
    """The score as the station plays it, or a ValueError that says the shape."""
    if not isinstance(score, dict) or not isinstance(score.get('layers'), list) or not 1 <= len(score['layers']) <= MAX_LAYERS: raise ValueError(BAD_SCORE)
    tempo = int(_number(score.get('tempo', 110), 'tempo', TEMPO[0], TEMPO[1], BAD_TEMPO))
    layers = []
    for layer in score['layers']:
        if not isinstance(layer, dict) or not isinstance(layer.get('notes'), list) or not 1 <= len(layer['notes']) <= MAX_NOTES: raise ValueError(BAD_SCORE)
        wave_name = layer.get('wave', 'sine')
        if wave_name not in WAVES: raise ValueError('wave is one of ' + ', '.join(WAVES))
        notes = []
        for note in layer['notes']:
            if not isinstance(note, (list, tuple)) or not 2 <= len(note) <= 3: raise ValueError(BAD_SCORE)
            midi = int(_number(note[0], 'midi', 0, 127, BAD_SCORE)); beats = _number(note[1], 'beats', 0.05, MAX_BEATS, BAD_SCORE)
            velocity = _number(note[2], 'velocity', 0, 1, BAD_SCORE) if len(note) > 2 else 1.0
            notes.append([midi, round(beats, 4), round(velocity, 3)])
        layers.append(dict(wave=wave_name, level=_number(layer.get('level', 0.35), 'level', 0, 1, 'from 0 to 1'), cutoff=_number(layer.get('cutoff', 3000), 'cutoff', 50, 20000, 'in Hz from 50 to 20000'), notes=notes))
    return dict(tempo=tempo, layers=layers)


def music_from_score(score, seconds=None):
    """A loop from an explicit score. A note of midi 0 is a rest; a note past the clip's end is cut at it (never synthesized in full). Deterministic."""
    score = check_score(score); tempo = score['tempo']; beat = 60.0 / tempo
    longest = max(sum(float(note[1]) for note in layer['notes']) * beat for layer in score['layers'])
    total = _number(seconds if seconds else longest, 'seconds', MIN_SECONDS, MAX_SECONDS, BAD_SECONDS)
    n = int(total * RATE); mix = np.zeros(n)
    for layer in score['layers']:
        level = layer['level']; cutoff = layer['cutoff']; cursor = 0.0
        for midi, beats, velocity in layer['notes']:
            if cursor >= total: break
            length = min(beats * beat, total - cursor)
            if midi > 0 and length > 0.002:
                start = int(cursor * RATE)
                tone = _tone(midi_to_hz(midi), length, layer['wave']) * _adsr(int(length * RATE), 0.005, 0.05, 0.6, min(0.2, length / 2))
                tone = _lowpass(tone, cutoff); end = min(n, start + len(tone)); mix[start:end] += level * velocity * tone[:end - start]
            cursor += beats * beat
    return _finish(mix), dict(kind='music', tempo=tempo, seconds=round(total, 3), seconds_asked=round(total, 3), layers=len(score['layers']), score=score)


RECIPES = {
    'shot':       dict(seconds=0.18, f0=900, f1=180, wave='square', noise=0.25, a=0.002, d=0.05, s=0.3, r=0.08),
    'hit':        dict(seconds=0.12, f0=300, f1=80, wave='saw', noise=0.5, a=0.001, d=0.04, s=0.2, r=0.06),
    'explosion':  dict(seconds=0.9, f0=120, f1=30, wave='noise', noise=0.85, a=0.005, d=0.3, s=0.4, r=0.5),
    'warning':    dict(seconds=1.2, f0=660, f1=660, wave='square', noise=0.0, a=0.01, d=0.1, s=0.8, r=0.1, pulses=3),
    'pickup':     dict(seconds=0.3, f0=600, f1=1200, wave='triangle', noise=0.0, a=0.002, d=0.05, s=0.6, r=0.12, steps=3),
    'boss_death': dict(seconds=2.4, f0=220, f1=25, wave='saw', noise=0.6, a=0.01, d=0.8, s=0.5, r=1.2),
    'engine':     dict(seconds=2.0, f0=70, f1=90, wave='saw', noise=0.4, a=0.3, d=0.2, s=0.9, r=0.4),
    'countdown':  dict(seconds=0.25, f0=880, f1=880, wave='sine', noise=0.0, a=0.002, d=0.05, s=0.5, r=0.1),
    'ui':         dict(seconds=0.09, f0=1400, f1=1600, wave='sine', noise=0.0, a=0.001, d=0.02, s=0.4, r=0.05),
    'success':    dict(seconds=1.4, f0=440, f1=880, wave='triangle', noise=0.0, a=0.01, d=0.2, s=0.7, r=0.4, steps=4),
    'failure':    dict(seconds=1.6, f0=440, f1=140, wave='saw', noise=0.2, a=0.01, d=0.4, s=0.5, r=0.6, steps=3),
    'thrust':     dict(seconds=3.0, f0=40, f1=55, wave='noise', noise=0.9, a=0.5, d=0.3, s=0.9, r=0.8),
    'alarm':      dict(seconds=1.6, f0=520, f1=780, wave='square', noise=0.0, a=0.01, d=0.05, s=0.9, r=0.05, pulses=4),
}


def effect(name, seconds=None, pitch=1.0, brightness=1.0, noise=None, seed=0):
    """A short sound for an event, from a recipe with knobs: pitch (0.5 to 2), brightness (0.5 to 2), noise share (0 to 1; a noise recipe keeps at least 0.3), seed for the texture."""
    if name not in RECIPES: raise ValueError(BAD_EFFECT)
    seed = int(_number(seed, 'seed', 0, 2 ** 32 - 1, 'a whole number from 0 to 4294967295')); rng = np.random.default_rng(seed)
    rc = RECIPES[name]; total = _number(seconds if seconds else rc['seconds'], 'seconds', MIN_SECONDS, MAX_SECONDS, BAD_SECONDS)
    pitch = _number(pitch if pitch else 1.0, 'pitch', 0.5, 2.0, 'from 0.5 to 2'); brightness = _number(brightness if brightness else 1.0, 'brightness', 0.5, 2.0, 'from 0.5 to 2')
    share = rc['noise'] if noise is None else _number(noise, 'noise', 0, 1, 'from 0 to 1')
    if rc['wave'] == 'noise': share = max(share, 0.3)   # the noise is the sound of this recipe
    n = int(total * RATE); t = np.arange(n) / RATE
    f0, f1 = rc['f0'] * pitch, rc['f1'] * pitch
    steps = rc.get('steps'); pulses = rc.get('pulses')
    if steps:
        freqs = np.geomspace(f0, f1, steps); seg = max(1, n // steps); tone = np.zeros(n)
        for i, f in enumerate(freqs):
            part = _tone(f, seg / RATE, rc['wave'])[:seg] * _adsr(seg, 0.003, 0.05, 0.6, 0.08)
            tone[i * seg:(i + 1) * seg] = part[:len(tone[i * seg:(i + 1) * seg])]
    else:
        sweep = f0 * (f1 / f0) ** (t / total)
        phase = 2 * math.pi * np.cumsum(sweep) / RATE
        if rc['wave'] == 'noise': tone = np.zeros(n)
        elif rc['wave'] == 'sine': tone = np.sin(phase)
        elif rc['wave'] == 'square': tone = np.sign(np.sin(phase))
        elif rc['wave'] == 'saw': tone = 2 * ((phase / (2 * math.pi)) % 1.0) - 1
        else: tone = 2 * np.abs(2 * ((phase / (2 * math.pi)) % 1.0) - 1) - 1
        tone = tone * _adsr(n, rc['a'], rc['d'], rc['s'], rc['r'])
    if share > 0:
        texture = rng.uniform(-1, 1, n) * _adsr(n, rc['a'], rc['d'] * 1.5, rc['s'] * 0.6, rc['r'])
        texture = _lowpass(texture, 900 * brightness * (4 if name in ('explosion', 'boss_death', 'thrust') else 1))
        tone = (1 - share) * tone + share * texture
    if pulses:
        gate = (np.floor(t / total * pulses * 2) % 2 == 0).astype(float); tone = tone * gate
    tone = _lowpass(tone, 2500 * brightness)
    return _finish(tone), dict(kind='effect', effect=name, seconds=round(total, 3), seconds_asked=round(total, 3), pitch=round(pitch, 3), brightness=round(brightness, 3), noise=round(share, 3), seed=seed)


def _finish(signal):
    peak = float(np.max(np.abs(signal))) if len(signal) else 0.0
    if peak > 0: signal = signal / peak * 0.85
    return signal


def to_wav(signal, rate=RATE):
    """16-bit PCM mono WAV bytes."""
    data = (np.clip(signal, -1, 1) * 32767).astype('<i2').tobytes()
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(data)
    return buffer.getvalue()


def from_wav(data):
    with wave.open(io.BytesIO(data), 'rb') as w:
        frames = w.readframes(w.getnframes()); rate = w.getframerate(); channels = w.getnchannels(); width = w.getsampwidth()
    if width != 2: raise ValueError('16-bit WAV only')
    samples = np.frombuffer(frames, dtype='<i2').astype(float) / 32767
    if channels > 1: samples = samples.reshape(-1, channels).mean(axis=1)
    return samples, rate


def fingerprint(signal, rate=RATE, bands=8, fft=2048, every=0.05, min_db=-100.0, max_db=-30.0):
    """What the ear in the browser measures (browser-check.mjs: an AnalyserNode, fftSize 2048, smoothing 0, Blackman window, byte dB scale from
    -100 to -30 dB, sampled every 50 ms, eight geometric bands from 60 Hz to 16 kHz), computed here on the clip: rms_mean, rms_max, silent_share, bands."""
    n = len(signal)
    if n == 0: return dict(rms_mean=0.0, rms_max=0.0, silent_share=1.0, bands=[0] * bands)
    frame = int(rate * every); frames = max(1, n // frame)
    rms = np.array([math.sqrt(float(np.mean(signal[i * frame:(i + 1) * frame] ** 2))) for i in range(frames)])
    win = np.blackman(fft); nyq = rate / 2; lo, hi = 60.0, min(16000.0, nyq); acc = np.zeros(bands); count = 0
    padded = signal if n >= fft else np.concatenate([signal, np.zeros(fft - n)])
    for start in range(0, max(1, len(padded) - fft + 1), frame):
        spec = np.abs(np.fft.rfft(padded[start:start + fft] * win))[:fft // 2] / fft
        with np.errstate(divide='ignore'): db = 20 * np.log10(spec)
        byte = np.clip(255 * (db - min_db) / (max_db - min_db), 0, 255)
        for k in range(bands):
            f0 = lo * (hi / lo) ** (k / bands); f1 = lo * (hi / lo) ** ((k + 1) / bands)
            j0 = max(0, int(f0 / nyq * len(byte))); j1 = max(j0 + 1, int(f1 / nyq * len(byte)))
            acc[k] += float(byte[j0:j1].mean())
        count += 1
    return dict(rms_mean=round(float(rms.mean()), 4), rms_max=round(float(rms.max()), 4), silent_share=round(float((rms < 0.002).mean()), 2), bands=[int(round(v / max(1, count))) for v in acc])


def bands_of(print_):
    """The band vector of a fingerprint from the station (`bands`) or from the ear (`fingerprint`)."""
    return list((print_ or {}).get('bands') or (print_ or {}).get('fingerprint') or [])


def distance(a, b):
    """0 for the same sound, towards 1 for a different one: cosine distance of the band vectors plus a loudness term. Takes the station's and the ear's records alike."""
    va = np.array(bands_of(a), dtype=float); vb = np.array(bands_of(b), dtype=float)
    if len(va) == 0 or len(vb) == 0 or va.sum() == 0 or vb.sum() == 0: return 1.0
    cos = float(np.dot(va, vb) / (np.linalg.norm(va) * np.linalg.norm(vb)))
    return round(max(0.0, min(1.0, (1 - cos) + abs(float((a or {}).get('rms_mean', 0)) - float((b or {}).get('rms_mean', 0))))), 3)


def same_family(a, b):
    """Two music recipes within a tenth of each other's tempo, or two effects of one event: the pairs a spectral closeness means something for (the dB bands cluster the fast bright moods together)."""
    if a.get('kind') != b.get('kind'): return False
    if a.get('kind') == 'effect': return a.get('effect') == b.get('effect')
    ta, tb = float(a.get('tempo') or 0), float(b.get('tempo') or 0)
    return bool(ta and tb and abs(ta - tb) <= 0.1 * max(ta, tb))


def sidecar(recipe, print_):
    return json.dumps(dict(recipe=recipe, fingerprint=print_), ensure_ascii=False, indent=1)


def read_recipe(path):
    """The recipe beside a clip, or None when there is none to read."""
    side = path.with_suffix('.json')
    try: data = json.loads(side.read_text(encoding='utf-8'))
    except (OSError, ValueError): return None
    recipe = data.get('recipe') if isinstance(data, dict) else None
    return recipe if isinstance(recipe, dict) and recipe.get('kind') in KINDS else None


def make(kind, mood=None, effect_name=None, seconds=None, seed=None, tempo=None, key=None, scale=None, layers=None, score=None, pitch=None, brightness=None, noise=None, base=None):
    """One clip from the arguments of the tool: None means "not given"; `base` is the recipe of the clip varied, whose fields are the defaults."""
    base = dict(base or {})
    if kind not in KINDS: raise ValueError(BAD_KIND)
    pick = lambda value, name, default=None: default if value is None and name not in base else (base.get(name) if value is None else value)
    if kind == 'music':
        if score is not None or base.get('score'):
            return music_from_score(score if score is not None else base['score'], pick(seconds, 'seconds'))
        return music_from_mood(pick(mood, 'mood', ''), pick(seconds, 'seconds_asked', base.get('seconds') or 16.0), pick(seed, 'seed', 0), tempo=pick(tempo, 'tempo'),
                               key=pick(key, 'key', 'C'), scale=pick(scale, 'scale'), layers=pick(layers, 'layers'))
    return effect(pick(effect_name, 'effect', ''), pick(seconds, 'seconds_asked', base.get('seconds')), pick(pitch, 'pitch', 1.0), pick(brightness, 'brightness', 1.0), pick(noise, 'noise'), pick(seed, 'seed', 0))


def digest(data):
    return hashlib.sha256(data).hexdigest()[:12]
