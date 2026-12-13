import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape as ot
import companions as p
import companion_fit as fit
import mission_queue as queue
import master_catalog


@pytest.mark.parametrize(
    "a", ["verified", "unknown", "partial", "missing", "unavailable"]
)
@pytest.mark.parametrize(
    "b", ["verified", "unknown", "partial", "missing", "unavailable"]
)
def test_routes(a, b):
    if "unavailable" in (a, b):
        expected = "independent"
    elif "unknown" in (a, b):
        expected = "survey"
    elif a == b == "verified":
        expected = "cross-check"
    elif a == "verified":
        expected = "hybrid-1" if b == "partial" else "reference-1"
    elif b == "verified":
        expected = "hybrid-2" if a == "partial" else "reference-2"
    else:
        expected = "fallback"
    assert p.route(a, b) == expected


def test_rollover_many_and_missing():
    def row(head, d, a, b):
        return {
            "Head": head,
            "Label date": str(d),
            "Label start": str(a),
            "Label stop": str(b),
            "Digitization window": "2000",
        }

    rec = {
        "A7_T1": row("HR1U", 10, 0.75, 0.25),
        "A7_T2": row("HR2L", 10, 0.5, 0.9),
        "A7_T3": row("HR2U", 11, 0, 0.5),
        "A8_T4": row("HR1U", 10, 0.75, 0.25),
        "A7_T5": row("HR2L", 50, 0.25, 0.75),
    }
    rec["A7_T1"]["Possible companion"] = "A7_T5"
    graph = p.discover(rec)
    assert graph["A7_T1"] == {
        "A7_T2": dict(assigned=False, seconds=12960),
        "A7_T3": dict(assigned=False, seconds=21600),
        "A7_T5": dict(assigned=True, seconds=0),
    }
    assert not graph["A8_T4"]


def test_get_overlap():
    a = {"Head": "HR1", "GET start (s)": "-100", "GET stop (s)": "100"}
    b = {"Head": "HR2", "GET start (s)": "0", "GET stop (s)": "140"}
    assert p.discover({"A9_T1": a, "A9_T2": b})["A9_T1"]["A9_T2"]["seconds"] == 100


def test_recovery(tmp_path):
    tape = ot.Tape(tmp_path / "meta", "A7_T120")
    record = dict(summary=dict(survey="unknown"))
    queue.snapshot(tape, record)
    queue.snapshot(tape, record)
    assert p.summary(tape.base, tape.name) == record["summary"]
    record["summary"]["survey"] = "missing"
    queue.snapshot(tape, record)
    assert len(list(tape.base.glob("companions/history/*/*.json"))) == 2
    assert p.summary(tape.base, tape.name) == record["summary"]


def test_disk():
    with pytest.raises(ValueError):
        queue.budget([(500, 500), (600, 600)], 4 * queue.GIB + 12000, 2)
    assert (
        queue.budget([(500, 500), (0, 600)], 8 * queue.GIB, 2) == 4 * queue.GIB + 13700
    )


def test_stale(tmp_path):
    tape = ot.Tape(tmp_path, "A7_T120")
    ot.put(
        tape.path / "originals.tsv",
        b"archived_wav\tsha256\nA7_T120_HR1U_CH2_test.wav\ta\n",
    )
    ot.put(
        tape.path / "irig/original/CH02.json", ot.encoded(dict(sha256="b", channel=2))
    )
    with pytest.raises(ValueError, match="Stale"):
        queue.inspect(tape, True)


@pytest.mark.parametrize(
    "ref,authority",
    [("A7_T120", "native"), ("A8_T121", "native"), ("A7_T121", "companion")],
)
def test_cycles(ref, authority):
    with pytest.raises(ValueError):
        fit.guard(SimpleNamespace(name="A7_T120"), dict(tape=ref, authority=authority))


def test_waveform():
    rng = np.random.default_rng(31)
    x = rng.normal(size=4000)
    y = np.zeros(28000)
    y[12120:16120] = -x
    assert fit.correlate(x, y)[0] == pytest.approx(0.015, abs=1e-5)
    y[1000:5000] = x
    assert fit.correlate(x, y) is None


def test_holdout():
    events = [[t, 1200 + 1.0002 * t, 0.9, 2, 3] for t in range(10, 1200, 10)]
    result = fit.solve(events, 1200)
    assert result["validated"]
    assert result["residual_ms"]["p99"] < 1e-5
    x, y, speed, offset = fit.map_arrays(result, 1200)
    assert offset[0]["get_equals_output_plus_s"] == pytest.approx(1200.002)
    assert np.all(np.diff(y) > 0)
    assert speed[0] == speed[-1] == 1
    for e in events:
        if int(e[0] // 60) % 5 == 2:
            e[1] += 2
    bad = fit.solve(events, 1200)
    assert bad["groups"] == result["groups"] and not bad["validated"]
    gap = fit.solve([e for e in events if not 300 < e[0] < 700], 1200)
    assert gap["discontinuities"] == 1
    with pytest.raises(ValueError):
        fit.map_arrays(gap, 1200)


def test_workbook(tmp_path):
    path = tmp_path / "key.xlsx"
    values = (
        ["Apollo 7", "A7_T120", "HR1U"]
        + [None] * 17
        + ["A7_T121"]
        + [None] * (len(p.FIELDS) - 1)
    )
    path.write_bytes(master_catalog.workbook([[values], [], [], [], []]))
    row = p.catalog_rows(path, 7)["A7_T120"]
    assert row["Candidate companions"] == "A7_T121"
    assert "Verified UTC" in row


def test_multiple_references_and_unsupported_intervals():
    solutions = []
    for start, ref in [(0, "A7_T119"), (1500, "A7_T121")]:
        events = [
            [t, t + 500 + start * 0.001, 0.95, 3, 6]
            for t in range(start + 10, start + 1200, 10)
        ]
        result = fit.solve(events, 2800)
        result["events"] = events
        binding = dict(
            clock=dict(tape=ref, authority="native", calibration="same"),
            inputs=dict(duration=2800),
            rows="rows",
        )
        solutions.append((result, binding, None, []))
    result, binding, *_ = fit.combine(solutions)
    assert binding["additional"][0]["clock"]["tape"] == "A7_T121"
    x, y, rate, segments = fit.map_arrays(result, 2800)
    assert len(segments) == 2
    assert np.all(rate[(x > 1190) & (x < 1510)] == 1)
    assert segments[1]["get_equals_output_plus_s"] == pytest.approx(501.5)
    assert segments[0]["tape_end_s"] < segments[1]["tape_start_s"]


def test_hybrid_only_inside_reference():
    check = dict(
        left=dict(start=0, stop=300),
        right=dict(start=-60, stop=350),
        matches=[[t, t + 0.003, 2, 3, 0.8] for t in range(-90, 400, 10)],
    )
    info = fit.agreement(check, 0)
    assert info["verified"]
    assert info["companion_intervals"] == [[-60, -10], [310, 340]]
    check["matches"][15][1] += 1
    assert not fit.agreement(check, 0)["companion_intervals"]


def test_real_shared_render(tmp_path):
    import quindar_retime as render
    import soundfile as sf

    tape = ot.Tape(tmp_path / "metadata", "A7_T120")
    tape.processing.mkdir(parents=True)
    events = [[t, t + 500 + 0.0001 * t, 0.95, 2, 3] for t in range(10, 1200, 10)]
    result = fit.solve(events, 1200)
    heads = tmp_path / "heads.json"
    knots = [[0.0, 1.38], [1200.0, 1.38]]
    ot.put(
        heads,
        ot.encoded(
            dict(
                tape=tape.name,
                anchors="measured",
                late_row_gap_s=1.38,
                channels={"2": dict(knots=knots)},
            )
        ),
    )
    binding = dict(
        clock=dict(tape="A7_T121", authority="native"),
        inputs=dict(duration=1200),
        rows=ot.digest(heads),
    )
    source = tmp_path / "source" / "deflutter.wav"
    source.parent.mkdir()
    sf.write(source, np.zeros(8000), 8000, subtype="FLOAT")
    review = source.parent / "review.json"
    row = dict(
        channel=2,
        path=str(tmp_path / "orig.wav"),
        absolute_start=111,
        start_seconds=11,
        bytes=100,
        mtime_ns=10,
    )
    ot.put(
        review,
        ot.encoded(
            dict(
                tape=tape.name,
                status="complete",
                source=row,
                map_sha256="own",
                channel=2,
                frames=8000,
                sample_rate=8000,
                start_seconds=11,
            )
        ),
    )
    fit.solution(tape, result, binding, heads, [dict(review_path=review)])
    plan, arrays = tape.timing()
    assert plan["targets"][0]["flutter_map_sha256"] == "own"
    receipt = render.retime(
        source, tmp_path / "out", shared_plan=tape.path / "timing", row_shift=knots
    )
    assert receipt["shared_plan"]["output_start_seconds"] == pytest.approx(9.62)
    assert not list((tmp_path / "out").glob("*.html"))


def test_no_clock_followup_worker_limit(tmp_path, monkeypatch):
    import flutter_detection as detection
    import flutter_analysis as analysis
    import flutter_qualification as qualification
    import flutter_followup as followup

    tape = ot.Tape(tmp_path / "metadata", "A7_T120")
    monkeypatch.setattr(tape, "census", lambda original: (tmp_path, {}))
    monkeypatch.setattr(detection, "Session", lambda *_: None)
    monkeypatch.setattr(detection, "coordinate", lambda *a, **kw: 0)
    monkeypatch.setattr(analysis, "assess", lambda *a, **kw: {"dir": tmp_path})

    def run(folder, workers, progress):
        assert workers == 6
        return {"complete": True}

    monkeypatch.setattr(followup, "run_followup", run)
    monkeypatch.setattr(qualification, "qualify", lambda *a, **kw: None)
    monkeypatch.setattr(
        qualification,
        "validate",
        lambda *_: dict(qualification_complete=True, partitions={}),
    )
    assert ot.qualify(tape, tmp_path, tmp_path / "original", workers=8) == tmp_path

def test_scheduler_preserves_experimental_hold(tmp_path, monkeypatch):
    from mission_match import solve
    from pipeline_status import Job

    tape = ot.Tape(tmp_path / "metadata", "A7_T119")
    ref = ot.Tape(tmp_path / "metadata", "A7_T121")
    # Independently verified reference, with the recipient's original flutter
    # and transcript evidence represented by the solver fixture.
    calls = []

    def align(t, work, peer, archive, workers):
        calls.append((peer.name, workers))
        result = dict(validated=True, coverage_s=700, anchors=55, residual_ms={"p99": 11})
        return result, dict(clock=dict(tape=peer.name)), None, []

    monkeypatch.setattr(fit, "align", align)
    monkeypatch.setattr(fit, "solution", lambda *_: pytest.fail("experimental solution selected"))
    status = Job(tape.processing, tape.name, "companion")
    result = solve(dict(archive=str(tmp_path), work=str(tmp_path), workers=3, select=False),
                   tape, [ref], status)
    assert "Experimental" in result["hold"]
    assert result["summary"]["reference"] == ref.name
    assert calls == [(ref.name, 3)]
    assert not (tape.path / "timing").exists()


def test_interrupted_pair_and_missing_zip_remain_portable(tmp_path):
    tape = ot.Tape(tmp_path / "metadata", "A7_T119")
    reason = "Source ZIP unavailable M:/incoming reels/Hansen-Audio-A7_T120.zip"
    state = dict(tape=tape.name, summary=dict(survey="missing", review=reason),
                 unavailable={"A7_T120": reason}, incomplete_survey=True)
    queue.snapshot(tape, state)
    stored = ot.read(tape.base / "companions" / (tape.name + ".json"))
    assert "M:" not in str(stored)
    assert stored["unavailable"]["A7_T120"].startswith("Source ZIP unavailable")
    assert state["summary"]["review"] == reason
