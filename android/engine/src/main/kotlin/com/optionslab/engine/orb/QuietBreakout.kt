package com.optionslab.engine.orb

import com.optionslab.engine.signals.NtfyRules
import java.time.LocalDate
import java.time.LocalTime

/**
 * "Quiet-day Breakout" (14 Dec 2026, Boss, after research R229 - R231 found no LuxAlgo indicator that passed the gates: "Best one,
 * prove on paper"): the single best candidate, run on PAPER so new days decide. It is R229's L0277 Volatility Breakout (R220's S066,
 * Larry Williams, k = 0.5) with R231's S2 filter (only after a quiet previous session). IT FAILED THE RESEARCH GATES (Benjamini-
 * Hochberg q 1.00 over 612 candidates; 2023 and 2024 lost money) - Boss's exception of 14 Dec, labelled [TAG] wherever it is shown.
 * Research code: research/hunt/r220_online_backtest/r220sig.py `s066` and research/hunt/r231_lux_regimes (the S2 filter), priced by
 * R220's simulator with R218's account rules.
 *
 *   day      per index (NIFTY, SENSEX), each trading day: the previous session's range (its high - low) over its last close at most
 *            [MAX_PREV_RANGE_PCT] (R231 S2: `prev_rng <= 0.0072265`) - else no trade today ([dayOk]). A previous session that is not
 *            known whole is "unknown": no trade ([prevOf]). Never on the index's own weekly-expiry day ([expiry]).
 *   signal   today's open (the first printed by the 09:19 bar: the research's first valid open); the FIRST finished 1-minute index bar from the 09:19 bar (its close at 09:20, research row 4) to the
 *            14:29 bar (14:30, R218's LAST) whose close is at least [K] x the previous range above the open buys the ATM call, at
 *            least that far below it the ATM put ([signal]). One signal a day per index (either side): after it that index is done
 *            for the day, even when the trade is skipped by a rule below.
 *   trade    the ATM strike at the signal bar's close (rounded half to even, as the research's numpy round; NIFTY 50, SENSEX 100),
 *            nearest weekly expiry, 1 lot, bought at market right after the bar closes - within the research's fill window
 *            ([mayFill]: the next 3 minutes).
 *   account  R218's rules for this arm alone ([accountRefusal]): one trade open at a time across both indices (a fill never at or
 *            before the open trade's exit minute), at most [MAX_ENTRIES] entries a day, no new entry once today's realised result is
 *            [DAY_STOP] or worse.
 *   exits    the first of: the premium stop at 70% of the fill ([premiumStop]); a finished 1-minute index close back through
 *            today's open ([indexExit]: a call's close at or under it, a put's at or over it), sold right after that bar; 15:15. No
 *            target, no trail, no lock.
 *
 * Signal source: the index's own 1-minute bars (the default); the option is only what is bought. Pure: no clock, no I/O, no orders.
 */
object QuietBreakout {
    const val SOURCE = "r231_qbo"
    const val LABEL = "Quiet-day Breakout"
    const val TAG = "failed gates, Boss's exception"
    /** The name everywhere it is shown (Boss's 14 Dec label). */
    const val SHOWN = "$LABEL ($TAG)"
    /** Its paper orders' owner (the tickets, the orphan watch). */
    const val OWNER = SOURCE
    const val RESEARCH_ID = "R229 L0277 (R220 S066, k 0.5) + R231 S2"
    const val NOT_PROVEN = "Failed research gates (R229 - R231: Benjamini-Hochberg q 1.00; 2023 and 2024 lost money): Boss's exception " +
        "of 14 Dec (\"Best one, prove on paper\") - paper; its Trade live stays off until you turn it on"
    const val SIGNAL = "Signal: the index's own 1-minute bars (the default); the ATM option is only what is bought"
    const val RULES = "On NIFTY and SENSEX, only after a quiet previous session (its high - low at most 0.72% of its last close): the " +
        "first 1-minute close from 09:20 to 14:30 at least half the previous session's range above today's open buys the ATM " +
        "call, at least that far below it the ATM put (nearest weekly expiry, 1 lot); one signal a day per index; one trade open at a " +
        "time, at most 2 a day, none after −₹2,000 on the day; out at −30% of the premium, on a 1-minute close back through today's " +
        "open, or at 15:15; never on the index's own expiry day; paper"
    const val RECORD = "R231, R218's account rules, −30% stop, no target, double costs, 2 Aug 2021 - 13 Nov 2026: 389 trades, 36% " +
        "won, +₹50,638 (NIFTY 236 trades +₹64,280, SENSEX 153 −₹13,642); 2023 −₹26,246 and 2024 −₹16,614; worst month −₹15,120 " +
        "(Dec 2024); max drawdown ₹64,252; its unseen 2026 (Jan - 13 Nov): 56 trades, 41.1% won, +₹43,328, p 0.069; the quiet-day " +
        "filter was learned on Nov 2024 - Dec 2025; Benjamini-Hochberg q 1.00"
    val ARM = Arm(SOURCE, SHOWN, paperOnly = true)

    /** The indices it trades (SENSEX's options on BSE, BFO). */
    val UNDERLYINGS: List<String> = listOf("NIFTY", "SENSEX")

    /** The break: k x the previous session's range from today's open (R220 S066's k). */
    const val K = 0.5
    /** R231 S2: trade only when the previous session's range over its close is at most this (exactly the research's threshold). */
    const val MAX_PREV_RANGE_PCT = 0.007226499415401289
    /** The first and last decision bars (rows): the 09:19 bar (its close at 09:20) to the 14:29 bar (14:30; R218's LAST, row 314). */
    val FIRST_ROW: Int = PassedArms.Session.row(9, 19)
    val LAST_ROW: Int = PassedArms.Session.row(14, 29)
    /** The research filled at the open of one of the 3 minutes after the signal bar (r218sim: rows t + 1 .. t + 3). */
    const val FILL_MINUTES = 3
    /** The premium stop: 30% under the fill (R231's middle exit). */
    const val STOP_FRAC = 0.30
    /** Out at 15:15 (R218's square-off row 360; no expiry-day trades, so 15:05 never applies). */
    val SQUARE_OFF: LocalTime = LocalTime.of(15, 15)
    /** R218's account rules (r218sim.walk): one trade open at a time, at most 2 entries a day, none once the day is −₹2,000. */
    const val MAX_OPEN = 1
    const val MAX_ENTRIES = 2
    const val DAY_STOP = -2_000.0
    const val LOTS = 1
    /** A previous session counts as whole only with a bar in its first minutes (else its range is short of the day's). */
    const val PREV_OPEN_ROWS = 5

    /** The previous session's high, low and last close (the research's pH, pL, pC). */
    data class Prev(val high: Double, val low: Double, val close: Double) {
        val range: Double get() = high - low
        /** R231's `prev_rng`: the range over the last close. */
        val rangePct: Double get() = range / close
    }

    /**
     * [d] (the index's previous trading session) as the day filter reads it, or null when it is not known whole: no session, no bar
     * in its first [PREV_OPEN_ROWS] minutes (a session read in part: its range would be short of the day's), or no positive high, low
     * and close with the high above the low. (The app also refuses a history whose last session is not the previous trading day.)
     */
    fun prevOf(d: PassedArms.DayBars?): Prev? {
        if (d == null) return null
        if ((0 until PREV_OPEN_ROWS).none { d.c[it].isFinite() }) return null
        val p = Prev(d.high, d.low, d.lastClose)
        if (!p.high.isFinite() || !p.low.isFinite() || !p.close.isFinite() || p.low <= 0 || p.close <= 0 || p.range <= 0) return null
        return p
    }

    /** The day filter (R231 S2): true only after a known, quiet previous session (unknown or a zero range: false - no trade). */
    fun dayOk(prevHigh: Double, prevLow: Double, prevClose: Double): Boolean {
        val r = prevHigh - prevLow
        if (!r.isFinite() || r <= 0 || !prevClose.isFinite() || prevClose <= 0) return false
        return r / prevClose <= MAX_PREV_RANGE_PCT
    }

    fun dayOk(p: Prev?): Boolean = p != null && dayOk(p.high, p.low, p.close)

    /**
     * Today's open: the first minute's open that printed by the first decision bar (09:15, else 09:16 ... the 09:19 bar), as the
     * research's first valid open; null while none has (14 Dec 2026 review: a feed missing only the 09:15 minute still trades, as the
     * research did; an open first seen after 09:19 is never used, so a decision never rests on an open that came later).
     */
    fun openOf(today: PassedArms.DayBars): Double? =
        (0..FIRST_ROW).firstNotNullOfOrNull { r -> today.o[r].takeIf { it.isFinite() && it > 0 } }

    /** One signal: [side] +1 the call, -1 the put, at bar [row] (its close [close]), the level it crossed ([level]). */
    data class Signal(val side: Int, val row: Int, val close: Double, val level: Double) {
        /** The minute the bar closed (its close time). */
        val closesAt: LocalTime get() = PassedArms.Session.time(row + 1)
    }

    /**
     * The day's first signal on today's finished minutes [today] against today's 09:15 [open] and the previous session's range
     * [prevRange]: the first bar among rows [FIRST_ROW] .. min([LAST_ROW], [lastRow]) with a close at least [K] x [prevRange] above
     * [open] (a call) or at least that far below it (a put); null: none (yet), or the inputs unknown. A bar reads only itself, the
     * open and the previous session: bars after it never change it.
     */
    fun signal(open: Double, prevRange: Double, today: PassedArms.DayBars, lastRow: Int = LAST_ROW): Signal? {
        if (!open.isFinite() || open <= 0 || !prevRange.isFinite() || prevRange <= 0) return null
        val up = open + K * prevRange
        val dn = open - K * prevRange
        for (r in FIRST_ROW..minOf(LAST_ROW, lastRow)) {
            val c = today.c[r]
            if (!c.isFinite() || c <= 0) continue
            if (c >= up) return Signal(1, r, c, up)
            if (c <= dn) return Signal(-1, r, c, dn)
        }
        return null
    }

    /** A buy at minute row [nowRow] for the signal at bar [signalRow] goes only inside the research's fill window (rows t + 1 .. t + 3). */
    fun mayFill(signalRow: Int, nowRow: Int): Boolean = nowRow in (signalRow + 1)..(signalRow + FILL_MINUTES)

    /** The index exit on a finished 1-minute [close]: a call's ([side] +1) at or under today's [open], a put's at or over it. */
    fun indexExit(side: Int, open: Double, close: Double): Boolean {
        if (!open.isFinite() || open <= 0 || !close.isFinite() || close <= 0) return false
        return if (side > 0) close <= open else close >= open
    }

    /**
     * The first finished bar after the signal bar [signalRow] (rows signalRow + 1 .. [lastRow]) whose close is back through [open]
     * ([indexExit]); null: none. The research sold at the next minute's open (the trigger is the close).
     */
    fun indexExitRow(side: Int, open: Double, today: PassedArms.DayBars, signalRow: Int, lastRow: Int): Int? {
        for (r in (signalRow + 1)..minOf(lastRow, PassedArms.Session.N - 1)) if (indexExit(side, open, today.c[r])) return r
        return null
    }

    /** The premium stop for a fill at [fill]: 70% of it, down to the 0.05 tick (never under one tick). */
    fun premiumStop(fill: Double): Double = maxOf(0.05, NtfyRules.round2(NtfyRules.tickDown(fill * (1 - STOP_FRAC))))

    /** The option at [price] is at or under the premium stop of a fill at [fill] (no price: not judged). */
    fun premiumStopHit(fill: Double, price: Double?): Boolean =
        price != null && price.isFinite() && price > 0 && fill.isFinite() && fill > 0 && price <= premiumStop(fill) + 1e-9

    /** The ATM strike at the signal bar's [close]: the index's step (NIFTY 50, SENSEX 100), rounded half to even (numpy's round). */
    fun strike(underlying: String, close: Double): Int {
        val st = PassedArms.step(underlying)
        return (Math.rint(close / st) * st).toInt()
    }

    /** The index's own weekly-expiry day by its [listed] expiries: no trade then. */
    fun expiryDay(today: LocalDate, listed: Collection<LocalDate>): Boolean = HeroRules.isExpiryDay(today, listed)

    /** The contract's expiry: the nearest listed on or after [today]; null on the index's own expiry day (no trade) or with none listed. */
    fun expiry(today: LocalDate, listed: Collection<LocalDate>): LocalDate? {
        if (expiryDay(today, listed)) return null
        return NtfyRules.expiryFor(listed, today, com.optionslab.engine.signals.NtfyParser.Expiry.Nearest)
    }

    /**
     * R218's account rules for this arm at a signal whose fill would be at row [fillRow]: [openNow] trades still open, [lastExitRow]
     * the exit minute of the latest trade closed today (null: none), [entriesToday] entries so far and [realisedToday] today's
     * realised result in rupees after charges. Null: it may enter; else why not (the research's order: the day's count, its stop,
     * then one at a time).
     */
    fun accountRefusal(openNow: Int, lastExitRow: Int?, entriesToday: Int, realisedToday: Double, fillRow: Int): String? = when {
        entriesToday >= MAX_ENTRIES -> "already $MAX_ENTRIES entries today (R218: at most $MAX_ENTRIES a day)"
        realisedToday.isFinite() && realisedToday <= DAY_STOP + 1e-9 ->
            "today's realised result is −₹${"%,.0f".format(java.util.Locale.ENGLISH, -realisedToday)} (no new entry at −₹2,000 or worse)"
        openNow >= MAX_OPEN -> "another $LABEL trade is still open (one at a time, across both indices)"
        lastExitRow != null && fillRow <= lastExitRow -> "its last trade closed at this minute (one at a time)"
        else -> null
    }
}
