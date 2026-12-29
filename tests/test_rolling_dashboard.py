"""Run directly with a destination to reproduce all simulated terminal previews."""
import io
import json
from pathlib import Path
import sys
import time

import pytest
from rich.cells import cell_len
from rich.console import Console

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import dashboard
from dashboard_stats import Health, forecast
from dashboard_view import Frame, Navigation, STAGES
from dashboard_telemetry import GIB, Samples

SIZES = [(120, 30), (160, 45), (200, 60), (240, 75)]
NOW = time.mktime((2026, 12, 10, 21, 42, 18, 0, 0, -1))


def test_denoise_uses_fresh_phase_deltas_and_accounts_for_prefetch():
    from dashboard_stats import DenoiseRates, stage_stats
    from dashboard_view import busy_slots

    metrics = DenoiseRates()

    def frame(t, stale=False):
        progress = dict(status="running", stage="03 denoise", total=4, done=1, since=NOW,
                        updated=NOW+t, completed_channels=["CH01"], unit="ch", baseline=1,
                        assigned=dict.fromkeys(["CH02", "CH03", "CH04"], 8000*6000),
                        channel_hosts=dict(CH02="Proprius", CH03="Genus", CH04="Genus"),
                        hosts=dict(Proprius=dict(active=1), Genus=dict(active=1)),
                        scans=dict(CH02=.5+t/600), renders={})
        job = dict(stage="denoise", tape="A7_T100", started=NOW, resources=dict(local=10, genus=1),
                   progress=progress)
        genus = dict(updated=NOW+t, stale=stale, denoise={
            "A7_T100/CH03": [NOW+t, "render", (3000+t*20)*8000],
            "A7_T100/CH04": [NOW-1, "render", 8000],
        })
        metrics.update(dict(active=[job], telemetry=dict(genus=genus)), NOW+t)
        assert progress["done"] == 1
        assert busy_slots(job, "local") == 1
        return stage_stats(job, NOW+t)

    assert frame(0)[2:] == ("warming up", None)
    rec, _, speed, eta = frame(60)
    assert rec["worker_rates"] == {"CH02": 10, "CH03": 20}
    assert rec["done"] == pytest.approx(1.7)
    assert "scan 60% (1) 10.0x" in rec["detail"]
    assert speed == "20.0x audio"
    assert eta == pytest.approx(90 + 600 + 300)
    assert frame(120, stale=True)[2:] == ("10.0x scan", None)


def test_genus_probe_reads_only_completed_scan_lines_and_prefers_checkpoint(tmp_path):
    from dashboard_genus import cursors

    directory = tmp_path / "job.abc"
    hint = directory / "hints/A7_T100/CH12/cleanup.partial"
    hint.parent.mkdir(parents=True)
    hint.write_bytes(b'{"start_frame":240000}\n{"start_f')
    assert cursors(tmp_path)["A7_T100/CH12"][1:] == ("scan", 480000)
    checkpoint = directory / "work/A7_T100/CH12/checkpoint.json"
    checkpoint.parent.mkdir(parents=True)
    checkpoint.write_bytes(b'{"cursor":123456}')
    assert cursors(tmp_path)["A7_T100/CH12"][1:] == ("render", 123456)


def sample():
    keys = ["A7_T" + str(i) for i in (89, 94, 98, 100, 101, 102, 104, 110, 111, 112, 113, 114, 119, 120, 121, 122)]
    tapes = {k: dict(state="waiting", done=[], bypass=[], started=False, delivered=False, source=True,
                     recorder=f"{i%2+1}U", channels=[], size=26*GIB, duration=13200, source_hours=106.3, source_path=f"M:/{k}.zip",
                     reason="Ingest slot occupied", summary=dict(survey="unknown")) for i, k in enumerate(keys)}
    active, events, history = [], [], []
    limits = dict(local=6, genus=6, gpu=1, hgx=2, disk=4, transfers=2, ingest=1, archive=1)
    used = dict.fromkeys(limits, 0)
    for k, stage, elapsed, done, total, unit, detail, resources in (
        (89, "denoise", 14120, 18, 29, "ch", "CH19 CH20 CH21 CH26 CH27 CH28", dict(local=3, genus=4, disk=1)),
        (89, "genus-census", 13652, 346, 488, "blocks", "CH24 block 16", dict(genus=2, disk=1)),
        (119, "transcribe", 7129, 72, 113, "ch-h", "GPU group 8 complete CH22", dict(gpu=1)),
        (94, "mapping", 624, 18, 29, "ch", "CH19 CH20", dict(local=2, hgx=2)),
        (98, "align", 515, 9, 29, "ch", "CH10", dict(local=1)),
        (121, "archive", 386, 18, 29, "files", "Verifying delivery", dict(archive=1, disk=1)),
        (100, "ingest", 186, 15, 29, "ch", "CH16", dict(ingest=1, disk=1)),
    ):
        tape = f"A7_T{k}"
        for key, n in resources.items():
            used[key] += n
        item = tapes[tape]
        item.update(state="active", started=True, reason=stage, channels=list(range(1, 30)) if k != 100 else [])
        if stage != "genus-census":
            item["done"] = list(STAGES)[:list(STAGES).index(stage)]
            if k in (89, 119):
                item["summary"] = dict(survey="missing", candidates="A7_T121")
            elif k != 100:
                item.update(bypass=["genus-census", "companion"])
                item["done"] = [s for s in item["done"] if s not in item["bypass"]]
                item["summary"] = dict(survey="detected", coverage=99.37, candidates="A7_T120", estimated="A7_T120 900")
            if k in (94, 121):
                item["summary"].update(verification="verified", authority="native", verified_span_s=13012)
        progress = dict(done=done, total=total, unit=unit, updated=NOW-2, since=NOW-elapsed, detail=detail,
                        status="running", stage=stage, channel_hosts={"CH19": "Proprius", "CH27": "Genus"})
        if k == 94:
            progress.update(stage="10 assess", hosts={"HGX": {"active": 2, "limit": 2}})
        if stage == "denoise":
            progress["completed_channels"] = [f"CH{i:02}" for i in range(1,19)]
        active.append(dict(tape=tape, stage=stage, started=NOW-elapsed, resources=resources,
                           progress=progress, log=f"logs/{tape}/{stage}.log"))
        events.append(dict(time=NOW-elapsed, tape=tape, message=f"{stage} started"))
    for k in keys[9:12]:
        tapes[k].update(state="complete", started=True, delivered=True, done=list(STAGES)[:-1],
                        reason="Verified archive", summary=dict(survey="detected", verification="verified",
                        authority="native", coverage=99.9, verified_span_s=13012))
        history.extend(dict(tape=k, stage=s, started=NOW-a, ended=NOW-b, status="complete", resources={})
                       for s, a, b in [("ingest", 82000, 81600), ("archive", 1250, 800)])
    tapes["A7_T101"].update(reason="Awaiting A7_T100 original IRIG survey", started=True, done=["ingest", "irig-scan"],
                            summary=dict(survey="missing", candidates="A7_T100"))
    tapes["A7_T120"].update(reason="Awaiting A7_T98 verified clock", started=True,
                            done=list(STAGES)[:8], summary=dict(survey="missing", candidates="A7_T98, A7_T119"))
    tapes["A7_T122"].update(state="held", reason="Review discontinuous IRIG", started=True,
                            done=["ingest"], summary=dict(survey="partial", coverage=42.17))
    queue = [dict(tape=k, priority=n, stage=s, reason=tapes[k]["reason"], state=tapes[k]["state"])
             for k, s, n in [("A7_T101", "align", 2), ("A7_T120", "timing", 3), ("A7_T122", "irig-scan", 9),
                              *((k, "ingest", 5) for k in keys[5:9])]]
    events.extend([dict(time=NOW-190, tape="A7_T100", message="Promoted for IRIG discovery by A7_T101"),
                   dict(time=NOW-40, tape="A7_T122", message="Held for IRIG review")])
    telemetry = {k: dict(cpu=n, ram=r*GIB, total=t*GIB, updated=NOW-12) for k, n, r, t in (
        ("local", 81, 42, 126), ("genus", 91, 38, 64), ("gpu", 76, 14, 24))}
    telemetry["local"].update(read=184, write=126)
    telemetry.update({k: dict(updated=NOW) for k in ("metadata", "source", "archive")})
    data = dict(mission="Apollo_07", state="running", started=NOW-86400, updated=NOW-1, paths={},
                active=active, tapes=tapes, history=history, limits=limits, used=used, telemetry=telemetry,
                queue=queue, events=events, archives={"Apollo_07": 3, "Apollo_15": 38},
                performance=dict(local_seconds=430000, genus_seconds=441000, gpu_seconds=62700,
                                 delivered=3, archived=284*GIB, reclaimed=612*GIB),
                storage=dict(total=3880*GIB, free=1874*GIB, reserved=720*GIB, required=1370*GIB,
                             uncommitted=1054*GIB, minimum=100*GIB))
    data["alerts"] = Health().alerts(data, NOW)
    return data


def render(data, width, height, nav=None, ascii_only=False):
    console = Console(width=width, height=height, color_system=None, legacy_windows=False)
    block = Frame(data, nav or Navigation(), width, height, NOW).render(ascii_only)
    with console.capture() as capture:
        console.print(block)
    output = capture.get()
    assert len(output.splitlines()) == height
    assert all(cell_len(row) <= width for row in output.splitlines())
    return output


@pytest.mark.parametrize("width", [80, 120, 160, 220])
def test_operations_worker_table(width):
    data = sample()
    job = data["active"][0]
    data["active"] = [job]
    job["progress"].update(
        channel_hosts=dict(CH19="Proprius", CH27="Genus", CH28="Genus"),
        hosts={"Genus": dict(active=1, limit=1)},
        assigned=dict.fromkeys(["CH19", "CH27", "CH28"], 3600 * 8000),
        scans={"CH19": .25}, renders={"CH27": .5},
        worker_rates={"CH19": 10, "CH27": 20})
    data["telemetry"]["workers"] = dict(jobs={
        (job["tape"], job["started"]): dict(pids={"CH19": 12345}, labels={"CH19": "TEST LOOP"})})
    data["telemetry"]["genus"] = dict(updated=NOW, pids={"A7_T89/CH27": 123456})
    nav = Navigation()
    nav.key("2", data)
    text = render(data, width, 30, nav, True)
    assert text.index("ACTIVE PROCESSING") < text.index("WORKER ASSIGNMENTS") < text.index("STAGE LOGS")
    rows = text.split("WORKER ASSIGNMENTS")[1].splitlines()
    scan, render_row, pending = rows[2:5]
    assert all(token in scan for token in ("Proprius", "CH19", "Scan", "25%"))
    assert all(token in render_row for token in ("Genus", "CH27", "Render", "50%"))
    assert "Pending" in pending and "CH28" in pending and "%" not in pending
    if width >= 120:
        assert "12345" in scan and "TEST LOOP" in scan and "0:04:30" in scan
        assert "123456" in render_row and "20.0x" in render_row and "0:01:30" in render_row
    if width >= 160:
        assert "0:30:00 / 1:00:00" in render_row
    job["progress"]["updated"] = NOW - 60
    stale = render(data, width, 30, nav).split("WORKER ASSIGNMENTS")[1]
    assert "Stale" in stale and "20.0x" not in stale


def test_operations_no_channel_counters():
    data = sample()
    for job in data["active"]:
        job["progress"].pop("channel_hosts", None)
    text = render(data, 160, 45, Navigation(tab=2))
    assert "No individual channel assignments reported" in text
    assert "logs/A7_T89/denoise.log" in text


def test_genus_transfer_rate_and_queue():
    data = sample()
    base = dict(tape="A7_T89", stage="denoise", file="CH02.wav", since=NOW-10)
    data.update(transfers=[dict(base, direction="download", bytes=123000000, wait_seconds=3)],
                transfer_queue=[dict(base, direction="upload")])
    frame = Frame(data, Navigation(), 220, 60, NOW)
    text = "\n".join(row.plain for row in frame.resources(detailed=True))
    assert "12.3 MB/s" in text and "waited" in text and "upload" in text and "queued" in text


def test_windows_overview_writes_every_advertised_row():
    data = sample()
    data["active"].extend(data["active"][:4])
    data["alerts"] = ["Attention"]
    frame = Frame(data, Navigation(selected=3), 193, 54, NOW).render()
    console = Console(width=193, height=54, force_terminal=True, color_system="truecolor",
                      no_color=False, legacy_windows=False)
    with console.capture() as capture:
        console.print(frame)
    lines = capture.get().splitlines()
    assert len(capture.get()) > 8192

    class WindowsOutput(io.StringIO):
        def write(self, text):
            assert len(text) <= 8192
            return super().write(text)

    output = WindowsOutput()
    dashboard.write_frame(output, lines)
    assert output.getvalue() == "".join(
        f"\033[{n};1H{line}\033[K" for n, line in enumerate(lines, 1)
    ) + "\033[J"
    rows = frame.plain.splitlines()
    assert "1-15 of 16" in rows[24]
    assert [row.split()[0] for row in rows[26:41]] == list(data["tapes"])[:15]
    assert "QUEUE  /  " in rows[41]
    assert "RECENT EVENTS" in rows[48]
    assert "ARCHIVED FINALS" in rows[-1]


@pytest.mark.parametrize("operation,phase,detail,expected", [
    ("denoise", "02 align", "", "Checking capture offsets"),
    ("genus-census", "02 align", "", "Checking capture offsets"),
    ("crosstalk", "Verifying capture offsets", "", "Verifying capture offsets"),
    ("flutter", "02 measure capture offsets", "", "measure capture offsets"),
    ("align", "02 confirm capture offsets across the tape", "", "confirm capture offsets across the tape"),
    ("irig-scan", "01 IRIG originals · full fallback", "CH11 full fallback", "CH11 full fallback"),
    ("transcribe", "07i verify corrected IRIG", "CH22", "verify corrected IRIG  CH22"),
    ("deliver", "10 verify selection", "", "verify selection"),
    ("denoise", "03 denoise", "CH11 render 42.0%", "CH11 render 42.0%"),
])
def test_operation_and_activity(operation, phase, detail, expected):
    data = sample()
    job = data["active"][0]
    job.update(stage=operation, tape="A7_T100")
    job["progress"].update(stage=phase, detail=detail, done=0, total=0)
    data["active"] = [job]
    frame = Frame(data, Navigation(detail=job["tape"]), 220, 60, NOW)
    row = frame.active()[-1].plain.strip()
    assert STAGES[operation][0] in row and row.endswith(expected)
    assert row.count(expected) == 1
    if phase != expected:
        assert phase not in row
    assert any(expected in line.plain for line in frame.details())


def test_denoise_verifies_existing_offsets_before_starting(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import one_tape
    import flutter_planning

    (tmp_path / "originals.tsv").touch()
    (tmp_path / "capture-offsets.json").write_bytes(b'{"action":"reuse"}')
    phases = []
    tape = SimpleNamespace(path=tmp_path, aligned=lambda inv: phases.append("checked"))
    args = SimpleNamespace(stage="denoise", workers=1, backend="local")
    monkeypatch.setattr(flutter_planning, "inventory", lambda original: {})
    monkeypatch.setattr(one_tape, "denoise", lambda *args: phases.append("started"))
    one_tape.process(args, SimpleNamespace(stage=phases.append), tape, tmp_path, tmp_path)
    assert phases == ["Verifying capture offsets", "checked", "03 denoise", "started"]


def test_fractional_progress_and_worker_exit():
    data = sample()
    job = data["active"][0]
    job["progress"].update(done=28.99, total=29, detail="CH29 render")
    frame = Frame(data, Navigation(), 220, 60, NOW)
    assert frame.cell(job["tape"], job["stage"])[0] == "99%"
    assert "░  99%" in frame.active()[2].plain and "<29/29" in frame.active()[2].plain
    job["progress"].update(status="complete", done=29, detail="")
    assert "100%" in frame.active()[2].plain and "COMPLETE" in frame.active()[2].plain
    job["progress"].update(status="held", detail="Missing input")
    assert "HELD Missing input" in frame.active()[2].plain


@pytest.mark.parametrize("width,height", SIZES)
def test_views(width, height):
    data = sample()
    nav = Navigation()
    frame = render(data, width, height, nav)
    assert frame.count("A7_T89") >= 2 and "3/16 verified" in frame
    assert "6/6" in frame and "ATTENTION" in frame and "A7_T122" in frame
    if width >= 200:
        assert "TIMING & COMPANIONS" in frame and "PERFORMANCE" in frame
    for tab in "1234567h":
        nav.key(tab, data)
        render(data, width, height, nav)
    nav.key("3", data)
    assert "71%" in render(data, width, height, nav)
    nav.key("enter", data)
    text = render(data, width, height, nav)
    assert "CH19 P" in text and "CH27 G" in text and "CH30" not in text
    nav.key("esc", data)
    nav.key("a", data)
    assert len(nav.keys(data)) == 6
    nav.key("p", data)
    assert "MONITOR PAUSED" in render(data, width, height, nav, True)
    assert render(data, width, height, nav, True).isascii()


def test_health_and_last_valid_sample():
    data = sample()
    data["telemetry"]["genus"] = {"offline": True}
    data["telemetry"]["archive"] = {"offline": True}
    data["storage"]["uncommitted"] = -100
    data["active"][0]["progress"]["updated"] -= 50
    health = Health()
    issues = " ".join(health.alerts(data, NOW))
    assert all(k in issues for k in ("archive unavailable", "genus unavailable", "space constrained", "denoise  stale"))
    data.update(updated=NOW+8000)
    assert "unchanged" in " ".join(health.alerts(data, NOW+8000))
    data["updated"] = NOW - 100
    assert "SCHEDULER OFFLINE" in render(data, 200, 60)
    results = Samples()
    results.refresh("genus", 0, lambda: {"cpu": 45})
    results.wait(1)
    results.refresh("genus", 0, lambda: 1 / 0)
    results.wait(1)
    record = results.snapshot(time.time(), {"genus": 90})["genus"]
    assert record["cpu"] == 45 and record["stale"]


def test_parked_progress_and_source_counts():
    data = sample()
    tape = "A7_T101"
    reason = "Parked on D · align held · HOLD Check offsets"
    data["tapes"][tape].update(state="held", parking="parked", reason=reason, done=[], parked_bytes=23*GIB)
    data["queue"][0].update(state="held", stage="ingest", reason=reason)
    data["tapes"]["A7_T102"].update(state="held", source=False, reason="Source ZIP unavailable test.zip")
    data["tapes"]["A7_T100"]["started"] = False  # Ingest running before first receipt.
    data["detail"] = {tape: dict(tracks=29)}
    for stage, status in [("denoise", "complete"), ("ingest", "complete"), ("irig-scan", "complete"),
                          ("align", "held"), ("park", "complete")]:
        data["history"].append(dict(tape=tape, stage=stage, status=status, started=NOW-10, ended=NOW))
    frame = Frame(data, Navigation(), 194, 57, NOW)
    header = " ".join(line.plain for line in frame.header())
    assert "12/15 sources started" in header and "3 unstarted" in header
    assert "2 held (1 parked)" in header and "1 missing ZIP" in header
    row = next(line.plain for line in frame.matrix(30) if line.plain.startswith(tape))
    assert row.split()[2:6] == ["✓", "✓", "!", "·"]
    assert "Parked on D · 02 Alignment · Check offsets" in row
    assert "02 Alignment" in frame.queue(194)[2].plain
    detail = render(data, 194, 57, Navigation(detail=tape))
    assert "29 tracks" in detail and "23.00 GiB" in detail
    assert "completed before parking  ingest  irig-scan" in detail
    assert data["tapes"][tape]["done"] == [] and data["queue"][0]["stage"] == "ingest"


def test_parked_stage_without_history_and_after_restore():
    data = sample()
    tape = "A7_T101"
    item = data["tapes"][tape]
    item.update(state="held", parking="parked", reason="Parked on D · flutter held · HOLD Review", done=[])
    frame = Frame(data, Navigation(), 160, 45, NOW)
    assert frame.cell(tape, "flutter")[0] == "!"
    assert frame.cell(tape, "ingest")[0] == "·"
    item.update(state="waiting", reason="Waiting for transfer")
    data["queue"][0].update(stage="restore", state="waiting", reason=item["reason"])
    frame = Frame(data, Navigation(), 194, 57, NOW)
    assert frame.queue_rows[0]["stage"] == "restore"
    assert "Waiting for transfer" in next(line.plain for line in frame.matrix(30) if line.plain.startswith(tape))
    item.pop("parking")
    item.update(state="waiting", reason="Waiting")
    assert Frame(data, Navigation(), 160, 45, NOW).cell(tape, "flutter")[0] == "·"


def test_initial_and_complete():
    data = sample()
    data.update(active=[], queue=[], alerts=[], state="idle")
    for tape in data["tapes"].values():
        tape.update(state="ready", started=False, delivered=False, done=[], reason="Catalog order")
    assert "0/16 verified" in render(data, 160, 45)
    for tape in data["tapes"].values():
        tape.update(state="complete", started=True, delivered=True, done=list(STAGES), reason="Verified archive")
    data.update(state="completed")
    assert "16/16 verified" in render(data, 160, 45)
    item = data["tapes"]["A7_T89"]
    item.update(delivered=False, state="waiting", done=[s for s in STAGES if s != "archive"])
    assert "Learning" in forecast(data, [], NOW)
    assert "low confidence" in forecast(data, data["history"], NOW)


def test_legacy_disk_wait(tmp_path):
    data = sample()
    reason = "disk operations capacity · Tone survey"
    data["tapes"]["A7_T101"].update(state="waiting", reason=reason)
    data["queue"] = [dict(state="waiting", reason=reason)]
    path = tmp_path / "_processing/Apollo_07/mission.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(json.dumps(data).encode())
    frame = dashboard.Monitor([], [], tmp_path, tmp_path).mission(7)
    for item in (frame["tapes"]["A7_T101"], frame["queue"][0]):
        assert item["reason"] == "Queued for disk I/O (4/4 slots busy) · Tone survey"
    assert json.loads(path.read_bytes())["queue"][0]["reason"] == reason


def test_atomic_record_and_legacy_fallback(tmp_path, monkeypatch):
    data = sample()
    data["paths"] = {k: str(tmp_path) for k in ("work", "source", "archive", "metadata")}
    path = tmp_path / "_processing/Apollo_07/mission.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(json.dumps(data).encode())
    monitor = dashboard.Monitor([], [], tmp_path, tmp_path)
    ops = dashboard.Operations(monitor, remote=False)
    monkeypatch.setattr(dashboard, "gpu", lambda: dict(cpu=0))
    monkeypatch.setattr(ops.rates, "local", lambda work: dict(cpu=23))
    ops.refresh(once=True)
    assert "A7_T89" in ops.display(200, 60).plain
    path.write_bytes(b"{")
    ops.refresh(once=True)
    assert "Snapshot unreadable" in ops.display(200, 60).plain
    assert tuple(tmp_path.rglob("*.json")) == (path,)


def test_dispatcher_publishes_same_tape_parallel_frame(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import one_tape
    import mission_queue as queue
    from pipeline_status import Job

    processor = tmp_path / "_processing/Apollo_07"
    args = SimpleNamespace(execute=False, workers=6, genus_workers=6, transcriptions=1, hgx_requests=2,
                           max_ingests=1, disk_operations=3, genus_transfers=2)
    tape = "A7_T89"
    evidence = SimpleNamespace(work=tmp_path, archive=tmp_path, dest=tmp_path / "Apollo_07_30-Track", records=[tape],
                               states={tape: dict(summary=dict(survey="missing"))},
                               info={tape: sample()["tapes"][tape]})
    monkeypatch.setattr(queue, "ROOT", tmp_path)
    monkeypatch.setattr(one_tape, "INCOMING", tmp_path)
    dispatcher = queue.Dispatcher(args, evidence, processor)
    for stage in sample()["active"][:2]:
        stage["started"] = time.time() - 5
        job = Job(processor, tape, stage["stage"])
        job.stage(stage["stage"])
        job.progress(4, 8, "parallel fixture")
        dispatcher.active[(tape, stage["stage"])] = (stage, None)
    dispatcher.publish([], sample()["storage"], time.time())
    monitor = dashboard.Monitor([], [], tmp_path, tmp_path)
    state = monitor.mission(7)
    assert state["used"]["genus"] == 6
    assert monitor.display(200, 60).plain.count("parallel fixture") == 2


def test_dispatcher_retries_locked_telemetry(tmp_path, monkeypatch, capsys):
    from types import SimpleNamespace
    import mission_queue as queue

    path = tmp_path / "mission.json"
    frame = {"state": "draining"}
    dispatcher = SimpleNamespace(path=path, frame=lambda *_: frame, telemetry_warning_at=float("-inf"))
    error = PermissionError("snapshot is open")
    error.winerror = 5
    delays = []
    monkeypatch.setattr(queue, "time", SimpleNamespace(sleep=delays.append))
    write = queue.put
    failures = 2

    def contended_put(*args, **kwargs):
        nonlocal failures
        if failures:
            failures -= 1
            raise error
        write(*args, **kwargs)

    monkeypatch.setattr(queue, "put", contended_put)
    assert queue.Dispatcher.publish(dispatcher, [], {}, 10) == frame
    assert json.loads(path.read_bytes()) == frame
    assert delays == [.025, .050]
    assert not capsys.readouterr().err

    failures = 8
    queue.Dispatcher.publish(dispatcher, [], {}, 20)
    queue.Dispatcher.publish(dispatcher, [], {}, 21)
    assert capsys.readouterr().err.count("Scheduler telemetry pending") == 1
    assert json.loads(path.read_bytes()) == frame


def color_preview(destination):
    """Rasterize the actual 200-column Rich segments with Windows terminal fonts."""
    from PIL import Image, ImageDraw, ImageFont

    width, height = 200, 60
    console = Console(width=width, height=height, color_system="truecolor", legacy_windows=False)
    frame = Frame(sample(), Navigation(), width, height, NOW).render()
    fonts = [ImageFont.truetype(name, 16) for name in ("consola.ttf", "consolab.ttf", "seguisym.ttf")]
    dark = "#10151e"
    image = Image.new("RGB", (width * 9 + 32, height * 21 + 32), dark)
    draw = ImageDraw.Draw(image)
    for pos, row in enumerate(console.render_lines(frame, pad=False)):
        x, y = 16, 16 + pos * 21
        for segment in row:
            style = segment.style
            ink = style.color.get_truecolor() if style and style.color else "#d8e0ed"
            if style and style.reverse:
                draw.rectangle((x, y, x + 9*len(segment.text), y+20), fill=ink)
                ink = dark
            for ch in segment.text:
                if ch in "█░":
                    draw.rectangle((x, y+4, x+8, y+16), fill=ink if ch == "█" else "#303945")
                elif ch == "─":
                    draw.line((x, y+10, x+8, y+10), fill=ink)
                elif ch != " ":
                    index = 2 if ch in "✓◷◆►" else int(bool(style and style.bold))
                    draw.text((x+4, y+10), ch, font=fonts[index], anchor="mm", fill=ink)
                x += 9
    image.save(destination)


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    directory.mkdir(parents=True, exist_ok=True)
    for w, h in SIZES:
        (directory / f"{w}x{h}.txt").write_bytes(render(sample(), w, h).encode())

    if sys.platform == "win32":
        color_preview(directory / "overview.png")
