"""No archive access required. Exercise the real edit and synthetic discontinuities."""

import json
import shutil
import struct
import subprocess
from pathlib import Path

import numpy as np
import pytest
from video_phrases import dialogue
from video_review import REVIEWS, cue_list, playlist, soundtrack
from video_scan import scan
from video_sources import CATALOG, movie_header_first, read_table, sources
from video_stage import stage
from video_sync import anchors, reference
from video_timeline import VIDEO_ROOT, active, build, compile_index, fit, render, timing_breaks


def test_real_edit():
    index = compile_index()
    assert json.loads(render(index)) == index
    assert index["muted"]
    assert not active(index, -30)
    assert len(active(index, -15)) == 2
    launch = active(index, 0)
    assert set(launch) == {f"launch-{i}" for i in range(1, 9)}
    assert all(abs(t - 36.55233) < 0.0001 for t in launch.values())
    assert "launch-4" not in active(index, 20)
    assert not active(index, 100)
    assert set(active(index, 522000)) == {"eva2-rover"}
    assert not active(index, 524875)
    assert active(index, 0) == launch
    assert "launch-1" not in active(index, index["clips"][0]["end"])
    assert VIDEO_ROOT == Path("N:/Projects/Apollo/media.apolloinrealtime.org/A15/video")
    web = compile_index(web=True)
    approved = [r for r in read_table(CATALOG / "web.tsv") if r["status"] == "approved"]
    assert {c["id"] for c in web["clips"]} == {r["id"] for r in approved}
    assert set(active(web, 0)) == set(launch) | {"bbc-launch"}
    for clip in web["clips"]:
        assert clip["file"] == f"{clip['id']}.mp4"
        assert clip["offset"] == 0
        assert "source" not in clip
    assert not active(web, 524875)


def test_review_chapters(tmp_path):
    clips = {c["id"]: c for c in compile_index()["clips"]}
    for name, (_, _, ids) in REVIEWS.items():
        start = min(clips[key]["start"] for key in ids)
        end = max(clips[key]["end"] for key in ids)
        cues = cue_list(name, start, end)
        assert cues[0][0] == 0
        assert cues[-1][0] < (end - start) * 1000
        if name == "launch":
            assert cues[2][0] == 31003 and "Tower clear" in cues[2][1]
    playlist(tmp_path)
    assert (tmp_path / "Apollo 15 review.m3u8").read_text(encoding="utf-8").count(
        ".mp4"
    ) == 3


def test_review_follows_reference_cut(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "segments": [
                    {
                        "kind": "sg",
                        "file": "A15_SG_test.mp3",
                        "offset": 0,
                        "start": -1,
                        "end": 0,
                    },
                    {
                        "kind": "sg",
                        "file": "A15_SG_test.mp3",
                        "offset": 2,
                        "start": 0,
                        "end": 1,
                    },
                ]
            }
        )
    )
    x = np.arange(24000, dtype="<i2")
    x.tofile(tmp_path / "test.s16")
    (tmp_path / "test.receipt").write_text('{"gain_db": 0}')
    assert np.array_equal(
        soundtrack(-0.5, 0.5, tmp_path, manifest), np.r_[x[4000:8000], x[16000:20000]]
    )
    with pytest.raises(ValueError, match="Incomplete"):
        soundtrack(-2, 1, tmp_path, manifest)


def test_measured_break():
    points = read_table(CATALOG / "anchors.tsv")
    breaks = list(timing_breaks(points))
    assert len(breaks) == 46
    assert any(
        b["source"] == "D04-T02-P02"
        and b["left_s"] == 980
        and b["offset_change_s"] == 5.175
        for b in breaks
    )
    with pytest.raises(ValueError, match="jump"):
        fit([p for p in points if p["source"] == "D04-T02-P02"], 900, 1100)


def manual():
    return {
        "id": "silent",
        "source": "M5-255_SE_66_148",
        "status": "approved",
        "in_s": "5",
        "out_s": "25",
        "title": "Test",
        "stream": "",
        "get_start_s": "-5",
        "get_end_s": "5",
        "fit_in_s": "",
        "fit_out_s": "",
        "evidence": "Synthetic visual markers",
        "web_file": "A15/test.mp4",
        "web_offset_s": "1",
    }


def test_manual_silent_and_same_file_cut():
    first = manual()
    second = {
        **first,
        "id": "next",
        "in_s": "60",
        "out_s": "70",
        "get_start_s": "5",
        "get_end_s": "15",
        "web_offset_s": "56",
    }
    draft = {**first, "id": "draft", "status": "draft"}
    index = build(sources(), [second, draft, first], [], web=True)
    assert index["baseUrl"] == "https://media.apolloinrealtime.org/A15/video/"
    assert [c["file"] for c in index["clips"]] == ["test.mp4"] * 2
    assert active(index, -5) == {"silent": 1}
    assert active(index, 0) == {"silent": 11}
    assert active(index, 5) == {"next": 56}
    assert active(index, 15) == {}


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("get_end_s", "nan"),
        ("get_end_s", "-5"),
        ("in_s", "-1"),
        ("out_s", "9000"),
        ("web_file", "A15/../bad.mp4"),
        ("web_offset_s", "-2"),
        ("stream", "0"),
    ],
)
def test_invalid_edits(key, bad):
    with pytest.raises(ValueError):
        build(sources(), [{**manual(), key: bad}], [], web=True)


def test_reject_duplicate_and_sparse():
    with pytest.raises(ValueError, match="duplicate"):
        build(sources(), [manual(), manual()], [])
    with pytest.raises(ValueError, match="sparse"):
        fit([{"file_s": t, "get_s": t + 1} for t in [1, 5, 30]], 0, 35)


def test_sg_alignment_skips_gaps_and_ignores_hum(tmp_path):
    hz = 8000
    audio = np.random.default_rng(8).normal(0, 2000, 32 * hz).astype("<i2")
    audio.tofile(tmp_path / "test.s16")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "segments": [
                    {
                        "kind": "sg",
                        "file": "SG_audio/A15_SG_test.mp3",
                        "start": -6,
                        "end": 6,
                        "offset": 2,
                    },
                    {"kind": "capcom", "start": 6, "end": 10},
                    {
                        "kind": "sg",
                        "file": "SG_audio/A15_SG_test.mp3",
                        "start": 10,
                        "end": 24,
                        "offset": 18,
                    },
                ]
            }
        )
    )
    ref, spans = reference(-6, 24, tmp_path, manifest)
    x = audio[2 * hz :] + 6000 * np.sin(2 * np.pi * 60 * np.arange(30 * hz) / hz)
    hits = list(anchors(x.astype("<i2").tobytes(), 0.25, ref, spans, -6, 4))
    assert hits and hits[0]["get_s"] == -2 and hits[-1]["get_s"] >= 14
    assert all(h["file_s"] - h["get_s"] == 6.25 for h in hits)
    assert not any(2 < h["get_s"] < 14 for h in hits)


def test_phrases_ambiguous_and_negative(tmp_path):
    path = tmp_path / "words"
    path.write_bytes(
        b"-000010|PAO|one two three four five six seven|\n0000000|CDR|one two three four five six|\n"
    )
    index = dialogue(path)
    assert index["one two three four five six"] is None
    assert index["two three four five six seven"] == -10


def test_header_order(tmp_path):
    path = tmp_path / "movie.mp4"
    path.write_bytes(struct.pack(">I4sQI4s", 1, b"free", 16, 8, b"moov"))
    assert movie_header_first(path) == "yes"
    path.write_bytes(struct.pack(">I4s", 8, b"mdat"))
    assert movie_header_first(path) == "no"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requires FFmpeg")
def test_dark_slate_and_cuts(tmp_path):
    path = tmp_path / "test.mkv"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            (
                "color=black:s=160x120:d=1[a];color=white:s=160x120:d=2[b];"
                "color=black:s=160x120:d=1[c];[a][b][c]concat=n=3:v=1:a=0"
            ),
            str(path),
        ],
        check=True,
    )
    events = scan(path, 4)
    assert [(e["start_s"], e["end_s"]) for e in events if e["event"] == "dark"] == [
        (0, 1),
        (3, 4),
    ]
    assert [e["start_s"] for e in events if e["event"] == "scene"] == [1, 3]


@pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="requires FFmpeg"
)
def test_stage_approved_only(tmp_path):
    path = tmp_path / "finished/A15/test.mp4"
    path.parent.mkdir(parents=True)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=160x120:d=2",
            "-c:v",
            "libx264",
            "-movflags",
            "+faststart",
            str(path),
        ],
        check=True,
    )
    dest = tmp_path / "share"
    edit = manual()
    with pytest.raises(ValueError, match="time range"):
        stage(build(sources(), [edit], [], web=True), tmp_path / "finished", dest)
    edit.update(out_s="6", get_end_s="-4")
    index = build(sources(), [edit], [], web=True)
    with pytest.raises(ValueError, match="Changed rendition"):
        stage(index, tmp_path / "finished", dest, expected={"A15/test.mp4": "0" * 64})
    assert not (dest / "test.mp4").exists()
    stage(index, tmp_path / "finished", dest)
    stage(index, tmp_path / "finished", dest, check=True)
    target = dest / "test.mp4"
    assert target.read_bytes() == path.read_bytes()
    target.write_bytes(b"other")
    with pytest.raises(ValueError, match="already staged"):
        stage(index, tmp_path / "finished", dest)
    assert target.read_bytes() == b"other"
