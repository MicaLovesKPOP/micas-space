"""Offline regression tests for the curated car feed."""
import sys
import tempfile
import unittest
from io import BytesIO
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_curated
import curated_feed as feed


def rss(*rows):
    root = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(root, "channel")
    for title, link, tags, age, description in rows:
        item = ET.SubElement(channel, "item")
        for key, value in {
            "title": title, "link": link, "guid": link, "description": description,
            "pubDate": format_datetime(datetime.now(timezone.utc) - timedelta(days=age)),
        }.items():
            ET.SubElement(item, key).text = value
        for tag in tags:
            ET.SubElement(item, "category").text = tag
    return ET.tostring(root)


class EnthusiastRSS(unittest.TestCase):
    def setUp(self):
        debug = {"generated_at": None, "sources": [], "decisions": [], "duplicates": []}
        self.addCleanup(patch.stopall)
        patch.object(feed, "debug", debug).start()
        self.amk, self.autopian = (source[1] for source in feed.ENTHUSIAST_FEEDS)

    def test_selects_niche_features_and_refuses_news_motorcycles_ads_and_nosyndication(self):
        amk = rss(
            ("Een Nissan Sunny uit 1987", "https://amklassiek.nl/sunny/", ["Artikelen"], 1, ""),
            ("Zo rijdt Petra haar Volvo", "https://amklassiek.nl/volvo/", ["Toevallige ontmoetingen"], 1, ""),
            ("Honda CB750 uit 1974", "https://amklassiek.nl/cb/", ["Motoren", "Artikelen"], 1, ""),
            ("Oldtimerbeurs 1987", "https://amklassiek.nl/beurs/", ["Evenementen", "Artikelen"], 1, ""),
            ("Aankoopadvies uit 1985", "https://amklassiek.nl/ad/", ["Artikelen", "Advertorial"], 1, ""),
            ("Een winters verhaal", "https://amklassiek.nl/winter/", ["Artikelen"], 1,
             "Vroeger op de motor stappen. Het bericht Een winters verhaal verscheen eerst op Youngtimers."),
            ("Algemene mededeling", "https://amklassiek.nl/other/", ["Artikelen"], 1,
             "Geen autocontext. Het bericht Algemene mededeling verscheen eerst op Youngtimers."),
            ("Belasting voor een youngtimer", "https://amklassiek.nl/beleid/", ["Artikelen"], 1, ""),
        )
        autopian = rss(
            ("Why an E39 M5 wagon never happened", "https://www.theautopian.com/m5/",
             ["Car News", "car history"], 1, "Publisher teaser to omit from output"),
            ("A Ford Fairmont restomod", "https://www.theautopian.com/fairmont/", ["Car News"], 1, ""),
            ("New CEO details a comeback", "https://www.theautopian.com/ceo/", ["Car News", "car history"], 1, ""),
            ("An EV charging guide", "https://www.theautopian.com/ev/", ["project cars"], 1, ""),
            ("Two Honda hatchbacks", "https://www.theautopian.com/fit/", ["buying guide", "nosyndication"], 1, ""),
            ("Ordinary Genesis facelift", "https://www.theautopian.com/g90/", ["Car News"], 1, ""),
            ("A historic motorcycle project car", "https://www.theautopian.com/moto/", ["motorcycles"], 1, ""),
        )
        with patch.object(feed, "fetch_enthusiast_rss", side_effect={self.amk: amk, self.autopian: autopian}.__getitem__):
            items = feed.enthusiast_items()
        self.assertEqual({i.title for i in items}, {
            "Een Nissan Sunny uit 1987", "Zo rijdt Petra haar Volvo",
            "Why an E39 M5 wagon never happened", "A Ford Fairmont restomod",
        })
        self.assertTrue(all(not i.summary for i in items))
        self.assertNotIn(b"Publisher teaser", feed.build_feed(items))

    def test_recent_unique_candidates_fill_cap_in_date_order(self):
        items = [
            ("Old Classic", "https://amklassiek.nl/old/", ["Toevallige ontmoetingen"], 31, ""),
            ("Future Classic", "https://amklassiek.nl/future/", ["Toevallige ontmoetingen"], -1, ""),
            ("External Classic", "https://amklassiek.nl.example.org/car/", ["Toevallige ontmoetingen"], 1, ""),
            ("Repeated link", "https://amklassiek.nl/car0/?utm_source=rss", ["Toevallige ontmoetingen"], 11, ""),
            ("Different GUID same URL", "https://amklassiek.nl/car0/", ["Toevallige ontmoetingen"], 1, ""),
        ] + [(f"Classic {i}", f"https://amklassiek.nl/car{i}/", ["Toevallige ontmoetingen"], i + 1, "")
             for i in reversed(range(1, 10))]
        with patch.object(feed, "fetch_enthusiast_rss", side_effect=[rss(*items), rss()]):
            kept = feed.enthusiast_items()
        self.assertEqual([i.title for i in kept], ["Different GUID same URL"] + [f"Classic {i}" for i in range(1, 8)])
        self.assertEqual([x["status"] for x in feed.debug["sources"]], ["ok", "empty"])

    def test_source_failures_are_distinct_and_never_fall_back_to_html(self):
        other = rss(("Unusual restomod", "https://www.theautopian.com/story/", [], 1, ""))
        for response, status in (
            (HTTPError(self.amk, 403, "Forbidden", {}, None), "blocked"),
            (URLError("timeout"), "error"),
            (b"<html><body>Challenge</body></html>", "error"),
            (rss(), "empty"),
        ):
            with self.subTest(status=status):
                feed.debug["sources"].clear()
                with patch.object(feed, "fetch_enthusiast_rss", side_effect=[response, other]) as fetch:
                    self.assertEqual(len(feed.enthusiast_items()), 1)
                self.assertEqual([call.args[0] for call in fetch.call_args_list], [self.amk, self.autopian])
                self.assertEqual(feed.debug["sources"][0]["status"], status)
                if status == "blocked":
                    self.assertEqual(feed.debug["sources"][0]["http_status"], 403)

    def test_redirect_is_not_followed(self):
        self.assertIsNone(feed.NoRedirect().redirect_request(None, None, 302, "", {}, "https://elsewhere.test/"))

    def test_robots_refusal_prevents_feed_request_and_honors_delay(self):
        for robots in (b"User-agent: *\nDisallow: /feed/",
                       b"User-agent: *\nDisallow: /f*ed/$"):
            with patch.object(feed.urllib.request, "build_opener") as factory:
                opener = factory.return_value
                opener.open.return_value = BytesIO(robots)
                with self.assertRaises(feed.RobotsRestricted):
                    feed.fetch_enthusiast_rss(self.amk)
                self.assertEqual(opener.open.call_count, 1)
                self.assertTrue(opener.open.call_args.args[0].full_url.endswith("/robots.txt"))
        with (patch.object(feed.urllib.request, "build_opener") as factory,
              patch.object(feed.time, "sleep") as sleep):
            opener = factory.return_value
            opener.open.side_effect = [BytesIO(b"User-agent: *\nCrawl-delay: 5"), BytesIO(rss())]
            self.assertEqual(feed.fetch_enthusiast_rss(self.amk), rss())
            self.assertEqual(opener.open.call_count, 2)
            sleep.assert_called_once_with(5)

    def test_core_wins_on_canonical_link_and_similar_title_without_changing_guid(self):
        core = feed.Item("Rare Mazda rotary restoration", "https://example.test/mazda/", "old-guid", "", "AutoWeek", "core")
        same_link = feed.Item("Completely changed title", "https://example.test/mazda?utm_source=feed#part", "new-guid", "", "The Autopian", "extra")
        same_title = feed.Item("Rare Mazda rotary restoration", "https://different.test/car", "xml-id", "", "Auto Motor Klassiek", "extra")
        other = feed.Item("Fiat twin-cam build", "https://example.test/mazda?p=2", "separate-guid", "", "The Autopian", "extra")
        result = feed.dedupe([same_title, same_link, other, core])
        self.assertEqual([(i.source, i.guid) for i in result], [
            ("AutoWeek", "old-guid"), ("The Autopian", "separate-guid"),
        ])
        self.assertEqual(len(feed.debug["duplicates"]), 2)

    def test_main_preserves_channel_identity_and_skips_retired_publishers(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / feed.OUTPUT.name
            diag = Path(tmp) / feed.DEBUG_OUTPUT.name
            with (patch.object(feed, "OUTPUT", out), patch.object(feed, "DEBUG_OUTPUT", diag),
                  patch.object(feed, "fetch_bytes", side_effect=AssertionError("unexpected network fetch")),
                  patch.object(feed, "autoblog_items", return_value=[]),
                  patch.object(feed, "pistonheads_items", return_value=[]),
                  patch.object(feed, "fetch_enthusiast_rss", side_effect=[rss(), rss()])):
                self.assertEqual(run_curated.base.main(), 0)
            existing = ET.parse(feed.OUTPUT).find("channel")
            channel = ET.parse(out).find("channel")
            for key in ("title", "link", "description", "language", "generator"):
                self.assertEqual(channel.findtext(key), existing.findtext(key))
            self.assertEqual(out.name, "micas-autofeed.xml")
            old_guids = {i.findtext("guid") for i in existing.findall("item")
                         if i.findtext("source") == "AutoWeek"}
            self.assertEqual({i.findtext("guid") for i in channel.findall("item")}, old_guids)
            self.assertEqual([row["name"] for row in feed.debug["sources"] if row["status"] == "disabled"],
                             ["Autovisie", "Hagerty"])


if __name__ == "__main__":
    unittest.main()
