"""Automatic stage 10 tests with no live model or mission store."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/30-track"))
import one_tape as ot
from tape_metadata import table
import channelid_auto as auto
from final_channel_key import delivery_name


def fixture():
    tracks = {d: dict(label=f"Loop + {d}", position=f"POS {d}") for d in range(1, 31)}
    truth = auto.shared.mapping(3, [7, 26], range(2, 31))
    ev = dict(tape="A7_T9", version="fixture", settings={}, head="HR2U", recorder="HR2",
              channels={}, provenance={}, anchors=dict(channel=3, hits=20, ranking=[[3, 20]], share=1, hourly=[]))
    heads = dict(timecode_channel=30, anchors="example", interval_s=900, channels={})
    answers = {}
    for d, track in truth.items():
        name = f"A7_T9_HR2U_CH{d}_WRONG_296-08-47-00_296-12-23-26.wav"
        ev["provenance"][str(d)] = dict(source_filename=name, transcript_sha256="x", content_sha256="y")
        ev["channels"][str(d)] = dict(words=100, own_words=20)
        answers[d] = dict(candidates=[dict(channel=track if d not in (25, 30) else 29, p=.95)],
                          summary="", callsigns=[], evidence=[])
        heads["channels"][str(d)] = dict(rows=("E" if track % 2 else "L") * 4,
                                         basis=["measured"] * 4)
    heads["channels"]["25"]["basis"] = ["mixed-dominant"] * 4
    return ev, answers, tracks, heads


def test_reverse_gaps_clock_and_mixed():
    result = auto.solve(*fixture(), 30, "fixture")
    auto.validate(result, 30)
    assert result["shared"]["group_missing"] == [7, 26]
    assert result["true_channels_not_delivered"] == [7, 26]
    assert result["delivered_channels_without_true_track"] == [2]
    assert result["channels"]["30"]["true_channel"] == 1
    assert delivery_name(result, "CH30") == "A7_T9_CH01_Loop_1_origCH30.wav"
    assert delivery_name(result, "CH02") == "A7_T9_unmapped_origCH02.wav"
    mixed = result["channels"]["25"]
    assert mixed["confidence"] == "low" and mixed["alternatives"][0][0] == 7
    assert result["true_channels"][5]["confidence"] == "low"
    result["confirmed"] = 0
    with pytest.raises(ValueError):
        auto.validate(result, 30)


def test_inferred_is_not_a_direct_vote():
    ev, answers, tracks, heads = fixture()
    heads["channels"]["25"]["basis"] = ["inferred"] * 4
    heads["channels"]["8"]["rows"] = "LLEE"
    result = auto.solve(ev, answers, tracks, heads, 30, "fixture")
    assert abs(result["channels"]["25"]["posterior"] - .5) < .02
    assert "row conflict" in result["channels"]["8"]["warnings"]
    with pytest.raises(ValueError, match="Clock"):
        auto.solve(ev, answers, tracks, heads, 29, "fixture")


def test_layout_review_counts_direct_majorities_but_retains_all_warnings():
    result = auto.solve(*fixture(), 30, "fixture")
    flagged = [result["channels"][str(d)] for d in range(4, 10)]
    for channel in flagged:
        opposite, expected = ("E", "L") if channel["true_channel"] % 2 == 0 else ("L", "E")
        channel.update(warnings=["row conflict"], rows=opposite + expected * 3,
                       basis=["measured"] * 4, confidence="low")
    auto.validate(result, 30)
    for channel in flagged:
        channel["rows"] = channel["rows"][0] * 4
        channel["basis"] = ["inferred"] * 4
    auto.validate(result, 30)
    for channel in flagged:
        assert channel["confidence"] == "low" and "row conflict" in channel["warnings"]
        channel["basis"] = ["measured"] * 4
    with pytest.raises(ValueError, match="independent support"):
        auto.validate(result, 30)


def test_non_irig_needs_annotation():
    data = fixture()
    result = auto.solve(*data, None, "fixture", {30: -10})
    assert result["channels"]["30"]["true_channel"] != 1
    result["anchor"]["consistent"] = None
    with pytest.raises(ValueError):
        auto.validate(result, None)


def readout_tie():
    ev, answers, tracks, heads = fixture()
    examples = [[4 * t, f"Channel {t}, loop, position {t}."] for t in range(11, 17)]
    ev["anchors"].update(channel=2, ranking=[[2, 20], [3, 4]], share=.83, examples={"2": examples})
    answers[2]["candidates"] = [dict(channel=30, p=.95)]
    # Weak adjacent speech, with rows favoring a second gap at track 26.
    for d in range(3, 7):
        answers[d]["candidates"] = [dict(channel=0, p=1.)]
        heads["channels"][str(d)]["basis"] = ["measured"] * 2 + ["inferred"] * 2
    answers[6]["candidates"] = [dict(channel=26, p=.3)]
    return ev, answers, tracks, heads


def test_consecutive_sheet_matches_resolve_only_close_clock_anchored_fit():
    result = auto.solve(*readout_tie(), 30, "fixture")
    auto.validate(result, 30)
    review = result["anchor"]["sheet_tiebreak"]
    assert review["previous_missing"] == [7, 26] and review["previous_d0"] == 3
    assert 0 < review["previous_margin_nats"] < review["bonus_nats"]
    assert result["shared"]["group_missing"] == [7]
    assert result["channels"]["2"]["true_channel"] == 30
    assert result["channels"]["2"]["alternatives"][0][0] == 0
    assert result["channels"]["30"]["true_channel"] == 1
    assert "11/11 at 44 s" in auto.markdown(result)
    assert auto.measured_conflict(result["channels"]["3"])
    result["confirmed"] = 3
    with pytest.raises(ValueError, match="independent support"):
        auto.validate(result, 30)


@pytest.mark.parametrize("case", ["rival", "wrong position", "time gap", "weak", "inferred", "wide margin"])
def test_readout_conflict_stays_held_without_corroboration(case):
    ev, answers, tracks, heads = readout_tie()
    examples = ev["anchors"]["examples"]
    if case == "rival":
        examples["3"] = examples["2"]
    elif case == "wrong position":
        examples["2"][2][1] = "Channel 13, loop, Channel 14, position 13."
    elif case == "time gap":
        examples["2"][2][0] += 100
    elif case == "weak":
        ev["anchors"].update(share=.6, ranking=[[2, 20], [3, 9], [4, 4]])
    elif case == "inferred":
        heads["channels"]["2"]["basis"] = ["inferred"] * 4
    else:
        answers[6]["candidates"] = [dict(channel=26, p=.1)]
    result = auto.solve(ev, answers, tracks, heads, 30, "fixture")
    assert "sheet_tiebreak" not in result["anchor"]
    assert result["anchor"]["consistent"] is False
    with pytest.raises(ValueError, match="independent support"):
        auto.validate(result, 30)


def test_strata_default_ignores_hgx_and_generic_environment(monkeypatch):
    env = dict(HGX_URL="http://test", HGX_API_KEY="test", STRATA_MODEL="old", STRATA_URL="http://old")
    monkeypatch.setattr(auto.llm, "load_env", lambda: env)
    assert auto.llm.settings() == ("http://192.168.0.2:47832/v1", "", "glimmer-ud-q4_k_xl")
    env["AIRT_STRATA_MODEL"] = "fixture"
    assert auto.llm.model_id() == auto.llm.settings()[2] == "fixture"


def test_cached_assessment_integrity(tmp_path, monkeypatch):
    calls = []
    content = json.dumps(dict(candidates=[dict(channel=6, p=.8)]))

    def stream(prompt, **kwargs):
        calls.append(prompt)
        return content, "", dict(finish_reason="stop", model="fixture")

    monkeypatch.setattr(auto.llm, "stream", stream)
    dest = tmp_path / "answer.json"
    for _ in range(2):
        assert auto.assess("speech", dest, "fixture")["candidates"][0]["channel"] == 6
    assert calls == ["speech"]
    assert b"\r" not in dest.read_bytes()
    for text, model in [("new", "fixture"), ("speech", "other")]:
        with pytest.raises(ValueError):
            auto.assess(text, dest, model)
    record = ot.read(dest)
    record["parsed"]["summary"] = "replacement"
    dest.write_bytes(ot.encoded(record))
    with pytest.raises(ValueError):
        auto.assess("speech", dest, "fixture")


def test_partial_clock_must_be_native_and_match_selected_rows(tmp_path, monkeypatch):
    import interval_timing

    tape = ot.Tape(tmp_path, "A7_T9")
    heads = dict(timecode_channel=28)
    rows = tape.path / "timing/head_rows.json"
    decode = interval_timing.folder(tape) / "decode.json"
    ot.put(rows, ot.encoded(heads))
    ot.put(decode, ot.encoded(dict(channel=28, strict=4567)))
    native = dict(authority="native", intervals=[[20, 5000, 100]],
                  rows=ot.digest(rows), decode=ot.digest(decode))
    plan = dict(method="interval_timing_v1", evidence=dict(native=native))
    monkeypatch.setattr(interval_timing, "reference", lambda t: native.copy())
    assert auto.clock_anchor(tape, plan, heads) == (28, 4567)
    for change in (dict(intervals=[]), dict(authority="independent-sg")):
        other = dict(plan, evidence=dict(native=native | change))
        assert auto.clock_anchor(tape, other, heads) == (None, None)
    with pytest.raises(ValueError, match="disagree"):
        auto.clock_anchor(tape, plan, dict(timecode_channel=29))
    rows.write_bytes(b"{}")
    with pytest.raises(ValueError, match="Changed"):
        auto.clock_anchor(tape, plan, heads)


def test_mapping_dispatch_and_resume(tmp_path, monkeypatch):
    tape = ot.Tape(tmp_path, "A7_T9")
    sheet = tmp_path / "7/catalog/A7_T9-track-sheet.json"
    ev, answers, tracks, heads = fixture()
    # Catalog sheets can name a local photo. The saved manifest keeps its basename.
    ot.put(sheet, json.dumps(dict(tracks=tracks, source="D:/Tape images/A7/sheet.jpg",
                                  sha256="original")).encode())
    ot.put(tape.path / "timing/head_rows.json", ot.encoded(heads))
    ot.put(tape.path / "originals.tsv", table("archived_wav", [[x["source_filename"]]
                                                               for x in ev["provenance"].values()]))
    plan = dict(method="irig_timecode_frame_anchored", evidence=dict(timecode_channel=30, strict_frames=1200))
    monkeypatch.setattr(tape, "timing", lambda: (plan, None))
    monkeypatch.setattr(ot, "MISSIONS", tmp_path)
    monkeypatch.setattr("verified_irig.selected", lambda tape: True)
    calls = []
    manifest = dict(sheet=ot.read(sheet), rows="before")

    def prepare(*args):
        calls.append("assess")
        files = {}
        for d, answer in answers.items():
            files[str(d)] = tmp_path / f"{d}.json"
            ot.put(files[str(d)], ot.encoded(dict(model="fixture", key="", prompt_version="v1",
                                                  prompt="", content="", meta={}, parsed=answer)))
        ot.put(tmp_path / "evidence.json", ot.encoded(ev))
        return tmp_path, manifest, ev, answers, files

    monkeypatch.setattr(auto, "prepare", prepare)
    monkeypatch.setattr(auto, "inputs", lambda t, s: dict(manifest, sheet=s))
    args = SimpleNamespace(stage="mapping", workers=2, maps=None, assessments=None)
    for _ in range(2):
        ot.finish(args, ot.Job(tape.processing, tape.name), tape, tmp_path)
    assert calls == ["assess"]
    assert ot.read(tape.path / "identification/inputs.json")["sheet"]["source"] == "sheet.jpg"
    ot.put(sheet, json.dumps(dict(manifest["sheet"], sha256="changed")).encode(), replace=True)
    with pytest.raises(ValueError, match="Changed"):
        ot.finish(args, ot.Job(tape.processing, tape.name), tape, tmp_path)
    ot.put(sheet, json.dumps(manifest["sheet"]).encode(), replace=True)
    manifest["rows"] = "after"
    with pytest.raises(ValueError, match="Changed"):
        ot.finish(args, ot.Job(tape.processing, tape.name), tape, tmp_path)


def test_run_orders_identification_after_retime(tmp_path, monkeypatch):
    tape = ot.Tape(tmp_path, "A7_T9")
    calls = []
    monkeypatch.setattr("verified_irig.selected", lambda tape: True)
    monkeypatch.setattr(tape, "timing", lambda: (dict(artifacts={"head_rows.json": "x"}), None))
    for name in ("timing", "transcribe", "correct_transcripts", "retime", "deliver"):
        monkeypatch.setattr(ot, name, lambda *a, step=name, **kw: calls.append(step))

    def identify(t, *args):
        calls.append("identify")
        ot.put(t.path / "channel-map.json", b"{}")

    monkeypatch.setattr(auto, "identify", identify)
    args = SimpleNamespace(stage="run", workers=2, maps=None, assessments=None, final=None)
    ot.finish(args, ot.Job(tape.processing, tape.name), tape, tmp_path / "audio")
    assert calls == ["timing", "transcribe", "correct_transcripts", "retime", "identify", "deliver"]


def test_pi_hgx_selection(tmp_path, monkeypatch):
    import io
    llm = auto.llm
    config = tmp_path / "models.json"
    monkeypatch.setattr(llm, "PI_MODELS", config)
    monkeypatch.setattr(llm, "load_env", lambda: {})
    assert llm.preferred_model() == llm.DEFAULT_MODEL
    provider = dict(baseUrl="https://test.invalid/api/", apiKey="fixture-pi-key",
                    models=[dict(id=llm.HGX_MODEL)])
    config.write_bytes(json.dumps({"providers": {"hgx-emss-proxy": provider}}).encode())
    offered = []

    def response(request, timeout):
        assert request.full_url == "https://test.invalid/api/models"
        assert request.get_header("Authorization") == "Bearer fixture-pi-key"
        return io.BytesIO(json.dumps({"data": offered}).encode())

    monkeypatch.setattr(llm, "_open_hgx", response)
    assert llm.preferred_model() == llm.DEFAULT_MODEL
    offered.append(dict(id=llm.HGX_MODEL))
    assert llm.preferred_model() == llm.HGX_MODEL
    assert llm.settings()[1] == ""


def test_hgx_first_and_mid_pass_outage(tmp_path, monkeypatch):
    from contextlib import nullcontext
    llm = auto.llm
    tape = ot.Tape(tmp_path, "A7_T9")
    status = ot.Job(tape.processing, tape.name)
    sheet = dict(sheet="recorder", tracks={"1": dict(label="time", position="")})
    channels = {"2": dict(excerpt=["a"]), "3": dict(excerpt=["b"])}
    monkeypatch.setattr(auto, "inputs", lambda t, s: dict(sheet=s, sources=channels))
    monkeypatch.setattr(auto, "evidence", lambda *args: dict(tape=tape.name, channels=channels))
    monkeypatch.setattr(llm, "build_prompt", lambda *args: args[-1][0])
    monkeypatch.setattr(llm, "preferred_model", lambda: llm.HGX_MODEL)
    monkeypatch.setattr(llm, "load_env", lambda: {})
    calls, switches = [], []
    monkeypatch.setattr(auto, "gpu", lambda *a, **kw: switches.append(True) or nullcontext())
    def stream(prompt, *, model, **kwargs):
        calls.append((prompt, model))
        if model == llm.HGX_MODEL and prompt == "b" and len(calls) == 2:
            raise llm.HGXUnavailable("offline")
        return '{"candidates":[{"channel":0,"p":1}]}', "", dict(model=model, finish_reason="stop")
    monkeypatch.setattr(llm, "stream", stream)
    for expected in (llm.DEFAULT_MODEL, llm.HGX_MODEL, llm.HGX_MODEL):
        *_, paths = auto.prepare(tape, sheet, 1, status)
        assert {ot.read(p)["model"] for p in paths.values()} == {expected}
    assert switches == [True]
    assert calls == [("a", llm.HGX_MODEL), ("b", llm.HGX_MODEL), ("a", llm.DEFAULT_MODEL),
                     ("b", llm.DEFAULT_MODEL), ("b", llm.HGX_MODEL)]


def test_identical_quiet_prompts_and_changed_sheet(tmp_path, monkeypatch):
    import strata_gpu
    import tape_metadata

    switches = []
    monkeypatch.setattr(auto.llm, "PI_MODELS", tmp_path / "missing.json")
    monkeypatch.setattr(tape_metadata, "ROOT", tmp_path)
    monkeypatch.setattr(strata_gpu, "switch", lambda load: switches.append(load))
    tape = ot.Tape(tmp_path, "A7_T9")
    status = ot.Job(tape.processing, tape.name)
    sheet = dict(sheet="recorder", tracks={"1": dict(label="time", position="")})
    stats = dict(words=0, own_words=0, local_shared_words=0, broadcast_words=0, excerpt=[])
    channels = dict.fromkeys(["2", "3"], stats)
    monkeypatch.setattr(auto, "inputs", lambda t, s: dict(sheet=s, sources=channels))
    monkeypatch.setattr(auto, "evidence", lambda *args: dict(tape=tape.name, channels=channels))
    monkeypatch.setattr(auto.llm, "load_env", lambda: dict(AIRT_STRATA_MODEL="fixture"))
    calls = []

    def stream(prompt, **kwargs):
        calls.append(prompt)
        return '{"candidates":[{"channel":0,"p":1}]}', "", dict(model="fixture", finish_reason="stop")

    monkeypatch.setattr(auto.llm, "stream", stream)
    for _ in range(2):
        root, _, _, answers, _ = auto.prepare(tape, sheet, 6, status)
        assert set(answers) == {2, 3}
    assert switches == [True]  # The second pass was entirely cached.
    assert len(calls) == 1
    sheet["tracks"]["1"]["position"] = "new"
    assert auto.prepare(tape, sheet, 6, status)[0] != root
    assert len(calls) == 2
    (root / "evidence.json").write_bytes(b"{}")
    sheet["tracks"]["1"]["position"] = ""
    with pytest.raises(ValueError):
        auto.prepare(tape, sheet, 6, status)
