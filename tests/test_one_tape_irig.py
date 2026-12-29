"""Exercise the actual run/resume dispatcher with isolated processing boundaries."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape as ot
import flutter_planning
import irig_motion
import irig_waveform
import irig_timing
import tape_sg
import verified_irig as vi


def frames():
    return dict(strict=1800, frames=[[i + .125, 10000 + i, 1] for i in range(1800)])


def test_reviewed_markers_preserve_independent_seconds_and_check_their_error():
    rec = frames()
    evidence = dict(first_clock=10000, stop_clock=11799, terminal_anchor=11799,
                    clock_at_output_zero_s=9999.875,
                    decoded_clocks=[10000+i for i in range(1799) if i % 3 != 1])
    for f in rec["frames"][1::3]:
        f[0] += .004
    with pytest.raises(ValueError, match="needs review"):
        vi.check_frames(rec, evidence)
    subset, report = vi.measured_markers(rec, evidence)
    assert rec["strict"] == len(rec["frames"]) == 1800
    assert subset["frames"] == [f for i, f in enumerate(rec["frames"]) if i % 3 != 1]
    assert report["accepted"] == 1200 and subset["full_decode"]["held_out"] == 600
    assert subset["full_decode"]["held_out_p99_ms"] == pytest.approx(4)
    for f in rec["frames"][1::3]:
        f[0] += .027
    with pytest.raises(ValueError):
        vi.measured_markers(rec, evidence)


def test_label_and_coverage():
    rec = frames()
    rec["frames"][777][1] += 86400
    assert ot.irig_coverage(rec, 0, 1800) == "continuous"
    assert ot.irig_coverage(rec, 0, 1880) == "partial"
    assert ot.irig_coverage(rec, 0, 2200) == "uncovered"
    ev = dict(first_clock=10000, stop_clock=11799, clock_at_output_zero_s=9999.875,
              decoded_clocks=list(range(10000, 11800)))
    assert vi.check_frames(rec, ev)["label_mismatches"] == 1
    with pytest.raises(ValueError, match="placement"):
        vi.check_frames(rec, dict(ev, clock_at_output_zero_s=9998.875))
    for row in rec["frames"][900:]:
        row[1] += 30
    assert ot.irig_coverage(rec, 0, 1800) == "discontinuous"
    with pytest.raises(ValueError, match="discontinuity"):
        vi.check_frames(rec, ev)
    rec = frames()
    del rec["frames"][700:900]
    rec["strict"] -= 200
    assert ot.irig_coverage(rec, 0, 1800) == "gap"
    assert ot.irig_coverage(dict(strict=0), 0, 1800) == "absent"


def save(path, **data):
    ot.put(path, ot.encoded(data))


@pytest.mark.parametrize("primary", [True, False])
def test_dispatch_resume(tmp_path, monkeypatch, primary):
    work = tmp_path / "work"
    tape = ot.Tape(tmp_path / "meta", "A7_T121")
    (work / "orig_concatenated" / tape.name).mkdir(parents=True)
    save(tape.path / "originals.tsv")
    save(tape.path / "capture-offsets.json", action="reuse")
    save(tape.path / "channel-map.json")
    survey = work / "survey.json"
    save(survey)
    args = SimpleNamespace(stage="run", work=work, metadata_root=tmp_path / "meta",
                           tape=tape.name, zip=None, records=[], final=None, maps=None,
                           assessments=None, workers=1, backend="reference", irig_diagnostics=False,
                           qualification=None, calibration=work / "zero.json", head_rows=None,
                           sg_reference=work / "sg", prior=None, anchors=work / "anchors",
                           solution=None, timecode=None)
    save(args.calibration, mission=tape.base.name, source="test", range_zero_s=20)
    calls = []
    status = SimpleNamespace(stage=lambda label: None)

    def mark(name, value=None):
        def job(*args, **kwargs):
            calls.append(name)
            return value
        return job

    monkeypatch.setattr(ot.Tape, "ingest", mark("ingest"))
    monkeypatch.setattr(flutter_planning, "inventory", mark("register", {}))
    monkeypatch.setattr(ot, "original_irig", mark("scan", survey if primary else None))
    monkeypatch.setattr(ot.Tape, "aligned", mark("align", {}))
    monkeypatch.setattr(irig_motion, "build", mark("seed"))
    monkeypatch.setattr(irig_waveform, "build", mark("waveform"))
    monkeypatch.setattr(ot, "qualify", mark("census", work))
    for name in ("denoise", "crosstalk", "retime", "deliver"):
        monkeypatch.setattr(ot, name, mark(name))
    def publish(*args):
        save(tape.path / "flutter/plan.json", qualification_method=vi.METHOD if primary else "tone",
             irig_survey_sha256=ot.digest(survey))
    monkeypatch.setattr(ot.Tape, "publish_flutter", publish)
    def render(*args):
        publish()
        calls.append("render")
    monkeypatch.setattr(ot, "flutter", render)
    review = work / "review.json"
    save(review, audio={"deflutter": {"sha256": "corrected"}}, map_sha256="map")
    monkeypatch.setattr(ot, "post_channels", lambda *a: [dict(channel=2, origin_s=0, review_path=str(review))])
    monkeypatch.setattr(vi, "verify", mark("verify", (work, {})))
    monkeypatch.setattr(vi, "validate_selection", mark("identity"))
    monkeypatch.setattr(tape_sg, "prepare", lambda *a: pytest.fail("SG job queued"))
    def fit(*args, **kwargs):
        assert not kwargs["use_sg"] and not kwargs.get("selected_anchors")
        calls.append("GET")
        return work / "fit/plan.json"
    monkeypatch.setattr(irig_timing, "fit_tape", fit)
    def publish_timing(self, solution, heads, anchors, timecode):
        assert anchors is None
        (self.path / "timing").mkdir()
    monkeypatch.setattr(ot.Tape, "publish_timing", publish_timing)
    monkeypatch.setattr(ot.Tape, "timing", lambda self: (dict(artifacts={"head_rows.json": ""}), None))
    if not primary:
        monkeypatch.setattr(ot, "timing", mark("fallback"))
    transcribe = ot.transcribe
    def asr(*args):
        calls.append("ASR")
        save(tape.path / "channels/CH02/transcript.json",
             identity=dict(key="tape/A7_T121/CH02", canonical_origin_s=0, map_sha256="map",
                           content_sha256="corrected"), state=dict(chunks=1, aligned_chunks=1))
    monkeypatch.setattr(ot, "transcribe", asr)
    monkeypatch.setattr(ot, "correct_transcripts", lambda *args: calls.append("correct"))
    start = ["ingest", "register", "scan", "align", "denoise", "crosstalk"]
    if primary:
        calibration, args.calibration = args.calibration, None
        with pytest.raises(ValueError, match="GET unresolved"):
            ot.run(args, status)
        assert calls == start + ["seed", "waveform", "render", "verify"]
        assert not (tape.path / "timing").exists()
        args.calibration = calibration
        calls.clear()
    ot.run(args, status)
    route = ["render", "verify", "GET", "identity", "ASR", "correct"] if primary else [
        "census", "render", "ASR", "correct", "fallback"]
    assert calls == start + route + ["retime", "deliver"]
    calls.clear()
    args.stage = "resume"
    args.publish = True
    monkeypatch.setattr(ot, "publish_delivery", lambda *a: calls.append("finalize"))
    args.calibration = None
    monkeypatch.setattr(ot, "transcribe", transcribe)
    ot.run(args, status)
    assert calls == start + ["render"] + (["verify", "identity", "correct"] if primary else ["correct", "fallback"]) + [
        "retime", "deliver", "finalize"]


def test_interleaved_rows_on_verified_clock(tmp_path):
    import numpy as np
    from head_rows import shifted_local_map
    from tape_metadata import validate_heads
    from timed_transcript import write_timed_transcript

    source = tmp_path / "deflutter.wav"
    dest = tmp_path / "placed"
    dest.mkdir()
    plan = tmp_path / "plan.json"
    placement = dict(rule="verified", segments=[dict(tape_start_s=0, tape_end_s=12,
                                                     get_equals_output_plus_s=100)])
    save(plan, method="irig_timecode_frame_anchored", get_placement=placement, tape="A7_T121",
         targets=[dict(channel=16), dict(channel=30)], evidence=dict(timecode_channel=30))
    knots = [[0, 1.37], [12, 1.39]]
    heads = dict(tape="A7_T121", anchors="measurements", late_row_gap_s=1.38,
                 channels={"16": dict(knots=knots), "30": dict(knots=[[0, 0], [12, 0]])})
    with pytest.raises(ValueError, match="earlier row"):
        validate_heads(ot.read(plan), dict(heads, timecode_channel=16))
    validate_heads(ot.read(plan), dict(heads, timecode_channel=30))
    local = np.arange(11.)
    grid = np.arange(13.)
    output, _, _ = shifted_local_map(local, .25, knots, grid, grid, np.ones_like(grid))
    np.savez(dest / "timing_map.npz", input_seconds=local, output_seconds=output-output[0])
    # Keep the absolute path in the working receipt.
    record = dict(status="complete", shared_plan=dict(path=str(plan), output_start_seconds=output[0],
                                                      head_row_shift=dict(knots=knots)))
    ot.put(dest / "retime.json", ot.json.dumps(record).encode())
    save(tmp_path / "review.json", irig_frame_anchored=True, channel=16, tape="A7_T121",
         start_seconds=.25, audio={"deflutter": {"sha256": "audio"}}, map_sha256="map")
    transcript = tmp_path / "selected.json"
    save(transcript, identity=dict(content_sha256="audio", canonical_origin_s=.25, map_sha256="map",
                                   key="tape/A7_T121/CH16", sample_rate=8000),
         state=dict(chunks=1, aligned_chunks=1),
         segments=[dict(sf=0, ef=64000, text="test", words=[dict(sf=32000, ef=48000, w="test")])])
    for _ in range(2):
        write_timed_transcript(dest, source, selected=transcript, compare=False)
    rows = ot.rows(dest / "timed_transcript.tsv")
    assert len(rows) == 2
    for row in rows:
        for end in ("start", "end"):
            t = .25 + float(row[f"source_{end}_s"])
            assert float(row[f"get_{end}_s"]) == pytest.approx(100 + t - (1.37 + .02*t/12), abs=.00006)


def test_tape_only_cli(tmp_path, monkeypatch):
    from contextlib import nullcontext
    import flutter_plan_store

    incoming = tmp_path / "incoming"
    incoming.mkdir()
    archive = incoming / "Hansen-Audio-A7_T121.zip"
    import zipfile
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("Audio/A7_T121_HR2U_CH2_MD_296-08-47-00_296-08-47-01-0.wav", bytes(16044))
    catalog = tmp_path / "missions/7/catalog"
    for name in ("range-zero.json", "timing/A7_T121/head_rows.json", "maps/A7_T121.json"):
        save(catalog / name)
    monkeypatch.setattr(ot, "INCOMING", incoming)
    monkeypatch.setattr(ot, "WORK_ROOT", tmp_path)
    monkeypatch.setattr(ot, "MISSIONS", catalog.parents[1])
    monkeypatch.setattr(ot, "ROOT", tmp_path / "metadata")
    monkeypatch.setattr(ot, "Job", lambda *a: SimpleNamespace(monitor=lambda stage: nullcontext()))
    monkeypatch.setattr(flutter_plan_store, "planning_lock", lambda p: nullcontext())
    calls = []
    monkeypatch.setattr(ot, "run", lambda args, status: calls.append(args))
    monkeypatch.setattr(sys, "argv", ["one_tape.py", "run", "A7_T121"])
    ot.main()
    args = calls.pop()
    assert args.work == tmp_path / "Apollo_7_30-Track"
    assert args.zip == archive and args.calibration == catalog / "range-zero.json"
    assert args.publish and args.archive_root == Path("O:/30-track-audio")
    monkeypatch.setattr(sys, "argv", ["one_tape.py", "run", "A7_T121", "--local-only"])
    ot.main()
    assert not calls.pop().publish
    assert args.maps == catalog / "maps"
    assert args.head_rows == catalog / "timing/A7_T121/head_rows.json"
    (args.work / "orig_concatenated/A7_T121").mkdir(parents=True)
    archive.unlink()
    monkeypatch.setattr(sys, "argv", ["one_tape.py", "resume", "A7_T121"])
    ot.main()
    assert calls.pop().zip is None
    monkeypatch.setattr(sys, "argv", ["one_tape.py", "run", "--tape", "A7_T121", "--work", str(args.work)])
    ot.main()
    explicit = calls.pop()
    assert not explicit.publish
    assert explicit.calibration is explicit.maps is explicit.head_rows is None


@pytest.mark.parametrize("legacy", [False, True])
def test_portable_original_survey(tmp_path, monkeypatch, legacy):
    import nara_irig

    tape = ot.Tape(tmp_path / "metadata", "A7_T121")
    work = tmp_path / "work"
    wav = tmp_path / "source.wav"
    wav.write_bytes(b"original")
    inv = dict(channels=[dict(channel=30, path=str(wav), start_seconds=0., frames=8000, sample_rate=8000)])
    old = work / "irig-survey/original" / tape.name / "CH30.json"
    saved = tape.path / "irig/original/CH30.json"
    if legacy:
        save(old, channel=30, sha256=ot.digest(wav), decoded_s=1., candidates=0, strict=0, frames=[])
    else:
        monkeypatch.setattr(nara_irig, "decode_stream", lambda *a: ([], 1.))
    assert ot.original_irig(tape, work, inv, None) is None
    assert ot.read(saved)["sha256"] == ot.digest(wav)
    if legacy:
        assert saved.read_bytes() == old.read_bytes()
        old.unlink()
    monkeypatch.setattr(nara_irig, "decode_stream", lambda *a: pytest.fail("unnecessary decode"))
    assert ot.original_irig(tape, work, inv, None) is None
    assert not old.exists()


def test_verification_saved_without_get(tmp_path):
    tape = ot.Tape(tmp_path / "metadata", "A7_T121")
    folder = tape.path / "flutter"
    evidence = folder / "evidence.json"
    save(evidence, channel=30, method=vi.METHOD, first_clock=10000, stop_clock=11799,
         clock_at_output_zero_s=9999.875, decoded_clocks=list(range(10000, 11800)))
    save(folder / "plan.json", qualification_method=vi.METHOD, map={"sha256": "map"},
         evidence={"sha256": ot.digest(evidence)}, irig_survey_sha256="survey")
    review = tmp_path / "review.json"
    save(review, map_sha256="map", irig_frame_anchored=True, crosstalk_removed=True)
    channels = [dict(channel=30, review_path=str(review), review_sha256=ot.digest(review))]
    for elapsed in (1, 2):
        vi.verify(tape, tmp_path / "work", channels, lambda *a: dict(frames(), seconds=elapsed))
    verified = tape.path / "irig/verified" / ot.digest(review)
    assert ot.read(verified / "verification.json")["accepted"] == 1800
    assert ot.read(verified / "CH30.json") == frames()
    assert not (tape.path / "timing").exists()
    import mission_catalog

    ot.refresh_clock_catalog(tape, tmp_path / "work", SimpleNamespace(final=None))
    assert (tape.base / "shared" / tape.catalog_book).is_file()
    item = next(r for r in mission_catalog.inventory(tape.base, [], None) if r["tape"] == tape.name)
    assert item["first_irig"] == "1968-01-01T02:46:40.000Z"
    assert item["last_irig"] == "1968-01-01T03:16:39.000Z"
    assert "get_start" not in item
