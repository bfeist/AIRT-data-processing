"""Checks for raw Quindar identity validation independent of map outcomes."""
from collections import Counter
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from _bootstrap import install
install()
import flutter_burst_validation as burst


def signal(duration, speed=.97):
    t = np.arange(6400) / 8000 - .2
    gain = np.clip(np.minimum(t, duration / speed - t) / .004, 0, 1)
    return gain * .4 * np.sin(2*np.pi*2475*speed*t)


class BurstTests(unittest.TestCase):
    def test_unwarped_duration(self):
        for speed in (.94, .97, 1., 1.04):
            result = burst.measure(signal(.25, speed), 8000)
            self.assertTrue(result["confirmed"])
            self.assertAlmostEqual(result["frequency_hz"], 2475 * speed, delta=1.)
        for duration in (.19, .34):
            self.assertFalse(burst.measure(signal(duration), 8000)["confirmed"])
        self.assertFalse(burst.measure(np.zeros(6400), 8000)["confirmed"])

    def test_original_hash_and_measured_start(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "track.wav"
            sf.write(path, np.r_[np.zeros(1600), signal(.25)], 8000)
            originals = path.with_name("originals.tsv")
            originals.write_text(f"archived_wav\tsha256\ntrack.wav\t{burst.qualification.sha256(path)}\n",
                                 encoding="utf-8", newline="\n")
            event = dict(id="start", channels=[17], start=1.9)
            inv = dict(channels=[dict(channel=17, start_seconds=1.5, acquisition_start_seconds=0.,
                                      path=str(path), sample_rate=8000, frames=8000)])
            copy, = burst.measure_originals([event], inv, originals)["start"]
            self.assertEqual(copy["first_frame"], 1600)
            self.assertTrue(copy["confirmed"])
            sf.write(path, np.zeros(8000), 8000)
            with self.assertRaisesRegex(ValueError, "Changed original"):
                burst.measure_originals([event], inv, originals)

    def test_family_checks(self):
        self.assertIsNone(burst.families([2440.] * 50))
        self.assertIsNone(burst.families([2440., 2540.] * 20))
        self.assertIsNone(burst.families([2410., 2460.] * 14))
        self.assertEqual(burst.families([2410., 2460.] * 20)["counts"], [20, 20])

    def replay(self, worse, n=20, leaks=0, separated=True, window=(1, 2), physical=(1, 2),
               unscored=None):
        events, copies, applied = [], {}, []
        for i in range(30 + n + 1):
            key = str(i)
            ratio = 1.2 if i < 30 + worse else .25
            measurement = dict(channels=list(window), ratio=ratio, wrong_sign_ratio=1.9,
                               shift_ratio=.9, identity_hz=40., curve_hz=ratio*40)
            events.append(dict(id=key, channels=list(physical), start=float(i), partition="decision" if i < 30 else "held_out",
                               windows={"rejected" if i == unscored else "w": measurement}))
            if i >= 30:
                applied.append(measurement)
            copies[key] = [dict(channel=1, confirmed=False),
                           dict(channel=2, confirmed=i != 30 + n,
                                frequency_hz=2460. if i % 2 and (separated or i >= 30) else 2410.)]
        part = dict(tapes=["test"], duration=100., seconds=Counter(apply=100.), applied=applied,
                    contradicted=[], unsupported=[], transfer=[], leaks=leaks, applied_segments=1,
                    applied_windows=[1.], unscored=0)
        report = dict(criteria=burst.qualification.rules.POLICY["validation"],
                      qualification_complete=True, partitions={})
        return burst.score(events, copies, {"w": [0., 100.]}, {"validation": part}, "validation", report)

    def test_keep_whole_event_regardless_of_outcome(self):
        report = self.replay(1)
        self.assertTrue(report["passed"])
        self.assertEqual(report["unconfirmed"]["held_out"]["events"], 1)
        self.assertEqual(report["unconfirmed"]["held_out"]["median_ratio"], .25)
        self.assertEqual(report["confirmed_decision"]["worse_fraction"], 1.)
        self.assertEqual(report["partitions"]["validation"]["held_out_applied"]["worse_fraction"], .05)
        self.assertEqual(len(report["events"]), 51)

    def test_original_gates_and_independent_decision_families(self):
        self.assertFalse(self.replay(2)["passed"])
        self.assertFalse(self.replay(0, n=19)["passed"])
        self.assertFalse(self.replay(0, leaks=1)["passed"])
        self.assertFalse(self.replay(0, separated=False)["passed"])

    def test_overlapping_windows_have_different_copies(self):
        report = self.replay(0, window=(1,))
        self.assertTrue(report["passed"])
        self.assertEqual(report["events"][0]["measurement"]["channels"], [1])
        self.assertEqual(len(report["events"][0]["copies"]), 2)
        with self.assertRaisesRegex(ValueError, "Incomplete copies"):
            self.replay(0, physical=(1, 2, 3))
        with self.assertRaisesRegex(ValueError, "Incomplete copies"):
            self.replay(0, window=(1, 3))

    def test_unscored_decision_keeps_copies_without_borrowing_a_rejected_fit(self):
        report = self.replay(0, unscored=0)
        event = report["events"][0]
        self.assertIsNone(event["measurement"])
        self.assertTrue(event["confirmed"])
        self.assertEqual(len(event["copies"]), 2)
        self.assertEqual(report["confirmed_decision"]["events"], 29)
        # The unscored copy cannot supply the 30th frequency for the family test.
        self.assertFalse(report["passed"])
        self.assertEqual(report["partitions"], self.replay(0)["partitions"])
        with self.assertRaisesRegex(ValueError, "lacks contributing measurement"):
            self.replay(0, unscored=30)
