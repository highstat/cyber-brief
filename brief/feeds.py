"""Daily offline defensive bulletin from public CVE metadata. Does not inspect devices."""

import gzip
import hashlib
import html
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from defusedxml import ElementTree

DIR = Path("build")
NOTES = json.loads(Path(__file__).with_name("notes.json").read_text(encoding="utf-8"))
KEV = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
NVD = "https://nvd.nist.gov/feeds/json/cve/2.0/nvdcve-2.0-recent.json.gz"
NEWS = {
    "BleepingComputer": (
        "https://www.bleepingcomputer.com/feed/",
        "www.bleepingcomputer.com",
    ),
    "SecurityWeek": ("https://www.securityweek.com/feed/", "www.securityweek.com"),
    "The Hacker News": (
        "https://feeds.feedburner.com/TheHackersNews",
        "thehackernews.com",
    ),
    "CISA": ("https://www.cisa.gov/cybersecurity-advisories/all.xml", "www.cisa.gov"),
}


def headlines(name, now):
    url, host = NEWS[name]
    try:
        items = ElementTree.fromstring(download(url)).findall(".//item")
        rows = []
        for item in items:
            try:
                date = parsedate_to_datetime(item.findtext("pubDate", "")).astimezone(
                    UTC
                )
                link = item.findtext("link", "").strip()
                title = " ".join(html.unescape(item.findtext("title", "")).split())
                if not title or not now - timedelta(days=7) <= date <= now:
                    continue
                if urlsplit(link).scheme != "https" or urlsplit(link).netloc != host:
                    continue
                rows.append(
                    {
                        "title": title,
                        "url": link,
                        "source": name,
                        "time": date.isoformat(),
                    }
                )
            except (ValueError, TypeError, OverflowError):
                continue
        return rows
    except (OSError, ValueError, ElementTree.ParseError) as e:
        print(f"RSS unavailable for {name}: {e}", file=sys.stderr)
        return []


def select_news(rows):
    seen = set()
    result = []
    priority = re.compile(
        r"(?i)\b(CVE-\d{4}|zero.day|vulnerabilit\w*|exploited|patch(?:es|ed)?|fixes|security update|flaws?)\b"
    )

    def order(i):
        return (i["time"][:10], bool(priority.search(i["title"])), i["time"])

    for r in sorted(rows, key=order, reverse=True):
        key = r["title"].casefold()
        if key in seen or any(x["url"] == r["url"] for x in result):
            continue
        if sum(x["source"] == r["source"] for x in result) >= 2:
            continue
        seen.add(key)
        result.append(r)
    return sorted(result[:5], key=lambda item: item["time"], reverse=True)


def download(url):
    for n in range(3):
        try:
            with urlopen(
                Request(url, headers={"User-Agent": "KindleBulletin/1.0"}), timeout=20
            ) as f:
                raw = f.read(24 * 1024 * 1024)
            if url in [v[0] for v in NEWS.values()]:
                return raw
            return json.loads(gzip.decompress(raw) if url.endswith(".gz") else raw)
        except OSError:
            if n == 2:
                raise
            time.sleep(1 + n)


def parse(t):
    dt = datetime.fromisoformat(t)
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


def score(nvd, cna):
    for k in ["cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2"]:
        for m in sorted(
            nvd.get("metrics", {}).get(k, []), key=lambda m: m.get("type") != "Primary"
        ):
            d = m.get("cvssData", {})
            if d.get("baseScore") is not None:
                return [
                    d["baseScore"],
                    d["version"],
                    "NVD" if m.get("source") == "nvd@nist.gov" else "via NVD",
                ]
    for k in ["cvssV4_0", "cvssV3_1", "cvssV3_0", "cvssV2_0"]:
        for m in cna.get("metrics", []):
            d = m.get(k, {})
            if d.get("baseScore") is not None:
                return [d["baseScore"], d["version"], "CNA"]
    return [None, None, None]


def clean(s):
    return (
        " ".join(str(s or "").split())[:120]
        if str(s).lower() not in ("n/a", "unknown", "none", "na", "unspecified")
        else ""
    )


def excerpt(key, summary):
    # A correction in the feed invalidates the edited copy immediately.
    note = NOTES.get(key)
    if note and hashlib.sha256(summary.encode()).hexdigest() == note["source_sha256"]:
        return {
            "summary": note["text"],
            "check": note.get("check", ""),
            "heading": note.get("heading"),
            "subtitle": note.get("subtitle"),
        }
    return {"summary": summary[:1200]}


def card(args):
    key, n, kev = args
    record = {}
    try:
        record = download("https://cveawg.mitre.org/api/cve/" + key)
    except (OSError, ValueError):
        pass
    if record and (
        record["cveMetadata"]["cveId"] != key
        or record["cveMetadata"]["state"] != "PUBLISHED"
    ):
        return
    cna = record.get("containers", {}).get("cna", {})
    affected = (cna.get("affected") or [{}])[0]
    vendor = clean(kev.get("vendorProject") or affected.get("vendor"))
    product = clean(kev.get("product") or affected.get("product"))
    if (
        vendor
        and product
        and cna.get("title", "")
        .casefold()
        .startswith(f"{vendor} {product}:".casefold())
    ):
        product = cna["title"].split(":")[0]
    if not product:
        return
    cwes = [
        v.get("value", "")
        for w in n.get("weaknesses", [])
        for v in w.get("description", [])
    ]
    cwes += kev.get("cwes", []) or []
    cwes += [
        v.get("cweId", "")
        for w in cna.get("problemTypes", [])
        for v in w.get("descriptions", [])
    ]
    cwe = next((v for v in cwes if re.fullmatch("CWE-[0-9]+", v)), "")
    published = n.get("published") or record.get("cveMetadata", {}).get(
        "datePublished", ""
    )

    def english(rows):
        return next(
            (
                " ".join(r["value"].split())
                for r in rows
                if r.get("lang", "").startswith("en") and r.get("value")
            ),
            "",
        )

    # Use public advisory prose. Leave code samples and long technical sections at the source.
    summary = english(n.get("descriptions", [])) or english(cna.get("descriptions", []))
    summary = re.sub(r"(?<=[.!?])(?=[A-Z][a-z])", " ", summary)
    summary = re.split(
        r"(?i)https?://|```|proof of concept|steps to reproduce|<script", summary
    )[0].strip()
    solution = english(cna.get("solutions", []))
    if len(solution) > 114 or not re.match(
        r"(?i)^(?:update|upgrade|install|apply)\b", solution
    ):
        solution = ""
    return {
        "id": key,
        **excerpt(key, summary),
        "solution": solution[:400],
        "product": product,
        "vendor": vendor,
        "cwe": cwe,
        "score": score(n, cna),
        "published": parse(published).isoformat() if published else "",
        "added": kev.get("dateAdded", ""),
    }


def collect():
    now = datetime.now(UTC)
    with ThreadPoolExecutor(3) as pool:
        fk = pool.submit(download, KEV)
        fd = pool.submit(download, NVD)
        feeds = [pool.submit(headlines, name, now) for name in NEWS]
        k, d = fk.result(), fd.result()
        if (
            not k.get("vulnerabilities")
            or not d.get("vulnerabilities")
            or not -timedelta(minutes=15)
            <= now - parse(d["timestamp"])
            <= timedelta(hours=24)
        ):
            raise ValueError(
                "Missing CISA catalog or NVD feed outside freshness window"
            )
        kev = {v["cveID"]: v for v in k["vulnerabilities"]}
        nvd = {
            v["cve"]["id"]: v["cve"]
            for v in d["vulnerabilities"]
            if v["cve"].get("vulnStatus") != "Rejected"
        }
        first = []
        vendors = set()
        for key in sorted(kev, key=lambda x: kev[x]["dateAdded"], reverse=True):
            v = kev[key]["vendorProject"]
            if v in vendors:
                continue
            first.append(key)
            vendors.add(v)
            if len(first) == 4:
                break
        recent = [
            key
            for key, n in nvd.items()
            if key not in kev
            and now - timedelta(days=1) <= parse(n["published"]) <= now
        ]
        recent.sort(key=lambda x: nvd[x]["published"], reverse=True)
        picks = []
        issuers = set()
        for key in recent:
            issuer = nvd[key]["sourceIdentifier"].split("@")[-1]
            if issuer in issuers:
                continue
            picks.append(key)
            issuers.add(issuer)
        picks.extend(key for key in recent if key not in picks)

        def cards(keys):
            return [
                v
                for v in pool.map(
                    card,
                    [
                        (key, nvd.get(key, {}), kev.get(key, {}))
                        for key in keys
                        if re.fullmatch(r"CVE-\d{4}-\d{4,}", key)
                    ],
                )
                if v
            ]

        known = cards(first)
        new = cards(picks[:6])[:4]
    if len(known) != 4 or (recent and not new):
        raise ValueError("Not enough verified CVE entries")
    news = select_news([r for f in feeds for r in f.result()])
    issue = {
        "news": news,
        "feed": parse(d["timestamp"]).isoformat(),
        "saved": now.isoformat(timespec="minutes"),
        "kevDate": k["dateReleased"][:10],
        "count": len(recent),
        "known": known,
        "new": new,
    }
    return issue
