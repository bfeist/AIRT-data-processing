import json
import sys
from pathlib import Path

import pytest
from rich.console import Console

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
from dashboard import Monitor, measure
from pipeline_status import Job


def test_stage_heartbeat_and_hold(tmp_path):
    monitor = Monitor([tmp_path], [], tmp_path, tmp_path)
    status = Job(tmp_path, "A7_T119")
    with pytest.raises(ValueError), status.monitor("01 ingest"):
        status.progress(10, 20, "CH12")
        jobs, _, _ = monitor.snapshot(0)
        job, = jobs
        job["updated"] = job["since"] + 100
        assert measure(job, job["updated"]) == ("running", 100, 360, 100)
        assert measure(job, job["updated"] + 50)[0] == "stale"
        raise ValueError("overlapping fragment")
    console = Console(width=100)
    with console.capture() as result:
        console.print(monitor.display(100))
    assert "overlapping fragment" in result.get()
    assert "none reporting" in result.get()


def test_cluster_workers_and_asr_progress(tmp_path):
    import time

    status = Job(tmp_path, "A7_T119")
    cluster = tmp_path / "cluster.json"
    cluster.write_text(json.dumps(dict(run_id="test", updated=time.time(), complete=0,
        limits=dict(windows=6, genus=6), jobs={"A7_T120/CH02": dict(host="genus", status="running")})))
    monitor = Monitor([tmp_path], [cluster], tmp_path, tmp_path)
    with status.monitor("06 ASR"):
        folder = tmp_path / "asr_sessions/sessions/test"
        folder.mkdir(parents=True)
        (folder / "session.json").write_text(json.dumps(dict(started_ns=time.time_ns(),
            scope=dict(tape=["A7_T119"]), pending_channel_hours=25)))
        (folder / "progress.jsonl").write_bytes(b'{"done_hours":5,"group":0}\n{"done')
        jobs, _, warnings = monitor.snapshot(time.time())
        assert not warnings
        assert jobs[0]["done"] == 5
        assert jobs[1]["hosts"]["genus"] == dict(active=1, limit=6)
        console = Console(width=130)
        with console.capture() as result:
            console.print(monitor.display(130))
        assert "genus 1/6" in result.get()
        assert "5/25 ch-h" in result.get()


def test_only_monitored_tapes_count(tmp_path):
    for name, content in [("Apollo_15", "A15_T1\tDelivered\nA15_T2\tImages only\n"),
                          ("Apollo_07", "A7_T119\tPartial\nA7_T120\tDelivered\n")]:
        folder = tmp_path / name
        folder.mkdir()
        (folder / "tapes.tsv").write_bytes(("tape\tstatus\n" + content).encode())
    monitor = Monitor([tmp_path], [], tmp_path, tmp_path)
    assert monitor.snapshot(0)[1] == []
    with Job(tmp_path, "A7_T119").monitor("01 ingest"):
        assert monitor.snapshot(0)[1] == [("Apollo_07", 1, 0, 0)]

def test_done_uses_published_zip_and_handles_offline_archive(tmp_path):
    from zipfile import ZipFile

    base = tmp_path / "Apollo_07"
    base.mkdir()
    (base / "tapes.tsv").write_bytes(b"tape\tstatus\nA7_T119\tDelivered\n")
    archive = tmp_path / "archive"
    monitor = Monitor([tmp_path], [], tmp_path, archive)
    with Job(tmp_path, "A7_T119").monitor("08 deliver"):
        assert monitor.snapshot(0)[1][0][2] == "?"
        final = archive / "Apollo_07_30-Track/final"
        final.mkdir(parents=True)
        (final / "A7_T119.zip").write_bytes(b"partial")
        (final / "A7_tape_channel_key.xlsx").touch()
        assert monitor.snapshot(31)[1][0][2] == 0
        with ZipFile(final / "A7_T119.zip", "w") as z:
            z.writestr("A7_T119/CH01/audio.wav", bytes(100))
        assert monitor.snapshot(62)[1][0][2] == 1
        assert monitor.archive.tapes == {"Apollo_07": {"A7_T119"}}
        (final / "A7_T119.zip").unlink()
        channel = final / "A7_T119/CH02"
        channel.mkdir(parents=True)
        (channel / "audio.wav").write_bytes(bytes(100))
        assert monitor.snapshot(93)[1][0][2] == 0
        (channel.parent / "channels.tsv").write_bytes(b"final_wav\nA7_T119/CH02/audio.wav\n")
        assert monitor.snapshot(124)[1][0][2] == 1
        (channel / "audio.wav").unlink()
        assert monitor.snapshot(155)[1][0][2] == 0


def test_mixed_workers_and_committed_frames(tmp_path):
    first, second = Job(tmp_path, "A7_T121"), Job(tmp_path, "A7_T122")
    monitor = Monitor([tmp_path], [], tmp_path, tmp_path)
    checkpoint = tmp_path / "checkpoints/A7_T122/CH02/checkpoint.json"
    checkpoint.parent.mkdir(parents=True)
    checkpoint.write_bytes(b'{"cursor": 40}')
    with first.monitor("02 align"), second.monitor("03 denoise"):
        second.publish(total=2, hosts={first.host: dict(active=2, limit=2)}, assigned={"CH02": 100})
        job = next(j for j in monitor.snapshot(0)[0] if j["tape"] == "A7_T122")
        assert job["done"] == 0.4
        console = Console(width=120)
        with console.capture() as result:
            console.print(monitor.display())
        assert "3/3" in result.get()


def test_serial_denoise_scan_and_render(tmp_path):
    from dashboard_progress import enrich_progress

    job = Job(tmp_path, "A7_T106", "denoise")
    job.audio_root = tmp_path / "audio"
    job.stage("03 denoise")
    scan = tmp_path / "hints/A7_T106/CH02/cleanup.partial"
    scan.parent.mkdir(parents=True)
    scan.write_bytes(b'{"start_frame": 0, "end_frame": 480000}\n{"start_frame": 240')
    for _ in job.track([{"frames": 960000}], lambda r: "CH02", denoise=True):
        progress = json.loads(job.path.read_bytes())
        enrich_progress(tmp_path, progress)
        assert progress["done"] == 0 and progress["detail"] == "CH02 scan 25.0%"
        checkpoint = job.audio_root / ".denoise-staging/A7_T106/CH02/checkpoint.json"
        checkpoint.parent.mkdir(parents=True)
        checkpoint.write_bytes(b'{"cursor": 240000}')
        with checkpoint.with_name("unity.wav").open("wb") as wav:
            wav.truncate(56 + 4 * 480000)
        progress = json.loads(job.path.read_bytes())
        enrich_progress(tmp_path, progress)
        assert progress["done"] == .5 and progress["detail"] == "CH02 render 50.0%"
        assert progress["scans"] == {}
    assert job.state["done"] == 1 and not job.state["assigned"]


def test_older_serial_worker_frame_count_from_ingest(tmp_path):
    from dashboard_progress import enrich_progress

    receipt = tmp_path / "receipts/orig_concatenated/A7_T107/ingest.json"
    receipt.parent.mkdir(parents=True)
    receipt.write_bytes(b'{"outputs":{"A7_T107_CH2_MD.wav":{"sources":[{"frames":400},{"frames":600}]}}}')
    checkpoint = tmp_path / "checkpoints/A7_T107/CH02/checkpoint.json"
    checkpoint.parent.mkdir(parents=True)
    checkpoint.write_bytes(b'{"cursor": 400}')
    progress = dict(tape="A7_T107", channel_hosts={"CH02": "Proprius"}, done=0,
                    status="running", stage="03 denoise", assigned={})
    enrich_progress(tmp_path, progress)
    assert progress["done"] == .4 and progress["detail"] == "CH02 render 40.0%"


def test_discover_offline_tapes_and_ignore_legacy_duplicates(tmp_path):
    metadata = tmp_path / "metadata"
    audio = tmp_path / "offline"
    for name in ("A7_T119", "A7_T121"):
        job = Job(metadata / "_processing/Apollo_07", name)
        job.audio_root = audio
        with job.monitor("04 crosstalk"):
            job.progress(29, 29, "verified")
    assert not audio.exists()
    jobs, _, _ = Monitor([], [], metadata, tmp_path).snapshot(0)
    assert sorted(j["tape"] for j in jobs) == ["A7_T119", "A7_T121"]
    with Job(audio, "A7_T121").monitor("old"):
        jobs, _, _ = Monitor([audio], [], metadata, tmp_path).snapshot(0)
        assert len(jobs) == 2 and all(j["stage"] == "04 crosstalk" for j in jobs)
