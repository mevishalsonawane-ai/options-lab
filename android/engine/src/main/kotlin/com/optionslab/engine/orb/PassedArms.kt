package com.optionslab.engine.orb

import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.util.Locale
import kotlin.math.abs
import kotlin.math.floor

/**
 * The paper arms whose rules PASSED every research gate (Boss, 15 Oct 2026: "Both" - paper arms for the rules that passed, a
 * shadow Watchlist for the near misses). Under CLAUDE.md's PAPER rule a passed idea may act on paper at once: each arm is
 * switched on once by the update, logged in Autopilot's change timeline as "PAPER_ARM_ON", undone in one tap, shown to Boss,
 * and never carries over to live by itself (these arms have no live path at all). The four:
 *
 *  - [DonchianArm] "R51 Donchian 20" (research R51, R44-donchian20-RT, Amendment A);
 *  - [OovArm] "R52 Open outside value" (research R52, H37-10 grid point g17, Amendment 2), with R57's Solo layer as its stop;
 *  - [Solo2] "Solo 2.0" (research R57, the A2 meta-labeller): Jarvis's own second paper Solo, next to Solo (midday);
 *  - [BreadthDonchianArm] "R72 Breadth Donchian" (research R72 C1, 16 Oct): Donchian's break when at least 4 of the five indices
 *    break together, beside R51 Donchian 20.
 *
 * This file holds what they share: the session's minute grid ([Session], [DayBars]), the 5-minute bars the research built
 * ([bars5]), the strike rule ([step], [itmStrike]), the premium exits as the research's engine ran them ([PremiumExits],
 * [exitOnBars]) and the 40-trade forward bar ([ForwardBar]). Pure: no clock, no network, no storage, no orders.
 */
object PassedArms {
    /** What every row, notice and Jarvis answer of these arms says first. */
    /**
     * 18 Oct (review D6): no longer "paper only" - each arm's paper book is paper, and its live copy (ArmLive) goes by its own Trade
     * live and Shadow switches; the live state itself is said from those switches wherever it is shown.
     */
    const val PASSED = "Passed research (R51/R52/R57/R72) — paper book; its live copy follows its own Trade live and Shadow switches"
    /** Signal source (CLAUDE.md, 14 Oct: stated for every rule). */
    const val SIGNAL_INDEX = "Signal: the index's own bars (the default); the option is only what is bought"

    /** The index's strike step (R51 / R52 / R57 `STEP`): NIFTY 50, BANKNIFTY 100, FINNIFTY 50, MIDCPNIFTY 25, SENSEX 100. */
    fun step(underlying: String): Int = when (underlying) {
        "NIFTY", "FINNIFTY" -> 50
        "MIDCPNIFTY" -> 25
        else -> 100
    }

    /** ATM of [spot] (the nearest strike, half up) and [money] steps in the money: a call below it, a put above ([side] +1 / -1). */
    fun itmStrike(underlying: String, side: Int, spot: Double, money: Int): Int {
        val st = step(underlying)
        return OrbRules.atmStrike(spot, st) - side * money * st
    }

    // ---- the minute grid ------------------------------------------------------------------------------------------------

    /** The NSE / BSE minute grid of the research: row r = 09:15 + r minutes, 375 rows (09:15 .. 15:29). */
    object Session {
        const val N = 375
        val OPEN: LocalTime = LocalTime.of(9, 15)
        fun row(t: LocalTime): Int = t.hour * 60 + t.minute - (OPEN.hour * 60 + OPEN.minute)
        fun row(h: Int, m: Int): Int = row(LocalTime.of(h, m))
        fun time(row: Int): LocalTime = OPEN.plusMinutes(row.toLong())
    }

    /**
     * One session's 1-minute bars on the research's grid (NaN where a minute has no bar). A row counts only when both its open
     * and its close are known (the lake's flag "ok"); its high and low then fall back to the open and close when missing.
     */
    class DayBars(val date: LocalDate, val o: DoubleArray, val h: DoubleArray, val l: DoubleArray, val c: DoubleArray) {
        /** The last row with a bar (-1: none). */
        val lastRow: Int get() { for (r in Session.N - 1 downTo 0) if (!c[r].isNaN()) return r; return -1 }
        /** The number of rows with a bar. */
        val count: Int get() = c.count { !it.isNaN() }
        /** The last finite close at or before [row] (NaN: none). */
        fun closeAtOrBefore(row: Int): Double { for (r in minOf(row, Session.N - 1) downTo 0) if (!c[r].isNaN()) return c[r]; return Double.NaN }
        /** The first finite open (NaN: none). */
        val firstOpen: Double get() = o.firstOrNull { !it.isNaN() } ?: Double.NaN
        /** The session's high, low and last close (NaN when it has no bar). */
        val high: Double get() = h.filter { !it.isNaN() }.maxOrNull() ?: Double.NaN
        val low: Double get() = l.filter { !it.isNaN() }.minOrNull() ?: Double.NaN
        val lastClose: Double get() = closeAtOrBefore(Session.N - 1)

        /** The same day with only the rows up to [row] (the rest NaN): what was known when that minute closed. */
        fun through(row: Int): DayBars {
            fun cut(a: DoubleArray) = DoubleArray(Session.N) { if (it <= row) a[it] else Double.NaN }
            return DayBars(date, cut(o), cut(h), cut(l), cut(c))
        }

        companion object {
            /** [bars] (bar start times; any day) laid on [date]'s grid; a minute seen twice keeps its first bar. */
            fun of(date: LocalDate, bars: List<Bar>): DayBars {
                val o = DoubleArray(Session.N) { Double.NaN }; val h = o.copyOf(); val l = o.copyOf(); val c = o.copyOf()
                val seen = BooleanArray(Session.N)
                for (b in bars) {
                    if (b.start.toLocalDate() != date) continue
                    val r = Session.row(b.start.toLocalTime())
                    if (r !in 0 until Session.N || seen[r]) continue
                    seen[r] = true
                    if (!b.open.isFinite() || !b.close.isFinite() || b.open <= 0 || b.close <= 0) continue
                    o[r] = b.open; c[r] = b.close
                    h[r] = if (b.high.isFinite()) b.high else maxOf(b.open, b.close)
                    l[r] = if (b.low.isFinite()) b.low else minOf(b.open, b.close)
                }
                return DayBars(date, o, h, l, c)
            }
        }
    }

    /** One 5-minute bar of a session: bar [b] covers rows 5b .. 5b + 4 and closes when row 5b + 4 does (at 09:20 + 5b). */
    data class Bar5(val date: LocalDate, val b: Int, val open: Double, val high: Double, val low: Double, val close: Double) {
        /** The minute the bar closes (its next bar's open: where the research filled). */
        val closesAt: LocalDateTime get() = date.atTime(Session.time(5 * b + 5))
        /** The row the research filled at: the open of the minute after the bar (5(b + 1)). */
        val entryRow: Int get() = 5 * (b + 1)
    }

    /**
     * R51's `bars5` (research/hunt/r51/fam_r44.py): the 5-minute bars of [d] whose rows up to [lastRow] are known, each
     * bar with at least one close: open = the open of its first minute with a close, high / low = the extremes of its
     * minutes, close = its last close. A bar is returned only when its last minute is in ([lastRow] >= 5b + 4).
     */
    fun bars5(d: DayBars, lastRow: Int = Session.N - 1): List<Bar5> {
        val out = ArrayList<Bar5>()
        for (b in 0 until Session.N / 5) {
            if (5 * b + 4 > lastRow) break
            val rows = (5 * b until 5 * b + 5).filter { !d.c[it].isNaN() }
            if (rows.isEmpty()) continue
            out += Bar5(d.date, b, d.o[rows.first()], rows.maxOf { d.h[it] }, rows.minOf { d.l[it] }, d.c[rows.last()])
        }
        return out
    }

    // ---- the premium exits (the research engine's order) ----------------------------------------------------------------

    /**
     * Exits on the option's own premium, as R51's engine (research/hunt/r51/engine.py `simulate`) ran them, checked minute by
     * minute in this order: the resting stop / lock on the minute's LOW (the stop first), the limit target on its HIGH, then
     * the time stop at the close of the [tmaxMinutes]-th minute, then the square-off. The lock ([steps]: once the peak is
     * `trigger` above the fill, at least `keep` above it is locked) is set by a minute's high and applies from the next minute.
     * [stop] / [target] are fractions of the fill (0.15 = -15% / +15%); null: none.
     */
    data class PremiumExits(val stop: Double?, val target: Double?, val tmaxMinutes: Int?, val steps: List<Pair<Double, Double>> = emptyList(),
                            val squareOff: LocalTime,
                            /** 1 Nov 2026 (R142 NP5-52, Boss: "Make the change the arms"): sold early when the trade makes no progress; null: none. */
                            val noProgress: NoProgress? = null,
                            /**
                             * 15 Nov 2026 ([StepTrail], Boss's exception, failed gates): the breakeven rule for a contract of this lot
                             * size - the breakeven once the option is 10% up (the arm's own [stop] stays: the rule sets no entry stop); null: none.
                             */
                            val stepTrail: StepTrailOn? = null,
                            /**
                             * 1 Dec 2026 ([R52StepLock], Boss's exception, failed gates): a rupee step lock on the trade's own quantity
                             * (R207's `rs_arm` / `rs_step`); null: none.
                             */
                            val rsLock: RsLock? = null)

    /**
     * 1 Dec 2026 ([R52StepLock]): R207's rupee step lock (research/hunt/r207_r52_winrate65/r207sim.py, its `rs_arm` / `rs_step` branch).
     * Once the best price is worth [arm] rupees GROSS on [qty] ((best - fill) x qty), the stop rises to the fill plus ([arm] - [step]) / qty,
     * then [step] / qty more for each further [step] rupees of gross gain; no charges. The research measures it from its raw fill E (the
     * minute's open); the app from the trade's own fill (the paper fill, or the live copy's), which includes the entry slippage - so in the
     * app it arms slightly later and sits slightly higher, by that slippage.
     */
    data class RsLock(val arm: Double, val step: Double, val qty: Int) {
        /** The lock for a trade filled at [entry] whose best price so far is [peak]; null: not earned yet (or nothing to tell). */
        fun level(entry: Double, peak: Double): Double? {
            if (!(entry > 0) || !peak.isFinite() || qty <= 0 || !(arm > 0) || !(step > 0)) return null
            val gr = (peak - entry) * qty
            if (gr < arm - 1e-9) return null
            val k = floor((gr - arm) / step + 1e-9)
            return entry + (arm - step + k * step) / qty
        }
    }

    /** 15 Nov: the stop rule on a trade: its contract's [lot] size and [tick] ([StepTrail]). */
    data class StepTrailOn(val lot: Int, val tick: Double = StepTrail.TICK,
                           /** 16 Nov (fourth version): the lock the trade entered with on top of the breakeven (null: V4 alone). */
                           val lock: StepTrail.Lock? = null,
                           /** 16 Nov: the trade's ENTRY quantity, for the lock's per-lot rupees (lots = qty / [lot]). */
                           val qty: Int = lot)

    /**
     * R142's "no progress" exit (research/HUNT_R142_BAD_BREAK_NO_PROGRESS.md, NP5-52; held in all six periods tested, R143 and
     * R144a's fresh year): when the option's minute HIGHS of the first [minutes] minutes from the entry minute never reached the
     * fill x (1 + [gain]), the trade is sold at the close of the last of those minutes (the next minute's open in the research).
     * Judged only when every one of those minutes is known; a missing minute never sells (an unseen high may have reached it).
     */
    data class NoProgress(val minutes: Int, val gain: Double)

    /**
     * R64's 30-60-100 profit lock (16 Oct 2026, Boss's choice: "All three"; research/HUNT_R64_LOCK_30_60_100.md, variant A4): once the premium
     * has traded +30% above the fill the stop rises to breakeven (a NaN keep: the fill plus the round-trip charges, [exitOnBars]'s
     * `breakeven`), at +60% it locks +30%, at +100% +60%. Locks only rise.
     */
    val LOCK_306100: List<Pair<Double, Double>> = listOf(0.30 to Double.NaN, 0.60 to 0.30, 1.00 to 0.60)

    /**
     * R64's A4 on an arm's exits [x]: its own stop, time exit and square-off, no fixed target (it would sell before the lock could
     * act), and [LOCK_306100] in place of any lock it had. Passed every R64 gate on R51, R52 and Solo 2.0; PAPER only.
     */
    fun withLock(x: PremiumExits): PremiumExits = x.copy(target = null, steps = LOCK_306100)

    /**
     * R66's L25 (16 Oct 2026, Boss's choice after R65 - R69: "Select the best"; research/HUNT_R66_LOCK_AT_25.md): [LOCK_306100] with
     * one step more before it - once the premium has traded +25% above the fill, at least +5% is locked (entry x 1.05). The other
     * steps stay; locks only rise, so after +25% the stop never drops below +5%, even at the +30% breakeven step. A small, not
     * proven, improvement (final +Rs 5,396 over 2,202 trades; design +Rs 8,042): Boss's choice, PAPER only.
     */
    val LOCK_L25: List<Pair<Double, Double>> = listOf(0.25 to 0.05) + LOCK_306100

    /** [withLock] with R66's L25 step when [l25] (a trade keeps the ladder it entered with). */
    fun withLock(x: PremiumExits, l25: Boolean): PremiumExits = x.copy(target = null, steps = if (l25) LOCK_L25 else LOCK_306100)

    enum class ExitKind(val why: String) { STOP("stop"), LOCK("lock"), TARGET("target"), TIME("time"), SQUARE_OFF("squareoff"),
        /** 1 Nov: [NoProgress]'s early exit. */
        NO_PROGRESS("no_progress"),
        /** 15 Nov ([StepTrail]): the first version's ₹500 entry stop (no longer produced since V4: the rule sets no entry stop). */
        STEP_STOP(StepTrail.WHY_STOP),
        /** 15 Nov ([StepTrail]): a stop the breakeven rule raised. */
        STEP_TRAIL(StepTrail.WHY_TRAIL),
        /** 16 Nov ([StepTrail.Lock.L500]): a stop the ₹500 step lock raised. */
        STEP_LOCK(StepTrail.WHY_LOCK) }

    /** An exit decided: why, and the price the research would have booked it at (a stop's level or a gap's open; the target). */
    data class Exit(val kind: ExitKind, val at: LocalDateTime, val price: Double)

    /** The walk's state for an open position: its best price so far and the level its lock holds (null: no lock yet). */
    data class Walk(val exit: Exit?, val peak: Double, val lock: Double?,
                    /** 16 Nov (review): the lock of the arm's OWN exits alone (R64's ladder), without [StepTrail]'s levels (null: none). */
                    val ownLock: Double? = null)

    private const val EPS = 1e-9

    /** The stop's level for a fill at [entry] (null: none). */
    fun stopLevel(entry: Double, x: PremiumExits): Double? = x.stop?.let { entry * (1 - it) }
    /** The target's level for a fill at [entry] (null: none). */
    fun targetLevel(entry: Double, x: PremiumExits): Double? = x.target?.let { entry * (1 + it) }

    /** 15 Nov ([StepTrail]): the stop at the entry that applies - the arm's own ([stopLevel]); the rule sets none since V4 ([StepTrail.stopLevel]), kept tighter-only. */
    fun effectiveStop(entry: Double, x: PremiumExits): Double? =
        StepTrail.tighterStop(stopLevel(entry, x), x.stepTrail?.let { StepTrail.stopLevel(entry, it.lot, it.tick) })

    /** The minute the time stop sells at: [tmaxMinutes] after the entry minute (the close of its last allowed minute). */
    fun timeExitAt(entryMinute: LocalDateTime, x: PremiumExits): LocalDateTime? = x.tmaxMinutes?.let { entryMinute.plusMinutes(it.toLong()) }

    /**
     * The exit of a position filled at [entry] in the minute starting [entryMinute], from the option's closed 1-minute [bars]
     * (bar start times; read from the entry minute on), then [ltp] (the price now, null: none) at [now]. Read from the bars
     * alone (plus the price now), so a restart in the middle of a trade finds the same answer.
     */
    fun exitOnBars(entry: Double, entryMinute: LocalDateTime, bars: List<Bar>, ltp: Double?, now: LocalDateTime, x: PremiumExits,
                   /** A lock level an earlier look saw earned by that time (it holds for the bars starting then or later, and now). */
                   known: Pair<LocalDateTime, Double>? = null,
                   /** The price a NaN-keep step locks (breakeven: the fill plus the round-trip charges); null: the fill + [ProfitLock.FALLBACK_COST_PCT]. */
                   breakeven: Double? = null,
                   /** 16 Nov: the arm's OWN lock (without [StepTrail]'s levels) an earlier look saw earned, for [Walk.ownLock]. */
                   knownOwn: Pair<LocalDateTime, Double>? = null,
                   /**
                    * 20 Nov 2026 (audit B5, item 6: the locks stalled on stale candles): the highest price the option traded after its entry
                    * that the caller knows now apart from [bars] (the stream's kept ticks, else a fresher candle read, or the price now). Null
                    * (the default, and the research): the closed minutes' highs alone, as before. It only raises the best the locks are worked
                    * out from (the same levels, [steps] and [StepTrail]); it never lowers a level, sets a target or sells by itself.
                    */
                   high: Double? = null): Walk {
        if (!(entry > 0)) return Walk(null, entry, null)
        // 16 Oct: a lock seen before this trade's entry minute belongs to an earlier trade on the same option (a re-entry):
        // never this one's.
        val known = known?.takeIf { !it.first.isBefore(entryMinute) }
        // 15 Nov ([StepTrail], V4): the arm's own stop stays (the rule sets no entry stop), and the rule's breakeven is kept with the lock
        // (it only rises, applies from the next minute and is remembered across a restart as the lock is, [known]). Judged from the minute
        // AFTER the entry minute on, and on the price now: the entry minute's high may come from before the fill.
        val own = stopLevel(entry, x)
        val st = x.stepTrail
        // 16 Nov: the trade's lock levels, built once for this walk (each level worked out once, [StepTrail.Ladder]); null: V4 alone.
        val ladder = st?.lock?.let { StepTrail.ladder(entry, st.lot, st.qty, it, st.tick) }
        val stop = own
        var stepPeak = entry
        // 1 Dec 2026 (review): the best price the rupee step lock ([PremiumExits.rsLock]) is earned from - as [stepPeak], only the minutes
        // after the entry minute (that minute's high may have printed before a mid-minute fill), unless the fill IS the entry minute's open
        // (then all of that minute traded after it, as in the research, which fills at the open).
        var rsPeak = entry
        // The exit kind of a stop at the stops [stopB] with [lock] earned: the rule's breakeven, the lock, or the arm's own stop.
        fun kindOf(stopB: Double?, lk: Double?): ExitKind = when {
            lk != null && lk >= (stopB ?: -1.0) ->
                // (Named the step lock only for a step the best since the entry minute reached. A lock remembered from an earlier look
                // ([known]) was earned by a best this walk may no longer see (a restart, a short read): its best is not known.)
                when (if (st != null) StepTrail.whyAt(lk, entry, st.lot, st.tick, ladder,
                        stepPeak.takeIf { known == null || kotlin.math.abs(lk - known.second) > 1e-9 }) else null) {
                    StepTrail.WHY_TRAIL -> ExitKind.STEP_TRAIL
                    StepTrail.WHY_LOCK -> ExitKind.STEP_LOCK
                    else -> ExitKind.LOCK
                }
            else -> ExitKind.STOP
        }
        val tgt = targetLevel(entry, x)
        val tend = x.tmaxMinutes?.let { entryMinute.plusMinutes((it - 1).toLong()) }
        // 1 Nov (NP5-52): the last minute the no-progress exit judges, and the level the highs must reach by then.
        val npEnd = x.noProgress?.let { entryMinute.plusMinutes((it.minutes - 1).toLong()) }
        val npLevel = x.noProgress?.let { entry * (1 + it.gain) }
        val npMinutes = x.noProgress?.minutes ?: 0
        val sq = entryMinute.toLocalDate().atTime(x.squareOff)
        var peak = entry
        var lock: Double? = null
        // 16 Nov: the arm's own lock alone (R64's ladder), for a rule trade's live copy ([Walk.ownLock]); null: none earned.
        val knownOwnHere = knownOwn?.takeIf { !it.first.isBefore(entryMinute) }
        var ownLock: Double? = null
        val done = bars.filter { !it.start.isBefore(entryMinute) && !it.start.plusMinutes(1).isAfter(now) && it.start.isBefore(sq) }
            .sortedBy { it.start }.distinctBy { it.start }
        var npSeen = 0
        var npHigh = Double.NEGATIVE_INFINITY
        for (b in done) {
            if (!b.low.isFinite() || !b.high.isFinite()) continue
            known?.let { (at, lv) -> if (!b.start.isBefore(at) && (lock == null || lv > lock!!)) lock = lv }
            knownOwnHere?.let { (at, lv) -> if (!b.start.isBefore(at) && (ownLock == null || lv > ownLock!!)) ownLock = lv }
            val first = b.start == entryMinute
            val stopB = if (first) own else stop
            val lv = maxOf(stopB ?: -1.0, lock ?: -1.0)
            if (lv > 0 && b.low <= lv + EPS) {
                val px = if (b.open.isFinite() && b.open < lv) b.open else lv
                return Walk(Exit(kindOf(stopB, lock), b.start, px), peak, lock, ownLock)
            }
            if (tgt != null && b.high >= tgt - EPS) return Walk(Exit(ExitKind.TARGET, b.start, tgt), peak, lock, ownLock)
            if (b.high > peak) peak = b.high
            val g = peak / entry - 1
            for ((trig, keep) in x.steps) if (g >= trig - 1e-12) {
                val l = if (keep.isNaN()) breakeven ?: (entry * (1 + ProfitLock.FALLBACK_COST_PCT / 100)) else entry * (1 + keep)
                if (lock == null || l > lock) lock = l
                if (ownLock == null || l > ownLock!!) ownLock = l
            }
            // 1 Dec 2026 ([R52StepLock]): R207's rupee step lock, from the best high, acting from the next minute (as the steps).
            if (x.rsLock != null && (!first || (b.open.isFinite() && abs(b.open - entry) < EPS)) && b.high > rsPeak) {
                rsPeak = b.high
                x.rsLock.level(entry, rsPeak)?.let { l ->
                    if (lock == null || l > lock!!) lock = l
                    if (ownLock == null || l > ownLock!!) ownLock = l
                }
            }
            // 15 Nov ([StepTrail]): the breakeven from the best high after the entry minute, from the next minute on (as the lock).
            // 16 Nov (review): worked out only when the high is a new best (the level depends on the best alone).
            if (st != null && !first && b.high > stepPeak) {
                stepPeak = b.high
                StepTrail.trailLevel(entry, st.lot, stepPeak, st.tick, ladder)?.let { if (lock == null || it > lock!!) lock = it }
            }
            if (npEnd != null && npLevel != null && !b.start.isAfter(npEnd)) {
                npSeen++
                if (b.high > npHigh) npHigh = b.high
                // Every minute of the window seen and none reached the level: out at this minute's close (the research's next open).
                if (b.start == npEnd && npSeen == npMinutes && npHigh < npLevel - EPS && b.close.isFinite())
                    return Walk(Exit(ExitKind.NO_PROGRESS, b.start.plusMinutes(1), b.close), peak, lock, ownLock)
            }
            if (tend != null && b.start == tend) return Walk(Exit(ExitKind.TIME, b.start.plusMinutes(1), b.close), peak, lock, ownLock)
        }
        // 20 Nov 2026 (audit B5, item 6): a best the closed minutes do not show yet (they stopped coming, or lag) raises the locks now, by
        // the same levels as a minute's high would ([high]; null: as before). Only after the entry minute's own exits were judged.
        if (high != null && high.isFinite() && high > 0) {
            if (high > peak) {
                peak = high
                val g = peak / entry - 1
                for ((trig, keep) in x.steps) if (g >= trig - 1e-12) {
                    val l = if (keep.isNaN()) breakeven ?: (entry * (1 + ProfitLock.FALLBACK_COST_PCT / 100)) else entry * (1 + keep)
                    if (lock == null || l > lock!!) lock = l
                    if (ownLock == null || l > ownLock!!) ownLock = l
                }
            }
            if (x.rsLock != null && high > rsPeak) {
                rsPeak = high
                x.rsLock.level(entry, rsPeak)?.let { l ->
                    if (lock == null || l > lock!!) lock = l
                    if (ownLock == null || l > ownLock!!) ownLock = l
                }
            }
            if (st != null && high > stepPeak) {
                stepPeak = high
                StepTrail.trailLevel(entry, st.lot, stepPeak, st.tick, ladder)?.let { if (lock == null || it > lock!!) lock = it }
            }
        }
        // Between bars: the price now against the same levels (and a lock seen earned before), then the clock.
        known?.let { (_, lv) -> if (lock == null || lv > lock!!) lock = lv }
        knownOwnHere?.let { (_, lv) -> if (ownLock == null || lv > ownLock!!) ownLock = lv }
        val lv = maxOf(stop ?: -1.0, lock ?: -1.0)
        if (ltp != null && ltp > 0) {
            if (lv > 0 && ltp <= lv + EPS) return Walk(Exit(kindOf(stop, lock), now,
                restingPx(lv, ltp, done.lastOrNull(), entry, entryMinute, now)), peak, lock, ownLock)
            if (tgt != null && ltp >= tgt - EPS) return Walk(Exit(ExitKind.TARGET, now, tgt), peak, lock, ownLock)
        }
        val last = ltp ?: done.lastOrNull()?.close ?: entry
        tend?.let { if (!now.isBefore(it.plusMinutes(1))) return Walk(Exit(ExitKind.TIME, now, last), peak, lock, ownLock) }
        if (!now.isBefore(sq)) return Walk(Exit(ExitKind.SQUARE_OFF, now, last), peak, lock, ownLock)
        return Walk(null, peak, lock, ownLock)
    }

    /**
     * 26 Oct (R105 lead 4: on 21 Oct BANKNIFTY's +5% lock was 471.3 and the look that found the price under it sold at 464.1,
     * Rs 216 below): where a stop or lock level [lv] that the price now ([ltp]) is under would have filled as a resting order -
     * the research's fill ([exitOnBars]'s closed-minute rule: the level, or the minute's open when it opened under it). The
     * current minute's open is taken as the last closed minute's close ([last]; the entry itself in the entry minute): the
     * level when that was above it, that close when it was already under (a lock raised on that very minute). Only while the
     * minutes are known up to the one just ended (or, in the entry minute, the fill itself); otherwise a minute in between is
     * unseen (it may have gapped through) and the price now is used, as before (never better than what can be told). Pure.
     */
    internal fun restingPx(lv: Double, ltp: Double, last: Bar?, entry: Double, entryMinute: LocalDateTime, now: LocalDateTime): Double {
        val minute = now.withSecond(0).withNano(0)
        val seen: Double? = when {
            last != null && last.start == minute.minusMinutes(1) && last.close.isFinite() -> last.close
            last == null && entryMinute == minute -> entry
            else -> null
        }
        return if (seen == null) ltp else minOf(lv, seen)
    }

    /** A target is booked at the target at most (a gap through it never counts as better: the research's limit fill). */
    fun booked(kind: ExitKind, fill: Double, target: Double?): Double = if (kind == ExitKind.TARGET && target != null) minOf(fill, target) else fill

    /**
     * 20 Oct, review: a STOP or LOCK the walk found on a closed minute (a wick through the stop that recovered by the next look)
     * is booked at the walk's own price ([walk]: the stop's level, or the minute's open on a gap through it) when the later
     * market fill is better - never flattered above what the research books. A target stays at the target at most; any other
     * exit, or no walk price, is the fill.
     * 26 Oct (R105 lead 4, paper mirrors the research fill): a worse market fill is no longer booked as it came - a stop or lock
     * the walk decided is booked at the walk's price either way, as a resting order at the level would have filled (the
     * research's fill; [restingPx] between minutes). The paper account's own fill is kept beside it by the caller.
     */
    fun booked(kind: ExitKind, fill: Double, target: Double?, walk: Double?): Double = when {
        kind == ExitKind.TARGET -> booked(kind, fill, target)
        // 16 Nov (review): the step lock's stop is padded for the stop sale's slippage (R186's stop_price); it is booked where R186 books
        // that sale ([StepTrail.stopFill]: 0.999 of the walk's price less the half-spread ticks), never at the padded stop itself.
        kind == ExitKind.STEP_LOCK && walk != null && walk.isFinite() && walk > 0 -> StepTrail.stopFill(walk)
        (kind == ExitKind.STOP || kind == ExitKind.LOCK || kind == ExitKind.STEP_TRAIL || kind == ExitKind.STEP_LOCK) && walk != null && walk.isFinite() && walk > 0 -> walk
        else -> fill
    }

    // ---- the 40-trade forward bar (R51 and R52) ---------------------------------------------------------------------------

    /**
     * The bar set in advance for the two rule arms (R51's write-up: "review after 40 paper trades; stop it if net < 0 or below
     * the cost of twice the spread"): judged ONCE, when the record reaches [TRADES] closed paper trades. It fails when the net
     * after charges is below 0, or below the spread and slippage those trades paid (so at twice the spread it would lose).
     * A failed bar switches the arm off by itself (that only lowers risk; Boss switches it back on). After Boss switches it
     * back on ([base] at or past [TRADES]) the bar is not judged again.
     */
    object ForwardBar {
        const val TRADES = 40

        enum class Verdict { RUNNING, PASSED, FAILED_NET, FAILED_SPREAD }

        /**
         * The record: closed [trades], [net] after charges, the [spread] (and slippage) they paid, [wins] - and what the bar
         * judged: the first 40 trades' net ([judgedNet]) and spread ([judgedSpread]).
         */
        data class Check(val verdict: Verdict, val trades: Int, val net: Double, val spread: Double, val wins: Int,
                         val judgedNet: Double = 0.0, val judgedSpread: Double = 0.0) {
            /** The net had the spread and slippage been twice what they were. */
            val netAtTwiceSpread: Double get() = net - spread
        }

        /**
         * [nets] (after charges) and [spreads] (each trade's spread and slippage, rupees) of the closed trades, oldest first. The
         * verdict is on the FIRST 40 trades only, so it is the same whenever it is read after them (judged once, as set).
         */
        fun judge(nets: List<Double>, spreads: List<Double>, base: Int = 0): Check {
            val n = nets.size
            val net = nets.sum()
            val sp = spreads.take(n).sum()
            val jn = nets.take(TRADES).sum()
            val js = spreads.take(minOf(n, TRADES)).sum()
            val v = when {
                n < TRADES || base >= TRADES -> Verdict.RUNNING
                jn < 0 -> Verdict.FAILED_NET
                jn - js < 0 -> Verdict.FAILED_SPREAD
                else -> Verdict.PASSED
            }
            return Check(v, n, net, sp, nets.count { it > 0 }, jn, js)
        }

        fun switchOff(v: Verdict): Boolean = v == Verdict.FAILED_NET || v == Verdict.FAILED_SPREAD

        /** The forward-test line: "x of 40", net, the spread paid. */
        fun line(c: Check): String =
            "Forward test: ${minOf(c.trades, TRADES)} of $TRADES paper trades" + (if (c.trades > TRADES) " (${c.trades} in all)" else "") +
                ", net ${rs(c.net)} after charges, at twice the spread ${rs(c.netAtTwiceSpread)}"

        /** The bar in words, for each row. */
        const val BAR = "The bar (set in advance): at 40 paper trades it switches itself off if the net is below ₹0 or below the cost " +
            "of twice the spread; switching it back on is your choice"
    }

    /** The spread and slippage a round trip paid, rupees: the fills against the prices seen when each order went in. */
    fun spreadPaid(qty: Int, entryFill: Double, entryRef: Double?, exitFill: Double, exitRef: Double?, halfSpread: Double): Double {
        val inn = entryRef?.takeIf { it > 0 }?.let { entryFill - it } ?: (entryFill * halfSpread)
        val out = exitRef?.takeIf { it > 0 }?.let { it - exitFill } ?: (exitFill * halfSpread)
        return maxOf(0.0, inn) * qty + maxOf(0.0, out) * qty
    }

    fun rs(x: Double): String = (if (x < 0) "−₹" else "₹") + String.format(Locale.ENGLISH, "%,.0f", abs(x))

    /** Rounded down to the 0.05 tick (a limit that never pays more than meant). */
    fun floorTick(x: Double): Double = Math.round(floor(x / 0.05 + 1e-6) * 0.05 * 100) / 100.0
}
