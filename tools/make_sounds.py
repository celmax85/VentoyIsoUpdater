"""
Generates the app's two sounds (SPEC: "Sons : fin de téléchargement,
erreur. Rien d'autre."): assets/sounds/done.wav and error.wav.

Synthesised here (no third-party audio, no licence question): short, soft,
16-bit mono WAV. Run again to regenerate: python tools/make_sounds.py
"""

import math
import os
import struct
import wave

RATE = 44100
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "sounds")


def tone(freq, start, length, volume, total):
    """A bell-like note: fast attack, exponential decay, a soft overtone."""
    out = [0.0] * total
    first = int(start * RATE)
    n = int(length * RATE)
    for i in range(n):
        t = i / RATE
        env = min(1.0, t / 0.006) * math.exp(-t * 7.0)
        s = math.sin(2 * math.pi * freq * t) + 0.25 * math.sin(2 * math.pi * freq * 2 * t)
        if first + i < total:
            out[first + i] += volume * env * s / 1.25
    return out


def mix(*tracks):
    return [sum(v) for v in zip(*tracks)]


def write(name, samples):
    os.makedirs(OUT, exist_ok=True)
    peak = max(1e-9, max(abs(s) for s in samples))
    scale = min(1.0, 0.9 / peak)
    with wave.open(os.path.join(OUT, name), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(s * scale * 32767)) for s in samples))


def main():
    total = int(0.75 * RATE)
    # done: two rising notes (G5 -> C6), gentle
    write("done.wav", mix(tone(783.99, 0.0, 0.7, 0.35, total), tone(1046.5, 0.11, 0.64, 0.35, total)))
    total = int(0.6 * RATE)
    # error: two low falling notes (A4 -> F4), discreet
    write("error.wav", mix(tone(440.0, 0.0, 0.5, 0.28, total), tone(349.23, 0.13, 0.47, 0.28, total)))


if __name__ == "__main__":
    main()
