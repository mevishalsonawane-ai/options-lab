"""Parity of Y's recomputed fk_semi30 / fk_park30 (research semi / Parkinson over the vendor's exact ATM IV) against R199's own values, and
where C's T3 scores differ from the refit on each candidate's own raw row."""
import sys
from pathlib import Path
import numpy as np
sys.argv = [sys.argv[0], "/home/user/options-lab"]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import r213y as Y  # noqa: E402
import r213lstudy as LS  # noqa: E402

raw = LS.load_raw()
ph = Y.phone_iv_inputs(raw)
ph.to_parquet(Path(__file__).resolve().parent / "phone_iv.parquet")
fk = raw.loc[ph.index, "fk_semi30"].to_numpy(float)
fp = raw.loc[ph.index, "fk_park30"].to_numpy(float)
mine = np.array([Y.vol_ratio(a, b) for a, b in zip(ph.semi, ph.ivv)])
minep = np.array([Y.vol_ratio(a, b) for a, b in zip(ph.park, ph.ivv)])
both = np.isfinite(fk) & np.isfinite(mine)
print("semi: both finite", both.sum(), "max abs", np.max(np.abs(fk[both] - mine[both])),
      "research only", int((np.isfinite(fk) & ~np.isfinite(mine)).sum()), "mine only", int((~np.isfinite(fk) & np.isfinite(mine)).sum()))
bp = np.isfinite(fp) & np.isfinite(minep)
print("park: both finite", bp.sum(), "max abs", np.max(np.abs(fp[bp] - minep[bp])),
      "research only", int((np.isfinite(fp) & ~np.isfinite(minep)).sum()), "mine only", int((~np.isfinite(fp) & np.isfinite(minep)).sum()))
ro = np.isfinite(fk) & ~np.isfinite(mine)
print(ph[ro].head(10))
print(raw.loc[ph.index[ro], ["und", "day", "t", "atm_iv"]].head(10))
app = np.array([Y.vol_ratio(a, b) for a, b in zip(ph.semi, ph.ivp_t)])
g_r = np.where(np.isfinite(fk), fk >= Y.GATE_T3, True)
g_a = np.where(np.isfinite(app), app >= Y.GATE_T3, True)
print("gate agreement on raw rows", (g_r == g_a).mean(), "fk missing research", np.isnan(fk).mean(), "phone", np.isnan(app).mean())
