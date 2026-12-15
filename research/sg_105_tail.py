"""Isolated Apollo 15 tail timing experiment. Read final WAVs, never render audio."""

import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.signal import oaconvolve
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/airt15"))
from sg_replay import CACHE, FINAL, RANGES, features

META = Path("F:/30-track-processing-metadata/Apollo_15/tapes")
OUT = ROOT / ".local/airt15/sg-105-tail"
NAME = "255-PAOa-649-AAA"
HOLD = [(11075, 11096), (12716, 12754), (14673, 14704), (15013, 15026)]


def rows(path, sep="\t"):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=sep))


def save(name, data):
    with (OUT / name).open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(data[0]), delimiter="\t", lineterminator="\n")
        w.writeheader()
        for row in data:
            w.writerow({k: round(float(v), 6) if isinstance(v, (float, np.floating)) else v
                        for k, v in row.items()})


class Tape:
    def __init__(self, number, tracks):
        self.name = f"T510{number}"
        folder = META / ("A15_" + self.name) / "timing"
        plan_bytes = (folder / "plan.json").read_bytes()
        plan = json.loads(plan_bytes)
        for file in ("timing_map.npz", "curve.json"):
            assert hashlib.sha256((folder / file).read_bytes()).hexdigest() == plan["artifacts"][file]
        with np.load(folder / "timing_map.npz") as data:
            self.x = data["input_seconds"]
            self.y = data["output_seconds"]
        self.last = json.loads((folder / "curve.json").read_bytes())["curve"]["last_anchor_s"]
        segment, = plan["get_placement"]["segments"]
        self.zero = segment["get_equals_output_plus_s"]
        self.files = {}
        self.starts = {}
        self.ends = {}
        for track in tracks:
            path, = [FINAL / r["final_wav"] for r in rows(FINAL/"tape_channel_key.tsv")
                     if r["tape"] == plan["tape"] and r["mapped_track"] == f"CH{track:02d}"]
            receipt = json.loads((path.parent/"source_retime.json").read_bytes())["shared_plan"]
            assert receipt["sha256"] == hashlib.sha256(plan_bytes).hexdigest()
            web_track = track + 30 if number == 106 else track
            line, = [s.split("|") for s in RANGES.read_text().splitlines()
                     if s.startswith(self.name+"|") and s.split("|")[4] == str(web_track)]
            start, end, offset = map(float, line[5:])
            # Final files already include 07b. Invert the common map on the earlier row.
            assert abs(start - offset - self.zero - receipt["output_start_seconds"]) < .000002
            self.starts[track] = start - offset
            # Reproduce selection against the original, uncorrected delivery
            # even when the live ranges already contain the new transition.
            self.ends[track] = (892260 if track == 14 else 892200) if number == 105 else end
            self.files[track] = path

    def read(self, track, first, duration):
        audio, rate = sf.read(self.files[track], start=8000*first, frames=8000*duration,
                              dtype="float32")
        assert rate == 8000 and audio.ndim == 1
        return features(audio)

    def canonical(self, get):
        assert self.zero <= get <= self.zero + self.y[-1]
        return np.interp(get - self.zero, self.y, self.x)


def match(query, ref):
    """Normalized spectral-change correlation and best score beyond one second."""
    n = query.shape[1]
    z = oaconvolve(ref, query[:, ::-1], axes=1, mode="valid").sum(axis=0)
    energy = np.r_[0, np.cumsum((ref**2).sum(axis=0), dtype=float)]
    z /= np.maximum(1e-7, np.sqrt(np.maximum(energy[n:]-energy[:-n], 0)*np.sum(query**2)))
    j = z.argmax()
    score = z[j]
    z[max(j-40, 0):j+41] = -1
    return (j + n/2)/40, float(score), float(z.max())


def nara(a, b):
    web = json.loads((ROOT/"MISSION_DATA/15/catalog/sg_web/manifest.json").read_bytes())
    seg, = [s for s in web["segments"] if "649-AAA.mp3" in s["file"]]
    assert seg["timing"] == "irig"
    zero = seg["start"] - seg["offset"]
    pcm = np.memmap(CACHE/(NAME+".s16"), mode="r", dtype="<i2")
    scan = CACHE/"pause-scan/original-105"
    if not scan.is_dir():
        scan = CACHE/"pause-scan"
    runs = rows(scan/"runs.csv", ",")
    windows = rows(scan/(NAME+".tsv"))
    # Remeasure one strong two-second window from each saved run against
    # individual WAVs, including both sides of the published overlap.
    samples = set()
    for r in runs:
        lo, hi = float(r["first_center"]), float(r["last_center"])
        if r["source"] != NAME or not 9090 <= lo <= 16072:
            continue
        group = [w for w in windows if w["channel"] == r["channel"]
                 and lo <= float(w["file_s"]) <= hi]
        samples.add(float(max(group, key=lambda w: float(w["score"]))["file_s"]))
    samples.update([9098, 9242, 12719.5, 12721, 15015.5, 15022, 16066])
    result = []
    for tape, ch, first, length in [(a, 15, 53500, 8100), (a, 14, 53500, 8100),
                                    (b, 15, 0, 2000)]:
        ref = tape.read(ch, first, length)
        base = tape.starts[ch] + first
        for sec in sorted(samples):
            truth = sec + zero
            if not tape.starts[ch] <= truth < tape.ends[ch]:
                continue
            q = features(pcm[round(8000*(sec-1)):round(8000*(sec+1))].astype("f")/32768)
            i = max(0, int(truth-base)-180)
            j, score, other = match(q, ref[:, i*40:(int(truth-base)+181)*40])
            measured = base + i + j
            role = "test"
            if score < .50 or score-other < .07 or measured >= tape.ends[ch]:
                role = "weak_or_outside"
            elif tape is b:
                role = "next_tape"
            elif (ch == 15 and tape.canonical(measured) > a.last + 180
                  and not any(lo <= sec <= hi for lo, hi in HOLD)):
                role = "fit"
            result.append(dict(tape=tape.name, channel=ch, file_s=sec, reference_get=truth,
                               measured_get=measured, canonical_s=tape.canonical(measured),
                               peak=score, runner_up=other, role=role, late_s=measured-truth))
    return result


def overlap(a, b):
    results = []
    for ch in (19, 18, 20, 21, 22, 15):
        ref = a.read(ch, 59400, 1400)
        source = b.read(ch, 0, 900)
        for start in range(10, 851, 5):
            t, score, other = match(source[:, start*40:(start+2)*40],
                                    ref[:, start*40:(start+420)*40])
            truth = b.starts[ch] + start + 1
            measured = a.starts[ch] + 59400 + start + t
            role = "fit" if ch == 19 else "test"
            if score < .52 or score-other < .09 or measured >= a.ends[ch]:
                role = "weak_or_outside"
            results.append(dict(channel=ch, t107_file_s=start+1, reference_get=truth,
                                measured_get=measured, canonical_s=a.canonical(measured),
                                peak=score, runner_up=other, role=role, late_s=measured-truth))
    return results


def check_fd(a, hr2):
    """Independent recording of the FD loop. HR2 itself shares SG clock evidence."""
    result = []
    for get in range(885780, 892000, 900):
        left = round(get - a.starts[7]) - 30
        right = round(get - hr2.starts[20])
        ref = a.read(7, left, 1120)
        source = hr2.read(20, right, 902)
        for i in range(0, 900, 4):
            truth = hr2.starts[20] + right + i + 1
            if truth > 892040:
                break
            t, score, other = match(source[:, i*40:(i+2)*40], ref[:, i*40:(i+216)*40])
            measured = a.starts[7] + left + i + t
            role = "test" if score >= .55 and score-other >= .09 and measured < a.ends[7] else "weak_or_outside"
            result.append(dict(channel=7, reference_get=truth, measured_get=measured,
                               canonical_s=a.canonical(measured), peak=score,
                               runner_up=other, role=role, late_s=measured-truth))
    return result


def trial(a, direct, cross, fd):
    # Median per 30-second bin so long utterances don't dominate. No extrapolation.
    # Avoid forcing a half-second journal residual to zero over one second.
    # Leave 150 s of the existing extrapolation alone, including its rate.
    knots = [dict(canonical_s=a.last + dt, late_s=0., source="frozen") for dt in (0, 150)]
    for records, name in [(direct, "649 CH15"), (cross, "107 CH19")]:
        selected = [r for r in records if r["role"] == "fit" and r["canonical_s"] > a.last]
        for k in sorted(set(int(r["reference_get"]//30) for r in selected)):
            group = [r for r in selected if int(r["reference_get"]//30) == k]
            knots.append(dict(canonical_s=np.median([r["canonical_s"] for r in group]),
                              late_s=np.median([r["late_s"] for r in group]), source=name))
    knots.sort(key=lambda r: r["canonical_s"])
    x = np.array([r["canonical_s"] for r in knots])
    delta = PchipInterpolator(x, [r["late_s"] for r in knots], extrapolate=False)
    valid = (a.x >= x[0]) & (a.x <= x[-1])
    rate = np.diff(a.y[valid]-delta(a.x[valid]))/np.diff(a.x[valid])
    print("Trial rate", rate.min(), rate.max(), "max knot gap", np.diff(x).max())
    if not (rate.min() > .8 and rate.max() < 1.05):
        raise ValueError("Implausible local rate in diagnostic map")
    save("knots.tsv", knots)
    for records, name in [(direct, "649"), (cross, "overlap"), (fd, "fd")]:
        for r in records:
            r["trial_late_s"] = ""
            if r["role"] in ("fit", "test") and x[0] <= r["canonical_s"] <= x[-1]:
                r["trial_late_s"] = r["late_s"] - float(delta(r["canonical_s"]))
        save(name+".tsv", records)
        for ch in sorted(set(r["channel"] for r in records)):
            test = [r for r in records if r["channel"] == ch and r["role"] == "test"
                    and r["trial_late_s"] != ""]
            if test:
                print(name, ch, len(test), "before / after median, p95, max abs",
                      *[np.round(np.percentile(np.abs([r[k] for r in test]), [50,95,100]),3)
                        for k in ("late_s", "trial_late_s")])


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    tracks = [15, 18, 19, 20, 21, 22]
    first = Tape(105, tracks + [14, 7])
    second = Tape(107, tracks)
    trial(first, nara(first, second), overlap(first, second), check_fd(first, Tape(106, [20])))
