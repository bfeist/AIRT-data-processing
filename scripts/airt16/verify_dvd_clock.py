"""Replay four Apollo 16 Disc 2 / 659 waveform checks. Diagnostics only.

Run from the repository root with the untrimmed title and original WAV.
The manually selected frame search regions are playback positions. No
transcript, expected UTC values or DVD-to-659 clock offset enter the search.
"""

import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import ndimage, signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sg-audio" / "01_sg-nara"))
import nara_irig as ir

FS = 8000
DVD_RATE = 0.99997
REEL_RATE = 0.9915
# DVD sound centre, half-window, rough DVD and reel Pr positions, independent
# reel control Pr position at the DVD second (when readable), control channel.
CASES = [
    (188.91, 0.04, 188.72, 8574.41, 8580.36, 1),
    (273.44, 0.06, 272.71, 8658.69, 8663.65, 0),
    (357.62, 0.06, 356.71, 8741.98, None, 0),
    (491.56, 0.06, 490.71, 8874.86, 8879.82, 0),
]


def bandpass(samples, band):
    sos = signal.butter(7, band, fs=FS, btype="bandpass", output="sos")
    return signal.sosfiltfilt(sos, samples)


def frame(samples, origin, estimate, rate):
    """Find the pulse comb locally and read fields without repairing any bits."""
    start = round((estimate - origin - 1) * FS)
    audio = samples[start : start + 3 * FS].astype(float)
    if rate == REEL_RATE:
        for freq in range(720, 1321, 60):
            stop = [(freq - 2) / rate, (freq + 2) / rate]
            sos = signal.butter(2, stop, fs=FS, btype="bandstop", output="sos")
            audio = signal.sosfiltfilt(sos, audio)
    env = abs(signal.hilbert(bandpass(audio, (640, 1380))))
    # Local levels for these transfers. Clip loud speech to limit its weight.
    level = np.clip((env - 0.011) / 0.006, -1, 1)
    grid = FS + np.arange(-320, FS + 320) * rate
    amp = np.interp(grid, np.arange(len(level)), level)
    # First two cycles high and last two low. Only position markers
    # should still be high in cycles six through eight.
    comb = np.zeros((100, 80))
    comb[:, :16] = 1
    comb[:, 64:] = -1
    comb[:, 40:64] = -0.35
    comb[ir.MARKS, 40:64] = 1.5
    comb[:, 16:40] = -0.1
    comb[ir.MARKS, 16:40] = 0.65
    at = signal.correlate(amp, comb.ravel(), mode="valid").argmax()
    t = origin + (start + grid[at]) / FS
    cells = amp[at : at + FS].reshape(100, 80)
    bits = (cells[:, 18:38].mean(axis=1) > 0).astype(int)
    markers = cells[:, 42:62].mean(axis=1) > 0
    day, h, m, s, binary = ir.fields(bits)
    decimal = h * 3600 + m * 60 + s if h < 24 and m < 60 and s < 60 else None
    print(f"  Pr {t:.5f}  marker slots {markers[ir.MARKS].sum()}/11"
          f"  day {day}  BCD {decimal}  SBS {binary}")
    return t, decimal, binary


def correlation(sample, search):
    energy = np.cumsum(np.r_[0, search**2])
    denom = (energy[len(sample):] - energy[:-len(sample)]) * (sample @ sample)
    return signal.correlate(search, sample, mode="valid") / np.sqrt(np.maximum(denom, 1e-20))


def compare(dvd, reel, origin, case):
    centre, half, dvd_hint, reel_hint, control_hint, channel = case
    # Independent search over 16 seconds, with both bands outside the carrier.
    base = round(centre)
    ref = dvd[round((centre-half-.2)*FS):round((centre+half+.2)*FS)].astype(float)
    grid = (base + 8388 - origin) * FS + np.arange(-8*FS, 8*FS) * REEL_RATE
    search = ndimage.map_coordinates(reel[:, 0].astype(float), [grid], order=3)
    bands = [(270, 680), (1380, 2320)]
    lo, hi = [correlation(bandpass(ref, f)[1600:-1600], bandpass(search, f)) for f in bands]
    score = np.sqrt(abs(lo * hi))
    peak = score.argmax()
    positions = origin + grid[round(half*FS):round(half*FS)+len(score)] / FS
    found = positions[peak]
    runner = score[abs(positions-found) > 0.125].max()
    print(f"DVD {centre:.3f}  659 {found:.5f}  r {lo[peak]:.3f} {hi[peak]:.3f}"
          f"  score {score[peak]:.3f}  next outside 125 ms {runner:.3f}")
    dt, db, ds = frame(dvd, 0, dvd_hint, DVD_RATE)
    rt, rb, rs = frame(reel[:, 0], origin, reel_hint, REEL_RATE)
    df, rf = (centre-dt)/DVD_RATE, (found-rt)/REEL_RATE
    if not all(half < f < 1-half for f in (df, rf)):
        raise ValueError("Waveform crosses a frame boundary. Review the match.")
    print(f"  phases {df:.5f} {rf:.5f}")
    if db == ds and rb == rs:
        print(f"  double-read difference {db-rb+df-rf:.5f} s")
    if control_hint:
        ct, cb, cs = frame(reel[:, channel], origin, control_hint, REEL_RATE)
        if cb != cs or cb not in (db, ds):
            raise ValueError("Check the independent control frame.")
        target = ct + df*REEL_RATE
        control = score[abs(positions-target) <= .050].max()
        print(f"  equal-time control 659 {target:.5f}  best within 50 ms {control:.3f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("title", type=Path)
    parser.add_argument("wav", type=Path)
    args = parser.parse_args()
    pcm = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(args.title), "-map", "0:a:0",
        "-ar", "8000", "-f", "s16le", "-"
    ])
    dvd = np.frombuffer(pcm, "<i2").reshape(-1, 2)[:, 0].astype("float32") / 32768
    with sf.SoundFile(str(args.wav)) as wav:
        if wav.samplerate != 48000 or wav.channels != 2:
            raise ValueError("Expected original 48 kHz stereo 659-AAA.")
        for case in CASES:
            origin = round(case[0]) + 8388 - 11
            wav.seek(origin * wav.samplerate)
            reel = signal.resample_poly(wav.read(22 * wav.samplerate, dtype="float32"), 1, 6, axis=0)
            compare(dvd, reel, origin, case)


if __name__ == "__main__":
    main()
