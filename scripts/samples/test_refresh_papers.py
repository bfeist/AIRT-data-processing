# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4>=4.12,<5", "httpx>=0.28,<1", "openpyxl>=3.1,<4"]
# ///
"""Offline checks for sample bibliographies, using synthetic curation and ADS data."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
import refresh_papers as papers
from openpyxl import Workbook


class PublicationTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.run = self.root / "cache"
        self.index = self.root / "indexes"
        self.archive = self.root / "archives"
        (self.run / "papers").mkdir(parents=True)
        self.book = Workbook()
        self.book.active.append(
            [
                "PublicationYear",
                "Title",
                "Authors",
                "Journal",
                "Volume",
                "Pages",
                "DOI",
                "Samples",
            ]
        )

    def test_ids_validated_across_missions(self):
        path = self.root / "specimens.tsv"
        papers.save(path, "sample\tstation\n60025\tLM\n")
        self.assertEqual(papers.specimens(path, 16), ["60025"])
        with self.assertRaises(ValueError):
            papers.specimens(path, 15)
        papers.save(path, "sample\n15016\n15016\n")
        with self.assertRaises(ValueError):
            papers.specimens(path, 15)

    def test_wrong_sample_rejected(self):
        self.book.active.append([1972, "Test", "A", "J", 5, 1, "", "15001"])
        self.book.save(self.run / "papers/15415.xlsx")
        with self.assertRaisesRegex(ValueError, "does not list 15415"):
            papers.generate(self.index, self.run, ["15415"], [])

    def test_unconfirmed_empty_search_rejected(self):
        curator = papers.Curator(None, self.run, offline=True)
        papers.save(
            self.run / "papers/15016.xlsx", "Sample: 15001<br>No references found"
        )
        with self.assertRaisesRegex(ValueError, "Unexpected NASA"):
            papers.download(curator, ["15016"])

    def test_union_replay_provenance_and_no_abstracts(self):
        self.book.active.append([1972, "Title", "A", "J", 5, 1, "", "15415; 60025"])
        self.book.save(self.run / "papers/15415.xlsx")
        papers.save(
            self.run / "papers/15016.xlsx", "Sample: 15016<br>No references found"
        )
        papers.save(
            self.archive / "70017.csv",
            "X|1972|TITLE|A|J|5||1|Sample 15016,1 and 154150|\n"
            "Y|1972|<SUP>14</SUP>C|A|J|||1|Sample 15415,1|\n",
        )
        papers.save(
            self.run / "ads/15415.json",
            json.dumps(
                [
                    {
                        "bibcode": "X",
                        "year": 1972,
                        "title": ["Title"],
                        "doi": ["10.1234/one"],
                    },
                    {"bibcode": "Z", "year": 1972, "title": ["Title"]},
                ]
            ),
        )
        papers.save(
            self.index / "paperData.csv",
            papers.HEADER + "\nold|1971|Historic|A|J||||||15016|\n",
        )
        args = self.index, self.run, ["15016", "15415"], [self.archive]
        output, evidence = papers.generate(*args)
        self.assertEqual(len(output.splitlines()), 5)
        self.assertIn("old|1971|Historic", output)
        self.assertIn(
            "X|1972|TITLE|A|J|5||1||https://doi.org/10.1234/one|15016; 15415|", output
        )
        self.assertIn("Z|1972|Title", output)
        self.assertIn("Y|1972|14C", output)
        self.assertNotIn("Sample 15", output)
        self.assertIn("\tX\tpending\t", evidence)
        self.assertIn("\tY\t2\t", evidence)
        papers.save(self.index / "paperData.csv", output)
        self.assertEqual((output, evidence), papers.generate(*args))

    def test_lunar_queries_cache_empty_result(self):
        def respond(request):
            self.assertEqual(
                request.url.params["q"], "Apollo abstract:15415 (lunar OR Moon)"
            )
            return httpx.Response(200, json={"response": {"docs": [], "numFound": 0}})

        with (
            httpx.Client(transport=httpx.MockTransport(respond)) as client,
            patch("refresh_apollo17.time.sleep") as sleep,
        ):
            for _ in range(2):
                papers.fetch_ads(
                    client, "test", self.run / "ads", ["15415"], lunar_only=True
                )
            sleep.assert_called_once()
        self.assertEqual((self.run / "ads/15415.json").read_text(), "[]")


if __name__ == "__main__":
    unittest.main()
