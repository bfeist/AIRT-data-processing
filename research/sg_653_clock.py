"""Read weak IRIG-B on Apollo 15 reel 653. Research only, no delivery changes."""

import csv
import hashlib
import itertools
import json
import subprocess
from pathlib import Path

import numpy as np
from scipy import fft, signal
from sg_105_tail import CACHE, ROOT, features, match

OUT = CACHE.parent / "sg-653"
ARCHIVE = Path("N:/Projects/Apollo/Mission Data/Apollo 15/Audio/NARA/255-PAOa-653-AAA")
MEDIA = Path("N:/Projects/Apollo/media.apolloinrealtime.org/A15")
INDEX = ROOT.parent / "AiRT2/public/15/indexes/sgAudio.json"
SOURCES = {f"tr{i}": ARCHIVE / f"255-paoa-653-aaa-tr{i}.mp3" for i in range(1, 5)}
SOURCES.update(
    {str(i): MEDIA / f"SG_audio/A15_SG_{i}-AAA.mp3" for i in (652, 597, 654)}
)
SOURCES["CH15"] = MEDIA / "MOCR_audio/T510109/A15_T510109_CH15.mp3"


def prepare():
    OUT.mkdir(parents=True, exist_ok=True)
    for key, source in SOURCES.items():
        pcm = OUT / f"{key}.s16"
        receipt = OUT / f"{key}.json"
        with source.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if receipt.exists() and pcm.exists():
            old = json.loads(receipt.read_bytes())
            if old["sha256"] == digest and old["bytes"] == pcm.stat().st_size:
                continue
        print("Decoding", source.name, flush=True)
        tmp = pcm.with_suffix(".part")
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-i",
                str(source),
                "-ar",
                "8000",
                "-ac",
                "1",
                "-f",
                "s16le",
                "-y",
                str(tmp),
            ],
            check=True,
        )
        tmp.replace(pcm)
        record = {"file": source.name, "sha256": digest, "bytes": pcm.stat().st_size}
        receipt.write_text(json.dumps(record) + "\n", encoding="utf8", newline="\n")


def raw(name):
    return np.memmap(OUT / f"{name}.s16", mode="r", dtype="<i2")


def save(name, rows):
    with (OUT / name).open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


MIX = np.exp(-2j * np.pi * np.arange(160) / 8)


def pilot(x):
    """Continuous phase in carrier cycles relative to 1000 Hz, sampled every 20 ms."""
    z = np.concatenate(
        [
            np.einsum("ij,j->i", x[i : i + 4800000].reshape(-1, 160), MIX)
            for i in range(0, len(x), 4800000)
        ]
    )
    # Centre the measured line near 1003 Hz before low-pass filtering.
    turns = np.arange(len(z)) * 3 / 50
    z *= np.exp(-2j * np.pi * turns)
    low = signal.butter(4, 6, fs=50, output="sos")
    return np.unwrap(np.angle(signal.sosfiltfilt(low, z))) / (2 * np.pi) + turns


def envelope(x, phase, grid, start, stop):
    """Demodulate and sample once per carrier cycle on a common ms grid."""
    left = max(0, int(np.searchsorted(grid, start)) - 3)
    right = min(len(phase), left + (stop - start + 3) * 50)
    amp = np.einsum("ij,j->i", x[left * 160 : right * 160].reshape(-1, 8), MIX[:8]) / 4
    ms = left * 20 + np.arange(len(amp))
    phi = np.interp(ms, np.arange(left, right) * 20 + 9.5, phase[left:right])
    v = np.clip(np.real(amp * np.exp(-2j * np.pi * phi)), -20, 65)
    grid = np.arange(start * 1000, stop * 1000)
    if ms[0] + phi[0] > grid[0] or ms[-1] + phi[-1] < grid[-1]:
        raise ValueError("Incomplete envelope")
    return np.interp(grid, ms + phi, v).reshape(-1, 1000)


MARKERS = [0, *range(9, 100, 10)]
UNUSED = [i for i in range(42, 79) if i not in MARKERS]
DAY = [30, 31, 32, 33, 35, 36, 37, 38, 40, 41]
BCD = [1, 2, 3, 4, 6, 7, 8, 10, 11, 12, 13, 15, 16, 17, 20, 21, 22, 23, 25, 26]
SBS = [*range(80, 89), *range(90, 98)]


def templates():
    """Two disjoint sets of symbols. Both search every possible UTC second."""

    def bits(v, n):
        return (v[:, None] >> np.arange(n)) & 1

    def bcd(v, n):
        return np.column_stack([bits(v % 10, 4), bits(v // 10, n)])

    sod = np.arange(86400)
    clock = np.column_stack(
        [bcd(sod % 60, 3), bcd(sod // 60 % 60, 3), bcd(sod // 3600, 2)]
    )
    return [fft.rfft((2 * p.T - 1).astype("f")) for p in (clock, bits(sod, 17))]


def decode(a, start, banks):
    # Locate the leading pulse and then the unique adjacent pair of markers.
    avg = a.mean(0)
    p = (int(avg.reshape(100, 10).mean(0).argmax()) - 1) % 10
    tail = avg[(p + np.arange(1000)) % 1000].reshape(100, 10)[:, 5:8].mean(1)
    offset = p + 10 * int((tail + np.roll(tail, 1)).argmax())
    rows = a.ravel()[offset : offset + (len(a) - 1) * 1000].reshape(-1, 100, 10)
    late = rows[:, :, 5:8].mean((0, 2))
    marker_gap = late[MARKERS].min() - np.delete(late, MARKERS).max()
    v = rows[:, :, 2:5].mean(2)
    threshold = (v[:, UNUSED].mean() + v[:, MARKERS].mean()) / 2
    day = int((v[:, DAY].mean(0) > threshold) @ [1, 2, 4, 8, 10, 20, 40, 80, 100, 200])

    def fit(idx, bank):
        obs = fft.rfft((v[:, idx] - threshold).T.astype("f"), n=86400)
        scores = fft.irfft((bank * obs.conj()).sum(0))
        k = int(scores.argmax())
        return k, round(float(scores[k] - np.partition(scores, -2)[-2]))

    bcd, bm = fit(BCD, banks[0])
    sbs, sm = fit(SBS, banks[1])
    return {
        "grid_s": start,
        "frames": len(rows),
        "pr_ms": offset,
        "day": day,
        "bcd_s": bcd,
        "sbs_s": sbs,
        "bcd_margin": bm,
        "sbs_margin": sm,
        "marker_gap": round(float(marker_gap), 3),
    }


def clock():
    x = raw("tr4")
    x = x[: len(x) // 8000 * 8000]
    phase = pilot(x)
    samples = np.arange(len(phase)) * 0.02 + 0.0095
    grid = samples + phase / 1000
    if np.any(np.diff(grid) <= 0):
        raise ValueError("Non-monotonic pilot")
    banks = templates()
    edges = np.linspace(1, int(grid[-1]) - 1, 129, dtype=int)
    blocks = []
    for a, b in itertools.pairwise(edges):
        env = envelope(x, phase, grid, a, b + 1)
        row = decode(env, a, banks)
        if not blocks:
            # Negative control on actual audio. Shift just the binary field.
            k = row["pr_ms"]
            test = env.copy()
            view = test.ravel()[k : k + row["frames"] * 1000].reshape(-1, 100, 10)
            view[:, SBS] = np.roll(view[:, SBS], -7, axis=0)
            control = decode(test, a, banks)
            if control["bcd_s"] != row["bcd_s"] or control["sbs_s"] != row["sbs_s"] + 7:
                raise ValueError("Failed independent clock-field control")
        row["file_s"] = round(
            float(np.interp(a + row["pr_ms"] / 1000, grid, samples)), 6
        )
        blocks.append(row)
    save("blocks.tsv", blocks)
    if any(
        r["marker_gap"] <= 0
        or r["bcd_s"] != r["sbs_s"]
        or min(r["bcd_margin"], r["sbs_margin"]) <= 0
        for r in blocks
    ):
        raise ValueError("Ambiguous block. Inspect blocks.tsv")
    origins = np.array(
        [
            (r["day"] - 207) * 86400
            + r["bcd_s"]
            - 48840
            - r["grid_s"]
            - r["pr_ms"] / 1000
            for r in blocks
        ]
    )
    if np.ptp(origins) > 0.002:
        raise ValueError("Clock discontinuity")
    print(
        "Blocks", len(blocks), "GET minus carrier seconds", origins.min(), origins.max()
    )
    anchors = [r["grid_s"] + r["pr_ms"] / 1000 for r in blocks]
    get = grid + np.interp(grid, anchors, origins)
    ok = (grid >= anchors[0]) & (grid <= anchors[-1] + blocks[-1]["frames"] - 1)
    return samples[ok], get[ok]


def spectrum(x, start, end):
    return features(x[round(start * 8000) : round(end * 8000)].astype("f") / 32768)


def compare(t, g, track, ref, seg, step, first, last):
    """Four-second queries against staged audio, with no time residual gate."""
    source = raw(track)
    target = raw(ref)
    origin = seg["start"] - seg["offset"]
    for a in range(first, last, 600):
        b = min(a + 600, last)
        q = spectrum(source, a, b)
        lo = max(0, int(np.interp(a, t, g) - origin) - 42)
        hi = min(len(target) // 8000, int(np.interp(b, t, g) - origin) + 42)
        y = spectrum(target, lo, hi)
        for i in range(0, b - a - 4, step):
            center = a + i + 2
            pred = np.interp(center, t, g)
            if not seg["start"] + 2 <= pred <= seg["end"] - 2:
                continue
            j = round((pred - origin - lo) * 40)
            left = max(j - 1600, 0)
            pos, s, other = match(q[:, i * 40 : i * 40 + 160], y[:, left : j + 1600])
            actual = pos + origin + lo + left / 40
            yield {
                "track": track,
                "reference": ref,
                "file_s": center,
                "clock_get": round(pred, 5),
                "reference_get": round(actual, 5),
                "delta": round(actual - pred, 5),
                "score": round(s, 4),
                "other": round(other, 4),
                "strong": int(s >= 0.5 and s - other >= 0.08),
            }


def anchors(t, g, shift, seg, track):
    """Transfer the original IA 597 TEC anchors to 653 by waveform, not by their GET."""
    folder = ROOT / ".local/mission_data/sg/ia_584_601"
    model = json.loads(
        (ROOT / "MISSION_DATA/15/catalog/sg_web/late_maps.json").read_bytes()
    )["597-AAA"]
    ia, source = raw("597"), raw(track)
    with (folder / "sg_drift_residuals.tsv").open(encoding="utf8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["reel"] != "597-AAA":
                continue
            sec = float(r["source_s"])
            drift = sum(
                c * (sec / model["drift_scale_s"]) ** i
                for i, c in enumerate(model["drift_coefficients_s"], 1)
            )
            u = sec + drift
            get = u + seg["start"] - seg["offset"]
            if abs(get - sec - float(r["fitted_s"])) > 0.002:
                raise ValueError("Different IA fit")
            guess = int(np.interp(get - shift, g, t))
            pos, score, other = match(
                spectrum(ia, u - 2, u + 2), spectrum(source, guess - 40, guess + 40)
            )
            x = guess - 40 + pos
            transfer = np.interp(x, t, g) + shift
            tec = int(r["get_seconds"])
            yield {
                "track": track,
                "event": r["event_id"],
                "status": r["status"],
                "tec_get": tec,
                "ia_file_s": round(u, 4),
                "source_s": round(x, 4),
                "score": round(score, 4),
                "other": round(other, 4),
                "strong": int(score >= 0.5 and score - other >= 0.08),
                "ia_minus_tec": round(get - tec, 3),
                "source_minus_tec": round(transfer - tec, 3),
            }


def validate(t, g):
    segments = json.loads(INDEX.read_bytes())["segments"]

    def segment(ref):
        (s,) = [
            s
            for s in segments
            if s["file"] == SOURCES[ref].relative_to(MEDIA).as_posix()
        ]
        return s

    rows = []
    for ref, a, b in [("652", 0, 1200), ("654", 21738, 22938)]:
        for track in ("tr1", "tr2", "tr3", "tr4"):
            rows.extend(compare(t, g, track, ref, segment(ref), 6, a, b))
    shift = np.median(
        [
            r["delta"]
            for r in rows
            if r["strong"] and r["reference"] == "652" and r["track"] == "tr1"
        ]
    )
    if not np.isfinite(shift):
        raise ValueError("No 652 voice link")
    print("tr1 shift from 652", shift)
    shift3 = np.median(
        [
            r["delta"]
            for r in rows
            if r["strong"] and r["reference"] == "652" and r["track"] == "tr3"
        ]
    )
    if not np.isfinite(shift3):
        raise ValueError("No tr3 voice link")
    print("tr3 shift from 652", shift3)
    save(
        "anchors.tsv",
        [
            r
            for track, delay in [("tr1", shift), ("tr3", shift3)]
            for r in anchors(t, g, delay, segment("597"), track)
        ],
    )
    rows.extend(compare(t, g, "tr1", "597", segment("597"), 12, 3580, 15180))
    for seg in segments:
        if seg["file"] != SOURCES["CH15"].relative_to(MEDIA).as_posix():
            continue
        if seg["end"] <= g[0] or seg["start"] >= g[-1]:
            continue
        a, b = np.interp([seg["start"], seg["end"]], g, t).astype(int)
        for track in ("tr1", "tr3"):
            rows.extend(compare(t, g, track, "CH15", seg, 8, a, b))
    # Compare the alternate channel under 597 using its own tape range.
    ranges = INDEX.parents[1] / "MOCRviz/data/tape_ranges.csv"
    (fields,) = [
        line.split("|")
        for line in ranges.read_text().splitlines()
        if line.startswith("T510109|") and line.split("|")[4] == "15"
    ]
    start, end, offset = map(float, fields[5:])
    ia = segment("597")
    if not start <= ia["start"] < ia["end"] <= end:
        raise ValueError("CH15 range changed")
    comparison = {
        "start": ia["start"],
        "end": ia["end"],
        "offset": ia["start"] - start + offset,
    }
    for track in ("tr1", "tr3"):
        for r in compare(t, g, track, "CH15", comparison, 8, 3580, 15180):
            rows.append(dict(r, reference="alternate_CH15"))
    save("comparisons.tsv", rows)


def direct(t, g):
    """Check the programme delay on raw files, without a reference recording or GET fit."""
    a1 = raw("tr1")
    a3 = raw("tr3")
    rows = []
    for a in range(0, 22935, 600):
        b = min(a + 600, 22935)
        left = max(0, a - 16)
        q = spectrum(a3, a, b)
        y = spectrum(a1, left, min(b + 16, 22938))
        for i in range(0, b - a - 4, 4):
            j = (a + i - left) * 40
            lo = max(0, j - 640)
            pos, s, o = match(q[:, i * 40 : i * 40 + 160], y[:, lo : j + 800])
            x = a + i + 2
            u = pos + left + lo / 40
            if not (t[0] < u < t[-1]):
                continue
            delay = np.interp(u, t, g) - np.interp(x, t, g)
            rows.append(
                {
                    "tr3_s": x,
                    "tr1_s": round(u, 4),
                    "tr3_clock": round(np.interp(x, t, g), 4),
                    "delta": round(delay, 4),
                    "score": round(s, 4),
                    "other": round(o, 4),
                    "strong": int(s >= 0.5 and s - o >= 0.08),
                }
            )
    save("direct.tsv", rows)


def summarize():
    def read(name):
        with (OUT / name).open(encoding="utf8") as f:
            return list(csv.DictReader(f, delimiter="\t"))

    data = read("comparisons.tsv")
    direct_rows = read("direct.tsv")
    save(
        "boundaries.tsv",
        [
            r
            for r in direct_rows
            if any(abs(int(r["tr3_s"]) - s) <= 24 for s in (578, 10566, 13566))
        ],
    )
    groups = []
    for tr in ("tr1", "tr2", "tr3", "tr4"):
        for ref in ("652", "654", "597", "CH15", "alternate_CH15"):
            rows = [r for r in data if r["track"] == tr and r["reference"] == ref]
            if rows:
                groups.append((tr, ref, rows, "file_s"))
    for lo, hi in [(0, 10570), (10570, 13570), (13570, 22938)]:
        group = [r for r in direct_rows if lo <= int(r["tr3_s"]) < hi]
        groups.append(("tr3", "tr1", group, "tr3_s"))
    summary = []
    for tr, ref, rows, key in groups:
        kept = [r for r in rows if int(r["strong"])]
        vals = [float(r["delta"]) for r in kept]
        stats = np.round(np.percentile(vals, [0, 50, 100]), 5) if vals else ["-"] * 3
        summary.append(
            {
                "query": tr,
                "reference": ref,
                "queries": len(rows),
                "strong": len(kept),
                "first_s": kept[0][key] if vals else "-",
                "last_s": kept[-1][key] if vals else "-",
                "min_delta": stats[0],
                "median_delta": stats[1],
                "max_delta": stats[2],
            }
        )
    save("summary.tsv", summary)
    save(
        "sources.tsv",
        [json.loads((OUT / f"{name}.json").read_bytes()) for name in SOURCES],
    )


if __name__ == "__main__":
    prepare()
    t, g = clock()
    np.savez(OUT / "candidate.npz", file_s=t, get_s=g)
    validate(t, g)
    direct(t, g)
    summarize()
