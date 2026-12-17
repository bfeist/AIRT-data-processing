"""Portable web export contracts. No archive or AiRT2 checkout required."""

import json
from pathlib import Path
import shutil
import sys
import wave
from zipfile import ZipFile

import numpy as np
from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mission
from airt import Mission, flight_plan, mocr, photos, sg_audio, transcripts, video


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf8", newline="\n")


@pytest.fixture
def a7(tmp_path, monkeypatch):
    repo = tmp_path / "processing"
    apollo = Mission(7, repo)
    calibration = "range-zero.json"
    save(apollo.catalog / calibration, (Mission(7).catalog / calibration).read_text(encoding="utf8"))
    monkeypatch.setattr(mission, "Mission", lambda number: Mission(number, repo))
    return apollo


def test_mission_clock_and_paths(a7):
    assert a7.prefix == "A7"
    assert a7.data == a7.repo / "MISSION_DATA/7"
    assert a7.local == a7.repo / ".local/airt7"
    assert a7.public == a7.repo.parent / "AiRT2/public/7"
    assert a7.media.name == a7.video.name == "A7"
    assert a7.range_zero() == "1968-10-11T15:02:45Z"
    path = a7.catalog / "range-zero.json"
    record = json.loads(path.read_bytes())
    for field, value in (("range_zero_s", 0), ("mission", "Apollo_15")):
        save(path, json.dumps({**record, field: value}))
        with pytest.raises(ValueError, match="calibration"):
            a7.range_zero()
    with pytest.raises(FileNotFoundError):
        Mission(8, a7.repo).range_zero()


def test_photo_preview_stays_local(a7):
    save(a7.catalog / "flight_photos.tsv", "photo_id\tkind\tsource_file\nAS07-1\tflight\tx.jpg\n")
    save(a7.data / "A7_photos.csv", "|".join(photos.FIELDS) +
         "\n001:00:00|AS07-1|ready|||Frame|NASA|||\n")
    args = ["7", "photos", "--flight-end"]
    with pytest.raises(ValueError, match="outside flight"):
        mission.main(args + ["000:59:59", "--check"])
    mission.main(args + ["001:00:00", "--check"])
    assert not a7.local.exists()
    mission.main(args + ["001:00:00"])
    assert (a7.local / "indexes/photoData.csv").read_bytes() == b"0010000|AS07-1|x.jpg||Frame|NASA\n"
    assert not a7.public.exists()


def test_sg_cuts_gaps_and_file_bounds(a7):
    source = "SG_audio/A7_SG_example.mp3"
    fallback = "MOCR_audio/T104/A7_T104_CH4.mp3"
    edit = dict(start=-3, end=20, durations={source: 30, fallback: 25}, clips=[
        dict(start=-1, end=9, offset=20, file=source, timing="waveform", priority=1),
        dict(start=-2, end=12, offset=10, file=fallback, kind="capcom", timing="mocr", channel=34),
    ])
    path = a7.catalog / "sg_web/clips.json"
    save(path, json.dumps(edit))
    mission.main(["7", "sg", "--check"])
    assert not a7.local.exists()
    mission.main(["7", "sg"])
    preview = a7.local / "indexes/sgAudio.json"
    data = json.loads(preview.read_bytes())
    assert data["getZeroUtc"] == a7.range_zero()
    assert [(r["start"], r["end"], r["offset"]) for r in data["segments"]] == [
        (-2, -1, 10), (-1, 9, 20), (9, 12, 21)]
    assert data["segments"][-1]["channel"] == 34
    edit["durations"][source] = 29
    save(path, json.dumps(edit))
    with pytest.raises(ValueError, match="before requested"):
        mission.main(["7", "sg"])
    save(path, json.dumps(edit).replace("A7_SG", "A15_SG"))
    with pytest.raises(ValueError, match="Unexpected file"):
        mission.main(["7", "sg"])
    assert data == json.loads(preview.read_bytes())


def test_silent_film_and_approved_web_path(a7):
    folder = a7.catalog / "video"
    save(folder / "sources.tsv", "source\tvideo_start_s\tvideo_duration_s\nfilm\t0\t120\n")
    save(folder / "anchors.tsv", "source\tstream\tfile_s\tget_s\n")
    save(folder / "clips.tsv",
         "id\tsource\tin_s\tout_s\ttitle\tstatus\tstream\tget_start_s\tget_end_s\t"
         "evidence\tweb_file\tweb_offset_s\tfit_in_s\tfit_out_s\n"
         "orbit\tfilm\t12\t22\tOrbit\tapproved\t\t30\t50\tLog\tA7/orbit.mp4\t0\t\t\n")
    mission.main(["7", "video"])
    result = json.loads((a7.local / "video/preview.json").read_bytes())
    assert result["getZeroUtc"] == a7.range_zero()
    assert video.active(result, 40) == {"orbit": 17}
    assert not video.active(result, 50)
    edits = mission.table(folder / "clips.tsv")
    args = dict(rows={"film": mission.table(folder / "sources.tsv")[0]}, edits=edits,
                anchors=[], mission=a7, get_zero_utc=a7.range_zero(), web=True)
    assert video.build(**args)["clips"][0]["file"] == "A7/orbit.mp4"
    edits[0]["web_file"] = "A15/orbit.mp4"
    with pytest.raises(ValueError, match="relative A7"):
        video.build(**args)


def test_mapped_audio_and_sg_encode(a7):
    final = a7.repo / "final"
    name = "A7_T121/CH05/A7_T121_CH04_FD_origCH05.wav"
    save(final / "tape_channel_key.tsv", "tape\tmapped_track\tmapped_channel_name\tfinal_wav\n"
         f"A7_T121\tCH04\tFD\t{name}\n")
    assert mocr.channels(final, a7) == {("T121", 4): final / name}
    with pytest.raises(ValueError, match="Unexpected tape"):
        mocr.channels(final, Mission(15))
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        pytest.skip("FFmpeg required")
    wav = final / name
    wav.parent.mkdir(parents=True)
    with wave.open(str(wav), "wb") as out:
        out.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        out.writeframes(np.arange(16000, dtype="<i2").tobytes())
    media = a7.local / "MOCR_audio"
    args = ["7", "mocr", "--final", str(final), "--media", str(media)]
    mission.main(args)
    mission.main(args + ["--check"])
    assert (media / "T121/A7_T121_CH4.mp3").is_file()
    cache = a7.local / "sg"
    sg_audio.prepare(("test", wav, 2), cache)
    target = a7.local / "SG_audio/A7_SG_test.mp3"
    sg_audio.encode(cache / "test.s16", target)
    receipt = json.loads((cache / "test.receipt").read_bytes())
    assert receipt["file"] == target.name and receipt["sha256"] == sg_audio.sha(target)


def test_activity_and_download(a7):
    tsv = a7.local / "test.tsv"
    save(tsv, "kind\ttext\tstart_s\tget_start_s\tget_end_s\nsegment\tTest\t1\t-1\t0\n")
    recording = transcripts.Recording("T121", "HR1U", 4, -2, 3, 0, tsv)
    activity = np.zeros((5, 5), dtype=bool)
    assert transcripts.transcribe(4, [recording], a7.local, activity, start_get=-2) == 1
    assert np.flatnonzero(activity[:, 4]).tolist() == [1]
    transcripts.transcript_zip(a7.local, a7, [4])
    with ZipFile(a7.local / "transcripts/A7_allChannelsTranscript.zip") as archive:
        assert archive.read("A7_all_channels.txt") == b"-000001|CH4|Test\n"


def test_flight_plan(tmp_path):
    scan = tmp_path / "scan.png"
    Image.new("RGB", (400, 800)).save(scan)
    assert [flight_plan.render(scan, size)[1:] for _, size in flight_plan.SIZES] == [
        (400, 800), (320, 640), (60, 120)]
