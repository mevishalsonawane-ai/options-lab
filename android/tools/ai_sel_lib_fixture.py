"""The AI selector's indicator library, parity fixture: research R237's `library(x)` (research/ai_trader/r237lib.py, branch
claude/ai-trader-20261209: 55 indicator inputs - moving averages, channels, oscillators - from one index's continuous 5-minute bars) run
by the research's own code, for the engine's port AiSelLib.kt (AiSelLibTest holds the two equal):

    python3 -I android/tools/ai_sel_lib_fixture.py > android/engine/src/test/resources/aisel/lib.json.gz
    python3 -I android/tools/ai_sel_lib_fixture.py android/engine/src/test/resources/aisel/lib.json.gz [<checkout with research/ai_trader>]

The second argument is the checkout whose research/ai_trader is read (default: this file's own checkout). The output is one gzipped JSON
(written as `gzip -n -9` does: no name, no time, so a rerun gives the same bytes on the same machine):

names   the 55 outputs in the research's own order (the dict's insertion order).
series  each with its inputs o, h, l, c (whole) and `out`: every output's expected values for the LAST len(out[name]) bars (the
        synthetic series and the first real one whole; the other real ones their last 300 bars, to keep the file small - the port is
        still fed the whole input).
        real       three series from the research cache (~/.cache/iraalgo/ai/grid, needed only to REBUILD this file, never to run the
                   test): r250ref.mini(World().G[und], i, 20) through r235meta.bars, for NIFTY at session 1100, SENSEX at 700 and
                   MIDCPNIFTY at 400 - 21 sessions each, about 1,575 bars, what the phone will feed.
        synthetic  seeded (237), no private data: short series (1, 2, 5, 20 and 60 bars: every window still filling), flat prices (zero range,
                   zero change: every "above zero" guard), flat - moving - flat, twice (the rolling sums coming back to exactly zero), a
                   monotone rise and a monotone fall, alternating bars, a walk with two huge jumps, one with h == l on a third of its
                   bars, a walk on small prices, one with missing (NaN) prices on a few bars and one with a price of zero on three
                   (the research never feeds either; they hold the port's NaN and divide-by-zero handling to numpy's and
                   pandas').
prims   the rolling and exponential helpers on a seeded array with NaN and +/-inf in it, by pandas itself as r237lib calls it
        (rolling(n) sum / mean / max / min / median / std(ddof=0) / kurt / apply, ewm(adjust=False) by span and by alpha): pandas skips
        a NaN, turns an inf into NaN first, and answers NaN until the window holds n real values. Also one array built to make
        pandas recompute an unstable variance and kurtosis, two that leave its rolling mean a remainder of the wrong sign, and one
        whose windows empty (pandas 3.0.5's rolling kurtosis then stays NaN to the end: the port repeats that too).

Numbers are written with repr (17 significant digits: they read back to the same double); NaN is null, +inf / -inf the strings "inf" /
"-inf" (no output holds one: the research ends with "not finite -> NaN").

Made with numpy 2.5.3 and pandas 3.0.5. pandas' rolling sums, means, variances and kurtosis are online (add the new bar, remove the old
one, Kahan-compensated) and AiSelLib.kt mirrors pandas 3.0.5's own steps; another pandas may differ in the last digits, far inside the
test's tolerance (1e-9). The weighted sums are numpy's dot (BLAS: its order of adding depends on the machine), the same.

Plain-English notes, 11 Dec 2026.
"""
import gzip
import io
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
out_path = sys.argv[1] if len(sys.argv) > 1 else None
repo = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE.parents[2]
AI = repo / "research" / "ai_trader"
if not (AI / "r237lib.py").exists():
    sys.exit(f"{AI}/r237lib.py not found: pass a checkout of branch claude/ai-trader-20261209 as the second argument")
sys.path.insert(0, str(AI))

import pandas as pd  # noqa: E402
import r237lib as LB  # noqa: E402

REAL = (("NIFTY", 1100), ("SENSEX", 700), ("MIDCPNIFTY", 400))
TAIL = 300          # the bars kept of each output of the 2nd and 3rd real series
SEED = 237


def num(x):
    x = float(x)
    if x != x:
        return "null"
    if math.isinf(x):
        return '"inf"' if x > 0 else '"-inf"'
    return repr(x)


def arr(v):
    return "[" + ",".join(num(x) for x in v) + "]"


def tick(x):
    """Prices on a 0.05 grid, as the exchange prints them (many exact ties)."""
    return np.round(np.asarray(x, float) * 20) / 20


def ohlc_from_close(rng, c, wick=6.0):
    """Bars around a close path: the open is the last close plus a little, the high and low reach past both."""
    c = tick(c)
    o = tick(np.r_[c[0], c[:-1]] + rng.normal(0, wick / 4, len(c)))
    h = tick(np.maximum(o, c) + np.abs(rng.normal(0, wick, len(c))))
    l = tick(np.minimum(o, c) - np.abs(rng.normal(0, wick, len(c))))
    return o, h, l, c


def walk(rng, n, start=24000.0, step=12.0):
    return start + np.cumsum(rng.normal(0, step, n))


def synthetic():
    rng = np.random.default_rng(SEED)
    out = []

    def add(name, o, h, l, c):
        out.append((name, *(np.asarray(v, float).copy() for v in (o, h, l, c))))

    for n in (1, 2, 5, 20, 60):
        add(f"short{n}", *ohlc_from_close(rng, walk(rng, n)))
    flat = np.full(150, 22000.0)
    add("flat", flat, flat, flat, flat)
    # flat, then moving, then flat again (twice): the rolling sums must come back to exactly zero where pandas' do. The second flat
    # stretch is short (45 bars: the ATR must not fade to nothing, or the last digit of a weighted sum - numpy's own adding order -
    # is blown up past any tolerance); the third keeps a range of 10 on a close that never changes, 110 bars for the long windows.
    c = np.r_[np.full(80, 24000.0), walk(rng, 120), np.full(45, 24100.0), walk(rng, 60, start=24100.0), np.full(110, 24180.0)]
    o, h, l, c = ohlc_from_close(rng, c)
    for a, b in ((0, 80), (200, 245)):
        o[a + 1:b] = h[a + 1:b] = l[a + 1:b] = c[a + 1:b]
    o[0] = h[0] = l[0] = c[0]
    o[306:] = c[306:]
    h[306:] = c[306:] + 5.0
    l[306:] = c[306:] - 5.0
    add("flat_move_flat", o, h, l, c)
    i = np.arange(320)
    c = 20000.0 + 7.5 * i
    add("trend_up", c - 5.0, c + 2.5, c - 7.5, c)
    c = 52000.0 - 11.25 * i
    add("trend_down", c + 10.0, c + 12.5, c - 1.25, c)
    c = 24000.0 + np.where(np.arange(260) % 2 == 0, 10.0, -10.0)
    add("alternating", np.r_[c[0], c[:-1]], np.full(260, 24012.5), np.full(260, 23987.5), c)
    c = walk(rng, 330)
    c[150:] *= 1.08
    c[220:] *= 0.85
    add("jumps", *ohlc_from_close(rng, c))
    o, h, l, c = ohlc_from_close(rng, walk(rng, 330))
    same = rng.random(330) < 0.33
    o[same] = h[same] = l[same] = c[same]            # no range on a third of the bars
    stuck = rng.random(330) < 0.10
    stuck[0] = False
    for j in np.flatnonzero(stuck):                   # and some that also repeat the last close: no change at all
        o[j] = h[j] = l[j] = c[j] = c[j - 1]
    add("h_eq_l", o, h, l, c)
    add("small_prices", *ohlc_from_close(rng, walk(rng, 300, start=42.0, step=0.4), wick=0.3))
    o, h, l, c = ohlc_from_close(rng, walk(rng, 300))
    c[140] = np.nan
    h[180] = np.nan
    l[181] = np.nan
    o[230] = np.nan
    o[260] = h[260] = l[260] = c[260] = np.nan
    add("nan_bars", o, h, l, c)
    o, h, l, c = ohlc_from_close(rng, walk(rng, 300, start=42.0, step=0.4), wick=0.3)
    c[150] = l[150] = 0.0                              # a close of zero: the divisions by a price give inf, as numpy's do
    c[200] = l[200] = 0.0
    o[201] = c[201] = l[201] = 0.0                     # and two in a row: 0 / 0
    add("zero_price", o, h, l, c)
    return out


def real():
    import r235meta as ME
    import r250ref as R
    W = R.World()
    out = []
    for und, i in REAL:
        x = ME.bars(R.mini(W.G[und], i, 20))
        out.append((f"{und}@{i}", *(x[k].to_numpy(float) for k in ("o", "h", "l", "c"))))
    return out


def one(name, kind, o, h, l, c, keep):
    with np.errstate(all="ignore"):
        F = LB.library(pd.DataFrame(dict(o=o, h=h, l=l, c=c)))
    names = list(F)
    for v in F.values():
        assert len(v) == len(c) and not np.isinf(v).any()
    n = len(c) if keep is None else min(keep, len(c))
    body = ",".join('"%s":%s' % (k, arr(F[k][len(c) - n:])) for k in names)
    return names, '{"name":"%s","kind":"%s","n":%d,"o":%s,"h":%s,"l":%s,"c":%s,"out":{%s}}' % (
        name, kind, len(c), arr(o), arr(h), arr(l), arr(c), body)


def prims():
    """pandas' own answers on an array with holes, as r237lib's helpers call it."""
    rng = np.random.default_rng(SEED + 1)
    x = np.round(100 + np.cumsum(rng.normal(0, 1.5, 90)), 2)
    x[[0, 1, 17, 18, 19, 40, 63]] = np.nan
    x[30] = np.inf
    x[52] = -np.inf
    x[70:78] = x[69]                                  # a run of equal values
    y = x.copy()
    y[0] = 101.5                                      # the same with a real first value (the ewm seed)
    w = np.array([1.0, 2.0, 3.0])
    cases = {}
    for tag, v in (("x", x), ("y", y)):
        s = pd.Series(v)
        with np.errstate(all="ignore"):
            cases[tag] = dict(
                sum5=s.rolling(5).sum(), mean5=s.rolling(5).mean(), max5=s.rolling(5).max(), min5=s.rolling(5).min(),
                median4=s.rolling(4).median(), median5=s.rolling(5).median(), std5=s.rolling(5).std(ddof=0),
                kurt6=s.rolling(6).kurt(), wsum3=pd.Series(LB.wsum(v, w)),
                rank4=s.rolling(4).apply(lambda q: float((q[:-1] < q[-1]).mean() * 100), raw=True),
                ema3=s.ewm(span=3, adjust=False).mean(), ema5=s.ewm(span=5, adjust=False).mean(),
                rma14=s.ewm(alpha=1.0 / 14, adjust=False).mean(), alpha01=s.ewm(alpha=2 / 20, adjust=False).mean())
    # a series built to trip pandas' "numerically unstable" recompute in the rolling variance and kurtosis
    z = np.r_[rng.normal(0, 1e-3, 12), 1e9, rng.normal(0, 1e-3, 30), -3e8, rng.normal(0, 1e-3, 20)]
    s = pd.Series(z)
    cases["z"] = dict(std5=s.rolling(5).std(ddof=0), kurt6=s.rolling(6).kurt(), sum5=s.rolling(5).sum(), mean5=s.rolling(5).mean())
    # all above zero (then all below): after the huge values leave the window the running sum is left with a remainder of the wrong
    # sign, and pandas' rolling mean answers 0 ("all positive": never below zero)
    p = np.array([637330948611.608, 1.465036399325611e+16, 772088.893, 384756667483.303, 4.798525873153221e+16, 0.0, 0.0, 0.189])
    for tag, v in (("p", p), ("q", -p)):
        s = pd.Series(v)
        cases[tag] = dict(mean3=s.rolling(3).mean(), sum3=s.rolling(3).sum())
    assert cases["p"]["mean3"].iloc[7] == 0 and cases["q"]["mean3"].iloc[7] == 0
    # windows that empty (one real value, then only NaN): pandas' variance starts afresh; its kurtosis is left NaN for good
    g = np.array([3.0] + [np.nan] * 6 + [5.0, 7.0, 4.0, 6.0, 8.0, 9.5, 1.0, 2.5] + [np.nan] * 7 + [2.0, 4.0, 3.0, 8.0, 1.0, 7.0, 6.5, 2.2, 9.1])
    s = pd.Series(g)
    cases["g"] = dict(std5=s.rolling(5).std(ddof=0), kurt6=s.rolling(6).kurt(), sum5=s.rolling(5).sum(), mean5=s.rolling(5).mean(),
                      max5=s.rolling(5).max(), median5=s.rolling(5).median(), ema5=s.ewm(span=5, adjust=False).mean())
    assert cases["g"]["kurt6"].isna().all() and cases["g"]["std5"].notna().sum() == 9
    ins = dict(x=x, y=y, z=z, p=p, q=-p, g=g)
    return "{" + ",".join('"%s":{"in":%s,"out":{%s}}' % (
        tag, arr(ins[tag]), ",".join('"%s":%s' % (k, arr(np.asarray(v, float))) for k, v in cs.items())) for tag, cs in cases.items()) + "}"


def main():
    parts, names = [], None
    series = [("real", s) for s in real()] + [("synthetic", s) for s in synthetic()]
    for j, (kind, (name, o, h, l, c)) in enumerate(series):
        nm, text = one(name, kind, o, h, l, c, TAIL if kind == "real" and j > 0 else None)
        assert names is None or nm == names
        names = nm
        parts.append(text)
    assert len(names) == 55
    note = ("r237lib.library by research/ai_trader/r237lib.py (numpy %s, pandas %s); out holds each output's last len(out[name]) bars; "
            "NaN is null") % (np.__version__, pd.__version__)
    text = '{"note":%s,"names":%s,"series":[%s],"prims":%s}' % (json.dumps(note), json.dumps(names), ",".join(parts), prims())
    json.loads(text)                                  # well-formed
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=buf, mode="wb", compresslevel=9, mtime=0) as g:
        g.write(text.encode())
    data = buf.getvalue()
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(data)
        print(f"{out_path}: {len(data):,} bytes ({len(text):,} of JSON), {len(parts)} series", file=sys.stderr)
    else:
        sys.stdout.buffer.write(data)


main()
