"""Original game soundtrack, synthesised from scratch (no samples, no AI music service, no third-party audio).

Every sound is generated here from sine waves, noise and plucked-string maths, and every note is written
in this file, so the music belongs to the game's author with no licence attached.

  python scripts/music-gen.py            # all tracks -> public/music/*.mp3
  python scripts/music-gen.py title win  # only these

Needs numpy and ffmpeg on PATH.
"""
import os, subprocess, sys, tempfile, wave
import numpy as np

SR = 44100
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ROOT, "public", "music")
rng = np.random.default_rng(7)


# ───────────── helpers ─────────────
def hz(m): return 440.0 * 2 ** ((m - 69) / 12)
def t_(n): return np.arange(n) / SR
def env(n, a=0.002, d=0.2):
    e = np.exp(-t_(n) / d)
    k = max(1, int(a * SR)); e[:k] *= np.linspace(0, 1, k)
    return e
def fft_filter(x, lo=None, hi=None):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); g = np.ones_like(f)
    if hi: g *= 1 / np.sqrt(1 + (f / hi) ** 8)
    if lo: g *= 1 - 1 / np.sqrt(1 + (f / lo) ** 8)
    return np.fft.irfft(X * g, len(x))

_cache = {}
def cached(key, fn):
    if key not in _cache: _cache[key] = fn()
    return _cache[key]


# ───────────── instruments (mono arrays) ─────────────
def kick(v=1.0):
    n = int(0.32 * SR); t = t_(n)
    f = 46 + 95 * np.exp(-t / 0.035)
    return v * np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.001, 0.11)

def soft_kick(v=1.0):
    n = int(0.4 * SR); t = t_(n)
    f = 50 + 50 * np.exp(-t / 0.05)
    return v * np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.004, 0.14)

def noise_hit(dur, lo, hi, decay, seed):
    n = int(dur * SR)
    x = np.random.default_rng(seed).standard_normal(n)
    return fft_filter(x, lo, hi) * env(n, 0.001, decay)

def shaker(v=1.0, long=False):
    x = cached(("sh", long), lambda: noise_hit(0.12 if long else 0.06, 5200, 11000, 0.035 if long else 0.014, 3))
    return v * 0.5 * x

def rim(v=1.0):
    def mk():
        n = int(0.09 * SR); t = t_(n)
        return (np.sin(2 * np.pi * 1750 * t) + 0.5 * np.sin(2 * np.pi * 2630 * t)) * env(n, 0.0005, 0.014) \
            + 0.25 * noise_hit(0.09, 1500, 6000, 0.01, 5)
    return v * 0.5 * cached("rim", mk)

def clave(v=1.0):
    def mk():
        n = int(0.12 * SR); t = t_(n)
        return np.sin(2 * np.pi * 2350 * t) * env(n, 0.0005, 0.022)
    return v * 0.45 * cached("clave", mk)

def snare(v=1.0):
    def mk():
        n = int(0.2 * SR); t = t_(n)
        return 0.8 * noise_hit(0.2, 900, 7500, 0.055, 9) + 0.5 * np.sin(2 * np.pi * 190 * t) * env(n, 0.001, 0.05)
    return v * 0.5 * cached("snare", mk)

def conga(pitch=220, v=1.0, slap=False):
    def mk():
        n = int(0.3 * SR); t = t_(n)
        f = pitch * (1 + 0.25 * np.exp(-t / 0.012))
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.001, 0.07 if slap else 0.12)
        x += 0.35 * np.sin(2 * np.pi * np.cumsum(f * 1.59) / SR) * env(n, 0.001, 0.04)
        if slap: x += 0.5 * noise_hit(0.3, 1200, 5000, 0.012, 11)
        return x
    return v * 0.6 * cached(("conga", pitch, slap), mk)

def talking_drum(f0, f1, v=1.0, dur=0.42):
    """Pitch glides from f0 to f1 like a squeezed hourglass drum."""
    n = int(dur * SR); t = t_(n)
    f = f1 + (f0 - f1) * np.exp(-t / 0.09)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.3 * np.sin(2 * np.pi * np.cumsum(f * 2.02) / SR)
    return v * 0.7 * np.tanh(1.5 * x * env(n, 0.002, 0.16))

def log_drum(m, v=1.0, dur=0.5):
    def mk():
        n = int(dur * SR); t = t_(n); f0 = hz(m)
        f = f0 * (1 + 0.5 * np.exp(-t / 0.018))
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.002, dur * 0.42)
        return np.tanh(2.6 * x) * 0.75
    return v * cached(("log", m, dur), mk)

def bass(m, dur, v=1.0):
    def mk():
        n = int(dur * SR); t = t_(n); f = hz(m)
        x = np.sin(2 * np.pi * f * t) + 0.42 * np.sin(2 * np.pi * 2 * f * t) + 0.12 * np.sin(2 * np.pi * 3 * f * t)
        e = env(n, 0.004, max(0.12, dur * 0.7))
        k = min(n, int(0.02 * SR)); e[-k:] *= np.linspace(1, 0, k)
        return np.tanh(1.3 * x * e) * 0.8
    return v * cached(("bass", m, round(dur, 3)), mk)

def pluck(m, dur=0.6, v=1.0, bright=0.55):
    """Karplus-Strong plucked string: the clean, bright guitar of highlife."""
    def mk():
        f = hz(m); N = max(2, int(round(SR / f))); n = int(dur * SR)
        buf = np.random.default_rng(m * 13 + 1).uniform(-1, 1, N)
        buf = bright * buf + (1 - bright) * 0.5 * (buf + np.roll(buf, 1))
        out = np.empty(n + N); pos = 0
        damp = 0.996 if m < 60 else 0.994
        while pos < n:
            out[pos:pos + N] = buf
            buf = damp * 0.5 * (buf + np.roll(buf, 1))
            pos += N
        x = out[:n] * env(n, 0.001, dur * 0.8)
        k = min(n, int(0.015 * SR)); x[-k:] *= np.linspace(1, 0, k)
        return fft_filter(x, 110, 6500)
    return v * cached(("pl", m, round(dur, 3), bright), mk)

def kalimba(m, dur=0.9, v=1.0):
    def mk():
        n = int(dur * SR); t = t_(n); f = hz(m)
        x = np.sin(2 * np.pi * f * t) * env(n, 0.002, dur * 0.32)
        x += 0.35 * np.sin(2 * np.pi * f * 2.0 * t) * env(n, 0.002, dur * 0.14)
        x += 0.18 * np.sin(2 * np.pi * f * 5.4 * t) * env(n, 0.001, 0.03)
        return x * 0.8
    return v * cached(("kal", m, round(dur, 3)), mk)

def horn(m, dur, v=1.0):
    def mk():
        n = int(dur * SR); t = t_(n); f = hz(m)
        vib = 1 + 0.004 * np.sin(2 * np.pi * 5.2 * t) * np.minimum(1, t / 0.25)
        ph = 2 * np.pi * np.cumsum(f * vib) / SR
        x = sum(np.sin(h * ph) / h ** 1.15 for h in range(1, 9))
        a = int(0.035 * SR); r = min(n // 3, int(0.07 * SR))
        e = np.ones(n); e[:a] = np.linspace(0, 1, a); e[-r:] *= np.linspace(1, 0, r)
        e *= 0.75 + 0.25 * np.exp(-t / 0.18)
        return fft_filter(x * e, 150, 3800) * 0.42
    return v * cached(("horn", m, round(dur, 3)), mk)

def pad(ms, dur, v=1.0):
    n = int(dur * SR); t = t_(n); x = np.zeros(n)
    for m in ms:
        for det in (-0.06, 0.0, 0.07):
            f = hz(m + det)
            x += np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) + 0.25 * np.sin(2 * np.pi * 2 * f * t)
    a = int(min(0.6, dur * 0.3) * SR); r = int(min(0.9, dur * 0.35) * SR)
    e = np.ones(n); e[:a] = np.linspace(0, 1, a) ** 2; e[-r:] *= np.linspace(1, 0, r) ** 2
    return v * 0.06 * x * e

def synth_pluck(m, dur=0.3, v=1.0):
    def mk():
        n = int(dur * SR); t = t_(n); f = hz(m)
        x = sum(np.sin(2 * np.pi * h * f * t) / h for h in range(1, 7))
        return fft_filter(x * env(n, 0.002, dur * 0.4), 200, 4200) * 0.5
    return v * cached(("sp", m, round(dur, 3)), mk)


# ───────────── mixer ─────────────
class Mix:
    def __init__(self, bpm, bars, swing=0.0, tail=2.0):
        self.bpm = bpm; self.step = 60 / bpm / 4; self.swing = swing
        self.len = int((bars * 16 * self.step + tail) * SR)
        self.dry = np.zeros((2, self.len)); self.wet = np.zeros((2, self.len))
        self.bars = bars

    def at(self, bar, step):
        s = bar * 16 + step
        t = s * self.step
        if int(step) % 2 == 1: t += self.swing * self.step
        return t

    def add(self, x, bar, step, pan=0.0, rev=0.0, late=0.0):
        i = int((self.at(bar, step) + late) * SR)
        if i >= self.len or i < 0: return
        x = x[: self.len - i]
        l = np.cos((pan + 1) * np.pi / 4); r = np.sin((pan + 1) * np.pi / 4)
        self.dry[0, i:i + len(x)] += x * l; self.dry[1, i:i + len(x)] += x * r
        if rev:
            self.wet[0, i:i + len(x)] += x * l * rev; self.wet[1, i:i + len(x)] += x * r * rev

    def render(self, rev_time=1.1, fade_in=0.0, fade_out=1.2):
        n = int(rev_time * SR); out = self.dry.copy()
        for ch in range(2):
            ir = np.random.default_rng(100 + ch).standard_normal(n) * np.exp(-t_(n) / (rev_time / 5))
            ir[: int(0.012 * SR)] = 0
            ir = fft_filter(ir, 250, 5200); ir /= np.sqrt(np.sum(ir ** 2))
            m = self.len + n; L = 1 << (m - 1).bit_length()
            y = np.fft.irfft(np.fft.rfft(self.wet[ch], L) * np.fft.rfft(ir, L), L)[: self.len]
            out[ch] += 0.55 * y
        if fade_in:
            k = int(fade_in * SR); out[:, :k] *= np.linspace(0, 1, k)
        k = int(fade_out * SR); out[:, -k:] *= np.linspace(1, 0, k) ** 1.5
        out = np.tanh(out / (np.max(np.abs(out)) * 0.55)) * 0.55  # gentle glue
        return out / np.max(np.abs(out)) * 0.9


PENT_MAJ = [0, 2, 4, 7, 9]
PENT_MIN = [0, 3, 5, 7, 10]
def deg(scale, i): return scale[i % 5] + 12 * (i // 5)
def vel(base, spread=0.12): return base * (1 + rng.uniform(-spread, spread))

# chord = (root midi offset from key, quality) → tones
def triad(root, q): return [root, root + (4 if q == "M" else 3), root + 7]

GTR_PAT = [(0, 3), (2, 2), (3, 4), (5, 3), (6, 2), (8, 4), (10, 3), (11, 2), (13, 4), (14, 3)]   # (step, tone index)
GTR_PAT2 = [(0, 2), (1, 3), (3, 4), (4, 3), (6, 2), (8, 3), (9, 4), (11, 3), (12, 2), (14, 4)]
BASS_PAT = [(0, 0, 3), (3, 0, 2), (6, 2, 2), (8, 0, 3), (11, 1, 2), (14, 2, 2)]                # (step, tone, len)
CLAVE = [0, 3, 6, 10, 12]

def guitar_bar(mx, bar, key, chord, pat, v=0.5, pan=-0.35, octave=0):
    r, q = chord; tones = triad(key + r, q); tones = tones + [t + 12 for t in tones]
    for step, ti in pat:
        m = tones[ti] + octave
        mx.add(pluck(m, 0.55, vel(v)), bar, step, pan, rev=0.18, late=rng.uniform(0, 0.006))

def bass_bar(mx, bar, key, chord, pat=BASS_PAT, v=0.62, octave=-24):
    r, q = chord; tones = triad(key + r + octave, q)
    for step, ti, ln in pat:
        mx.add(bass(tones[ti], ln * mx.step * 0.95, vel(v, 0.06)), bar, step)

def melody(mx, bar0, key, scale, phrase, inst, v=0.42, pan=0.3, rev=0.35, shift=0):
    for step, d, ln in phrase:
        mx.add(inst(key + deg(scale, d + shift), ln * mx.step * 1.6 + 0.25, vel(v, 0.08)), bar0 + step // 16, step % 16, pan, rev)

def perc_bar(mx, bar, level=2, fill=False):
    for s in range(16):
        acc = 1.0 if s % 4 == 0 else (0.75 if s % 2 == 0 else 0.5)
        if level >= 1 and (s % 2 == 0 or level >= 2): mx.add(shaker(vel(0.55 * acc), long=(s % 4 == 2)), bar, s, 0.45)
    if level >= 1:
        for s in CLAVE: mx.add(clave(vel(0.8)), bar, s, -0.5, rev=0.2)
    if level >= 2:
        for s in (0, 7, 8): mx.add(kick(vel(0.85 if s != 7 else 0.5, 0.05)), bar, s)
        for s, p, sl in ((2, 300, False), (4, 220, True), (7, 300, False), (10, 220, False), (11, 300, False), (12, 220, True), (15, 300, False)):
            mx.add(conga(p, vel(0.7), sl), bar, s, 0.2 if p == 300 else -0.15, rev=0.15)
    if fill:
        for i, s in enumerate((10, 11, 12, 13, 14, 15)):
            mx.add(conga(220 + 35 * (i % 3), 0.55 + 0.07 * i, i % 2 == 0), bar, s, -0.3 + 0.12 * i, rev=0.2)

PHR_A = [(0, 5, 2), (2, 6, 2), (4, 7, 3), (8, 6, 2), (10, 5, 4), (16, 4, 2), (18, 5, 2), (20, 7, 4), (26, 5, 2), (28, 4, 4),
         (32, 5, 2), (34, 6, 2), (36, 7, 2), (38, 8, 2), (40, 9, 4), (46, 8, 2), (48, 7, 3), (52, 5, 3), (56, 4, 2), (58, 5, 6)]
PHR_B = [(0, 9, 3), (3, 8, 3), (6, 7, 2), (8, 8, 4), (14, 7, 2), (16, 6, 3), (19, 5, 3), (22, 6, 2), (24, 7, 6),
         (32, 9, 3), (35, 8, 3), (38, 7, 2), (40, 6, 2), (42, 7, 2), (44, 8, 4), (48, 7, 2), (50, 6, 2), (52, 5, 4), (58, 5, 6)]
PHR_C = [(0, 3, 4), (6, 4, 2), (8, 5, 6), (16, 4, 4), (22, 3, 2), (24, 2, 6), (32, 3, 4), (38, 5, 2), (40, 6, 6), (48, 5, 4), (54, 4, 2), (56, 5, 8)]


# ───────────── tracks ─────────────
def highlife(bpm, key, prog, bars, mel_inst=kalimba, horns=False, swing=0.1, energy=2):
    """prog: list of chords, one per bar, cycled. Sections of 8 bars: groove → melody → answer → melody + lift."""
    mx = Mix(bpm, bars, swing)
    for b in range(bars):
        ch = prog[b % len(prog)]; sec = b // 8; last = b == bars - 1
        lvl = 1 if b < 2 else energy
        perc_bar(mx, b, lvl, fill=(b % 8 == 7 and not last))
        if not last:
            guitar_bar(mx, b, key, ch, GTR_PAT if (b // 2) % 2 == 0 else GTR_PAT2, 0.5)
            if sec >= 1: guitar_bar(mx, b, key, ch, [(s, t) for s, t in GTR_PAT2 if s % 4 in (0, 3)], 0.3, pan=0.45, octave=12)
            if b >= 2: bass_bar(mx, b, key, ch)
            if horns and sec % 2 == 1:
                tones = triad(key + ch[0], ch[1])
                for s, ln in ((0, 2), (3, 1), (6, 3)) if b % 2 == 0 else ((2, 1), (4, 1), (8, 4)):
                    for i, tn in enumerate(tones): mx.add(horn(tn + 12, ln * mx.step * 0.9, 0.5), b, s, -0.2 + 0.2 * i, rev=0.25)
    for sec in range(1, bars // 8):
        phrase = (PHR_A, PHR_B, PHR_A, PHR_C)[(sec - 1) % 4]
        melody(mx, sec * 8, key + 12, PENT_MAJ, phrase, mel_inst)
        if sec % 2 == 0: melody(mx, sec * 8 + 4, key + 12, PENT_MAJ, PHR_B if phrase is PHR_A else PHR_A, mel_inst, v=0.36)
        else: melody(mx, sec * 8 + 4, key + 12, PENT_MAJ, phrase, mel_inst, v=0.34, shift=1)
    # last bar: everyone lands on the home chord and rings out, so the loop restart feels like a breath
    tones = triad(key, "M")
    for i, tn in enumerate(tones + [tones[0] + 12]): mx.add(pluck(tn, 1.8, 0.5), bars - 1, i * 0.5, -0.3 + 0.2 * i, rev=0.4)
    mx.add(bass(key - 24, 1.6, 0.6), bars - 1, 0); mx.add(kick(0.8), bars - 1, 0)
    mx.add(kalimba(key + 24, 1.6, 0.4), bars - 1, 2, 0.3, rev=0.5)
    return mx.render()

def title():   # bright and welcoming, C major
    return highlife(112, 60, [(0, "M"), (5, "M"), (0, "M"), (7, "M")], 33)

def day():     # relaxed daytime compound, G major
    return highlife(100, 55, [(0, "M"), (9, "m"), (5, "M"), (7, "M")], 41, swing=0.14)

def owambe():  # party! F major with horns
    return highlife(124, 53, [(0, "M"), (0, "M"), (5, "M"), (7, "M")], 33, horns=True, swing=0.06)

def night():   # slow and warm: kalimba, soft pad, crickets of shaker
    bpm, key, bars = 84, 57, 33          # A minor
    prog = [(0, "m"), (8, "M"), (3, "M"), (7, "m")]
    mx = Mix(bpm, bars, 0.12, tail=3.0)
    for b in range(bars - 1):
        ch = prog[b % 4]; tones = triad(key + ch[0], ch[1])
        mx.add(pad([t for t in tones] + [tones[0] + 12], 16 * mx.step * 1.05, 0.9), b, 0, 0.0, rev=0.6)
        for s in (0, 6, 10): mx.add(bass(tones[0] - 24 if s != 6 else tones[2] - 24, 4 * mx.step, 0.5), b, s)
        for s in range(0, 16, 2): mx.add(shaker(vel(0.28 if s % 4 else 0.4), long=True), b, s, 0.5)
        if b >= 4:
            mx.add(soft_kick(0.5), b, 0); mx.add(rim(0.35), b, 8, -0.3, rev=0.4); mx.add(soft_kick(0.35), b, 10)
        arp = [0, 1, 2, 1, 3, 2, 1, 2] if b % 2 == 0 else [2, 1, 0, 1, 2, 3, 2, 1]
        up = tones + [tones[0] + 12]
        for i, a in enumerate(arp): mx.add(kalimba(up[a] + 12, 1.1, vel(0.3)), b, i * 2, -0.35, rev=0.5)
    for sec in range(1, bars // 8):
        melody(mx, sec * 8, key + 12, PENT_MIN, PHR_C, kalimba, v=0.42, rev=0.55)
        melody(mx, sec * 8 + 4, key + 12, PENT_MIN, PHR_C if sec % 2 else PHR_B, kalimba, v=0.36, rev=0.55, shift=1 if sec % 2 else -3)
    tones = triad(key, "m")
    mx.add(pad(tones + [key + 12], 3.5, 1.0), bars - 1, 0, 0, rev=0.7)
    for i, tn in enumerate(tones + [key + 12]): mx.add(kalimba(tn + 12, 2.0, 0.4), bars - 1, i * 1.5, 0.2, rev=0.6)
    return mx.render(rev_time=1.8, fade_in=0.8, fade_out=2.2)

def meeting():  # tense: talking drums argue over a low ostinato, D minor
    bpm, key, bars = 96, 50, 25
    mx = Mix(bpm, bars, 0.0)
    ost = [(0, 0), (3, 0), (6, 3), (8, 0), (11, 5), (14, 3)]
    for b in range(bars - 1):
        shiftb = -2 if b % 8 in (4, 5) else (3 if b % 8 == 6 else 0)
        for s, iv in ost: mx.add(bass(key - 12 + iv + shiftb, 2.4 * mx.step, vel(0.4, 0.05)), b, s)
        for s in range(0, 16, 2): mx.add(shaker(vel(0.4 if s % 4 else 0.6)), b, s, 0.4)
        mx.add(kick(0.6), b, 0); mx.add(kick(0.4), b, 10)
        for s, ti in ((2, 0), (5, 1), (9, 2), (13, 1)): mx.add(pluck(key + 12 + (0, 3, 7)[ti], 0.4, vel(0.3)), b, s, 0.35, rev=0.3)
        if b >= 2:
            # call (low drum, left) and answer (high drum, right)
            call = [(0, 150, 105), (3, 150, 120), (4, 120, 150)] if b % 2 == 0 else [(8, 240, 180), (10, 180, 240), (11, 240, 200), (14, 200, 150)]
            for s, f0, f1 in call: mx.add(talking_drum(f0, f1, vel(0.75)), b, s, -0.5 if b % 2 == 0 else 0.5, rev=0.3)
        if b >= 4:
            for s in (4, 12): mx.add(rim(0.55), b, s, -0.2, rev=0.3)
        if b >= 8 and b % 4 in (0, 1):
            for s, d in ((0, 5), (3, 6), (6, 7), (10, 6)) if b % 4 == 0 else ((0, 8), (4, 7), (8, 5)):
                mx.add(kalimba(key + 12 + deg(PENT_MIN, d), 0.8, 0.55), b, s, 0.3, rev=0.45)
        if b % 8 == 7:
            for i in range(6): mx.add(talking_drum(120 + 25 * i, 150 + 30 * i, 0.5 + 0.07 * i), b, 10 + i, -0.4 + 0.15 * i, rev=0.3)
        if b >= 8: mx.add(pad([key, key + 7, key + 15], 16 * mx.step, 0.55), b, 0, 0, rev=0.5)
    mx.add(talking_drum(160, 80, 0.9, 0.9), bars - 1, 0, 0, rev=0.5); mx.add(bass(key - 24, 1.8, 0.6), bars - 1, 0)
    mx.add(kalimba(key + 12, 1.8, 0.4), bars - 1, 2, 0.3, rev=0.5)
    return mx.render(rev_time=1.3)

def tobi():   # Tobi's speaker: four-on-the-floor with a bouncing log drum, A minor
    bpm, key, bars = 116, 45, 33
    prog = [(0, "m"), (0, "m"), (8, "M"), (10, "M")]
    mx = Mix(bpm, bars, 0.0)
    for b in range(bars - 1):
        ch = prog[b % 4]; tones = triad(key + ch[0], ch[1]); drop = b >= 4 and (b % 16) < 14
        for s in range(16): mx.add(shaker(vel(0.55 if s % 4 == 2 else 0.32)), b, s, 0.4 if s % 2 else -0.4)
        if drop:
            for s in (0, 4, 8, 12): mx.add(kick(0.9), b, s)
            for s in (4, 12): mx.add(snare(0.6), b, s, 0.1, rev=0.2)
            for s, ti, o in ((0, 0, 0), (3, 0, 0), (6, 2, 0), (7, 0, 12), (10, 0, 0), (13, 1, 0), (14, 2, 0)):
                mx.add(log_drum(tones[ti] + o, vel(0.6, 0.05)), b, s, 0, rev=0.08)
        else:
            mx.add(kick(0.7), b, 0)
            for s in (3, 6, 11): mx.add(rim(0.5), b, s, 0.3, rev=0.3)
        for s in (2, 5, 8, 11, 14):
            for i, tn in enumerate(tones): mx.add(synth_pluck(tn + 24, 0.22, vel(0.26)), b, s, -0.3 + 0.3 * i, rev=0.3)
        if b % 16 == 15:
            for i in range(8): mx.add(snare(0.3 + 0.05 * i), b, 8 + i, 0, rev=0.25)
    for sec in range(1, bars // 8):
        melody(mx, sec * 8, key + 24, PENT_MIN, PHR_A if sec % 2 else PHR_B, synth_pluck, v=0.4, rev=0.4)
        melody(mx, sec * 8 + 4, key + 24, PENT_MIN, PHR_B if sec % 2 else PHR_A, synth_pluck, v=0.34, rev=0.4, shift=1 if sec % 2 else 0)
    mx.add(kick(0.9), bars - 1, 0); mx.add(log_drum(key + 12, 0.7, 1.2), bars - 1, 0, 0, rev=0.3)
    for i, tn in enumerate(triad(key, "m")): mx.add(synth_pluck(tn + 24, 1.4, 0.4), bars - 1, 0, -0.3 + 0.3 * i, rev=0.5)
    return mx.render(rev_time=0.9)

def win():    # 9-second sting: rising run, horn chord, happy drums
    mx = Mix(120, 4, 0.0, tail=1.0)
    key = 60
    for i, d in enumerate([0, 1, 2, 3, 4, 5, 6, 7]): mx.add(kalimba(key + 12 + deg(PENT_MAJ, d), 0.6, 0.45 + 0.03 * i), 0, i, -0.4 + 0.1 * i, rev=0.4)
    for i in range(8): mx.add(conga(220 + 20 * (i % 4), 0.4 + 0.05 * i, i % 2 == 0), 0, 8 + i, -0.3 + 0.08 * i, rev=0.2)
    for bar, ch, ln in ((1, (0, "M"), 6), (1, (5, "M"), 6), (2, (7, "M"), 6), (2, (0, "M"), 22)):
        s = 0 if (bar, ch) in ((1, (0, "M")), (2, (7, "M"))) else 8
        tones = triad(key + ch[0], ch[1])
        for i, tn in enumerate(tones + ([tones[0] + 12] if ln > 10 else [])): mx.add(horn(tn, ln * mx.step, 0.55), bar, s, -0.3 + 0.2 * i, rev=0.35)
        mx.add(bass(key + ch[0] - 24, min(ln, 8) * mx.step, 0.6), bar, s); mx.add(kick(0.9), bar, s)
        for k in range(0, 8, 2): mx.add(shaker(0.5), bar, s + k, 0.4)
    for i, d in enumerate([5, 6, 7, 9, 10]): mx.add(kalimba(key + 12 + deg(PENT_MAJ, d), 1.2, 0.42), 2, 9 + i * 1.5, 0.3, rev=0.5)
    out = mx.render(rev_time=1.4, fade_out=1.6)
    return out[:, : 9 * SR]

def lose():   # 9-second sting: the classic sad slide, then one small hopeful note
    mx = Mix(88, 3, 0.0, tail=1.0)
    key = 57
    for i, (m, ln) in enumerate(((key + 7, 3), (key + 6, 3), (key + 5, 3), (key + 3, 10))):
        s = i * 4
        mx.add(horn(m, ln * mx.step * 1.05, 0.6), s // 16, s % 16, -0.1, rev=0.4)
        mx.add(horn(m - 9 if i < 3 else m - 8, ln * mx.step * 1.05, 0.4), s // 16, s % 16, 0.2, rev=0.4)
        mx.add(talking_drum(170 - 15 * i, 95 - 8 * i, 0.7), s // 16, s % 16, 0, rev=0.3)
    mx.add(bass(key - 24, 2.2, 0.6), 0, 12); mx.add(soft_kick(0.8), 0, 12)
    for i, d in enumerate((7, 5, 3, 2)): mx.add(kalimba(key + 12 + deg(PENT_MIN, d), 1.0, 0.36), 1, 10 + i * 2, 0.3, rev=0.55)
    mx.add(kalimba(key + 24, 2.0, 0.4), 2, 6, 0.2, rev=0.6)
    out = mx.render(rev_time=1.6, fade_out=1.8)
    return out[:, : 9 * SR]


TRACKS = {"title": (title, -16.0), "day": (day, -16.0), "night": (night, -16.5), "meeting": (meeting, -16.5),
          "owambe": (owambe, -15.5), "tobi": (tobi, -15.5), "win": (win, -18.5), "lose": (lose, -18.5)}

def save(name, audio, lufs):
    """Trim the silent tail (so the loop restarts promptly), set loudness with one fixed gain, encode."""
    os.makedirs(OUT, exist_ok=True)
    if name not in ("win", "lose"):
        loud = np.where(np.max(np.abs(audio), axis=0) > 10 ** (-48 / 20))[0]
        audio = audio[:, : min(audio.shape[1], loud[-1] + int(0.35 * SR))]
        k = int(0.3 * SR); audio[:, -k:] *= np.linspace(1, 0, k)
    with tempfile.TemporaryDirectory() as d:
        wav = os.path.join(d, name + ".wav")
        pcm = (np.clip(audio.T, -1, 1) * 32767).astype("<i2")
        with wave.open(wav, "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
        log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", wav, "-af", "ebur128", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        measured = float(log.rsplit("I:", 1)[1].split("LUFS")[0])
        peak_db = 20 * np.log10(np.max(np.abs(audio)))
        gain = min(lufs - measured, -1.5 - peak_db)
        mp3 = os.path.join(OUT, name + ".mp3")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-af", f"volume={gain:.2f}dB",
                        "-ar", "44100", "-b:a", "128k", "-metadata", "title=Compound Wahala - " + name,
                        "-metadata", "comment=Original music synthesised by scripts/music-gen.py", mp3], check=True)
    print(f"{name}: {audio.shape[1] / SR:.1f}s, gain {gain:+.1f} dB -> {mp3}")

if __name__ == "__main__":
    for name in (sys.argv[1:] or TRACKS):
        fn, lufs = TRACKS[name]
        rng = np.random.default_rng(sum(map(ord, name)))
        save(name, fn(), lufs)
