"""Isolated one-tape recovery and optional live SSH checks."""
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

import pytest
from test_tape_metadata import pilot, synthetic_map, digest, read, rows
import one_tape
from pipeline_status import Job
import genus_census as genus


def inventory(root):
    return {p.relative_to(root).as_posix(): (p.stat().st_size, digest(p))
            for p in root.rglob("*") if p.is_file()}


def report(root):
    for name in ("work", "meta"):
        files = inventory(root / name)
        print(name, len(files), sum(size for size, _ in files.values()))
        if name == "meta":
            assert not any(p.endswith(".wav") for p in files)


@pytest.mark.skipif(os.getenv("AIRT_TEST_GENUS") != "1", reason="opt-in real SSH transfer")
def test_live_worker(tmp_path, monkeypatch):
    tape, _ = pilot(tmp_path, "G8_T" + str(uuid.uuid4().int % 10**12))
    work = tmp_path / "work"
    invoke(monkeypatch, tmp_path, tape, "irig-scan")
    assert read(tape.path / "irig/original/CH02.json")["strict"] == 0
    report(tmp_path)
    status = Job(tape.processing, tape.name + "-census")
    from dashboard import Monitor
    view = Monitor([], [], tmp_path / "meta", tmp_path / "offline")
    run = subprocess.run
    transfers = []

    def interrupt(cmd, **kwargs):
        result = run(cmd, **kwargs)
        if cmd[0] == "scp":
            transfers.append(cmd[-1])
            if len(transfers) == 1:
                print("interrupted", cmd[-1])
                raise InterruptedError("before rename")
            if len(transfers) == 4:
                jobs, _, _ = view.snapshot(time.time())
                assert any(j["stage"] == "05 Genus census" and j["hosts"]["Genus"]["active"] == 1
                           for j in jobs)
                with (Path(cmd[-1]) / "result.json").open("ab") as out:
                    out.write(b" ")
        return result

    monkeypatch.setattr(subprocess, "run", interrupt)
    with pytest.raises(InterruptedError), status.monitor("genus-census"):
        genus.coordinate(tape, work, status, 1)
    assert read(status.path)["status"] == "held"
    report(tmp_path)
    with pytest.raises(ValueError, match="transfer changed"), status.monitor("genus-census"):
        genus.coordinate(tape, work, status, 1)
    assert not list((tape.processing / "census").rglob("result.json"))
    with status.monitor("genus-census"):
        genus.coordinate(tape, work, status, 1)
    assert transfers.count(transfers[0]) == 2
    folder, _ = tape.census(tape.audio(work, "orig_concatenated"))
    remote = genus.remote_directory(tape, folder)
    assert not subprocess.check_output([
        "ssh", "-o", "BatchMode=yes", genus.detection.GENUS["ssh"],
        f"cd {remote} && test -f request.json && find staged -name 'CH??.wav'",
    ])
    print(transfers)
    result, = (tape.processing / "census").rglob("result.json")
    execution = read(result)["execution"]
    print(execution)
    assert execution["host"] == "genus" and execution["input_mode"] == "ssd"
    before = inventory(tape.processing / "census")
    monkeypatch.setattr(genus, "transfer", lambda *a: pytest.fail("unexpected transfer"))
    genus.coordinate(tape, work, status, 1)
    assert inventory(tape.processing / "census") == before
    report(tmp_path)
    with result.open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(ValueError):
        genus.coordinate(tape, work, status, 1)


CLI = Path(one_tape.__file__).resolve()


def fixture(root, name="G8_T42", seconds=24):
    root.mkdir(exist_ok=True)
    tape, inv = pilot(root, name, seconds)
    plan = root / name
    synthetic_map(plan, tape.aligned(inv), seconds)
    tape.publish_flutter(plan)
    return tape


def command(root, tape, stage):
    return [sys.executable, "-u", str(CLI), stage, tape.name, "--work", str(root / "work"),
            "--metadata-root", str(root / "meta"), "--through", "flutter"]


# Only the fixture child imports this module. Stop immediately after a real
# atomic replace, without depending on polling speed or touching the runtime.
HOOK = """
import os
from pathlib import Path
import time
replace = Path.replace
def after(self, target):
    result = replace(self, target)
    if Path(target).name == os.environ["STOP_AT"]:
        if "GATE" not in os.environ:
            os._exit(73)
        gate = Path(os.environ["GATE"])
        gate.touch()
        for _ in range(3000):
            if not gate.exists():
                break
            time.sleep(.02)
        else:
            os._exit(74)
    return result
Path.replace = after
"""


def child(root, tape, stage, stop="", gate=None):
    env = os.environ.copy()
    if stop:
        (root / "sitecustomize.py").write_text(HOOK, newline="\n")
        env.update(PYTHONPATH=str(root), STOP_AT=stop)
        if gate:
            env["GATE"] = str(gate)
    return subprocess.Popen(command(root, tape, stage), env=env)


def decisions(tape):
    folder = tape.path / "channels/CH02"
    return {name: {k: read(folder / (name + ".json"))[k] for k in keys}
            for name, keys in {"denoised": ("gain", "cleanup_log_sha256", "original_sha256"),
                               "crosstalk": ("direction", "variant", "applied_seconds"),
                               "flutter": ("map_sha256", "frames", "start_seconds")}.items()}


def test_hard_stops(tmp_path):
    clean, test = tmp_path / "clean", tmp_path / "test"
    baseline = fixture(clean, seconds=72)
    tape = fixture(test, seconds=72)
    report(test)
    assert child(clean, baseline, "run").wait(90) == 0
    # The only header fields supplied by the clean edition are creation times.
    for stamp in baseline.path.rglob("*.peak-date"):
        dest = tape.path / stamp.relative_to(baseline.path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(stamp.read_bytes())
    work = test / "work"
    assert child(test, tape, "run", "checkpoint.json").wait(90) == 73
    report(test)
    staging = tape.audio(work, ".denoise-staging") / "CH02"
    assert read(staging / "checkpoint.json")["cursor"] == 64 * 8000
    assert not (tape.audio(work, "denoised") / "CH02").exists()
    assert list((tape.processing / "denoise_marker").glob("*/" + tape.name))
    with (staging / "unity.wav").open("ab") as stream:
        stream.write(b"uncommitted")
    assert child(test, tape, "resume", "repeat-windows.json").wait(90) == 73
    report(test)
    wav = tape.audio(work, "denoised") / "CH02/CH02.wav"
    stamp = wav.stat().st_mtime_ns
    assert wav.with_name("denoised.json").exists()
    assert not list((tape.processing / "denoise_marker").glob("*/" + tape.name))
    assert child(test, tape, "resume").wait(90) == 0
    report(test)
    assert wav.stat().st_mtime_ns == stamp
    assert inventory(work) == inventory(clean / "work")
    assert all(p.endswith(".wav") for p in inventory(work))
    assert decisions(tape) == decisions(baseline)
    print(inventory(work))


def test_concurrent(tmp_path):
    from denoise_archive import MARKER
    first = fixture(tmp_path)
    second = fixture(tmp_path, "G8_T43")
    gate = tmp_path / "waiting"
    proc = child(tmp_path, first, "run", "checkpoint.json", gate)
    try:
        for _ in range(1500):
            if gate.exists() or proc.poll() is not None:
                break
            time.sleep(.02)
        assert gate.exists()
        marker = tmp_path / "work/denoised" / MARKER
        before = digest(marker)
        assert child(tmp_path, second, "run").wait(50) == 0
        assert digest(marker) == before
        assert list((first.processing / "denoise_marker").glob("*/" + first.name))
    finally:
        gate.unlink(missing_ok=True)
        proc.wait(90)
    assert proc.returncode == 0 and not marker.exists()
    assert {r["tape"] for r in rows(first.base / "tapes.tsv")} == {first.name, second.name}
    report(tmp_path)


def invoke(monkeypatch, root, tape, stage, *options):
    monkeypatch.setattr(sys, "argv", [str(CLI), stage, tape.name, "--work", str(root / "work"),
                                     "--metadata-root", str(root / "meta"), *map(str, options)])
    one_tape.main()


def test_diagnostics(tmp_path, monkeypatch):
    import numpy as np
    from irig_waveform import symbols

    seconds = 1020
    widths = symbols(np.arange(1234567, 1234567 + seconds)).reshape(-1, 1)
    t = np.arange(80)
    samples = ((.15 + .30 * (t < widths * 8)) * np.cos(2 * np.pi * t / 8)).ravel()
    tape, _ = pilot(tmp_path, seconds=seconds, samples=samples)
    work = tmp_path / "work"
    invoke(monkeypatch, tmp_path, tape, "irig-plan")
    report(tmp_path)
    before = inventory(work), inventory(tape.base)
    monkeypatch.setattr(genus, "coordinate", lambda *a: pytest.fail("IRIG started transfer"))
    invoke(monkeypatch, tmp_path, tape, "genus-census")
    assert not tape.diagnostics().exists()
    development = tmp_path / "dev"
    for i in range(2):
        invoke(monkeypatch, tmp_path, tape, "irig-plan", "--irig-diagnostics", "--development-root", development)
        assert before == (inventory(work), inventory(tape.base))
        files = inventory(tape.diagnostics(development))
        assert len(files) == 3 and sum(name.endswith(".wav") for name in files) == 2
        if i:
            assert files == previous
        previous = files
    report(tmp_path)
    print(files)

def test_space_and_offline_dashboard(tmp_path, monkeypatch, capsys):
    from types import SimpleNamespace
    import processing_files
    from dashboard import Monitor

    tape = fixture(tmp_path)
    work = tmp_path / "work"
    initial = inventory(tmp_path)
    probes = []
    free = 4 << 20

    def usage(path):
        probes.append(path)
        return SimpleNamespace(free=free)

    report(tmp_path)
    with monkeypatch.context() as m:
        m.setattr(processing_files.shutil, "disk_usage", usage)
        with pytest.raises(SystemExit):
            invoke(m, tmp_path, tape, "run", "--through", "flutter")
        message = capsys.readouterr().err
        assert "03 denoise" in message and str(work) in message and "available 4194304 bytes" in message
        assert "requires" in message and len(probes) == 1
        assert inventory(tmp_path) == initial
    print(message)
    report(tmp_path)
    invoke(monkeypatch, tmp_path, tape, "run", "--through", "flutter")
    before = inventory(work)
    with monkeypatch.context() as m:
        m.setattr(processing_files.shutil, "disk_usage", usage)
        invoke(m, tmp_path, tape, "resume", "--through", "flutter")
    assert inventory(work) == before
    from importlib import import_module
    options = tape.transcription(work)
    assert import_module("06_transcribe").main([
        "inventory", "--tape", tape.name,
        *(arg for name, path in options.items() for arg in ("--" + name, str(path)))
    ]) in (0, None)
    report(tmp_path)
    work.rename(tmp_path / "disconnected")
    jobs, _, _ = Monitor([], [], tmp_path / "meta", tmp_path / "absent").snapshot(time.time())
    assert jobs[0]["tape"] == tape.name and jobs[0]["status"] == "complete"


def test_unavailable_and_overlaps(tmp_path, monkeypatch, capsys):
    tape = fixture(tmp_path)
    work = tmp_path / "work"
    blocked = tmp_path / "file"
    blocked.touch()
    initial = inventory(tmp_path)
    for options, error in [
        (("--final", blocked / "out"), "available unknown"),
        (("--final", work / "denoised"), "separate"),
        (("--final", tmp_path / "meta"), "separate"),
        (("--development-root", work, "--irig-diagnostics"), "separate"),
        (("--metadata-root", work / "metadata"), "separate"),
        (("--work", "F:/Apollo_15_30-Track"), "read-only"),
    ]:
        with pytest.raises(SystemExit):
            invoke(monkeypatch, tmp_path, tape, "run", *options)
        assert error in capsys.readouterr().err
        assert inventory(tmp_path) == initial


def test_conflict_and_long_paths(tmp_path, monkeypatch):
    root = tmp_path
    tape = fixture(root)
    before = inventory(root)
    long = root / ("edition" * 40)
    with pytest.raises(SystemExit):
        invoke(monkeypatch, root, tape, "ingest", "--metadata-root", long)
    assert inventory(root) == before
    invoke(monkeypatch, root, tape, "ingest")
    receipt = tape.receipts("orig_concatenated") / "ingest.json"
    original = tape.audio(root / "work", "orig_concatenated")
    conflict = original / "ingest.json"
    unrelated = original / "notes.txt"
    conflict.write_bytes(b"conflict")
    unrelated.write_bytes(b"unrelated")
    before = inventory(root / "work"), digest(receipt)
    with pytest.raises(SystemExit):
        invoke(monkeypatch, root, tape, "resume", "--through", "flutter")
    assert before == (inventory(root / "work"), digest(receipt))

def test_separate_final_volume(tmp_path, monkeypatch, capsys):
    import tempfile
    import shutil

    tape = fixture(tmp_path)
    # On the processing station pytest scratch is C: and the checkout is F:.
    # Exercise a real volume boundary when available. Only simulate free space.
    with tempfile.TemporaryDirectory(dir=CLI.parents[2]) as alternate:
        final = Path(alternate)
        original = shutil.disk_usage
        devices = set()

        def budget(path):
            devices.add(path.stat().st_dev)
            info = original(path)
            return info._replace(free=1) if path == final else info

        if final.stat().st_dev == tmp_path.stat().st_dev:
            # On single-volume hosts check that all reservations share a probe.
            final = tmp_path / "final"
            final.mkdir()
            monkeypatch.setattr(shutil, "disk_usage", lambda p: original(p)._replace(free=1))
        else:
            monkeypatch.setattr(shutil, "disk_usage", budget)
        with pytest.raises(SystemExit):
            invoke(monkeypatch, tmp_path, tape, "run", "--final", final)
        message = capsys.readouterr().err
        assert "08 deliver" in message and str(final) in message and "available 1 bytes" in message
        assert not list(final.iterdir())
        if devices:
            assert len(devices) == 2
