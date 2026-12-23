"""Review Apollo 8 AFJ speech against measured tape speed, without selecting timing.

Run from the repository root before cleanup. The two SG reels need their original
and post-05b records. Never interpret a frequency measurement as a GET position.
"""
from collections import Counter, defaultdict
import html
from pathlib import Path
import re
import sys

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
from _bootstrap import install

install()
import companion_fit
import interval_timing
import irig_rows
import irig_dominance
from head_rows import RAMP_S, VERSION
import sg_curve
from tape_metadata import ROOT, Tape, check_timing, digest, encoded, put, read, validate_heads

AFJ = Path("N:/Projects/Apollo/Mission Data/Apollo 8/Transcripts/AFJ")
# Approximate intercept and mean slope only for rejecting unrelated conversations.
SEARCH = {"A8_T199": (129050, .974), "A8_T209": (394125, .9815)}


def index():
    counts, data, sources = Counter(), {}, {}
    for path in sorted(AFJ.glob("[0-9]*html")):
        sources[path.name] = digest(path)
        for line in path.read_bytes().decode("utf8", "replace").splitlines():
            match = re.search(r"<b>\s*(\d{2,3}):(\d\d):(\d\d)\s+([A-Za-z0-9 -]+):\s*</b>(.*?)</div>", line, re.I)
            if not match:
                continue
            h, m, s, who, said = match.groups()
            get = int(h)*3600 + int(m)*60 + int(s)
            words = re.findall(r"[a-z0-9']+", html.unescape(re.sub(r"<.*?>|\[.*?\]", " ", said)).lower())
            words = [w.replace("'", "") for w in words]
            for i in range(min(18, len(words)-4)):
                phrase = tuple(words[i:i+5])
                counts[phrase] += 1
                data[phrase] = get, i, who, path.name
    if not sources:
        raise ValueError("Missing local flight journal")
    return {p: v for p, v in data.items() if counts[p] == 1}, sources


def matches(tape, phrases, heads):
    """One vote per timestamp. Repeated speech on different loops is not independent."""
    hits = defaultdict(list)
    for path in sorted((tape.path/"channels").glob("CH*/transcript.json")):
        ch = str(int(path.parent.name[2:]))
        row = heads["channels"][ch]
        if "?" in row["rows"]:
            continue
        source = read(path)
        origin = source["identity"]["canonical_origin_s"]
        tokens = [(re.sub("[^a-z0-9]", "", w["w"].lower()), origin+w["sf"]/8000)
                  for seg in source["segments"] for w in seg["words"] if w.get("sf") is not None]
        seen = set()
        for i, (_, t) in enumerate(tokens[:-4]):
            if tokens[i+4][1]-t > 5:
                continue
            value = phrases.get(tuple(w for w, _ in tokens[i:i+5]))
            if not value:
                continue
            g, j, who, file = value
            key = g, int(t/30)
            if key in seen:
                continue
            seen.add(key)
            early = t - np.interp(t, *np.array(row["knots"]).T)
            hits[g].append((j, early, ch, file))
    result = []
    for g, group in hits.items():
        j = min(x[0] for x in group)
        t = float(np.median([x[1] for x in group if x[0] == j]))
        result.append([t, g, j, len(group)])
    return np.array(sorted(result))


def tones(path):
    """Read 30 s, estimate rates of the moving hum separately from the fixed transfer hum."""
    base = np.array([60, 120, 180])
    out = []
    with sf.SoundFile(path) as f:
        assert f.samplerate == 8000 and f.channels == 1
        for start in range(0, len(f)-239999, 240000):
            a = f.read(240000).reshape(3, 10000, 8).mean(axis=2)
            spec = abs(np.fft.rfft(a*np.hanning(10000), n=40000)).mean(axis=0)
            row = [start/8000+15]
            for hz in base:
                lo, hi = round(hz*.95*40), round(hz*.992*40)
                m = np.argmax(spec[lo:hi])+lo
                v = np.log(spec[m-1:m+2]+1e-12)
                peak = m + .5*(v[0]-v[2])/(v[0]-2*v[1]+v[2]+1e-16)
                row.extend([peak/(40*hz),20*np.log10((spec[m]+1e-12)/(np.median(spec[lo:hi])+1e-12))])
            out.append(row)
    return np.array(out)

def harmonic(a,b):
    # Exclude 60 Hz transfer components. Check 60 & 120 Hz agree across two raw channels.
    ok = np.ones(len(a), bool)
    for x in (a,b):
        ok &= (x[:,2]>=12)&(x[:,4]>=12)&(abs(x[:,1]-x[:,3])<.0006)
    ok &= abs(a[:,3]-b[:,3])<.0004
    return a[ok,0], (a[ok,3]+b[ok,3])/2

def reviewed_rows(tape):
    """Keep unmeasured channels flagged and unshifted. They cannot lend timing."""
    folder, = (tape.processing/"irig_rows"/tape.name).glob("*/*/decisions.json")
    data = read(folder.parent.parent/"identity.json")
    evidence = read(folder)
    channels = []
    for ch in data["channels"]:
        receipt = tape.receipts("defluttered_shared")/f"CH{int(ch):02}/review.json"
        row = read(receipt)
        channels.append(dict(channel=int(ch), origin_s=row["start_seconds"], duration_s=row["duration_seconds"],
                             review_path=str(receipt), review_sha256=digest(receipt)))
    edition = irig_rows.key(evidence)
    if (evidence["holds"] or data["clock"] is not None
            or edition[:20] != folder.parent.name or irig_rows.key(data) != evidence["inputs"]
            or evidence["algorithm"] != digest(Path(irig_rows.__file__))
            or evidence["dominance"] != digest(Path(irig_dominance.__file__))
            or data != irig_rows.inventory(tape, channels, relative=True)):
        raise ValueError("Recheck row decisions and transcript edition")
    unknown = {int(ch) for ch, s in evidence["channels"].items() if "?" in s["rows"]}
    if unknown != ({2, 3, 4, 28} if tape.name == "A8_T199" else {2, 3}):
        raise ValueError("Reassess changed row coverage")
    rows = {}
    for ch, s in evidence["channels"].items():
        knots = s["knots"]
        flags = evidence["warnings"].get(ch, [])
        if int(ch) in unknown:
            if knots or not flags or set(s["rows"]) != {"?"}:
                raise ValueError("Unexpected partial rows")
            knots = [[0., 0.], [data["duration"], 0.]]
        rows[ch] = dict(rows=s["rows"], knots=knots, flags=flags,
                        basis=[p["basis"] for p in evidence["intervals"][ch]],
                        late_stagger_s=float(np.median([v for _, v in knots if v])) if "L" in s["rows"] else None)
    gap = evidence["gap_s"]
    heads = dict(version=VERSION, tape=tape.name, anchors=edition, inputs=evidence["inputs"],
                 method="reviewed-afj-speech-v1", policy=evidence["policy"], stagger_groups_s=[0., gap],
                 late_row_gap_s=gap, interval_s=next(iter(evidence["intervals"].values()))[0]["stop"],
                 ramp_s=RAMP_S, timecode_channel=None, real_time_row="earlier measured row", channels=rows)
    return data, channels, heads


def observations(tape, hits, duration, rt, rr):
    k, r = SEARCH[tape.name]
    t, g, j, _ = hits.T
    accepted = (j <= 7) & (abs(g-k-r*t) < 120)
    t, g, j = t[accepted], g[accepted], j[accepted]
    # Seconds from call stamp to first matching word. See IRIG controls in timing_review.md.
    obs = g + .30 + .32*j
    ev = sg_curve.TapeEvidence(tape.name, duration, t, obs, .65+.07*j, [None]*len(t),
                               ["afj"]*len(t), ["text"]*len(t), rate_t=rt, rate_r=rr,
                               rate_sigma=np.full_like(rr, .0006))
    lam, sol, validation, _ = sg_curve.choose_lambda(ev, {})
    score = validation["heldout"]["all"]
    if (validation["remaining_rate_problems"] or validation["rate_review"] or score["blocks"] < 20
            or score["median_abs_s"] > 1 or score["p95_abs_s"] > 5):
        raise ValueError(f"Review SG validation {score}")
    curve = sol.curves[tape.name]
    error = curve.get(t)-obs
    holdout, _ = sg_curve.heldout(ev, lam, {})
    ok = (abs(error) < 2) & (sol.weights[tape.name] > 0)
    speed = rt[abs(rr-curve.rate(rt)) < .0015]
    groups, checks = [], []
    # SG support radius applies around actual calls only. No gap between
    # observations (speech or verified transport rates) can exceed MAX_GAP.
    for calls in np.split(t[ok], np.flatnonzero(np.diff(t[ok]) > 2*sg_curve.FIT["support_radius_s"])+1):
        if len(calls) < 3:
            continue
        all_t = np.unique(np.r_[calls, speed[(speed > calls[0]) & (speed < calls[-1])]])
        for part in np.split(all_t, np.flatnonzero(np.diff(all_t) > companion_fit.MAX_GAP)+1):
            subset = (t >= part[0]) & (t <= part[-1]) & ok
            if sum(subset) < 3:
                continue
            start, end = t[subset][[0, -1]]
            residual = abs(holdout[subset])
            median = float(np.median(residual))
            if not np.isfinite(median) or median > 2:
                continue
            x = np.linspace(start, end, int((end-start)/5)+2)
            groups.append(np.column_stack((x, curve.get(x))).tolist())
            checks.append(dict(calls=int(sum(subset)), heldout_median_s=median,
                               rates=int(sum((speed > start) & (speed < end)))))
    details = dict(smoothing=lam, validation=validation, checks=checks,
                   events=np.column_stack((t, g, j, obs, error, holdout)).tolist(),
                   rates=np.column_stack((rt, rr)).tolist())
    return groups, details


def prepare(name, phrases, sources):
    tape = Tape(ROOT, name)
    data, channels, heads = reviewed_rows(tape)
    duration = data["duration"]
    hits = matches(tape, phrases, heads)
    samples, raw = [], {}
    for ch in (29, 30):
        source = read(tape.receipts("defluttered_shared")/f"CH{ch}/review.json")["source"]
        path = Path(source["path"])
        if source["start_seconds"] != 0 or source["sample_rate"] != 8000 or path.stat().st_size != source["bytes"]:
            raise ValueError("Recheck canonical tone positions")
        raw[path.name] = digest(path)
        samples.append(tones(path))
    # 30-second rate observations only. A sub-frame displacement is immaterial
    # for the center of a window, but reject any substantial 05b displacement.
    timing = tape.path/"flutter/tape_map.npy"
    if digest(timing) != read(tape.path/"flutter/plan.json")["map"]["sha256"]:
        raise ValueError("Changed 05b clock")
    a = np.load(timing, mmap_mode="r")
    if np.max(abs(a[:, 1]-a[:, 0])) > .1:
        raise ValueError("Review tone window alignment")
    rt, rr = harmonic(*samples)
    groups, fit = observations(tape, hits, duration, rt, rr)
    unsupported = list(interval_timing.gaps([(g[0][0], g[-1][0]) for g in groups], duration))
    solution = dict(groups=groups, unsupported=unsupported, fit=fit)
    root = tape.processing/"interval_candidates"/tape.name
    head_path = root/"afj_rows"/irig_rows.key(heads)[:20]/"head_rows.json"
    put(head_path, encoded(heads))
    sg = dict(source="Apollo 8 Flight Journal, five-word speech matches and recorded hum rates",
              journal=sources, originals=raw, observations_sha256=irig_rows.key(fit),
              solver=digest(Path(__file__)), curve=digest(Path(sg_curve.__file__)),
              map=digest(Path(companion_fit.__file__)), range_zero=digest(tape.base/"shared/range-zero.json"),
              validation=fit["validation"]["heldout"]["all"], precision="approximate seconds")
    binding = dict(inputs=data, rows=digest(head_path), native=None, sg=sg, companions=[],
                   groups_sha256=irig_rows.key(groups))
    candidate = root/irig_rows.key(binding)[:20]
    put(candidate/"review.json", encoded(dict(solution, binding=binding)))
    if not (candidate/"plan.json").exists():
        companion_fit.solution(tape, solution, binding, head_path, channels, candidate=candidate)
    check_timing(candidate, name)
    plan = read(candidate/"plan.json")
    validate_heads(plan, heads)
    if plan["evidence"] != binding or digest(candidate/"head_rows.json") != binding["rows"]:
        raise ValueError("Changed candidate")
    print(name, candidate.name, len(groups), "spans", sum(b-a for a, b in unsupported), "unsupported seconds",
          sg["validation"], flush=True)


if __name__ == "__main__":
    phrases, sources = index()
    for name in SEARCH:
        prepare(name, phrases, sources)
