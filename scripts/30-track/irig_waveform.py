"""Fit one original AM IRIG-B track against its independently checked frame clock."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
import time

import numpy as np
import soundfile as sf
from numba import njit
from scipy import ndimage, signal

import irig_samples
from irig_samples import SR, resample
from tape_metadata import digest, encoded, put, read

CYCLE = 8
PULSE = 80
TILE = 32
MIX = np.exp(-2j * np.pi * np.arange(CYCLE) / CYCLE)
LOWPASS = signal.butter(4, 360, fs=SR, output="sos")


def demodulate(wave, begin=0):
    indices = (begin + np.arange(CYCLE)) % CYCLE
    return signal.sosfiltfilt(LOWPASS, (wave.reshape(-1, CYCLE) * MIX[indices]).ravel()) * 2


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


@njit(cache=True, nogil=True)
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
    start = time.perf_counter()
    baseband = demodulate(samples)
    amp = abs(baseband)
    p20, p88 = np.percentile(amp, [20, 88])
    modulation = max(.025, p88 - p20)
    observed = np.clip((amp - p20) / modulation, -.6, 1.6)
    ref_start = time.perf_counter()
    # Recover the year and control fields where the survey did not save their bits.
    # These optional bits carry no clock anchors.
    symbol_level = observed.reshape(-1, PULSE)[:, 24:34].mean(axis=1)
    code = code.copy()
    optional = np.arange(len(code)) % 100
    optional = ((optional >= 50) & (optional < 79)) & (optional % 10 != 9)
    code[optional & (symbol_level > .54)] = 5
    high = (np.arange(PULSE) < code[:, None]*CYCLE).ravel()
    envelope = ndimage.gaussian_filter1d(high.astype(float), 1.6)
    carrier = np.cos(2*np.pi*np.arange(CYCLE)/CYCLE + wav_phase)
    ideal_wave = ((p20 + modulation*envelope).reshape(-1, CYCLE)*carrier).ravel()
    # Filter the synthesized waveform in the same measurement band as the capture.
    ideal = demodulate(ideal_wave)
    nominal_modulation = np.clip((abs(ideal) - p20) / modulation, 0, 1)
    ref_end = time.perf_counter()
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
    num, den = refine(baseband, ideal, np.gradient(ideal), delay, modulation)
    delay += np.clip(smooth(num, 13)/np.maximum(smooth(den, 13), .0003), -1.5, 1.5)
    trust = smooth(np.repeat(reliability, TILE), 64)
    delay = smooth(delay, 48)*trust
    return (delay, np.flatnonzero(optional & (code == 5)), float(np.mean(trust > .9)),
            [ref_start-start, ref_end-ref_start, time.perf_counter()-ref_end])


@lru_cache(maxsize=3)
def kernel(sigma):
    x = np.arange(-4*sigma, 4*sigma+1)
    k = np.exp(-.5*(x/sigma)**2)
    return k/k.sum()


def smooth(x, sigma):
    return signal.oaconvolve(np.pad(x, 4*sigma, mode="symmetric"), kernel(sigma), mode="valid")


@njit(cache=True, nogil=True)
def refine(baseband, ideal, derivative, delay, modulation):
    num, den = np.empty(len(delay)), np.empty(len(delay))
    for i, shift in enumerate(delay):
        p = i+shift
        j = min(len(delay)-2, max(0, int(p)))
        f = p-j
        carrier = 2j*np.pi/CYCLE
        rotation = np.exp(carrier*shift)
        v = ideal[j]+f*(ideal[j+1]-ideal[j])
        slope = (derivative[j]+f*(derivative[j+1]-derivative[j])+carrier*v)*rotation
        residual = baseband[i]-v*rotation
        weight = min(1., modulation/max(abs(residual), 1e-9))
        num[i] = weight*(slope.conjugate()*residual).real
        den[i] = weight*abs(slope)**2
    return num, den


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
    return resample(source.read(right-left), positions-left)


def calibrate(source, seed, origin, first, seconds, *, anchors=None):
    def marker(k):
        begin = first + k * SR
        z = demodulate(seed_samples(source, seed, begin, begin + SR, origin))
        return np.mean(z[8:24]) / max(np.mean(abs(z[8:24])), 1e-6)

    result = np.mean([marker(k) for k in np.linspace(2, seconds-4, 64, dtype=int)])
    if abs(result) < .35 and anchors is not None:
        # A sparse uniform probe can land between measured markers. Check two
        # interleaved sets of exact seed anchors before accepting a fixed phase.
        slots = anchors[(anchors >= 2) & (anchors <= seconds-4)]
        if len(slots) >= 1024:
            sample = slots[np.linspace(0, len(slots)-1, 1024, dtype=int)]
            halves = np.mean(np.array([marker(k) for k in sample]).reshape(-1, 2), axis=0)
            if min(abs(halves)) >= .35 and abs(np.angle(halves[0]*halves[1].conjugate())) < .25:
                result = halves.mean()
    if not abs(result) >= .35:
        raise ValueError(f"Uncertain fixed carrier phase: {abs(result):.3f}")
    return float(np.angle(result)), float(abs(result))


def checked_clock(times, clocks, nominal, zero, rate, start, end, *, carrier_check=None):
    """Check both absolute labels and independently counted physical intervals."""
    slots = np.rint(nominal+zero).astype(np.int64)
    valid = ((abs(nominal+zero-slots) < .05) & (slots == clocks)
             & (slots >= start) & (slots <= end))
    accepted = slots[valid]
    positions = times[valid]
    elapsed = np.diff(positions)*rate
    steps = np.diff(accepted)
    if (len(accepted) < 2 or accepted[0] != start or accepted[-1] != end
            or np.any(steps <= 0) or not np.isfinite(elapsed).all()):
        raise ValueError("Ambiguous physical frame sequence. Need separate discontinuity evidence.")
    for i in np.flatnonzero(abs(elapsed-steps) >= .45):
        if carrier_check is None or not carrier_check(positions[i], positions[i+1], accepted[i], accepted[i+1]):
            raise ValueError("Ambiguous physical frame sequence. Need separate discontinuity evidence.")
    return accepted


def seed_clocks(times, labels, seed, evidence, begin, end):
    """Check the actual frame anchors, not every nearby strict decode."""
    from irig_timing import IrigCurve

    if np.any(np.diff(times) <= 0):
        raise ValueError("Unordered IRIG survey frames")
    curve = IrigCurve(times, labels)
    if (len(curve.segments) != 1 or curve.rejected != evidence["rejected"]
            or len(times) != evidence["strict"]):
        raise ValueError("Different IRIG seed chain")
    used = curve.segments[0]["idx"]
    # synchronize inserts each retained time as an exact knot. A rejected
    # reading can still fall inside the 50 ms physical-slot tolerance.
    knots = np.searchsorted(seed[:, 0], times[used])
    zero = evidence["clock_at_output_zero_s"]
    if (np.any(knots >= len(seed)) or not np.array_equal(seed[knots, 0], times[used])
            or np.any(abs(seed[knots, 1] + zero - labels[used]) > 1e-7)):
        raise ValueError("Different IRIG seed anchors")
    valid = checked_clock(times[used], labels[used], seed[knots, 1], zero,
                          evidence["pulse_rate"], begin, end)
    if len(valid) != len(times) - evidence["rejected"]:
        raise ValueError("Seed anchors disagree with physical clock slots")
    return valid


def fit_blocks(source, seed, origin, first, clocks, valid, phase, workers):
    code = symbols(clocks)
    index = np.searchsorted(valid, clocks)
    left, right = valid[np.maximum(0, index-1)], valid[index]
    anchored = (np.maximum(clocks-left, right-clocks) <= 4) | (right == clocks)

    def fit(k):
        end = min(k+10, len(clocks))
        lo, hi = max(0, k-1), min(len(clocks), end+1)
        began = time.perf_counter()
        with sf.SoundFile(source) as src:
            samples = seed_samples(src, seed, first+lo*SR, first+hi*SR, origin)
        seeded = time.perf_counter()-began
        delay, bits, trust, costs = fit_block(samples, code[lo:hi].ravel(), anchored[lo:hi], phase)
        bits += lo*100
        bits = bits[(bits >= k*100) & (bits < end*100)]
        return delay[(k-lo)*SR:], (end-k)*SR, bits, trust, [seeded, *costs]

    previous = 0.
    fade = SR//4
    u = .5-.5*np.cos(np.linspace(0, np.pi, fade))
    with ThreadPoolExecutor(workers) as pool:
        # Bound outstanding results even if the first worker stalls.
        for base in range(0, len(clocks), workers*20):
            keys = range(base, min(len(clocks), base+workers*20), 10)
            for delay, size, bits, trust, costs in pool.map(fit, keys):
                block = delay[:size]
                block[:fade] = block[:fade]*u + previous*(1-u)
                if len(delay) == size:
                    block[-fade:] *= u[::-1]
                previous = delay[size:size+fade].copy()
                yield block, bits, trust, costs


def compile_map(path, seed, first, blocks):
    """Stream joined estimates with one second of lookahead across each seam."""
    ticks = int(seed[-1, 1]*SR)+1
    data = np.lib.format.open_memmap(path, mode="w+", dtype=irig_samples.PACKED,
                                    shape=((ticks+63)//64,))
    stats = np.zeros(4)
    optional, trusted = [], []
    start = cursor = attenuated = 0
    previous = None
    minimum, maximum, error, map_seconds = np.inf, 0., 0., 0.
    buffer = np.empty(0)
    pending = iter(blocks)
    for a in range(0, ticks, 10*SR):
        b = min(a+10*SR, ticks)
        l, r = max(0, a-SR), min(ticks, b+SR)
        while cursor < r:
            if cursor < first:
                values = np.zeros(min(r, first)-cursor)
            elif (result := next(pending, None)) is not None:
                values, bits, trust, costs = result
                optional.extend(bits.tolist())
                stats += costs
                trusted.append(trust)
            else:
                values = np.zeros(r-cursor)
            cursor += len(values)
            buffer = np.concatenate((buffer, values))
        began = time.perf_counter()
        values = buffer[l-start:r-start]
        local = slice(a-l, b-l)
        delta = values[local]
        clean = abs(np.gradient(values)) <= .028
        if not clean.all():
            distance = ndimage.distance_transform_edt(clean)[local]
            taper = .5-.5*np.cos(np.pi*np.minimum(distance/(SR/2), 1))
            delta = delta*taper
            attenuated += int(np.count_nonzero(taper < 1))
        desired = (np.arange(a, b)-delta)/SR
        lo = max(0, np.searchsorted(seed[:, 1], desired[0])-1)
        hi = np.searchsorted(seed[:, 1], desired[-1])+2
        positions = np.interp(desired, seed[lo:hi, 1], seed[lo:hi, 0])*SR
        packed = irig_samples.pack(positions)
        data[a//64:a//64+len(packed)] = packed
        restored = irig_samples.unpack(packed, 0, b-a)
        error = max(error, float(np.max(abs(restored-positions))))
        d = np.diff(restored) if previous is None else np.diff(restored, prepend=previous)
        previous = restored[-1]
        minimum, maximum = min(minimum, float(d.min())), max(maximum, float(d.max()))
        if not np.isfinite(restored).all() or minimum < .88 or maximum > 1.12 or error > .00005:
            raise ValueError(f"Invalid waveform map at {a}: {minimum}, {maximum}, {error}")
        buffer = buffer[b-SR-start:]
        start = b-SR
        map_seconds += time.perf_counter()-began
    data.flush()
    print("Worker seconds (seed, demod, synthesis, fit)", stats, "map seconds", map_seconds, flush=True)
    return dict(ticks=ticks, rows=len(data), inverse_rate=[minimum, maximum],
                max_pack_error_samples=error, fade_seconds=attenuated/SR,
                high_confidence_fraction=float(np.mean(trusted))), optional


def build(seed_path, output, workers):
    from shared_tape import load_tape_plan, verify_bindings

    _, seed_plan, seed = load_tape_plan(seed_path)
    survey = read(Path(seed_plan["sources"][1]["path"]))
    source = Path(seed_plan["sources"][0]["path"])
    verify_bindings(seed_plan["sources"])
    row = next(r for r in seed_plan["inventory"]["channels"] if r["channel"] == survey["channel"])
    if (row["sample_rate"] != SR or survey["sha256"] != seed_plan["sources"][0]["sha256"]
            or source != Path(row["path"])):
        raise ValueError("Waveform edition needs a verified native 8 kHz IRIG source")
    binding = dict(seed_plan_sha256=digest(seed_path/"plan.json"),
                   implementation_sha256=digest(Path(__file__)),
                   samples_sha256=digest(Path(irig_samples.__file__)))
    if (output/"plan.json").exists():
        _, plan, _ = load_tape_plan(output)
        if (plan.get("qualification_method") != irig_samples.METHOD
                or any(plan.get(key) != value for key, value in binding.items())
                or plan["inventory"] != seed_plan["inventory"]):
            raise ValueError("Changed waveform inputs or implementation. Use a new edition.")
        return
    evidence = read(seed_path/"evidence.json")
    zero = evidence["clock_at_output_zero_s"]
    begin, end = np.rint(np.interp(evidence["covered"][0], seed[:, 0], seed[:, 1])+zero).astype(int)
    first = round((begin-zero)*SR)
    origin = row["start_seconds"]
    frames = [f for f in survey["frames"] if f["strict"]]
    times = np.array([f["t"] for f in frames])+origin
    labels = np.array([f["clock"] for f in frames])
    valid = seed_clocks(times, labels, seed, evidence, begin, end)
    clocks = np.arange(begin, end)
    with sf.SoundFile(source) as src:
        phase, coherence = calibrate(src, seed, origin, first, len(clocks), anchors=valid-begin)
    output.mkdir(parents=True)
    path = output/"tape_map.npy"
    blocks = fit_blocks(source, seed, origin, first, clocks, valid, phase, workers)
    stats, bits = compile_map(path, seed, first, blocks)
    evidence.update(method=irig_samples.METHOD, first_tick=first, first_clock=int(begin),
                    stop_clock=int(end), phase=phase, coherence=coherence, optional_ones=bits,
                    decoded_clocks=valid[:-1].tolist(), terminal_anchor=int(end),
                    inferred_clocks=np.setdiff1d(clocks, valid).tolist(),
                    seed_map_sha256=seed_plan["map"]["sha256"])
    put(output/"evidence.json", encoded(evidence))
    put(output/"selection.json", (seed_path/"selection.json").read_bytes())
    spec = seed_plan["map"]
    plan = dict(seed_plan, **binding)
    plan.update(qualification_method=irig_samples.METHOD,
                limitations=["Estimated ends use the nearest measured minute. Unreliable fits fade to the seed."],
                evidence=dict(file="evidence.json", sha256=digest(output/"evidence.json")),
                map=dict(file=path.name, sha256=digest(path), format="linear64-int16",
                         frame_anchored=True, duration_anchored=False, edges=spec["edges"],
                         output_duration_seconds=spec["output_duration_seconds"], **stats))
    import json
    put(output/"plan.json", (json.dumps(plan, indent=2)+"\n").encode())
