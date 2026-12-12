"""Fit an experimental inverse tape map to a synthesized AM IRIG-B waveform."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import soundfile as sf
from numba import njit
from scipy import ndimage, signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import _bootstrap

_bootstrap.install()
from flutter import resample_at
from nara_irig import decode_stream

SR = 8000
CYCLE = 8
PULSE = 80
TILE = 32
MIX = np.exp(-2j * np.pi * np.arange(CYCLE) / CYCLE)
LOWPASS = signal.butter(4, 360, fs=SR, output="sos")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def demodulate(wave, begin=0):
    indices = (begin + np.arange(len(wave))) % CYCLE
    return signal.sosfiltfilt(LOWPASS, wave * MIX[indices]) * 2


def symbols(clocks):
    """Encode the timestamp, SBS and position markers from the decoded clock."""
    day, sod = clocks // 86400 + 1, clocks % 86400
    code = np.full((len(clocks), 100), 2, dtype=np.int8)
    code[:, [0, *range(9, 100, 10)]] = 8
    for value, pos, width in [
        (sod % 60 % 10, 1, 4), (sod % 60 // 10, 6, 3),
        (sod // 60 % 10, 10, 4), (sod // 60 % 60 // 10, 15, 3),
        (sod // 3600 % 10, 20, 4), (sod // 36000, 25, 2),
        (day % 10, 30, 4), (day // 10 % 10, 35, 4), (day // 100, 40, 2),
        (sod, 80, 9), (sod >> 9, 90, 8),
    ]:
        code[:, pos:pos+width] += 3 * ((value[:, None] >> np.arange(width)) & 1)
    return code


@njit
def choose_delay(observed, ideal, phase, weight, step):
    """Choose whole carrier cycles by matching pulse shapes and tracking continuity."""
    count = len(phase)
    states = 9
    costs = np.zeros(states)
    back = np.zeros((count, states), np.int8)
    radius = 2 * step
    # Use the envelope on both sides of each carrier measurement to resolve cycles.
    for i in range(5, count - 5):
        center = i * step + step // 2
        updated = np.empty(states)
        for state in range(states):
            shift = phase[i] + (state - states // 2) * CYCLE
            error = 0.
            for k in range(center - radius, center + radius, 4):
                p = k + shift
                j = int(p)
                v = ideal[j] + (p - j) * (ideal[j+1] - ideal[j])
                d = observed[k] - v
                error += min(d*d, .36)
            error /= (2 * radius / 4)
            best, previous = 1e9, 0
            for old in range(states):
                old_shift = phase[i-1] + (old - states // 2) * CYCLE
                delta = shift - old_shift
                cost = costs[old] + .024 * delta**2
                if cost < best:
                    best, previous = cost, old
            updated[state] = best + weight[i]*error + .0015*(shift/CYCLE)**2
            back[i, state] = previous
        costs = updated - updated.min()
    state = np.argmin(costs)
    delay = np.zeros(count)
    for i in range(count-6, 4, -1):
        delay[i] = phase[i] + (state - states // 2) * CYCLE
        state = back[i, state]
    return delay


def fit_block(samples, code, anchored, wav_phase):
    """Use all waveform samples with separate amplitude and timing estimates."""
    baseband = demodulate(samples)
    amp = abs(baseband)
    p20, p88 = np.percentile(amp, [20, 88])
    modulation = max(.025, p88 - p20)
    observed = np.clip((amp - p20) / modulation, -.6, 1.6)
    # Recover the year and control fields where the survey did not save their bits.
    # These optional bits carry no clock anchors.
    symbol_level = observed.reshape(-1, PULSE)[:, 24:34].mean(axis=1)
    code = code.copy()
    optional = np.arange(len(code)) % 100
    optional = ((optional >= 50) & (optional < 79)) & (optional % 10 != 9)
    code[optional & (symbol_level > .54)] = 5
    high = np.tile(np.arange(PULSE), len(code)) < np.repeat(code*CYCLE, PULSE)
    envelope = ndimage.gaussian_filter1d(high.astype(float), 1.6)
    ideal_wave = (p20 + modulation * envelope) * np.cos(
        2 * np.pi * (np.arange(len(high)) % CYCLE) / CYCLE + wav_phase
    )
    # Filter the synthesized waveform in the same measurement band as the capture.
    ideal = demodulate(ideal_wave)
    nominal_modulation = np.clip((abs(ideal) - p20) / modulation, 0, 1)
    phase_error = np.angle(
        (baseband * np.exp(-1j * wav_phase)).reshape(-1, TILE).mean(axis=1)
    ) * CYCLE / (2 * np.pi)
    magnitude = amp.reshape(-1, TILE).mean(axis=1)
    reliability = np.clip((magnitude - .022) / .035, 0, 1)
    reliability *= np.repeat(anchored, SR // TILE)
    delay = choose_delay(observed, nominal_modulation, phase_error, reliability, TILE)
    delay = np.interp(np.arange(len(samples)), np.arange(len(delay))*TILE + TILE/2, delay)
    # Refine the match against the full amplitude-modulated reference. Differentiate
    # both the complex envelope and the carrier. Limit influence from pulse-shape
    # errors and keep the refinement inside the selected carrier cycle.
    x = np.arange(len(samples), dtype=float)
    shifted = x + delay
    guess = np.interp(shifted, x, ideal) * np.exp(2j*np.pi*delay/CYCLE)
    slope = (np.interp(shifted, x, np.gradient(ideal)) + 2j*np.pi/CYCLE *
             np.interp(shifted, x, ideal)) * np.exp(2j*np.pi*delay/CYCLE)
    residual = baseband - guess
    robust = np.minimum(1, modulation / np.maximum(abs(residual), 1e-9))
    numerator = ndimage.gaussian_filter1d(robust * (slope.conj()*residual).real, 13)
    denominator = ndimage.gaussian_filter1d(robust * abs(slope)**2, 13)
    delay += np.clip(numerator / np.maximum(denominator, .0003), -1.5, 1.5)
    trust = np.repeat(reliability, TILE)
    trust = ndimage.gaussian_filter1d(trust, 64)
    delay = ndimage.gaussian_filter1d(delay, 48) * trust
    return delay, ideal_wave, float(np.mean(trust > .9)), float(np.mean(
        (symbol_level > .54)[optional]))


def seed_samples(source, seed, begin, end, origin):
    out = np.arange(begin, end) / SR
    lo = max(0, np.searchsorted(seed[:, 1], out[0]) - 1)
    hi = min(len(seed), np.searchsorted(seed[:, 1], out[-1]) + 2)
    positions = (np.interp(out, seed[lo:hi, 1], seed[lo:hi, 0]) - origin) * SR
    return read_positions(source, positions)


def read_positions(source, positions):
    left = max(0, int(np.floor(positions[0])) - 128)
    right = min(len(source), int(np.ceil(positions[-1])) + 129)
    source.seek(left)
    return resample_at(source.read(right-left), positions-left)


def calibrate(source, seed, origin, first, seconds):
    phase = []
    for k in np.linspace(2, seconds-4, 64, dtype=int):
        begin = first + k * SR
        z = demodulate(seed_samples(source, seed, begin, begin + SR, origin))
        # The frame marker and the full carrier cycles within its high level
        # calibrate the generator's constant phase offset.
        phase.append(np.mean(z[8:24]) / max(np.mean(abs(z[8:24])), 1e-6))
    result = np.mean(phase)
    if abs(result) < .35:
        raise ValueError(f"Uncertain fixed carrier phase: {abs(result):.3f}")
    return float(np.angle(result)), float(abs(result))


def verify(original, corrected, reference, survey, first, clocks):
    decoded, duration = decode_stream(corrected, sr=SR)
    start_clock, stop_clock = clocks[0], clocks[-1] + 1
    strict = [f for f in decoded if f.strict and start_clock <= f.clock < stop_clock]
    expected = np.array([first / SR + f.clock - start_clock for f in strict])
    residual = np.array([f.t for f in strict]) - expected
    given = {f["clock"]: f["t"] for f in survey["frames"] if f["strict"]}
    original_strict = sum(clock in given for clock in clocks)
    if len(residual) < .9 * original_strict:
        raise ValueError(f"Rendered WAV yielded only {len(residual)} strict in-span frames")
    reference_frames, _ = decode_stream(reference, sr=SR)
    reference_strict = sum(f.strict and start_clock <= f.clock < stop_clock
                           for f in reference_frames)
    if reference_strict < len(clocks)-2:
        raise ValueError(f"Synthesized reference decoded only {reference_strict} frames")
    def metrics(x):
        return dict(median_ms=float(np.median(x) * 1000),
                    centered_rms_ms=float(np.std(x) * 1000),
                    centered_p95_ms=float(np.percentile(abs(x - np.median(x)), 95)*1000))
    def carrier(path, positions):
        errors = []
        frequencies = []
        with sf.SoundFile(path) as stream:
            for t in positions:
                stream.seek(round(t*SR))
                wave = stream.read(SR*4)
                if len(wave) != SR*4:
                    continue
                z = demodulate(wave)
                # Independent longer-lag phase measurements average over data pulses.
                unit = z / np.maximum(abs(z), .015)
                d = 80
                rotation = unit[d:] * unit[:-d].conj()
                mean_hz = 1000 + np.angle(np.mean(rotation)) * SR / (2*np.pi*d)
                hertz = np.angle(rotation * np.exp(-2j*np.pi*(mean_hz-1000)*d/SR))
                errors.extend(hertz[80:-80:80] * SR / (2*np.pi*d))
                frequencies.append(mean_hz)
        errors = np.array(errors)
        return dict(windows=len(frequencies), median_hz=float(np.median(frequencies)),
                    centered_p95_hz=float(np.percentile(abs(errors), 95)),
                    absolute_p95_hz=float(np.percentile(abs(
                        np.array(frequencies)-1000), 95)))
    paired = [f for f in strict if f.clock in given]
    source_t = np.array([given[f.clock] for f in paired])
    output_t = np.array([f.t for f in paired])
    adjacent = (np.diff([f.clock for f in paired]) == 1) & (np.diff(source_t) > .9)
    sampled = np.linspace(10, len(clocks)-15, 192, dtype=int)
    in_times = np.interp(clocks[sampled], [start_clock, stop_clock],
                         [given[start_clock], given[stop_clock]])
    return dict(duration_s=duration, original_strict_in_span=original_strict,
                strict_in_span=len(strict), reference_strict_in_span=int(reference_strict),
                paired_frames=len(paired),
                decoded_grid_error=metrics(residual), consecutive_pairs=int(adjacent.sum()),
                original_spacing=metrics(np.diff(source_t)[adjacent]-1),
                corrected_spacing=metrics(np.diff(output_t)[adjacent]-1),
                original_carrier=carrier(original, in_times),
                corrected_carrier=carrier(corrected, first/SR + sampled))


def run(plan_path, output, first_seconds=None):
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    survey_path = Path(plan["sources"][1]["path"])
    source_path = Path(plan["sources"][0]["path"])
    map_path = plan_path.parent / plan["map"]["file"]
    for path, expected in [(source_path, plan["sources"][0]["sha256"]),
                           (survey_path, plan["sources"][1]["sha256"]),
                           (map_path, plan["map"]["sha256"])]:
        if digest(path) != expected:
            raise ValueError(f"Changed source evidence: {path}")
    survey = json.loads(survey_path.read_text(encoding="utf-8"))
    evidence = json.loads((plan_path.parent / plan["evidence"]["file"]).read_text())
    row = next(r for r in plan["inventory"]["channels"] if r["channel"] == survey["channel"])
    origin = row["start_seconds"]
    if row["sample_rate"] != SR or row["channel"] != 30 or origin != 0:
        raise ValueError("This experimental renderer expects the registered T121 CH30 source at tape zero")
    seed = np.load(map_path, mmap_mode="r")
    clock_zero = evidence["clock_at_output_zero_s"]
    source_first, source_last = evidence["covered"][0]
    first_clock = round(np.interp(source_first, seed[:, 0], seed[:, 1]) + clock_zero)
    stop_clock = round(np.interp(source_last, seed[:, 0], seed[:, 1]) + clock_zero)
    first = round((first_clock - clock_zero) * SR)
    if first_seconds:
        valid = {f["clock"] for f in survey["frames"] if f["strict"]}
        stop_clock = min(k for k in valid if first_clock+first_seconds <= k <= stop_clock)
    clocks = np.arange(first_clock, stop_clock, dtype=np.int64)
    stop = first + len(clocks) * SR
    frames = stop if first_seconds else int(seed[-1, 1] * SR)
    code = symbols(clocks)
    output.mkdir(parents=True)
    residual_path = output/"waveform_residual.partial.npy"
    residual = np.lib.format.open_memmap(residual_path, mode="w+", dtype="float64",
                                         shape=(frames,))
    trusted, optional_ones, fit_delays = [], [], []
    valid = {f["clock"] for f in survey["frames"] if f["strict"]}
    # A missing strict frame may be fitted when bracketed by nearby trusted clocks.
    sorted_valid = np.array(sorted(valid))
    idx = np.searchsorted(sorted_valid, clocks)
    lhs = sorted_valid[np.maximum(0, idx-1)]
    rhs = sorted_valid[idx]
    anchored = (np.maximum(clocks-lhs, rhs-clocks) <= 4) | (rhs == clocks)
    with sf.SoundFile(source_path) as src:
        phase, coherence = calibrate(src, seed, origin, first, len(clocks))
        print(f"Calibrated carrier phase {phase:.3f} rad, coherence {coherence:.3f}", flush=True)
        previous = None
        for k in range(0, len(clocks), 10):
            end = min(k+10, len(clocks))
            lo, hi = max(0, k-1), min(len(clocks), end+1)
            a, b = first + k*SR, first + end*SR
            samples = seed_samples(src, seed, first+lo*SR, first+hi*SR, origin)
            delay, _, trust, optional = fit_block(samples, code[lo:hi].ravel(),
                                                 anchored[lo:hi], phase)
            local = (k-lo)*SR
            block = delay[local:local+b-a].copy()
            # Crossfade estimates from the overlap and taper at the uncoded ends.
            fade = min(SR//4, len(block))
            u = .5 - .5*np.cos(np.linspace(0, np.pi, fade))
            block[:fade] = block[:fade]*u + (0 if previous is None else previous)*(1-u)
            if b == stop:
                block[-fade:] *= u[::-1]
            previous = delay[local+b-a:local+b-a+fade].copy()
            if len(previous) != fade:
                previous = np.zeros(fade)
            residual[a:b] = block
            fit_delays.extend(abs(block[::80]) / SR * 1000)
            trusted.append(trust)
            optional_ones.append(optional)
            if k % 600 == 0 or b == stop:
                print(f"Waveform fit {end}/{len(clocks)} decoded seconds", flush=True)
        residual.flush()
        inverse = np.lib.format.open_memmap(output/"inverse_tape_samples.npy", mode="w+",
                                            dtype="float64", shape=(frames,))
        # Convert the nominal-time residual to an inverse map in original tape samples.
        corrected = output/"CH30_waveform_corrected.wav"
        ideal_path = output/"CH30_synthesized_IRIG.wav"
        minimum_rate, maximum_rate = np.inf, 0.
        peak, attenuated = 0., 0
        previous_position = None
        with sf.SoundFile(corrected, "w", SR, 1, subtype="FLOAT") as dest, \
                sf.SoundFile(ideal_path, "w", SR, 1, subtype="FLOAT") as ideal_dest:
            for a in range(0, frames, 10*SR):
                b = min(a+10*SR, frames)
                grid = np.arange(a, b)
                # Reject carrier-cycle jumps with a half-second fade into the
                # frame-anchored seed. Include a margin across render blocks.
                l, r = max(0, a-SR), min(frames, b+SR)
                local = slice(a-l, b-l)
                values = residual[l:r]
                clean = abs(np.gradient(values)) <= .028
                delta = values[local]
                if not clean.all():
                    distance = ndimage.distance_transform_edt(clean)[local]
                    taper = .5 - .5*np.cos(np.pi*np.minimum(distance/(SR/2), 1))
                    delta = delta * taper
                    attenuated += int(np.count_nonzero(taper < 1))
                desired = (grid - delta) / SR
                lo = max(0, np.searchsorted(seed[:, 1], desired[0])-1)
                hi = min(len(seed), np.searchsorted(seed[:, 1], desired[-1])+2)
                positions = np.interp(desired, seed[lo:hi, 1], seed[lo:hi, 0])*SR
                increments = np.diff(positions, prepend=positions[0] if previous_position
                                     is None else previous_position)
                increments = increments[1:] if previous_position is None else increments
                minimum_rate = min(minimum_rate, float(increments.min()))
                maximum_rate = max(maximum_rate, float(increments.max()))
                if minimum_rate < .88 or maximum_rate > 1.12:
                    raise ValueError(f"Implausible inverse speed at {a/SR:.1f}s: "
                                     f"{minimum_rate:.4f} to {maximum_rate:.4f}")
                previous_position = positions[-1]
                inverse[a:b] = positions
                y = read_positions(src, positions)
                peak = max(peak, float(np.max(abs(y))))
                dest.write(y)
                # Audible reference consists of the nominal IRIG on the decoded span.
                ia, ib = max(a, first), min(b, stop)
                template = np.zeros(b-a)
                if ib > ia:
                    # Include a whole-second margin so pulse classification can
                    # reuse the same amplitude and control field estimator.
                    ls, rs = (ia-first)//SR, (ib-first+SR-1)//SR
                    original = seed_samples(src, seed, first+ls*SR, first+rs*SR, origin)
                    ampl = abs(demodulate(original))
                    low, high = np.percentile(ampl, [20, 88])
                    bits = code[ls:rs].ravel().copy()
                    level = ampl.reshape(-1, PULSE)[:, 24:34].mean(axis=1)
                    idx = np.arange(len(bits)) % 100
                    optional = (idx >= 50) & (idx < 79) & (idx % 10 != 9)
                    bits[optional & (level > low + .54*max(.025, high-low))] = 5
                    tick = np.arange(ia-first, ib-first)
                    gate = tick % PULSE < bits[tick//PULSE-ls*100]*CYCLE
                    template[ia-a:ib-a] = (.15 + .30*gate) * np.cos(
                        2*np.pi*(tick % CYCLE)/CYCLE + phase)
                ideal_dest.write(template)
                if a % (600*SR) == 0 or b == frames:
                    print(f"Rendered {b/SR:.1f}/{frames/SR:.1f} seconds", flush=True)
    inverse.flush()
    del inverse
    del values, delta
    del residual
    print("Re-decoding the rendered WAV", flush=True)
    checks = verify(source_path, corrected, ideal_path, survey, first, clocks)
    report = dict(tape=plan["inventory"]["tape"], channel=row["channel"],
                  sample_rate=SR, frames=frames, output_peak=peak,
                  output_duration_s=frames/SR, source_duration_s=row["frames"]/SR,
                  decoded_reference_s=len(clocks), estimated_ends_s=frames/SR-len(clocks),
                  reference_start_output_s=first/SR, reference_start_clock=int(first_clock),
                  fixed_phase_rad=phase, phase_calibration_coherence=coherence,
                  high_confidence_fraction=float(np.mean(trusted)),
                  optional_one_fraction=float(np.mean(optional_ones)),
                  waveform_refinement_abs_ms=np.percentile(fit_delays, [50, 95, 99]).tolist(),
                  waveform_fade_or_fallback_seconds=attenuated/SR,
                  inverse_samples_per_output_sample=[minimum_rate, maximum_rate],
                  inverse_map="Recorded tape sample index for each 8 kHz output sample, at tape origin",
                  source=str(source_path), source_sha256=survey["sha256"],
                  survey_sha256=plan["sources"][1]["sha256"],
                  seed_map_sha256=plan["map"]["sha256"], implementation_sha256=digest(Path(__file__)),
                  artifacts={p.name: digest(p) for p in [corrected, ideal_path, output/"inverse_tape_samples.npy"]},
                  verification=checks)
    (output/"report.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8", newline="\n")
    residual_path.unlink()
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seed_plan", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--first-seconds", type=int)
    args = parser.parse_args()
    run(args.seed_plan, args.output, args.first_seconds)
