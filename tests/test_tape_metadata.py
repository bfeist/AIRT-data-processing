"""Small real DSP renders with synthetic tape-clock and transcript evidence."""

import io
import json
import shutil
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
from _bootstrap import install

install()
from flutter_alignment import source_key
from flutter_planning import inventory
from importlib import import_module

inspect_zip = import_module("01_hansen_zip").inspect_zip
from one_tape import crosstalk, deliver, denoise, flutter, retime
from tape_metadata import ROOT, Tape, digest, mission, put, read, rows


@pytest.mark.parametrize("changed", [False, True])
def test_cleanup_retries_sharing_violation_only_on_same_file(tmp_path, monkeypatch, changed):
    import tape_finalize

    wav = tmp_path / "render.wav"
    wav.write_bytes(b"verified")
    before = tape_finalize.identity(wav)
    unlink = Path.unlink
    attempts = []

    def busy(path):
        attempts.append(path)
        if len(attempts) == 1:
            exc = PermissionError("busy")
            exc.winerror = 32
            raise exc
        unlink(path)

    monkeypatch.setattr(Path, "unlink", busy)
    monkeypatch.setattr(tape_finalize.time, "sleep", lambda _: changed and wav.write_bytes(b"new"))
    if changed:
        with pytest.raises(ValueError, match="changed during cleanup"):
            tape_finalize.unlink_checked(wav, before)
        assert wav.read_bytes() == b"new" and attempts == [wav]
    else:
        tape_finalize.unlink_checked(wav, before)
        assert not wav.exists() and attempts == [wav, wav]


def save(path, data):
    put(path, json.dumps(data).encode())


def pilot(tmp_path, name="G8_T42", seconds=24, samples=None):
    tape = Tape(tmp_path / "meta", name)
    original = tmp_path / "work/orig_concatenated" / name
    audio = io.BytesIO()
    if samples is None:
        samples = np.random.default_rng(0).normal(0, 0.02, seconds * 8000)
    sf.write(audio, samples, 8000, format="WAV")
    archive = tmp_path / f"Hansen-Audio-{name}.zip"
    with zipfile.ZipFile(archive, "w") as z:
        hour, minute = divmod(8 * 60 + 47 + seconds // 60, 60)
        end = f"296-{hour:02}-{minute:02}-{seconds % 60:02}"
        z.writestr(f"Audio/{name}_HR2U_CH2_MD_296-08-47-00_{end}-0.wav", audio.getvalue())
        z.writestr(f"Transcripts/{name}/sample.trs", "text")
        z.writestr("Transcripts/A7_T1234/sample.trs", "other")
    inspect_zip(archive, original.parent)
    tape.ingest(original, [archive])
    inv = inventory(original)
    report = {
        "tape": tape.name,
        "source_key": source_key(inv),
        "action": "reuse",
        "channels": {"2": {"delayed_frames": 0}},
    }
    tape.capture(inv, report)
    return tape, inv


def test_resume_and_move(tmp_path):
    for name in ("A7_T12", "A7_T123", "GT8_T42"):
        tape, inv = pilot(tmp_path, name)
        tape.ingest(Path(inv["input"]), [tmp_path / f"Hansen-Audio-{name}.zip"])
        assert tape.aligned(inv)["channels"][0]["start_seconds"] == 0.0
        with zipfile.ZipFile(tape.path / "source-records.zip") as z:
            assert z.namelist() == [f"Transcripts/{name}/sample.trs"]
    assert len(rows(tmp_path / "meta/Apollo_07/tapes.tsv")) == 2
    assert mission("G8_T42") == "Gemini_08"
    with pytest.raises(ValueError):
        Tape(tmp_path, "../A7_T121")
    with pytest.raises(ValueError), Tape(ROOT, "A15_T510073").update():
        pytest.fail("historical root was writable")
    with Path(inv["channels"][0]["path"]).open("ab") as f:
        f.write(b"bad")
    with pytest.raises(ValueError):
        tape.aligned(inv)


def synthetic_map(folder, aligned, seconds=24):
    folder.mkdir()
    x = np.linspace(0, seconds, seconds * 100 + 1)
    np.save(folder / "tape_map.npy", np.asfortranarray(np.column_stack((x, x, x * 0, x * 0))))
    save(folder / "selection.json", [])
    save(folder / "evidence.json", {"working": str(folder.resolve())})

    def spec(name):
        return {"file": name, "sha256": digest(folder / name)}

    plan = {
        "schema": 3,
        "methodology": "shared-tape-motion-v1",
        "kind": "shared_tape_map",
        "complete": True,
        "tape_level": True,
        "source_validation": "verified",
        "cleanup_version": "v2",
        "qualified": True,
        "selection_depends_on_output_channel": False,
        "inventory": aligned,
        "full_tape": True,
        "start_seconds": 0,
        "end_seconds": seconds,
        "map": dict(spec("tape_map.npy"), rows=len(x)),
        "selection": spec("selection.json"),
        "evidence": spec("evidence.json"),
    }
    save(folder / "plan.json", plan)
    return plan["map"]["sha256"]


@pytest.mark.parametrize("early_cleanup", [False, True])
def test_dsp_replay_delivery_and_portability(tmp_path, monkeypatch, early_cleanup):
    tape, inv = pilot(tmp_path)
    work = tmp_path / "work"
    aligned = tape.aligned(inv)
    denoise(tape, work, inv, workers=2)
    denoise(tape, work, inv)
    interrupted = work / "crosstalk_removed" / tape.name / "CH02"
    save(interrupted / "crosstalk.json", {"status": "running"})
    crosstalk(tape, work, inv, aligned, workers=2)
    assert list(interrupted.parent.glob(".interrupted-*/CH02/crosstalk.json"))
    crosstalk(tape, work, inv, aligned)
    assert tape.direction(2) is None
    sha = synthetic_map(work / "plan", aligned)
    tape.publish_flutter(work / "plan")
    shutil.rmtree(work / "plan")
    flutter(tape, work, aligned, None, workers=2)
    prefix = Path(tape.name) / "CH02"
    post = work / "defluttered_shared" / prefix / "deflutter.wav"
    np.testing.assert_allclose(
        sf.read(post)[0], sf.read(work / "crosstalk_removed" / prefix / "crosstalk.wav")[0], atol=1e-6
    )
    if early_cleanup:
        from pipeline_status import Job
        from tape_finalize import reclaim_restoration, restoration_journal
        from processing_files import stage_receipts
        from mission_evidence import channel_receipts

        with stage_receipts(tape, work, "flutter"):
            pass
        job = Job(tape.processing, tape.name, "flutter")
        den = work / "denoised" / prefix / "CH02.wav"
        cross = interrupted / "crosstalk.wav"
        contents = post.read_bytes()
        post.write_bytes(contents + b"changed")
        with pytest.raises(ValueError, match="Changed restoration"):
            reclaim_restoration(tape, work, job)
        assert den.exists() and cross.exists() and not restoration_journal(tape).exists()
        post.write_bytes(contents)
        original_unlink = Path.unlink

        def fail_second(path, *args, **kwargs):
            if path == cross:
                raise PermissionError("busy")
            return original_unlink(path, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(Path, "unlink", fail_second)
            with pytest.raises(PermissionError):
                reclaim_restoration(tape, work, job)
        assert not den.exists() and cross.exists()
        from tape_finalize import resume_restoration_cleanup

        resume_restoration_cleanup(tape, work, job)
        assert not cross.exists() and post.exists()
        resume_restoration_cleanup(tape, work, job)
        sources = {r["archived_wav"]: r for r in rows(tape.path / "originals.tsv")}
        plan = read(tape.path / "flutter/plan.json")
        post.unlink()
        assert not channel_receipts(tape, work, [2], sources, plan)
        post.write_bytes(contents)
    tape.channel(
        2,
        "transcript",
        {
            "identity": {
                "key": f"tape/{tape.name}/CH02",
                "sample_rate": 8000,
                "canonical_origin_s": 0.0,
                "map_sha256": sha,
                "content_sha256": digest(post),
            },
            "settings": {},
            "state": {"chunks": 1, "aligned_chunks": 1},
            "segments": [{"sf": 8000, "ef": 16000, "text": "Test"}],
        },
    )
    solution = work / "solution"
    solution.mkdir()
    np.savez_compressed(
        solution / "timing_map.npz",
        input_seconds=[0.0, 24.0],
        output_seconds=[0.0, 24.0],
        recorded_speed_ratio=[1.0, 1.0],
    )
    save(
        solution / "curve.json",
        {
            "anchors": [{"t": 0}],
            "output_duration_seconds": 24.0,
            "chosen_validation": {},
            "support": {},
            "kernel_sigma_seconds": 10.0,
        },
    )
    save(
        solution / "plan.json",
        {
            "schema": 2,
            "tape": tape.name,
            "method": "fixture",
            "status": "complete",
            "input_stage": "defluttered",
            "complete_defluttered_coverage": True,
            "input_duration_seconds": 24.0,
            "origin_filename_seconds": inv["origin_filename_seconds"],
            "references": [],
            "targets": [dict(aligned["channels"][0], flutter_map_sha256=sha)],
            "get_placement": {
                "rule": "test",
                "segments": [{"tape_start_s": 0, "tape_end_s": 24, "get_equals_output_plus_s": 100}],
            },
            "artifacts": {n: digest(solution / n) for n in ["curve.json", "timing_map.npz"]},
        },
    )
    heads = work / "heads.json"
    save(
        heads,
        {
            "tape": tape.name,
            "anchors": "measured",
            "late_row_gap_s": 1.38,
            "timecode_channel": 2,
            "channels": {"2": {"knots": [[0.0, 0.0], [24.0, 0.0]]}},
        },
    )
    tape.publish_timing(solution, heads)
    save(
        work / (tape.name + ".json"),
        {
            "version": "channelid-shared-v2",
            "shared": {"grouping": "tape"},
            "tape": tape.name,
            "head": "HR2U",
            "channels": {
                "2": {
                    "source_filename": Path(inv["channels"][0]["path"]).name,
                    "delivered_label": "MD",
                    "true_channel": 3,
                    "true_label": "MD",
                    "confidence": "high",
                    "posterior": 1.0,
                }
            },
        },
    )
    tape.mapping(work)
    shutil.rmtree(solution)
    (tmp_path / "meta").rename(tmp_path / "moved")
    tape = Tape(tmp_path / "moved", tape.name)
    from processing_files import stage_receipts
    for attempt in range(2):
        with stage_receipts(tape, work, "retime"):
            # The local process pool and a serial resume must share the
            # same selected map, channel receipts and transcript placement.
            retime(tape, work, workers=2 if attempt == 0 else 1)
            assert float(rows(work / "retimed" / prefix / "timed_transcript.tsv")[0]["get_start_s"]) == 101.0
        assert {p.suffix for p in (work / "retimed").rglob("*") if p.is_file()} == {".wav"}
        from mission_evidence import channel_receipts

        originals = {r["archived_wav"]: r for r in rows(tape.path / "originals.tsv")}
        if early_cleanup and attempt == 0:
            from batch_scratch import transfer

            scratch = tmp_path / "scratch"
            transfer(tape, work, scratch, "save-flutter", 0)
            transfer(tape, work, scratch, "save-retime", 0)
            assert not list((work / "retimed").rglob("*.wav"))
            cold = channel_receipts(tape, work, [2], originals, read(tape.path / "flutter/plan.json"),
                                    cold=["retime"])
            assert cold["retime"] == [2]
            transfer(tape, work, scratch, "fetch-retime", 0)
            assert not (scratch / tape.name / "final").exists()
        stages = channel_receipts(tape, work, [2], originals, read(tape.path / "flutter/plan.json"))
        assert stages == {s: [2] for s in ("denoise", "crosstalk", "flutter", "transcribe", "retime")}
        with stage_receipts(tape, work, "deliver", tmp_path / "final"):
            deliver(tape, work, tmp_path / "final")
        final = tmp_path / "final"
        assert {p.suffix for p in final.rglob("*") if p.is_file()} == {".wav", ".tsv", ".xlsx", ".md"}
        for name in ("G8_tape_channel_key.xlsx", "tape_channel_key.tsv", "tape_summary.tsv"):
            assert (final / name).read_bytes() == (tape.base / "shared" / name).read_bytes()
        assert "000:01:40 to 000:02:04" in (final / tape.name / "summary.md").read_text()
    work.rename(tmp_path / "offline")
    from tape_metadata import archive
    import final_storage

    working = tmp_path / "working" / "final"
    if early_cleanup:
        monkeypatch.setattr(final_storage, "working_root", lambda destination: working)

    for _ in range(2):
        with stage_receipts(tape, work, "archive", tmp_path / "final"):
            archive(tape, tmp_path / "Hansen-Audio-G8_T42.zip", tmp_path / "final", tmp_path / "archive")
    archived = tmp_path / "archive/Gemini_08_30-Track"
    assert (archived / "metadata/Gemini_08/tapes/G8_T42/archive.json").is_file()
    assert not (archived / "originals").exists()
    receipt = read(archived / "metadata/Gemini_08/tapes/G8_T42/archive.json")
    assert receipt["original_sha256"] == digest(tmp_path / "Hansen-Audio-G8_T42.zip")
    package = archived / "final/G8_T42.zip"
    folder = (working if early_cleanup else archived / "final") / tape.name
    if early_cleanup:
        assert not (archived / "final/G8_T42").exists()
        with zipfile.ZipFile(package) as z:
            assert set(z.namelist()) == {"G8_T42/" + k for k in final_storage.files(receipt)}
            assert all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist())
            assert z.testzip() is None
        assert (folder / "CH02/normalization.json").is_file()
    else:
        assert not package.exists()
    assert (folder / "CH02/timed_transcript.tsv").is_file()
    assert (folder / "summary.md").is_file()
    assert (archived / "metadata/Gemini_08/tapes/G8_T42/delivery/CH02/normalization.json").is_file()
    (tmp_path / "offline").rename(work)
    import one_tape

    def command(stage):
        monkeypatch.setattr(sys, "argv", [
            "one_tape.py", stage, "--zip", str(tmp_path / "Hansen-Audio-G8_T42.zip"),
            "--metadata-root", str(tape.base.parent), "--work", str(work),
            "--final", str(final), "--archive-root", str(tmp_path / "archive")])
        one_tape.main()

    other = work / "retimed/G8_T43/CH02/retimed.wav"
    put(other, b"another tape")
    cache = final / prefix / "audition.pkf"
    put(cache, b"keep")
    local = list(work.glob("*/G8_T42/**/*.wav")) + list(final.rglob("*.wav"))
    assert len(local) == (4 if early_cleanup else 6)
    with monkeypatch.context() as scheduled:
        scheduled.setenv("AIRT_MISSION_STAGE", "archive")
        # The CLI sets these in its worker process. Restore them after
        # this in-process invocation so unrelated transfer tests stay local.
        scheduled.setenv("AIRT_MISSION_JOBS", str(tape.processing / "jobs"))
        scheduled.setenv("AIRT_MISSION_TAPE", tape.name)
        command("archive")
    assert (tape.processing / "jobs" / tape.name / "cleanup.json").is_file()
    assert all(p.exists() for p in local)
    for name in ("tape_summary.tsv", "G8_tape_channel_key.xlsx", "tape_channel_key.tsv"):
        assert (archived / "final" / name).read_bytes() == (final / name).read_bytes()
    audio = post.read_bytes()
    post.write_bytes(b"changed")
    with pytest.raises(SystemExit):
        command("finalize")
    assert all(p.exists() for p in local)
    post.write_bytes(audio)
    if early_cleanup:
        assert read(final_storage.local_index(tape)) == read(
            archived / "metadata/Gemini_08/tapes/G8_T42/final_zip.json")
        retained = tape.receipts("final") / "CH02/normalization.json"
        previous = retained.read_bytes()
        retained.write_bytes(b"changed")
        with pytest.raises(SystemExit):
            command("finalize")
        assert all(p.exists() for p in local)
        retained.write_bytes(previous)
        package_bytes = package.read_bytes()
        package.write_bytes(b"broken ZIP")
        with pytest.raises(SystemExit):
            command("finalize")
        assert all(p.exists() for p in local)
        package.write_bytes(package_bytes)
    delivery = next((folder / "CH02").glob("*.wav"))
    payload = delivery.read_bytes()
    delivery.write_bytes(b"corrupt")
    with pytest.raises(SystemExit):
        command("finalize")
    assert all(p.exists() for p in local)
    delivery.write_bytes(payload)
    unlink = Path.unlink

    def interrupt(path, *args, **kwargs):
        if path == post:
            raise PermissionError("open file")
        return unlink(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", interrupt)
        with pytest.raises(SystemExit):
            command("finalize")
    assert post.exists() and not all(p.exists() for p in local)
    command("resume")
    command("run")
    assert not any(p.exists() for p in local)
    assert list((final / tape.name).rglob("*.*")) == [cache]
    assert other.read_bytes() == b"another tape"
    assert (tmp_path / "Hansen-Audio-G8_T42.zip").is_file()
    assert not (archived / "originals").exists()
    assert delivery.read_bytes() == payload
    assert rows(tape.base / "tapes.tsv")[0]["status"] == "Delivered"
    assert tape.timing()[0]["method"] == "fixture"
    assert tape.flutter()[2].shape == (2401, 4)
    for file in tape.base.rglob("*"):
        if file.is_file():
            assert file.stat().st_nlink == 1
            if file.suffix in (".json", ".tsv", ".md"):
                assert b"\r" not in file.read_bytes()
                assert str(tmp_path).replace("\\", "\\\\") not in file.read_text(encoding="utf8")
    (tape.path / "flutter/tape_map.npy").write_bytes(b"bad")
    with pytest.raises(ValueError):
        tape.flutter()


def test_sg_and_row_measurements(tmp_path):
    import tape_sg
    from head_rows import row_plan
    from sg_inputs import words_from_rows

    tape = Tape(tmp_path / "meta", "A7_T30")
    rng = np.random.default_rng(6)
    ts = np.arange(0, 5400, 0.75)
    names = rng.choice(
        [
            "roger",
            "copy",
            "reactor",
            "power",
            "flight",
            "landing",
            "control",
            "vehicle",
            "station",
            "houston",
            "helium",
            "pressure",
            "engine",
            "mission",
            "orbit",
            "range",
            "vector",
            "guidance",
            "read",
            "crew",
            "oxygen",
            "cabin",
            "radio",
            "antenna",
            "signal",
            "radar",
            "ground",
            "proceed",
            "go",
            "abort",
        ],
        len(ts),
    )
    channels = []
    for ch, shift in [(2, 0.0), (4, 1.38)]:
        items = [
            {"w": str(name), "sf": round((time + shift) * 8000), "p": 1.0, "ap": 1.0}
            for name, time in zip(names, ts)
        ]
        segments = [{"sf": 0, "flags": ["aligned"], "words": items}]
        tape.channel(
            ch,
            "transcript",
            {
                "identity": {
                    "key": f"tape/{tape.name}/CH{ch:02d}",
                    "content_sha256": str(ch),
                    "map_sha256": "common",
                    "sample_rate": 8000,
                    "canonical_origin_s": 0.0,
                },
                "segments": segments,
                "state": {"chunks": 1, "aligned_chunks": 1},
            },
        )
        review = tmp_path / f"review{ch}.json"
        save(
            review,
            {
                "map_sha256": "common",
                "plan_sha256": "plan",
                "audio": {"deflutter": {"sha256": str(ch)}},
                "source": {"absolute_start": 100.0, "start_seconds": 0.0, "channel": ch},
            },
        )
        channels.append(
            {
                "channel": ch,
                "review_path": str(review),
                "review_sha256": digest(review),
                "origin_s": 0.0,
                "duration_s": 5402.0,
                "wav": str(review),
                "problem": None,
            }
        )
        if ch == 2:
            words = words_from_rows(segments, 8000)
    ref = tmp_path / "reference"
    ref.mkdir()
    np.savez_compressed(
        ref / "reference.npz",
        tok=words.tok,
        s=words.s,
        src=np.zeros(len(words), int),
        seg=np.zeros(len(words), int),
        get=words.s + 300.0,
        p=words.p,
        aligned=words.aligned,
    )
    save(
        ref / "manifest.json",
        {
            "mission": "Apollo_07",
            "source": "synthetic",
            "edition": "fixture",
            "status": "complete",
            "segments": [{"kind": "nara", "source": "fixture", "key": "one"}],
            "reference_sha256": digest(ref / "reference.npz"),
        },
    )
    root = tmp_path / "timing"
    stage, anchors = tape_sg.prepare(
        tape,
        root,
        channels,
        ref,
        {"tape": tape.name, "rate": 1.0, "get_at_zero_s": 298.0, "source": "synthetic"},
    )
    fit = tape_sg.fit(stage, tape, root, anchors)
    measured = row_plan(tape.name, [2, 4], 5402.0, root=root, maps_root=tmp_path, selected_anchors=anchors)
    assert measured["channels"]["4"]["knots"][0][1] == pytest.approx(1.38, abs=0.01)
    assert measured["channels"]["2"]["knots"][0][1] == 0
    tape.publish_timing(fit, anchors=anchors)
    save(tmp_path / "heads.json", measured)
    tape.attach_rows(tmp_path / "heads.json")
    assert tape.timing()[0]["get_placement"]["segments"][0]["get_equals_output_plus_s"] == pytest.approx(
        300.0, abs=0.1
    )


def test_selected_channel_evidence(tmp_path):
    import channelid_shared

    tape, inv = pilot(tmp_path)
    filename = Path(inv["channels"][0]["path"]).name
    tape.channel(2, "flutter", {"source": {"path": filename}})
    tape.channel(
        2, "transcript", {"identity": {"content_sha256": "input"}, "state": {"sha256": "transcript"}}
    )
    evidence = {
        "head": "HR2U",
        "recorder": "test",
        "version": "test",
        "settings": {},
        "channels": {"2": {"words": 10, "own_words": 8}},
        "anchors": {"channel": None, "hits": 0, "share": 0, "hourly": [], "ranking": []},
        "provenance": {
            "2": {"source_filename": filename, "content_sha256": "input", "transcript_sha256": "transcript"}
        },
    }
    source = tmp_path / "evidence.json"
    save(
        source,
        {
            "tape": tape.name,
            "layout": "reverse-30-irig01-annotation30-odd-early",
            "tracks": {
                str(i): {"label": f"LABEL{i}", "position": "test", "sheet": "test"} for i in range(1, 31)
            },
            "evidence": evidence,
            "assessments": {
                "2": {
                    "candidates": [{"channel": 29, "p": 0.99}],
                    "summary": "test",
                    "callsigns": [],
                    "evidence": [],
                }
            },
            "model": "fixture",
        },
    )
    channelid_shared.identify_selected(tape, tmp_path / "work", source)
    assert read(tape.path / "channel-map.json")["channels"]["2"]["true_label"] == "LABEL29"


def test_irig_priority_and_coverage():
    from one_tape import irig_order

    for start in (1, 2):
        channels = [{"channel": d} for d in range(30, start - 1, -1)]
        assert [r["channel"] for r in irig_order(channels)] == [
            30, *range(start, 4), 29, 28, *range(4, 28)
        ]


@pytest.mark.parametrize("hit,coverage,expected", [
    (30, "continuous", [30]),
    (1, "continuous", [30, 1]),
    (30, "partial", [30, 29, 28]),
    (3, "partial", [30, 1, 2, 3, 4, 5]),
    (None, "absent", [30, 1, 2, 3, 29, 28, *range(4, 28)]),
])
def test_adaptive_irig(monkeypatch, tmp_path, hit, coverage, expected):
    import one_tape

    monkeypatch.setattr(one_tape, "_decode", lambda row, *args: row["channel"])
    monkeypatch.setattr(one_tape, "irig_coverage", lambda ch, *args: coverage if ch == hit else "absent")
    items = [dict(channel=i, origin_s=0, duration_s=800) for i in range(1, 31)]
    assert list(one_tape.scan_irig(Tape(tmp_path, "A7_T121"), tmp_path, items)) == expected


def test_frame_clock_overrides_recorded_duration():
    from irig_motion import synchronize

    t = np.arange(0, 220, .005)
    ticks = np.arange(181.)
    at = 10 + ticks * 1.01 + np.maximum(0, ticks - 100) * .006
    speed = .01 * np.sin(2*np.pi*t*3)
    data, _, edges = synchronize(t, speed, np.ones(len(t), bool), at, ticks, 220.)
    assert edges["lead_rate"] == pytest.approx(1/1.01)
    assert edges["tail_rate"] == pytest.approx(1/1.016)
    np.testing.assert_allclose(np.interp(at, data[:, 0], data[:, 1]), ticks + 10/1.01, atol=1e-9)
    assert data[-1, 1] == pytest.approx(10/1.01 + 180 + (220-at[-1])/1.016)
    assert np.all(np.diff(data[:, 1]) > 0)
    with pytest.raises(ValueError, match="discontinuity"):
        synchronize(t, speed, np.ones(len(t), bool), at[[0, 120, 180]], ticks[[0, 120, 180]], 220.)


def test_irig_render_changes_duration(tmp_path):
    from shared_render import render_shared_channel
    from shared_tape import load_tape_plan

    tape, inv = pilot(tmp_path)
    work = tmp_path / "work"
    aligned = tape.aligned(inv)
    denoise(tape, work, inv)
    crosstalk(tape, work, inv, aligned)
    folder = work / "shorter"
    synthetic_map(folder, aligned)
    path = folder / "plan.json"
    plan = read(path)
    array = np.load(folder / "tape_map.npy")
    array[:, 1] *= .98
    array[:, 2] = -.02
    array[:, 3] = 1.
    np.save(folder / "tape_map.npy", array)
    plan["qualification_method"] = "irig-b-frame-anchored-v2"
    plan["map"].update(frame_anchored=True, duration_anchored=False,
                       output_duration_seconds=24*.98, sha256=digest(folder / "tape_map.npy"))
    put(path, json.dumps(plan).encode(), replace=True)
    result = render_shared_channel(path, 2, work / "crosstalk_removed" / tape.name / "CH02", work / "synced")
    assert result["irig_frame_anchored"]
    assert result["frames"] == sf.info(work / "synced/deflutter.wav").frames == 188160
    assert result["input_frames"] == 192000
    plan.pop("qualification_method")
    put(path, json.dumps(plan).encode(), replace=True)
    with pytest.raises(ValueError, match="endpoint anchoring"):
        load_tape_plan(path)


def test_cli_workspace_recovery(tmp_path, monkeypatch):
    import one_tape as runner
    from mission_sources import tape_sources

    tape, inv = pilot(tmp_path)
    work = tmp_path / "work"
    archive = tmp_path / f"Hansen-Audio-{tape.name}.zip"
    shutil.rmtree(work)
    # Re-ingest from the actual ZIP. Reuse only the measured registration.
    def invoke(stage):
        monkeypatch.setattr(sys, "argv", ["one_tape.py", stage, "--zip", str(archive),
                                          "--work", str(work), "--metadata-root", str(tmp_path / "meta")])
        runner.main()
        assert all(p.suffix == ".wav" for p in work.rglob("*") if p.is_file())

    invoke("ingest")
    aligned = tape.aligned(inventory(work / "orig_concatenated" / tape.name))
    synthetic_map(tmp_path / "selected", aligned)
    tape.publish_flutter(tmp_path / "selected")
    invoke("denoise")
    interrupted = work / "crosstalk_removed" / tape.name / "CH02"
    save(interrupted / "crosstalk.json", {"status": "running"})
    invoke("crosstalk")
    invoke("flutter")
    reviews = tape.processing / "receipts/defluttered_shared"
    assert len(tape_sources(work, review_root=reviews)) == 1
    wav = work / "defluttered_shared" / tape.name / "CH02/deflutter.wav"
    checksum = digest(wav)
    def hold(*args):
        raise ValueError("test hold at ASR")
    monkeypatch.setattr(runner, "transcribe", hold)
    for stage in ("run", "resume", "resume"):
        if stage == "run":
            wav.unlink()
        with pytest.raises(SystemExit) as error:
            invoke(stage)
        assert error.value.code == 2
        assert "test hold at ASR" in (tape.processing / "jobs" / tape.name / "status.json").read_text()
        assert digest(wav) == checksum
        assert all(p.suffix == ".wav" for p in work.rglob("*") if p.is_file())
        assert not list(tape.processing.rglob("*.wav"))
        if stage == "run":
            work = tmp_path / "other"
            wav = work / "defluttered_shared" / tape.name / "CH02/deflutter.wav"
    with wav.open("ab") as out:
        out.write(b"bad")
    with pytest.raises(SystemExit):
        invoke("resume")
    assert "test hold at ASR" not in (tape.processing / "jobs" / tape.name / "status.json").read_text()
