# R151 picker on the phone: audit of 2 Dec 2026 ("no order after 11")

Boss (2 Dec 2026): "from many days, i dont see any order after 11". The 2 Dec diagnostics showed every R51 and R72 break of the
day skipped by R151's picker (22 scored, 0.386 - 0.465). This note checks whether the phone scores breaks as the research did.
Signal source: unchanged (the index's own 5-minute Donchian breaks; the picker reads index, VIX and breadth features only).

## Method

- Data: Upstox's public v3 candles (the phone's own source): 1-minute bars of NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, SENSEX and
  India VIX, 20 Jan - 2 Dec 2026, and their daily candles from Jun 2024. Not committed (no raw data in git).
- The phone's inputs rebuilt exactly as `PassedArmsHost.prefetchPickerNow` / `pickInput` build them (40 calendar days of minutes,
  the last 25 sessions; 460 days of daily candles, the last 300; today's minutes; VIX's last close), the breaks from the engine's
  own `BreadthDonchianArm.signals` / `DonchianArm.signals` (R51 with and without its Supertrend filter), and scored with the
  engine's `R72Picker.features` and the frozen models. A throw-away JVM harness; nothing in the app changed for it.
- "Decided" breaks: each index and side, oldest first, at most 2 a day, the side held 30 minutes after a decision (a skipped
  break holds its side as the trade would have: CLAUDE.md's fourth exception) - an approximation of the arms' walk.

## Results

1. **The phone matches the research exactly.** On the three fixture days of `export_picker.py` (7 Apr, 24 Jun, 1 Sep 2026) the
   harness found all 71 of the research's R72 breaks; the 28 features and the scores built from Upstox equal the lake's
   (mean |score difference| < 1e-4; 17 of 71 taken either way).
2. **The phone's 2 Dec scores are reproduced** to the third decimal (R72 13:20 calls: NIFTY 0.391, FINNIFTY 0.386, MIDCPNIFTY
   0.465, SENSEX 0.396; MIDCPNIFTY 10:50 put 0.469; R51 FINNIFTY 14:40 0.386). No feature is missing more often lately (only
   R51's `f_count`, empty by design, and 0.6% of November rows' open-based features).
3. **Take rate of decided breaks** (threshold R72 0.4656, R51 0.4469; R51 with its Supertrend filter):

   | | Apr - Oct 2026 (research period) | Nov 2026 | 1 - 2 Dec |
   |---|---|---|---|
   | R72, all day | 1,489 decided, 51.1% taken | 237, 62.4% | 22, 36.4% |
   | R72, from 11:00 | 938, 40.3% (378) | 126, 45.2% (57) | 8, 12.5% (1) |
   | R51, all day | 2,060, 40.6% | 284, 46.8% | 34, 35.3% |
   | R51, from 11:00 | 1,125, 21.8% (245) | 134, 18.7% (25) | 17, 5.9% (1) |

   The research's own picks were 54% of R72's trades (652 / 1,202) and 41.5% of R51's (693 / 1,670): the same rates.
4. **The model prefers morning breaks by design.** R51's take rate by hour in Apr - Oct: 09h 71%, 10h 41%, 11h 40%, 12h 27%, 13h 14%,
   14h 4%, 15h 0%. R72's: 09h 75%, 10h 41%, 11h 54%, 12h 49%, 13h 36%, 14h 25%. Over 16 Nov - 2 Dec, after 11:00, R51 took 9 of 85
   decided breaks and R72 27 of 79, 19 of them on two days (19 and 25 Nov); most days took none.

## Conclusion

No bug: the picker is working as designed and as researched. Few entries after 11:00 is mostly its design (the time of day,
the day's earlier breaks and the trend features weigh late breaks down), and 1 - 2 Dec were low days. The cuts were not
changed (Boss's decision, CLAUDE.md's fourth exception). One related fix went in: Upstox refuses a minute-candle window longer than
one calendar month, and the app asked for 30-day windows, so every history read crossing February failed (the picker's 40-day
history all of early March: its breaks then went unscored and were taken). `Upstox.monthChunks` now caps each window at a month.
