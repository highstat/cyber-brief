import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pypdf import PdfReader

from brief import feeds
from brief.__main__ import build
from brief.languages import COPY, LANGS
from brief.layout import Paper, verify, wrap


def sample():
    now = datetime.now(UTC)
    catalog = {
        "dateReleased": now.isoformat(),
        "vulnerabilities": [
            {
                "cveID": f"CVE-2026-{i}",
                "product": f"Product {i}",
                "vendorProject": str(i),
                "dateAdded": now.date().isoformat(),
            }
            for i in range(1000, 1004)
        ],
    }
    nvd = {
        "timestamp": now.isoformat(),
        "vulnerabilities": [
            {
                "cve": {
                    "id": f"CVE-2026-{i}",
                    "published": (now - timedelta(hours=hours)).isoformat(),
                    "sourceIdentifier": "example.org",
                    "vulnStatus": status,
                }
            }
            for i, hours, status in [
                (1000, 1, "New"),
                (1004, 2, "New"),
                (1005, 25, "New"),
                (1006, 1, "Rejected"),
            ]
        ],
    }

    def fetch(url):
        if url == feeds.KEV:
            return catalog
        if url == feeds.NVD:
            return nvd
        if url.startswith("https://cveawg.mitre.org/"):
            return {
                "cveMetadata": {"cveId": url.split("/")[-1], "state": "PUBLISHED"},
                "containers": {"cna": {"affected": [{"product": "Example"}]}},
            }
        return b"<rss/>"

    return fetch


class FeedTests(TestCase):
    def test_overlapping_old_and_rejected_records(self):
        with patch.object(feeds, "download", sample()):
            data = feeds.collect()
        self.assertEqual(data["count"], 1)
        self.assertEqual([r["id"] for r in data["new"]], ["CVE-2026-1004"])
        self.assertEqual(len(data["known"]), 4)

    def test_edited_notes_expire(self):
        note = {
            "source_sha256": hashlib.sha256(b"original").hexdigest(),
            "text": "Edited",
            "check": "Check",
            "heading": "Custom title",
        }
        with patch.dict(feeds.NOTES, {"key": note}):
            self.assertEqual(
                feeds.excerpt("key", "original")["heading"], "Custom title"
            )
            self.assertEqual(feeds.excerpt("key", "changed"), {"summary": "changed"})

    def test_news_host_and_age(self):
        now = datetime(2026, 1, 3, tzinfo=UTC)
        rss = (
            "<rss>"
            + "".join(
                f"<item><title>Story</title><link>{url}</link><pubDate>{date} 00:00:00 GMT</pubDate></item>"
                for url, date in [
                    ("https://www.cisa.gov/ok", "02 Jan 2026"),
                    ("https://www.cisa.gov.example.org/", "02 Jan 2026"),
                    ("http://www.cisa.gov/", "02 Jan 2026"),
                    ("https://www.cisa.gov/old", "02 Dec 2025"),
                    ("https://www.cisa.gov/future", "04 Jan 2026"),
                ]
            )
            + "</rss>"
        )
        with patch.object(feeds, "download", return_value=rss.encode()):
            rows = feeds.headlines("CISA", now)
        self.assertEqual([r["url"] for r in rows], ["https://www.cisa.gov/ok"])

    def test_news_recency_deduplication_and_cap(self):
        rows = [
            {"source": "a", "time": f"2026-01-0{i}", "url": str(i), "title": str(i)}
            for i in [1, 2, 3, 3]
        ]
        rows[0]["title"] = "Patch for a flaw"
        self.assertEqual([r["url"] for r in feeds.select_news(rows)], ["3", "2"])

    def test_stale_source_keeps_last_issue(self):
        fetch = sample()
        fetch(feeds.NVD)["timestamp"] = (
            datetime.now(UTC) - timedelta(days=2)
        ).isoformat()
        with TemporaryDirectory() as tmp, patch.object(feeds, "download", fetch):
            path = Path(tmp) / "Vesper.pdf"
            path.write_bytes(b"previous issue")
            with self.assertRaises(ValueError):
                build(tmp)
            self.assertEqual(path.read_bytes(), b"previous issue")


class LayoutTests(TestCase):
    def test_quiet_days_keep_all_language_pages(self):
        with patch.object(feeds, "download", sample()):
            issue = feeds.collect()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.pdf"
            for n in [1, 0]:
                issue["new"] = issue["new"][:n]
                Paper(path, issue).write()
                self.assertEqual(verify(path), 13)
                doc = PdfReader(path)
                self.assertTrue(doc.metadata.title.startswith("Vesper • "))
                self.assertEqual(doc.metadata.author, "Vesper")
                for i in range(6):
                    page = doc.pages[1 + 2 * i].extract_text()
                    self.assertIn("CVE-2026-1004" if n else COPY["none"][i], page)
                    self.assertIn("CVE-2026-1000", doc.pages[2 + 2 * i].extract_text())

    def test_long_excerpts_leave_space_for_update_advice(self):
        with patch.object(feeds, "download", sample()):
            issue = feeds.collect()
        item = issue["new"][0]
        item.update(
            product="W" * 120,
            summary="This is a long source excerpt. " * 50,
            solution="Upgrade to release 4.5.6 or later.",
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "issue.pdf"
            Paper(path, issue).write()
            page = PdfReader(path).pages[1]
            self.assertIn(item["solution"], " ".join(page.extract_text().split()))
            self.assertIn("…", page.extract_text())

    def test_long_name_is_bounded(self):
        lines = wrap("W" * 500, "book", 20, 528, 2)
        self.assertTrue(lines[-1].endswith("…"))
        self.assertLess(len(lines[-1]), 40)


class LanguageTests(TestCase):
    def test_language_buttons_land_on_same_section_for_every_default(self):
        with patch.object(feeds, "download", sample()):
            issue = feeds.collect()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "issue.pdf"
            for default in LANGS:
                with self.subTest(default=default):
                    Paper(path, issue, default=default).write()
                    self.assertEqual(verify(path), 13)
                    doc = PdfReader(path)
                    self.assertNotIn("/OCProperties", doc.root_object)
                    pages = list(doc.pages)
                    by_id = {p.indirect_reference.idnum: i for i, p in enumerate(pages)}

                    def targets(page, by_id=by_id):
                        result = []
                        for obj in page["/Annots"]:
                            link = obj.get_object()
                            if "/A" in link:
                                self.assertEqual(link["/A"]["/S"], "/URI")
                                continue
                            target, view = link["/Dest"]
                            self.assertEqual(view, "/Fit")
                            result.append(by_id[target.idnum])
                        return result

                    starts = targets(pages[0])
                    self.assertEqual(starts, [1, 3, 5, 7, 9, 11])
                    order = [default] + [code for code in LANGS if code != default]
                    for i, page in enumerate(pages[1:]):
                        self.assertFalse(page.get("/Trans"))
                        lang = order[i // 2]
                        key = "kev" if i % 2 else "new"
                        self.assertIn(
                            COPY[key][list(LANGS).index(lang)], page.extract_text()
                        )
                        dest = targets(page)
                        self.assertEqual(dest[:2], [0, 1 + (i ^ 1)])
                        self.assertEqual(dest[-2:], dest[:2])
                        for code, target in zip(LANGS, dest[2:-2], strict=True):
                            self.assertEqual(target, starts[order.index(code)] + i % 2)

    def test_wrong_button_is_rejected_even_when_all_pages_are_reachable(self):
        with patch.object(feeds, "download", sample()):
            issue = feeds.collect()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "issue.pdf"

            class WrongSwitch(Paper):
                def go(self, x, y, w, h, key):
                    if y == 730 and x in (109, 178):
                        key = ("ru" if x == 109 else "en") + key[2:]
                    super().go(x, y, w, h, key)

            WrongSwitch(path, issue).write()
            with self.assertRaisesRegex(ValueError, "Broken navigation"):
                verify(path)

    def test_no_stale_copy_or_corrupt_versions(self):
        import json
        from types import SimpleNamespace

        from brief.languages import translate

        original = "Check version 0.0.261000."
        issue = {"news": [{"title": original}], "new": [], "known": []}
        self.assertFalse(translate(issue)[original])
        auto = {code: ["Version 0,0.261000"] for code in ("ru", "es", "fr", "de", "pt")}
        auto["ru"] = ["Проверьте версию 0.0.261000."]
        with patch(
            "brief.languages.subprocess.run",
            return_value=SimpleNamespace(stdout=json.dumps(auto)),
        ):
            result = translate(issue, ["local"])
            self.assertEqual(result[original], {"ru": auto["ru"][0]})

    def test_cover_art_and_language_hit_areas(self):
        with patch.object(feeds, "download", sample()):
            issue = feeds.collect()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.pdf"
            Paper(path, issue).write()
            doc = PdfReader(path)
            cover = doc.pages[0]
            images = [
                obj.get_object()
                for obj in cover["/Resources"]["/XObject"].values()
                if obj.get_object().get("/Subtype") == "/Image"
            ]
            self.assertEqual(len(images), 1)
            self.assertEqual(images[0]["/ColorSpace"], "/DeviceGray")
            for page in doc.pages[1:]:
                self.assertNotIn("/XObject", page["/Resources"])
                controls = [
                    obj.get_object()["/Rect"]
                    for obj in page["/Annots"]
                    if "/Dest" in obj.get_object()
                ][2:-2]
                self.assertEqual(len(controls), 6)
                self.assertTrue(
                    all(
                        b >= 40 and r - l >= 64 and t - b >= 64
                        for l, b, r, t in controls
                    )
                )
