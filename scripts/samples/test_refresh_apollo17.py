# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4>=4.12,<5", "httpx>=0.28,<1", "openpyxl>=3.1,<4"]
# ///
"""Exercise the real scraper adapters with local responses only."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
import refresh_apollo17 as refresh
from openpyxl import Workbook

HEADER = (
    "Bibcode|Year|Title|Authors|Publication|Volume|Issue|Page|Abstract|DOI|Samples\n"
)


class SampleTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.index = self.root / "public/17/indexes"
        self.cache = self.root / "run"
        self.index.mkdir(parents=True)
        self.cache.mkdir()
        patcher = patch.object(refresh, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        refresh.save(
            self.index / "geoData.csv", "||570|||79530`79531\n|DB|509|||74220\n"
        )
        refresh.save(
            self.index / "paperData.csv", HEADER + "old|1972|Old|A|J||||||74220|\n"
        )

    def test_catalog_and_photos(self):
        refresh.save(
            self.cache / "catalog.html",
            """
        <table id="mission"><tbody><tr><td>74220</td><td>Apollo 17</td>
        <td>Station 4 \n &raquo; Shorty</td><td>Soil &raquo; Unsieved</td><td>1171.00</td>
        </tr></tbody></table>""",
        )
        refresh.save(
            self.cache / "details/74220.html",
            '<h3>Apollo Sample 74220</h3><a href="photoinfo.cfm?photo=S73-10000"></a>',
        )
        curator = refresh.Curator(None, self.cache, offline=True)
        catalog = curator.inventory()
        self.assertEqual(catalog["74220"], ["4", "Soil \u00b7 Unsieved", "1171.00"])
        photos = refresh.download(curator, sorted(catalog))
        refresh.save(self.index / "geosampledetails/74220.csv", "s73-12345")
        files = refresh.generate(self.index, self.cache, catalog, photos)
        self.assertEqual(files["geosampledetails/74220.csv"], "s73-12345|s73-10000")
        self.assertIn("79530||||\n", files["geoSampleInventory.csv"])
        self.assertIn("1171.00|s73-12345", files["geoSampleInventory.csv"])
        self.assertNotIn("geoData.csv", files)

    def test_refuse_missing_metadata(self):
        refresh.save(
            self.index / "geoSampleInventory.csv",
            "sample|site|material|grams|firstPhoto\n74220|4|Soil|1171|\n",
        )
        with self.assertRaisesRegex(ValueError, "Missing NASA metadata"):
            refresh.generate(self.index, self.cache, {}, {})
        with self.assertRaises(FileNotFoundError):
            refresh.Curator(None, self.cache, offline=True).sample("74220")

    def test_merge_live_ads_nasa_and_existing_papers(self):
        def respond(request):
            self.assertEqual(request.headers["Authorization"], "Bearer test-only")
            self.assertEqual(request.url.params["q"], "Apollo abstract:70009")
            doc = {
                "bibcode": "new",
                "year": "2021",
                "title": ["New"],
                "doi": ["10.1234/example"],
            }
            return httpx.Response(
                200, json={"response": {"docs": [doc], "numFound": 1}}
            )

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            refresh.fetch_ads(client, "test-only", self.cache / "ads", ["70009"])
        book = Workbook()
        sheet = book.active
        sheet.append(
            ["PublicationYear", "Title", "Authors", "Journal", "Volume", "Pages", "DOI"]
        )
        sheet.append([2021, "New", "Author", "Journal", 5, "1-2", ""])
        (self.cache / "papers").mkdir()
        book.save(self.cache / "papers/74220.xlsx")
        original = (self.index / "paperData.csv").read_text()
        numbers = ["70009", "74220"]
        papers = refresh.paper_index(original, self.cache, numbers)
        self.assertEqual(len(papers.splitlines()), 3)
        self.assertIn("https://doi.org/10.1234/example|70009; 74220|", papers)
        self.assertIn("old|1972|Old", papers)
        self.assertEqual(papers, refresh.paper_index(papers, self.cache, numbers))

    def test_incomplete_ads_response(self):
        def respond(request):
            return httpx.Response(200, json={"response": {"docs": [], "numFound": 1}})

        with (
            httpx.Client(transport=httpx.MockTransport(respond)) as client,
            self.assertRaisesRegex(ValueError, "Incomplete ADS"),
        ):
            refresh.fetch_ads(client, "test-only", self.cache / "ads", ["70009"])
        self.assertFalse((self.cache / "ads/70009.json").exists())


if __name__ == "__main__":
    unittest.main()
