"""R229 signals (PREREG.md): Drysdale's VWAP Wave setups on one session of index minutes.

Pure functions, no option prices. `bands` builds the time-weighted VWAP proxy and its deviation bands per minute; `bars`
groups minutes into bars; `signals` runs one setup's state machine over closed bars and returns its trades as
(decision row, side, stop level, target level, invalidation flag); `exit_row` finds the index exit's sale minute.
Every decision reads only minutes at or before its bar's close. Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import numpy as np

N = 375
FIRST_DECISION = 30          # 09:45
LAST_DECISION = 314          # 14:30
B_FRAC = 0.0001              # "a few points": 0.01% of the index
TOUCH = 0.1                  # the touch area, in S
DIST = 0.5                   # "distance outside", in S
SETUPS = ("S1_continuation", "S2_fade", "S3_return", "S4_vwap_bounce")


def bands(idx: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """V(r), S(r): the running mean and standard deviation of the typical price (H + L + C) / 3 over minutes 0..r,
    each minute weighted equally (the index has no volume). Missing minutes are skipped; NaN before the first minute."""
    tp = (idx[1] + idx[2] + idx[3]) / 3.0
    ok = np.isfinite(tp)
    x = np.where(ok, tp, 0.0)
    n = np.cumsum(ok)
    s1, s2 = np.cumsum(x), np.cumsum(x * x)
    with np.errstate(invalid="ignore", divide="ignore"):
        v = s1 / n
        var = np.maximum(s2 / n - v * v, 0.0)
    v[n == 0] = np.nan
    return v, np.sqrt(var)


def bars(idx: np.ndarray, tf: int) -> list[tuple]:
    """(first row, close row, open, high, low, close) per bar of `tf` minutes from 09:15; the close row is the bar's last
    minute with a price. Bars with no price are skipped."""
    out = []
    for b in range(0, N, tf):
        seg = slice(b, min(b + tf, N))
        c = idx[3, seg]
        good = np.where(np.isfinite(c))[0]
        if not len(good):
            continue
        r0, r1 = b + good[0], b + good[-1]
        out.append((r0, r1, float(idx[0, r0]), float(np.nanmax(idx[1, seg])), float(np.nanmin(idx[2, seg])), float(idx[3, r1])))
    return out


def signals(idx: np.ndarray, tf: int, k: float, setup: str) -> list[tuple]:
    """One setup's trades on one session: (decision row, side +1/-1, stop, target or nan, invalidate_outside).
    Long and short sides run as separate state machines; a side re-arms only after its last trade's index exit."""
    v, s = bands(idx)
    bl = bars(idx, tf)
    out = []
    for side in (1, -1):
        st = dict(acc=False, run=0, ext=0.0, disc=False, broke=False, accin=False, bt=None, bt_until=-1, test=None,
                  inside_run=0, free_from=0)
        for j, (r0, r1, o, h, lo, c) in enumerate(bl):
            V, S = v[r1], s[r1]
            if not (np.isfinite(V) and np.isfinite(S)) or S <= 0:
                continue
            U, L = V + k * S, V - k * S
            b = B_FRAC * c
            # mirror everything for the short side: work in "side units" where up is the trade's way
            cc, hh, ll, oo = (c, h, lo, o) if side > 0 else (-c, -lo, -h, -o)
            Vs = V if side > 0 else -V
            Up = U if side > 0 else -L            # the band on the trade's side (U for longs)
            Dn = L if side > 0 else -U            # the band against the trade's side
            above, below = cc > Up, cc < Dn
            inside = not above and not below
            can = FIRST_DECISION <= r1 <= LAST_DECISION and r1 >= st["free_from"]

            def emit(stop_su, tgt_su, inval):
                if np.isfinite(tgt_su) and cc >= tgt_su:      # Amendment A: already at / past the target: no trade
                    return
                stop = stop_su if side > 0 else -stop_su
                tgt = tgt_su if side > 0 else (-tgt_su if np.isfinite(tgt_su) else np.nan)
                out.append((int(r1), side, float(stop), float(tgt), inval))
                xr = exit_row(idx, int(r1), side, float(stop), float(tgt), tf, k if inval else None)
                st["free_from"] = (xr if xr >= 0 else N) + 1

            if setup == "S1_continuation":
                prev_above = j > 0 and st.get("pa", False)
                if (above and prev_above) or (cc > Up + DIST * S):
                    if not st["acc"]:
                        st["acc_j"] = j                        # the backtest must come on a LATER bar
                    st["acc"] = True
                if cc < Vs:                                    # back through VWAP: acceptance outside is gone
                    st["acc"], st["bt"] = False, None
                st["pa"] = above
                if st["bt"] is not None and j <= st["bt_until"] and cc > st["bt"][1] and can:
                    emit(st["bt"][0] - b, np.nan, False)
                    st["bt"] = None
                elif st["bt"] is not None and j > st["bt_until"]:
                    st["bt"] = None
                if st["acc"] and st["bt"] is None and j > st.get("acc_j", j) and ll <= Up + TOUCH * S and cc > Vs:
                    st["bt"], st["bt_until"] = (ll, hh), j + 3
            elif setup == "S2_fade":
                if st["inside_run"] >= 6 and can and ll <= Dn + TOUCH * S and cc > Dn and cc > oo:
                    emit(ll - b, Vs, True)
                st["inside_run"] = st["inside_run"] + 1 if inside else 0
            elif setup in ("S3_return", "S4_vwap_bounce"):
                # discovery against the trade's side (below Dn for longs), then a break back into value
                if below:
                    st["run"] += 1
                    st["ext"] = min(st["ext"], ll) if st["run"] > 1 else ll
                    if st["run"] >= 3 and st["ext"] <= Dn - DIST * S:
                        st["disc"] = True
                    st["broke"], st["accin"], st["bt"], st["test"] = False, False, None, None
                    continue
                st["run"] = 0
                if above:                                      # left value the other way: the episode ends
                    st.update(disc=False, broke=False, accin=False, bt=None, test=None)
                    continue
                if st["disc"] and not st["broke"]:
                    st["broke"] = True                          # the first close back inside
                    continue
                if st["broke"] and not st["accin"]:
                    st["accin"] = True                          # the next close also inside: acceptance
                    st["disc"] = False
                    continue
                if not st["accin"]:
                    continue
                if setup == "S3_return":
                    if st["bt"] is not None and j <= st["bt_until"] and cc > st["bt"][1] and can:
                        emit(st["bt"][0] - b, Vs, False)
                        st.update(accin=False, broke=False, bt=None)
                    elif st["bt"] is not None and j > st["bt_until"]:
                        st["bt"] = None
                    if st["accin"] and st["bt"] is None and ll <= Dn + TOUCH * S:
                        st["bt"], st["bt_until"] = (ll, hh), j + 6
                else:
                    # S4 (written for the trade's side): price came into value from the far band, tests V from the
                    # trade's side ... in side units: test V from ABOVE (low touches V, close above V), then strength
                    # up away from V; target the trade-side band Up. For a short this is PREREG's "test V from below,
                    # close below the test low, target L".
                    if st["test"] is not None and j <= st["test"][2] and cc > st["test"][1] and can:
                        emit(st["test"][0] - b, Up, False)
                        st.update(accin=False, broke=False, test=None)
                    elif st["test"] is not None and j > st["test"][2]:
                        st["test"] = None
                    if st["accin"] and st["test"] is None and ll <= Vs + TOUCH * S and cc > Vs:
                        st["test"] = (ll, hh, j + 3)
            else:
                raise ValueError(setup)
    out.sort()
    return out


def exit_row(idx: np.ndarray, t: int, side: int, stop: float, tgt: float, tf: int, k_inval=None) -> int:
    """The minute the index exit SELLS (the minute after the one that decided it), or -1 (no index exit: square-off).
    Stop: a minute's low (long) / high (short) through the stop. Target: through the target. Invalidation (setup 2): a
    bar closing beyond the trade-side-against band (below L for a long)."""
    v, s = bands(idx) if k_inval is not None else (None, None)
    for r in range(t + 1, N - 1):
        lo, hi = idx[2, r], idx[1, r]
        if not (np.isfinite(lo) and np.isfinite(hi)):
            continue
        if (side > 0 and lo <= stop) or (side < 0 and hi >= stop):
            return r + 1
        if np.isfinite(tgt) and ((side > 0 and hi >= tgt) or (side < 0 and lo <= tgt)):
            return r + 1
        if k_inval is not None and (r + 1) % tf == 0 and np.isfinite(idx[3, r]):
            band = v[r] - k_inval * s[r] if side > 0 else v[r] + k_inval * s[r]
            if (side > 0 and idx[3, r] < band) or (side < 0 and idx[3, r] > band):
                return r + 1
    return -1
