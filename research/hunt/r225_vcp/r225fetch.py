"""R225: NSE cash-market bhavcopies (every traded stock, every session), 1 Jan 2016 - today, into ~/.cache/iraalgo/r225/bhav
(outside git). Old format to 5 Jul 2024 (cmDDMONYYYYbhav.csv.zip), UDiFF from 8 Jul 2024. Polite: one request at a time,
a pause between requests; a weekday with no file (holiday) leaves a .missing marker.

    python3 -I research/hunt/r225_vcp/r225fetch.py

Raw files only; no outcome is computed here. Plain-English notes, 6 Dec 2026.
"""
import datetime as dt
import os
import time
import urllib.request

OUT = os.path.expanduser("~/.cache/iraalgo/r225/bhav")
H = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.nseindia.com/", "Accept": "*/*"}


def url(d):
    if d < dt.date(2024, 7, 8):
        return (f"https://nsearchives.nseindia.com/content/historical/EQUITIES/{d.year}/{d.strftime('%b').upper()}/"
                f"cm{d.strftime('%d%b%Y').upper()}bhav.csv.zip")
    return f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{d:%Y%m%d}_F_0000.csv.zip"


def main():
    os.makedirs(OUT, exist_ok=True)
    d, got, miss = dt.date.fromisoformat(os.environ.get("R225_FROM", "2016-01-01")), 0, 0
    while d <= dt.date.today():
        if d.weekday() < 5:
            fn = f"{OUT}/{d}.csv.zip"
            if not os.path.exists(fn) and not os.path.exists(fn + ".missing"):
                body, code = None, None
                for a in range(3):
                    try:
                        with urllib.request.urlopen(urllib.request.Request(url(d), headers=H), timeout=60) as r:
                            body, code = r.read(), r.status
                        break
                    except urllib.error.HTTPError as e:
                        code = e.code
                        break
                    except Exception:
                        time.sleep(3)
                if body and body[:2] == b"PK":
                    open(fn, "wb").write(body)
                    got += 1
                else:
                    open(fn + ".missing", "w").write(str(code))
                    miss += 1
                time.sleep(0.25)
        d += dt.timedelta(days=1)
    print("downloaded", got, "missing", miss, flush=True)


if __name__ == "__main__":
    main()
