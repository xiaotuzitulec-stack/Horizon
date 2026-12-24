"""Collect public feed metadata only for downstream briefing tasks."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

FEEDS = {
    "OpenAI": "https://openai.com/news/rss.xml",
    "NVIDIA": "https://blogs.nvidia.com/feed/",
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml",
    "CNBC Markets": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "TechCrunch AI": "https://techcrunch.com/category/artificial-intelligence/feed/",
    "Ars Technica": "https://feeds.arstechnica.com/arstechnica/index",
    "Nasdaq Markets": "https://www.nasdaq.com/feed/rssoutbound?category=Markets",
}
UTC = timezone.utc


def parse(raw, name, now):
    root = ET.fromstring(raw)
    if root.tag.split("}")[-1] not in ("rss", "feed", "RDF"):
        raise ValueError("unrecognized feed")
    for item in root.iter():
        if item.tag.split("}")[-1] not in ("item", "entry"):
            continue
        fields = {e.tag.split("}")[-1]: (e.get("href") or e.text or "").strip() for e in item}
        link = fields.get("link", "")
        title = " ".join(fields.get("title","").split())[:240]
        stamp = fields.get("pubDate") or fields.get("published") or fields.get("updated")
        if not (link.startswith("https://") and title and stamp):
            continue
        try:
            host = urlsplit(link).hostname or ""
            domain = urlsplit(FEEDS[name]).hostname.removeprefix("www.")
            domain = {"Ars Technica":"arstechnica.com"}.get(name, domain)
            if host != domain and not host.endswith("." + domain):
                continue
            try:
                date = parsedate_to_datetime(stamp)
            except ValueError:
                date = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if date.tzinfo and now - timedelta(hours=36) <= date <= now:
                yield dict(source=name, title=title, url=link, time=date.astimezone(UTC).isoformat())
        except (ValueError, TypeError, OverflowError):
            continue


def main():
    now = datetime.now(UTC)
    items, status = {}, {}
    for name, url in FEEDS.items():
        try:
            with urlopen(Request(url, headers={"User-Agent":"HorizonRSS/1.0"}), timeout=10) as response:
                raw = response.read(8000000)
            rows = sorted(parse(raw, name, now), key=lambda r:r["time"], reverse=True)[:12]
            status[name] = len(rows)
            items.update({r["url"]:r for r in rows})
        except Exception as exc:
            status[name] = type(exc).__name__
    print(status)
    if not any(type(v) is int for v in status.values()):
        raise SystemExit("No feeds available")
    snapshot = dict(collected_at=now.isoformat(), status=status, items=list(items.values()))
    Path("public-feeds.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2)+"\n")


if __name__ == "__main__":
    main()
