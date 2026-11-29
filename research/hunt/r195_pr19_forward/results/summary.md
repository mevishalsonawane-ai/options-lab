# R195: PR 19 checked on 20 Nov 2024 - 13 Nov 2026

Written 29 Nov 2026 for Boss. Research only: nothing in the app changes, and PR 19 itself was not touched.

## Data and method

- **Data:** Drive lake copied 29 Nov 2026. The index 1-minute bars and the real option minutes run from 21 Nov 2024 to
  **13 Nov 2026**, the lake's last day: 492 option days per index. The 14 - 28 Nov days could not be fetched. The Dhan
  token here had expired, and nothing newer is on Drive.
- **Engine:** R186's engine, on the app's exit rule today:
  - R72: the R151 picker, breakeven at +10% and the Rs 500 step lock.
  - Liquidity 15+5: breakeven at +10% or +Rs 1,000.

  Every row has 1 lot, dated Zerodha charges and R17 fills.
- **Parity:** on 20 Oct 2025 - 19 Oct 2026, R72 gives 1,096 trades / Rs 2,14,487 (R186 published 1,097 / Rs 2.13 lakh).
  Liquidity gives 688 / Rs 98,239 (R186 published 688 / Rs 98,239).
- **Signal source:** the index for every rule. Only options are bought.
- **Caveat:** PR 19's own research used Jul 2024 - Oct 2026 and is not in the repo. Everything up to 31 Oct 2026 is
  therefore inside the data its filters were picked on. Only 1 - 13 Nov 2026 (9 sessions) comes after it. This is a check
  of its claims, not proof.

## R72 Breadth Donchian (all five indices vote; 1 lot)

| version | trades | win | net | worst day | max DD | worst month | Jan-Oct 2026 | 1-13 Nov 2026 |
|---|---|---|---|---|---|---|---|---|
| App today | 2,315 | 64.2% | Rs 3,56,892 | -Rs 30,007 | Rs 1,00,582 | -Rs 26,420 | Rs 2,15,794 | -Rs 6,294 |
| No BANKNIFTY trades | 1,809 | 64.0% | Rs 2,76,987 | -Rs 23,110 | Rs 78,319 | -Rs 16,820 | Rs 1,78,012 | -Rs 2,997 |
| Wick < 0.35 | 2,070 | 65.3% | **Rs 4,16,579** | -Rs 30,354 | Rs 68,478 | -Rs 18,097 | Rs 2,19,491 | Rs 805 |
| Break >= 0.5 ATR | 1,911 | 65.0% | Rs 3,50,812 | -Rs 24,289 | Rs 80,572 | -Rs 38,110 | Rs 1,57,856 | Rs 3,424 |
| PR 19 (all three) | 1,345 | 65.4% | Rs 2,79,903 | -Rs 15,517 | Rs 42,962 | -Rs 28,119 | Rs 1,37,083 | Rs 2,293 |
| PR 19 + 1 trade a day, entries to 13:30 | 315 | 65.4% | Rs 94,130 | -Rs 5,106 | Rs 17,600 | -Rs 9,341 | Rs 48,477 | Rs 7,412 |

Per index, app today: BANKNIFTY 506 trades Rs 79,905; FINNIFTY 471 Rs 1,17,846; MIDCPNIFTY 466 Rs 70,121; NIFTY 444
Rs 56,381; SENSEX 428 Rs 32,638.

## Liquidity 15+5 (BANKNIFTY / FINNIFTY / MIDCPNIFTY books; 1 lot)

| version | trades | win | net | worst day | max DD | worst month | Jan-Oct 2026 | 1-13 Nov 2026 |
|---|---|---|---|---|---|---|---|---|
| App today | 1,296 | 48.9% | Rs 2,28,558 | -Rs 9,918 | Rs 60,281 | -Rs 32,670 | Rs 93,968 | Rs 2,562 |
| No BANKNIFTY | 807 | 48.8% | Rs 1,33,212 | -Rs 8,849 | Rs 39,054 | -Rs 21,980 | Rs 71,721 | -Rs 1,974 |
| Wick < 0.35 | 1,083 | 50.1% | **Rs 2,76,392** | -Rs 7,630 | Rs 46,058 | -Rs 27,893 | Rs 1,19,332 | Rs 6,017 |
| PR 19 UP-3 without the straddle | 676 | 49.7% | Rs 1,71,584 | -Rs 6,869 | Rs 29,840 | -Rs 17,776 | Rs 98,156 | Rs 2,160 |

PR 19's new NIFTY / SENSEX Liquidity books and its straddle gate are not in the research engine, so they were not
tested.

## NIFTY 0DTE D6 (104 NIFTY expiry days)

PR 19 does not define D6's inputs or any exit except 15:05. Both rows use one reading of them, written down before the
run (r195d6.py).

| version | trades | win | net | worst day | max DD | Nov 2024-Dec 2025 | Jan-Oct 2026 | 1-13 Nov 2026 |
|---|---|---|---|---|---|---|---|---|
| D6, exit 15:05 | 39 | 30.8% | Rs 3,303 | -Rs 5,519 | Rs 31,018 | Rs 20,492 | -Rs 13,783 | -Rs 3,407 |
| D6 + -15% stop | 53 | 5.7% | Rs 8,175 | -Rs 1,376 | Rs 15,069 | Rs 17,066 | -Rs 7,503 | -Rs 1,388 |

PR 19 claims 50 trades, 48% win, +Rs 7,677, with 2026 at +Rs 6,072 and 67% win. That is not reproduced here.

## Reading

- **Dropping BANKNIFTY costs money under the app's exits:** about Rs 80k on R72 and Rs 95k on Liquidity. It lowers the
  drawdown only because there are fewer trades.
- **The opposing-wick filter is the one piece that helped.** It was better on R72 and Liquidity, in both periods. It was
  also chosen on these same years, so it would need shadow first.
- **The three filters together cut R72's drawdown,** but they also cut its profit by Rs 77k. Both versions break the
  account stop rule (worst month below -Rs 13k).
- **D6 is weak** on this reading.
- **1 - 13 Nov 2026 is too short to judge** (R72: 42-68 trades; Liquidity: 6-13).

## Amendment A: the switch PR 19 now ships (commit 00f3cc2d)

Boss asked for a rerun after the code changes. The filter is now a switch, off by default. Switched on, it holds back only live
entries: R72's live copy (the paper trade still enters and keeps its place in the day's limits; nothing re-fills it) and
Liquidity's live entry (refused; its bar is spent). Same data, engine, exits and 1 lot. Off is exactly today's app.

| Arm | Switch | Trades | Win | Net | Worst day | Max DD | Worst month | Nov 24-Dec 25 | Jan-Oct 26 | 1-13 Nov 26 |
|---|---|---|---|---|---|---|---|---|---|---|
| R72 | Off (default) | 2,315 | 64.2% | Rs 3,56,892 | -Rs 30,007 | Rs 1,00,582 | -Rs 26,420 | Rs 1,47,392 | Rs 2,15,794 | -Rs 6,294 |
| R72 | On | 1,975 | 65.3% | Rs 3,96,282 | -Rs 30,354 | Rs 68,478 | -Rs 16,961 | Rs 1,82,273 | Rs 2,15,116 | -Rs 1,106 |
| Liquidity | Off (default) | 1,296 | 48.9% | Rs 2,28,558 | -Rs 9,918 | Rs 60,281 | -Rs 32,670 | Rs 1,32,029 | Rs 93,968 | Rs 2,562 |
| Liquidity | On | 1,083 | 50.1% | Rs 2,76,392 | -Rs 7,630 | Rs 46,058 | -Rs 27,893 | Rs 1,51,043 | Rs 1,19,332 | Rs 6,017 |

R72's 340 held-back live copies: 57.9% wins, -Rs 39,389 in all; -Rs 34,881 (148) in Nov 2024 - Dec 2025, **+Rs 678 (180) in
Jan - Oct 2026**, -Rs 5,187 (12) in 1 - 13 Nov 2026. By index: FINNIFTY -Rs 26,664, NIFTY -Rs 6,350, SENSEX -Rs 4,522,
BANKNIFTY -Rs 3,244, MIDCPNIFTY +Rs 1,390.

Reading: on R72 the switch lowers the drawdown (Rs 1.01 lakh -> Rs 68k) and the worst month, but its extra profit comes from
2024-25; in 2026 it is flat. On Liquidity it is better in every period. Both are in sample (chosen on these years), so it
stays a shadow switch: Boss decides when to turn it on.
