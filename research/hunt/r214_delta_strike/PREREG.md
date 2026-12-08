# R214: strike by delta among the most liquid options (pre-registration)

Written 2 Dec 2026, before any R214 number was computed. Research only: nothing in the app changes.

Boss, 2 Dec 2026: "for the 3 strategies, from the options chain, from top 3 options, we should buy only the options whose
delta is more, then what will be the results, and provide me with visual presentation".

## Signal source

Unchanged: every entry is each arm's own signal on the index (R51's 5-minute Donchian-20 break, R72's breadth Donchian
break, Liquidity 15+5's sweep / reclaim). Only the strike of the option bought changes, at the same entry minute and side
(a call for a long, a put for a short). The option chain (OI, volume, IV, delta) is context around the index signal, as
CLAUDE.md allows.

## The three strategies (Boss's final versions, as R212 final)

| Arm | Trades (source) | Rule kept fixed | Exit (E's engine) | Lots |
|---|---|---|---|---|
| R51 V3 | R202's R51 trades (3,014), R209 E rows | breadth15 >= 4 (missing taken), not re-walked | R207 step lock 1000/500 gross per lot, -30% stop, 45 min | 1 |
| R72 combo | R202's R72 trades (2,315), R211 C base rows | R211 W's per-block f_ret5 gate and r15 sizing (T1 - T3) | lock 1500/1000, no stop in the prices, 90 min | 2 / 1 as sized |
| Liquidity K75 | R213 C's 1,303 candidates | R213 C's per-block fk_semi30 gate and LR r15 skip, RE-WALKED per rule | lock 750/250, no stop, 30 min, index exits off | 1 |

The gate, sizing and skip are signal-level (index and ATM data) and stay as they are; only the contract changes. For
Liquidity K75 the re-walk is re-run under each rule with that rule's own 1x exit minutes (a different strike can exit at
another minute and so free its book at another time), as R213 C did. R72's 2-lot trades are priced by the engine at
2 lots (qty x 2, charges on it, brokerage per order, the 2-lot slippage bucket; rupee levels per lot x 2).

Context ("today"): the three arms as the app runs them today - R202's trades (R51 3,014, R72 2,315, Liquidity 1,296),
1 lot, not re-walked - priced with each family's parity shape APPX (the app's exit as R207's engine expresses it; for
Liquidity with the app's index exits). APPX is not R186's own engine: its S0 total is reported beside R202's own net.

Rupee locks stay per lot (Rs per lot gross over the fill). A deeper strike costs more premium per lot, so the same rupee
lock is a smaller percentage of it; that is part of what is measured, not corrected.

## Strike rules (same entry minute, same side, same expiry series as today: the lake's WEEK file)

Notation: step = the index's strike gap; 1-ITM is each trade's own strike; ATM = 1-ITM moved one step out of the money;
position j = ATM + j x step on the trade's side (calls: j < 0 in the money; puts: j > 0 in the money).

Inputs are causal: everything is read at the last minute before the fill minute `er` (the engine fills at er's open):
- OI: the lake's (raw, uncleaned) OI print of that strike at the last minute in [er-3, er-1] (no carry from earlier);
- close: the day store's close (what the engine prices) at the last minute in [er-3, er-1]; the index close at that
  same minute is the forward;
- volume: the sum of the day store's volume over er-5 .. er-1.
IV: Black-76, r = 0, forward = the index close, time = calendar time from that minute's close to 15:30 on the expiry day
/ 365, by bisection on [1e-4, 5] (the phone's method, R213 Y / LiqK75.kt). Delta: N(d1) for a call, N(d1) - 1 for a put;
rules compare |delta|. A close at or under intrinsic (no time value) has no IV: its |delta| is taken as 1 (the
volatility -> 0 limit of an in-the-money option) and counted. Expiry day: the next session flagged expiry in the day
store (R51's straddle rule); after the store's last flag, +7 days for a weekly series and the month's last Tuesday for a
monthly one. The solved IV is compared with the data vendor's IV as a check (reported, not used).

- S0 (today): 1-ITM.
- S1: the strikes j in [-5, 5] with an OI print; rank by OI desc, ties by 5-minute volume desc; keep the top 3; buy the
  one with the highest |delta|.
- S1v: as S1 but ranked by 5-minute volume desc, ties by OI desc.
- S1w3 / S1w7 (neighbours of S1): S1 on j in [-3, 3] / [-7, 7].
- S2: the highest |delta| among ATM, 1-ITM and 2-ITM. By definition this is 2-ITM (delta grows into the money) unless the
  three own IVs reverse the order; how often it differs is reported.
- S3_60 / S3_70 (reference): the strike in j in [-5, 5] whose |delta| is nearest 0.60 / 0.70.

Fallback to 1-ITM, counted by reason: fewer than 3 strikes of the window with an OI print ("oi"); an IV missing for any
of the strikes the rule compares (no close in [er-3, er-1], no forward or no expiry; "iv"); for S3 no strike with a
delta; the chosen contract does not fill at er .. er+2 ("nofill"). Coverage (rows with full inputs) is reported per
index and block, and SENSEX's BFO OI coverage separately.

## Pricing

E's engines as each strategy uses them (R209 E / R211 E through R209 C / R211 C's SLIP2 setup; R213 E's COST table):
primary 2x = R186's SLIP2 (1.001 / 0.999 / 0.998, two half-spread ticks, levels at SLIP2); 1x = SLIP1 with one tick;
dated Zerodha charges on the k-lot quantity; brokerage once per order. Every strike of every row is priced once per cost
and lot count, and a rule is a choice of one priced strike per row. Parity, asserted before any comparison: S0 reproduces
R209 V3's nets, R211 W's combo nets at 1 and 2 lots, and R212 final's Liquidity K75 trades (591, Rs 1,96,136).

## Spans

pre-T1 20 Nov 2024 - 31 Mar 2025 (R51 V3 and the context arms only: R72's and Liquidity's gates / sizing / skip have no
out-of-fold model there); T1 1 Apr - 31 Dec 2025; T2 1 Jan - 30 Jun 2026; T3 1 Jul - 13 Nov 2026.

## Goal (pre-registered)

A strike rule COUNTS for a strategy only if, at 2x, in EVERY block T1, T2 and T3, its net beats S0's and its win rate is
not below S0's, AND its Benjamini-Hochberg q (below) is under 0.05.

Per strategy and rule, per block and T1 - T3: trades, win %, net, max drawdown, payoff, worst month, premium per trade
(real fill x quantity x lots), |delta| at entry, and the paired one-sided day sign-flip p against S0 (T1 - T3 days with
any S0 or rule trade; a day without a trade counts 0; 10,000 flips). BH across every variant tried: 7 rules x 3 strategies
+ 7 rules x 3 context arms = 42 p-values in one pass.

## The eight tests (research/validation/robust.py)

1. costs: 1x and 2x for every row.
2. walk_forward: the goal is per block T1 / T2 / T3; the rules have no fitted parameter, so each block is out-of-sample
   for the rule itself (the arms' own gates keep their per-block fits).
3. monte_carlo: robust.mc_days on the rule's T1 - T3 day P&L, Rs 50,000 and Rs 1,00,000 starts, the chance of touching
   half the start.
4. permutation: the paired sign flip against S0, plus 200 random-strike twins (each row buys a uniformly random strike of
   S1's own top 3; fallback rows keep 1-ITM; Liquidity re-walked per twin); twin p = robust.twin_p on the T1 - T3 net.
5. overfitting: BH over the 42 rows; neighbours S1 vs S1v vs S1w3 vs S1w7 (S1 counts only if its neighbours also beat S0
   on T1 - T3).
6. lookahead: robust.scramble_guard on the chooser: every minute from er on (OI, close, volume, index) replaced by noise
   must not change the chosen strike (200 real rows per strategy), plus pytest tests.
7. survivorship: n/a (index options).
8. paper_forward: n/a unless a rule passes; nothing goes to the app from this study.

Monte Carlo and premiums: the share of trades whose premium alone exceeds Rs 50,000 / Rs 1,00,000 is reported per rule.

## Two phones

R212 final's account (r212account.simulate): phone A Rs 1,00,000, phone B Rs 50,000, lots setting 2, the app's cash rule
(the lots wanted if the free cash pays, else fewer, else skip), compounding, whole lots, 1 Apr 2025 - 13 Nov 2026, the
three arms from one cash pool. S0 must reproduce R212 final's A Rs 18,77,760 / B Rs 17,07,262 (lots setting 2 equals 3
here: no arm wants more than 2). Then each strategy's BEST rule (the rule meeting the goal with the highest T1 - T3 net; if
none meets it, the rule with the highest T1 - T3 net at 2x, labelled "did not meet the goal") replaces S0 for that arm,
one arm at a time and all three together.

## Unseen years (read once)

After the main results are written, results/UNSEEN_READ is created, then every rule is priced on 2021 - 2024 through
R211 U's day stores (2 Aug 2021 - 19 Nov 2024) and the raw lake's OI, where OI exists, once:
- R51: R210's walked R51 trades (6,954) with its breadth15 >= 4 keep, the V3 exit, 1 lot;
- R72: R211 U's app trades (2,934), the combo's exit at 1 lot (no gate or sizing: they cannot be priced there);
- Liquidity: R213 U's app trades (1,228), K75's exit at 1 lot, not re-walked (no gate or skip).
The step on those years is read from the lake's own strikes at the entry minute. The frozen "best rule" per strategy is
named before the read; all rules are reported. OI coverage per index and year is reported (SENSEX 2023 has none: every
SENSEX 2023 row falls back).

## Visual

research/hunt/r214_delta_strike/visual/r214.html, white background, as R211's: switchable calendars per strategy x rule
with each day's P&L inside its box, per-block tables, premium and delta at entry by rule, the two-phone balances, and an
honest verdict. Every total in the page is checked against results.json within Rs 1.
