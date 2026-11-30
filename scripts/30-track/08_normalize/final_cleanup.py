"""Native 8 kHz residual-line reduction and activity-weighted speech presence EQ."""
import hashlib

import numpy as np
import soundfile as sf
from scipy import fft, ndimage, signal

RATE = 8000
PROBE = 4 * RATE
WINDOW = 4 * PROBE
HOP = WINDOW // 2
HUM_DB = 6.
PRESENCE_DB = 3.
PROBE_WINDOW = signal.windows.hann(PROBE, sym=False).astype('float32')
BLEND = signal.windows.hann(WINDOW, sym=False).astype('float32')
PRESENCE = signal.firwin2(161, [0, 700, 1100, 1650, 2100, 2600, 3250, 3650, 4000],
                          [0, 0, .20, .85, 1, .8, .2, 0, 0], fs=RATE).astype('float32')


def hum_lines(samples):
    """Require a narrow peak in at least three separate 4 s spectra within a 16 s window."""
    count = len(samples) // PROBE
    if count < 3:
        return np.empty(0)
    frames = samples[:count * PROBE].reshape(count, PROBE)
    mag = np.abs(fft.rfft(frames * PROBE_WINDOW))[:, :6017]
    average = np.mean(mag, axis=0)
    indices, _ = signal.find_peaks(average, distance=4, width=(None, 5))
    background = ndimage.uniform_filter1d(average, 33)
    indices = indices[average[indices] > 2 * background[indices]]
    indices = indices[(indices >= 160) & (indices <= 6000)]
    # Estimate each peak's local floor on both sides, allowing other sidebands within 1.5 Hz.
    flank = np.r_[np.arange(-16, -4), np.arange(5, 17)]
    neighborhood = indices[:, None] + flank
    floor = np.median(mag[:, neighborhood], axis=2)
    peak = mag[:, indices[:, None] + [-1, 0, 1]].max(axis=2)
    votes = (peak > 4 * np.maximum(floor, 1.e-5)).sum(axis=0)
    indices = indices[votes >= 3]
    # Parabolic interpolation of the log magnitude refines the 0.25 Hz grid.
    left, mid, right = np.log(np.maximum(average[indices[:, None] + [-1, 0, 1]], 1.e-12)).T
    offset = .5 * (left - right) / np.minimum(left - 2 * mid + right, -1.e-8)
    return (indices + np.clip(offset, -.5, .5)) * RATE / PROBE


def reduce_lines(samples, lines, cap):
    n = len(samples)
    gain_db = np.zeros(n // 2 + 1, dtype='float32')
    for hz in lines:
        a, b = int(np.ceil((hz - 1) * n / RATE)), int((hz + 1) * n / RATE) + 1
        distance = np.arange(a, b) * RATE / n - hz
        cut = -.5 * cap * (1 + np.cos(np.pi * distance))
        np.minimum(gain_db[a:b], cut, out=gain_db[a:b])
    return fft.irfft(fft.rfft(samples) * 10**(gain_db / 20), n=n)


def lift_speech(samples, cap):
    """Use the pilot's presence curve where active speech has little upper-band energy."""
    size = 160
    count = len(samples) // size
    if count < 3 or cap == 0:
        return samples, 0
    frames = samples[:count * size].reshape(count, size)
    power = np.abs(fft.rfft(frames * signal.windows.hann(size, sym=False).astype('float32'))) ** 2
    voice = power[:, 7:37].sum(axis=1)
    level = 10 * np.log10(np.maximum(voice, 1.e-12))
    amount = np.clip((level - np.percentile(level, 15) - 5) / 12, 0, 1)
    # Strong single carriers and already bright passages need no presence lift.
    amount *= (power.max(axis=1) < .48 * power.sum(axis=1))
    # Extend voiced evidence by 120 ms so consonants beside a voiced syllable receive the lift.
    band = power.copy()
    band[:, :3] = 0
    band[:, 69:] = 0
    corr = fft.irfft(band)
    voiced = corr[:, 20:81].max(axis=1) > .32 * np.maximum(corr[:, 0], 1.e-10)
    amount *= ndimage.maximum_filter1d(voiced, size=13)
    upper = power[:, 37:65].sum(axis=1)
    ratio_db = 10 * np.log10((voice + 1.e-12) / (upper + 1.e-12))
    amount *= np.clip((ratio_db - 3) / 9, 0, 1)
    amount = ndimage.gaussian_filter1d(amount**2 * (3 - 2 * amount), 1)
    if not np.any(amount):
        return samples, 0
    envelope = np.interp(np.arange(len(samples)), np.arange(count) * size + size // 2, amount)
    detail = signal.oaconvolve(samples, PRESENCE, mode='same')
    return samples + (10**(cap / 20) - 1) * envelope * detail, int(np.count_nonzero(amount > .1))


def clean(source, dest, cuts=(), hum_db=HUM_DB, presence_db=PRESENCE_DB, progress=lambda *_: None):
    """Overlap-add only the change to the dry audio. Reset overlap at each output-clock join."""
    digest = hashlib.sha256()
    windows = line_windows = line_count = active_frames = 0
    with sf.SoundFile(source) as audio:
        frames = len(audio)
        if audio.samplerate != RATE or audio.channels != 1:
            raise ValueError('Cleanup requires mono 8 kHz audio')
        with sf.SoundFile(dest, 'w', RATE, 1, subtype='FLOAT',
                          format='RF64' if frames * 4 >= 0xffffff00 else 'WAV') as out:
            for end in [*sorted(set(c for c in cuts if 0 < c < frames)), frames]:
                previous = np.empty(0, dtype='float32')
                tail = np.empty(0, dtype='float32')
                while audio.tell() < end or len(previous):
                    new = audio.read(min(end - audio.tell(), HOP), dtype='float32')
                    if not np.isfinite(new).all():
                        raise ValueError('Non-finite retimed audio')
                    digest.update(new.astype('<f4', copy=False).tobytes())
                    if len(previous):
                        x = np.concatenate((previous, new))
                        lines = hum_lines(x) if hum_db else []
                        y = reduce_lines(x, lines, hum_db) if len(lines) else x
                        y, activity = lift_speech(y, presence_db)
                        delta = (y - x) * BLEND[:len(x)]
                        out.write(previous + tail + delta[:len(previous)])
                        tail = delta[len(previous):]
                        windows += 1
                        line_windows += int(bool(len(lines)))
                        line_count += len(lines)
                        active_frames += activity
                        if windows % 30 == 1:
                            progress('Hum and speech clarity', out.tell() / frames)
                    else:
                        tail = np.zeros_like(new)
                    previous = new
            if out.tell() != frames:
                raise ValueError('Cleanup changed the frame count')
    return dict(decoded_float32_sha256=digest.hexdigest(), window_seconds=WINDOW/RATE,
                hop_seconds=HOP/RATE, hum_cap_db=hum_db, hum_half_width_hz=1.,
                windows=windows, windows_with_lines=line_windows, total_line_detections=line_count,
                presence_cap_db=presence_db, presence_center_hz=2100,
                active_presence_frames_in_overlapping_windows=active_frames)
