"""Run directly with a destination to reproduce all simulated terminal previews."""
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
    evidence = SimpleNamespace(work=tmp_path, archive=tmp_path, records=[tape],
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
