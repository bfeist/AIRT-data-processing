import json

import pytest
from sg_media import CATALOG, export_index
from sg_timeline import Clip, fallback, get, resolve


def test_export_index(tmp_path):
    edit = (CATALOG / "manifest.json").read_bytes()
    export_index(tmp_path, edit)
    target = tmp_path / "indexes/sgAudio.json"
    assert target.read_bytes() == edit
    target.write_bytes(b"{}")
    with pytest.raises(ValueError):
        export_index(tmp_path, edit, check=True)
    assert target.read_bytes() == b"{}"


def test_get():
    assert get("-002:22:19.406") == pytest.approx(-8539.406)
    assert get("295:11:53") == 1062713


def test_goss_delivery():
    from sg_goss import check, clips, maps, name
    from sg_media import filename

    records = json.loads((CATALOG / "encodes.json").read_bytes())
    check(records)
    rows = json.loads((CATALOG / "manifest.json").read_bytes())["segments"]
    by_file = {r["file"]: r for r in records}
    assert len(maps()) == 5
    for reel, fit in maps().items():
        record = by_file[filename(name(reel))]
        knots = fit["knots"]
        assert record["duration"] == pytest.approx(
            knots[-1][1] - knots[0][1], abs=0.002
        )
        index = next(
            i for i, s in enumerate(rows) if s["file"] == "SG_audio/" + record["file"]
        )
        row = rows[index]
        assert rows[index - 1]["end"] == row["start"] == fit["start"]
        assert rows[index + 1]["start"] == row["end"] == fit["end"]
        assert row["start"] - row["offset"] == pytest.approx(knots[0][1], abs=0.001)
    assert sum(s.end - s.start for s in clips()) == 27775
    record["goss_sha256"] = "stale"
    with pytest.raises(ValueError, match="GOSS timing edition"):
        check(records)


def test_replay_interrupts_at_original_time_only():
    primary = Clip(0, 10, 2, "a")
    replay = Clip(3, 5, 99, "b", priority=0)
    result = resolve([primary, replay])
    assert [(r.file, r.start, r.end, r.offset) for r in result] == [
        ("a", 0, 3, 2),
        ("b", 3, 5, 99),
        ("a", 5, 10, 7),
    ]


def test_fallback_priority_and_precise_offsets(tmp_path):
    f = tmp_path / "ranges.csv"
    f.write_text("T1|HR1L|||14|-15|95|0\nT2|HR1U|||15|0.125|90|22.5\n", newline="\n")
    result = resolve([*fallback(f), Clip(-1, 20, 240, "sg")])
    assert [r.channel for r in result] == [14, 0, 15, 14]
    assert result[2].offset == 42.375
    assert result[3].offset == 105
    assert result[-1].end == 95


def test_mission_manifest():
    data = json.loads((CATALOG / "manifest.json").read_text())
    lengths = {
        "SG_audio/" + r["file"]: r["duration"]
        for r in json.loads((CATALOG / "encodes.json").read_text())
    }
    prev = data["start"]
    played = {}
    for r in data["segments"]:
        assert prev <= r["start"] < r["end"] <= data["end"]
        prev = r["end"]
        assert r["offset"] >= 0
        if r["kind"] == "sg":
            assert r["offset"] + r["end"] - r["start"] <= lengths[r["file"]] + 0.002
            a = r["offset"]
            b = a + r["end"] - r["start"]
            intervals = played.setdefault(r["file"], [])
            assert all(min(b, y) - max(a, x) <= 0.002 for x, y in intervals)
            intervals.append((a, b))
        else:
            assert r["kind"] == "capcom" and r["channel"] in (14, 15)
            assert r["file"].startswith("MOCR_audio/")

    def at(t):
        return next(r for r in data["segments"] if r["start"] <= t < r["end"])

    assert set(played) == set(lengths)
    assert at(0)["file"].endswith("540-AAA.mp3")
    assert at(get("055:47:11"))["timing"] == "replay"
    for t, reel, offset in [
        ("070:55:06", 553, 7242),
        ("071:11:40", 553, 7343),
        ("192:48:37", 582, 5620),
        ("192:56:34", 582, 5889),
        ("193:05:43", 582, 6423),
        ("261:31:34", 652, 326),
    ]:
        row = at(get(t))
        assert row["file"].endswith(f"{reel}-AAA.mp3")
        assert row["offset"] + get(t) - row["start"] == pytest.approx(offset, abs=1)
    assert at(696500)["kind"] == "capcom"
    # Live Hadley calls survive on track 3 under the briefing and before
    # the announced goodnight playback. Never date the calls from the repeat.
    for time in ("107:31:15", "109:58:12"):
        assert at(get(time))["file"].endswith("626-TR3.mp3")
    assert at(get("110:01:02"))["file"].endswith("626-AAA.mp3")
    for time in ("132:54:00", "133:27:30", "133:56:00", "134:55:00"):
        assert at(get(time))["file"].endswith("630-AAA.mp3")
    assert at(get("133:45:55"))["channel"] == 15
    for time in ("133:48:48", "133:52:10", "134:03:35"):
        assert at(get(time))["file"].endswith("630-TR4.mp3")
    assert at(get("218:26:25"))["file"].endswith("586-AAA.mp3")
    assert at(get("219:02:36"))["channel"] == 15
    assert at(get("104:42:28"))["file"].endswith("560-AAA.mp3")
    assert at(get("295:11:53"))["file"].endswith("600-AAA.mp3")


def test_nara_programme():
    from sg_nara_programme import check, clips

    check(json.loads((CATALOG / "encodes.json").read_bytes()))
    rows = json.loads((CATALOG / "manifest.json").read_bytes())["segments"]
    for clip in clips():
        row = next(s for s in rows if s["start"] == round(clip.start, 3))
        assert row["file"] == clip.file and row["timing"] == "irig"
        assert row["offset"] == clip.offset and row["end"] == round(clip.end, 3)
    for t, reel in [(162030, 548), (241210, 619), (663000, 639)]:
        row = next(s for s in rows if s["start"] <= t < s["end"])
        assert row["file"].endswith(f"{reel}-AAA.mp3")


def test_trimmed_pauses():
    import numpy as np
    from sg_scan_report import runs

    data = np.array(
        [
            [i / 2, 100 + i / 2, 15, 100 + i / 2 + delay, 0.8, 0.3]
            for i, delay in enumerate([0, 0, 0, 20, 20, 20, 197, 197, 197, 3])
        ]
    )
    assert [row[4] for row in runs(data)] == [100, 120, 297]


def test_encode_edition_matches_source_refit():
    from sg_media import edition

    plan = json.loads((CATALOG.parent / "sg_refit/map.json").read_bytes())
    records = json.loads((CATALOG / "encodes.json").read_bytes())
    edition(records, plan)
    changed = next(r for r in records if "map_sha256" in r)
    changed["map_sha256"] = "stale"
    with pytest.raises(ValueError, match="Wrong SG timing edition"):
        edition(records, plan)

def test_nara_voice_row_preserves_file_bounds():
    from sg_nara_programme import check_clock

    record = dict(segments=[dict(output_start_s=0, output_end_s=50, get_equals_output_plus_s=1000)])
    item = dict(spans=[[10, 50]], get_zero_s=999.317, voice_late_s=.683)
    check_clock("test", item, record)
    with pytest.raises(ValueError):
        check_clock("test", dict(item, voice_late_s=0), record)
    with pytest.raises(ValueError):
        check_clock("test", dict(item, spans=[[10, 50.1]]), record)
