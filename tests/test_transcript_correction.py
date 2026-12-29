"""Offline correction fixtures, including both acquisition maps and both delivery paths."""
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
from _bootstrap import install

install()
import correct_final as cf
from airt.transcripts import selected_transcript, segments
from correction_inputs import Sources
from tape_metadata import Tape, digest, put, read
from timed_transcript import write_timed_transcript
import transcript_correction as tc


@pytest.fixture
def sample(tmp_path, monkeypatch):
    tape = Tape(tmp_path / "metadata", "A15_T510073")
    directory = tape.path / "channels/CH12"
    motion = tape.path / "flutter/tape_map.npy"
    motion.parent.mkdir(parents=True)
    np.save(motion, np.array([[1., 1., 1., 1.], [21., 21., 1., 1.]]))
    flutter = dict(tape=tape.name, channel=12, start_seconds=1., sample_rate=8000, frames=160000,
                   source_offset_frames=0, source=dict(frames=160000, start_seconds=1.),
                   map_sha256=digest(motion), audio=dict(deflutter=dict(sha256="audio")))
    put(directory / "flutter.json", tc.encoded(flutter))
    put(directory / "review.json", tc.encoded(flutter))
    identity = dict(key=f"tape/{tape.name}/CH12", canonical_origin_s=1., sample_rate=8000,
                    content_sha256="audio", map_sha256=digest(motion))
    row = dict(text=" Call Guidoo.", sf=96000, ef=104000,
               words=[dict(w=" Call", sf=96000, ef=99000), dict(w=" Guidoo.", sf=99000, ef=104000)])
    put(directory / "transcript.json", tc.encoded(dict(identity=identity, segments=[row],
                                                      state=dict(chunks=1, aligned_chunks=1))))
    stem = tape.name + "_HR1U_CH12_TEST-"
    put(tape.path / "source-fragments.tsv",
        f"delivered_path\tbytes\n{stem}0.wav\t160044\n{stem}1.wav\t160044\n".encode())
    with ZipFile(tmp_path / "Hansen-Transcripts-A15.zip", "w") as z:
        z.writestr(f"Transcripts/A15/{tape.name}/{stem}1.trs", '<Sync time="2.1"/> call guido\n')
    calls = []

    def stream(prompt, **options):
        assert options["reasoning_effort"] == "high" and options["model"] == tc.llm.HGX_MODEL
        assert "Apollo 15" in options["system"] and "Hadley" in options["system"]
        calls.append(json.loads(prompt))
        return '{"old":"Guidoo","new":"guido","reason":"call sign"}', "", dict(finish_reason="stop")

    monkeypatch.setattr(tc.llm, "stream", stream)
    with cf.closing(cf.Hansen(15, tmp_path)) as hansen:
        yield tape, directory, hansen, calls


def render(directory, dest, patch=None):
    put(dest / "retime.json", tc.encoded(dict(status="complete", shared_plan={})))
    np.savez(dest / "timing_map.npz", input_seconds=[0., 20.], output_seconds=[0., 20.])
    return write_timed_transcript(dest, directory / "audio.wav", selected=directory / "transcript.json",
                                  compare=False, correction=patch)


def test_correction_is_standalone_only():
    from dashboard_view import STAGES
    from mission_batch import PASSES

    assert "correct" not in STAGES
    assert "correct" not in PASSES


def test_live_pair_keeps_source_and_word_clocks(sample, tmp_path):
    tape, directory, hansen, calls = sample
    original = digest(directory / "transcript.json")
    tc.run(tape, [12], hansen, 2)
    patch = tc.selected(tape, 12)
    assert read(patch)["counts"]["corrected"] == 1
    assert len(calls) == 2 and "hansen" not in calls[0] and calls[1]["hansen"] == "call guido"
    tc.run(tape, [12], hansen, 2)
    assert len(calls) == 2
    dest = tmp_path / "retimed"
    receipt = render(directory, dest, patch)
    assert receipt["inputs"]["correction_sha256"] == digest(patch)
    assert digest(directory / "transcript.json") == original == receipt["inputs"]["transcript_settings"]
    rows = (dest / "timed_transcript.tsv").read_text().splitlines()
    assert rows[1].startswith("segment\t0\t\tCall GUIDO.\t12.0000")
    assert rows[3].startswith("word\t0\t1\tGUIDO.\t12.3750")
    with pytest.raises(ValueError, match="inputs changed"):
        render(directory, dest)


def test_backfill_and_export(sample, tmp_path):
    tape, directory, hansen, calls = sample
    root = tmp_path / "mission/final"
    dest = root / tape.name / "CH12"
    dest.parent.mkdir(parents=True)
    render(directory, dest)
    base = dest / "timed_transcript.tsv"
    # A delivered edition can have mission time even though this fixture uses a trivial map.
    raw = base.read_bytes().replace(b"\t\t\t12.0000", b"\t112.0000\t113.0000\t12.0000")
    base.write_bytes(raw)
    meta = dest / "timed_transcript.json"
    meta.write_bytes(tc.encoded(dict(read(meta), tsv_sha256=digest(base))))
    (root / "tape_channel_key.tsv").write_bytes(b"tape\tdelivered_channel\nA15_T510073\tCH12\n")
    assert cf.inventory(root, 15) == {tape.name: [12]}
    assert cf.plan(tape, root, [12], hansen)["missing_trs"] == 1 and not calls
    edition = cf.Edition(root, tape.name, tmp_path / "records")
    tc.run(tape, [12], hansen, 1, final=edition)
    assert selected_transcript(base) == raw
    with pytest.raises(ValueError, match="Incomplete"):
        edition.publish([12, 13])
    edition.publish([12])
    assert selected_transcript(base) == raw.replace(b"Guidoo", b"GUIDO")
    assert list(segments(base)) == [(12., 112., 113., "Call GUIDO.")]
    assert base.read_bytes() == raw
    assert (edition.records / "manifest.json").read_bytes() == (edition.root / "active.json").read_bytes()
    edition.patch(12).unlink()
    (tape.processing / "correction" / f"{tape.name}.sqlite").unlink()
    tc.run(tape, [12], hansen, 1, final=edition)
    edition.publish([12])
    assert len(calls) == 2
    edition.patch(12).with_name(base.name).write_bytes(b"damaged")
    with pytest.raises(ValueError, match="Changed transcript edition"):
        selected_transcript(base)
    base.write_bytes(b"other delivery")
    with pytest.raises(ValueError, match="Changed base"):
        tc.run(tape, [12], hansen, 1, final=edition)


def test_outage_resumes_second_pass_and_disagreement_keeps_original(sample, monkeypatch):
    tape, _, hansen, calls = sample
    stream = tc.llm.stream

    def fail(prompt, **options):
        if "hansen" in json.loads(prompt):
            raise tc.llm.HGXUnavailable("offline")
        return stream(prompt, **options)

    monkeypatch.setattr(tc.llm, "stream", fail)
    with pytest.raises(RuntimeError, match="HGX unavailable"):
        tc.run(tape, [12], hansen, 1)
    assert not tc.selected(tape, 12).exists()

    def disagree(prompt, **options):
        assert json.loads(prompt)["hansen"]
        return '{"old":"Guidoo","new":"FIDO","reason":"different"}', "", dict(finish_reason="stop")

    monkeypatch.setattr(tc.llm, "stream", disagree)
    tc.run(tape, [12], hansen, 1)
    record = read(tc.selected(tape, 12))
    assert not record["edits"] and record["counts"]["disagree"] == 1 and len(calls) == 1


def test_token_guards_and_packed_clock(sample):
    tape, _, hansen, _ = sample
    for word in ["seven", "Go", "Go-ahead", "Go's", "Go Go"]:
        row = dict(text=word, words=[dict(w=word)])
        assert tc.proposal(row, dict(old="seven" if word == "seven" else "Go", new="FIDO"),
                           {} if word == "Go" else {"fido": "FIDO"}) is None
    from irig_samples import pack, unpack

    sources = Sources(tape, hansen)
    data = sources.motion = pack(8000. + 1.01 * np.arange(256))
    frames = np.array([0, 58, 60, 100])
    result = sources.original(dict(irig_first_tick=5, source=dict(start_seconds=1.)), frames)
    np.testing.assert_allclose(result, unpack(data, 5, 106)[frames] / 8000 - 1)



def test_registered_silence_and_missing_fragment_are_never_evidence(sample):
    from collections import Counter

    tape, _, hansen, _ = sample
    path = tape.path / "source-fragments.tsv"
    stem = tape.name + "_HR1U_CH12_TEST-"
    path.write_bytes(f"delivered_path\tbytes\n{stem}0.wav\t80044\n{stem}1.wav\t160044\n".encode())
    put(tape.path / "hansen-replacements.tsv",
        ("tape\tchannel\tprevious_member\tnext_member\tframes\tstart_frame\tend_frame\n"
         f"{tape.name}\t12\t{stem}0.wav\t{stem}1.wav\t40000\t40000\t80000\n").encode())
    sources = Sources(tape, hansen)
    f, pieces = sources.channel(12)
    assert pieces[1] == (None, 40000)
    assert hansen.syncs(pieces) == [(12.1, "call guido")]
    counts = Counter()
    row = dict(text="Test", words=[dict(w="Test")], sf=79990, ef=96000)
    assert not list(sources.cases([row], f, pieces, counts))
    assert counts["missing_hansen"] == 1


def test_live_correction_integrity(sample):
    tape, _, hansen, _ = sample
    tc.run(tape, [12], hansen, 1)
    patch = tc.selected(tape, 12)
    patch.write_bytes(patch.read_bytes().replace(b"GUIDO", b"UNSAFE"))
    with pytest.raises(ValueError, match="Changed correction"):
        tc.run(tape, [12], hansen, 1)


def test_watch_streams_hgx_fields_as_received(sample, monkeypatch, capsys):
    tape, _, hansen, _ = sample
    monkeypatch.delenv("AIRT_MISSION_STAGE", raising=False)
    seen = []

    def stream(prompt, on_delta, **kwargs):
        on_delta("reasoning", "fixture fragment")
        seen.append(capsys.readouterr().out)
        on_delta("content", '{"old":"Guidoo",')
        seen.append(capsys.readouterr().out)
        on_delta("content", '"new":"guido","reason":"call sign"}')
        return '{"old":"Guidoo","new":"guido","reason":"call sign"}', "ignored", dict(finish_reason="stop")

    monkeypatch.setattr(tc.llm, "stream", stream)
    tc.run(tape, [12], hansen, 1, watch_hgx=True)
    assert seen[0] == '[HGX A15_T510073 CH12 segment 0 ASR attempt 1] "Call Guidoo."\nthinking | fixture fragment'
    assert seen[1] == '\nanswer | {"old":"Guidoo",'
    assert 'ASR+Hansen attempt 1]' in seen[2]
    output = "".join(seen) + capsys.readouterr().out
    assert output.count("fixture fragment") == output.count("call sign") == 2
    assert b"fixture fragment" not in tc.selected(tape, 12).read_bytes()
    with cf.closing(tc.sqlite3.connect(tape.processing / "correction" / f"{tape.name}.sqlite")) as db:
        assert all(b"fixture fragment" not in data for data, in db.execute("SELECT result FROM answers"))
    assert read(tc.selected(tape, 12))["counts"]["corrected"] == 1


def test_watch_grouped_output_and_cache(sample, capsys):
    tape, _, hansen, calls = sample
    tc.run(tape, [12], hansen, 16, watch_hgx=True)
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("[HGX ")]
    assert len(lines) == 4
    assert all(json.loads(line.split("answer | ")[1])["reason"] == "call sign" for line in lines[1::2])
    tc.selected(tape, 12).unlink()
    tc.run(tape, [12], hansen, 16, watch_hgx=True)
    assert "[HGX " not in capsys.readouterr().out and len(calls) == 2


def test_default_does_not_print_hgx_answers(sample, capsys):
    tape, _, hansen, _ = sample
    tc.run(tape, [12], hansen, 1)
    output = capsys.readouterr().out
    assert "[HGX " not in output and "call sign" not in output


def test_watch_concurrent_chunks_and_heartbeat(monkeypatch, capsys):
    now = [10.]
    monkeypatch.setattr(tc.time, "monotonic", lambda: now[0])
    watch = tc.Watch("A15_T510073", "CH02", 16)
    seen = []

    def stream(prompt, on_delta, **kwargs):
        now[0] += 5
        watch.heartbeat()
        on_delta("reasoning", "fixture A")
        seen.append(capsys.readouterr().out)
        on_delta("reasoning", "fixture B")
        on_delta("content", "{}")
        return "{}", "", dict(finish_reason="stop")

    monkeypatch.setattr(tc.llm, "stream", stream)
    watch.stream('{"target":"you"}', 0, 1)
    assert "Waiting for server data (5s)" in seen[0]
    assert "segment 0 ASR attempt 1] thinking | fixture A" in seen[0]
    end = capsys.readouterr().out
    assert "thinking | fixture B\n" in end and "answer | {}" in end


def test_interrupt_does_not_join_stalled_hgx(sample, monkeypatch):
    tape, _, hansen, calls = sample
    entered, release = tc.Event(), tc.Event()
    original_wait, original_stream = tc.wait, tc.llm.stream

    def stalled(*args, **kwargs):
        entered.set()
        release.wait(5)
        return "{}", "", dict(finish_reason="stop")

    def interrupt(*args, **kwargs):
        assert kwargs["timeout"] <= .25
        assert entered.wait(2)
        raise KeyboardInterrupt

    monkeypatch.setattr(tc.llm, "stream", stalled)
    monkeypatch.setattr(tc, "wait", interrupt)
    try:
        start = tc.time.monotonic()
        with pytest.raises(KeyboardInterrupt):
            tc.run(tape, [12], hansen, 1)
        assert tc.time.monotonic() - start < 2
        assert not tc.selected(tape, 12).exists()
    finally:
        release.set()
    monkeypatch.setattr(tc.llm, "stream", original_stream)
    monkeypatch.setattr(tc, "wait", original_wait)
    tc.run(tape, [12], hansen, 1)
    assert len(calls) == 2 and tc.selected(tape, 12).is_file()


@pytest.mark.parametrize("paired,watch,workers", [(False, False, 1), (True, True, 1), (False, True, 16)])
def test_thinking_loop_preserves_segment_and_continues(sample, monkeypatch, capsys, paired, watch, workers):
    tape, directory, hansen, calls = sample
    source = directory / "transcript.json"
    data = read(source)
    data["segments"].append(dict(data["segments"][0], text="Try Guidoo."))
    source.write_bytes(tc.encoded(data))
    original = digest(source)
    stream = tc.llm.stream
    loops = []

    def repeat(prompt, on_delta, **options):
        case = json.loads(prompt)
        if case["target"] != "Call Guidoo." or ("hansen" in case) != paired:
            return stream(prompt, **options)
        loops.append((options["reasoning_effort"], options["max_tokens"]))
        for _ in range(6):
            for piece in ['- "', "O", "&C", '" no.', "\n"]:
                on_delta("reasoning", piece)
        pytest.fail("Should stop inside the sixth repeated line")

    monkeypatch.setattr(tc.llm, "stream", repeat)
    tc.run(tape, [12], hansen, workers, watch_hgx=watch)
    patch = tc.selected(tape, 12)
    saved = read(patch)
    assert saved["counts"]["thinking_loop"] == saved["counts"]["corrected"] == 1
    assert [e["segment"] for e in saved["edits"]] == [1]
    assert digest(source) == original
    assert ("Repeated thinking stopped" in capsys.readouterr().out) == watch
    patch.unlink()
    tc.run(tape, [12], hansen, workers, watch_hgx=watch)
    assert read(patch) == saved and len(calls) == 2 + paired
    assert saved["medium_retries"] == [dict(segment=0, hansen=paired)]
    assert loops == [("high", 12000), ("medium", 12000)]


def test_thinking_loop_closes_real_stream_reader(monkeypatch):
    import io

    def packet(text):
        chunk = {"choices": [{"delta": {"reasoning_content": text}}]}
        return b"data: " + json.dumps(chunk).encode() + b"\n\n"

    class Response(io.BytesIO):
        def close(self):
            self.remaining = self.read()
            super().close()

    response = Response(packet(' - "O&C" no.\n' * 6) + b"data: [DONE]\n")
    monkeypatch.setattr(tc.llm, "hgx_settings", lambda: ("https://offline.invalid", "", tc.llm.HGX_MODEL))
    monkeypatch.setattr(tc.llm.urllib.request, "build_opener",
                        lambda *_: type("Mock", (), {"open": lambda *args, **kw: response})())
    with pytest.raises(tc.ThinkingLoop):
        tc.guarded_stream("fixture", model=tc.llm.HGX_MODEL)
    assert response.closed and response.remaining == b"\ndata: [DONE]\n"


def test_short_and_distinct_repetitions_are_allowed(monkeypatch):
    def stream(prompt, on_delta, **options):
        on_delta("reasoning", "same line\n" * 5)
        for i in range(20):
            on_delta("reasoning", f"similar line {i}\n")
        on_delta("content", "same line\n" * 10)
        return "ok", "", {}

    monkeypatch.setattr(tc.llm, "stream", stream)
    assert tc.guarded_stream("fixture")[0] == "ok"


@pytest.mark.parametrize("paired,agree", [(False, True), (True, True), (True, False)])
def test_medium_retries_only_the_looping_pass(sample, monkeypatch, capsys, paired, agree):
    tape, directory, hansen, _ = sample
    saved = read(directory / "transcript.json")
    saved["segments"].append(dict(saved["segments"][0], text="Next Guidoo."))
    (directory / "transcript.json").write_bytes(tc.encoded(saved))
    attempts = []

    def stream(prompt, on_delta, reasoning_effort, **kwargs):
        case = json.loads(prompt)
        attempts.append((prompt, reasoning_effort))
        if (case["target"] == "Call Guidoo." and ("hansen" in case) == paired
                and reasoning_effort == "high"):
            on_delta("reasoning", ' - "O&C" no.\n' * 6)
            pytest.fail("The high request must close early")
        term = "FIDO" if reasoning_effort == "medium" and not agree else "GUIDO"
        return json.dumps(dict(old="Guidoo", new=term, reason="fixture")), "", dict(finish_reason="stop")

    monkeypatch.setattr(tc.llm, "stream", stream)
    tc.run(tape, [12], hansen, 1, watch_hgx=True)
    efforts = ["high"] * 4
    efforts.insert(2 if paired else 1, "medium")
    assert [level for _, level in attempts] == efforts
    assert attempts[int(paired)][0] == attempts[int(paired) + 1][0]
    output = capsys.readouterr().out
    assert "Retrying at medium." in output and "medium retry]" in output
    path = tc.selected(tape, 12)
    record = read(path)
    assert record["medium_retries"] == [dict(segment=0, hansen=paired)]
    assert [e["segment"] for e in record["edits"]] == ([0, 1] if agree else [1])
    path.unlink()
    tc.run(tape, [12], hansen, 1)
    assert len(attempts) == 5 and read(path) == record
