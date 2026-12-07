import math
import os
import struct
import wave
import numpy as np

SR = 44100


def save_wav(path: str, samples: np.ndarray):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    peak = np.max(np.abs(samples))
    if peak > 0:
        samples = samples / max(peak, 1.0)
    int_samples = np.clip(samples * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(int_samples.tobytes())


def gen_pop(path: str):
    dur = 0.14
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    freq = 280 + 520 * np.exp(-t * 28)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    env = np.exp(-t * 32) * np.minimum(1.0, t / 0.005)
    sig = 0.75 * np.sin(phase) * env
    save_wav(path, sig)


def gen_ding(path: str):
    dur = 0.55
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    env = np.exp(-t * 7.0) * np.minimum(1.0, t / 0.004)
    sig = (
        0.55 * np.sin(2 * np.pi * 1046.5 * t)
        + 0.30 * np.sin(2 * np.pi * 2093.0 * t)
        + 0.15 * np.sin(2 * np.pi * 3136.0 * t)
    ) * env
    save_wav(path, sig)


def gen_boom(path: str):
    dur = 0.65
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    freq = 42 + 125 * np.exp(-t * 14)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    env = np.exp(-t * 4.8) * np.minimum(1.0, t / 0.004)
    sub = np.sin(phase) * env
    # Slight punchy saturation
    noise = np.random.uniform(-1, 1, len(t)) * np.exp(-t * 45) * 0.22
    sig = np.tanh((sub * 1.5 + noise)) * 0.85
    save_wav(path, sig)


def gen_whoosh(path: str):
    dur = 0.22
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    noise = np.random.normal(0, 1, len(t))
    # Simple moving average low-pass sweep
    env = np.sin(np.pi * t / dur) ** 1.5
    kernel = np.ones(18) / 18.0
    smooth = np.convolve(noise, kernel, mode="same")
    sig = smooth * env * 0.6
    save_wav(path, sig)


def gen_tick(path: str):
    """Bright woodblock-style clock tick (energy at 2-4 kHz so phone speakers play it)."""
    dur = 0.09
    t = np.linspace(0, dur, int(SR * dur), endpoint=False)
    env = np.exp(-t * 70.0) * np.minimum(1.0, t / 0.0015)
    sig = (0.6 * np.sin(2 * np.pi * 2400 * t) + 0.35 * np.sin(2 * np.pi * 3700 * t)
           + 0.25 * np.random.uniform(-1, 1, len(t)) * np.exp(-t * 160.0)) * env
    save_wav(path, sig)


def gen_bgm(path: str, duration: float = 45.0):
    """Generates a light, bouncy, copyright-free lo-fi pluck/marimba beat."""
    n = int(SR * duration)
    sig = np.zeros(n, dtype=np.float64)
    bpm = 116.0
    beat = 60.0 / bpm
    # C major pentatonic playful loop (C5, E5, G5, A5, G5, E5, D5, G4)
    notes = [523.25, 659.25, 783.99, 880.00, 783.99, 659.25, 587.33, 392.00]
    bass = [130.81, 130.81, 174.61, 174.61, 196.00, 196.00, 130.81, 196.00]

    step = beat / 2.0  # 8th notes
    total_steps = int(duration / step)
    for i in range(total_steps):
        start = int(i * step * SR)
        # Soft marimba pluck on selected steps
        if i % 2 == 0 or i % 8 in (3, 7):
            f = notes[i % len(notes)]
            d = min(0.28, (n - start) / SR)
            if d > 0.01:
                t = np.linspace(0, d, int(SR * d), endpoint=False)
                env = np.exp(-t * 11.0) * np.minimum(1.0, t / 0.006)
                tone = (0.65 * np.sin(2 * np.pi * f * t) + 0.2 * np.sin(4 * np.pi * f * t)) * env
                sig[start : start + len(tone)] += tone * 0.22

        # Warm soft bass on downbeats
        if i % 4 == 0:
            fb = bass[(i // 4) % len(bass)]
            d = min(0.45, (n - start) / SR)
            if d > 0.01:
                t = np.linspace(0, d, int(SR * d), endpoint=False)
                env = np.exp(-t * 5.0) * np.minimum(1.0, t / 0.01)
                tone = np.sin(2 * np.pi * fb * t) * env
                sig[start : start + len(tone)] += tone * 0.25

        # Soft shaker hi-hat on offbeats
        if i % 2 == 1:
            d = min(0.05, (n - start) / SR)
            if d > 0.005:
                t = np.linspace(0, d, int(SR * d), endpoint=False)
                hat = np.random.uniform(-1, 1, len(t)) * np.exp(-t * 80) * 0.05
                sig[start : start + len(hat)] += hat

    save_wav(path, sig * 0.7)


def ensure_all_sfx(sfx_dir: str):
    os.makedirs(sfx_dir, exist_ok=True)
    gens = {
        "pop.wav": gen_pop,
        "ding.wav": gen_ding,
        "boom.wav": gen_boom,
        "whoosh.wav": gen_whoosh,
        "tick.wav": gen_tick,
        "bgm.wav": gen_bgm,
    }
    for fname, fn in gens.items():
        p = os.path.join(sfx_dir, fname)
        if not os.path.exists(p):
            fn(p)


if __name__ == "__main__":
    ensure_all_sfx(os.path.join(os.path.dirname(__file__), "assets", "sfx"))
    print("SFX & BGM generated.")
