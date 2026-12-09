"""R228 demonstration (descriptive only, no trade rule): a real NIFTY futures footprint from Dhan's full-mode recording of
16 Nov 2026 (Drive lake dhan_live_recordings, 09:21 - 10:44, about one packet a second; outside git), and how often the tick
rule (the phone's estimate) agrees with the quote rule (bid / ask) on the same prints.

    python3 -I research/hunt/r228_footprint/r228demo.py      # -> results/demo.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import footprint as F  # noqa: E402

SRC = Path("~/.cache/iraalgo/r228/dhan").expanduser()
FUT = 61471                                  # NIFTY FUT 2026-11-23 (dhan_recording_instruments_20261116.json)
STEP = 5.0
OUT = HERE / "results" / "demo.json"


def main():
    d = pd.read_parquet(SRC / "dhan_feed_20261116.parquet")
    f = d[(d.security_id == FUT) & (d.code == 8)]
    tr = F.trades_from_feed(f)
    q = F.quote_rule(tr.price.values, tr.bid.values, tr.ask.values)
    t = F.tick_rule(tr.price.values)
    ok = np.isfinite(tr.bid.values) & np.isfinite(tr.ask.values)
    inside = ok & (tr.price.values > tr.bid.values) & (tr.price.values < tr.ask.values)
    fp = F.footprint(tr, q, "5min", STEP)
    s = F.bar_summary(fp)
    bars = []
    for b, x in fp.groupby("bar"):
        x = x.sort_values("px")
        bi, si = F.diagonal_imbalances(x, STEP, 3.0, min_vol=650.0)
        r = s[s.bar == b].iloc[0]
        bars.append(dict(bar=str(pd.Timestamp(b).strftime("%H:%M")),
                         levels=[[float(p), float(bv), float(sv)] for p, bv, sv in zip(x.px, x.buy, x.sell)],
                         volume=float(r.volume), delta=float(r.delta), cum_delta=float(r.cum_delta), poc=float(r.poc),
                         buy_imb=bi, sell_imb=si, stacked_buy=F.stacked(bi, STEP), stacked_sell=F.stacked(si, STEP)))
    mins = f.set_index("recv").ltp.resample("1min")
    ohlc = pd.DataFrame(dict(o=mins.first(), h=mins.max(), l=mins.min(), c=mins.last())).dropna()
    nxt = []                                   # does a 5-minute bar's delta sign call the next bar's direction? (descriptive)
    closes = f.set_index("recv").ltp.resample("5min").last()
    for k in range(len(s) - 1):
        b = s.bar.iloc[k]
        c0, c1 = closes.get(b), closes.get(s.bar.iloc[k + 1])
        if c0 is not None and c1 is not None and s.delta.iloc[k] != 0 and c1 != c0:
            nxt.append(int(np.sign(s.delta.iloc[k]) == np.sign(c1 - c0)))
    res = dict(
        source="Dhan full-mode feed, NIFTY FUT 23 Nov 2026 expiry, 16 Nov 2026 " + f.recv.min().strftime("%H:%M") + " - "
               + f.recv.max().strftime("%H:%M"),
        packets=int(len(f)), prints=int(len(tr)), volume=float(tr.qty.sum()), lot=65,
        packets_per_min=float(f.set_index("recv").ltp.resample("1min").count().median()),
        median_print_lots=float(np.median(tr.qty.values) / 65),
        labels=dict(quote_buy_share=float((q > 0).mean()), quote_sell_share=float((q < 0).mean()),
                    inside_spread_share=float(inside.mean()),
                    tick_vs_quote_agree=F.agreement(t, q), tick_vs_quote_agree_volume=F.agreement(t, q, tr.qty.values),
                    tick_unlabelled=float((t == 0).mean())),
        bars=bars, ohlc_1m=[[str(i.strftime("%H:%M")), *map(float, r)] for i, r in ohlc.iterrows()],
        delta_next_bar=dict(n=len(nxt), hit=float(np.mean(nxt)) if nxt else None))
    # Boss, 9 Dec: "The footprint and orderflow should be checked on 1min candle": the same on 1-minute bars, both labels
    res["minute"] = {}
    closes1 = f.set_index("recv").ltp.resample("1min").last()
    for name, lab in (("quote", q), ("tick", t)):
        s1 = F.bar_summary(F.footprint(tr, lab, "1min", STEP))
        s1["close"] = s1.bar.map(closes1)
        out = {}
        for h in (1, 5, 15):
            fwd = s1.close.shift(-h) - s1.close
            m = fwd.notna() & (fwd != 0) & (s1.delta != 0)
            out[f"next_{h}"] = dict(n=int(m.sum()), hit=float((np.sign(s1.delta[m]) == np.sign(fwd[m])).mean()),
                                    rho=float(np.corrcoef(s1.delta[m], fwd[m])[0, 1]))
        r1 = s1.close.diff()
        m = r1.notna()
        out["same_minute_rho"] = float(np.corrcoef(s1.delta[m], r1[m])[0, 1])
        out["bars"] = int(len(s1))
        if name == "quote":
            out["series"] = [[pd.Timestamp(b).strftime("%H:%M"), round(float(c), 1), int(dl / 65), int(cd / 65)]
                             for b, c, dl, cd in zip(s1.bar, s1.close, s1.delta, s1.cum_delta)]
        res["minute"][name] = out
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k not in ("bars", "ohlc_1m")}, indent=1))
    print(len(bars), "bars;", sum(len(b["stacked_buy"]) + len(b["stacked_sell"]) for b in bars), "stacked runs")


if __name__ == "__main__":
    main()
