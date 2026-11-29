package com.optionslab.engine.orb

import java.time.LocalDate
import java.util.Locale

/**
 * "R72 Breadth Donchian" (16 Oct 2026, Boss: "Okay add it"): research R72's one pass, C1 "breadth breakout" at its original
 * setting (research/HUNT_R72_CROSS_INDEX.md, research/hunt/r72/APP_SPEC.md; code research/hunt/r72/r72rules.py
 * `breadth_breakout`, M = 4), as a PAPER arm BESIDE the R51 Donchian 20 paper arm ([DonchianArm]): both run, so the two can be
 * compared on the same unseen days. 1 lot, its own book, never live.
 *
 *   signal   the INDICES' own 5-minute bars, read together: on each bar, [DonchianArm.sideAt] for each of NIFTY, BANKNIFTY,
 *            FINNIFTY, MIDCPNIFTY and SENSEX; when at least [MIN_BREADTH] of them break the same way on the same bar (same
 *            date, same bar of the day), every index that broke that way gets the signal (+1 the call, -1 the put); fewer:
 *            nothing, even where Donchian alone would trade. An index with no bar then (missing data, a feed down) counts as
 *            not breaking; the threshold stays 4 (absolute, not a share).
 *   the rest Donchian's, through its own helpers: the 1-ITM strike from the signal bar's close ([PassedArms.itmStrike]), the
 *            09:20-15:10 window ([DonchianArm.inWindow]), the 2-minute fill slack ([DonchianArm.mayFill]), one position a side
 *            and 2 entries a side a day per index in THIS arm's own book ([DonchianArm.mayTake]), never on the index's own
 *            expiry day, 1 lot; exits [EXITS] (Donchian's, with the 30-60-100 lock and L25 when the book has them on, as the
 *            Donchian paper arm runs today).
 *   forward  [PassedArms.ForwardBar], as Donchian.
 *
 * Not a new edge: 77% of its research trades were Donchian's own (a filter). Pure: no clock, no network, no storage, no orders.
 */
object BreadthDonchianArm {
    const val SOURCE = "r72_breadth_donchian"
    const val LABEL = "R72 Breadth Donchian"
    const val RESEARCH_ID = "R72 (C1, breadth 4 of 5)"
    val ARM = Arm(SOURCE, LABEL, paperOnly = true)
    val UNDERLYINGS = DonchianArm.UNDERLYINGS
    /** Reported apart like Donchian, so the two records compare index for index. */
    const val REPORT_APART = DonchianArm.REPORT_APART
    /** At least this many of the five break the same way on the same bar (research M = 4). */
    const val MIN_BREADTH = 4
    val EXITS = DonchianArm.EXITS

    const val RULES = "On each 5-minute bar: when at least 4 of NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY and SENSEX close above the " +
        "highest high of their previous 20 bars, buy the 1-ITM call of each index that did (below the lowest low: the put); fewer " +
        "than 4: no trade. Next bar's open, 09:20-15:10; stop −15%, +5% once +25%, the 30/60/100 ladder, out after 30 minutes, " +
        "square-off 15:15; one position a side, at most 2 entries a side a day per index; never on the index's own expiry day; " +
        "1 lot; paper only"
    const val RECORD = "Research R72 final test: 1,202 trades, +₹1,71,366 (Donchian on the same days +₹55,439 / +₹81,845 with L25), " +
        "p 0.008, q 0.032; +₹1,37,648 at twice the slippage. Same trades as Donchian 77% of the time: a filter, not a new edge"
    /** Shown with it (the spec's risk line). */
    const val RISK = "Backtest worst day −₹58,613, drawdown ₹1.99 lakh at 1 lot on five indices: beyond the −₹40k account stop; " +
        "paper only"
    /** What R72 found for Donchian's trades that breadth did or did not confirm (final test). */
    const val SPLIT = "in research, Donchian's trades breadth confirmed made +₹1,37,635 (752) and the ones it did not lost −₹55,790 (1,029)"

    /**
     * 1 Nov 2026 (Boss: "Make the change the arms"): research R140's FB-R72-A10 - no new break on a day after a very WIDE day:
     * yesterday's range (high - low) at least [WIDE_CUT] times the average range of the 20 sessions up to yesterday. Frozen at
     * R140's design cut; it cut R72's losing days in all six periods tested, two of them never seen (R143, R144a's fresh year:
     * -Rs 3.15 lakh vs -Rs 3.89 lakh, beat random skipping at p < 0.001). The research measured the ranges from the index's own
     * minutes; here they come from the daily candles (the same session high and low).
     */
    const val WIDE_CUT = 1.3206
    /** The research's average daily range: the 20 sessions up to yesterday, at least 10 of them known. */
    const val WIDE_SESSIONS = 20
    const val WIDE_MIN_SESSIONS = 10
    const val WIDE_RULE = "no new break the day after a very wide day (yesterday's range at least 1.32x the 20-session average; R140 FB-R72-A10)"
    const val WIDE_RECORD = "held in all six periods tested; fresh year Nov 2021 - Nov 2022: losing days −₹3.15 lakh instead of " +
        "−₹3.89 lakh, net −₹53,404 instead of −₹67,223"

    /**
     * Yesterday's range over the average range of the [WIDE_SESSIONS] sessions up to it, from the index's daily candles [daily]
     * (oldest first, sessions before today only). [prevSession]: the session before today; the newest candle must be that day,
     * else (a candle missing, a stale list) null. Null too with fewer than [WIDE_MIN_SESSIONS] known ranges. Pure.
     */
    fun wideRatio(daily: List<Bar>, prevSession: LocalDate?): Double? {
        if (prevSession == null) return null
        val days = daily.filter { it.high.isFinite() && it.low.isFinite() && it.high >= it.low }
            .sortedBy { it.start }.distinctBy { it.start.toLocalDate() }
        val last = days.lastOrNull() ?: return null
        if (last.start.toLocalDate() != prevSession) return null
        val win = days.takeLast(WIDE_SESSIONS)
        if (win.size < WIDE_MIN_SESSIONS) return null
        val adr = win.sumOf { it.high - it.low } / win.size
        if (!(adr > 0)) return null
        return (last.high - last.low) / adr
    }

    /** The wide-day rule skips today's breaks ([wideRatio] at or above [WIDE_CUT]); unknown never skips. */
    fun wideDay(ratio: Double?): Boolean = ratio != null && ratio.isFinite() && ratio >= WIDE_CUT - 1e-12

    /**
     * The breaks on bar [b] of [date] for each index of [seriesByIndex] (the continuous 5-minute series, oldest first): +1, -1,
     * or 0 (no break, or no bar then). Only the five [UNDERLYINGS] count.
     */
    fun sidesAt(seriesByIndex: Map<String, List<PassedArms.Bar5>>, date: LocalDate, b: Int): Map<String, Int> =
        UNDERLYINGS.associateWith { u ->
            val s = seriesByIndex[u].orEmpty()
            val i = s.indexOfLast { it.date == date && it.b == b }
            if (i < 0) 0 else DonchianArm.sideAt(s, i)
        }

    /** The bar's call (+1) or put (-1) breadth, or 0 when fewer than [MIN_BREADTH] break the same way. */
    fun breadth(sides: Map<String, Int>): Int = when {
        sides.values.count { it > 0 } >= MIN_BREADTH -> 1
        sides.values.count { it < 0 } >= MIN_BREADTH -> -1
        else -> 0
    }

    /**
     * Today's signals from the five indices' series ([seriesByIndex]: each index's earlier sessions' 5-minute bars, then
     * [today]'s closed ones): on every bar of [today] whose entry minute is in the window, every index that broke the way at
     * least [MIN_BREADTH] of them did, as a [DonchianArm.Signal] (its strike from that index's bar close). Oldest bar first,
     * then the five in [UNDERLYINGS]' order. The day's caps and the fill window are [DonchianArm.mayTake] / [DonchianArm.mayFill].
     */
    fun signals(seriesByIndex: Map<String, List<PassedArms.Bar5>>, today: LocalDate): List<DonchianArm.Signal> {
        // Each index's side and bar on each of today's bars (one walk per index, the channel being Donchian's own).
        val by = HashMap<Int, MutableMap<String, Pair<Int, PassedArms.Bar5>>>()
        for (u in UNDERLYINGS) {
            val s = seriesByIndex[u] ?: continue
            for (i in s.indices) {
                val bar = s[i]
                if (bar.date != today) continue
                by.getOrPut(bar.b) { HashMap() }[u] = DonchianArm.sideAt(s, i) to bar
            }
        }
        val out = ArrayList<DonchianArm.Signal>()
        for (b in by.keys.sorted()) {
            val row = by.getValue(b)
            val side = breadth(row.mapValues { it.value.first })
            if (side == 0) continue
            for (u in UNDERLYINGS) {
                val (s, bar) = row[u] ?: continue
                if (s != side || !DonchianArm.inWindow(bar.closesAt.toLocalTime())) continue
                out += DonchianArm.Signal(u, side, bar, PassedArms.itmStrike(u, side, bar.close, DonchianArm.MONEY))
            }
        }
        return out
    }

    /**
     * 25 Oct (Boss's decision on the arms audit: keep R72's place under the same-direction cap only when it has a break due, not
     * on every bar): the sides (+1 calls, -1 puts) R72 has a break due on at [now] - one of [signals] inside its fill window
     * ([DonchianArm.mayFill]) that is not decided yet ([decided]: bought, refused or let go) - each with the end of the latest
     * such window. Empty when nothing is due. Pure.
     */
    fun dueSides(signals: List<DonchianArm.Signal>, now: java.time.LocalDateTime, decided: (DonchianArm.Signal) -> Boolean): Map<Int, java.time.LocalDateTime> =
        signals.filter { DonchianArm.mayFill(it, now) && !decided(it) }.groupBy { it.side }
            .mapValues { (_, xs) -> xs.maxOf { it.entryTime.plusMinutes(DonchianArm.FILL_SLACK_MINUTES + 1) } }

    /**
     * Boss's comparison (the point of running both): since [since] (the switch-on day), this arm's closed paper trades
     * ([breadthNets]) next to Donchian's ([donchianNets]), and Donchian's trades that breadth did not confirm ([unconfirmedNets];
     * null: not known yet). Nets after charges, in words. 16 Oct (R73 T7 on R51 only): [stSplit], Donchian's trades split into
     * those taken under its Supertrend filter and those on its plain rules (null: no filtered trade yet and the filter off), so
     * the comparison says which Donchian record it is set against.
     */
    fun comparison(since: LocalDate?, breadthNets: List<Double>, donchianNets: List<Double>, unconfirmedNets: List<Double>?,
                   stSplit: Pair<List<Double>, List<Double>>? = null): String {
        fun side(n: List<Double>) = "${n.size} trade${if (n.size == 1) "" else "s"}, ${rs(n.sum())}"
        val from = since?.let { "since ${it.dayOfMonth} ${it.month.name.lowercase().replaceFirstChar { c -> c.uppercase() }.take(3)}" } ?: "so far"
        return "Breadth Donchian vs Donchian on paper $from: $LABEL ${side(breadthNets)}; ${DonchianArm.LABEL} ${side(donchianNets)}" +
            (unconfirmedNets?.let { "; Donchian's trades breadth did not confirm: ${side(it)}" } ?: "") +
            (stSplit?.let { (f, p) -> "; Donchian's with its Supertrend filter: ${side(f)}, on its plain rules: ${side(p)}" } ?: "") +
            " (after charges; $SPLIT)"
    }

    private fun rs(x: Double) = (if (x < 0) "−₹" else "+₹") + "%,.0f".format(Locale.ENGLISH, kotlin.math.abs(x))

    // ---- 29 Nov 2026 (R195): the opposing-wick check, read by the app's shadow-first switch ([WickAbsorptionGate] in :app) -------------

    /**
     * A breakout bar's opposing wick limit: a call break whose upper wick, or a put break whose lower wick, is 35% or more of the bar's
     * range counts as absorbed. R195 (20 Nov 2024 - 13 Nov 2026, 1 lot, the app's exits): R72 with only this check made Rs 4,16,579 on
     * 2,070 trades against Rs 3,56,892 on 2,315 without it - on the same years the idea was chosen on, so not proof. The app only logs it
     * until Boss's switch is on, and then skips only the live copy (CLAUDE.md: a new live skip starts in shadow; paper stays as it is).
     */
    const val MAX_OPPOSING_WICK = 0.35

    /** The share of [bar]'s high-low range taken by the wick against [side] (+1 call: upper wick; -1 put: lower wick); 0 when flat. Pure. */
    fun opposingWick(bar: PassedArms.Bar5, side: Int): Double {
        if (!bar.open.isFinite() || !bar.high.isFinite() || !bar.low.isFinite() || !bar.close.isFinite()) return 0.0
        val range = bar.high - bar.low
        if (!(range > 0.0)) return 0.0
        val wick = if (side > 0) bar.high - maxOf(bar.open, bar.close) else minOf(bar.open, bar.close) - bar.low
        return (wick / range).coerceIn(0.0, 1.0)
    }

    /** True when [bar] is NOT absorbed for [side]: its opposing wick is under [maxWick]. False for side 0. Pure. */
    fun passesAbsorptionGate(bar: PassedArms.Bar5, side: Int, maxWick: Double = MAX_OPPOSING_WICK): Boolean =
        side != 0 && opposingWick(bar, side) < maxWick - 1e-12
}
