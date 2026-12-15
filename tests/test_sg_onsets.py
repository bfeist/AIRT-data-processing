import json
import sys
from collections import defaultdict
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import _bootstrap  # noqa: F401
from sg_onsets import (
    align,
    clusters,
    locate,
    main,
    minute_errors,
    programme,
    read,
    scheduled,
    select,
    waveform_index,
)


def event(key, stamp, text, baseline=None):
    return {
        "event_id": key,
        "key": None,
        "stamp": stamp,
        "baseline": stamp if baseline is None else baseline,
        "text": text,
        "who": "CDR",
    }


def test_partial_reel_and_skipped_audio():
    clips = programme(
        [
            {
                "kind": "sg",
                "file": "SG_audio/A15_SG_608-AAA.mp3",
                "start": 110,
                "end": 120,
                "offset": 50,
            }
        ]
    )
    assert list(scheduled(clips, "608-AAA", 50)) == [110]
    assert list(scheduled(clips, "608-AAA", 60)) == []
    run = {
        "source": "255-PAOa-608-AAA",
        "offset": 56,
        "first_center": 40,
        "last_center": 70,
        "peak": 0.81,
    }
    waves = waveform_index(clips, [run])
    assert waves[110] == {(106, 116, "608-AAA", 4)}
    assert not waves[105] and not waves[116]
    assert not waveform_index(clips, [dict(run, offset=0)])


def test_distinct_channels_and_short_replies():
    assert not list(clusters({"t": [(1, "a"), (1, "a"), (1, "b")]}))
    e = event("call", 100, "Ready.")
    hits = {"t": [(102.1, x) for x in range(6)]}
    waves = {102: [(101, 104, "reel", 4.3)]}
    value = locate(e, hits, waves, {})
    assert value == (106.4, "reel", 6, False)
    assert not select([e], {"call": value})
    reply = event("reply", 102, "Roger.")
    assert select([e, reply], {"call": value, "reply": (108.1, "reel", 5, False)}) == {
        "call": 106,
        "reply": 108,
    }
    hits["t"].extend((103.5, x) for x in range(5))
    waves[103] = waves[102]
    assert locate(e, hits, waves, {}) is None


def test_repeated_opening_and_stationary_neighbor():
    first = event("a", 70, "How do you read?", 100)
    second = event("b", 100, "How do you read?")
    occurrence = (70.4, "reel", 7, True)
    assert select([first, second], {"a": occurrence, "b": occurrence}) == {"a": 70}
    assert not select(
        [first, event("c", 101, "Okay.")], {"a": (102.2, "reel", 8, True)}
    )


def test_minute_error_needs_two_confirmed_anchors():
    rows = [event(str(i), i, "This is a transmission") for i in (30, 33, 37)]
    result = {"30": (90.1, "reel", 5, True)}
    minute_errors(rows, result, defaultdict(dict), {})
    assert "33" not in result
    result["37"] = (97.3, "reel", 6, True)
    minute_errors(rows, result, defaultdict(dict), {})
    assert result["33"] == (93.2, "reel", 0, False)


def test_afj_direct_only_and_unmatched_rows(tmp_path, monkeypatch):
    """An AFJ ground table can be processed before any 30-track delivery."""
    monkeypatch.setattr("sg_onsets.ROOT", tmp_path)
    manifest = tmp_path / "MISSION_DATA/7/catalog/sg_web/manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        json.dumps(
            {
                "segments": [
                    {
                        "kind": "sg",
                        "file": "SG_audio/A07_SG_255-avt-07-03001.mp3",
                        "start": 100,
                        "end": 150,
                        "offset": 500,
                    },
                ]
            }
        ),
        newline="\n",
    )
    events = tmp_path / "afj_ground.tsv"
    events.write_text(
        "block_key\tget_seconds\tspeaker_label\ttext\n"
        "a\t101\tCrew\tWe have the signal.\n"
        "b\t109\tGround\tYou are looking good.\n"
        "c\t200\tCrew\tThis is outside coverage.\n",
        newline="\n",
    )
    direct = tmp_path / "observed.tsv"
    direct.write_text(
        "event_id\treel\tfile_s\tasr_text\n"
        "a\t255-avt-07-03001\t504.1\twe have the signal\n"
        "b\t255-avt-07-03001\t512.3\tyou are looking good\n"
        "c\t255-avt-07-03001\t600\tthis is outside coverage\n",
        newline="\n",
    )
    output, audit = tmp_path / "aligned.tsv", tmp_path / "audit.tsv"
    main(
        [
            "--mission",
            "7",
            str(events),
            str(output),
            "--direct",
            str(direct),
            "--timing-audit",
            str(audit),
        ]
    )
    rows = list(read(output))
    assert [(r["event_id"], r["stamp"], r["get_seconds"]) for r in rows] == [
        ("a", "101", "104"),
        ("b", "109", "112"),
        ("c", "200", "200"),
    ]
    assert rows[0]["text"] == "We have the signal."
    assert list(read(audit))[2]["selected"] == ""
    assert b"\r" not in output.read_bytes() + audit.read_bytes()


def test_waveform_only_uses_selected_bank_and_full_tape_id(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "segments": [
                    {
                        "kind": "sg",
                        "reel": "long-reel-name",
                        "file": "mixed.mp3",
                        "start": 100,
                        "end": 150,
                        "offset": 0,
                    },
                ]
            }
        ),
        newline="\n",
    )
    runs = tmp_path / "runs.csv"
    runs.write_text(
        "source,offset,first_center,last_center,peak\nlong-reel-name,97,3,10,0.88\n",
        newline="\n",
    )
    key = ["tape\thead\tdelivered_channel\tfinal_wav"]
    for i in range(5):
        channel = f"CH{i:02}"
        key.append(f"A7_T1\tHR2U\t{channel}\t{channel}/file.wav")
        (tmp_path / channel).mkdir()
        (tmp_path / channel / "timed_transcript.tsv").write_text(
            "segment\t1\t\tWe have the signal.\t0\t1\t0\t1\t102.1\t103\t0\t1\t1\taligned\n",
            newline="\n",
        )
    (tmp_path / "tape_channel_key.tsv").write_text("\n".join(key) + "\n", newline="\n")
    events = [event("call", 102, "We have the signal.")]
    assert align(events, manifest, runs=runs, final=tmp_path) == {"call": 105}
    assert align(events, manifest, runs=runs, final=tmp_path, heads=("HR1",)) == {}
    with pytest.raises(ValueError, match="go together"):
        align(events, manifest, runs=runs)
    with pytest.raises(ValueError, match="No alignment evidence"):
        align(events, manifest)
