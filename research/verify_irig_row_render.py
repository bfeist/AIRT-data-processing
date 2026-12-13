"""Read-only 07b verification against selected inputs and withheld speech."""

import argparse
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import irig_rows as rows
import one_tape as ot
import verified_irig
from head_rows import shift_at
from quindar_retime import verify_audio


def inspect(tape, work, c, heads, offset):
    ch = c["channel"]
    label = f"CH{ch:02}"
    folder = tape.receipts("retimed") / label
    audio = tape.audio(work, "retimed") / label / "retimed.wav"
    rec = ot.read(folder / "retime.json")
    shared = rec["shared_plan"]
    knots = heads["channels"][str(ch)]["knots"]
    assert rec["status"] == "complete" and shared["head_row_shift"]["knots"] == knots
    assert shared["channel"] == ch and shared["input_start_seconds"] == c["origin_s"]
    assert ot.digest(Path(shared["path"])) == shared["sha256"]
    assert verify_audio(audio) == rec["audio"]
    assert verify_audio(Path(c["wav"])) == rec["input_audio"]
    assert rec["audio"]["sample_rate"] == rows.RATE and sf.info(audio).channels == 1
    for name, sha in rec["artifacts"].items():
        assert ot.digest(folder / name) == sha
    with np.load(folder / "timing_map.npz") as amap:
        x, y = amap["input_seconds"], amap["output_seconds"]
    origin = shared["output_start_seconds"]
    t = x + c["origin_s"]
    assert np.all(np.diff(y) > 0) and np.max(abs(origin + y - (t - shift_at(knots, t)))) < 1e-8
    assert round(y[-1] * rows.RATE) == rec["audio"]["frames"]
    src = tape.path / "channels" / label / "transcript.json"
    data = ot.read(src)
    timed = ot.rows(folder / "timed_transcript.tsv")
    meta = ot.read(folder / "timed_transcript.json")
    assert meta["tsv_sha256"] == ot.digest(folder / "timed_transcript.tsv")
    assert meta["inputs"]["transcript_settings"] == ot.digest(src)
    assert meta["inputs"]["timing_map_sha256"] == ot.digest(folder / "timing_map.npz")
    assert meta["inputs"]["retime_record_sha256"] == ot.digest(folder / "retime.json")
    originals = [item for seg in data["segments"] for item in [seg, *seg["words"]]]
    assert len(originals) == len(timed)
    errors = []
    for end, field in (("start", "sf"), ("end", "ef")):
        values = []
        for item, r in zip(originals, timed, strict=True):
            if item.get(field) is None:
                assert not r[f"get_{end}_s"]
                continue
            values.append(
                [
                    item[field] / rows.RATE,
                    float(r[f"{end}_s"]),
                    float(r[f"tape_{end}_s"]),
                    float(r[f"get_{end}_s"]),
                ]
            )
        if values:
            source, local, canonical, get = np.array(values).T
            placed = np.interp(source, x, y)
            errors.extend(
                np.maximum.reduce(
                    [
                        abs(local - placed),
                        abs(canonical - origin - placed),
                        abs(get - offset - origin - placed),
                    ]
                )
            )
    err = float(max(errors, default=0))
    assert err < 0.000051
    result = {
        **meta["counts"],
        "boundaries": len(errors),
        "max_error_s": err,
        "origin_s": origin,
        "frames": rec["audio"]["frames"],
        "wav_sha256": ot.digest(audio),
        "tsv_sha256": meta["tsv_sha256"],
    }
    return result, (audio, x, y, origin, c["origin_s"])


def rematch(maps, matches):
    """Locate the same withheld trigrams via local file maps, then search rendered speech again."""
    sr = rows.RATE
    filt = signal.butter(4, [550, 2850], fs=sr, btype="bandpass", output="sos")
    cache = {}
    last = None
    for at, a, b, lag, score, rival, phrase, ta, tb in matches:
        if last != at:
            cache.clear()
            last = at
        for c in (a, b):
            if c not in cache:
                path, x, y, origin, start = maps[c]
                i = max(0, round(np.interp(at - start, x, y) * sr) - sr)
                wave = sf.read(path, start=i, frames=10 * sr)[0]
                cache[c] = (signal.sosfilt(filt, wave), i, origin)

        def position(c, t):
            _, x, y, _, start = maps[c]
            return round(np.interp(t - start, x, y) * sr) - cache[c][1]

        u, i, oa = cache[a]
        v, j, ob = cache[b]
        m = position(a, at + np.clip(ta - at, 0.5, 6))
        n = position(b, at + np.clip(tb - at, 0.5, 6))
        template = u[m : m + sr]
        search = v[n - sr // 2 : n + sr + sr // 2]
        assert len(template) == sr and len(search) == 2 * sr
        power = np.r_[0.0, np.cumsum(search**2)]
        cc = signal.correlate(search, template, mode="valid", method="fft")
        cc /= np.sqrt(np.maximum((power[sr:] - power[:-sr]) * np.sum(template**2), 1e-20))
        k = int(abs(cc).argmax())
        after = None
        if 0 < k < sr and abs(cc[k]) >= 0.3:
            l, peak, r = abs(cc[k - 1 : k + 2])
            frac = 0.5 * (r - l) / max(2 * peak - l - r, 1e-15)
            after = float(ob - oa + (j + n - sr // 2 + k + frac - i - m) / sr)
        # Matched-component RMS on each target, independent of the other channel's gain.
        levels = [float(abs(cc[k]) * np.sqrt(np.mean(w * w))) for w in (template, search[k : k + sr])]
        yield [at, a, b, lag, after, float(cc[k]), phrase, *levels]


def audit(tape, work):
    plan, (x, y, rate) = tape.timing()
    assert np.array_equal(x, y) and np.all(rate == 1)
    offset = plan["get_placement"]["segments"][0]["get_equals_output_plus_s"]
    heads = ot.read(tape.path / "timing/head_rows.json")
    root = tape.processing / "irig_rows" / tape.name / heads["inputs"][:20]
    folder = root / heads["anchors"][:20]
    evidence = ot.read(folder / "decisions.json")
    assert rows.key(evidence) == heads["anchors"]
    channels = list(ot.post_channels(tape, work))
    assert rows.key(rows.inventory(tape, channels)) == heads["inputs"]
    assert ot.digest(root / "speech-v1.json") == evidence["checkpoints"]["speech-v1.json"]
    matches = ot.read(root / "speech-v1.json")["matches"]
    maps = {}
    summary = {}
    for c in channels:
        ch = c["channel"]
        summary[str(ch)], maps[ch] = inspect(tape, work, c, heads, offset)
        print(ch, summary[str(ch)]["boundaries"], flush=True)
    clock = heads["timecode_channel"]
    info = summary[str(clock)]
    decode = ot._decode(
        {
            "channel": clock,
            "wav": str(maps[clock][0]),
            "origin_s": info["origin_s"],
            "duration_s": info["frames"] / rows.RATE,
            "review_sha256": info["wav_sha256"],
        },
        tape.name,
        folder / "clock" / info["wav_sha256"][:16],
    )
    check = verified_irig.check_frames(decode, ot.read(tape.path / "flutter/evidence.json"))
    print("Rendered clock", check, flush=True)
    pairs = list(rematch(maps, matches))
    valid = defaultdict(list)
    strength = defaultdict(lambda: defaultdict(float))
    for at, a, b, before, after, _, _, amp_a, amp_b in pairs:
        if after is not None:
            valid[str(a)].append((-before, -after))
            valid[str(b)].append((before, after))
            for ch, amp in ((a, amp_a), (b, amp_b)):
                bucket = strength[str(ch), abs(after) <= 0.05]
                bucket[at] = max(bucket[at], amp)
    for c, s in summary.items():
        s.update(rows.stats(valid[c]))
        for aligned, label in ((True, "aligned"), (False, "displaced")):
            peaks = list(strength[c, aligned].values())
            s[label] = {
                "windows": len(peaks),
                "median_rms": float(np.median(peaks)) if peaks else None,
                "energy": sum(a * a for a in peaks),
            }
    script = ot.digest(Path(__file__))
    report = {
        "script": script,
        "edition": heads["anchors"],
        "offset_s": offset,
        "clock": check,
        "channels": summary,
        "speech": pairs,
    }
    ot.put(folder / f"render-check-{script[:12]}.json", ot.encoded(report))
    print(folder, len(pairs), sum(len(v) for v in valid.values()) // 2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape")
    parser.add_argument("--metadata-root", type=Path, default=ot.ROOT)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    tape = ot.Tape(args.metadata_root, args.tape)
    audit(tape, args.work or tape.default_work(ot.WORK_ROOT))
