# IraAlgo: rules for every Claude session

IraAlgo is an Android options trading app (Kotlin: `android/app`, `android/ira-core`, `android/engine`). Research is in
`research/`. The owner is "Boss" (they/them). The assistant inside the app is "Jarvis". Plain-English comments with dated
notes; match the surrounding code.

## Before every push (Boss, 13 Oct: "test each and everything, and do code review before pushing")

1. **Test everything you touched.**
   - Every new or changed function gets unit tests, including edge cases (empty data, gaps, holidays, expiry day, market
     closed, stale prices, errors).
   - UI changes get a Compose/Robolectric test.
   - Research code gets pytest tests plus the look-ahead guard.
2. **Run the checks locally:**
   - `cd android && ./gradlew -q --no-daemon :engine:test :ira-core:cleanTest :ira-core:test :engine:jacocoTestCoverageVerification`
   - Research: `python -m pytest research/brain/tests -q && python -m research.brain.features catalog --check`, plus the tests
     for any research folder you changed.
   - `:app` compiles only in CI. Never skip, disable or quarantine a test to get green.
3. **Code review before pushing.**
   - Review your own full diff (`git diff origin/<base>...HEAD`) adversarially, line by line. This applies to every
     change.
   - Changes to app code (`android/**`) or workflows (`.github/**`) also need the `code-review` skill or a separate
     reviewer agent. Fix every confirmed finding, then re-test.
   - Research-only and docs-only changes need tests plus the self-review only (Boss, 13 Oct).
   - Check: correctness, threading (no main-thread I/O), the order and tick path, the safety rules below, leaks of secrets
     or personal data, and that the change does only what was asked.
4. **After pushing**, watch CI on your commit (`gh api repos/mevishalsonawane-ai/options-lab/commits/<sha>/check-runs`)
   and fix every failure until everything is green, including the app tests and Build APK.

## Safety rules (never broken, whoever asks)

- Real orders only with Boss's PIN and "AI trades go live" on. Jarvis's own trades stay on paper.
- LIVE: automatic changes may only LOWER risk (skip, smaller size, earlier exit). Anything new that could skip or resize
  live trades starts in shadow (logged only), behind a switch that is off by default.
  - Boss's exception (4 Nov: "if I select 3 lots, buy 3 if the money is there, else try 2, else 1 ... make it default, dont
    have 1 more option"): an arm's live index option buy of more than one lot is cut to the lots the free cash fits, always on,
    no switch. It never buys more than Boss's lots setting and still passes every live gate.
    - The cheaper strike (Boss, 20 Nov: "if its says insufficient balance for any trade, then try cheaper options increment it 1 by 1";
      live now with the switch on, at most 3 strikes further out, lots first then strikes, 100-point steps; R51, R72 and Liquidity
      15+5): an R51 Donchian 20, R72 Breadth Donchian or Liquidity 15+5 (every book, told apart by source, never by name) live option
      buy that, after the lots cut, the free cash the entry already read cannot pay for even one lot, or that Zerodha definitely
      refused for funds or margin (its own refusal or REJECTED in its book; never a lost or unknown reply, nor Kite's unsure
      DataException / GeneralException; after a refusal the free cash is read fresh, unknown means no step), steps 100 points further
      out at a time (an index whose strike gap is wider uses its gap): NIFTY 25000 PE -> 24900 -> 24800 -> 24700, 25000 CE -> 25100
      -> 25200 -> 25300, the listed strike at or beyond each mark (same expiry, side and exchange, SENSEX on BFO), at most 3 steps, a
      strike not listed or with no live quote skipped and counted, and buys 1 lot (never more than Boss's lots setting) of the first
      that fits. Each try runs the arm's whole live entry path again (PIN, Live, "AI trades go live", the arm's Trade live, the guard,
      the exposure cap, Liquidity's order flow, the order door and fingerprint, Kite.refusals, kill switch, day lock, Stop for today, the
      square-off time), only within 60 s of the entry's request (R51 / R72: the paper fill; Liquidity: its entry or Boss's approval),
      once per signal. None fits: the entry goes on as before (logged). Liquidity in approve mode (Boss, 20 Nov): the approved strike
      may be swapped for one up to 300 points cheaper without asking again; the approval notice says so and the alert after the fill
      names the strike bought. R51 / R72's paper trade keeps its own strike; only the live copy holds the cheaper option (its book row
      keeps the paper contract and the strike it stepped from). Liquidity has no paper twin while live: its live trade is on the
      cheaper contract, labelled with the strike its signal chose. Each stepped buy is said to Boss and logged, each give-up logged.
      Its Bot settings switch ("Cheaper strike when funds are short (Boss's exception, 20 Nov)") is on by default: off is one tap (it
      lowers risk), on takes the PIN; a backup carries only its "off", never an "on"; an erase keeps an "off" until the app restarts
      (then the erased phone takes the default, on); every flip is in the Autopilot change timeline with an Undo (an Undo that turns it
      on takes the PIN). It is the one exception to "anything new that could add live trades starts in shadow", by Boss's choice on
      20 Nov.
  - The funds check (Boss, 15 Nov: "Yes" to building it in shadow): an arm's live option buy, index or stock options (the arms' live copies,
    ORB and Liquidity 15+5), that the free cash cannot pay for even one lot. It reads only the free cash the entry already read; unknown, it
    says nothing. In shadow by default (logged and counted, the order goes as before); its Bot settings switch (off by default)
    makes it skip the entry. On needs no PIN (it lowers risk); off takes the PIN.
  - The fresh-bar check (20 Nov audit): Liquidity 15+5's live entry (automatic or approval) on a late or stale bar - seen past its fill window
    (its close + 2 min), its own last minute missing, or the index's newest minute behind. In shadow by default (logged "would have skipped
    (stale bar)" and counted, the entry goes as before); paper is never skipped, only logged. Its Bot settings switch (off by default) skips
    such a live entry: the signal waits (in memory) and is decided again if fresh candles land within its fill window, never bought late
    (after a restart the bar stays spent). On needs no PIN (it lowers risk); off takes the PIN.
  - The opposing-wick filter (29 Nov, R195 / PR 19): an R72 Breadth Donchian or Liquidity 15+5 break whose candle's wick against it is
    35% or more of its range. R195 saw it help both arms on Nov 2024 - Nov 2026, but on the years it was chosen on (not gate-passed). In
    shadow by default (logged "would have skipped (opposing wick)" and counted, every entry goes as before); paper is never skipped, only
    logged. Its Bot settings switch (off by default) skips such a LIVE entry: Liquidity's live entry, and R72's live copy (its paper
    trade stays). On needs no PIN (it lowers risk); off takes the PIN.
  - The list wait (20 Nov audit, a sibling switch on the same card): a Liquidity signal decided while today's instrument list is not
    loaded. Off by default, as before: lost as "no_contract", logged "would have waited for the list and entered" and counted. On, the
    signal waits (in memory) and is decided again within its fill window once the list lands, never bought late. On adds live entries,
    so it takes the PIN; off needs none.
- EVERY ARM CAN GO LIVE (Boss, 30 Oct: "make all arms as live, will stop it if i want, dont keep any in paper only or
  record only, make all live if i move to live market").
  - No arm is paper-only or record-only by design. Each arm's live trade goes only through the same gates: the app in
    Live with Boss's PIN, "AI trades go live" on, the arm's own Trade live switch, every guard and the kill switch.
  - Boss stops any arm with its own switch.
  - Liquidity 15+5 (Boss, 15 Nov: "Liquidity should be always working if i have swtich on it on dashboard, no extra pin based
    approval needed"): on the 15 Nov update every Liquidity book that was on was cleared once, by Boss's request, so the books his
    dashboard shows on trade live when the app is in Live (automatic or approve, as each is set). From then on only Boss's own
    switch on Home (in Paper or Live) or his PIN clears a book - no separate PIN when he switches it on there in Live, and a book he
    switched on there in Paper goes live when the app goes Live. Switched on any other way afterwards (Jarvis by voice, the day
    plan, the change timeline, an unpark, a restore), it stays on paper until he switches it on himself on Home; every switch-off
    clears it. Every other gate still applies: the app in Live
    (which takes Boss's PIN), "AI trades go live", the switch itself (and each index's parking), every guard, the kill switch, the
    day stop and the day lock, and - only while their switches are on (off by Boss's choice since 19 Nov, below) - its own live stop
    rule and its self-review's park to paper and pause (a park or pause already in place is lifted in Live only with the PIN; his
    switch lifts the pause only in Paper). Off stays one
    tap. Every other arm is unchanged (armed in Live with its own PIN).
  - AI picks, small target (R250) (Boss, 11 Dec 2026: "Add it to paper, and whenever i click live, it should go live"): a fifth passed arm
    (source `r250_ai_small`, told apart by source, never by name). It is an ARM, not Jarvis's own trades: it never uses Jarvis's trade path.
    - What it is: at each 5-minute index bar close, 09:20 - 14:45, 14 simple setups propose a call or a put on the five indices and a frozen
      tree model (R250's phone row: 172 inputs from the indices' bars, VIX, the calendar and NSE's participant-wise OI of the session before;
      no option-chain input) scores them; the arm buys the best it takes: the 1-ITM option of the nearest expiry, exactly 1 lot, ordered
      only within 60 seconds of the bar's close (later: let go, on paper and at the live order door; no live order is sent in the window's
      last 5 seconds; a fill that still arrives late is kept, with its stop); a pick with no price is let go and the next is looked at;
      stop -15%, target +10%, out after 30 minutes, the usual square-offs (the entry minute's candle never judges the stop or the target:
      only prices seen after the fill do, then the next minutes' candles); one open trade of this arm per index, at most 3 entries a day; the Donchian setups are counted, never bought; no
      entry on an index's own expiry day (the app's contract there was never researched: the pick is kept as a would-be trade that holds
      its index and counts in the 3).
    - It PASSED its pre-registered research bar on paper data (R250, research/ai_trader/PREREG_PHONE.md, results/phone_rows.json), so by the
      PAPER rule it runs as a paper arm: switched on once by this update on Boss's ask, logged in the change timeline, one tap undoes it. Its
      paper trades are kept in ITS OWN paper book (priced at the ask / bid with the sandbox's charges), never on the shared paper account,
      so they are not in the paper account's positions or P&L: they show in its row, dialog, notices and Jarvis, labelled so. Its
      record, said wherever it is shown: 2024-26 at 2x costs 732 trades, 64.2% won, +Rs 1,75,611, max drawdown Rs 25,471 - almost all of it
      in 2025-26 (2021-24 together about +Rs 12,800); a fill one minute late makes +Rs 74,598 with 2024 a losing year; with the participant
      file missing every day 2021 turns negative. No forward test has run yet: the paper arm is its forward test.
    - Live: only through every gate of every arm (PIN, Live, "AI trades go live", its own Trade live switch, the guard, the daily loss limit,
      the kill switch, the day lock, Stop for today, the exposure cap, the funds rules, the lost-sale and who-cancelled-a-stop rules). Its
      own Trade live switch starts OFF: on takes the PIN, off is one tap; no migration, restore, Jarvis, voice or Autopilot route may switch
      it on. Its -15% stop rests at Zerodha on the live fill; its target and 30-minute exit are the app's; its live copy is never detached
      (Boss's paper reset ends its own-book trade and sells the copy; an own-book trade has no hand close). Known gap, as R51 V3's: a copy
      rebuilt as "recovered:" follows no paper trade - it keeps its stop and the 15:15 square-off only.
    - It never changes another arm (the LIVE rule): with it on and its Trade live off, every other arm's paper and live entries and exits
      are what they would be with it off - its own book keeps its results out of the paper daily limit, the day lock, the paper account
      stops, the same-direction cap and the held-option check, and it decides after the other four, on its own turn. It yields instead: an
      option held on the paper account, a full same-direction cap, the kill switch, the day stop, the day lock or Boss's paper rules mean
      its pick is not taken (logged). With its Trade live ON (Boss's PIN), its live copy shares the free cash and the live caps with the
      other arms, as every live arm does. Of the automatic stops, the forward-test switch-off sees its results; the paper daily limit, the
      day lock, the paper account stop and the weekly stop do not count its results, and it yields to them as the other arms do (in Live,
      where a live copy is possible, Boss's paper risk rules only log, as for every arm). Jarvis's losing-arm cutoff judges no passed arm.
    - None of the rules that name R51, R72 or Liquidity apply to it (the five automatic stops' exemption, the cheaper strike, Boss's exit
      rule V4 / V5, the R151 picker, R51 V3, the R72 combo): it keeps every automatic stop, as every other arm.
    - Where the phone cannot match the research: its bars are Upstox's / Zerodha's, not the lake's; it buys some seconds after the bar's
      close, never at the next minute's exact open; the three event inputs are 0; an unknown participant file leaves six inputs blank (it
      still trades, and says so); fewer than 20 whole earlier sessions, a missing bar or VIX, or an unreadable model: no entry, said.
  - Jarvis's own trades still stay on paper (the rule above).
- R51, R72 AND LIQUIDITY RUN UNTIL BOSS STOPS THEM (Boss, 19 Nov: "remove the stop trades after the max loss for all r51,r72 and
  liquidity strategy, i want it to run until i stop them"; he chose all four, each a switch turned off by PIN; and "Yes, Jarvis cutoff
  should leave them alone too"). Five automatic stops no longer act on R51 Donchian 20, R72 Breadth Donchian and Liquidity 15+5 (every
  book, told apart by source, never by name): the forward-test switch-off (40 paper trades), Liquidity's live stop rule (−₹40k / −₹13k a
  month on its own live trades), its self-review's (and Autopilot's) park to paper and pause, the paper account stop, and Jarvis's
  losing-arm cutoff (neither asked nor done by itself).
  - Each is a Bot settings switch ("... applies to R51, R72 and Liquidity"), on in code; Boss's one-time choice switched all five off,
    logged in the Autopilot change timeline (only on a phone that ran them before 19 Nov; never by a restore). Off takes his PIN and
    never comes from Jarvis or voice; on is one tap (no PIN).
  - Nothing was switched back on by it: an arm a stop had already switched off, parked or paused, and a live or paper stop already
    reached, waits for Boss (his own switch, or his PIN as before).
  - Boss, 20 Nov ("Its off then why separate button" / "Yes, make it follow switch"): the arms' live-copies account stop (ArmLive: the
    same −₹40k from the best / −₹13k a month, over the arms' whole live record) follows the "Liquidity live stop rule" switch for R51
    and R72 (Liquidity's live trades never pass through it; their own live stop rule follows the switch as above): off, it no longer
    refuses their live entries, whenever it was reached; on, it refuses as before. Every other arm keeps it.
  - Every other arm keeps all five. The kill switch, the day lock, the guard and daily loss limit, Stop for today, every live gate
    (PIN, Live, "AI trades go live", each arm's Trade live switch), every exit, the whole-account stop rule's own switch, the funds
    check, the R151 picker and Boss's exit rule V4/V5 still apply to these three.
- PAPER (Boss, 13 Oct): an idea that has PASSED the research gates (below) may act on paper arms straight away, with no
  shadow phase.
  - Every change is logged in the Autopilot change timeline, undoable in one tap, and shown to Boss.
  - Ideas that failed the gates stay notes only.
    - One exception, chosen by Boss on 28 Oct ("add S5 trail to arms directly; if it does not perform I will turn it
      off"): R128's S5 Trail, R123's morning network pick (an ATM option, nearly always a put) with its cell's stop
      (−₹1,000 or −₹2,000 net) and a 60% profit lock after +₹1,000, runs as a PAPER arm although it failed the gates
      (555 walk-forward trades, worst month −₹18.6k in Sep 2024; 41 holdout trades, worst month −₹2,328 in Apr 2026.
      Corrected 17 Nov by R188, which rebuilt R128 trade by trade: the −₹18.6k month is in the walk-forward period, not
      the holdout).
      - It is labelled "failed gates, Boss's exception" wherever it is shown.
      - Boss can switch it off in one tap.
      - Live: like every arm since Boss's 30 Oct choice (below), only through the live gates.
    - A second exception, chosen by Boss on 29 Oct ("Build CISD (ICT's version) + network + index stop + lock. And add
      it as a arm, and do forward test too"): R133's S3-V2-E3 runs as a PAPER arm although it failed the gates.
      - The rule: CISD entries (ICT's reading) on the index, R123's N1 network as the expected-value filter, R131's index
        stop and a 60% lock after +₹1,000.
      - Its record: 413 design trades, 69% won, +₹261 a trade; only 35 trades in the holdout period.
      - Same terms as S5 Trail: labelled "failed gates, Boss's exception", one tap off; live only through the live gates (Boss, 30 Oct).
      - R134's forward test keeps judging it on new days.
    - A third exception, chosen by Boss on 1 Nov ("Update all arms which helps", after R144c's before / after backtests):
      R144c's skips act on paper although they failed the gates (found and judged on the same years).
      - FT3: no ticket on BANKNIFTY, FINNIFTY or MIDCPNIFTY (monthly expiries only), and none on a pick whose price and OI
        both fell over the 15 minutes before its mark. Night: no entry when India VIX is down more than 3.13% today.
      - Same terms: labelled "failed gates, Boss's exception", logged, one tap off; live stays in shadow (logged only, never
        skips a trade that would really go live).
      - The Hero ₹1,000 ticket was switched off by the same choice (a risk-lowering switch, one tap back on).
    - A fourth exception, chosen by Boss on 6 Nov ("I am the owner, i wNt you to skip the rule, and i want live", after being told this
      rule): R151's R72 and R51 trade pickers act on PAPER AND LIVE although both failed their gates.
      - The rule: a new R72 Breadth Donchian break that R151's R72 logistic picker scores under 0.4656, and a new R51 Donchian 20 break
        that R151's R51 picker scores under 0.4469, is skipped. It is kept as a would-be trade, so it never goes to Zerodha. A break
        it cannot score yet (history loading, a read failed) is taken as before.
      - Their record on Apr - Oct 2026 (a second look):
        - R72: 652 picks won 48.9% and made ₹2.19 lakh, vs R72's ₹1.71 lakh;
        - R51: 693 picks won 49.9% and made ₹1.59 lakh, vs R51's ₹1.35 lakh;
        - both had about half the drawdown or less. The bar was 50% wins.
      - It only ever skips entries (never adds or resizes). A skipped break still holds its side and counts in the arm's day caps,
        as the trade would have, so the picker can never free a place for a trade the arm would not have made. It may therefore
        skip a little more than the research did.
      - Every other live gate still holds: PIN, Live, AI trades go live, each arm's Trade live switch, the guard and the kill switch.
      - It is labelled "failed gates, Boss's exception", logged in the change timeline, and one tap off. Off adds live trades back,
        so the Undo takes the PIN.
      - It is the one exception to "anything new that could skip live trades starts in shadow", by Boss's explicit choice.
      - R150's W20 on R51 stays a label only (shadow).
    - A fifth exception, chosen by Boss on 15 Nov: Boss's exit rule acts on Liquidity 15+5 (every book and index), R51 and R72, on PAPER
      AND LIVE, although it failed the gates. Its fourth version (Boss, 16 Nov, after R186: "For r51/r72 use Step lock (+₹500 at +₹1,000,
      and so on) And for liquidity use Breakeven at +₹1,000") adds a lock on top of the third (V4: "Switch to + picker + breakeven at +10%
      (V4)"; "Paper and live"), under the same switch; the third replaced the morning's ₹500 step trail.
      - The rule: no rupee stop at the entry (each arm keeps its own stop, the -15%). Once the option has traded 10% above the fill, the
        stop moves to breakeven (the fill plus the round trip's charges). On top of that:
        - R51 and R72: once the best open P&L reaches +₹1,000 a lot net after charges, the stop rises to the premium whose stop sale nets
          +₹500 a lot; then it stays ₹500 a lot under each further ₹500-a-lot step of the best (+₹1,500 locks +₹1,000, +₹2,000 locks
          +₹1,500, ...). The higher of this lock and the breakeven applies.
        - Liquidity: once the best open P&L reaches +₹1,000 a lot net, the stop moves to breakeven (the premium whose stop sale nets ₹0),
          so breakeven at +10% or +₹1,000 a lot, whichever comes first. Nothing more.
        - The levels are R186's (r186engine.lock_levels): net after the round trip's charges on the trade's entry quantity, per lot, and
          the lock padded for the stop sale's slippage as R186 did (0.999 of the stop less two half-spread ticks; the app takes one tick).
        - The stop never moves down. No fixed target. R72 / R51 keep the R151 picker (the fourth exception). The arms' own exits all
          stay (ladder / L25, time stops, index exits, square-offs) and the first one wins. A live trade takes its own levels on its live
          fill and lots; its stop rests at Zerodha and is modified up (the app sells at the level itself when it cannot rest there), never
          two exits. A fast market can sell below a stop. Open trades keep the version they entered with; new trades take the new one.
        - Boss, 16 Nov: "All the stops and profit locks should be on zerodha". Every live stop and lock of these three arms rests at
          Zerodha; one the exchange or Zerodha's risk system ended is put back there (never beside a square-off's sale); one Boss
          cancelled themselves is respected (never put back by the app, which then watches the level itself).
      - Its record: R186 on one year (20 Oct 2025 - 19 Oct 2026, 1 lot): R72 with the step lock 1,097 trades, 64.4% wins, ₹2.13 lakh
        (worst month -₹13,690); R51 1,430 trades, 62.7%, ₹1.63 lakh (worst month -₹29,871); Liquidity with breakeven at +₹1,000 688
        trades, 44.5%, ₹98,239 (worst month -₹32,670). V4 alone on the same year: R72 56.6%, ₹3.25 lakh; R51 55.5%, ₹2.50 lakh;
        Liquidity 41.3%, ₹1.00 lakh. It failed the gates (less money than V4; twin BH q 1.00). V4 itself (R179) failed the gates too
        (twin q 1.00; R72's final win rate 53.5%); the morning's ₹500 step trail (R176) took all three arms from ₹6.37 lakh to
        -₹3.23 lakh.
      - It only lowers risk (a higher stop, an earlier exit), so it acts on live through every existing live gate.
      - It is labelled "failed gates, Boss's exception" wherever it is shown, logged in the Autopilot change timeline, and one tap off
        (Bot settings). Off restores the arms' own exits for new trades (open trades keep the rule they entered with); it adds live
        risk, so off and the Undo take the PIN. The fourth version has its own switch under it, logged as V4 -> V5: its off and its
        Undo go back to V4 alone (the +10% breakeven kept), with the PIN.
    - A sixth exception, chosen by Boss on 1 Dec 2026 ("Live now, owner exception", then "make it only 1 lot, and capital as 50k"): the
      R52 step-lock exit acts on R52 Open outside value's trades (paper and its live copy, every index R52 trades) although it failed the
      gates (in sample only: R207 / R208 searched the same window; no better than R52 today after Benjamini-Hochberg).
      - The rule: exactly R52's size, at most 1 lot (never more than Boss's lots setting; a setting above 1 still buys 1 lot); R52's own
        1-ITM strike; a -30% stop on the fill, resting at Zerodha (SL). Once the best price since the fill is worth +₹1,000 a lot GROSS
        ((best high - fill) x qty), the stop rises to fill + 500 / qty, then ₹500 a lot more for each further ₹500 a lot of gross gain
        (R207's step lock, r207sim `rs_arm` 1,000 / `rs_step` 500). The research measures it from its raw fill E (the minute's open); the
        app measures it from the trade's own fill (the paper fill, or the live copy's), which includes the entry slippage, so in the app
        it arms slightly later and sits slightly higher, by that slippage. It is earned from the highs after the fill (the entry minute's
        high only when the fill was that minute's open), acts from the minute after the high that earned it, never moves down, and rests at
        Zerodha, modified up. No target; out 90 minutes after the fill
        (that minute's close); the square-off and expiry rules as before. R52's L25 lock, the 09:25 no-progress exit, R57's Solo layer and
        V4 / V5 do not apply to these trades. Open trades keep the exit they entered with. Its live copy is never detached: Boss's paper
        reset or hand close sells it with the paper trade (its lock and 90-minute exit are the paper trade's; this lowers risk).
      - Its record: R207 follow-up (research/hunt/r207_r52_winrate65/one_lot_50k.py, branch research/r196-pr19-reproduce; neighbours
        A3_1ITM_L1000_500_Tnone_S30_M60 / _M120), 2x costs, Apr 2025 - Nov 2026: won 77.5% / 72.7% / 75.0% in the three blocks, net
        +₹2.37 lakh, max drawdown ₹54k. On Boss's ₹50,000 account (R52 alone, 1 lot, 20 Nov 2024 - 13 Nov 2026) it ends at ₹2.62 lakh,
        its low is ₹23.7k, and 123 trades are skipped for cash. The app has no capital setting: the free cash and the funds rules decide
        whether the one lot is affordable.
      - Every live gate still applies: PIN, Live, "AI trades go live", R52's own Trade live switch, the guard, the daily loss limit, the kill
        switch, the day lock, Stop for today, the funds rules and the lost-sale / who-cancelled-a-stop rules.
      - Its Bot settings switch ("R52 step-lock exit (failed gates, Boss's exception, 1 Dec)") is OFF by default; on takes the PIN (it
        can hold a live trade longer than R52's own exits), off is one tap; every flip is in the Autopilot change timeline with an Undo
        (an Undo that turns it on takes the PIN); a backup carries only its "off"; an erase leaves it off. It is labelled "failed gates,
        Boss's exception" wherever it is shown, and it is the one exception to "anything new that could add live risk starts in shadow"
        for R52, by Boss's choice on 1 Dec.
    - A seventh exception, chosen by Boss on 1 Dec 2026 ("Live, owner exception", for R51's highest win-rate version): R51 V3, step lock 45 +
      breadth gate, acts on R51 Donchian 20's new breaks (paper and its live copy, all five indices R51 trades) although it failed the gates
      (R209's joint test had no finalist; R210 on the unseen years: R51 itself lost every year, and the breadth gate was no better than
      random skips; V3 itself was never run on those years).
      - The gate (breadth15 >= 4, R200's `breadth_count(flags[side], rs, r, 3)`): a break is taken only when at least 4 of NIFTY, BANKNIFTY,
        FINNIFTY, MIDCPNIFTY and SENSEX (the breaking index counts itself) made a same-way raw Donchian-20 break (a close beyond the previous
        20 bars of its own continuous 5-minute series) on any of the last 3 five-minute bars, this bar included, today only; a flag counts
        whether or not R51 could trade it. The window is today's 09:15-aligned slots (the research used its panel rows: the same unless a
        slot is missing on all five). Unknown (an index's bar not closed yet, a window bar missing - a feed gap is never a known "no break" -,
        its history missing or stale under the window): taken as before, as the research took a missing breadth, and logged. An index whose
        bar is only late is first waited for up to a minute from when the break was first judged (the next look decides it, inside the fill
        window; still waiting when the window ends, the break holds its side as below). When even every unknown index breaking could not
        reach 4, it is refused. R51's Supertrend filter and the R151 picker stay, before it. A break it refuses is kept as a would-be trade
        that never goes to Zerodha, holds its side and counts in the day's caps, as the picker's skips - on R51's OWN exits (-15% / +30% /
        30 minutes), as the trade would have been in R202's walk that R209 priced with no re-walk: it never frees a place. Only a would-be
        with a real live copy (a paper-only refusal sent live) takes V3's exit, as its copy does. The switch is read once per entries pass
        (gate, trade and copy follow that one value). The five indices' bars are the ones R72's breadth vote already reads (the entries'
        worker, memory only).
      - The exit (replaces R51's own on these trades): exactly 1 lot (never more than Boss's lots setting; a setting above 1 still buys 1 lot);
        a -30% stop on the fill, resting at Zerodha (SL); R207's step lock (+₹500 a lot once the best price is +₹1,000 a lot GROSS above the
        fill, then ₹500 a lot more for each further ₹500 a lot; earned from the highs after the fill, the entry minute's only when the fill was
        its open; from the next minute; never down; as V4 / V5's, it may also rise inside a minute from checked prices now - checked stream
        trades or the sane bid - which can only exit earlier); no target; out 45 minutes after the fill; the square-offs as before. R51's -15% stop,
        +30% target, L25 / R64 ladder, 30-minute exit and Boss's exit rule V4 / V5 do not apply to these trades. The live copy works its step
        lock out on its own fill, lot and checked best price (as V4 / V5's rule trades; the paper trade's lock is never handed over) and its
        -30% from the paper stop by its share; the SL is modified up, never two exits; its lock sale is booked "R51 V3 step lock", apart
        from V5's "step lock". Its live copy is never detached: Boss's paper reset or hand close sells it with the paper trade, and the
        confirm words say so. The cheaper-strike exception may still change its live strike (its lock is then on the cheaper option's own
        fill and highs). Known gaps, as for R52's step lock and V5: a cheaper-strike copy rebuilt from Zerodha does not match its paper trade
        (another strike), so it is rebuilt with V4 / V5's rule (the tighter side) and not R51 V3's; and a copy rebuilt as "recovered:" does
        not follow its paper trade's 45-minute exit (it keeps its own stop, rule stop and the 15:15 square-off). Open trades keep the rule
        they entered with.
      - Its record: R209 follow-up (research/hunt/r209_r51_enhance/live_variants.py, row V3; branch research/r196-pr19-reproduce), 2x costs,
        1 lot, 20 Nov 2024 - 13 Nov 2026: 1,680 trades, 69.0% won, +₹2,46,321; Apr 2025 - Nov 2026 won 70.2% / 71.4% / 69.0%, +₹2.97 lakh,
        max drawdown ₹37.9k; Nov 2024 - Mar 2025 -₹50,781; whole-window max drawdown ₹1.12 lakh; worst trade -₹12.5k; a ₹50,000 account
        fell to ₹25,000 in 32% of its Monte Carlo runs (whole window). Paired p against R51 today 0.056 (471 days). It is one of 6 rows
        picked in-sample after the window had been read, with no Benjamini-Hochberg pass. About 40 of its counted entries (31 in Apr 2025 -
        Nov 2026) start while the same index's earlier 45-minute hold is still open, so the app (one position a side) may take fewer.
      - Its failure, told whole: R210 (research/experiments/entries/r210-r51-unseen.yaml, branch research/r196-pr19-reproduce) on the unseen
        years 2 Aug 2021 - 31 Oct 2024: R51 itself lost every year, 6,954 trades, -₹7.09 lakh at 2x; its breadth gate (B15) lost less but was
        no better than 200 random skips of the same count (twin p on net 0.76) and still lost every year. The exact V3 combination (lock 45,
        -30% stop, breadth15) was never run on those years.
      - Every live gate still applies: PIN, Live, "AI trades go live", R51's own Trade live switch, the guard, the daily loss limit, the kill
        switch, the day lock, Stop for today, the funds rules, the lost-sale / who-cancelled-a-stop rules and the R51 / R72 stale-history rule.
      - Its Bot settings switch ("R51 V3: step lock 45 + breadth gate (failed gates, Boss's exception, 1 Dec)") is OFF by default; on takes
        the PIN (the gate only skips entries, but the exit adds live risk: a wider stop, held longer), off is one tap; every flip is in the
        Autopilot change timeline with an Undo (an Undo that turns it on takes the PIN); a backup carries only its "off"; an erase leaves it
        off. It is labelled "failed gates, Boss's exception" wherever it is shown (Bot settings, R51's row and dialog, the open-position popup,
        the shared settings, Jarvis), and it is the one exception to "anything new that could skip or add live risk starts in shadow" for
        R51, by Boss's choice on 1 Dec.
    - An eighth exception, chosen by Boss on 1 Dec 2026 ("Live, owner exception, 2/1 lots"): the R72 combo, lock 1500/1000 90 + 5-min move
      gate + 2/1 lots (research R211's C-L1590-R33-SLR-nr; research/experiments/entries/r211-r72-enhance.yaml, branch
      research/r196-pr19-reproduce), acts on R72 Breadth Donchian's new breaks (paper and its live copy, all five indices R72 trades)
      although it failed the gates.
      - The gate (R199's f_ret5): a break is refused when the index's own return in the trade's direction from 5 minutes before the signal
        minute to it (each close the latest printed one up to 4 minutes back, today only) is under 0.0010168349798553855 (T3's training
        threshold, frozen in C/frozen_rules.json). Unknown (the day's first 5 minutes, a close not printed): taken, as the research did. R151's
        picker and every other R72 filter stay, before it; the opposing-wick filter (shadow or on, as set) and the stale-history shadow note
        then judge only a break it passes, as before. A refused break is kept as a
        would-be trade that never goes to Zerodha, holds its side and counts in the day's caps, as the picker's skips - on R72's OWN exits
        (R211 priced R202's walk with no re-walk): it never frees a place. Only a would-be with a real live copy (a paper-only refusal sent
        live) takes the combo, as its copy does. The switch is read once per entries pass (gate, sizing, trade and copy follow that one value).
      - The size (2 / 1 lots): L's model L_size_lr_r15_raw (a standardised logistic regression, C 0.05, label: the 1-ITM up 15 minutes after
        the entry, trained on R200's raw R72 breaks with R199's numeric features, the index flags, side and R200's causal features), the fit
        that scored T3 (trained before 23 Jun 2026), with its out-of-fold cut 0.41279848049750145: at or above it 2 lots, under it 1. A break
        it cannot score - only BANKNIFTY (the research had no feature rows for it) - buys 2, as the research did; a feed gap (the index's
        own close at the signal minute missing) is a failure, not "unscored", and buys 1 lot. Its numbers are in the engine (R72ComboModel.kt, written by android/tools/r72_combo_fixture.py). The phone
        computes 37 of the 51 inputs (held to R199 / R200's values on 60 real rows); the 14 option-chain ones (ATM IV and its 09:20 change,
        the straddle, the two realised-vs-implied ratios, the OI changes and PCR, the ATM option's 5-minute volume, R200's IV and VIX
        percentiles and premium proxy) take their training medians, as the research filled a missing cell; that fill leans to 2 lots (1,112
        two-lot trades against the research's 1,076 over the 1,298; T3 272 against 270). Live: the sizing's lots, never
        more than Boss's lots setting (a setting of 1 always buys 1), then the free-cash cut (Boss's 4 Nov rule: 2 if the cash fits, else 1)
        and the cheaper-strike exception as before (1 lot on a cheaper strike). A scoring that fails outright (not a break the research could
        not score) buys 1 lot, the lower-risk side, and says so. A judgement is kept for the day when made from whole reads (the five
        indices' and VIX's minute at the signal minute, VIX's last close from a history that is not stale); exactly: a gate refusal is always
        final (it only lowers risk), a sizing from reads not whole is used for the buy on that same look, and only a buy that fails is judged
        again on the next look inside the fill window. The paper trade stays 1 lot (the arms' paper caps, guard and risk rules count 1-lot
        trades), labelled with the sizing's lots, and the choice is logged.
      - The exit (replaces R72's own on these trades): R207's rupee step lock at Rs 1,500 / Rs 1,000 a LOT gross (+Rs 1,500 a lot locks +Rs 500
        a lot, then Rs 1,000 a lot more per further Rs 1,000 a lot; per lot, so the premium levels are the same at 1 and 2 lots), earned from
        the highs after the fill (the entry minute's only when the fill was its open), from the next minute, never down, resting at Zerodha
        and modified up (as V4 / V5's, it may also rise inside a minute from checked prices now, which can only exit earlier); no target; out
        90 minutes after the fill; the square-offs as before. The research had NO stop; a live position must never be naked at Zerodha, so the
        app's existing disaster stop for live copies (LiveMirror's -80% of the fill) rests there, labelled and booked "disaster stop" (a fill
        at or near that level; one at or above the fill is the step lock's, anything else the plain stop), and the paper trade carries the
        same -80%. R72's -15% stop, +30% target, L25 / R64 ladder, 30-minute exit and Boss's exit rule V4 / V5 do not apply. The
        live copy works its step lock out on its own fill and checked best price; its lock sale is booked "R72 combo step lock", apart from
        V5's and R51 V3's. Its live copy is never detached: Boss's paper reset or hand close sells it with the paper trade, and the confirm
        words say so. Known gaps, as for R51 V3: a cheaper-strike copy rebuilt from Zerodha does not match its paper trade, so it is rebuilt
        with V4 / V5's rule (the tighter side) and not the combo; a copy rebuilt as "recovered:" does not follow its paper trade's 90-minute
        exit. Open trades keep the rule they entered with.
      - Its record: R211 C / W, whole lots (each trade priced at its own 1- or 2-lot quantity), 2x costs, Apr 2025 - Nov 2026: 1,298 trades,
        73.0% won, +Rs 13,58,343 (1,076 trades at 2 lots, 222 at 1; T1 Rs 5,86,221, T2 Rs 3,99,037, T3 Rs 3,73,086), max drawdown Rs 61,014;
        R72 today over the same three blocks (its own 1,819 trades, not these 1,298) made +Rs 3,34,454 at 1 lot and +Rs 7,38,117 at 2 lots;
        paired p against R72 at 2 lots 0.0011, in-sample. The row was priced on R202's walk of R72's own exits, not re-walked: the app holds a
        combo trade's side up to 90 minutes, so it takes fewer trades (R211 C's re-walked figure Rs 11.82 lakh against Rs 13.09 lakh not
        re-walked, on linear lots), and its paper and live records will not be comparable to Rs 13.58 lakh; the app says so with the record.
      - Its failure, told whole: the joint Benjamini-Hochberg over 5,680 rows had no finalist (min q 0.148); the walk-forward version fails T1;
        the 1-lot core fails its neighbours, and the 90-minute hold is at the grid's edge; it was never priced on 2021 - 2024, where R72 itself
        lost every year (2,934 trades, -Rs 3.24 lakh at 2x); the sizing alone adds nothing reliable (p 0.36); a Rs 50,000 account at lots 2
        ends at Rs 11.85 lakh but fell 73.9%, to Rs 16,867 in Apr 2025, and its Monte Carlo chance of falling to Rs 25,000 is 25.6%; pre-T1
        (Nov 2024 - Mar 2025) was not scored.
      - The disaster stop's effect (R211 X, X/r211xstop.py, the same engine and paths as W, 2x, whole lots): with the -80% stop 1,298 trades,
        73.0% won, +Rs 13,58,343 - the same as with no stop: no trade reached it. (For scale: a -50% stop would have cost Rs 29,166 on 19
        trades; a -30% stop Rs 1,38,773 on 98 trades, 72.0% won.)
      - Where the phone cannot match the research (R211 X, X/r211xsize.py): one model (T3's fit) and T3's gate threshold for every day, where
        the research refitted per block; 14 inputs median-filled - out of sample (T3, 307 trades) its lots match the research's on 94.1% of
        them and the combination makes Rs 3,48,057 instead of Rs 3,73,086 (all 1,298 trades: Rs 13,07,274, T1 and T2 being in-sample for
        that fit); the entries come from the app's own walk, where a 90-minute hold keeps its side longer than R72's 30 minutes did in R202's walk (C's
        re-walked figure: Rs 11.82 lakh against Rs 13.09 lakh on C's linear lots); the lock is measured from the app's own fill (slippage
        included), not the raw open; VIX's previous close comes from the R151 picker's history (missing or stale: that input takes its
        median).
      - Every live gate still applies: PIN, Live, "AI trades go live", R72's own Trade live switch, the guard, the daily loss limit, the kill
        switch, the day lock, Stop for today, the funds rules, the lost-sale / who-cancelled-a-stop rules, the R51 / R72 stale-history rule
        and the cheaper-strike rule.
      - Its Bot settings switch ("R72 combo: lock 1500/1000 90 + 5-min move gate + 2/1 lots (failed gates, Boss's exception, 1 Dec)") is OFF
        by default; on takes the PIN (the gate only skips entries, but the sizing and the exit add live risk: 2 lots, no rule stop, held up to
        90 minutes), off is one tap; every flip is in the Autopilot change timeline with an Undo (an Undo that turns it on takes the PIN); a
        backup carries only its "off"; an erase leaves it off; Jarvis and voice can never turn it on (they only say it). It is labelled
        "failed gates, Boss's exception" wherever it is shown (Bot settings, R72's row and dialog, the open-position popup, the trade lines,
        the shared settings, Jarvis), and it is the one exception to "anything new that could skip or add live risk starts in shadow" for R72,
        by Boss's choice on 1 Dec.
    - A ninth exception, chosen by Boss on 1 Dec 2026 ("Highest win rate, 1 lot use this"): Liquidity K75, lock 750/250 + options-data gate +
      score skip, 1 lot (research R213's C-K75-FK-SLR-1lot-rw; research/experiments/entries/r213-liq-enhance.yaml, branch
      research/r196-pr19-reproduce), acts on Liquidity 15+5's new signals - every book and index Liquidity trades, paper and live - although
      it failed the gates.
      - The gate (R199's fk_semi30): the index's directional semi-volatility over its last 30 one-minute returns (at least 15) up to the
        signal bar's last minute, annualised, over max(1, the ATM IV at that minute). Under 0.8127798311860422 (T3's training threshold,
        C/frozen_rules.json; the research's own per block: T1 0.9720, T2 0.8414, T3 0.8128) the signal is refused. Unknown (under 15
        returns today, an IV that cannot be solved): taken, as the research did (about 30% of signals). The phone solves the ATM IV itself
        (Black-76 on the ATM call's and put's closes, forward = the index close, r = 0, calendar time to 15:30 on the expiry; about 1% above
        the data vendor's IV the research used) from six options and India VIX, read only for a signal that needs them, after the pass's
        exits and decisions, off the arms' lock, in a job of its own that nothing waits for (the ATM strike at the signal minute and one
        either side, both rights); a minute the option's feed has not shown yet is asked again every 3 s for up to 15 s, then the signal is
        decided with a fresh clock, the app's Live switch and "AI trades go live" read again (never the pass's answer), and K75's switch read
        again for each book - only while it is still on (switched off meanwhile, the next pass decides it as Liquidity's).
        A read that fails, times out, or never shows the ATM's print at the signal minute is never taken as missing data: the signal waits
        (memory) and is decided again within its fill window, then refused (never bought late); the clock is read again at the decision,
        and a live K75 entry's fill window once more at the order door, right before its order is written down and sent - past it, refused.
      - The skip (L's L_skip_lr_r15_app): a standardised logistic regression on 56 inputs, trained on the app's own 1,004 Liquidity trades
        before 23 Jun 2026 (label: the 1-ITM up 15 minutes after the entry, net of 2x costs), T3's fit; a score under 0.37124351891599044
        (L's T3 cut, q 0.20 of its out-of-fold scores) is refused; unscored: taken. Its numbers are in the engine (LiqK75Model.kt, written by
        android/tools/liq_k75_fixture.py, held to L's stored T3 scores to 1e-9). The phone computes 49 of the 56 inputs (held to R199 /
        R200's values on real rows); the 7 cross-index ones (breadth5 / 15, other indices' Liquidity signals, R72's breaks of the last 30
        minutes, the other book's signals) take their training medians.
      - Both act BEFORE the walk, as the research's re-walk ("rw"): a refused signal holds nothing, so its book takes the next signal - as the
        app's own Liquidity refusals (the fresh-bar check, the opposing-wick filter) already leave it (the bar is spent; logged and counted;
        never sent to Zerodha). They judge after those filters, the list wait, the expiry-day rule and the room filter (as each is set).
      - Days the research never had (review, 1 Dec): R199's candidates excluded the index's own expiry day and sessions of under 300 index
        minutes. On the index's expiry day (the instrument list's expiries), or in a session already missing more than 75 of its index
        minutes by the signal (it can no longer reach 300), K75 refuses the signal, logged "...: expiry day, never researched" or "...: a
        short session, never researched" and counted - a lower-risk refusal (on an expiry day the app's expiry choice would also read next
        month's series).
      - The exit (replaces Liquidity's own on these trades): R207's rupee step lock at Rs 750 / Rs 250 a LOT gross - +Rs 750 a lot locks
        +Rs 500 a lot (the lock is Rs 250 under the step, as the research's code: arm - step + k x step), then Rs 250 a lot more per further
        Rs 250 a lot; from the best price after the fill (paper: the paper price and the candles' highs; live: only checked prices, as the
        R51 / R72 live copies' - a stream trade after the entry minute inside a sane book, else the book's bid - and the closed minutes'
        highs, so one stray print never arms the lock), acting from the next look, never down, resting at Zerodha and modified up; no
        target; out at the close of its 30th minute from the fill minute (sold at market; checked on every look, before and without any
        index read); the 1-ITM strike; the square-offs as Liquidity's. The research had NO stop; a live position must never be naked at
        Zerodha, so the app's -80% disaster stop rests there from the entry (paper alike), booked "disaster stop"; the lock's sale is booked
        "Liquidity K75 step lock" and the time exit "Liquidity K75 30-minute exit", apart from V5's, R51 V3's and the R72 combo's.
        Liquidity's -15% stop, index stop, next-level target, failed-break and new-liquidity exits, its 20-minute time stop, Boss's exit
        rule V4 / V5, his paper trail and breakeven do not apply. Open trades keep the rule they entered with (persisted, kept by every copy
        of the row: a split, a lost exit's restore, a settled entry); a buy adopted at start-up with no row of its own takes Liquidity's.
      - The size: always 1 lot - Liquidity's lots setting is not used for these trades (never more than it: its least is 1); the cheaper
        strike stays 1 lot and keeps K75's rule.
      - Approve mode: the signal is judged when it is seen and keeps the verdict with its approval (kept across a restart); the notice says
        K75 applies (1 lot, the disaster stop, the lock, 30 minutes). The approved entry takes K75's rule only while the switch is still on:
        switched off before the approval, it takes Liquidity's own exits (lower risk), still 1 lot as its notice said. A signal judged with
        the switch off never becomes K75. Right after a start, before the switch is read, its approval waits (said; the signal keeps
        waiting). Home's approval card says the same as the notice (1 lot, K75's exit, or that it was switched off since).
      - Its record: R213 C, re-walked, 1 lot, 2x costs, Apr 2025 - 13 Nov 2026: 591 trades, 74.6% won (T1 78.0% / T2 69.4% / T3 75.3%),
        +Rs 1,96,136 (T1 Rs 87,789 / T2 Rs 66,650 / T3 Rs 41,697), max drawdown Rs 24,237, against Liquidity today's Rs 1,24,347 (1,072
        trades, 47.5%) over the same blocks; its wins are small: payoff 0.63, breakeven win 61.3% (C's not-re-walked row: payoff 0.60,
        breakeven 62.5%), so a fall of a dozen points in its win rate turns it into a loser. Its gain is all in T1 and T2: on T3 it made
        Rs 41,697 (158 trades) against Liquidity today's Rs 41,657 there; on T2 Rs 66,650 against Liquidity's -Rs 3,036.
      - Its failure, told whole: paired p 0.20, joint q 0.90, and its neighbours fail (lock 500/500, a 15-minute exit); the joint
        Benjamini-Hochberg over 21,849 rows (E, G, L and C) had no finalist; the walk-forward Goal-65 version fails T2 (59.8%); on unseen
        2021 - 24 the closest version that could be priced (lock 1000/250 + the gate, 1 lot, not re-walked; the skip and K75's exact lock not
        priceable there) won 49.8% on 837 trades and lost Rs 51,176, while Liquidity today made +Rs 23,949 there (1,228 trades, 43.1%); the
        gate's threshold and the skip's cut were chosen on the same years they are judged on.
      - As the phone runs it (R213 Y, research/hunt/r213_liq_enhance/Y/r213y.py, committed on the research branch): the phone runs T3's
        FROZEN threshold, model and cut on every day, so T1 and T2 are in-sample for it and T3 (1 Jul - 13 Nov 2026; its model was fitted
        on trades before 23 Jun) is the only unseen block. With the vendor's inputs (frozen T3, row F): 615 trades, 74.8% won (77.2 / 70.7 / 75.3%), +Rs 1,95,975, max drawdown
        Rs 15,525. With the phone's own inputs as well (row A: its Black-76 IV, the 7 median-filled inputs, the 09:20 straddle missing on
        904 of 1,299 rows - 70% - because the 09:20 ATM is not one of the three strikes it reads): 622 trades, 74.1% (77.3 / 70.3 / 73.1%),
        +Rs 1,95,799 (T1 Rs 90,902 / T2 Rs 63,640 / T3 Rs 41,257), max drawdown Rs 16,407, payoff 0.65 (breakeven win 60.7%), paired
        p 0.19. On T3, the only unseen block, K75 as the phone runs it made Rs 41,257 (171 trades) against Liquidity today's Rs 41,657:
        NO money edge on unseen data; the headline gain comes from T1 and T2 (T2: Rs 63,640 against Liquidity's -Rs 3,036). Row A's gate
        agrees with row F's (frozen T3, not C's per-block rules) on 96.9% of the 1,077 T1 - T3 signals and its skip on 93.9%; fk_semi30 is
        unknown (taken) on 32.6% of them (F: 30.4%). 36 of the 1,299 rows (2.8%; 24 of them with the semi-volatility known) have no ATM
        print at the signal minute: Y took them as missing data, the app waits and then refuses them. On 23 FINNIFTY rows in T2 / T3 (Mar,
        Jul and Aug 2026), R199's sessions-to-expiry put the expiry a month after the option file's series, so Y's row A solved the phone's IV
        with too long a time (under 0.75 of the vendor's IV there; the app reads its expiry from the instrument list) - row A is slightly
        off on those rows; not re-priced.
      - The disaster stop's effect (R213 Y, E's engine with stop_f 0.80): none of the 1,303 candidates reached -80% within its 30 minutes;
        every figure is the same as with no stop (591 trades, Rs 1,96,136; as the phone runs it 622, Rs 1,95,799).
      - Where the phone cannot match the research: one model, threshold and cut (T3's) for every day, where the research refitted per block;
        the 7 median-filled inputs; its own Black-76 ATM IV and the ATM strike from the index close (not the vendor's IV and spot column);
        the 09:20 straddle and IV only when the 09:20 ATM strike is one of the three it reads (else missing: median-filled); an options read
        that fails or never shows the ATM's print at the signal minute within the fill window refuses (the research took a missing IV: 36
        of 1,299 rows); a short session is judged by the minutes missing so far (the research by the whole day's count); the lock is measured from the app's own fill (slippage included), not the raw open; the time
        exit sells at market at the 30th minute's close (the research took that close); the app's own filters judge first, as set (the
        research's candidates were the app's pricing chain of R202, without the later shadow switches); paper and live take the app's own
        fills, not the research's 2x model.
      - Every live gate still applies: PIN, Live, "AI trades go live", each book's switch (and parking), approve mode, the guard, the daily
        loss limit, the kill switch, the day lock, Stop for today, the funds rules, the fresh-bar and list-wait switches, the opposing-wick
        filter, the lost-sale / who-cancelled-a-stop rules, stops resting at Zerodha, and the cheaper strike (1 lot).
      - Its Bot settings switch ("Liquidity K75: lock 750/250 + options-data gate + score skip, 1 lot (failed gates, Boss's exception, 1 Dec)")
        is OFF by default and read once per Liquidity pass; on takes the PIN (the gate and skip only refuse, but the exit adds live risk: no
        rule stop, only the -80% disaster stop), off is one tap; every flip is in the Autopilot change timeline with an Undo (an Undo that
        turns it on takes the PIN); a backup carries only its "off"; an erase leaves it off; Jarvis and voice can never turn it on (every
        route from them - Autopilot's offers, the timeline's automatic undo - passes no PIN, and on without the PIN changes nothing; they
        only say it). It is labelled "failed gates, Boss's exception" wherever it is shown (Bot settings, Liquidity's row and dialog, the
        open-position popup, the trade lines, the shared settings, Jarvis's Liquidity words), its trades are kept out of the plain-rules
        record, and it is the one exception to "anything new that could skip or add live risk starts in shadow" for Liquidity, by Boss's
        choice on 1 Dec.
    - No other failed idea may use these exceptions.
  - Paper changes never carry over to live by themselves.
- No bypass of: PIN, lock, Live, AI-live, guard, kill switch, day lock, Google speech.
- LIVE GATES ADDED BY THE 19-20 NOV AUDIT (batch 2). Each one only refuses an entry or a loosening, never an exit:
  - Lifting Stop for today in Live takes the PIN, on the index side and the commodity (MCX) side alike. The quick tile and voice cannot
    lift it; the tile tells Boss to open the app. The change timeline's Undo that starts either side again asks the PIN whenever one is
    set (in Paper too); with no PIN set it has no PIN step.
  - A saved strategy's automatic live entries (scheduler runs) need Live and "AI trades go live". A run Boss started himself does not.
  - Switching off a live risk rule (account stop, exposure cap, Boss's risk rules) takes the PIN, even before the saved switch is
    read; so does raising the same-direction cap while its live switch is on, or the portfolio cap while it is on. Raising Liquidity's
    lots in Live takes the PIN.
  - Trade-manager exits of a paper trade with a real live copy are held back (shadow) unless that family's live mode is ACT (PIN).
  - Voice "cancel all" and "cancel the last order" keep protective SL / SL-M orders.
  - ntfy alerts: its Trade live starts off and is switched off while neither an access token nor Boss's own ntfy server is set
    (anyone who learns a public topic can post). The phones where it was on by the old default were switched off once, logged in the
    change timeline. Boss confirmed it on 20 Nov ("Keep ntfy off").
- PAPER ENDS AND LIVE COPIES (20 Nov audit). Every automatic paper end (square-off, loss limit, sweeper, expiry exit, an unreadable book)
  sells the live copy, as before. Only Boss's own paper reset or hand close (in Trade, or Jarvis closing one paper position Boss names, by
  name, number or nickname) leaves a live copy running, and only an NSE intraday (MIS)
  copy, which keeps its own Zerodha stop, its rule exits and the 15:15 square-off; Night (NRML) and MCX copies, and R52 step-lock copies
  and R51 V3 and R72 combo copies (1 Dec 2026), are sold with the paper.
  A paper-only refusal (another arm holds the option on paper, the paper guard, no paper price) still skips live: it is logged "would
  have gone live", and its Bot settings switch (off by default, on takes the PIN) would send the live copy.
- WHO CANCELLED A STOP (20 Nov audit, Boss's 16 Nov rule). An SL that comes back cancelled during market hours with no mark of the app's
  own cancel, and with blank or unrecognised words, is Boss's: never put back, the app sells at the level. Exchange / RMS / market
  protection words, or a cancel outside market hours, are Zerodha's: put back. A GTT "deleted" with no app mark is Boss's. The app's own
  cancels (arm exits and Boss's manual exit from the app) are marked before they go and queued to be saved in the book before the cancel
  goes, so a restart does not misread them (one written just after, while the book is busy, can be misread only in that moment). The
  saved strategies' leg stops (SL orders and GTTs) follow the same rule (23 Nov), one Boss's manual exit from the app took out included;
  so do the Pine scripts' stops a square-off or his exit from the app takes out (24 Nov 2026).
  (22 Nov) The protections' marks (a square-off's, Boss's exit from the app, an app-watched target's sale) are saved the same way. Any
  mark whose cancel never took (refused, or its stop still seen working well after the cancel) ends, so Boss's later cancel of it is his.
  A protection's stop that its target's sale finds already cancelled (Zerodha refuses the app's cancel) is not the app's: its mark ends,
  nothing is sold, and the next look reads that cancel by the rule above.
  (23 Nov) Boss's manual exit from the app holds the contract while it sells. It is refused or cut - always with the reason, about how
  long, and "close it in Kite" - only when another sale on it may still be filling (a lost or unshown sale, a triggered GTT's sale not
  shown yet, another seller holding the row), a read of Zerodha failed, a book cannot tell yet (up to 2 minutes after the app starts),
  working exits on it cannot be taken over, or a stop is going back on it. When the size is known, the safe part (whole lots) goes under
  his confirmation. After a cut or refused leg the later legs go on only where that is safe (a short's buy-back always; a hedge's sale
  only while no short may stay), and each contract is said ("Sent X of N").
- STOP AND TARGET ON BOSS'S OWN BUYS (Boss, 7 Nov; 23 Nov 2026: "check live orders placed manually in kite immediately, and set a target
  of 10 points and stoploss of 10points, a button, where i could stop/start the functionality"). One switch, on by default, on Bot
  settings and on Home's "Stop & target on my Kite buys" card: off is one tap, on takes the PIN. In Live, a live NSE / BSE option Boss
  bought himself (never shorts, futures, stock or MCX) that nothing in the app follows gets a stop 10 premium points under its average
  and a target sell 10 over it (bought at 120: 110 / 130), in place of 7 Nov's 5% / 10%. Boss edits the points on that card (saved on
  this phone only; in Live a wider stop takes the PIN); an option too cheap for the points (stop under 2 ticks) gets a 5% stop, said;
  protections already placed keep their levels. Boss's own order is any whose tag is not the app's (none, the app's order screen's, another
  app's). A buy of his placed outside the app is covered about 3 s after Zerodha reports it COMPLETE (or the rest cancelled after a part
  fill; a part fill still working waits): the order update only queues the look, which re-reads orders and GTTs in the exit turn (a stop
  he set at once wins) and needs a fresh positions read showing at least that quantity; lots he adds beside the app's own protection are
  covered too (never more than held, checked again just before they rest; one that must wait is tried again on the next looks, and lots
  still not covered about two minutes on are said loudly, once); anything else after two looks 20 s apart, as before. Every
  leave-alone rule stays. Nothing rests while another seller holds the row (a square-off, an arm's exit, his own exit from the app) or while
  he is exiting it himself: what Zerodha holds is read again just before (lag-guarded) and must still be all it covers, and inside the
  protections' lock, with the row claimed, a fresh order book must show no sale on it filled since (24 Nov 2026); a sale of his that fills
  while the stop goes in takes it out at once. Intraday only the stop rests at Zerodha (the target is watched by the app). Boss's own orders come first: a
  stop or target order of the app's he moved in Kite is kept at his level, never moved back (a GTT of the app's he moves is not
  followed). Per side (his stops fire in a fall, his targets in a rise): his own stop or GTT beside the app's (an order only once Zerodha
  has taken it: open, trigger pending or being modified; never an order of the app's own GTT, nor after a restart one of a fired GTT not
  known to be his) brings the app's stop (or its GTT) down to what his stops do not cover (raised again if his cover drops, never while his
  fired GTT's order is on its way), his own target replaces the app's target, and the app's protection comes out - marked as its own cancel
  first, checked again on a fresh read, confirmed out - only when his stops cover all that is held - never sized nor taken out by a sale of
  his that may not go (an after-market order, a fired GTT's order a gap can leave behind): beside one the app keeps its stop, said loudly;
  his order refused meanwhile, the app's stop stays (or goes back: only what the app itself cancelled; one he cancelled in Kite never);
  told once. A sale of his on the stream asks for that look at once, and one that closed the position (or his target beside it seen filled)
  takes the app's stop out at once (two agreeing reads). His sell on the spread's other leg takes the wing's protection off at once (not
  while a buy of his on that leg could explain it). He is told how to exit while the app's SL rests (modify it in Kite, to MARKET or his
  level, or cancel it), and again when Zerodha refuses his own sale - never two exits.
- ORDER COUNT AND KILL SWITCH (20 Nov audit, B5).
  - Today's order count at Zerodha that cannot be read (read twice) is unknown, never 0. The order count check starts in shadow: the
    live entry goes as before, logged "would have refused: order count unknown" and counted. Its Bot settings switch (off by default)
    refuses such entries; on needs no PIN, off takes the PIN. Exits and stops never look at the count.
  - Boss's own kill switch in the app (turning it on, or its "Cancel the bots' working entries" while it is on; once the switch reads
    on) also cancels the bots' working entry orders at Zerodha (told apart by tag: ORB, Pine, strategies, the arms' live copies).
    It never cancels an exit, a stop, Boss's own entries, a BUY on an underlying with a short held (it may be a hedge) or any BUY
    when positions cannot be read, and nothing when the order book cannot be read. Turned on by the guard, Jarvis, voice or
    Autopilot, it only logs which entries it would cancel.
- R51 / R72 STALE HISTORY (20 Nov audit B5). The earlier sessions a break's 20-bar channel reads must reach the last trading day by
  the calendar, whole in its last 20 five-minute bars. A missing, empty or stale history is read again in the background: with its switch
  (below) on, after 1, 2, then every 5 minutes, and every 15 after about an hour; off, as before, every 10 minutes while one is missing
  and once an hour while one is only empty or stale (for the log); a worse read never replaces a better one, and a history already in use is
  replaced only with the switch on (off, the first one kept stays for the day and is pinned on the phone, as before, and a better
  read is only logged). Its Bot settings switch "Hold R51 / R72 breaks on a stale history" is off by default (shadow: taken as
  before, logged "would have skipped (stale history)"); on, such a break waits in its fill window and is let go when the window
  ends, paper and live; a break let go that the arm would have taken holds its side (up to its 30-minute time stop, with R51 V3 or the R72 combo on too) and counts in
  the day's caps, as the trade would have, so it never frees a place. On and off both take the PIN (on also lets a better history
  replace the one in use, which can change live breaks). A picker score made from part of its inputs is never reused as whole; the
  first score that decides a break (skip or take) fixes that decision for the day (kept in the book across a restart). R51 / R72
  locks may also rise from the checked prices now while the option's minutes stop coming (the same levels). A live R51 / R72 copy's
  best price counts a stream price only once checked (a trade after the entry minute, not far outside a sane book), else the sane
  book's bid (not streamed: Zerodha's quote as the live stop judges it, its last price unless far outside a sane book), and candle
  highs only from closed minutes.
- Nothing on the order or tick path touches disk, SecurePrefs or the network, or blocks (OrderPathRound2Test stays 0).
  No main-thread I/O.
- OPEN POSITIONS AND ORDERS COME FIRST (Boss, 14 Oct: "whenever an order is placed it must be pulled on priority, so we
  never miss a stop-loss or target"). While any position or order is open (paper or live, NSE or MCX):
  - its prices stay on the live stream at full speed, and its stop, target, trail, lock, square-off and guard checks run
    at full cadence; no battery, memory, saver or rest logic may slow, pause or skip them;
  - when memory is short, everything else is released first (recorders, caches, the language model, charts), never the
    position watch;
  - after any restart or low-memory kill, the open positions and their stops are restored and watched FIRST, before any
    other start-up work;
  - live stops and targets also rest at the broker where possible (SL/GTT), so a dead phone cannot miss them.
    Boss, 16 Nov ("All the stops and profit locks should be on zerodha"): a live stop of Liquidity 15+5 or any ORB-family arm
    that is missing at Zerodha (not placed, or cancelled or refused by the exchange or Zerodha) is always put back there on the
    next check (no setting); never beside a square-off's or the arm's own working sale, at the 15:05 expiry square-off, from
    15:10 or with Stop for today. A stop Boss cancelled in Kite is never put back: the app watches the level and sells there.
    One exception (20 Nov audit): while a lost exit sale of an ORB-family or Liquidity 15+5 trade on a contract is unresolved (not yet
    seen in Zerodha's order book) or found but not yet booked, every other trade of those arms on that contract WITH A STOP RESTING keeps
    it resting and its exit (15:10 and Stop for today included) waits; a trade with no stop resting still exits, counting the lost sale
    as already going (sold less by it); the price check puts no missing stop back on that contract for any trade; and (22 Nov) the 15:05
    expiry square-off and the flat-by take no stop, target or GTT out on that contract and sell only what is held less that sale
    (nothing while anything rests there) - until the lost sale resolves: found and booked,
    or let go only on a read of the order book that started at least 2 minutes after the sale was sent and still does not show it
    (searched from 3 minutes before its send time; failed reads never let it go; Boss is told its state is unknown, and again at 15:10). The lost sale is
    kept in the book, so a restart keeps the wait and the window. Then the exits run as usual.
    (22 Nov) The arms' live copies hold their own lost exit sale the same way: no second sale and no stop on that contract until it is
    found and booked or let go on such a read; kept in their book; and the square-offs count it too.
  Every change that touches background work must test this.
- Nothing about the account is spoken on a locked phone.
- Market times: NSE F&O closes 15:40, index/cash 15:30, expiry square-off 15:05.
- Liquidity BANKNIFTY was frozen until 26 Oct 2026, but Boss UNFROZE it on 13 Oct on purpose ("paper costs nothing; for
  testing and enhancing"). Risk-lowering paper changes may apply to it. Every change must stay logged and labelled, so its
  plain-rules record can still be separated from the record after changes for the 26 Oct live decision. Boss is on paper
  only 13–26 Oct. Account stop rule:
  −₹40k drawdown or −₹13k a month.
- SIGNAL ON THE UNDERLYING, TRADE THE OPTION (Boss, 14 Oct: "all the indicators and strategies should be on the
  regular funds/index, and on the basis of that we buy options; make this default"). By default every indicator,
  pattern and strategy, in research, paper, Pine, Strategy Lab, Jarvis and the arms, computes its entry and exit
  signals on the underlying (the index spot or index futures; for stocks, funds or MCX, the stock, fund or future
  itself) and then buys the option (or trades the future) chosen by the strike rule.
  - Option-chain data (OI, PCR, IV, skew, GEX, max pain) may be used as context or filters around an underlying signal.
  - Stops, targets, trails and locks may be set on the option premium.
  - A rule whose signal is read from an option's own price chart is NOT the default: it must be labelled as such,
    reported separately, and switched on only by Boss.
  - Research write-ups state the signal source of every rule.
- Crypto (Boss, 13 Oct): every crypto trade, in research, paper or any future live use, ALWAYS has a stop-loss and a
  profit lock (a trailing or step lock that protects open profit). No crypto strategy is tested, proposed or run without
  both; studies compare lock and stop variants, never "no stop". Nothing in the app trades crypto yet.
  Boss trades crypto like the Indian market (13 Oct): enter, take profit or stop out, exit. No long-term holding; buy-and-hold
  and DCA appear only as baselines to beat. Crypto options (BTC/ETH, e.g. Delta Exchange India INR-settled daily expiries)
  are in scope for research.

## Repository hygiene

- Never print or commit tokens or secrets (Dhan, Zerodha, GitHub). Before each commit,
  `git grep -nE "eyJ0eXAi|1114010050" HEAD` must print nothing.
- No raw data in git (large parquet or CSV go to GitHub Releases). No raw personal P&L outside the app's encryption.
- Don't touch `android/**/coverage-actions.txt`. No model identifiers in commits.
- Research must be honest:
  - Pre-register the idea; use walk-forward testing; read the locked holdout once.
  - Use real charges and slippage; apply Benjamini–Hochberg across the ideas tried.
  - Log every idea in `research/experiments/entries/`, failures included.
  - Give a sample size with every number.
- Every strategy change runs the eight standard tests (Boss, 1 Dec: "make sure every strategy goes through below test,
  after every change"). This covers a new or changed rule, gate, exit, sizing or arm, in research or for the app.
  - The tests, in `research/validation/robust.py`, with how-to in `research/experiments/README.md`:
    - costs: 1x and 2x slippage with real charges;
    - walk-forward, plus unseen years or a locked holdout;
    - Monte Carlo of drawdown and ruin;
    - permutation / random-twin luck test;
    - overfitting: every variant counted, Benjamini-Hochberg, parameter neighbours;
    - look-ahead scramble;
    - survivorship;
    - paper / forward test: a paper arm or a shadow switch before live.
  - The experiment entry records each result under `validation:`, and `validate.py` refuses a new entry without it.
  - A fail is reported as it is, never re-tuned into a pass.
- Data repository: the phone's uploads (recordings, backups) and their catalogue go to the private repo
  `mevishalsonawane-ai/IraAlgo`, never to options-lab (Boss, 13 Oct). The phone's GitHub token is scoped to IraAlgo
  only, so a leaked token can never change the app's code or APK.
- Plans and backlog: `TODO.md`. Data Brain design: `research/data/ARCHITECTURE.md`. Owner's guide: `MAINTENANCE.md`.
