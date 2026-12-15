"""Apply the measured T510105 tail correction once to the stage-08 delivery."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
import json
from pathlib import Path
import wave

import numpy as np
from scipy.interpolate import PchipInterpolator
from numba import njit

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / "MISSION_DATA/15/catalog/T510105_tail.tsv"
PLAN = "5a60d5126fa3087eae12a92e93b03355cd7092fa1d8b87fd39b053eef5e0d0f7"
ZERO = 831753.5676068842
RATE = 8000
TAPE = "A15_T510105"
FINAL = Path("D:/Apollo_15_30-Track/final")


def delivery(path):
    """Resolve the corrected file for export. Never silently restore stale audio."""
    if path.parents[1].name != TAPE:
        return path
    corrected = path.parents[3]/"corrected"/path.relative_to(path.parents[2])
    record = json.loads(corrected.with_suffix(".json").read_bytes())
    if (record["plan"] != PLAN or record["table"] != sha256(TABLE.read_bytes()).hexdigest()
            or record["source_mtime_ns"] != path.stat().st_mtime_ns
            or corrected.stat().st_size != record["frames"]*2 + 44):
        raise ValueError(f"Rebuild corrected delivery for {path}")
    return corrected


class Clock:
    def __init__(self):
        x, old, late = np.loadtxt(TABLE, skiprows=1, usecols=(0, 1, 2), delimiter="\t").T
        # The archived map is linear after the last anchor. Compose the
        # residual with that map in output time, retaining each 07b origin.
        if np.ptp(np.diff(old) / np.diff(x)) > 1e-7:
            raise ValueError("Expected constant extrapolated rate")
        self.first = old[1]
        # Ease back to the original rate at programme end. Beyond the join
        # translate by an integral sample count and copy the entire noise tail.
        slope = PchipInterpolator(old, late).derivative()(old[-1])
        self.cut = round((late[-1] + slope) * RATE)
        self.last = old[-1] + 2
        self.delay = PchipInterpolator(np.r_[old, self.last, self.last + 1],
                                      np.r_[late, self.cut / RATE, self.cut / RATE])
        # Inverse sampled every 10 ms of old time, shared by all 30 tracks.
        self.old = np.linspace(self.first, self.last, int((self.last-self.first)*100)+2)
        self.new = self.convert(self.old)
        rate = np.diff(self.new) / np.diff(self.old)
        if rate.min() < .93 or rate.max() > 1.000001:
            raise ValueError("Unsafe resampling ratio")

    def convert(self, seconds):
        return seconds - self.delay(np.clip(seconds, self.first, self.last))


def kernels():
    t = np.arange(-47, 49) - np.arange(2049)[:, None] / 2048
    taps = .90 * np.sinc(.90*t) * np.kaiser(96, 9)
    return (taps / taps.sum(axis=1, keepdims=True)).astype(np.float32)


@njit(nogil=True, fastmath=True)
def interpolate(samples, positions, bank):
    out = np.empty(len(positions), dtype=np.int16)
    for i, pos in enumerate(positions):
        center = int(pos)
        phase = round((pos - center)*2048)
        v = np.float32(0)
        for j in range(96):
            v += samples[center-47+j] * bank[phase, j]
        # Bring the anti-alias filter in and out over the first/last 20 ms.
        mix = min(i, len(positions)-1-i, 160) / 160.
        out[i] = max(-32768, min(32767, round(v*mix + samples[round(pos)]*(1-mix))))
    return out


def headroom(tail):
    """Maintain the stage-08 ceiling through interpolation, with 50 ms joins."""
    ceiling = int(32768 * 10**(-1/20))
    peak = max(int(tail.max()), -int(tail.min()))
    if peak <= ceiling:
        return 1.
    gain = ceiling / peak
    fade = 1 - (1-gain) * np.sin(np.linspace(0, np.pi/2, RATE//20))**2
    tail[:len(fade)] = np.rint(tail[:len(fade)] * fade)
    tail[-len(fade):] = np.rint(tail[-len(fade):] * fade[::-1])
    middle = tail[len(fade):-len(fade)]
    for i in range(0, len(middle), 1000000):
        part = middle[i:i+1000000]
        part[:] = np.rint(part * gain)
    if max(int(tail.max()), -int(tail.min())) > ceiling:
        raise ValueError("Check gain transition")
    return gain


def render(path, target, clock, bank):
    record = json.loads((path.parent/"source_retime.json").read_bytes())
    plan = record["shared_plan"]
    if record["status"] != "complete" or plan["sha256"] != PLAN:
        raise ValueError(f"Unexpected delivery for {path}")
    origin = plan["output_start_seconds"]
    first = int(np.ceil((clock.first-origin)*RATE))
    last = int(np.ceil((clock.last-origin)*RATE))
    with wave.open(str(path)) as reader:
        if (reader.getframerate(), reader.getnchannels(), reader.getsampwidth()) != (RATE, 1, 2):
            raise ValueError(path)
        n = reader.getnframes()
        if abs(n-record["output_duration_seconds"]*RATE) > 1 or last >= n:
            raise ValueError(f"Unexpected delivery length {path}")
        pcm = reader.readframes(n)
        if len(pcm) != 2*n:
            raise EOFError(path)
    original = np.frombuffer(pcm, dtype="<i2")
    positions = np.arange(first, last-clock.cut, dtype=float)
    positions /= RATE
    positions += origin
    source = np.interp(positions, clock.new, clock.old)
    del positions
    source -= origin
    source *= RATE
    tail = interpolate(original, source, bank)
    del source
    gain = headroom(tail)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".part.wav")
    digest = sha256()
    with wave.open(str(temp), "wb") as writer:
        writer.setparams((1, 2, RATE, n-clock.cut, "NONE", "not compressed"))
        for data in (original[:first], tail, original[last:]):
            writer.writeframesraw(data)
            digest.update(data)
    temp.replace(target)
    receipt = dict(plan=PLAN, table=sha256(TABLE.read_bytes()).hexdigest(),
                   source_pcm=sha256(pcm).hexdigest(), pcm=digest.hexdigest(),
                   origin=origin, frames=n-clock.cut, first=first, resume=last-clock.cut,
                   source_mtime_ns=path.stat().st_mtime_ns)
    if gain < 1:
        receipt["tail_gain"] = gain
    target.with_suffix(".json").write_text(json.dumps(receipt, indent=2)+"\n", newline="\n")
    print(target.name, n, "->", n-clock.cut, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", type=Path, default=FINAL)
    parser.add_argument("--dest", type=Path, default=FINAL.parent/"corrected")
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    if args.final.resolve() == args.dest.resolve():
        parser.error("Use a separate delivery tree")
    clock, bank = Clock(), kernels()
    with (args.final/"tape_channel_key.tsv").open(encoding="utf-8-sig") as f:
        files = [Path(r["final_wav"]) for r in csv.DictReader(f, delimiter="\t")
                 if r["tape"] == TAPE]
    files.sort(key=lambda p: (p.parent.name not in ("CH18", "CH19", "CH14", "CH15"), p))
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(lambda p: render(args.final/p, args.dest/p, clock, bank), files))


if __name__ == "__main__":
    main()
