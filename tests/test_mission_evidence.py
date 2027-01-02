"""Isolated rolling queue evidence tests. No live archives, decodes or restoration."""

from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape
import companions
import final_storage
import master_catalog
import mission_queue
from mission_evidence import Evidence, RESTORED, channel_receipts, survey
from tape_finalize import journal
from tape_metadata import Tape, digest, encoded, put, read, table

A, B, C, D, E = [f"A9_T{i}" for i in range(1, 6)]


@pytest.fixture
def build(tmp_path, monkeypatch):
    monkeypatch.setattr(mission_queue, "ROOT", tmp_path / "metadata")
    monkeypatch.setattr(one_tape, "WORK_ROOT", tmp_path)
    monkeypatch.setattr(one_tape, "INCOMING", tmp_path / "incoming")
    archive = tmp_path / "archive"
    archive.mkdir()
    monkeypatch.setattr(master_catalog, "ARCHIVE", archive)

    def create(entries, *, remote=6):
        monkeypatch.setattr(companions, "catalog_rows", lambda *_: entries)
        return Evidence(SimpleNamespace(tape_id="9", genus_workers=remote))

    return create


def test_quarantine_overrides_stale_catalog_and_rediscovered_files(build, monkeypatch, tmp_path):
    import mission_catalog

    monkeypatch.setattr(mission_catalog, "MISSIONS", tmp_path / "missions")
    path = mission_catalog.MISSIONS / "9/catalog/quarantine.tsv"
    put(path, table("tape reason", [[B, "Wrong mission"]]))
    register(B)
    put(one_tape.INCOMING / f"Hansen-Audio-{B}.zip", b"wrong")
    entries = {A: {"Head": "HR1U", "Possible companion": B}, B: {"Head": "HR2U"}}
    evidence = build(entries)
    assert list(evidence.info) == [A]
    assert evidence.graph == {A: {}}
    put(path, table("tape reason", []), replace=True)
    assert B in build(entries).graph[A]


def test_missing_zip_reports_both_locations_and_counts_actual_sources(build):
    e = build({A: {}, B: {}})
    original = e.dest / "originals"
    assert e.info[A]["source_path"] == str(original / f"Hansen-Audio-{A}.zip")
    assert e.info[A]["hold"] == f"Source ZIP unavailable Hansen-Audio-{A}.zip (checked originals and incoming)"
    assert mission_queue.source_folders(e) == {original: 0, one_tape.INCOMING: 0}
    put(original / f"Hansen-Audio-{A}.zip", b"source")
    e.refresh(A)
    assert mission_queue.source_folders(e) == {original: 1, one_tape.INCOMING: 0}
    put(one_tape.INCOMING / f"Hansen-Audio-{B}.zip", b"new")
    e.refresh(B)
    assert e.info[B]["source_path"] == str(one_tape.INCOMING / f"Hansen-Audio-{B}.zip")
    assert mission_queue.source_folders(e) == {original: 1, one_tape.INCOMING: 1}


def test_bulk_original_is_read_only_archive_source(build, monkeypatch):
    import processing_files

    tape, _ = register(A)
    archive = master_catalog.ARCHIVE
    name = f"Hansen-Audio-{A}.zip"
    stored = archive / "Apollo_09_30-Track/originals" / name
    stored.parent.mkdir(parents=True)
    stored.write_bytes(b"source")
    assert build({A: {}}).info[A]["source_path"] == str(stored)
    args = SimpleNamespace(work=one_tape.WORK_ROOT / "work", final=None, irig_diagnostics=False,
                           stage="archive", archive_root=archive, records=[], zip=stored)
    monkeypatch.setattr(processing_files, "estimate_space", lambda *_: None)
    processing_files.preflight(tape, args, one_tape.INCOMING)
    for args.zip in (archive / "Apollo_09_30-Track/final" / name, stored.with_name("other.zip")):
        with pytest.raises(ValueError, match="Source inside destination"):
            processing_files.preflight(tape, args, one_tape.INCOMING)
    one_tape.INCOMING.mkdir()
    incoming = one_tape.INCOMING / name
    incoming.touch()
    assert one_tape.source_zip(tape) == incoming


def original(tape, number=2):
    name = f"{tape.name}_HR1L_CH{number}_MD_001-00-00-00_001-00-00-01.wav"
    path = tape.audio(tape.default_work(one_tape.WORK_ROOT), "orig_concatenated") / name
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, np.zeros(8000), 8000, subtype="PCM_16")
    return path


def register(key, channels=(2,)):
    tape = Tape(mission_queue.ROOT, key)
    paths = [original(tape, ch) for ch in channels]
    outputs = {p.name: dict(sha256=digest(p), sources=[]) for p in paths}
    manifest = paths[0].parent / "ingest.json"
    put(manifest, encoded(dict(zip=f"Hansen-Audio-{key}.zip", bytes=123, outputs=outputs)))
    tape.ingest(paths[0].parent)
    target = tape.receipts("orig_concatenated") / manifest.name
    target.parent.mkdir(parents=True)
    manifest.rename(target)
    return tape, paths


def scan(tape, path, ch, seconds=1):
    put(tape.path / f"irig/original/CH{ch:02}.json",
        encoded(dict(channel=ch, sha256=digest(path), decoded_s=seconds, strict=0, frames=[])))


def rows(key, code):
    return [j for j in code if j["tape"] == key]


def step(key, code):
    (job,) = rows(key, code)
    return job


def test_reuse_adopt_and_resume_survey(build, tmp_path):
    tape, paths = register(A, (2, 9))
    scan(tape, paths[0], 2)
    original(Tape(mission_queue.ROOT, B))
    # Stale dashboard status cannot claim that a survey finished.
    put(tape.processing / "jobs" / A / "status.json", encoded(dict(stage="irig-scan", status="complete")))
    before = set(tmp_path.rglob("*"))
    e = build({A: {}})
    assert before == set(tmp_path.rglob("*"))
    assert list(e.records) == [A, B]
    jobs = e.decisions({})
    assert step(A, jobs)["stage"] == "irig-scan"
    assert step(B, jobs)["stage"] == "ingest"
    assert e.info[A]["channels"] == [2, 9]
    assert e.info[A]["duration"] == 1
    assert e.info[A]["disk"]["orig_concatenated"] == e.info[A]["size"]
    assert list(e.states[A]["scans"]) == ["CH02.json"]
    scan(tape, paths[-1], 9)
    e.refresh(A)
    assert step(A, e.decisions({}))["stage"] == "align"
    assert e.status(A) == "missing"
    put(tape.path / "capture-offsets.json", encoded(dict(
        tape=A, action="reuse", channels={str(i): {"delayed_frames": 0} for i in (2, 9)})))
    e.refresh(A)
    assert {j["stage"] for j in rows(A, e.decisions({}))} == {"denoise", "genus-census"}
    # Restarting with different hardware does not discard verified work.
    resumed = build({A: {}}, remote=None)
    assert step(A, resumed.decisions({}))["stage"] == "denoise"
    assert resumed.info[A]["done"] == e.info[A]["done"]


@pytest.mark.parametrize("change", ["hash", "duration"])
def test_changed_survey_is_a_local_hold(build, change):
    tape, (path,) = register(A)
    register(B)
    scan(tape, path, 2, seconds=1 if change == "hash" else 3)
    if change == "hash":
        file = tape.path / "irig/original/CH02.json"
        put(file, encoded(dict(read(file), sha256="changed")), replace=True)
    e = build({A: {}, B: {}})
    jobs = e.decisions({})
    assert step(A, jobs)["state"] == "held"
    assert "Stale" in step(A, jobs)["reason"]
    assert step(B, jobs)["state"] == "ready"


def test_inconclusive_capture_retries_once_on_restart(build):
    tape, (path,) = register(A)
    scan(tape, path, 2)
    record = dict(tape=A, action="review", unresolved=[2], channels={"2": {"delayed_frames": None}})
    dest = tape.path / "capture-offsets.json"
    put(dest, encoded(record))
    e = build({A: {}})
    assert step(A, e.decisions({}))["stage"] == "align"
    assert not e.info[A]["hold"]
    put(dest, encoded(dict(record, recovery_method="boundary-audio-v1")), replace=True)
    e.refresh(A)
    assert step(A, e.decisions({}))["stage"] == "align"
    assert not e.info[A]["hold"]
    put(dest, encoded(dict(record, recovery_method="boundary-audio-v2")), replace=True)
    e.refresh(A)
    assert step(A, e.decisions({}))["stage"] == "align"
    put(dest, encoded(dict(record, recovery_method="boundary-audio-v3")), replace=True)
    e.refresh(A)
    assert e.info[A]["hold"]
    e.refresh(A, retry_alignment=True)
    assert step(A, e.decisions({}))["stage"] == "align"
    e.refresh(A)
    assert e.info[A]["hold"]


def test_replay_requires_neighbors_before_accepting_partial(build, monkeypatch):
    from flutter_planning import inventory

    tape, paths = register(A, (2, 3, 12))
    scan(tape, paths[0], 2)
    inv = inventory(paths[0].parent)
    monkeypatch.setattr(mission_queue, "inspect", lambda *_: dict(
        survey="partial", scans={p.name: digest(p) for p in (tape.path / "irig/original").glob("*.json")}))
    monkeypatch.setattr(one_tape, "irig_coverage", lambda rec, *_: "partial" if rec["channel"] == 2 else "absent")
    assert survey(tape, inv)["survey"] == "unknown"
    scan(tape, paths[1], 3)
    assert survey(tape, inv)["survey"] == "partial"
    monkeypatch.setattr(one_tape, "irig_coverage", lambda *_: "partial")
    with pytest.raises(ValueError, match="Multiple partial"):
        survey(tape, inv)


def fixture_graph(build):
    entries = {}
    for key, head, end in ((A, "HR1", 100), (B, "HR2", 10), (C, "HR2", 80), (D, "HR2", 95)):
        entries[key] = {"Head": head, "GET start (s)": "0", "GET stop (s)": str(end)}
    entries[A]["Possible companion"] = B
    entries[E] = {"Head": "HR1"}
    e = build(entries)
    for k in entries:
        e.info[k].update(hold="", source=True)
        e.states[k]["summary"]["survey"] = "unknown"
    return e


def advance(e, k, status, *done):
    e.info[k].update(started=True, done=list(done))
    e.states[k]["summary"]["survey"] = status


def verify(e, k):
    advance(e, k, "detected", *RESTORED, "timing", "transcribe", "irig-rows")
    e.clocks[k] = dict(tape=k, start=0, stop=42, authority="native")


def test_batch_skips_only_missing_fallback_and_unchanged_review(build):
    e = fixture_graph(build)
    e.args.batch = "all"
    advance(e, E, "missing", *RESTORED, "transcribe")
    assert step(E, e.decisions({}))["state"] == "held"
    e.args.sg_reference = "new"
    assert step(E, e.decisions({}))["state"] == "ready"
    e.args.sg_reference = None
    e.args.retry_reviews = True
    assert step(E, e.decisions({}))["state"] == "ready"
    e.args.retry_reviews = False
    advance(e, A, "mixed", *RESTORED, "transcribe", "irig-rows")
    verify(e, B)
    for k in (C, D):
        e.info[k]["hold"] = "Missing source"
    e.reviews[A] = ([B], "Timing review unchanged")
    assert step(A, e.decisions({}))["state"] == "held"
    e.info[C]["hold"] = ""
    verify(e, C)
    assert step(A, e.decisions({}))["stage"] == "companion"
    e.refresh(B)
    assert A not in e.reviews


def test_unresolved_recipient_reopens_on_changed_checkpoints(tmp_path, monkeypatch):
    import irig_rows
    import irig_dominance
    import mission_reviews

    tape = Tape(tmp_path, A)
    data = dict(clock=None)
    root = tape.processing / "irig_rows" / A / irig_rows.key(data)[:20]
    put(root / "identity.json", encoded(data))
    decisions = dict(inputs=irig_rows.key(data), algorithm=digest(Path(irig_rows.__file__)),
                     dominance=digest(Path(irig_dominance.__file__)), holds={},
                     channels={"2": dict(rows="EE?"), "3": dict(rows="LLL")},
                     checkpoints={"identity.json": digest(root / "identity.json")})
    path = root / irig_rows.key(decisions)[:20] / "decisions.json"
    put(path, encoded(decisions))
    monkeypatch.setattr(mission_reviews, "current_inputs", lambda *args: True)
    assert "CH02" in mission_reviews.unresolved_rows(tape, tmp_path, [2, 3])
    put(root / "new.json", b"changed")
    assert mission_reviews.unresolved_rows(tape, tmp_path, [2, 3]) is None


def test_pending_interval_review_is_never_a_selection(tmp_path, monkeypatch):
    import irig_rows
    import interval_timing
    import mission_reviews

    tape = Tape(tmp_path, A)
    data = dict(duration=3000)
    clock = dict(tape=A, inputs=irig_rows.key(data), authority="native", intervals=[[0, 900, 2]], checks=[])
    binding = dict(native=clock, inputs=data, sg={}, companions=[], solver=digest(Path(interval_timing.__file__)))
    folder = tape.processing / "interval_candidates" / A / irig_rows.key(binding)[:20]
    gaps = [[900, 3000]]
    put(folder / "review.json", encoded(dict(binding=binding, unsupported=gaps)))
    artifacts = {}
    for name in ("curve.json", "timing_map.npz"):
        put(folder / name, b"saved")
        artifacts[name] = digest(folder / name)
    put(folder / "plan.json", encoded(dict(tape=A, status="complete", artifacts=artifacts,
                                            review_flags=dict(unsupported=gaps))))
    info = {A: dict(channels=[2], interval_clock=clock)}
    def check(peers=()):
        return mission_reviews.pending({A:tape}, info, tmp_path, A, list(peers), "solver")
    assert not check()  # missing audio and receipts
    monkeypatch.setattr(mission_reviews, "current_inputs", lambda *args: True)
    assert "2100.0s" in check()
    assert not (tape.path / "timing/plan.json").exists()
    assert not check([B])
    info[A]["interval_clock"] = dict(clock, rows="new")
    assert not check()
    info[A]["interval_clock"] = clock
    put(folder / "timing_map.npz", b"changed", replace=True)
    assert not check()

    # Archiving a peer must not force a redundant timing-only rerun.
    peer = dict(tape=B, inputs="prior")
    clock["rows"] = "rows"
    match = dict(clock=peer, solver="solver", interval_solver=binding["solver"],
                 inputs=data, rows="rows", reference_files=dict(inventory="prior"))
    binding["companions"] = [dict(binding=match, validation=dict(validated=False))]
    target = folder.parent / irig_rows.key(binding)[:20]
    put(target / "review.json", encoded(dict(binding=binding, unsupported=gaps)))
    put(target / "plan.json", (folder / "plan.json").read_bytes())
    for name in artifacts:
        put(target / name, b"saved")
    info[B] = dict(done=["deliver"], hold="")
    monkeypatch.setattr(interval_timing, "reference", lambda _: peer)
    def retired():
        return mission_reviews.pending({A:tape, B:Tape(tmp_path, B)}, info, tmp_path, A, [], "solver")
    assert "2100.0s" in retired()
    monkeypatch.setattr(interval_timing, "reference", lambda _: dict(peer, inputs="new"))
    assert not retired()



def test_partial_peers_restore_and_measure_before_borrowing(build):
    e = fixture_graph(build)
    e.graph = {k: {} for k in e.graph}
    e.graph[A][B] = e.graph[B][A] = dict(assigned=True, seconds=1200)
    advance(e, A, "mixed", "ingest", "irig-scan", "align")
    assert {j["stage"] for j in e.decisions({}) if j["tape"] == A} == {"denoise", "genus-census"}
    for k in (A, B):
        advance(e, k, "mixed", *RESTORED)
    jobs = e.decisions({})
    assert all(step(k, jobs)["stage"] == "transcribe" for k in (A, B))
    for k in (A, B):
        advance(e, k, "mixed", *RESTORED, "transcribe")
    jobs = e.decisions({})
    assert all(step(k, jobs)["stage"] == "irig-rows" for k in (A, B))
    for k in (A, B):
        e.info[k]["interval_clock"] = dict(intervals=[[0, 800, 900]])
        e.info[k]["done"].append("irig-rows")
    jobs = e.decisions({})
    assert step(A, jobs)["references"] == [B]
    assert step(B, jobs)["references"] == [A]
    assert not e.clocks
    e.info[B]["interval_clock"]["intervals"] = []
    assert step(A, e.decisions({}))["stage"] == "timing"


def test_verified_native_span_needs_no_peer_survey_or_rows(build):
    e = fixture_graph(build)
    advance(e, A, "mixed", *RESTORED, "transcribe", "irig-rows")
    advance(e, B, "mixed", *RESTORED)
    assert step(A, e.decisions({}))["state"] == "waiting"
    e.info[A]["native_span_ready"] = True
    jobs = e.decisions({})
    assert (step(A, jobs)["stage"], step(A, jobs)["state"]) == ("timing", "ready")
    assert not e.states[A]["summary"]["dependencies"]
    assert step(B, jobs)["stage"] == "transcribe"


def test_multiple_candidates_promote_only_surveys_then_resume(build):
    e = fixture_graph(build)
    advance(e, A, "missing", "ingest", "irig-scan")
    advance(e, C, "unknown", "ingest")
    jobs = e.decisions({})
    assert step(A, jobs)["state"] == "waiting"
    assert all(k in step(A, jobs)["reason"] for k in (B, C, D))
    promoted = sorted((j for j in jobs if j["priority"] == 2), key=lambda j: j["rank"])
    assert [j["tape"] for j in promoted] == [B, D, C]
    assert [j["stage"] for j in promoted] == ["ingest", "ingest", "irig-scan"]
    assert step(E, jobs)["state"] == "ready"
    advance(e, B, "detected", "ingest", "irig-scan")
    jobs = e.decisions({})
    assert step(A, jobs)["stage"] == "align" and step(A, jobs)["state"] == "ready"
    assert step(B, jobs)["priority"] == 3
    advance(e, A, "missing", *RESTORED, "transcribe")
    verify(e, B)
    advance(e, C, "missing", "ingest", "irig-scan")
    assert D in step(A, e.decisions({}))["reason"]
    advance(e, D, "partial", *RESTORED, "timing")
    e.clocks[D] = dict(tape=D, start=10, stop=60, authority="native")
    assert "rows" in step(A, e.decisions({}))["reason"]
    verify(e, D)
    job = step(A, e.decisions({}))
    assert job["stage"] == "companion" and job["references"] == [B, D]
    e.states[A]["companion_attempted"] = [B, D]
    assert step(A, e.decisions({}))["stage"] == "timing"


def test_missing_companions_and_derived_clocks_cannot_form_a_cycle(build):
    e = fixture_graph(build)
    advance(e, A, "missing", *RESTORED, "transcribe")
    advance(e, B, "missing", *RESTORED, "transcribe", "timing", "irig-rows")
    e.states[B]["summary"].update(authority="companion", reference=C)
    advance(e, C, "missing", *RESTORED, "transcribe")
    e.info[D].update(hold="Unavailable source ZIP", source=False)
    jobs = e.decisions({})
    assert step(A, jobs)["stage"] == step(C, jobs)["stage"] == "timing"
    assert "references" not in step(A, jobs)
    assert step(B, jobs)["stage"] == "retime"
    assert "Unavailable" in e.states[A]["unavailable"][D]
    assert step(D, jobs)["state"] == "held"
    assert step(E, jobs)["state"] == "ready"


def test_failed_survey_does_not_prevent_another_reference(build):
    e = fixture_graph(build)
    advance(e, A, "missing", *RESTORED, "transcribe")
    verify(e, B)
    jobs = e.decisions({C: "failed", D: "held"})
    assert step(A, jobs)["references"] == [B]
    assert e.states[A]["unavailable"] == {C: "failed", D: "held"}


def test_crosscheck_requires_two_deliveries_and_reuses_bound_evidence(build):
    e = fixture_graph(build)
    for k in (A, B):
        verify(e, k)
        e.info[k]["done"].extend(["retime", "mapping", "deliver"])
    assert step(A, e.decisions({}))["stage"] == "archive"
    e.info[A].update(delivered=True)
    e.info[A]["done"].append("archive")
    assert step(A, e.decisions({}))["stage"] == "finalize"
    e.info[B].update(delivered=True)
    e.info[B]["done"].append("archive")
    jobs = e.decisions({})
    check, = [j for j in jobs if j["stage"] == "cross-check"]
    assert check["tape"] == A and check["peer"] == B
    result = dict(evidence=dict(left=e.clocks[A], right=e.clocks[B], solver=e.solver),
                  agreement=dict(verified=True, anchors=15, residual={}, companion_intervals=[]))
    e.states[A]["checks"][B] = e.states[B]["checks"][A] = result
    assert not any(j["stage"] == "cross-check" for j in e.decisions({}))
    e.clocks[B] = dict(e.clocks[B], timing="new")
    assert any(j["stage"] == "cross-check" for j in e.decisions({}))


@pytest.fixture
def loose_delivery(build):
    tape, (source,) = register(A)
    saved = master_catalog.ARCHIVE / (tape.base.name + "_30-Track")
    archive = Tape(saved / "metadata", A)
    final = saved / "final" / A
    key = table("tape delivered_channel concatenated_source_wav final_wav",
                [[A, "CH02", source.name, f"{A}/CH02/test.wav"]])
    for folder in [tape.path, archive.path, final]:
        put(folder / "channels.tsv", key)
    put(final / "CH02/test.wav", source.read_bytes())
    put(tape.path / "channels/CH02/normalization.json",
        encoded(dict(status="complete", stage="07c/08", output={"frames": 8000}, wav_sha256=digest(source))))
    put(archive.path / "delivery/CH02/normalization.json", b"receipt")
    receipt = dict(final=A, original=f"Hansen-Audio-{A}.zip", original_sha256="a"*64,
                   delivery_receipts={"CH02/normalization.json": digest(archive.path / "delivery/CH02/normalization.json")},
                   files={"channels.tsv": digest(final / "channels.tsv"), "CH02/test.wav": digest(source)})
    put(archive.path / "archive.json", encoded(receipt))
    return tape, saved, archive, final, receipt


def test_cleanup_waits_for_verified_archive_journal(build, loose_delivery):
    tape, _, archive, _, receipt = loose_delivery
    e = build({A: {}})
    assert not e.info[A]["delivered"]
    assert step(A, e.decisions({}))["stage"] == "archive"
    put(journal(tape), encoded(dict(receipt=receipt)))
    e.refresh(A)
    assert e.info[A]["delivered"]
    assert step(A, e.decisions({}))["stage"] == "finalize"
    put(archive.path / "archive.json", encoded(dict(receipt, original_sha256="c"*64)), replace=True)
    e.refresh(A)
    assert not e.info[A]["delivered"]
    assert step(A, e.decisions({}))["state"] == "held"


def test_zip_inventory_without_working_drive(build, loose_delivery, monkeypatch):
    # A supplemental ZIP retains the loose delivery. A published ZIP must
    # also be discoverable with the entire working drive offline.
    tape, saved, archive, final, receipt = loose_delivery
    put(final / "CH02/normalization.json", b"receipt")
    put(journal(tape), encoded(dict(receipt=receipt)))
    e = build({A: {}})
    monkeypatch.setattr(final_storage, "working_root", lambda _: final.parent)
    final_storage.publish(saved, archive, final, receipt)
    marker = archive.path / "final_zip.json"
    index = read(marker)
    put(final_storage.local_index(tape), encoded(index))
    marker.unlink()
    assert e.refresh(A)["delivered"]
    final.rename(final.with_name("offline"))
    assert not e.refresh(A)["delivered"]
    put(marker, encoded(index))
    monkeypatch.setattr(final_storage, "working_root", lambda _: pytest.fail("accessed D"))
    assert e.refresh(A)["delivered"]
    put(final_storage.local_index(tape), encoded(dict(index, size=0)), replace=True)
    assert "Changed delivery ZIP" in e.refresh(A)["hold"]
    put(final_storage.local_index(tape), encoded(index), replace=True)
    package = saved / "final" / (A + ".zip")
    payload = package.read_bytes()
    package.write_bytes(b"corrupt")
    assert not e.refresh(A)["delivered"]
    package.write_bytes(payload)
    assert e.refresh(A)["delivered"]


def test_incomplete_generation_requires_stage_resume(build):
    tape, paths = register(A, (2, 3))
    work = tape.default_work(one_tape.WORK_ROOT)
    rec = dict(status="complete", cleanup_version="v2", source=dict(channel=2, path=paths[0].name),
               original_sha256=digest(paths[0]), audio=dict(sha256="measured", frames=8000))
    put(tape.path / "channels/CH02/denoised.json", encoded(rec))
    put(tape.receipts("denoised") / "CH02/denoised.json", encoded(rec))
    wav = tape.audio(work, "denoised") / "CH02/CH02.wav"
    wav.parent.mkdir(parents=True)
    sf.write(wav, np.zeros(8000), 8000, subtype="FLOAT")
    sources = {p.name: {"sha256": digest(p)} for p in paths}
    assert channel_receipts(tape, work, [2, 3], sources, {})["denoise"] == [2]
    e = build({A: {}})
    assert not e.info[A]["hold"]
    assert "denoise" not in e.info[A]["done"]


def test_unavailable_companion_review_clears_and_native_remains_independent(build):
    e = fixture_graph(build)
    advance(e, A, "missing", *RESTORED, "transcribe")
    verify(e, C)
    e.decisions({B: "temporarily offline"})
    assert B in e.states[A]["summary"]["review"]
    e.decisions({})
    assert not e.states[A]["summary"].get("review")
    e.decisions({A: "unavailable"})
    assert not e.states[C]["summary"].get("review")
    assert not e.states[C]["summary"]["dependencies"]


def test_native_clocks_expose_new_crosscheck(build):
    e = build({A: {"Head": "HR1"}, B: {"Head": "HR2"}})
    assert not e.graph[A]
    for k in (A, B):
        verify(e, k)
        e.info[k].update(hold="", delivered=True)
        e.info[k]["done"].extend(["retime", "mapping", "deliver", "archive", "finalize"])
    assert step(A, e.decisions({}))["peer"] == B
    assert B in e.states[A]["summary"]["confirmed"]


def test_checked_dsp_outputs_adopted_without_rerender(build, tmp_path, monkeypatch):
    from test_tape_metadata import pilot, synthetic_map

    tape, inv = pilot(tmp_path, A)
    work = tmp_path / "work"
    monkeypatch.setattr(mission_queue, "ROOT", tmp_path / "meta")
    monkeypatch.setattr(one_tape, "INCOMING", tmp_path)
    monkeypatch.setattr(Tape, "default_work", lambda *_: work)
    original_path = Path(inv["channels"][0]["path"])
    scan(tape, original_path, 2, seconds=24)
    aligned = tape.aligned(inv)
    one_tape.denoise(tape, work, inv)
    one_tape.crosstalk(tape, work, inv, aligned)
    synthetic_map(work / "plan", aligned)
    tape.publish_flutter(work / "plan")
    one_tape.flutter(tape, work, aligned, None)
    e = build({A: {}})
    assert not e.info[A]["hold"]
    assert set(RESTORED) <= set(e.info[A]["done"])
    assert step(A, e.decisions({}))["stage"] == "transcribe"


def test_protected_history_requires_exact_archived_channel_inventory(build, monkeypatch, tmp_path):
    import zipfile

    keys = ["A15_T1", "A15_T2", "A15_T3"]
    monkeypatch.setattr(one_tape, "MISSIONS", tmp_path / "missions")
    monkeypatch.setattr(companions, "catalog_rows", lambda *_: {k: {} for k in keys})
    put(one_tape.MISSIONS / "15/catalog/historical_delivery.tsv",
        table("tape timing get_start_s get_stop_s", [[k, "historical", 0, 60] for k in keys[:2]]))
    for k in keys[:2]:
        tape = Tape(mission_queue.ROOT, k)
        put(tape.path / "channels.tsv",
            table("tape delivered_channel final_wav", [[k, "CH02", f"{k}/CH02/out.wav"]]))
        path = master_catalog.ARCHIVE / f"Apollo_15_30-Track/final/{k}.zip"
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w") as archive:
            channel = "CH02" if k == keys[0] else "CH03"
            archive.writestr(f"{k}/{channel}/out.wav", bytes(1024))
    before = set(tmp_path.rglob("*"))
    e = Evidence(SimpleNamespace(tape_id="15"))
    assert [e.info[k]["delivered"] for k in keys] == [True, False, False]
    jobs = e.decisions({})
    assert len(jobs) == 2 and all(j["state"] == "held" for j in jobs)
    assert before == set(tmp_path.rglob("*"))


def test_long_gap_reuses_scan_before_alignment(build, monkeypatch):
    tape, (path,) = register(A)
    scan(tape, path, 2)
    monkeypatch.setattr(mission_queue, "inspect", lambda *_: dict(
        survey="partial", coverage=93.0, scans={"CH02.json": digest(tape.path / "irig/original/CH02.json")}))
    monkeypatch.setattr(one_tape, "irig_coverage", lambda *_: "gap")
    e = build({A: {}})
    assert step(A, e.decisions({}))["stage"] == "align"
    assert e.states[A]["summary"]["coverage"] == 93.0
    assert e.status(A) == "mixed"
    assert e.states[A]["summary"]["verification"] == "unverified" and A not in e.clocks
    assert "irig-scan" in e.info[A]["done"]
