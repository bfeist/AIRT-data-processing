from hashlib import sha256
import json
from zipfile import ZipFile

import pytest

import numpy as np

from indexes import (
    CHANNELS, MEMBER, START, Recording, export_activity, get_time, handovers,
    placement, transcribe, transcript_zip,
)


def test_signed_get():
    assert get_time(-1) == "-00:00:01"
    assert get_time(START) == "-12:07:47"
    assert get_time(1069165) == "296:59:25"


def test_shared_segment_boundary(tmp_path):
    timing = tmp_path / "timing_map.npz"
    np.savez(timing, input_seconds=[0., 100.], output_seconds=[0., 99.])
    plan = {
        "artifacts": {"timing_map.npz": sha256(timing.read_bytes()).hexdigest()},
        "get_placement": {"segments": [
            {"tape_start_s": 0, "get_equals_output_plus_s": -5},
            {"tape_start_s": 50, "get_equals_output_plus_s": 10},
        ]},
    }
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    _, (first, second) = placement(tmp_path)
    assert first[1] == second[0] == 49.5


def test_overlap_and_activity(tmp_path):
    a = tmp_path / "a.tsv"
    b = tmp_path / "b.tsv"
    header = "kind\ttext\tstart_s\tget_start_s\tget_end_s\n"
    a.write_text(header + "segment\tuntimed\t0\t\t\nsegment\tfirst\t8.6\t-1.4\t0.2\n"
                 "word\tfirst\t8.6\t-1.4\t0.2\n")
    b.write_text(header + "segment\tduplicate\t0.7\t-1.3\t0.3\nsegment\tlast\t4.5\t2.5\t3.0\n")
    ranges = [Recording("T1", "HR1U", 8, -10, 1.5, 0, a),
              Recording("T2", "HR1L", 8, -2, 5, 0, b)]
    activity = np.zeros((10 - START, 61), dtype=bool)
    assert transcribe(8, ranges, tmp_path, activity) == 2
    assert (tmp_path / "transcripts/CH8_transcript.txt").read_text() == (
        "-000002|first\n0000002|last\n"
    )
    export_activity(tmp_path, activity[-12:])
    rows = json.loads((tmp_path / "tape_activity/tape_activity_0-11.json").read_bytes())
    assert rows[:6] == [[8], [8], [8], [], [8], []]


def test_backward_clock_jump_in_one_file(tmp_path):
    path = tmp_path / "same.tsv"
    path.write_text("kind\ttext\tstart_s\tget_start_s\tget_end_s\n"
                    "segment\tfirst\t10\t0\t0.5\n"
                    "segment\tsecond pass\t12.5\t0\t0.4\n"
                    "segment\tafter overlap\t15\t2.5\t2.7\n")
    ranges = [Recording("T1", "HR1U", 8, -10, 1.5, 0, path),
              Recording("T1", "HR1U", 8, -1, 4, 11.5, path)]
    activity = np.zeros((10 - START, 61), dtype=bool)
    assert transcribe(8, ranges, tmp_path, activity) == 2
    assert (tmp_path / "transcripts/CH8_transcript.txt").read_text() == (
        "0000000|first\n0000002|after overlap\n"
    )


def test_landing_handover(tmp_path):
    before = Recording("T510087", "HR1L", 15, 350263.517086, 405046.600586, 0, tmp_path)
    after = Recording("T510088", "HR1U", 15, 367237.093541, 387129.763953, 0, tmp_path)
    outgoing, incoming = handovers([before, after])
    assert outgoing.end == 367320
    assert incoming == after
    assert outgoing.end < 376949 < incoming.end
    assert handovers([before])[0].end == 367380


def test_download_merges_all_channels_by_signed_get(tmp_path):
    folder = tmp_path / "transcripts"
    folder.mkdir()
    for channel in CHANNELS:
        (folder / f"CH{channel}_transcript.txt").write_bytes(b"0000000|Launch.\n")
    selected = folder / "CH15_transcript.txt"
    selected.write_bytes(b"-010000|Early.\n-000001|One.\n0000000|Contact.\n0000000|Again.\n")
    transcript_zip(tmp_path)
    path = folder / "A15_allChannelsTranscript.zip"
    original = path.read_bytes()
    with ZipFile(path) as z:
        assert z.namelist() == [MEMBER]
        rows = z.read(MEMBER).splitlines()
    assert len(rows) == 61
    assert rows[:3] == [b"-010000|CH15|Early.", b"-000001|CH15|One.", b"0000000|CH2|Launch."]
    assert rows[15:17] == [b"0000000|CH15|Contact.", b"0000000|CH15|Again."]
    assert rows[-1] == b"0000000|CH60|Launch."
    transcript_zip(tmp_path)
    assert path.read_bytes() == original
    selected.write_bytes(b"0000000|Late.\n-000001|Early.\n")
    with pytest.raises(ValueError, match="Unsorted"):
        transcript_zip(tmp_path)
    assert path.read_bytes() == original
