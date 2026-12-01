package com.optionslab.engine.orb

import java.time.DayOfWeek
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.temporal.ChronoUnit
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.ln
import kotlin.math.sqrt

/**
 * "Liquidity K75: lock 750/250 + options-data gate + score skip, 1 lot" (Boss, 1 Dec 2026: "Highest win rate, 1 lot use this"; failed gates,
 * Boss's exception): research R213's C row C-K75-FK-SLR-1lot-rw on Liquidity 15+5's NEW signals - every book and index Liquidity trades, paper
 * and live - decided while its Bot settings switch is on (off by default; a trade keeps the exit it entered with).
 *
 *   gate   R199's fk_semi30 ([fkSemi30]): the index's directional semi-volatility over its last 30 one-minute returns (at least 15) up to the
 *          signal bar's last minute, annualised, over max(1, the ATM IV at that minute). Below [GATE] (T3's training threshold, frozen in
 *          research/hunt/r213_liq_enhance/C/frozen_rules.json) the signal is refused. Missing (under 15 returns today, an ATM IV that cannot
 *          be worked out): taken, as the research took a missing fk_semi30. (The app decides only once the option's own minute is in, or a
 *          failed read is a failure, never missing data: the Liquidity arm waits within the fill window, then refuses.)
 *   skip   L's L_skip_lr_r15_app ([LiqK75Model]): a standardised logistic regression on 56 inputs, trained on the app's own Liquidity trades
 *          before T3's cut-off (23 Jun 2026; label: the 1-ITM option up 15 minutes after the entry, net of 2x costs), T3's fit and its cut
 *          [LiqK75Model.CUT]. A score under the cut is refused; an unscored signal is taken, as the research took one. The phone cannot
 *          compute 7 of the 56 inputs (the other indices' and arms' signals, [APP_MISSING]); each takes its training median, as the research
 *          filled a missing cell - research/hunt/r213_liq_enhance/Y measured what that and the phone's own IV cost ([PHONE_RECORD]).
 *   walk   both act BEFORE Liquidity's walk (the research's "rw"): a refused signal holds nothing, so its book is free for the next signal,
 *          exactly as the app's own Liquidity refusals (the fresh-bar check, the opposing-wick filter) already leave it.
 *   exit   R207's rupee step lock ([PassedArms.RsLock]) at [ARM] / [STEP] rupees a LOT, gross over the fill: once the best price is worth
 *          +Rs 750 a lot the stop rises to +Rs 500 a lot (ARM - STEP), then Rs 250 a lot more for each further Rs 250 a lot (it stays Rs 250
 *          under each step: +Rs 1,000 locks +Rs 750, +Rs 1,250 locks +Rs 1,000, ...). From the best price after the fill, acting from the next
 *          look, never down; resting at Zerodha and modified up. No target; out [TMAX] minutes after the fill minute (that minute's close);
 *          the 1-ITM strike, as Liquidity buys; the square-offs as Liquidity's.
 *   stop   the research had NONE (its -40% neighbour priced the same: no trade reached it in 30 minutes). A position must never be naked at
 *          Zerodha, so the app's disaster stop for live copies ([LiveMirror.DISASTER_PCT], -80% of the fill) rests from the entry, paper and
 *          live alike ([STOP_RECORD]).
 *   size   always 1 lot ([LOTS]), whatever Liquidity's lots setting says (never more than it: its least is 1).
 *   not on it  Liquidity's -15% stop, its index stop, next-level target, failed-break and new-liquidity exits, its 20-minute time stop,
 *          Boss's exit rule V4 / V5 (StepTrail), Boss's paper trail and breakeven.
 *
 * Research: R213 (research/hunt/r213_liq_enhance, branch research/r196-pr19-reproduce; C/summary.md, C/registry.csv,
 * research/experiments/entries/r213-liq-enhance.yaml) - [RECORD]. It FAILED the research gates: [STATUS].
 * Signal source: the index (Liquidity's sweep / reclaim; the gate's semi-volatility and most model inputs read the index); the options data
 * (ATM IV, OI, volume) is context around that signal only; the stop and lock are on the option's premium. Pure: no clock, no I/O.
 */
object LiqK75 {
    const val STATUS = "failed gates, Boss's exception"
    /** Bot settings' switch. */
    const val SWITCH = "Liquidity K75: lock 750/250 + options-data gate + score skip, 1 lot (failed gates, Boss's exception, 1 Dec)"
    /** How the trades and rows name it. */
    const val LABEL = "Liquidity K75 lock 750/250 + options-data gate + score skip, 1 lot ($STATUS)"
    /** The diagnostics' name: no rupee sign and no grouped figure (the uploaded diagnostics hide every rupee figure). */
    const val DIAG = "Liquidity K75 lock 750/250 + options-data gate + score skip, 1 lot (failed gates, Boss's exception)"
    /** The exit reason a sale at its step lock is booked with - its own word, never V5's, R51 V3's or the R72 combo's. */
    const val WHY_LOCK = "Liquidity K75 step lock"
    /** The exit reason of its 30-minute time exit. */
    const val WHY_TIME = "Liquidity K75 30-minute exit"
    /** The exit reason of a sale at its resting -80% disaster stop. */
    const val WHY_STOP = "Liquidity K75 disaster stop"

    /** [why] as a fill card or a line shows it: one of its own words with its [STATUS]; null for any other reason. */
    fun whyWords(why: String?): String? = if (why == WHY_LOCK || why == WHY_TIME || why == WHY_STOP) "$why ($STATUS)" else null

    /** Always 1 lot (Boss: "1 lot"). */
    const val LOTS = 1
    /** The gross rupees a LOT at which the lock starts, and its step. */
    const val ARM = 750.0
    const val STEP = 250.0
    /** Out this many minutes after the fill minute (the fill minute counted), at that minute's close. */
    const val TMAX = 30
    /** The resting disaster stop, a fraction of the fill: the app's own for live copies ([LiveMirror.DISASTER_PCT]); the research had none. */
    val DISASTER_STOP: Double = LiveMirror.DISASTER_PCT
    /** The gate: fk_semi30 at or above this is taken (T3's training threshold, C/frozen_rules.json). */
    const val GATE = 0.8127798311860422
    /** The inputs the phone cannot compute (the other indices' Liquidity signals, R72's breaks, the other book's signals): median-filled. */
    val APP_MISSING = listOf("breadth5", "breadth15", "liq_prior_same", "liq_prior_opp", "r72_same30", "r72_opp30", "other_book_same_side")

    const val RULE = "Liquidity 15+5's new signals (every book): refused when the index's directional semi-volatility of the last 30 minutes over " +
        "the ATM implied volatility is under 0.8128 (unknown: taken), or when R213's score of the trade is under 0.3712 (unscored: taken); a " +
        "refused signal holds nothing, so its book takes the next one; 1 lot always (your Liquidity lots setting is not used for these " +
        "trades); once the best price is +₹750 a lot (gross) above the fill the stop rises to +₹500 a lot, then ₹250 a lot more for each " +
        "further ₹250 a lot; no rule stop (the research had none): only a −80% disaster stop rests at Zerodha; no target; out 30 minutes " +
        "after the fill; Liquidity's −15% stop, index exits, 20-minute exit and V4 / V5 are off for these trades; paper and live"
    const val RECORD = "R213 C (C-K75-FK-SLR-1lot-rw), 1 lot, 2x costs, Apr 2025 - 13 Nov 2026, re-walked: 591 trades, 74.6% won (T1 78.0% / " +
        "T2 69.4% / T3 75.3%), +₹1,96,136 (T1 ₹87,789 / T2 ₹66,650 / T3 ₹41,697), max drawdown ₹24,237, against Liquidity today's ₹1,24,347 " +
        "(1,072 trades, 47.5%) - its gain is all in T1 and T2: on T3 ₹41,697 against Liquidity's ₹41,657, on T2 ₹66,650 against -₹3,036; its wins are small - payoff 0.63, so it needs about 61-63% wins to break even (C's -nr row: payoff 0.60, 62.5%). " +
        "It FAILED the gates: paired p 0.20, joint q 0.90, its neighbours fail (lock 500/500, a 15-minute exit); the joint " +
        "Benjamini-Hochberg over 21,849 rows had no finalist; the walk-forward Goal-65 version fails T2 (59.8%); on unseen 2021 - 24 the " +
        "closest version that could be priced (lock 1000/250 + the gate, not re-walked) won 49.8% and lost ₹51,176 while Liquidity today made " +
        "+₹23,949 there; the gate's and the skip's thresholds were chosen on the same years they are judged on"
    /** R213 Y (the app-exact re-pricing, research/hunt/r213_liq_enhance/Y/r213y.py, on the research branch): the row as the phone runs it. */
    const val PHONE_RECORD = "R213 Y re-priced it as the phone runs it (re-walked, 1 lot, 2x costs, Apr 2025 - 13 Nov 2026). The phone runs T3's " +
        "frozen threshold, model and cut on every day, so T1 and T2 are in-sample for it and T3 is the only unseen block. With its own " +
        "inputs - its Black-76 ATM IV (about 1% above the data vendor's), the 7 cross-index inputs median-filled, the 09:20 straddle missing " +
        "on 904 of 1,299 rows (70%) - 622 trades, 74.1% won (77.3 / 70.3 / 73.1%), +₹1,95,799 (T1 ₹90,902 / T2 ₹63,640 / T3 ₹41,257), max " +
        "drawdown ₹16,407, payoff 0.65 (breakeven win 60.7%), paired p 0.19. On T3, the only unseen block, it made ₹41,257 (171 trades) " +
        "against Liquidity today's ₹41,657: no money edge on unseen data; the gain comes from T1 and T2 (T2 ₹63,640 against -₹3,036). " +
        "Against the frozen-T3 row on the vendor's data (615 trades, 74.8%, ₹1,95,975) its gate agrees on 96.9% of the 1,077 signals and " +
        "its skip on 93.9%; 36 rows (2.8%) with no ATM print at the signal minute were taken by Y and are refused by the phone"
    /** R213 Y: the -80% disaster stop priced in E's engine (stop_f 0.80). */
    const val STOP_RECORD = "with the −80% disaster stop resting from the entry: none of the 1,303 candidates reached it within its 30 " +
        "minutes, so every figure is the same as with no stop (591 trades, +₹1,96,136; as the phone runs it 622, +₹1,95,799)"

    /** Whether the arm [source] is one it covers: every Liquidity 15+5 book, by source (never by name). */
    fun covers(source: String): Boolean = LiquidityRules.BOOKS.any { it.source == source }

    // ---- the exit ---------------------------------------------------------------------------------------------------------------------

    /** The rupee step lock on a lot of [lotQty] (its levels per lot: the same premium levels at any number of lots). */
    fun lock(lotQty: Int): PassedArms.RsLock = PassedArms.RsLock(ARM, STEP, lotQty.coerceAtLeast(1))

    /** The best price at which the first lock is earned (+Rs 750 a lot gross) for a fill at [entry] on a lot of [lotQty]. */
    fun firstTrigger(entry: Double, lotQty: Int): Double = entry + ARM / lotQty.coerceAtLeast(1)

    /** The resting disaster stop of a fill at [fill] (-80%, on the tick, under the fill); null when it is no price. */
    fun disasterStop(fill: Double, tick: Double = OrbRules.TICK): Double? {
        if (!(fill > 0) || !fill.isFinite()) return null
        val t = floor(fill * (1 - DISASTER_STOP) / tick + 1e-9) * tick
        val r = Math.round(t * 100) / 100.0
        return r.takeIf { it >= tick && it < fill }
    }

    /** The lock earned by a best price of [peak] on a fill at [entry] (a lot of [lotQty]), on the tick (up); null: not earned. */
    fun lockLevel(entry: Double, peak: Double?, lotQty: Int, tick: Double = OrbRules.TICK): Double? =
        peak?.let { lock(lotQty).level(entry, it) }?.let { ProfitLock.onTick(it, tick) }

    /** Where its stop belongs now: the higher of the disaster stop and the lock earned. */
    fun stopAt(entry: Double, peak: Double?, lotQty: Int, tick: Double = OrbRules.TICK): Double? =
        listOfNotNull(disasterStop(entry, tick), lockLevel(entry, peak, lotQty, tick)).maxOrNull()

    /** The reason a stop resting (or watched) at [stop] fills with: the step lock once it is at or above the lock's first level, else the disaster stop. */
    fun whyAt(stop: Double?, entry: Double, peak: Double?, lotQty: Int, tick: Double = OrbRules.TICK): String {
        val l = lockLevel(entry, peak, lotQty, tick)
        return if (stop != null && l != null && stop >= l - 1e-9) WHY_LOCK
            else if (stop != null && stop >= entry - 1e-9) WHY_LOCK else WHY_STOP
    }

    /** When its time exit is due for a fill at [entryTime]: [TMAX] minutes after the start of the fill minute (that minute's close). */
    fun timeDueAt(entryTime: LocalDateTime): LocalDateTime = entryTime.truncatedTo(ChronoUnit.MINUTES).plusMinutes(TMAX.toLong())

    /** Whether its time exit is due at [now] for a fill at [entryTime]. */
    fun timeDue(entryTime: LocalDateTime, now: LocalDateTime): Boolean = !now.isBefore(timeDueAt(entryTime))

    /** The exit in words for a trade filled at [entry] on a lot of [lotQty]. */
    fun words(entry: Double, lotQty: Int): String =
        "$LABEL: 1 lot; disaster stop %.2f (−80%%, the research had none); +₹500 a lot locked from %.2f, then up ₹250 a lot a step; no target; out after $TMAX minutes".format(
            java.util.Locale.ENGLISH, disasterStop(entry) ?: 0.0, firstTrigger(entry, lotQty))

    /** One exit of [simulate]: the fill (the entry row's open), the sale's price, its row, and why. */
    data class Sim(val entry: Double, val exit: Double, val fillRow: Int, val exitRow: Int, val why: String)

    /**
     * The research's exit on one option's minutes ([o], [h], [l], [c], NaN where none printed), with raw prices (no slippage): R213 E's
     * `r213esim.simulate` (R207 Amendment C, ix 0, no target, no ladder, no breakeven) with the K75 shape - filled at the open of the first
     * printed minute in [entryRow] .. entryRow + 2 (below [sq]); each minute first sells at the level standing from the earlier minutes (the
     * minute's open when it opened under it, else the level), then takes its high into the best price and the lock; the minute fill + 29's
     * close is the time exit; a minute with no print is skipped (the time exit on one: the last close seen, "missing"); at [sq] the
     * square-off at its open (the next printed open within 3 minutes, else the last close); every sale's price to the paisa (the
     * research's `_r2`, numpy's round: halves to even). [stopFraction]: the disaster stop (null: none, the research's). Pure; for the tests
     * and the replays.
     */
    fun simulate(o: DoubleArray, h: DoubleArray, l: DoubleArray, c: DoubleArray, entryRow: Int, sq: Int, lotQty: Int,
                 stopFraction: Double? = DISASTER_STOP): Sim? {
        var ef = -1
        for (j in entryRow until minOf(entryRow + 3, sq)) if (o[j].isFinite() && o[j] > 0) { ef = j; break }
        if (ef < 0) return null
        val e = o[ef]
        val stop = if (stopFraction != null) e * (1 - stopFraction) else -1.0
        val lk = lock(lotQty)
        var lockLvl = -1.0
        var peak = e
        var last = e
        val tend = ef + TMAX - 1
        var m = ef
        while (m < sq) {
            if (!l[m].isFinite()) { if (m == tend) break; m++; continue }
            val lvl = if (stop >= lockLvl) stop else lockLvl
            if (lvl > 0 && l[m] <= lvl) {
                val px = if (o[m].isFinite() && o[m] < lvl) o[m] else lvl
                return Sim(e, r2(px), ef, m, if (lockLvl >= stop && lockLvl > 0) WHY_LOCK else WHY_STOP)
            }
            last = c[m]
            if (h[m] > peak) peak = h[m]
            lk.level(e, peak)?.let { if (it > lockLvl) lockLvl = it }
            if (m == tend) return Sim(e, r2(c[m]), ef, m, WHY_TIME)
            m++
        }
        if (m == tend && m < sq) return Sim(e, r2(last), ef, m, "missing")
        var px = if (sq < o.size && o[sq].isFinite()) o[sq] else Double.NaN
        if (px.isNaN()) for (j in sq + 1 until minOf(sq + 4, o.size)) if (o[j].isFinite()) { px = o[j]; break }
        return if (px.isNaN()) Sim(e, r2(last), ef, sq, "missing") else Sim(e, r2(px), ef, sq, "square_off")
    }

    /** The research's `_r2`: to the paisa, halves to even (numpy's round), never under 0. */
    private fun r2(x: Double): Double = maxOf(Math.rint(x * 100.0) / 100.0, 0.0)

    // ---- the gate: fk_semi30 ------------------------------------------------------------------------------------------------------------

    /** sqrt(252 x 375) x 100: a 1-minute volatility annualised, in percent (PR 19's). */
    private val ANNUALIZE_1M_PCT = sqrt(252.0 * 375.0) * 100.0
    private const val FK_W = 30
    private const val FK_MIN = 15

    /**
     * R199's `semi_vol_pct` (PR 19's directionalSemiVolPct) on today's index closes [c] up to row [t]: the printed closes above 0, their log
     * returns, the last [FK_W] of them (at least [FK_MIN]); a call counts only the up returns' squares, a put only the down ones;
     * sqrt(sum / n x 2), annualised. NaN with too few.
     */
    fun semiVolPct(c: DoubleArray, t: Int, side: Int): Double {
        if (side == 0 || t < 0) return Double.NaN
        val x = ArrayList<Double>()
        for (r in 0..minOf(t, c.size - 1)) { val v = c[r]; if (v.isFinite() && v > 0) x += v }
        if (x.size < 2) return Double.NaN
        val rets = (1 until x.size).map { ln(x[it]) - ln(x[it - 1]) }.takeLast(FK_W)
        if (rets.size < FK_MIN) return Double.NaN
        var sq = 0.0
        for (r in rets) if ((side > 0 && r > 0) || (side < 0 && r < 0)) sq += r * r
        return sqrt(sq / rets.size * 2.0) * ANNUALIZE_1M_PCT
    }

    /** R199's `parkinson_rv_pct` on today's highs and lows up to row [t]: the last [FK_W] valid minutes (at least [FK_MIN]). NaN with too few. */
    fun parkinsonRvPct(h: DoubleArray, l: DoubleArray, t: Int): Double {
        if (t < 0) return Double.NaN
        val r = ArrayList<Double>()
        for (k in 0..minOf(t, h.size - 1, l.size - 1)) {
            val hh = h[k]; val ll = l[k]
            if (hh.isFinite() && ll.isFinite() && ll > 0 && hh >= ll) r += ln(hh / ll)
        }
        val w = r.takeLast(FK_W)
        if (w.size < FK_MIN) return Double.NaN
        return sqrt(w.sumOf { it * it } / w.size / (4.0 * ln(2.0))) * ANNUALIZE_1M_PCT
    }

    /** PR 19's FK ratio: RV / max(1, IV %); NaN when either is unknown, RV < 0 or IV <= 0. */
    fun volRatio(rv: Double, iv: Double): Double =
        if (!(rv.isFinite() && iv.isFinite()) || rv < 0 || iv <= 0) Double.NaN else rv / maxOf(1.0, iv)

    /** fk_semi30 of a signal on [side] whose last minute is row [t], from today's index closes [c] and the ATM IV at that minute [ivAtT]. */
    fun fkSemi30(c: DoubleArray, t: Int, side: Int, ivAtT: Double): Double = volRatio(semiVolPct(c, t, side), ivAtT)

    /** The gate's verdict: true taken, false refused (under [GATE]), null unknown (taken, as the research took a missing fk_semi30). */
    fun gatePasses(fk: Double): Boolean? = if (!fk.isFinite()) null else fk >= GATE

    // ---- the phone's ATM IV -------------------------------------------------------------------------------------------------------------

    /** Calendar years from the close of minute [row] of [day] to 15:30 on [expiry] (0 or less: expired). */
    fun yearsTo(day: LocalDate, row: Int, expiry: LocalDate): Double {
        val now = day.atTime(9, 15).plusMinutes(row + 1L)
        val end = expiry.atTime(15, 30)
        return ChronoUnit.SECONDS.between(now, end) / (365.0 * 86400.0)
    }

    /** An option's Black-76 IV in percent (forward = the index [spot], r = 0); NaN where it cannot be solved (no time value, no time). */
    fun ivPct(price: Double, call: Boolean, spot: Double, strike: Double, years: Double): Double =
        Ft3Rules.iv(price, call, spot, strike, years)?.let { it * 100.0 } ?: Double.NaN

    /** One option's minutes today: closes, volumes and open interest (375 rows, NaN where none printed). */
    class Leg(val close: DoubleArray, val volume: DoubleArray, val oi: DoubleArray)

    /**
     * The options read for a signal: the strike step, the expiry and each listed (right "C" / "P", strike) leg's minutes - the signal's ATM
     * strike [k0] and one either side ([strikes]), as the research's OI set.
     */
    class Chain(val k0: Double, val step: Double, val expiry: LocalDate, val legs: Map<Pair<String, Double>, Leg>) {
        val strikes: List<Double> get() = listOf(k0 - step, k0, k0 + step)
        fun leg(right: String, strike: Double): Leg? = legs[right to strike]
    }

    /** The ATM strike at an index price (the strike step's nearest, halves up as the research's `floor(x / step + 0.5)`). */
    fun atm(spot: Double, step: Double): Double = floor(spot / step + 0.5) * step

    /**
     * The phone's ATM IV at row [row]: the ATM strike of the index's close then, when it is one of [chain]'s strikes, the mean of its call's
     * and put's IVs that solve (R199's `iv_grid`: the mean of the ATM call's and put's IV > 0); NaN otherwise.
     */
    fun atmIvAt(chain: Chain, closes: DoubleArray, day: LocalDate, row: Int): Double {
        if (row < 0 || row >= closes.size) return Double.NaN
        val spot = closes[row]
        if (!(spot.isFinite() && spot > 0)) return Double.NaN
        val k = atm(spot, chain.step)
        if (chain.strikes.none { abs(it - k) < 1e-6 }) return Double.NaN
        val years = yearsTo(day, row, chain.expiry)
        val v = listOf("C", "P").mapNotNull { r ->
            chain.leg(r, k)?.close?.getOrNull(row)?.takeIf { it.isFinite() && it > 0 }?.let { ivPct(it, r == "C", spot, k, years) }?.takeIf { it.isFinite() && it > 0 }
        }
        return if (v.isEmpty()) Double.NaN else v.average()
    }

    /** R196's straddle per minute at [row]: (the ATM call's close + its put's) / the index close x 100; NaN when either is missing. */
    fun straddleAt(chain: Chain, closes: DoubleArray, row: Int): Double {
        if (row < 0 || row >= closes.size) return Double.NaN
        val spot = closes[row]
        if (!(spot.isFinite() && spot > 0)) return Double.NaN
        val k = atm(spot, chain.step)
        if (chain.strikes.none { abs(it - k) < 1e-6 }) return Double.NaN
        val ce = chain.leg("C", k)?.close?.getOrNull(row) ?: return Double.NaN
        val pe = chain.leg("P", k)?.close?.getOrNull(row) ?: return Double.NaN
        return if (ce.isFinite() && pe.isFinite()) (ce + pe) / spot * 100.0 else Double.NaN
    }

    // ---- the skip: L's model ------------------------------------------------------------------------------------------------------------

    /**
     * One signal to score. [und] / [side] of [date] in a book of [tf] minutes whose signal bar's last minute is row [t]; [bars] the book's
     * bars (the earlier sessions' and today's) closed by the signal bar's close, the last one the signal bar; [level] / [target] the
     * signal's; [today] the index's minutes today; [prevClose] / [prevHigh] / [prevLow] the session before's; [vixToday] India VIX's closes
     * today (375 rows), [vixPrevClose] its last close before today and [vixDaily] the closes of the sessions before today (oldest first);
     * [chain] the options read (null: none); [expiries] the index's option expiries; [isSession] the trading calendar; [lotQty] one lot.
     * Only rows up to [t] are read.
     */
    class Input(val und: String, val date: LocalDate, val tf: Int, val side: Int, val t: Int, val bars: List<Bar>, val level: Double,
                val target: Double?, val today: PassedArms.DayBars, val prevClose: Double, val prevHigh: Double, val prevLow: Double,
                val vixToday: DoubleArray?, val vixPrevClose: Double, val vixDaily: List<Double>, val chain: Chain?,
                val expiries: List<LocalDate>, val isSession: (LocalDate) -> Boolean, val lotQty: Int)

    /** The model's five index flags (R200's F1 design). */
    private val INDICES = listOf("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
    private val SEBI_CHANGE: LocalDate = LocalDate.of(2024, 11, 20)
    /** R199's higher timeframe per index (doubled for a 15- or 30-minute book). */
    private val HTF_OF = mapOf("NIFTY" to 15, "BANKNIFTY" to 15, "FINNIFTY" to 30, "MIDCPNIFTY" to 15, "SENSEX" to 15)
    private const val ATR_N = 14
    private const val POOL_L = 20

    /** Each input's place in [LiqK75Model.FEATURES] (a name not in it throws: a coding slip, never a market case). */
    private val IDX: Map<String, Int> by lazy { LiqK75Model.FEATURES.withIndex().associate { it.value to it.index } }

    private fun idx(name: String): Int = IDX.getValue(name)

    /** R199's `last_valid(a, t, back, positive)`. */
    internal fun lastValid(a: DoubleArray?, t: Int, back: Int, positive: Boolean): Double {
        if (a == null || t < 0) return Double.NaN
        var j = minOf(t, a.size - 1)
        while (j >= maxOf(t - back, 0)) { val v = a[j]; if (v.isFinite() && (!positive || v > 0)) return v; j-- }
        return Double.NaN
    }

    /** R199's `pct_change(a, b)`: a / b - 1; NaN when either is unknown or b <= 0. */
    private fun pctChange(a: Double, b: Double): Double = if (!(a.isFinite() && b.isFinite()) || b <= 0) Double.NaN else a / b - 1.0

    /** R199's `oi_sum`: each strike's OI at row [t] (its last value above 0 within 3 rows); NaN when any strike's is unknown. */
    private fun oiSum(legs: List<Leg>, t: Int): Double {
        if (legs.isEmpty() || t < 0) return Double.NaN
        var s = 0.0
        for (g in legs) { val v = lastValid(g.oi, t, 3, true); if (!v.isFinite()) return Double.NaN; s += v }
        return s
    }

    /** R199's `oi_change(legs, t, k)`. */
    private fun oiChange(legs: List<Leg>, t: Int, k: Int): Double = if (t - k < 0) Double.NaN else pctChange(oiSum(legs, t), oiSum(legs, t - k))

    /** R199's `book_atr` over the last [ATR_N] bars (the first bar's true range from the bar before it); NaN with too few or a zero range. */
    internal fun bookAtr(bars: List<Bar>): Double {
        if (bars.size < ATR_N + 1) return Double.NaN
        var s = 0.0
        for (k in bars.size - ATR_N until bars.size) {
            val h = bars[k].high; val l = bars[k].low; val pc = bars[k - 1].close
            s += maxOf(h, pc) - minOf(l, pc)
        }
        val a = s / ATR_N
        return if (a > 0) a else Double.NaN
    }

    /** R199's `opposing_wick` (NaN, not 0, on a flat or unknown bar). */
    internal fun opposingWick(b: Bar, side: Int): Double {
        if (side == 0 || !(b.open.isFinite() && b.high.isFinite() && b.low.isFinite() && b.close.isFinite())) return Double.NaN
        val rng = b.high - b.low
        if (!(rng > 0)) return Double.NaN
        val w = if (side > 0) b.high - maxOf(b.open, b.close) else minOf(b.open, b.close) - b.low
        return (w / rng).coerceIn(0.0, 1.0)
    }

    /** R200's `pool_facts`: the taken pool's age, known age, tests and width in the book's ATR (NaN and pool_found 0 when not found). */
    internal fun poolFacts(bars: List<Bar>, side: Int, level: Double): DoubleArray {
        val out = doubleArrayOf(Double.NaN, Double.NaN, Double.NaN, Double.NaN, 0.0)
        if (bars.size < 2 * POOL_L + 2) return out
        val i = bars.lastIndex
        val pools = LiquidityRules.poolZones(bars)
        val tol = maxOf(1e-6 * abs(level), 1e-6)
        val p = pools.filter { it.side == side && it.known <= i && abs(it.edge - level) <= tol }.maxByOrNull { it.known } ?: return out
        val tr = (maxOf(1, i - 13)..i).map { k -> maxOf(bars[k].high, bars[k - 1].close) - minOf(bars[k].low, bars[k - 1].close) }
        val atr = if (tr.isEmpty()) Double.NaN else tr.average()
        var tests = 0
        for (k in p.known + 1 until i) {
            tests += if (side > 0) (if (bars[k].high >= p.bottom && bars[k].close <= p.top) 1 else 0)
                else (if (bars[k].low <= p.top && bars[k].close >= p.bottom) 1 else 0)
        }
        out[0] = (i - p.origin).toDouble(); out[1] = (i - p.known).toDouble(); out[2] = tests.toDouble()
        out[3] = if (atr.isFinite() && atr > 0) (p.top - p.bottom) / atr else Double.NaN
        out[4] = 1.0
        return out
    }

    /** R199's `subbar_order` on rows [a0] .. [t]: (the extreme against the trade came first, the gap between the two extremes / the bar's minutes). */
    private fun subbar(h: DoubleArray, l: DoubleArray, a0: Int, t: Int, side: Int): Pair<Double, Double> {
        if (side == 0 || t < a0) return Double.NaN to Double.NaN
        var ih = -1; var il = -1
        for (r in a0..t) {
            if (h[r].isFinite() && (ih < 0 || h[r] > h[ih])) ih = r
            if (l[r].isFinite() && (il < 0 || l[r] < l[il])) il = r
        }
        if (ih < 0 || il < 0) return Double.NaN to Double.NaN
        val (against, with) = if (side > 0) il to ih else ih to il
        return (if (against < with) 1.0 else 0.0) to (with - against).toDouble() / maxOf(t - a0 + 1, 1)
    }

    /** R199's `htf_agree`: the last completed [tf]-minute bar of today (from 09:15) times [side]: +1, -1 or 0; NaN before the first. */
    private fun htfAgree(o: DoubleArray, c: DoubleArray, t: Int, tf: Int, side: Int): Double {
        if (side == 0 || tf <= 0) return Double.NaN
        val k = (t + 1) / tf - 1
        if (k < 0) return Double.NaN
        val oo = (k * tf until (k + 1) * tf).map { o[it] }.filter { it.isFinite() }
        val cc = (k * tf until (k + 1) * tf).map { c[it] }.filter { it.isFinite() }
        if (oo.isEmpty() || cc.isEmpty()) return Double.NaN
        return side * Math.signum(cc.last() - oo.first())
    }

    /**
     * Every input of [x] in [LiqK75Model.FEATURES]' order; NaN where unknown (and always for [APP_MISSING]). Research: R199
     * (research/hunt/r199_ml_signals/data/liqfeatures.py `features`, features.py) and R200 (research/hunt/r200_overnight/liq/r200feat.py
     * `row_features`, `pool_facts`, `cross_features`' vix_regime), line for line, on the phone's own data (its ATM IV: [atmIvAt]). Pure.
     */
    fun features(x: Input): DoubleArray {
        val out = DoubleArray(LiqK75Model.FEATURES.size) { Double.NaN }
        fun put(n: String, v: Double) { out[idx(n)] = v }
        val s = x.side
        val t = x.t
        val d = x.today
        val sig = x.bars.lastOrNull()
        val atr = bookAtr(x.bars)
        val sc = sig?.close ?: Double.NaN
        put("book_atr_pct", if (atr.isFinite() && sc > 0) atr / sc else Double.NaN)
        put("break_atr", if (atr.isFinite() && atr > 0 && sc.isFinite() && x.level.isFinite()) s * (sc - x.level) / atr else Double.NaN)
        if (sig != null) {
            put("opp_wick", opposingWick(sig, s))
            put("body_share", R72Combo.Size.bodyShare(PassedArms.Bar5(x.date, 0, sig.open, sig.high, sig.low, sig.close), s))
        }
        for (k in listOf(5, 15, 60)) put("ret${k}_dir", R72Combo.retDir(d.c, t, k, s))
        var hi = Double.NaN; var lo = Double.NaN
        for (r in 0..minOf(t, d.h.size - 1)) {
            if (d.h[r].isFinite()) hi = if (hi.isNaN()) d.h[r] else maxOf(hi, d.h[r])
            if (d.l[r].isFinite()) lo = if (lo.isNaN()) d.l[r] else minOf(lo, d.l[r])
        }
        val px = lastValid(d.c, t, 4, true)
        val hl = hi.isFinite() && lo.isFinite()
        put("day_range", if (hl && px.isFinite()) (hi - lo) / px else Double.NaN)
        put("dist_high", if (hl && px.isFinite()) (hi - px) / px else Double.NaN)
        put("dist_low", if (hl && px.isFinite()) (px - lo) / px else Double.NaN)
        val open0 = lastValid(d.o, 0, 0, true)
        put("gap_dir", if (open0.isFinite() && x.prevClose.isFinite() && x.prevClose > 0) s * (open0 / x.prevClose - 1.0) else Double.NaN)
        put("prev_range", if (x.prevHigh.isFinite() && x.prevLow.isFinite() && x.prevClose.isFinite() && x.prevClose > 0)
            (x.prevHigh - x.prevLow) / x.prevClose else Double.NaN)
        // the volatility inputs
        val vt = if (x.vixToday != null) lastValid(x.vixToday, t, 4, true) else Double.NaN
        put("vix", vt)
        put("vix_chg", pctChange(vt, x.vixPrevClose))
        val prev = x.vixDaily.filter { it.isFinite() }.takeLast(20)
        put("vix_regime", if (prev.size >= 10 && vt.isFinite()) vt / median(prev) else Double.NaN)
        val ch = x.chain
        if (ch != null) {
            val ivs = DoubleArray(t + 1) { Double.NaN }
            for (r in maxOf(0, t - 3)..t) ivs[r] = atmIvAt(ch, d.c, x.date, r)
            val ivt = lastValid(ivs, t, 3, true)
            val iv0 = if (t >= 5) atmIvAt(ch, d.c, x.date, 5).takeIf { it.isFinite() && it > 0 } ?: Double.NaN else Double.NaN
            put("atm_iv", ivt)
            put("atm_iv_chg", if (ivt.isFinite() && iv0.isFinite()) ivt - iv0 else Double.NaN)
            val st = straddleAt(ch, d.c, t); val s0 = if (t >= 5) straddleAt(ch, d.c, 5) else Double.NaN
            put("strad_vs_0920", if (t >= 5 && st.isFinite() && s0.isFinite() && s0 > 0) st / s0 - 1.0 else Double.NaN)
            val ivExact = ivs[t]
            put("fk_park30", volRatio(parkinsonRvPct(d.h, d.l, t), ivExact))
            put("fk_semi30", volRatio(semiVolPct(d.c, t, s), ivExact))
            val ce = ch.strikes.mapNotNull { ch.leg("C", it) }.takeIf { it.size == 3 }.orEmpty()
            val pe = ch.strikes.mapNotNull { ch.leg("P", it) }.takeIf { it.size == 3 }.orEmpty()
            val (own, opp) = if (s > 0) ce to pe else pe to ce
            for (k in listOf(15, 30)) {
                put("oi_chg${k}_own", if (own.isNotEmpty()) oiChange(own, t, k) else Double.NaN)
                put("oi_chg${k}_opp", if (opp.isNotEmpty()) oiChange(opp, t, k) else Double.NaN)
            }
            val ps = oiSum(pe, t); val cs = oiSum(ce, t)
            put("pcr3", if (pe.isNotEmpty() && ce.isNotEmpty() && ps.isFinite() && cs.isFinite() && cs > 0) ps / cs else Double.NaN)
            val v = ch.leg(if (s > 0) "C" else "P", ch.k0)?.volume
            val vs = if (v == null) Double.NaN else (maxOf(0, t - 4)..minOf(t, v.size - 1)).map { v[it] }.filter { it.isFinite() }
                .let { if (it.isEmpty()) Double.NaN else it.sum() }
            put("opt_vol5_lots", if (vs.isFinite() && x.lotQty > 0) vs / x.lotQty else Double.NaN)
        }
        // the calendar
        put("minute_of_day", (t + 1).toDouble())
        val exp = x.expiries.distinct().sorted()
        val next = exp.firstOrNull { !it.isBefore(x.date) }
        put("dte", if (next == null) Double.NaN else R72Combo.Size.sessionsAfter(x.date, next, x.isSession).toDouble())
        put("monthly_expiry", if (next == null) Double.NaN else if (exp.filter { it.isAfter(next) }.take(6).any { it.year == next.year && it.month == next.month }) 0.0 else 1.0)
        put("weekday", (x.date.dayOfWeek.value - DayOfWeek.MONDAY.value).toDouble())
        put("era_post", if (!x.date.isBefore(SEBI_CHANGE)) 1.0 else 0.0)
        // Liquidity's own
        put("book_minutes", x.tf.toDouble())
        val a0 = maxOf(0, t - x.tf + 1)
        val (first, gap) = subbar(d.h, d.l, a0, minOf(t, d.h.size - 1), s)
        put("subbar_against_first", first); put("subbar_gap", gap)
        val htf = (HTF_OF[x.und] ?: 15) * (if (x.tf == 5) 1 else 2)
        put("htf_agree", htfAgree(d.o, d.c, t, htf, s))
        // R200's row and pool facts
        if (sig != null && atr.isFinite() && atr > 0) {
            val ext = if (s > 0) sig.high else sig.low
            put("sweep_atr", s * (ext - x.level) / atr)
            put("target_atr", x.target?.let { s * (it - sig.close) / atr } ?: Double.NaN)
        }
        put("no_target", if (x.target == null) 1.0 else 0.0)
        val pf = poolFacts(x.bars, s, x.level)
        put("level_age", pf[0]); put("level_known_age", pf[1]); put("level_tests", pf[2]); put("zone_width_atr", pf[3]); put("pool_found", pf[4])
        for (u in INDICES) put("idx_$u", if (x.und == u) 1.0 else 0.0)
        put("side", if (s > 0) 1.0 else -1.0)
        for (n in APP_MISSING) put(n, Double.NaN)
        return out
    }

    private fun median(v: List<Double>): Double {
        val s = v.sorted()
        return if (s.size % 2 == 1) s[s.size / 2] else (s[s.size / 2 - 1] + s[s.size / 2]) / 2.0
    }

    /** The model's score of the inputs [f] (a missing one takes its training median; standardised; clipped to +/- 6; logistic). */
    fun score(f: DoubleArray): Double {
        require(f.size == LiqK75Model.FEATURES.size)
        var z = LiqK75Model.INTERCEPT
        for (k in f.indices) {
            val v = if (f[k].isFinite()) f[k] else LiqK75Model.MEDIAN[k]
            val s = ((v - LiqK75Model.MEAN[k]) / LiqK75Model.SCALE[k]).coerceIn(-LiqK75Model.CLIP, LiqK75Model.CLIP)
            z += s * LiqK75Model.COEF[k]
        }
        return 1.0 / (1.0 + exp(-z))
    }

    /** Whether a [score] is skipped: under the cut; never when unscored (null or NaN: taken, as the research). */
    fun skipped(score: Double?): Boolean = score != null && score.isFinite() && score < LiqK75Model.CUT

    // ---- one decision ---------------------------------------------------------------------------------------------------------------

    /** The verdict on one signal: taken, or refused with why; its fk_semi30 and score for the log (NaN / null: unknown). */
    data class Verdict(val taken: Boolean, val fk: Double, val score: Double?, val words: String,
                       /** Why: taken, the gate, the skip, the options read (failed or not in within the fill window), or a failure in the app. */
                       val kind: Kind)

    /**
     * A verdict's kind ([Verdict.kind]): counted apart on Bot settings' card, never told apart by its words. [DAY]: a day the research never
     * had ([EXPIRY_DAY], [SHORT_SESSION]).
     */
    enum class Kind { TAKEN, GATE, SKIP, READ, FAILED, DAY }

    /** Why a signal on the index's own expiry day is refused: R199's candidates (the research's) never included that day. */
    const val EXPIRY_DAY = "$DIAG: expiry day, never researched (R199's candidates excluded the index's own expiry day), so the signal is refused"
    /** Why a signal in a session that can no longer reach 300 index minutes is refused (R199's candidates: sessions of 300 minutes or more). */
    const val SHORT_SESSION = "$DIAG: a short session, never researched (R199's candidates were sessions of 300 index minutes or more), so the " +
        "signal is refused"
    /** R199's least session, in index minutes, of the 375 a regular session has. */
    const val MIN_SESSION = 300

    /**
     * Whether a session whose signal minute is [row] (0 = 09:15) and which has [have] of the minutes 0..[row] printed may still reach
     * [MIN_SESSION] minutes: false once more than 375 - 300 = 75 are missing already. Pure.
     */
    fun sessionMayReach(row: Int, have: Int): Boolean = (row + 1 - have) <= 375 - MIN_SESSION

    /**
     * The gate, then the skip, on [x] ([chainRead] false: the options read failed or timed out - a failure, never "missing": refused, the
     * lower-risk side, as the R72 combo's feed gap). Pure.
     */
    fun decide(x: Input, chainRead: Boolean): Verdict {
        if (!chainRead) return Verdict(false, Double.NaN, null, "$DIAG: its options data could not be read in time, so the signal is " +
            "refused (a failed read is never taken as missing data; the lower-risk side)", Kind.READ)
        val f = features(x)
        val fk = f[idx("fk_semi30")]
        val g = gatePasses(fk)
        if (g == false) return Verdict(false, fk, null, "$DIAG: the options-data gate refused it - fk_semi30 %.4f under %.4f".format(java.util.Locale.ENGLISH, fk, GATE),
            Kind.GATE)
        val sc = score(f)
        if (skipped(sc)) return Verdict(false, fk, sc, "$DIAG: the score skip refused it - score %.4f under %.4f".format(java.util.Locale.ENGLISH, sc, LiqK75Model.CUT),
            Kind.SKIP)
        val gw = if (g == null) "fk_semi30 unknown (taken, as the research)" else "fk_semi30 %.4f".format(java.util.Locale.ENGLISH, fk)
        return Verdict(true, fk, sc, "$DIAG: taken - $gw, score %.4f".format(java.util.Locale.ENGLISH, sc), Kind.TAKEN)
    }
}
