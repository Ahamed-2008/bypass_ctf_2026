#!/usr/bin/env python3
"""Read the audible clue and render the hidden writing in the Fireflies WAVs."""

import argparse
import io
from pathlib import Path
import wave
import zipfile

import numpy as np
from PIL import Image


LETTERS = ".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --.."
DIGITS = "----- .---- ..--- ...-- ....- ..... -.... --... ---.. ----."
MORSE = dict(zip(LETTERS.split() + DIGITS.split(), "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"))
MORSE.update({"..--.-": "_", "-.--.": "(", "-.--.-": ")"})


def load_transmissions(archive):
    parts = []
    with zipfile.ZipFile(archive) as handout:
        for index in range(1, 4):
            name = f"Transmission_{index:02}.wav"
            with wave.open(io.BytesIO(handout.read(name)), "rb") as wav:
                if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 24000):
                    raise ValueError(f"{name} must be mono PCM16 at 24 kHz")
                frames = wav.readframes(wav.getnframes())
                parts.append(np.frombuffer(frames, dtype="<i2"))
    return np.concatenate(parts)


def decode_morse(samples):
    # One RMS measurement per 10 ms. Loud runs are the 700 Hz Morse carrier.
    block_size = 240
    blocks = samples[: len(samples) // block_size * block_size].reshape(-1, block_size)
    tone = np.sqrt(np.mean(blocks.astype(float) ** 2, axis=1)) > 2000
    boundaries = np.r_[0, np.flatnonzero(tone[1:] != tone[:-1]) + 1, len(tone)]
    groups = []
    current = []
    for start, stop in zip(boundaries[:-1], boundaries[1:]):
        if tone[start]:
            current.append("." if stop - start < 14 else "-")
        elif stop - start >= 14 and current:
            groups.append("".join(current))
            current.clear()
    if current:
        groups.append("".join(current))
    return "".join(MORSE.get(group, "?") for group in groups)


def render_spectrogram(samples, output):
    window_size = 512
    hop_size = 280
    frames = np.lib.stride_tricks.sliding_window_view(samples, window_size)[::hop_size]
    spectrum = np.abs(np.fft.rfft(frames * np.hanning(window_size), axis=1)).T
    level = 20 * np.log10(1 + spectrum)

    # Crop to the bands carrying the lettering, above the loud Morse carrier.
    pixels = np.clip((level[::-1][60:220] - 50) * 8, 0, 255).astype(np.uint8)
    Image.fromarray(pixels).resize((1750, 460)).save(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="The original challenge ZIP")
    parser.add_argument("--output", type=Path, default=Path("fireflies-spectrogram.png"))
    args = parser.parse_args()

    samples = load_transmissions(args.archive)
    print(f"Joined audio: {len(samples) / 24000:.2f} seconds")
    print(f"Audible Morse: {decode_morse(samples)}")
    render_spectrogram(samples, args.output)
    print(f"Hidden lettering: {args.output}")


if __name__ == "__main__":
    main()
