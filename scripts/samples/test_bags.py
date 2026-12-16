"""Offline checks of transcript links, bag assignment and refresh safeguards."""

import unittest
from pathlib import Path

import bags


class BagTest(unittest.TestCase):
    def setUp(self):
        self.specimen = {
            "sample": "15415",
            "station": "7",
            "bag": "SCB 3 196",
            "grams": "269.400",
        }
        self.event = {
            "basis": "call",
            "get": "145:43:37",
            "speaker": "CDR",
            "phrase": "196",
            "kind": "DB",
            "container": "196",
            "samples": "15415",
            "source": "ALSJ",
            "evidence": "Genesis Rock",
        }
        self.line = ["1454337", "CDR", "Make this bag, 196, a special bag."]

    def render(self, **changes):
        return bags.build([self.event | changes], [self.specimen], [self.line])[0]

    def test_container(self):
        for value in ("SCB3/ 196", "SCB 3 196", "SCB3 DB196", "DB 196"):
            self.assertEqual(bags.documented_bag(value), "196")
        self.assertEqual(bags.documented_bag("SCB 4/23E"), "23E")
        for value in ("SCB 3", "SCB3", "CSB", "BSLSS", ""):
            self.assertIsNone(bags.documented_bag(value))

    def test_refresh_and_navigation(self):
        self.assertEqual(self.render(), "145:43:37|DB|196|196|269.4|15415\n")
        self.specimen["grams"] = "270"
        self.assertEqual(self.render(basis="activity"), "145:43:37|DB|196||270|15415\n")
        self.assertEqual(
            self.render(basis="uncertain", get="", speaker="", phrase=""),
            "|DB|196||270|15415\n",
        )

    def test_changed_or_ambiguous_source(self):
        for change in (
            {"phrase": "make"},
            {"speaker": "LMP"},
            {"get": "145:43:38"},
            {"samples": "15415 15415"},
            {"basis": "uncertain"},
        ):
            with self.assertRaises(ValueError):
                self.render(**change)
        with self.assertRaises(ValueError):
            bags.build(
                [self.event], [self.specimen], [self.line, ["1454337", "LMP", "196"]]
            )
        for value in ("SCB3", "SCB 3 197"):
            self.specimen["bag"] = value
            with self.assertRaises(ValueError):
                self.render()

    def test_corrections_require_matching_source(self):
        correction = {
            "sample": "15415",
            "reported": "SCB 3 197",
            "reviewed": "SCB 3 196",
            "evidence": "Illustrative correction",
        }
        args = ([self.event], [self.specimen], [self.line], [correction])
        with self.assertRaises(ValueError):
            bags.build(*args)
        self.specimen["bag"] = "SCB 3 197"
        self.assertIn("|DB|196|", bags.build(*args)[0])

    def test_historical_fragment_cannot_add_mass(self):
        event = self.event | {"samples": "15415 15416"}
        fragment = self.specimen | {"sample": "15416", "bag": "", "grams": "0"}
        correction = {
            "sample": "15416",
            "reported": "",
            "reviewed": "SCB 3 196",
            "alias_of": "15415",
            "evidence": "Illustrative alias",
        }
        args = ([event], [self.specimen, fragment], [self.line], [correction])
        self.assertIn("|269.4|15415`15416", bags.build(*args)[0])
        fragment["grams"] = "0.1"
        with self.assertRaises(ValueError):
            bags.build(*args)

    def test_reviewed_apollo15(self):
        root = Path(__file__).resolve().parents[2]
        source = root / "MISSION_DATA/15/catalog/samples"
        events = bags.table(source / "events.tsv")
        # Include the actual transcript in checkout pairs. For a standalone
        # checkout, test the full data join against the reviewed phrases.
        transcript = root.parent / "AiRT2/public/15/indexes/utteranceData.csv"
        if transcript.exists():
            lines = [
                s.split("|")
                for s in transcript.read_text(encoding="utf-8-sig").splitlines()
            ]
        else:
            lines = [
                (e["get"].replace(":", ""), e["speaker"], e["phrase"])
                for e in events
                if e["get"]
            ]
        data, counts = bags.build(
            events,
            bags.table(source / "specimens.tsv"),
            lines,
            bags.table(source / "bag_corrections.tsv"),
        )
        self.assertEqual(
            counts,
            {
                "call": 413,
                "activity": 29,
                "residue": 15,
                "uncertain": 2,
                "unassigned": 21,
            },
        )
        self.assertIn("145:43:37|DB|196|196|", data)
        self.assertIn("122:45:46|DB|159||", data)
        self.assertIn("144:22:03|DB|192|", data.split("15259")[0].splitlines()[-1])
        rows = [line.split("|") for line in data.splitlines()]
        by_bag = {r[2]: r for r in rows if r[1] == "DB"}
        self.assertIn("15469", by_bag["199"][5].split("`"))
        self.assertIn("15477`15478", by_bag["203"][5])
        self.assertNotIn("15566", data)
        self.assertEqual(sum(bool(r[3]) for r in rows), 49)
        self.assertEqual(sum(bool(r[0]) for r in rows), 61)
        self.assertEqual(sum(r[1] == "DB" for r in rows), 43)


if __name__ == "__main__":
    unittest.main()
