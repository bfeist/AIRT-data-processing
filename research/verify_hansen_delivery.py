"""Audit an automatic IRIG delivery against the selected 07b samples and boundaries."""
import argparse
import hashlib
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import correlate

from verify_irig_row_render import inspect, ot
import final_delivery
from final_channel_key import COLUMNS, key_rows
from tape_metadata import table


def audit(tape, work, heads, offset, row):
    folder = row[2]
    ch = int(folder[2:])
    local = tape.receipts("final") / folder
    rec = ot.read(local / "normalization.json")
    retimed = tape.receipts("retimed") / folder
    final = work / "final" / row[-2]
    selected = tape.path / "channels" / folder
    receipt = ot.read(selected / "normalization.json")
    assert receipt["wav_sha256"] == ot.digest(final)
    assert ot.encoded(dict(rec, wav_sha256=receipt["wav_sha256"])) == ot.encoded(receipt)
    assert rec["status"] == "complete" and rec["stage"] == "07c/08"
    assert rec["timing_only"] == (ch == heads["timecode_channel"])
    assert rec["methods"] == final_delivery.methods()
    for name, sha in rec["source_metadata"].items():
        copied = final.parent / name if name.endswith(".tsv") else local / final_delivery.published_name(name)
        assert ot.digest(copied) == sha == ot.digest(retimed / name)
    assert "timed_transcript.tsv" in rec["source_metadata"]
    src = ot.read(selected / "transcript.json")["identity"]
    c = dict(channel=ch, origin_s=src["canonical_origin_s"], wav=work / src["relpath"])
    checks, (audio, *_) = inspect(tape, work, c, heads, offset)
    assert rec["input"]["decoded_float32_sha256"] == ot.read(retimed / "retime.json")["audio"]["decoded_float32_sha256"]
    assert not rec["resampling"]["applied"] and rec["duration_and_offsets_preserved"]
    assert rec["output"]["file"] == final.name
    assert not rec["limiter"]["protected_limited_samples"]
    analysis = rec["analysis"]
    ceiling = analysis["settings"]["peak_ceiling_dbfs"]
    peak = (analysis["headroom"] or {}).get("program_peak", analysis["input_peak"])
    headroom = ceiling - 20 * math.log10(max(peak, 1e-30))
    level = analysis["speech_level_dbfs"]
    target = analysis["settings"]["target_speech_dbfs"] - level if level is not None else 0
    assert abs(min(headroom, target) - analysis["gain_db"]) < .0001
    assert math.isclose(analysis["gain"], 10 ** (analysis["gain_db"] / 20))
    pcm = hashlib.sha256()
    maximum = 0
    lags = []
    with sf.SoundFile(final) as out, sf.SoundFile(audio) as original:
        assert out.frames == original.frames == rec["output"]["frames"] == checks["frames"]
        assert (out.channels, out.samplerate, out.subtype) == (1, 8000, "PCM_16")
        for block in out.blocks(blocksize=240000, dtype="int16"):
            pcm.update(block.astype("<i2", copy=False).tobytes())
            maximum = max(maximum, int(np.abs(block.astype("i4")).max()))
        # Search +/- two seconds around widely spaced excerpts of the same channel.
        for start in np.linspace(16000, out.frames - 48000, 16, dtype=int):
            original.seek(int(start))
            out.seek(int(start - 16000))
            x, y = original.read(32000), out.read(64000)
            if x.std() < .0005:
                continue
            score = correlate(y, x, mode="valid", method="fft")
            power = np.r_[0., np.cumsum(y*y)]
            score /= np.sqrt(np.maximum(power[len(x):] - power[:-len(x)], 1e-20))
            lags.append(int(np.argmax(score)) - 16000)
    assert lags and not any(lags), (folder, lags)
    assert pcm.hexdigest() == rec["output"]["decoded_int16_sha256"]
    assert maximum / 32768 == rec["output"]["peak"] <= 10**(ceiling/20) + 1.5 / 32768
    return dict(channel=ch, frames=checks["frames"], boundaries=checks["boundaries"],
                max_error_s=checks["max_error_s"], origin_s=checks["origin_s"], windows=len(lags),
                max_lag_samples=max(map(abs, lags)), gain_db=analysis["gain_db"], reason=analysis["reason"],
                peak_dbfs=rec["output"]["peak_dbfs"], wav_sha256=receipt["wav_sha256"],
                pcm_sha256=pcm.hexdigest(), tsv_sha256=checks["tsv_sha256"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape")
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    tape = ot.Tape(ot.ROOT, args.tape)
    work = tape.default_work(ot.WORK_ROOT)
    heads = ot.read(tape.path / "timing/head_rows.json")
    segment, = tape.timing()[0]["get_placement"]["segments"]
    offset = segment["get_equals_output_plus_s"]
    key = list(key_rows(work / "final", tape.base / "tapes", tape.name))
    assert table(COLUMNS, key) == (tape.path / "channels.tsv").read_bytes() == (
        work / "final" / tape.name / "channels.tsv").read_bytes()
    assert len(key) == len(heads["channels"]) == len(ot.rows(tape.path / "originals.tsv"))
    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(lambda row: audit(tape, work, heads, offset, row), key))
    report = dict(tape=tape.name, key=ot.digest(tape.path / "channels.tsv"),
                  map_sha256=ot.digest(tape.path / "channel-map.json"), channels=results)
    dest = tape.processing / "channel_id" / tape.name / ("audit-" + report["map_sha256"][:16] + ".json")
    ot.put(dest, ot.encoded(report))
    print(dest, len(results), sum(x["boundaries"] for x in results), sum(x["windows"] for x in results))


if __name__ == "__main__":
    main()
