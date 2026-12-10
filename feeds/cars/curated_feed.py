#!/usr/bin/env python3
"""Build Mica's curated car RSS feed.

AutoWeek is the main news source (already filtered separately). Other sources are
only allowed to contribute enthusiast/editorial material: classics, youngtimers,
owner cars, retrospectives, buying guides, history, maintenance and similar.
Routine news and EV-only content from those extra sources is intentionally
excluded.
"""

from __future__ import annotations

import calendar
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qsl, urljoin, urlparse
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree as ET

import feedparser
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
AUTOWEEK_FEED = ROOT.parent / "autoweek" / "autoweek-filtered.xml"
OUTPUT = ROOT / "micas-autofeed.xml"
DEBUG_OUTPUT = ROOT / "curated-debug.json"

USER_AGENT = (
    "Mozilla/5.0 (compatible; MicasCuratedCarFeed/1.0; "
    "+https://github.com/MicaLovesKPOP/micas-space)"
)

# Extras are stricter than the AutoWeek core feed: if an extra article is
# clearly about an EV, it is omitted. AutoWeek remains responsible for any
# genuinely important EV industry news that is worth seeing.
EV_TERMS = [
    "elektrisch",
    "electric",
    "battery electric",
    "bev",
    "ev-only",
    "ev only",
    "actieradius",
    "rijbereik",
    "laadsnelheid",
    "snelladen",
    "laadpaal",
    "thuisladen",
    "wallbox",
    "tesla",
    "polestar",
    "rivian",
    "lucid",
    "zeekr",
    "xpeng",
    "leapmotor",
    "byd",
    "nio ",
    "e-tron",
    "e tron",
    "id.2",
    "id.3",
    "id.4",
    "id.5",
    "id.7",
    "ioniq 5",
    "ioniq 6",
    "ioniq 9",
    "inster",
    "ex30",
    "ex40",
    "ec40",
    "ev2",
    "ev3",
    "ev4",
    "ev5",
    "ev6",
    "ev9",
    "bmw ix",
    "ix1",
    "ix2",
    "ix3",
    "mercedes eq",
    "eqa",
    "eqb",
    "eqe",
    "eqs",
    "taycan",
    "macan electric",
    "cayenne electric",
]

# Obvious current-affairs/policy/auction-news signals. These are used only for
# extra sources where we want evergreen enthusiast material, not daily news.
NEWSISH_TERMS = [
    "kabinet",
    "tweede kamer",
    "eerste kamer",
    "motie",
    "regeling",
    "bijtelling",
    "belasting",
    "wegenbelasting",
    "wetgeving",
    "verbod",
    "subsidie",
    "accijns",
    "geveild voor",
    "veilingrecord",
    "recordbedrag",
    "duikt op na",
    "nieuw record",
    "verkoopcijfers",
    "marktaandeel",
    "fabriek sluit",
    "failliet",
    "recall",
    "terugroep",
]

AUTOBLOG_FEATURE_TERMS = [
    "#mijnauto",
    "mijn auto",
    "foto van de maand",
    "aankoopadvies",
    "autoblog garage",
    "terugblik",
    "moderne klassieker",
    "toekomstige klassieker",
    "klassieker?",
    "youngtimer voor",
    "oldtimer voor",
    "vergeten auto",
    "vergeten model",
    "hoe zat het ook alweer",
]

AUTOBLOG_FEATURE_TAGS = {
    "mijn auto",
    "foto van de maand",
    "youngtimers",
    "oldtimers",
}

ENTHUSIAST_FEEDS = (
    ("Auto Motor Klassiek", "https://amklassiek.nl/feed/", 8),
    ("The Autopian", "https://www.theautopian.com/feed/", 5),
)
ENTHUSIAST_MAX_AGE = 30 * 24 * 60 * 60
ENTHUSIAST_MAX_BYTES = 2 * 1024 * 1024
ENTHUSIAST_AGENT = "MicasCuratedCarFeed"
ENTHUSIAST_USER_AGENT = f"{ENTHUSIAST_AGENT}/1.1 (+https://github.com/MicaLovesKPOP/micas-space)"
AMK_FEATURE_TAGS = {
    "toevallige ontmoetingen": "eigenaarsverhaal",
    "praktijk en techniek": "klassieke techniek",
    "aankoopadvies": "koopgids",
}
AMK_EXCLUDED_TAGS = {
    "motoren", "bromfietsen", "evenementen", "modelauto's", "column", "advertorial",
    "persberichten", "oldtimers te koop",
}
AMK_FEATURE = re.compile(
    r"\b(?:aankoopadvies|restaur\w*|restomod|lowrider|modelreeks|modellijn\w*|"
    r"bijzondere techniek|op kenteken ging|klassieker\w*|youngtimer\w*)\b"
)
AMK_MOTORCYCLES = re.compile(r"\b(?:motorfiets\w*|motorkleding|bromfiets\w*|op de motor stap\w*)\b")
AMK_FOOTER = re.compile(r"\bhet bericht\b(?=.*\bverscheen eerst op\b)", re.IGNORECASE)
AMK_YEAR_IN_TITLE = re.compile(r"\b(?:19[2-9]\d|200[0-9]|201[0-5])\b")
AUTOPIAN_FEATURE_TAGS = {
    "car history": "autohistorie",
    "cold start": "historie / ontwerp",
    "buyer’s guide": "koopgids",
    "buyer's guide": "koopgids",
    "buying guide": "koopgids",
    "project cars": "eigenaarsauto / project",
    "engineering": "autotechniek",
}
AUTOPIAN_EXCLUDED_TAGS = {
    "the morning dump", "tmd", "comment of the day", "cotd", "autopian asks",
    "motorcycles", "sponsored", "sponsored content", "members only",
}
AUTOPIAN_FEATURE = re.compile(
    r"\b(?:restomod|barn find|project car|buying guide|owner story|"
    r"restoration|mechanical deep dive)\b"
)
AUTOPIAN_NEWS = re.compile(
    r"\b(?:recall(?:s|ed)?|bankruptcy|tariffs?|sales figures|sales record|"
    r"auction record|sold for|filed for bankruptcy|ceo|layoffs|factory closure)\b"
)
NO_SYNDICATION = {"nosyndication", "no syndication", "no-syndication"}

@dataclass
class Item:
    title: str
    link: str
    guid: str
    summary: str
    source: str
    reason: str
    published: str | None = None
    sort_ts: float = 0.0


debug: dict = {
    "generated_at": None,
    "sources": [],
    "decisions": [],
    "duplicates": [],
}


def normalize(value: str) -> str:
    value = html.unescape(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    value = value.replace("\u00a0", " ")
    return re.sub(r"\s+", " ", value).strip()


def lower(value: str) -> str:
    return normalize(value).lower()


def has_ev_signal(text: str) -> tuple[bool, list[str]]:
    text_l = lower(text)
    hits = [term for term in EV_TERMS if term in text_l]
    if re.search(r"(?:^|\W)ev(?:$|\W)", text_l):
        hits.append("ev")
    return bool(hits), sorted(set(hits))


def entry_tags(entry) -> set[str]:
    result = set()
    for tag in entry.get("tags", []) or []:
        term = normalize(tag.get("term", ""))
        if term:
            result.add(term.lower())
    return result


def published_info(entry) -> tuple[str | None, float]:
    published = entry.get("published") or entry.get("updated")
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        try:
            return published, float(calendar.timegm(parsed))
        except Exception:
            pass
    return published, 0.0


def short_summary(entry, limit: int = 450) -> str:
    value = normalize(entry.get("summary", "") or entry.get("description", ""))
    if len(value) > limit:
        return value[: limit - 1].rstrip() + "…"
    return value


def fetch_bytes(url: str) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/xml, text/xml, text/html, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=35) as response:
        return response.read()


def log_source(name: str, url: str, status: str, count: int = 0, error: str | None = None):
    row = {"name": name, "url": url, "status": status, "items": count}
    if error:
        row["error"] = error
    debug["sources"].append(row)


def log_decision(source: str, title: str, link: str, keep: bool, reason: str, details=None):
    row = {
        "source": source,
        "keep": keep,
        "reason": reason,
        "title": title,
        "link": link,
    }
    if details:
        row["details"] = details
    debug["decisions"].append(row)


def log_fetch_error(name: str, url: str, exc: Exception):
    code = exc.code if isinstance(exc, urllib.error.HTTPError) else None
    status = "blocked" if code in {401, 403, 451} or isinstance(exc, RobotsRestricted) else "error"
    log_source(name, url, status, error=str(exc))
    if code is not None:
        debug["sources"][-1]["http_status"] = code
    print(f"{name}: {exc}", file=sys.stderr)


def parse_feed(name: str, url: str):
    try:
        raw = fetch_bytes(url)
        parsed = feedparser.parse(raw)
        if parsed.bozo and not parsed.entries:
            raise RuntimeError(str(parsed.bozo_exception))
        log_source(name, url, "ok" if parsed.entries else "empty", len(parsed.entries))
        return parsed.entries
    except Exception as exc:
        log_fetch_error(name, url, exc)
        return []


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A moved feed needs review, not an automatic switch to a different URL."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class RobotsRestricted(ValueError):
    pass


def robots_delay(raw: bytes, url: str) -> float:
    lines = raw.decode("utf-8-sig").splitlines()
    rules = RobotFileParser()
    rules.parse(lines)
    if not rules.can_fetch(ENTHUSIAST_AGENT, url):
        raise RobotsRestricted("robots.txt verbiedt de RSS-route")
    # Python 3.12 does not implement wildcard or end-anchor matching.
    # Fail closed for a matching disallow it might have missed.
    for line in lines:
        directive, _, value = line.split("#", 1)[0].partition(":")
        value = value.strip()
        if directive.strip().lower() == "disallow" and ("*" in value or "$" in value):
            pattern = re.escape(value.removesuffix("$")).replace(r"\*", ".*")
            if re.match(pattern + ("$" if value.endswith("$") else ""), urlparse(url).path):
                raise RobotsRestricted("robots.txt beperkt de RSS-route via patroon")
    rate = rules.request_rate(ENTHUSIAST_AGENT)
    delay = max(rules.crawl_delay(ENTHUSIAST_AGENT) or 0,
                rate.seconds / rate.requests if rate and rate.requests else 0)
    if delay > 15:
        raise RobotsRestricted("robots.txt vraagt langer uitstel dan deze run ondersteunt")
    return delay


def fetch_enthusiast_rss(url: str) -> bytes:
    opener = urllib.request.build_opener(NoRedirect())

    def read(target, accept, limit):
        req = urllib.request.Request(
            target, headers={"User-Agent": ENTHUSIAST_USER_AGENT, "Accept": accept}
        )
        with opener.open(req, timeout=15) as response:
            raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ValueError(f"respons boven limiet: {target}")
        return raw

    robots = read(urljoin(url, "/robots.txt"), "text/plain", 512 * 1024)
    if robots.lstrip().startswith(b"<"):
        raise ValueError("robots.txt is geen tekstbestand")
    delay = robots_delay(robots, url)
    if delay:
        time.sleep(delay)
    return read(url, "application/rss+xml, application/atom+xml, application/xml, text/xml",
                ENTHUSIAST_MAX_BYTES)


def core_autoweek_items() -> list[Item]:
    if not AUTOWEEK_FEED.exists():
        log_source("AutoWeek core", str(AUTOWEEK_FEED), "missing")
        return []

    parsed = feedparser.parse(AUTOWEEK_FEED.read_bytes())
    result = []
    for entry in parsed.entries:
        published, ts = published_info(entry)
        result.append(
            Item(
                title=normalize(entry.get("title", "")),
                link=entry.get("link", ""),
                guid=entry.get("id") or entry.get("link", "") or entry.get("title", ""),
                summary=short_summary(entry),
                source="AutoWeek",
                reason="gefilterd hoofdnieuws",
                published=published,
                sort_ts=ts,
            )
        )
    log_source("AutoWeek core", str(AUTOWEEK_FEED), "ok", len(result))
    return result


def autoblog_items() -> list[Item]:
    name = "Autoblog"
    url = "https://www.autoblog.nl/feed/news.xml"
    result = []

    for entry in parse_feed(name, url):
        title = normalize(entry.get("title", ""))
        summary = short_summary(entry)
        text = f"{title} {summary}"
        tags = entry_tags(entry)
        ev, ev_hits = has_ev_signal(text)

        if ev:
            log_decision(name, title, entry.get("link", ""), False, "EV-extra", {"ev": ev_hits})
            continue

        text_l = lower(text)
        news_hits = [term for term in NEWSISH_TERMS if term in text_l]
        feature_hits = [term for term in AUTOBLOG_FEATURE_TERMS if term in text_l]
        tag_hits = sorted(tags & AUTOBLOG_FEATURE_TAGS)

        # A year-based retrospective is useful even if the word "klassieker"
        # is absent, e.g. "25 jaar MINI".
        anniversary = bool(
            re.search(r"\b(?:20|25|30|35|40|45|50|60|70|75|80|90|100)\s+jaar\b", text_l)
        )

        # Youngtimer/oldtimer tags by themselves can contain daily policy/news
        # posts, so require either no news signal plus some enthusiast context,
        # or one of the strong recurring feature markers above.
        enthusiast_context = any(
            term in text_l
            for term in (
                "klassieker",
                "youngtimer",
                "oldtimer",
                "restomod",
                "historie",
                "geschiedenis",
                "icoon",
                "iconisch",
                "uit de jaren",
                "jaren 80",
                "jaren 90",
                "jaren '80",
                "jaren '90",
            )
        )

        keep = bool(feature_hits or anniversary or (tag_hits and enthusiast_context and not news_hits))
        if not keep:
            log_decision(
                name,
                title,
                entry.get("link", ""),
                False,
                "geen unieke Autoblog-feature",
                {"feature": feature_hits, "tags": tag_hits, "news": news_hits},
            )
            continue

        if news_hits and not (feature_hits or anniversary):
            log_decision(
                name,
                title,
                entry.get("link", ""),
                False,
                "dagelijks/politiek nieuws",
                {"news": news_hits},
            )
            continue

        reason_bits = feature_hits[:1] or tag_hits[:1] or (["jubileum/terugblik"] if anniversary else [])
        reason = "Autoblog " + (reason_bits[0] if reason_bits else "liefhebbersfeature")
        published, ts = published_info(entry)
        item = Item(
            title=title,
            link=entry.get("link", ""),
            guid=entry.get("id") or entry.get("link", "") or title,
            summary=summary,
            source=name,
            reason=reason,
            published=published,
            sort_ts=ts,
        )
        result.append(item)
        log_decision(name, title, item.link, True, reason)

    return result


def enthusiast_reason(name: str, title: str, summary: str, tags: set[str]):
    if name == "Auto Motor Klassiek":
        summary = AMK_FOOTER.split(summary, maxsplit=1)[0]
    text = lower(f"{title} {summary[:450]}")
    ev, hits = has_ev_signal(f"{text} {' '.join(sorted(tags))}")
    if tags & NO_SYNDICATION:
        return None, "geen syndicatie", None
    if ev:
        return None, "EV-extra", {"ev": hits}
    if name == "Auto Motor Klassiek":
        if tags & AMK_EXCLUDED_TAGS or AMK_MOTORCYCLES.search(text):
            return None, "geen autofeature", None
        if any(term in text for term in NEWSISH_TERMS):
            return None, "dagelijks/politiek/veilingnieuws", None
        for tag, reason in AMK_FEATURE_TAGS.items():
            if tag in tags:
                return reason, None, None
        if "artikelen" in tags and (
            AMK_FEATURE.search(text) or AMK_YEAR_IN_TITLE.search(title)
        ):
            return "klassieker / youngtimer", None, None
    else:
        if tags & AUTOPIAN_EXCLUDED_TAGS or AUTOPIAN_NEWS.search(lower(title)):
            return None, "dagelijks nieuws / geen autofeature", None
        for tag, reason in AUTOPIAN_FEATURE_TAGS.items():
            if tag in tags:
                return reason, None, None
        if AUTOPIAN_FEATURE.search(lower(title)):
            return "autotechniek / project", None, None
    return None, "geen unieke liefhebbersfeature", None


def enthusiast_items() -> list[Item]:
    result = []
    now = datetime.now(timezone.utc).timestamp()
    for name, url, limit in ENTHUSIAST_FEEDS:
        try:
            parsed = feedparser.parse(fetch_enthusiast_rss(url))
            if parsed.bozo or not parsed.version:
                raise ValueError("ongeldige RSS/Atom")
        except Exception as exc:
            log_fetch_error(name, url, exc)
            continue

        log_source(name, url, "ok" if parsed.entries else "empty", len(parsed.entries))
        hostname = urlparse(url).hostname
        candidates = sorted(
            ((published_info(entry), entry) for entry in parsed.entries),
            key=lambda row: row[0][1], reverse=True,
        )
        accepted_links = set()
        for (published, ts), entry in candidates:
            if not now - ENTHUSIAST_MAX_AGE <= ts <= now:
                continue
            title = normalize(entry.get("title", ""))
            link = entry.get("link", "")
            try:
                target = urlparse(link)
                valid = (target.scheme == "https" and target.netloc == hostname
                         and target.path not in {"", "/", "/feed/"})
            except ValueError:
                valid = False
            if not title or not valid:
                log_decision(name, title, link, False, "geen geldige uitgeverslink")
                continue
            reason, rejection, details = enthusiast_reason(
                name, title, normalize(entry.get("summary", "")), entry_tags(entry)
            )
            if not reason:
                log_decision(name, "" if rejection == "geen syndicatie" else title,
                             "" if rejection == "geen syndicatie" else link, False, rejection, details)
                continue
            if link_key(link) in accepted_links:
                log_decision(name, title, link, False, "dubbele uitgeverslink")
                continue
            if len(accepted_links) >= limit:
                log_decision(name, title, link, False, "bronlimiet")
                continue
            accepted_links.add(link_key(link))
            # Link index only. The publisher's teaser is a filter input, not output.
            result.append(Item(title, link, entry.get("id") or link, "", name, reason, published, ts))
            log_decision(name, title, link, True, reason)
    return result


def anchor_title(anchor) -> str:
    heading = anchor.find(["h1", "h2", "h3", "h4", "h5"])
    if heading:
        return normalize(heading.get_text(" ", strip=True))
    text = normalize(anchor.get_text(" ", strip=True))
    # Avoid swallowing a whole card including long teaser/byline text.
    if len(text) > 180:
        text = text[:180].rsplit(" ", 1)[0] + "…"
    return text


def scrape_listing(
    name: str,
    url: str,
    host_suffix: str,
    accept: Callable[[str, str], bool],
    reason: str,
    max_items: int = 20,
) -> list[Item]:
    try:
        raw = fetch_bytes(url)
        soup = BeautifulSoup(raw, "html.parser")
    except Exception as exc:
        log_fetch_error(name, url, exc)
        return []

    seen = set()
    result = []
    now = datetime.now(timezone.utc).timestamp()

    for anchor in soup.find_all("a", href=True):
        href = urljoin(url, anchor.get("href", ""))
        parsed = urlparse(href)
        if not parsed.hostname or not parsed.hostname.endswith(host_suffix):
            continue
        href = href.split("#", 1)[0]
        if href in seen:
            continue

        title = anchor_title(anchor)
        if len(title) < 8 or not accept(title, href):
            continue
        seen.add(href)

        ev, ev_hits = has_ev_signal(title)
        if ev:
            log_decision(name, title, href, False, "EV-extra", {"ev": ev_hits})
            continue

        item = Item(
            title=title,
            link=href,
            guid=href,
            summary="",
            source=name,
            reason=reason,
            published=None,
            # Keep page order stable without publishing a fake date.
            sort_ts=now - len(result),
        )
        result.append(item)
        log_decision(name, title, href, True, reason)
        if len(result) >= max_items:
            break

    log_source(name, url, "ok" if result else "empty", len(result))
    return result


def pistonheads_items() -> list[Item]:
    sources = [
        (
            "PistonHeads PH Heroes",
            "https://www.pistonheads.com/news/heroes",
            lambda t, u: "ph heroes" in lower(t) or "features-heroes" in u,
            "PH Heroes / terugblik",
        ),
        (
            "PistonHeads Buying Guides",
            "https://www.pistonheads.com/news/guides",
            lambda t, u: "buying guide" in lower(t) or "buying-guides" in u,
            "Used Buying Guide",
        ),
        (
            "PistonHeads Six of the Best",
            "https://www.pistonheads.com/news/six-of-the-best",
            lambda t, u: "six of the best" in lower(t) or "six-of-the-best" in u,
            "Six of the Best",
        ),
        (
            "PistonHeads Shed of the Week",
            "https://www.pistonheads.com/news/shed-of-the-week",
            lambda t, u: "shed of the week" in lower(t),
            "Shed of the Week",
        ),
        (
            "PistonHeads Spotted",
            "https://www.pistonheads.com/news/spotted",
            lambda t, u: (
                "spotted" in lower(t)
                or "brave pill" in lower(t)
                or "auction block" in lower(t)
                or "spottedykywt" in u
            ),
            "Spotted / Brave Pill",
        ),
    ]

    result = []
    for name, url, accept, reason in sources:
        result.extend(scrape_listing(name, url, "pistonheads.com", accept, reason, max_items=16))
    return result


def link_key(link: str):
    try:
        parsed = urlparse(link)
        if not parsed.hostname:
            return None
        query = tuple(sorted(
            (key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
            if not key.lower().startswith("utm_")
        ))
        return parsed.hostname, parsed.path.rstrip("/"), query
    except ValueError:
        return None


def title_tokens(title: str) -> set[str]:
    text = lower(title)
    text = re.sub(r"#\w+", " ", text)
    text = re.sub(r"\b(?:ph heroes|six of the best|shed of the week|used buying guide)\b", " ", text)
    words = re.findall(r"[a-z0-9à-ÿ]+", text)
    stop = {
        "de", "het", "een", "en", "van", "voor", "met", "op", "in", "is", "dit",
        "deze", "the", "a", "an", "of", "and", "for", "with", "to", "on", "this",
        "that", "car", "auto",
    }
    return {w for w in words if len(w) > 2 and w not in stop}


def similar_titles(a: str, b: str) -> bool:
    ta = title_tokens(a)
    tb = title_tokens(b)
    if len(ta) < 3 or len(tb) < 3:
        return False
    overlap = len(ta & tb)
    union = len(ta | tb)
    return overlap >= 3 and union > 0 and overlap / union >= 0.72


def dedupe(items: list[Item]) -> list[Item]:
    # AutoWeek is intentionally first: if a rare duplicate slips in from an
    # extra source, retain the core item and discard the extra.
    source_rank = {
        "AutoWeek": 0,
        "Autoblog": 1,
        **{name: 4 for name, _, _ in ENTHUSIAST_FEEDS},
    }
    ordered = sorted(
        items,
        key=lambda item: (
            source_rank.get(item.source, 3),
            -item.sort_ts,
            lower(item.title),
        ),
    )

    kept: list[Item] = []
    seen_guids = {}
    seen_links = {}
    for item in ordered:
        key = link_key(item.link)
        duplicate_of = seen_guids.get(item.guid) or (seen_links.get(key) if key else None)
        if duplicate_of is None:
            duplicate_of = next((other for other in kept if similar_titles(item.title, other.title)), None)
        if duplicate_of:
            debug["duplicates"].append(
                {
                    "dropped_source": item.source,
                    "dropped_title": item.title,
                    "kept_source": duplicate_of.source,
                    "kept_title": duplicate_of.title,
                }
            )
            continue
        seen_guids[item.guid] = item
        if key:
            seen_links[key] = item
        kept.append(item)

    return sorted(kept, key=lambda item: item.sort_ts, reverse=True)


def add_text(parent, tag: str, value: str | None, attrs=None):
    if value:
        ET.SubElement(parent, tag, attrs or {}).text = str(value)


def build_feed(items: list[Item]) -> bytes:
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    add_text(channel, "title", "Mica's Autonieuws — liefhebberseditie")
    add_text(channel, "link", "https://github.com/MicaLovesKPOP/micas-space")
    add_text(
        channel,
        "description",
        "Gefilterd AutoWeek-nieuws plus alleen unieke liefhebbersfeatures van andere bronnen: "
        "klassiekers, youngtimers, eigenaren, historie, koopgidsen en techniek. "
        "Geen gewone duplicaatnieuwsstroom en geen EV-features.",
    )
    add_text(channel, "language", "nl-NL")
    add_text(channel, "lastBuildDate", format_datetime(datetime.now(timezone.utc)))
    add_text(channel, "generator", "MicasCuratedCarFeed")

    for item in items[:120]:
        node = ET.SubElement(channel, "item")
        add_text(node, "title", item.title)
        add_text(node, "link", item.link)
        guid = ET.SubElement(node, "guid", {"isPermaLink": "false"})
        guid.text = item.guid
        add_text(node, "pubDate", item.published)
        add_text(node, "category", item.reason)
        add_text(node, "source", item.source, {"url": item.link})

        desc = f"{item.source} • {item.reason}"
        if item.summary:
            desc += f"\n\n{item.summary}"
        add_text(node, "description", desc)

    ET.indent(rss, space="  ")
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)


def main() -> int:
    all_items: list[Item] = []
    all_items.extend(core_autoweek_items())
    all_items.extend(autoblog_items())
    log_source("Autovisie", "https://www.autovisie.nl/", "disabled",
               error="Vijf categoriefeeds structureel HTTP 403; geen automatische toegangspoging")
    log_source("Hagerty", "https://www.hagerty.com/legal", "disabled",
               error="Geen geautomatiseerde toegang tot HTML-rubrieken volgens gebruiksvoorwaarden")
    all_items.extend(pistonheads_items())
    all_items.extend(enthusiast_items())

    curated = dedupe(all_items)
    OUTPUT.write_bytes(build_feed(curated))

    debug["generated_at"] = datetime.now(timezone.utc).isoformat()
    debug["input_items"] = len(all_items)
    debug["output_items"] = len(curated)
    DEBUG_OUTPUT.write_text(
        json.dumps(debug, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Curated feed: {len(all_items)} input -> {len(curated)} output")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
