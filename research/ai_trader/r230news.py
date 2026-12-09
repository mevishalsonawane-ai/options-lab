"""R230 news layer (PREREG.md): a forward-only, timestamped headline log with a lexicon tone, for later testing.

    python3 -I research/ai_trader/r230news.py poll     # fetch the feeds once -> ~/.cache/iraalgo/ai/news/<YYYY-MM-DD>.jsonl

Why forward only: no legal minute-stamped archive of Indian market headlines for 2021-2026 is at hand, so headline
sentiment cannot be backtested honestly. Each headline is stored with `seen_at` (when this reader first saw it, IST)
next to the feed's `published` time; a study may only use a headline from max(published, seen_at) on, so a late feed
can never leak into an earlier minute. Feeds are public RSS that publishers offer for feed readers (the same list the
app reads); no site is scraped. Nothing here trades. Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import email.utils
import hashlib
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
OUT = Path("~/.cache/iraalgo/ai/news").expanduser()
FEEDS = {
    "et_markets": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "moneycontrol_reports": "https://www.moneycontrol.com/rss/marketreports.xml",
    "livemint_markets": "https://www.livemint.com/rss/markets",
    "bs_markets": "https://www.business-standard.com/rss/markets-106.rss",
    "rbi_press": "https://www.rbi.org.in/pressreleases_rss.xml",
}
POS = {"surge", "surges", "rally", "rallies", "gain", "gains", "jump", "jumps", "soar", "soars", "rise", "rises",
       "record", "high", "upgrade", "beat", "beats", "strong", "bullish", "inflow", "inflows", "buy", "cut", "cuts",
       "eases", "recovery", "rebound", "rebounds", "optimism", "boost", "positive"}
NEG = {"fall", "falls", "slump", "slumps", "crash", "crashes", "drop", "drops", "plunge", "plunges", "decline",
       "declines", "low", "downgrade", "miss", "misses", "weak", "bearish", "outflow", "outflows", "sell", "selloff",
       "hike", "hikes", "fear", "fears", "war", "tension", "tensions", "loss", "losses", "slowdown", "negative", "tariff"}
NEGATORS = {"not", "no", "never", "without"}
TAGS = {
    "NIFTY": r"\bnifty\b(?!\s*bank)", "BANKNIFTY": r"bank\s*nifty|banking stocks|\bbanks?\b", "SENSEX": r"\bsensex\b",
    "RBI": r"\brbi\b|repo rate|monetary policy", "FED": r"\bfed\b|fomc|powell", "BUDGET": r"\bbudget\b",
    "FII": r"\bfii|\bfpi|foreign (?:portfolio )?investors", "CRUDE": r"\bcrude|\boil price",
}


def tone(text: str) -> float:
    """Word-list tone in [-1, 1]: (pos - neg) / (pos + neg), a negator flips the next word. 0 when no word hits."""
    w = re.findall(r"[a-z]+", text.lower())
    p = n = 0
    for i, x in enumerate(w):
        flip = i > 0 and w[i - 1] in NEGATORS
        if x in POS:
            n, p = (n + 1, p) if flip else (n, p + 1)
        elif x in NEG:
            p, n = (p + 1, n) if flip else (p, n + 1)
    return 0.0 if p + n == 0 else (p - n) / (p + n)


def tags(text: str) -> list[str]:
    t = text.lower()
    return [k for k, rx in TAGS.items() if re.search(rx, t)]


def parse(xml: bytes, feed: str, seen_at: datetime) -> list[dict]:
    root = ET.fromstring(xml)
    items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    out = []
    for it in items:
        title = (it.findtext("title") or it.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
        if not title:
            continue
        pub = it.findtext("pubDate") or it.findtext("{http://www.w3.org/2005/Atom}updated") or ""
        try:
            pd_ = email.utils.parsedate_to_datetime(pub) if pub else None
        except (TypeError, ValueError):
            pd_ = None
        if pd_ is not None and pd_.tzinfo is None:
            pd_ = pd_.replace(tzinfo=IST)
        published = pd_.astimezone(IST) if pd_ else None
        usable = max(published, seen_at) if published else seen_at
        out.append(dict(id=hashlib.sha1(f"{feed}|{title}".encode()).hexdigest()[:16], feed=feed, title=title,
                        published=published.isoformat() if published else None, seen_at=seen_at.isoformat(),
                        usable_from=usable.isoformat(), tone=round(tone(title), 3), tags=tags(title)))
    return out


def poll(now: datetime | None = None) -> int:
    now = now or datetime.now(IST)
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{now.date()}.jsonl"
    seen = set()
    if f.exists():
        seen = {json.loads(ln)["id"] for ln in f.read_text().splitlines() if ln.strip()}
    new = 0
    with open(f, "a") as fh:
        for name, url in FEEDS.items():
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 research-client"})
                xml = urllib.request.urlopen(req, timeout=20).read()
                for h in parse(xml, name, now):
                    if h["id"] not in seen:
                        seen.add(h["id"])
                        fh.write(json.dumps(h) + "\n")
                        new += 1
            except Exception as e:  # one feed down never stops the others
                print(f"{name}: {type(e).__name__}", file=sys.stderr)
    return new


if __name__ == "__main__":
    if sys.argv[1:] == ["poll"]:
        print(poll(), "new headlines")
