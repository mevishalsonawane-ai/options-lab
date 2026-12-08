package com.optionslab.engine.orb

import java.time.DayOfWeek
import java.time.LocalDate
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.sqrt

/**
 * "R72 combo: lock 1500/1000 90 + 5-min move gate + 2/1 lots" (Boss, 1 Dec 2026: "Live, owner exception, 2/1 lots"; failed gates, Boss's
 * exception): research R211's best combination on R72 (C-L1590-R33-SLR-nr) for R72 Breadth Donchian's NEW breaks ([BreadthDonchianArm]: paper
 * and its live copy, all five indices R72 trades), for the breaks decided while its Bot settings switch is on (off by default; a trade keeps
 * the exit it entered with).
 *
 *   gate      R199's f_ret5 ([ret5]): the index's own 5-minute return in the trade's direction, side x (close at the signal minute / close 5
 *             minutes earlier - 1), each close the latest printed one up to 4 minutes back, today only. Below [GATE] (T3's training threshold,
 *             frozen in research/hunt/r211_r72_enhance/C/frozen_rules.json) the break is refused; missing (the day's first 5 minutes, a
 *             close not printed): taken, as the research took it. R151's picker and every other R72 filter stay, before it; the
 *             opposing-wick filter (shadow or on) then judges only a break it passes. A refused break is kept as a would-be trade on R72's OWN exits (R211 priced R202's walk with no re-walk) that holds
 *             its side and counts in the day's caps, as the picker's skips.
 *   size      2 lots or 1 ([Size]): L's model L_size_lr_r15_raw (a standardised logistic regression on 51 inputs, the fit that scored T3,
 *             [R72ComboModel]); a score at or above its out-of-fold cut [R72ComboModel.CUT] buys [MAX_LOTS], below it 1; BANKNIFTY (the
 *             research had no feature rows for it) is unscored and buys [MAX_LOTS], as the research did; a feed gap (the index's own close
 *             at the signal minute missing: [FeedGap]) is a failure, and the app buys 1 lot, the lower-risk side. Never more than Boss's lots setting (a setting of 1 means always 1 lot), then the free-cash
 *             cut (Boss's 4 Nov rule) and the cheaper-strike exception (1 lot on a cheaper strike), as every arm copy. The phone cannot
 *             compute 14 of the 51 inputs (the option-chain ones, [Size.APP_MISSING]); each takes its training median, as the research filled
 *             a missing cell - R211 X measured what that costs ([RECORD]).
 *   exit      R207's rupee step lock ([PassedArms.RsLock]) at [ARM] / [STEP] rupees a LOT, gross: +Rs 1,500 a lot locks +Rs 500 a lot, then
 *             Rs 1,000 a lot more for each further Rs 1,000 a lot (per lot, so the premium levels are the same at 1 and 2 lots). Earned from
 *             the highs after the fill (the entry minute's only when the fill was its open), acting from the next minute, never down; resting
 *             at Zerodha, modified up. No target; out [TMAX] minutes after the fill (that minute's close); the square-offs (15:15, as R72's).
 *   stop      the research had NONE. A position must never be naked at Zerodha (a dead phone), so the app's existing disaster stop for live
 *             copies ([LiveMirror.DISASTER_PCT], -80% of the fill) rests there, and the paper trade carries the same -80% so paper and live
 *             match. R211 X re-priced the combination with it: no trade of the 1,298 reached it ([STOP_RECORD]).
 *   not on it R72's -15% stop, +30% target, L25 / R64 ladder, the 30-minute exit, Boss's exit rule V4 / V5 (StepTrail).
 *
 * Research: R211 (research/hunt/r211_r72_enhance, branch research/r196-pr19-reproduce; C/summary.md, W/summary.md,
 * research/experiments/entries/r211-r72-enhance.yaml) - [RECORD]. It FAILED the research gates: [STATUS].
 * Signal source: the index (R72's breadth Donchian break, the gate's 5-minute index move, the model's index and VIX inputs); only the stop
 * and lock are on the option's premium. Pure: no clock, no I/O.
 */
object R72Combo {
    const val STATUS = "failed gates, Boss's exception"
    /** Bot settings' switch. */
    const val SWITCH = "R72 combo: lock 1500/1000 90 + 5-min move gate + 2/1 lots (failed gates, Boss's exception, 1 Dec)"
    /** How the trades and rows name it. */
    const val LABEL = "R72 combo lock 1500/1000 90 + 5-min move gate + 2/1 lots ($STATUS)"
    /** The diagnostics' name: no rupee sign and no grouped figure (the uploaded diagnostics hide every rupee figure). */
    const val DIAG = "R72 combo lock 1500/1000 90 + 5-min move gate + 2/1 lots (failed gates, Boss's exception)"
    /** The exit reason a live copy's sale at its step lock is booked with - its own word, never V5's nor R51 V3's. */
    const val WHY_LOCK = "R72 combo step lock"

    /** [why] as a fill card or a line shows it: [WHY_LOCK] with its [STATUS]; null for any other reason. */
    fun whyWords(why: String?): String? = if (why == WHY_LOCK) "$why ($STATUS)" else null

    /** The most lots it buys (the sizing's "2"); never more than Boss's lots setting. */
    const val MAX_LOTS = 2
    /** The gross rupees a LOT at which the lock starts, and its step. */
    const val ARM = 1500.0
    const val STEP = 1000.0
    /** Out this many minutes after the fill (the fill minute counted), at that minute's close. */
    const val TMAX = 90
    /** The resting disaster stop, a fraction of the fill: the app's own for live copies ([LiveMirror.DISASTER_PCT]); the research had none. */
    val DISASTER_STOP: Double = LiveMirror.DISASTER_PCT
    /** The gate: f_ret5 at or above this is taken (T3's training threshold, C/frozen_rules.json). */
    const val GATE = 0.0010168349798553855

    const val RULE = "R72 Breadth Donchian: a break is refused when the index moved less than 0.102% its way in the 5 minutes before it " +
        "(unknown: taken); 2 lots when R211's sizing model scores it at or above its cut, else 1 (unscored, BANKNIFTY included: 2; never more " +
        "than your lots setting, and the cash and cheaper-strike rules as always); once the best price is +₹1,500 a lot (gross) above the fill " +
        "the stop rises to +₹500 a lot, then ₹1,000 a lot more for each further ₹1,000 a lot; no rule stop (the research had none): only a " +
        "−80% disaster stop rests at Zerodha; no target; out 90 minutes after the fill; square-off 15:15; R72's −15% stop, +30% target, L25 " +
        "ladder, 30-minute exit and V4 / V5 are off for these trades; paper and live"
    const val RECORD = "R211 C / W (C-L1590-R33-SLR-nr), whole lots, 2x costs, Apr 2025 - Nov 2026: 1,298 trades (1,076 at 2 lots, 222 at 1), " +
        "73.0% won, +₹13,58,343, max drawdown ₹61,014; R72 today over the same three blocks (its own 1,819 trades, not these 1,298) made " +
        "+₹3,34,454 at 1 lot and +₹7,38,117 at 2 lots (paired p 0.0011 against 2 lots, in-sample). That row was priced on R202's walk of R72's " +
        "own 30-minute exits, not re-walked: the app holds a combo trade's side up to 90 minutes, so it takes fewer trades than the row (R211 C's " +
        "re-walked figure ₹11.82 lakh against ₹13.09 lakh not re-walked, on linear lots), and its paper and live records will not be comparable " +
        "to ₹13.58 lakh. It FAILED the gates: the joint Benjamini-Hochberg over 5,680 rows had no finalist (min q 0.148); " +
        "its walk-forward version fails T1; the 1-lot core fails its neighbours and the 90-minute hold is at the grid's edge; it was never " +
        "priced on 2021 - 2024, where R72 itself lost every year (2,934 trades, −₹3.24 lakh at 2x); the sizing alone adds nothing reliable " +
        "(p 0.36); a ₹50,000 account at lots 2 ends at ₹11.85 lakh but fell 73.9%, to ₹16,867 in Apr 2025, and its Monte Carlo chance of " +
        "falling to ₹25,000 is 25.6%; pre-T1 not scored. On the phone (R211 X): one model (T3's) with 14 of its 51 inputs median-filled - " +
        "out of sample (T3, 307 trades) its lots match the research's on 94.1% of them and the combination makes ₹3,48,057 instead of " +
        "₹3,73,086 (all 1,298 trades of Apr 2025 - Nov 2026: ₹13,07,274); its median-filled inputs lean to 2 lots (1,112 two-lot trades against the " +
        "research's 1,076; T3 272 against 270)"
    /** R211 X (X/r211xstop.py): the combination re-priced with the resting stop added, 2x, whole lots, T1 - T3. */
    const val STOP_RECORD = "with the −80% disaster stop: 1,298 trades, 73.0% won, +₹13,58,343 (T1 ₹5,86,221 / T2 ₹3,99,037 / T3 ₹3,73,086) - " +
        "the same as with no stop: no trade reached it (a −30% stop would have cost ₹1,38,773 and 98 trades); priced on R202's walk, not " +
        "re-walked: the app's 90-minute hold of a side takes fewer trades, so its record will not be comparable"

    /** The exits of a trade that entered with it; [lotQty] is ONE lot's quantity (the lock's rupees are per lot, at 1 and 2 lots alike). */
    fun exits(lotQty: Int): PassedArms.PremiumExits = PassedArms.PremiumExits(stop = DISASTER_STOP, target = null, tmaxMinutes = TMAX,
        steps = emptyList(), squareOff = DonchianArm.SQUARE_OFF, rsLock = PassedArms.RsLock(ARM, STEP, lotQty.coerceAtLeast(1)))

    /** The best price at which the first lock is earned (+Rs 1,500 a lot gross) for a fill at [entry] on a lot of [lotQty]. */
    fun firstTrigger(entry: Double, lotQty: Int): Double = entry + ARM / lotQty.coerceAtLeast(1)

    /** Whether the arm [source] is the one it covers: R72 Breadth Donchian, by source (never by name). */
    fun covers(source: String): Boolean = source == BreadthDonchianArm.SOURCE

    /** The exit in words for a trade filled at [entry] on a lot of [lotQty], at [lots] lots. */
    fun words(entry: Double, lotQty: Int, lots: Int): String =
        "$LABEL: $lots lot${if (lots == 1) "" else "s"}; disaster stop %.2f (−80%%, the research had none); +₹500 a lot locked from %.2f, then up ₹1,000 a lot a step; no target; out after $TMAX minutes".format(
            java.util.Locale.ENGLISH, entry * (1 - DISASTER_STOP), firstTrigger(entry, lotQty))

    // ---- the gate: f_ret5 --------------------------------------------------------------------------------------------------------------

    /**
     * R199's `last_valid(c, t, 4, positive=True)`: the close at the largest row in [t - 4, t] (never before row 0) that is printed and above
     * zero; NaN if none or t < 0.
     */
    internal fun lastValid(c: DoubleArray, t: Int, back: Int = 4): Double {
        if (t < 0) return Double.NaN
        val hi = minOf(t, c.size - 1)
        var j = hi
        while (j >= maxOf(t - back, 0)) { val v = c[j]; if (v.isFinite() && v > 0) return v; j-- }
        return Double.NaN
    }

    /** R199's `ret_dir(c, t, k, side)`: side x (close at t / close at t - k, less 1), each by [lastValid]; NaN when t - k < 0 or a close is missing. */
    internal fun retDir(c: DoubleArray, t: Int, k: Int, side: Int): Double {
        if (t - k < 0 || side == 0) return Double.NaN
        val a = lastValid(c, t); val b = lastValid(c, t - k)
        if (!a.isFinite() || !b.isFinite()) return Double.NaN
        return side * (a / b - 1.0)
    }

    /**
     * f_ret5 of a break entering at row [er] (its signal minute is er - 1) on [side], from the index's own minutes today [today] (rows below
     * [er] only: nothing from the entry minute on is read). NaN: unknown (no minutes, the day's first 5 minutes, a close missing).
     */
    fun ret5(today: PassedArms.DayBars?, er: Int, side: Int): Double = if (today == null) Double.NaN else retDir(today.c, er - 1, 5, side)

    /** The gate's verdict: true taken, false refused (below [GATE]), null unknown (taken, as the research took a missing f_ret5). */
    fun gatePasses(ret5: Double): Boolean? = if (!ret5.isFinite()) null else ret5 >= GATE

    /** Why the gate refused a break moving [ret5]. */
    fun refusedWords(ret5: Double): String =
        "R72 combo's 5-minute move gate: the index moved %+.3f%% its way in the 5 minutes before the break, under +%.3f%% ($STATUS)".format(
            java.util.Locale.ENGLISH, ret5 * 100, GATE * 100)

    /** The words for a break taken because its 5-minute move is unknown. */
    const val UNKNOWN_WORDS = "R72 combo's 5-minute move gate could not tell (the day's first 5 minutes, or a close not printed), so the break " +
        "is taken as before (the research took a missing move)"

    // ---- the size: L's model -----------------------------------------------------------------------------------------------------------

    /** One raw R72 candidate today (R200's candidate counts read them): its index, entry row and side (+1 call, -1 put). */
    data class Cand(val und: String, val er: Int, val side: Int)

    /**
     * One break to size. [und] / [side] of [date] entering at row [er]; [series] each index's continuous 5-minute series (the earlier
     * sessions' bars, oldest first, then today's closed ones - as R72's own signals read them); [today] each index's minutes today; [vixToday]
     * India VIX's minutes today and [vixPrevClose] its last close of the session before; [expiries] the index's option expiries (any order);
     * [isSession] whether a day is a trading session; [raw] today's raw R72 candidates on the model's four indices (every R72 break, taken
     * or not); [prevSession] the trading session before [date] by the calendar (null: not checked) - when the series' last earlier session
     * is another day (a stale history), the two inputs read from it (f_gap, f_prev_range) are left missing. Only rows below [er] of today's
     * minutes and bars that closed by then are read.
     */
    class SizeInput(val und: String, val date: LocalDate, val er: Int, val side: Int,
                    val series: Map<String, List<PassedArms.Bar5>>, val today: Map<String, PassedArms.DayBars?>,
                    val vixToday: PassedArms.DayBars?, val vixPrevClose: Double, val expiries: List<LocalDate>,
                    val isSession: (LocalDate) -> Boolean, val raw: List<Cand>, val prevSession: LocalDate? = null)

    object Size {
        /** The model's own indices (R199's R72 rows: no BANKNIFTY). */
        val MODEL_INDICES = listOf("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
        /** The five R72 reads together (breadth). */
        private val FIVE = BreadthDonchianArm.UNDERLYINGS
        /** The inputs the phone cannot compute at the break (option-chain data): each takes its training median. */
        val APP_MISSING = listOf("f_atm_iv", "f_iv_chg_0920", "f_str_0920", "f_fk_park", "f_fk_semi", "f_oi_own_chg15", "f_oi_own_chg30",
            "f_oi_opp_chg15", "f_oi_opp_chg30", "f_pcr3", "f_opt_vol5", "nf_iv_pct20", "nf_vix_pct20", "nf_prem_proxy")
        private val SEBI_CHANGE: LocalDate = LocalDate.of(2024, 11, 20)
        private const val BREAK_ATR_LEN = 14

        private fun idx(name: String): Int = R72ComboModel.FEATURES.indexOf(name).also { check(it >= 0) { name } }

        /**
         * Every input of [x] in [R72ComboModel.FEATURES]' order; NaN where unknown (and always for [APP_MISSING]). Research: R199
         * (research/hunt/r199_ml_signals/data/r72data.py `breaks` / `row_features`, features.py) and R200
         * (research/hunt/r200_overnight/r72/r200data.py `lake_row`, `candidate_features`, `simple_features`), line for line. Pure.
         */
        fun features(x: SizeInput): DoubleArray {
            val out = DoubleArray(R72ComboModel.FEATURES.size) { Double.NaN }
            fun put(n: String, v: Double) { out[idx(n)] = v }
            val s = x.side
            val t = x.er - 1
            val me = x.today[x.und]
            val cl = me?.c
            // The break's own 5-minute bar (bar b = er / 5 - 1) in its continuous series.
            val b = x.er / 5 - 1
            val ser = x.series[x.und].orEmpty()
            val i = ser.indexOfLast { it.date == x.date && it.b == b }
            val bar = ser.getOrNull(i)
            put("f_brk_atr", if (i >= 0) breakStrength(ser, i, s) else Double.NaN)
            put("f_wick", if (bar != null) BreadthDonchianArm.opposingWick(bar, s) else Double.NaN)
            put("f_body", if (bar != null) bodyShare(bar, s) else Double.NaN)
            if (cl != null) {
                put("f_ret5", retDir(cl, t, 5, s)); put("f_ret15", retDir(cl, t, 15, s)); put("f_ret60", retDir(cl, t, 60, s))
                val (hi, lo) = hiLo(me, t)
                val px = lastValid(cl, t)
                put("f_day_range", if (hi.isFinite() && px.isFinite()) (hi - lo) / px else Double.NaN)
                put("f_dist_high", if (hi.isFinite() && px.isFinite()) (hi - px) / px else Double.NaN)
                put("f_dist_low", if (lo.isFinite() && px.isFinite()) (px - lo) / px else Double.NaN)
            }
            // The session before today (its last close, high and low) and today's first open.
            val prev = ser.filter { it.date.isBefore(x.date) }.let { l -> l.lastOrNull()?.date?.takeIf { x.prevSession == null || it == x.prevSession }
                ?.let { d -> l.filter { it.date == d } } }
            val pc = prev?.lastOrNull { it.close.isFinite() && it.close > 0 }?.close ?: Double.NaN
            val ph = prev?.mapNotNull { it.high.takeIf { h -> h.isFinite() } }?.maxOrNull() ?: Double.NaN
            val pl = prev?.mapNotNull { it.low.takeIf { l -> l.isFinite() } }?.minOrNull() ?: Double.NaN
            val fo = firstOpen(me, t)
            put("f_gap", if (fo.isFinite() && pc.isFinite() && pc > 0) s * (fo / pc - 1.0) else Double.NaN)
            put("f_prev_range", if (ph.isFinite() && pl.isFinite() && pc.isFinite() && pc > 0) (ph - pl) / pc else Double.NaN)
            put("f_breadth5", breadth(x.series, s, x.date, b, 1))
            put("f_breadth15", breadth(x.series, s, x.date, b, 3))
            val vx = x.vixToday?.let { lastValid(it.c, t) } ?: Double.NaN
            put("f_vix", vx)
            put("f_vix_chg", if (vx.isFinite() && x.vixPrevClose.isFinite() && x.vixPrevClose > 0) vx / x.vixPrevClose - 1.0 else Double.NaN)
            put("f_minute", x.er.toDouble())
            val exp = x.expiries.distinct().sorted()
            val next = exp.firstOrNull { !it.isBefore(x.date) }
            put("f_dte", if (next == null) Double.NaN else sessionsAfter(x.date, next, x.isSession).toDouble())
            put("f_monthly", if (next == null) Double.NaN else if (exp.filter { it.isAfter(next) }.take(6).any { it.year == next.year && it.month == next.month }) 0.0 else 1.0)
            put("f_weekday", (x.date.dayOfWeek.value - DayOfWeek.MONDAY.value).toDouble())
            put("f_era", if (!x.date.isBefore(SEBI_CHANGE)) 1.0 else 0.0)
            for (u in MODEL_INDICES) put("idx_$u", if (x.und == u) 1.0 else 0.0)
            put("side_call", if (s > 0) 1.0 else 0.0)
            lake(x, out)
            // R200's candidate counts: today's raw candidates with an entry row strictly before this one.
            val e = x.raw.filter { it.er < x.er }
            val same = e.filter { it.und == x.und }
            put("nf_nbrk_idx", same.size.toDouble()); put("nf_nbrk_opp", same.count { it.side != s }.toDouble())
            put("nf_nbrk_all", e.size.toDouble())
            put("nf_since_last", same.maxOfOrNull { it.er }?.let { (x.er - it).toDouble() } ?: Double.NaN)
            put("nf_brk_breadth", out[idx("f_brk_atr")] * out[idx("f_breadth5")])
            for (n in APP_MISSING) put(n, Double.NaN)
            return out
        }

        /** R200's `lake_row` (its seven index-minute inputs) into [out]. */
        private fun lake(x: SizeInput, out: DoubleArray) {
            fun put(n: String, v: Double) { out[idx(n)] = v }
            val me = x.today[x.und] ?: return
            val t = x.er - 1
            val s = x.side
            val ok = (0..minOf(t, me.c.size - 1)).map { me.c[it] }.filter { it.isFinite() }
            val firstOpen = (0..minOf(t, me.o.size - 1)).map { me.o[it] }.firstOrNull { it.isFinite() } ?: Double.NaN
            if (ok.size >= 2 && firstOpen.isFinite()) {
                val dc = (1 until ok.size).map { ok[it] - ok[it - 1] }
                val tot = dc.sumOf { abs(it) }
                put("nf_er_day", if (tot > 0) s * (ok.last() - ok.first()) / tot else Double.NaN)
                val nz = dc.filter { it != 0.0 }
                put("nf_trend_share", if (nz.isEmpty()) Double.NaN else nz.count { Math.signum(it).toInt() == s }.toDouble() / nz.size)
                val w = ok.takeLast(31)
                val r = (1 until w.size).map { ln(w[it]) - ln(w[it - 1]) }
                put("nf_rv30", if (r.size >= 5) std1(r) * 1e4 else Double.NaN)
            }
            fun ret(c: DoubleArray?, a: Int, b: Int): Double {
                if (c == null || a < 0) return Double.NaN
                val p = lastValid(c, b); val q = lastValid(c, a)
                return if (p.isFinite() && q.isFinite()) p / q - 1.0 else Double.NaN
            }
            val own5 = s * ret(me.c, t - 5, t)
            val ownLag = s * ret(me.c, t - 10, t - 5)
            fun oth(u: String, a: Int, b: Int): Double = x.today[u]?.takeIf { u != x.und }?.let { s * ret(it.c, a, b) } ?: Double.NaN
            if (x.und == "BANKNIFTY") { put("nf_lead_bn5", 0.0); put("nf_lag_bn", 0.0) }
            else { put("nf_lead_bn5", oth("BANKNIFTY", t - 5, t) - own5); put("nf_lag_bn", oth("BANKNIFTY", t - 10, t - 5) - ownLag) }
            put("nf_lead_nf5", if (x.und == "NIFTY") 0.0 else oth("NIFTY", t - 5, t) - own5)
            val xs = FIVE.filter { it != x.und }.map { oth(it, t - 5, t) }.filter { it.isFinite() }
            put("nf_xret5", if (xs.isEmpty()) Double.NaN else xs.average() - own5)
        }

        /** numpy's std with ddof 1. */
        private fun std1(r: List<Double>): Double {
            val m = r.average()
            return sqrt(r.sumOf { (it - m) * (it - m) } / (r.size - 1))
        }

        /** Today's high and low over rows 0 .. [t] (NaN, NaN when none). */
        private fun hiLo(d: PassedArms.DayBars, t: Int): Pair<Double, Double> {
            var hi = Double.NaN; var lo = Double.NaN
            for (r in 0..minOf(t, d.h.size - 1)) {
                val h = d.h[r]; val l = d.l[r]
                if (h.isFinite()) hi = if (hi.isNaN()) h else maxOf(hi, h)
                if (l.isFinite()) lo = if (lo.isNaN()) l else minOf(lo, l)
            }
            return if (hi.isNaN() || lo.isNaN()) Double.NaN to Double.NaN else hi to lo
        }

        /** Today's first printed open at or before row [t] (R199's daily first open: the 09:15 minute's, or the first printed). */
        private fun firstOpen(d: PassedArms.DayBars?, t: Int): Double {
            if (d == null) return Double.NaN
            for (r in 0..minOf(t, d.o.size - 1)) if (d.o[r].isFinite()) return d.o[r]
            return Double.NaN
        }

        /** R199's `body_share`: (close - open) / range for a call, (open - close) / range for a put; NaN on a flat or unknown bar. */
        internal fun bodyShare(bar: PassedArms.Bar5, side: Int): Double {
            if (side == 0 || !(bar.open.isFinite() && bar.high.isFinite() && bar.low.isFinite() && bar.close.isFinite())) return Double.NaN
            val rng = bar.high - bar.low
            if (!(rng > 0)) return Double.NaN
            return (if (side > 0) bar.close - bar.open else bar.open - bar.close) / rng
        }

        /**
         * R195's `break_strength` (research/hunt/r195_pr19_forward/r195rules.py): (close - the previous 20 bars' highest high) / ATR for a
         * call, (their lowest low - close) / ATR for a put; ATR = the mean true range of bars i-13 .. i (at least 5 known). NaN with too
         * little history or ATR <= 0.
         */
        internal fun breakStrength(ser: List<PassedArms.Bar5>, i: Int, side: Int): Double {
            val n = DonchianArm.LOOKBACK
            if (side == 0 || i < n || i >= ser.size) return Double.NaN
            val w = ser.subList(i - n, i)
            if (w.any { !it.high.isFinite() || !it.low.isFinite() } || !ser[i].close.isFinite()) return Double.NaN
            var sum = 0.0; var k = 0
            for (j in maxOf(0, i - BREAK_ATR_LEN + 1)..i) {
                val h = ser[j].high; val l = ser[j].low
                if (!h.isFinite() || !l.isFinite()) continue
                val pc = if (j > 0) ser[j - 1].close else Double.NaN
                sum += if (pc.isFinite()) maxOf(h - l, abs(h - pc), abs(l - pc)) else h - l
                k++
            }
            if (k < minOf(5, BREAK_ATR_LEN)) return Double.NaN
            val atr = sum / k
            if (!(atr > 0)) return Double.NaN
            val c = ser[i].close
            return if (side > 0) (c - w.maxOf { it.high }) / atr else (w.minOf { it.low } - c) / atr
        }

        /**
         * R199's `breadth_count(flags[side], rs, r, span)`: of the five indices, how many made a raw Donchian-20 break that way on any of
         * today's bars max(0, b - span + 1) .. b. NaN when any index cannot be told (no series, its bar b not in, a window bar missing with
         * no break found, or under 20 bars before one) - the research had every bar; such an input takes its training median.
         */
        internal fun breadth(series: Map<String, List<PassedArms.Bar5>>, side: Int, date: LocalDate, b: Int, span: Int): Double {
            if (side == 0) return Double.NaN
            val from = maxOf(0, b - span + 1)
            var n = 0
            for (u in FIVE) {
                val s = series[u] ?: return Double.NaN
                if (s.indexOfLast { it.date == date && it.b == b } < 0) return Double.NaN
                var hit = false; var short = false
                for (j in from..b) {
                    val i = s.indexOfLast { it.date == date && it.b == j }
                    if (i < DonchianArm.LOOKBACK) { short = true; continue }
                    if (DonchianArm.sideAt(s, i) == side) { hit = true; break }
                }
                if (hit) n++ else if (short) return Double.NaN
            }
            return n.toDouble()
        }

        /** R199's `dte_trading`: trading sessions after [d] up to and including [expiry] (0 on an expiry day). */
        internal fun sessionsAfter(d: LocalDate, expiry: LocalDate, isSession: (LocalDate) -> Boolean): Int {
            var n = 0
            var x = d.plusDays(1)
            while (!x.isAfter(expiry)) { if (isSession(x)) n++; x = x.plusDays(1) }
            return n
        }

        /** The model's score of the inputs [f] (a missing one takes its training median; standardised; clipped to +/- 6; logistic). */
        fun score(f: DoubleArray): Double {
            require(f.size == R72ComboModel.FEATURES.size)
            var z = R72ComboModel.INTERCEPT
            for (k in f.indices) {
                val v = if (f[k].isFinite()) f[k] else R72ComboModel.MEDIAN[k]
                val s = ((v - R72ComboModel.MEAN[k]) / R72ComboModel.SCALE[k]).coerceIn(-R72ComboModel.CLIP, R72ComboModel.CLIP)
                z += s * R72ComboModel.COEF[k]
            }
            return 1.0 / (1.0 + exp(-z.coerceIn(-500.0, 500.0)))
        }

        /**
         * The score of [x], or null when the research could not score it either: an index the model was not trained on (BANKNIFTY). A feed
         * gap - the index's own minutes, or its close at the signal minute, missing (the research's rows always had them) - is not "unscored":
         * it throws [FeedGap], a failure (the app then buys 1 lot, the lower-risk side; second review, 1 Dec 2026). Pure.
         */
        fun scoreOf(x: SizeInput): Double? {
            if (x.und !in MODEL_INDICES) return null
            val me = x.today[x.und] ?: throw FeedGap("${x.und}'s minutes are not in")
            if (!lastValid(me.c, x.er - 1).isFinite()) throw FeedGap("${x.und}'s close at the signal minute is missing")
            return score(features(x)).takeIf { it.isFinite() } ?: throw FeedGap("the score is not a number")
        }

        /** A break the sizing cannot score because its inputs are missing (a feed gap): a failure, never "unscored". */
        class FeedGap(why: String) : IllegalStateException(why)

        /** The lots for a score: [MAX_LOTS] at or above the cut, 1 below it, [MAX_LOTS] when unscored (as the research). */
        fun lots(score: Double?): Int = if (score == null || score.isNaN() || score >= R72ComboModel.CUT) MAX_LOTS else 1

        /** The sizing in words, for the trade's line. */
        fun words(score: Double?): String = when {
            score == null || score.isNaN() -> "R72 combo's sizing does not score it (BANKNIFTY, no model rows): $MAX_LOTS lots, as the research"
            score >= R72ComboModel.CUT -> "R72 combo's sizing scored it %.3f, at or above %.4f: $MAX_LOTS lots".format(java.util.Locale.ENGLISH, score, R72ComboModel.CUT)
            else -> "R72 combo's sizing scored it %.3f, under %.4f: 1 lot".format(java.util.Locale.ENGLISH, score, R72ComboModel.CUT)
        }
    }

}
