"""Independent T121 acceptance checks against the verified experimental edition."""
import json
import sys
import time
from pathlib import Path
from contextlib import contextmanager

import numpy as np
import psutil
import soundfile as sf

import irig_waveform_fit as baseline

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts/30-track"))
from irig_samples import SR, interval, unpack
from shared_tape import load_tape_plan
from tape_metadata import digest, read

work = Path(sys.argv[1])
tape = "A7_T121"
verified = work/"irig_waveform_experiment/A7_T121-verified"
diagnostics = work/"irig_diagnostics_v3"/tape
folder = work/"irig_waveform_v3"/tape
production = work/"defluttered_shared"/tape
report = {"profile": {}}


@contextmanager
def timed(label):
    proc = psutil.Process()
    io = proc.io_counters()
    cpu = time.process_time()
    start = time.perf_counter()
    yield
    end = proc.io_counters()
    item = dict(wall=time.perf_counter()-start, cpu=time.process_time()-cpu,
                read=end.read_bytes-io.read_bytes, written=end.write_bytes-io.write_bytes,
                peak=proc.memory_info().peak_wset)
    report["profile"][label] = item
    print(label, item, flush=True)


def audit(path, label):
    with timed(label+"_decode"):
        decoded, duration = baseline.decode_stream(path, sr=SR)
    with timed(label+"_verify"):
        assert round(duration*SR) == frames
        accepted = {}
        rejected = 0
        for frame in decoded:
            if not frame.strict:
                continue
            t = frame.t-first/SR
            slot = round(t)
            if not 0 <= slot < len(clocks):
                continue
            if abs(t-slot) >= .05 or frame.clock != clocks[slot]:
                rejected += 1
                continue
            assert slot not in accepted
            accepted[slot] = frame
        steps = np.diff(list(accepted))
        elapsed = np.diff([f.clock for f in accepted.values()])
        assert np.all(steps > 0) and np.array_equal(steps, elapsed)
        inferred = sorted(set(range(len(clocks)))-accepted.keys())
        result = dict(accepted=len(accepted), rejected=rejected, inferred_slots=inferred,
                      adjacent=int(sum(steps == 1)), gaps=int(sum(steps > 1)),
                      damaged=[slot in accepted for slot in range(6965, 6971)])
        if label != "reference":
            # Reuse the independent experiment's statistics on slot-checked decodes.
            def cached(wav, sr):
                if wav == path:
                    return list(accepted.values()), duration
                return reference, duration

            decoder = baseline.decode_stream
            baseline.decode_stream = cached
            try:
                result["metrics"] = baseline.verify(source, path, None, survey, first, clocks)
            finally:
                baseline.decode_stream = decoder
        report[label] = result
        print(label, len(accepted), result["damaged"], result.get("metrics"), flush=True)
        return list(accepted.values())


def compare():
    dense = np.load(verified/"inverse_tape_samples.npy", mmap_mode="r")
    assert len(dense) == frames
    maximum = np.zeros(2)
    squares = np.zeros(2)
    boundaries = np.zeros(3)
    damaged = np.zeros(2)
    with sf.SoundFile(verified/corrected.name) as old, sf.SoundFile(corrected) as new:
        for a in range(0, frames, 400000):
            b = min(frames, a+400000)
            difference = np.stack([unpack(data, a, b)-dense[a:b], new.read(b-a)-old.read(b-a)])
            maximum = np.maximum(maximum, np.max(abs(difference), axis=1))
            squares += np.sum(difference**2, axis=1)
            l, r = max(a, first+6965*SR), min(b, first+6971*SR)
            if l < r:
                damaged = np.maximum(damaged, np.max(abs(difference[:, l-a:r-a]), axis=1))
            for j, (stride, offset) in enumerate([(64, 0), (10*SR, first), (30*SR, 0)]):
                clip = difference[0, (offset-a) % stride::stride]
                boundaries[j] = max(boundaries[j], np.max(abs(clip), initial=0.))
    assert maximum[0] < .00005 and maximum[1] < .00005
    return dict(peak_samples_audio=maximum.tolist(), rms_samples_audio=np.sqrt(squares/frames).tolist(),
                damaged_peak=damaged.tolist(), peak_sample_error_at_seams=boundaries.tolist())


def check_channels():
    hashes = {}
    for row in plan["inventory"]["channels"]:
        key = f"CH{row['channel']:02}"
        review = read(production/key/"review.json")
        src = work/"crosstalk_removed"/tape/key/"crosstalk.wav"
        wav = production/key/"deflutter.wav"
        assert review["map_sha256"] == plan["map"]["sha256"] and review["source"] == row
        assert review["crosstalk_removed"] and digest(src) == review["source_audio_sha256"]
        hashes[key] = digest(wav)
        assert hashes[key] == review["audio"]["deflutter"]["sha256"]
        begin, end = interval(data, plan["map"], row)
        assert begin == review["irig_first_tick"] == 0 and end == frames == review["frames"]
        with sf.SoundFile(src) as raw, sf.SoundFile(wav) as out:
            assert len(out) == frames
            for k in [0, frames//2, frames-4096]:
                positions = unpack(data, k, k+4096)-row["start_seconds"]*SR
                expected = baseline.read_positions(raw, positions)
                out.seek(k)
                actual = out.read(4096)
                assert np.max(abs(actual-expected)) < 1e-6, key
    assert len(hashes) == 29
    return hashes


with timed("load"):
    _, plan, data = load_tape_plan(folder)
    evidence = read(folder/"evidence.json")
    source = Path(plan["sources"][0]["path"])
    survey = read(Path(plan["sources"][1]["path"]))
    first = evidence["first_tick"]
    clocks = np.arange(evidence["first_clock"], evidence["stop_clock"])
    frames = read(verified/"report.json")["frames"]
    corrected = diagnostics/"CH30_waveform_corrected.wav"
with timed("hash"):
    for root, spec in [(verified, read(verified/"report.json")["artifacts"]),
                       (diagnostics, read(diagnostics/"diagnostics.json")["audio"])]:
        for name, expected in spec.items():
            assert digest(root/name) == expected
with timed("compare"):
    report["comparison"] = compare()
    print(report["comparison"], flush=True)
reference = audit(diagnostics/"CH30_synthesized_IRIG.wav", "reference")
audit(corrected, "diagnostic")
audit(production/"CH30/deflutter.wav", "production")
with timed("channel_hashes_and_offsets"):
    report["channels"] = check_channels()
dest = Path(sys.argv[2])
with dest.open("x", newline="\n") as stream:
    json.dump(report, stream, indent=2)
    stream.write("\n")
