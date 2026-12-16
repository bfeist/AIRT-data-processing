# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4>=4.12,<5", "httpx>=0.28,<1", "openpyxl>=3.1,<4"]
# ///
"""Offline checks for the mission API, sample page and AiRT2 adapters."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import refresh_catalog as refresh


def api_row(number="15415", **changes):
    return {
        "MISSION": "Apollo 15",
        "GENERIC": number,
        "STATION": "7",
        "LANDMARK": "SPUR CRATER",
        "BAGNUMBER": "SCB 3 196",
        "ORIGINALWEIGHT": 269.4,
        "SAMPLETYPE": "Crustal",
        "SAMPLESUBTYPE": "Anorthosite",
        "GENERICDESCRIPTION": "Ferroan anorthosite",
        **changes,
    }


def page(number):
    return f"""<html><h3>Apollo Sample {number}</h3>
    <a href="photoinfo.cfm?photo=S71-42953"></a>
    <a href="photoinfo.cfm?photo=S71-42953"></a>
    <a href="photoinfo.cfm?photo=15415,1_JSC001"></a>
    <a href="http://curator.jsc.nasa.gov/lunar/lsc/15415 .pdf"></a>
    <a href="http://curator.jsc.nasa.gov/lunar/catalogs/apollo15/part2/15415.pdf"></a></html>""".encode()


class CatalogTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_mission_identity_and_cache(self):
        def respond(request):
            self.assertEqual(
                request.url.path, "/rest/lunarapi/samples/samplesbymission/Apollo 16"
            )
            return httpx.Response(200, json=[api_row("60001", MISSION="Apollo 16")])

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            content = refresh.Curator(client, self.root).fetch(
                "mission.json", "samplesbymission/Apollo%2016", base=refresh.API
            )
        self.assertEqual(list(refresh.parse_mission(content, "16")), ["60001"])
        self.assertEqual(
            refresh.Curator(None, self.root, offline=True).fetch("mission.json", ""),
            content,
        )
        for invalid in (
            content,
            "[]",
            json.dumps([api_row(), api_row()]),
            json.dumps([api_row("../x")]),
        ):
            with self.assertRaises(ValueError):
                refresh.parse_mission(invalid, "15")

    def test_index_and_raw_bag(self):
        records = {
            "15415": api_row(),
            "15924": api_row("15924", SAMPLETYPE="Residue", SAMPLESUBTYPE=None),
        }
        pages = {"15415": page("15415"), "15924": page("")}
        refresh.save(self.root / "geosampledetails/15415.csv", "s71-42953|older")
        search = 'Mission: Apollo 15<br><a href="sampleinfo.cfm?sample=15415">'
        listed = refresh.search_membership(search, records, "15")
        self.assertEqual(listed, {"15415"})
        with self.assertRaisesRegex(ValueError, "missing in API"):
            refresh.search_membership(search, {}, "15")
        evidence, files = refresh.render(records, pages, "15", [], self.root, listed)
        self.assertIn(
            "15415\t7\tSPUR CRATER\tSCB 3 196\t269.400", evidence["specimens.tsv"]
        )
        self.assertIn(
            "15415|7|Crustal · Anorthosite|269.400|S71-42953",
            files["geoSampleInventory.csv"],
        )
        self.assertEqual(
            files["geosampledetails/15415.csv"], "S71-42953|15415,1_JSC001|older\n"
        )
        residue = json.loads(files["geoSampleMetadata.json"])["15924"]
        self.assertFalse(residue["HASPAGE"])
        self.assertTrue(residue["HASPHOTOS"])
        self.assertIn(
            "part2/15415|15415" + chr(96) + "15924|catalog",
            files["geoCompendiumData.csv"],
        )
        self.assertIn(
            "15415|15415" + chr(96) + "15924|compendium", files["geoCompendiumData.csv"]
        )

    def test_offline_validation_and_override(self):
        self.assertEqual(
            refresh.document_key("lsc/A15drill", "15"), ("compendium", "A15drill")
        )
        with self.assertRaises(ValueError):
            refresh.document_key("lsc/A16drill", "15")
        overrides = [
            {
                "samples": "15415",
                "source": "catalogs/apollo15/part2/15415",
                "document": "lsc/15016r",
            }
        ]
        _, files = refresh.render(
            {"15415": api_row()},
            {"15415": page("15415")},
            "15",
            overrides,
            self.root,
            {"15415"},
        )
        self.assertNotIn("part2/", files["geoCompendiumData.csv"])
        with self.assertRaisesRegex(ValueError, "Unverified resource"):
            refresh.check_links(files, "15", self.root, True)
        cache = {
            "lsc/15415.pdf": [200, "application/pdf"],
            "lsc/15016r.pdf": [200, "application/pdf"],
            "samplecatalog/photos/thumbs/S71-42953.jpg": [200, "image/jpeg"],
        }
        refresh.save(self.root / "links.json", json.dumps(cache))
        self.assertEqual(
            len(refresh.check_links(files, "15", self.root, True).splitlines()), 4
        )
        overrides[0]["source"] = "lsc/99999"
        with self.assertRaisesRegex(ValueError, "NASA link changed"):
            refresh.render(
                {"15415": api_row()},
                {"15415": page("15415")},
                "15",
                overrides,
                self.root,
                {"15415"},
            )

    def test_missing_and_misdirected_pages_stop_refresh(self):
        for pages in (
            {},
            {"15415": page("15924")},
            {"15415": page("")},
            {"15415": b"error"},
        ):
            with self.assertRaises(ValueError):
                refresh.render(
                    {"15415": api_row()}, pages, "15", [], self.root, {"15415"}
                )
        refresh.save(self.root / "geoSampleMetadata.json", '{"15555":{}}')
        with self.assertRaisesRegex(ValueError, "Missing previous"):
            refresh.render(
                {"15415": api_row()},
                {"15415": page("15415")},
                "15",
                [],
                self.root,
                {"15415"},
            )


if __name__ == "__main__":
    unittest.main()
