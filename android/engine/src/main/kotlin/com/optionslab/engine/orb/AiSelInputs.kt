package com.optionslab.engine.orb

import java.time.LocalDate
import kotlin.math.abs
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * The AI selector's inputs as the PHONE can compute them (research R250, 11 Dec 2026): every proposal of one session - 16 proposers on
 * the five indices - with the model's inputs, held number for number to the research's own reference `day_frame(W, d, cols, k=20, upto=m)`
 * (research/ai_trader/r250ref.py, branch claude/ai-trader-20261209; fixtures: android/tools/ai_sel_frame_fixture.py). Nothing here trades:
 * [frame] only says what the proposers propose and what the model would be shown.
 *
 * What it reads ([DayIn]): the five indices' minute bars of today and the [K] sessions before, India VIX of today and its last close,
 * the days to expiry, the scheduled events and NSE's participant file published before today. Nothing from the option chain: those
 * inputs (and VIX's one-year percentile) are the 45 the phone leaves blank, so they are not columns here.
 *
 * What is ported, function for function (the research's code is the specification; where it leans on pandas / numpy, their arithmetic
 * is mirrored step by step, because a rolling mean there is an online add-and-remove sum whose last digits depend on the order):
 *
 *  - r235meta `bars` ([bars5]: the continuous 5-minute bars, [NB] a session) and `proposers` ([proposers]: DON20, ORB15, PDHL, EMA, ST,
 *    RSI, BB, SWEEP, PIVOT, BIGBAR, ENGULF) and the BREADTH rule of `proposals` (4 of the indices breaking Donchian the same way, never
 *    on BANKNIFTY, only from the index's 100th bar of ITS series);
 *  - r236ind `indicators` ([indicators]: supply / demand zones, reversal pivots, and the proposers SDZ, PIVBRK, PIVREJ);
 *  - r245gex `tl_feats` ([trendLines]);
 *  - r230features `day_features` ([dayFeatures]) with r250ref's `_ctx` ([ctx]): the minute inputs of the day;
 *  - R52's rule (r242arms `r52_signals`): the open outside the previous session's TPO value area ([OovArm.valueArea], which is h37's
 *    `profile_levels` - the test holds the two equal on the fixtures), confirmed by the first 5-minute bar's close;
 *  - the library's 55 indicators (r237lib `library`) are NOT here: [frame] takes them as a function (their own port is AiSelLib,
 *    on branch claude/ai-trader-20261209 with its own parity test; the test here hands the research's values in).
 *
 * The reference's quirks, kept exactly (each one matters for a live arm, so each is said):
 *
 *  - a proposal at bar b (decided at minute dm = 5b + 4, the bar's last) reads its minute inputs at minute 5b, the bar's FIRST minute,
 *    and only when the index printed a close at that very minute; else every minute input of the proposal is blank, the day's
 *    constants included;
 *  - a proposal before 09:30 (dm < 15: R52 at 09:19, and any proposer on the day's first three bars) gets only the day's constants
 *    ([DAILY]) and its `s_fut_net_fii` stays blank (the model was trained that way);
 *  - `confluence` counts the OTHER proposers on the same index and side within the last 15 minutes among all proposals of the frame
 *    (the Donchian ones and R52 included);
 *  - R52 is dropped on its index's own expiry day (days to expiry 0); an unknown days-to-expiry does not drop it;
 *  - with [DayIn.upto] only today's minutes up to it are known (later ones are blanked here, whatever the caller passed) and only
 *    proposals decided by then (dm <= upto) are returned; a bar still forming is in the series (as the reference's), but its own
 *    proposals are not returned until its last minute is in;
 *  - the series starts [K] sessions back: every warm-up (EMAs, Supertrend, the zones, the 20-bar channels of the first session) starts
 *    there, as the reference's `mini` - so the inputs are the PHONE's, not the research's whole-history ones, and a caller that hands
 *    fewer than [K] earlier sessions gets another warm-up (more than [K] are cut to [K]). Measured on the reference, 11 Dec 2026
 *    (2026-07-23 and 2026-11-09): 15 or 19 sessions give the same proposals and the same inputs to 1e-9; 40 or the whole history
 *    change only the pivots' distances (a pivot older than 20 sessions that no bar has traded through is unknown here) and, in the 9th
 *    digit, a few of the library's inputs;
 *  - an index with fewer than [MIN_SESSIONS] earlier sessions has no minute inputs at all (its proposals still come);
 *  - a session missing from an index's list shortens its history silently: "the session before" (R52's value area, yesterday's high /
 *    low / close, the 14-session mean range) is simply the one before in the list - the caller owns the calendar;
 *  - `br_up15` and its like are 0 (not blank) while no index has a 15-minute return yet, as numpy's count over nothing;
 *  - a 5-minute bar is a row as soon as one of its minutes has a close, so with `upto` inside a bar the indicators of that bar are
 *    made from its minutes so far (nothing of it is returned, see above);
 *  - the reference gives no minute inputs to an index on a session without options in the research lake (`hasopt`); every session
 *    since 2024 has them, so there is no such switch here;
 *  - the reference leaves three of the 45 blank inputs NOT blank (atm_vol5_lots 0, liq_rng5 0, liq_zero15 15: r230features on an
 *    all-missing chain), where R250's study blanked all 45; they are not columns here - whoever scores the 217-input model from
 *    these 172 must leave all 45 blank, as the study did.
 *
 * Signal source: the index's own bars (the default); VIX, the calendar and the participant file are context. Pure: no clock, no I/O,
 * no shared state.
 */
object AiSelInputs {
    /** The five indices in the research's order (`r230data.UNDS`): `und_id` is the place in it. */
    val UNDS: List<String> = listOf("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
    /** The 16 proposers (`r246enh.STRATS16`): `strat_id` is the place in it. */
    val STRATS16: List<String> = listOf("DON20", "BREADTH", "ORB15", "PDHL", "EMA", "ST", "RSI", "BB", "SWEEP", "PIVOT", "BIGBAR", "ENGULF",
        "SDZ", "PIVBRK", "PIVREJ", "R52")
    /** Sessions of minute history before today (`r250ref.K_PHONE`). */
    const val K = 20
    /** 5-minute bars a session (`r235meta.NB`). */
    const val NB = 75
    /** A proposal's entry minute dm + 1 must lie in FIRST_E .. LAST_E (`r235meta`): the last bar proposing is the 14:40 one. */
    const val FIRST_E = 5
    const val LAST_E = 330
    /** Earlier sessions an index needs for its minute inputs (`_ctx`: None before the 16th session). */
    const val MIN_SESSIONS = 15
    private const val N = PassedArms.Session.N
    private val NAN = Double.NaN

    /** The day's constants a proposal before 09:30 still gets (`r246enh.DAILY`). */
    val DAILY: Set<String> = setOf("gap", "prev_rng_atr", "atr_pct", "weekday", "dte", "is_expiry", "call_net_client", "call_net_fii",
        "fut_net_client", "fut_net_fii", "put_net_client", "put_net_fii", "ev_budget", "ev_rbi", "ev_fomc_overnight")
    /** NSE's participant inputs and the event flags ([DayIn.part], [DayIn.events]). */
    val PART: List<String> = listOf("call_net_client", "call_net_fii", "fut_net_client", "fut_net_fii", "put_net_client", "put_net_fii")
    val EVENTS: List<String> = listOf("ev_budget", "ev_rbi", "ev_fomc_overnight")
    /** [dayFeatures]' inputs the phone computes (r230features' less the chain's and VIX's one-year percentile). */
    val DAY_COLS: Set<String> = setOf("r1", "r5", "r15", "r30", "r60", "r_open", "gap", "pos_day", "rng_so_far_atr", "d_pdh_atr", "d_pdl_atr",
        "d_pdc_atr", "prev_rng_atr", "atr_pct", "c_ema20", "ema20_60", "rv15", "er15", "rv60", "er60", "minute", "weekday", "vix",
        "vix_chg_day", "vix_chg15", "vix_vs_prev", "dte", "is_expiry", "br_up15", "br_up60", "br_upopen", "br_mean15") + PART + EVENTS
    /** r236ind's inputs without the abnormal-volume ones (the index has no volume), and r245gex's trend lines. */
    val IND_COLS: List<String> = listOf("sd_dem_dist", "sd_sup_dist", "sd_in_dem", "sd_in_sup", "pv_res_dist", "pv_sup_dist")
    val TL_COLS: List<String> = listOf("tl_sup_dist", "tl_res_dist", "tl_sup_slope", "tl_res_slope")
    /** The signed twins s_<name> = side x name (`r235meta.SIGNED`, the phone's part) and side x (name - middle) (`SIGNED_C`). */
    private val SIGNED = setOf("r5", "r15", "r60", "r_open", "c_ema20", "ema20_60", "d_pdc_atr")
    private val SIGNED_C = mapOf("pos_day" to 0.5, "br_up15" to 0.5)
    /** The library's names start so (r250ref); its inputs with no direction have no signed twin, and some are centred (`r237lib`). */
    private val LIB_PREFIX = listOf("ma_", "os_", "ch_", "mv_", "tr_", "vo_", "mo_")
    private val LIB_UNSIGNED = setOf("os_kurt20", "os_tdi", "os_vhf28", "os_volratio14")
    private val LIB_CENTER = mapOf("os_lrsi" to 0.5, "os_dem14" to 0.5, "os_estoch" to 0.5, "os_imi14" to 50.0, "os_rmi" to 50.0, "os_rvi" to 50.0,
        "os_crsi" to 50.0, "os_tii" to 50.0, "os_rrsi14" to 50.0, "ch_don20" to 0.5, "ch_accel20" to 0.5, "ch_starc" to 0.5, "ch_mac20" to 0.5)

    /**
     * One session as the phone knows it. [bars]: per index its earlier sessions, oldest first, then today (an index with no entry is
     * missing that day; the last one must be [date]'s). [vixToday]: 375 minutes, NaN where VIX did not print. [vixPrev]: the mean of
     * the last 30 minutes (those that printed) of the VIX session before. [part]: the six participant inputs ([PART]) of the file
     * published before today; [dte]: days to expiry per index; [events]: the three flags ([EVENTS]) - a name not there is unknown
     * (NaN). [upto]: the last known minute of today (0 .. 374; 374: the whole day).
     */
    class DayIn(val date: LocalDate, val bars: Map<String, List<PassedArms.DayBars>>, val vixToday: DoubleArray, val vixPrev: Double,
                val part: Map<String, Double>, val dte: Map<String, Double>, val events: Map<String, Double>, val upto: Int)

    /** A proposal: [strat] on [und] at bar [b], decided at minute [dm] (5b + 4), [side] +1 call / -1 put; [x] in the order of the columns. */
    class Proposal(val strat: String, val und: String, val b: Int, val dm: Int, val side: Int, val x: DoubleArray)

    // ---- pandas and numpy, step for step -------------------------------------------------------------------------------------

    private fun nans(n: Int) = DoubleArray(n) { NAN }
    /** pandas' windows read an infinity as missing. */
    private fun noInf(v: DoubleArray) = DoubleArray(v.size) { if (v[it].isInfinite()) NAN else v[it] }
    /** `shift(k)` / r230features `_lag`: the value k places earlier (NaN before that). */
    internal fun lag(x: DoubleArray, k: Int) = DoubleArray(x.size) { if (it >= k) x[it - k] else NAN }

    /**
     * pandas `rolling(w).mean()` (min_periods = w): `roll_mean`'s running Kahan sum, a value added as it enters the window and removed
     * as it leaves, from the series' first value on; a window of one repeated value gives that value; NaN until w values are in it.
     */
    internal fun rollMean(values: DoubleArray, w: Int): DoubleArray {
        val v = noInf(values)
        val out = nans(v.size)
        var nobs = 0; var sum = 0.0; var neg = 0; var ca = 0.0; var cr = 0.0; var same = 0; var prev = NAN
        for (i in v.indices) {
            if (i >= w) {
                val x = v[i - w]
                if (x == x) { nobs--; val y = -x - cr; val t = sum + y; cr = t - sum - y; sum = t; if (x.toRawBits() < 0) neg-- }
            }
            val x = v[i]
            if (x == x) {
                nobs++; val y = x - ca; val t = sum + y; ca = t - sum - y; sum = t
                if (x.toRawBits() < 0) neg++
                same = if (x == prev) same + 1 else 1
                prev = x
            }
            if (nobs >= w) {
                val r = sum / nobs
                out[i] = if (same >= nobs) prev else if (neg == 0 && r < 0) 0.0 else if (neg == nobs && r > 0) 0.0 else r
            }
        }
        return out
    }

    /** `roll_var`'s state (pandas 3.0): Welford's running mean and sum of squares with Kahan's correction, rebuilt when it turns unstable. */
    private class VarState {
        var nobs = 0.0; private set
        var ss = 0.0; private set
        var unstable = false
        private var mean = 0.0; private var ca = 0.0; private var cr = 0.0
        fun reset() { nobs = 0.0; mean = 0.0; ss = 0.0; ca = 0.0; cr = 0.0 }
        fun add(x: Double) {
            if (x != x) return
            val before = ss
            nobs += 1.0
            val pm = mean - ca; val y = x - ca; val t = y - mean
            ca = t + mean - y
            mean += t / nobs
            ss += (x - pm) * (x - mean)
            if (before * VAR_TOL > ss) unstable = true
        }
        fun remove(x: Double) {
            if (x != x) return
            val before = ss
            nobs -= 1.0
            if (nobs != 0.0) {
                val pm = mean - cr; val y = x - cr; val t = y - mean
                cr = t + mean - y
                mean -= t / nobs
                ss -= (x - pm) * (x - mean)
                if (before * VAR_TOL > ss) unstable = true
            } else { mean = 0.0; ss = 0.0; unstable = false }
        }
    }

    /** pandas' `InvCondTol`: a sum of squares that fell below this share of itself has lost its digits (float64's epsilon x 1000). */
    private const val VAR_TOL = 2.220446049250313e-16 * 1e3

    /** pandas `rolling(w).std(ddof=0)` (min_periods = w): the root of `roll_var`, a variance below zero read as zero. */
    internal fun rollStd(values: DoubleArray, w: Int): DoubleArray {
        val v = noInf(values)
        val out = nans(v.size)
        val s = VarState()
        for (i in v.indices) {
            if (i >= w) s.remove(v[i - w])
            s.add(v[i])
            if (s.unstable) { s.reset(); for (j in max(i - w + 1, 0)..i) s.add(v[j]); s.unstable = false }
            if (s.nobs >= w) { val q = s.ss / s.nobs; out[i] = if (q < 0) 0.0 else sqrt(q) }
        }
        return out
    }

    /** pandas `rolling(w).max()` / `.min()` (min_periods = w): NaN until the window is full, and while it holds a missing value. */
    internal fun rollMax(values: DoubleArray, w: Int): DoubleArray {
        val v = noInf(values)
        return DoubleArray(v.size) { i -> if (i < w - 1) NAN else { var m = v[i]; for (j in i - w + 1 until i) m = max(m, v[j]); m } }
    }

    internal fun rollMin(values: DoubleArray, w: Int): DoubleArray {
        val v = noInf(values)
        return DoubleArray(v.size) { i -> if (i < w - 1) NAN else { var m = v[i]; for (j in i - w + 1 until i) m = min(m, v[j]); m } }
    }

    /**
     * pandas `ewm(com, adjust=False).mean()`: the first value, then (old weight x mean + alpha x value) / (old weight + alpha) - the
     * division kept, as pandas does it - with a missing value ageing the old weight and a value equal to the mean left as it is. At a
     * centre of mass of exactly 1 (a span of 3; no proposer here uses it) pandas weighs the new value 1 - the old weight instead.
     */
    internal fun ewm(values: DoubleArray, com: Double): DoubleArray {
        val v = noInf(values)
        val out = DoubleArray(v.size)
        val alpha = 1.0 / (1.0 + com); val keep = 1.0 - alpha
        var w = NAN; var old = 1.0
        for (i in v.indices) {
            val cur = v[i]
            if (i == 0) w = cur
            else if (w == w) {
                old *= keep
                if (cur == cur) { if (w != cur) { val new = if (com == 1.0) 1.0 - old else alpha; w = old * w + new * cur; w /= (old + new) }; old = 1.0 }
            } else if (cur == cur) w = cur
            out[i] = w
        }
        return out
    }

    /** `ewm(span=n, adjust=False).mean()` and r235meta `_rma` (`ewm(alpha=1/n, adjust=False).mean()`), each with pandas' own centre of mass. */
    internal fun ema(v: DoubleArray, span: Int) = ewm(v, (span - 1) / 2.0)
    internal fun rma(v: DoubleArray, n: Int): DoubleArray { val a = 1.0 / n; return ewm(v, (1.0 - a) / a) }

    /** numpy's sum of up to 128 values: one after another under 8, else eight running sums added pairwise and the rest after. */
    internal fun npSum(a: DoubleArray): Double {
        require(a.size <= 128) { "npSum: ${a.size} values" }
        var res = 0.0
        var i = 0
        if (a.size >= 8) {
            val r = a.copyOf(8)
            i = 8
            while (i < a.size - a.size % 8) { for (j in 0 until 8) r[j] += a[i + j]; i += 8 }
            res = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]))
        }
        while (i < a.size) res += a[i++]
        return res
    }

    /** numpy `nan_to_num`: a missing value is 0, an infinity the largest double of its sign. */
    internal fun nanToNum(x: Double) = if (x.isNaN()) 0.0 else if (x == Double.POSITIVE_INFINITY) Double.MAX_VALUE else if (x == Double.NEGATIVE_INFINITY) -Double.MAX_VALUE else x

    // ---- r235meta: the continuous 5-minute bars and the 12 proposers ----------------------------------------------------------

    /**
     * One index's continuous 5-minute bars: [day] the session's place in the list given, [b] the bar in its session (0 .. 74), and the
     * bar's open / high / low / close. Only bars with a close are rows.
     */
    class Bars5(val day: IntArray, val b: IntArray, val o: DoubleArray, val h: DoubleArray, val l: DoubleArray, val c: DoubleArray) {
        val n: Int get() = c.size
    }

    /**
     * r235meta `bars`: bar b of a session is its minutes 5b .. 5b + 4; high / low the extremes of the minutes that have one, close the
     * last minute's that has one, open the first minute's that has one (else the close). A bar with no close is no row.
     */
    fun bars5(sessions: List<PassedArms.DayBars>): Bars5 {
        val day = ArrayList<Int>(); val bb = ArrayList<Int>()
        val o = ArrayList<Double>(); val h = ArrayList<Double>(); val l = ArrayList<Double>(); val c = ArrayList<Double>()
        for ((s, d) in sessions.withIndex()) for (b in 0 until NB) {
            var hh = Double.NEGATIVE_INFINITY; var ll = Double.POSITIVE_INFINITY; var cc = NAN; var oo = NAN
            for (r in 5 * b until 5 * b + 5) {
                if (d.h[r].isFinite()) hh = max(hh, d.h[r])
                if (d.l[r].isFinite()) ll = min(ll, d.l[r])
                if (d.c[r].isFinite()) cc = d.c[r]
                if (!oo.isFinite()) oo = d.o[r]
            }
            if (cc.isNaN()) continue
            day += s; bb += b; o += if (oo.isNaN()) cc else oo; h += hh; l += ll; c += cc
        }
        return Bars5(day.toIntArray(), bb.toIntArray(), o.toDoubleArray(), h.toDoubleArray(), l.toDoubleArray(), c.toDoubleArray())
    }

    /** +1 at the first true of [up] in each session, -1 at the first true of [dn] (`_first_per_day`, both ways added). */
    private fun firsts(day: IntArray, up: BooleanArray, dn: BooleanArray): IntArray {
        val out = IntArray(day.size)
        var seenUp = false; var seenDn = false
        for (i in day.indices) {
            if (i > 0 && day[i] != day[i - 1]) { seenUp = false; seenDn = false }
            if (up[i] && !seenUp) { seenUp = true; out[i] += 1 }
            if (dn[i] && !seenDn) { seenDn = true; out[i] -= 1 }
        }
        return out
    }

    /** r235meta `supertrend_dir` (ATR 10, x 3): +1 while the close is above the upper band's last value, -1 below the lower one's. */
    internal fun supertrendDir(h: DoubleArray, l: DoubleArray, c: DoubleArray, n: Int = 10, mult: Double = 3.0): IntArray {
        val tr = DoubleArray(c.size) { val pc = c[max(it - 1, 0)]; max(h[it] - l[it], max(abs(h[it] - pc), abs(l[it] - pc))) }
        val atr = rma(tr, n)
        val d = IntArray(c.size) { 1 }
        var fu = NAN; var fl = NAN
        for (i in c.indices) {
            val mid = (h[i] + l[i]) / 2.0
            val ub = mid + mult * atr[i]; val lb = mid - mult * atr[i]
            if (i == 0) { fu = ub; fl = lb; continue }
            d[i] = if (c[i] > fu) 1 else if (c[i] < fl) -1 else d[i - 1]
            fu = if (ub < fu || c[i - 1] > fu) ub else fu
            fl = if (lb > fl || c[i - 1] < fl) lb else fl
        }
        return d
    }

    /**
     * r235meta `proposers`: each of the 12's side at every bar of [x] (+1 call, -1 put, 0 none); bar i reads bars <= i only. BREADTH is
     * made in [frame] (it needs all five indices) and is not a key here.
     */
    fun proposers(x: Bars5): Map<String, IntArray> {
        val n = x.n; val o = x.o; val h = x.h; val l = x.l; val c = x.c; val day = x.day
        val out = LinkedHashMap<String, IntArray>()
        // DON20: a close beyond the 20 bars before
        val ph = lag(rollMax(h, 20), 1); val pl = lag(rollMin(l, 20), 1)
        out["DON20"] = IntArray(n) { if (c[it] > ph[it]) 1 else if (c[it] < pl[it]) -1 else 0 }
        // the session's opening range (bars 0 .. 2) and the session before's high, low, close
        val pdh = nans(n); val pdl = nans(n); val pdc = nans(n)
        val orbUp = BooleanArray(n); val orbDn = BooleanArray(n)
        var orh = NAN; var orl = NAN; var hi = NAN; var lo = NAN; var cl = NAN; var yh = NAN; var yl = NAN; var yc = NAN
        for (i in 0 until n) {
            if (i > 0 && day[i] != day[i - 1]) { yh = hi; yl = lo; yc = cl; hi = NAN; lo = NAN; orh = NAN; orl = NAN }
            pdh[i] = yh; pdl[i] = yl; pdc[i] = yc
            if (!(hi >= h[i])) hi = h[i]
            if (!(lo <= l[i])) lo = l[i]
            cl = c[i]
            if (x.b[i] <= 2) { if (!(orh >= h[i])) orh = h[i]; if (!(orl <= l[i])) orl = l[i] } else { orbUp[i] = c[i] > orh; orbDn[i] = c[i] < orl }
        }
        out["ORB15"] = firsts(day, orbUp, orbDn)
        out["PDHL"] = firsts(day, BooleanArray(n) { c[it] > pdh[it] }, BooleanArray(n) { c[it] < pdl[it] })
        // EMA 9 / 21 cross
        val e9 = ema(c, 9); val e21 = ema(c, 21)
        val d = DoubleArray(n) { e9[it] - e21[it] }
        val dp = lag(d, 1)
        out["EMA"] = IntArray(n) { if (d[it] > 0 && dp[it] <= 0) 1 else if (d[it] < 0 && dp[it] >= 0) -1 else 0 }
        // Supertrend flip
        val st = supertrendDir(h, l, c)
        out["ST"] = IntArray(n) { if (it == 0) 0 else if (st[it] == 1 && st[it - 1] == -1) 1 else if (st[it] == -1 && st[it - 1] == 1) -1 else 0 }
        // RSI 14 back through 30 / 70
        val up = rma(DoubleArray(n) { if (it == 0) 0.0 else max(c[it] - c[it - 1], 0.0) }, 14)
        val dn = rma(DoubleArray(n) { if (it == 0) 0.0 else max(c[it - 1] - c[it], 0.0) }, 14)
        val rsi = DoubleArray(n) { 100 - 100 / (1 + up[it] / max(dn[it], 1e-12)) }
        val rp = lag(rsi, 1)
        out["RSI"] = IntArray(n) { if (rp[it] < 30 && rsi[it] >= 30) 1 else if (rp[it] > 70 && rsi[it] <= 70) -1 else 0 }
        // Bollinger 20, 2: a close newly outside
        val mid = rollMean(c, 20); val sd = rollStd(c, 20)
        val bu = DoubleArray(n) { mid[it] + 2 * sd[it] }; val bl = DoubleArray(n) { mid[it] - 2 * sd[it] }
        val cp = lag(c, 1); val bup = lag(bu, 1); val blp = lag(bl, 1)
        out["BB"] = IntArray(n) { if (c[it] > bu[it] && cp[it] <= bup[it]) 1 else if (c[it] < bl[it] && cp[it] >= blp[it]) -1 else 0 }
        // a sweep of yesterday's low / high that closes back inside
        out["SWEEP"] = IntArray(n) { if (l[it] < pdl[it] && c[it] > pdl[it]) 1 else if (h[it] > pdh[it] && c[it] < pdh[it]) -1 else 0 }
        // the classic pivot's R1 / S1
        val r1 = DoubleArray(n) { 2 * ((pdh[it] + pdl[it] + pdc[it]) / 3.0) - pdl[it] }
        val s1 = DoubleArray(n) { 2 * ((pdh[it] + pdl[it] + pdc[it]) / 3.0) - pdh[it] }
        out["PIVOT"] = firsts(day, BooleanArray(n) { c[it] > r1[it] }, BooleanArray(n) { c[it] < s1[it] })
        // a bar over twice the mean range of the 20 before, closing in its top / bottom quarter
        val rng = DoubleArray(n) { h[it] - l[it] }
        val mr = lag(rollMean(rng, 20), 1)
        out["BIGBAR"] = IntArray(n) {
            val pos = (c[it] - l[it]) / (if (rng[it] > 0) rng[it] else NAN)
            if (rng[it] > 2 * mr[it] && pos >= 0.75) 1 else if (rng[it] > 2 * mr[it] && pos <= 0.25) -1 else 0
        }
        // an engulfing bar after three closes the other way
        out["ENGULF"] = IntArray(n) { i ->
            if (i < 4) 0
            else if (c[i - 1] < c[i - 2] && c[i - 2] < c[i - 3] && c[i - 3] < c[i - 4] && c[i - 1] < o[i - 1] && c[i] > o[i] && o[i] <= c[i - 1] && c[i] >= o[i - 1]) 1
            else if (c[i - 1] > c[i - 2] && c[i - 2] > c[i - 3] && c[i - 3] > c[i - 4] && c[i - 1] > o[i - 1] && c[i] < o[i] && o[i] >= c[i - 1] && c[i] <= o[i - 1]) -1
            else 0
        }
        return out
    }

    // ---- r236ind: supply / demand zones and reversal pivots -------------------------------------------------------------------

    /** Zone Difference Scale; the pivots' left / right bars; a zone's life in 5-minute bars (10 sessions); the pivots kept. */
    private const val SCALE = 1.8
    private const val PIV_L = 3
    private const val PIV_R = 2
    private const val ZONE_AGE = 750
    private const val PIVOTS_KEPT = 200

    /** A zone: [edge] the price the zone is entered at (a demand zone's top, a supply zone's bottom), [far] its other end, [born] its bar. */
    private class Zone(val edge: Double, val far: Double, val born: Int)

    /** [indicators]' answer: the six inputs ([IND_COLS]) and the three proposers (SDZ, PIVBRK, PIVREJ), a value per bar. */
    class Ind(val f: Map<String, DoubleArray>, val s: Map<String, IntArray>)

    /**
     * r236ind `indicators(x, None)`: 30-minute candles (6 bars) make the zones - a candle whose body is at least 1.8 times the one
     * before and of the other colour (or after a neutral one) leaves a supply zone (red) from the earlier candle's open up to the pair's
     * high, or a demand zone (green) from that open down to the pair's low, known from the bar after; a zone goes once a bar trades
     * through its far end or after 750 bars. 15-minute candles (3 bars) make the pivots: a high not below the 3 before and above the 2
     * after (a low likewise), kept until a bar trades beyond it. Distances are in mean 5-minute ranges of the 75 bars before.
     * SDZ: a bar dips into a demand zone and closes above its top, the bar before above it too (+1); the mirror at supply (-1).
     * PIVBRK: a close beyond the nearest pivot above / below the previous close. PIVREJ: a bar pierces it and closes back.
     */
    fun indicators(x: Bars5): Ind {
        val n = x.n; val h = x.h; val l = x.l; val c = x.c
        val atr = lag(rollMean(DoubleArray(n) { h[it] - l[it] }, 75), 1)
        val demDist = nans(n); val supDist = nans(n); val inDem = DoubleArray(n); val inSup = DoubleArray(n); val resDist = nans(n); val sptDist = nans(n)
        val sdz = IntArray(n); val brk = IntArray(n); val rej = IntArray(n)
        var dem = ArrayList<Zone>(); var sup = ArrayList<Zone>()
        var res = ArrayList<Double>(); var spt = ArrayList<Double>()
        val hs = ArrayList<Double>(); val ls = ArrayList<Double>()           // the finished 15-minute candles' highs and lows
        var cur30: DoubleArray? = null; var last30: DoubleArray? = null      // [o, h, l, c]: the 30-minute candle forming, the last finished
        var cur15: DoubleArray? = null
        var key30 = 0L; var key15 = 0L
        for (i in 0 until n) {
            val k30 = x.day[i] * 100L + x.b[i] / 6; val k15 = x.day[i] * 100L + x.b[i] / 3
            // 1. a candle that ended with the previous bar is now known
            val q = cur30
            if (q != null && key30 != k30) {
                val p = last30
                if (p != null) {
                    val pb = abs(p[3] - p[0]); val qb = abs(q[3] - q[0])
                    val bigger = qb > 0 && (pb == 0.0 || qb / pb >= SCALE)
                    if (bigger && q[3] < q[0] && p[3] >= p[0]) sup.add(Zone(p[0], max(p[1], q[1]), i))
                    if (bigger && q[3] > q[0] && p[3] <= p[0]) dem.add(Zone(p[0], min(p[2], q[2]), i))
                }
                last30 = q; cur30 = null
            }
            val f = cur15
            if (f != null && key15 != k15) {
                hs.add(f[1]); ls.add(f[2]); cur15 = null
                val j = hs.size - 1 - PIV_R
                if (j - PIV_L >= 0) {
                    val hj = hs[j]; val lj = ls[j]
                    if (hj >= max(hs[j - 3], max(hs[j - 2], hs[j - 1])) && hj > max(hs[j + 1], hs[j + 2]) && res.none { it == hj }) res.add(hj)
                    if (lj <= min(ls[j - 3], min(ls[j - 2], ls[j - 1])) && lj < min(ls[j + 1], ls[j + 2]) && spt.none { it == lj }) spt.add(lj)
                }
            }
            // 2. inputs and proposals at this bar's close, from what was known before the bar
            val a = atr[i]; val ci = c[i]; val hi = h[i]; val li = l[i]
            val pcl = if (i > 0) c[i - 1] else NAN
            var top = NAN; var bot = NAN; var inD = false; var inS = false; var s = 0
            for (z in dem) {
                if (z.far <= ci) { if (!(top >= z.edge)) top = z.edge; if (ci <= z.edge) inD = true }
                if (li <= z.edge && ci > z.edge && pcl > z.edge) s = 1
            }
            for (z in sup) {
                if (z.far >= ci) { if (!(bot <= z.edge)) bot = z.edge; if (ci >= z.edge) inS = true }
                if (s == 0 && hi >= z.edge && ci < z.edge && pcl < z.edge) s = -1
            }
            sdz[i] = s
            var up = NAN; var dn = NAN; var r = NAN; var sx = NAN        // the nearest pivot above / below the close, and the previous close
            for (v in res) { if (v > ci && !(up <= v)) up = v; if (v > pcl && !(r <= v)) r = v }
            for (v in spt) { if (v < ci && !(dn >= v)) dn = v; if (v < pcl && !(sx >= v)) sx = v }
            if (a > 0) {
                if (top == top) { demDist[i] = (ci - top) / a; inDem[i] = if (inD) 1.0 else 0.0 }
                if (bot == bot) { supDist[i] = (bot - ci) / a; inSup[i] = if (inS) 1.0 else 0.0 }
                resDist[i] = (up - ci) / a
                sptDist[i] = (ci - dn) / a
            }
            brk[i] = if (ci > r) 1 else if (ci < sx) -1 else 0
            rej[i] = if (hi > r && ci < r) -1 else if (li < sx && ci > sx) 1 else 0
            // 3. what this bar traded through is gone
            sup = sup.filterTo(ArrayList()) { hi <= it.far && i - it.born <= ZONE_AGE }
            dem = dem.filterTo(ArrayList()) { li >= it.far && i - it.born <= ZONE_AGE }
            res = res.filterTo(ArrayList()) { hi <= it }
            spt = spt.filterTo(ArrayList()) { li >= it }
            while (res.size > PIVOTS_KEPT) res.removeAt(0)
            while (spt.size > PIVOTS_KEPT) spt.removeAt(0)
            // 4. the bar joins its candles
            val g = cur30
            if (g == null) { cur30 = doubleArrayOf(x.o[i], hi, li, ci); key30 = k30 } else { g[1] = max(g[1], hi); g[2] = min(g[2], li); g[3] = ci }
            val e = cur15
            if (e == null) { cur15 = doubleArrayOf(x.o[i], hi, li, ci); key15 = k15 } else { e[1] = max(e[1], hi); e[2] = min(e[2], li); e[3] = ci }
        }
        return Ind(mapOf("sd_dem_dist" to demDist, "sd_sup_dist" to supDist, "sd_in_dem" to inDem, "sd_in_sup" to inSup, "pv_res_dist" to resDist,
            "pv_sup_dist" to sptDist), mapOf("SDZ" to sdz, "PIVBRK" to brk, "PIVREJ" to rej))
    }

    // ---- r245gex: trend lines ---------------------------------------------------------------------------------------------------

    private const val SW = 5

    /**
     * r245gex `tl_feats`: a swing low is a bar's low under the 5 before and not above the 5 after (so it is known 6 bars later); the
     * two latest, when rising, make the support line - [TL_COLS] hold the close's distance above it and its slope, in mean 5-minute
     * ranges of the 75 bars before; the two latest swing highs, when falling, make the resistance line likewise. NaN when there is no
     * such line.
     */
    fun trendLines(x: Bars5): Map<String, DoubleArray> {
        val n = x.n; val h = x.h; val l = x.l; val c = x.c
        val atr = lag(rollMean(DoubleArray(n) { h[it] - l[it] }, 75), 1)
        val supDist = nans(n); val resDist = nans(n); val supSlope = nans(n); val resSlope = nans(n)
        var l0 = -1; var l1 = -1; var h0 = -1; var h1 = -1      // the two latest swing lows' and highs' bars (-1: none yet)
        for (i in 0 until n) {
            val j = i - 1 - SW
            if (j - SW >= 0) {
                var lowBefore = l[j - 1]; var lowAfter = l[j + 1]; var highBefore = h[j - 1]; var highAfter = h[j + 1]
                for (k in 2..SW) { lowBefore = min(lowBefore, l[j - k]); lowAfter = min(lowAfter, l[j + k]); highBefore = max(highBefore, h[j - k]); highAfter = max(highAfter, h[j + k]) }
                if (l[j] < lowBefore && l[j] <= lowAfter) { l0 = l1; l1 = j }
                if (h[j] > highBefore && h[j] >= highAfter) { h0 = h1; h1 = j }
            }
            val a = atr[i]
            if (!(a > 0)) continue
            if (l0 >= 0 && l[l1] > l[l0]) {
                val s = (l[l1] - l[l0]) / (l1 - l0)
                supDist[i] = (c[i] - (l[l1] + s * (i - l1))) / a
                supSlope[i] = s / a
            }
            if (h0 >= 0 && h[h1] < h[h0]) {
                val s = (h[h1] - h[h0]) / (h1 - h0)
                resDist[i] = ((h[h1] + s * (i - h1)) - c[i]) / a
                resSlope[i] = s / a
            }
        }
        return mapOf("tl_sup_dist" to supDist, "tl_res_dist" to resDist, "tl_sup_slope" to supSlope, "tl_res_slope" to resSlope)
    }

    // ---- r230features: the day's minute inputs --------------------------------------------------------------------------------

    /** `_ctx`'s facts of the sessions before: the last close, the last session's high and low, the mean range of the last 14. */
    class Ctx(val pc: Double, val ph: Double, val pl: Double, val atr: Double)

    private fun nanMax(a: DoubleArray): Double { var m = NAN; for (v in a) if (v == v && !(m >= v)) m = v; return m }
    private fun nanMin(a: DoubleArray): Double { var m = NAN; for (v in a) if (v == v && !(m <= v)) m = v; return m }

    /**
     * r250ref `_ctx` from the [earlier] sessions (oldest first): null under [MIN_SESSIONS] of them. The mean range is over the last 14
     * sessions that have one (numpy's nanmean, its sum in numpy's order).
     */
    fun ctx(earlier: List<PassedArms.DayBars>): Ctx? {
        if (earlier.size < MIN_SESSIONS) return null
        val last14 = earlier.takeLast(14)
        val rng = DoubleArray(14) { nanMax(last14[it].h) - nanMin(last14[it].l) }
        val pc = earlier.last().c.lastOrNull { it.isFinite() } ?: NAN
        return Ctx(pc, nanMax(last14[13].h), nanMin(last14[13].l), npSum(DoubleArray(14) { if (rng[it].isNaN()) 0.0 else rng[it] }) / rng.count { !it.isNaN() })
    }

    /** r230features `_ffill`: a missing minute keeps the last value (the minutes before the first stay missing). */
    internal fun ffill(x: DoubleArray): DoubleArray { val out = x.copyOf(); for (i in 1 until out.size) if (out[i].isNaN()) out[i] = out[i - 1]; return out }

    /** `_ema`: an EMA over one session, a missing minute keeping the last value. */
    internal fun emaDay(x: DoubleArray, span: Int): DoubleArray {
        val a = 2.0 / (span + 1.0)
        var v = NAN
        return DoubleArray(x.size) { val xi = x[it]; if (xi == xi) v = if (v != v) xi else v + a * (xi - v); v }
    }

    /** `_rsum`: the sum of the last k minutes (this one included) as a difference of running sums, a missing value counted as 0. */
    internal fun rsum(x: DoubleArray, k: Int): DoubleArray {
        val cum = DoubleArray(x.size + 1)
        for (i in x.indices) cum[i + 1] = cum[i] + nanToNum(x[i])
        return DoubleArray(x.size) { cum[it + 1] - cum[max(it + 1 - k, 0)] }
    }

    /** `_rstd`: the standard deviation of the last k minutes' finite values; NaN under max(5, k / 3) of them. */
    internal fun rstd(r: DoubleArray, k: Int): DoubleArray {
        val s1 = rsum(DoubleArray(r.size) { if (r[it].isFinite()) r[it] else 0.0 }, k)
        val s2 = rsum(DoubleArray(r.size) { if (r[it].isFinite()) r[it] * r[it] else 0.0 }, k)
        val cnt = rsum(DoubleArray(r.size) { if (r[it].isFinite()) 1.0 else 0.0 }, k)
        return DoubleArray(r.size) {
            val m = s1[it] / max(cnt[it], 1.0)
            if (cnt[it] >= max(5, k / 3)) sqrt(max(s2[it] / max(cnt[it], 1.0) - m * m, 0.0)) else NAN
        }
    }

    private fun firstFinite(x: DoubleArray): Double = x.firstOrNull { it.isFinite() } ?: NAN
    private fun minus(a: DoubleArray, b: DoubleArray) = DoubleArray(a.size) { a[it] - b[it] }

    /**
     * r230features `day_features` with an all-missing option chain: every input of [DAY_COLS] at each of the day's 375 minutes, minute
     * m reading minutes <= m only. [today]'s and [vix]'s unknown minutes are NaN; [others] are the other indices' closes of today (the
     * breadth inputs count this index too, last).
     */
    fun dayFeatures(today: PassedArms.DayBars, vix: DoubleArray, ctx: Ctx, weekday: Int, vixPrev: Double, dte: Double,
                    part: Map<String, Double>, events: Map<String, Double>, others: List<DoubleArray>): Map<String, DoubleArray> {
        val f = LinkedHashMap<String, DoubleArray>()
        fun const(v: Double) = DoubleArray(N) { v }
        val cf = ffill(today.c)
        val lc = DoubleArray(N) { ln(cf[it]) }
        for (k in intArrayOf(1, 5, 15, 30, 60)) f["r$k"] = minus(lc, lag(lc, k))
        val o0 = firstFinite(today.o)
        val lo0 = ln(o0)
        f["r_open"] = DoubleArray(N) { lc[it] - lo0 }
        f["gap"] = const(ln(o0 / ctx.pc))
        val hi = DoubleArray(N); val lo = DoubleArray(N)
        var mx = NAN; var mn = NAN
        for (m in 0 until N) {
            if (today.h[m].isFinite() && !(mx >= today.h[m])) mx = today.h[m]
            if (today.l[m].isFinite() && !(mn <= today.l[m])) mn = today.l[m]
            hi[m] = mx; lo[m] = mn
        }
        val atr = ctx.atr
        f["pos_day"] = DoubleArray(N) { (cf[it] - lo[it]) / (if (hi[it] > lo[it]) hi[it] - lo[it] else NAN) }
        f["rng_so_far_atr"] = DoubleArray(N) { (hi[it] - lo[it]) / atr }
        f["d_pdh_atr"] = DoubleArray(N) { (cf[it] - ctx.ph) / atr }
        f["d_pdl_atr"] = DoubleArray(N) { (cf[it] - ctx.pl) / atr }
        f["d_pdc_atr"] = DoubleArray(N) { (cf[it] - ctx.pc) / atr }
        f["prev_rng_atr"] = const((ctx.ph - ctx.pl) / atr)
        f["atr_pct"] = const(atr / ctx.pc)
        val e20 = emaDay(cf, 20); val e60 = emaDay(cf, 60)
        f["c_ema20"] = DoubleArray(N) { ln(cf[it] / e20[it]) }
        f["ema20_60"] = DoubleArray(N) { ln(e20[it] / e60[it]) }
        val r1 = f.getValue("r1")
        val absR1 = DoubleArray(N) { abs(r1[it]) }
        for (k in intArrayOf(15, 60)) {
            f["rv$k"] = rstd(r1, k)
            val path = rsum(absR1, k); val move = f.getValue("r$k")
            f["er$k"] = DoubleArray(N) { abs(move[it]) / (if (path[it] > 0) path[it] else NAN) }
        }
        f["minute"] = DoubleArray(N) { it.toDouble() }
        f["weekday"] = const(weekday.toDouble())
        // India VIX
        val v = ffill(vix)
        val v0 = firstFinite(vix)
        val v15 = lag(v, 15)
        f["vix"] = v
        f["vix_chg_day"] = DoubleArray(N) { ln(v[it] / v0) }
        f["vix_chg15"] = DoubleArray(N) { ln(v[it] / v15[it]) }
        f["vix_vs_prev"] = DoubleArray(N) { ln(v[it] / vixPrev) }
        f["dte"] = const(dte)
        f["is_expiry"] = const(if (dte == 0.0) 1.0 else 0.0)
        // breadth across the indices (this one included, last)
        val r15 = ArrayList<DoubleArray>(); val r60 = ArrayList<DoubleArray>(); val ro = ArrayList<DoubleArray>()
        for (oc in others + listOf(today.c)) {
            val filled = ffill(oc)
            val x = DoubleArray(N) { ln(filled[it]) }
            val x0 = ln(firstFinite(oc))
            r15 += minus(x, lag(x, 15)); r60 += minus(x, lag(x, 60)); ro += DoubleArray(N) { x[it] - x0 }
        }
        fun share(rs: List<DoubleArray>) = DoubleArray(N) { m -> rs.count { it[m] > 0 } / max(rs.count { it[m].isFinite() }, 1).toDouble() }
        f["br_up15"] = share(r15); f["br_up60"] = share(r60); f["br_upopen"] = share(ro)
        f["br_mean15"] = DoubleArray(N) { m -> var s = 0.0; var cnt = 0; for (r in r15) if (r[m].isFinite()) { s += r[m]; cnt++ }; s / cnt }
        for (k in PART) f[k] = const(part[k] ?: NAN)
        for (k in EVENTS) f[k] = const(events[k] ?: NAN)
        return f
    }

    // ---- r250ref: the frame ---------------------------------------------------------------------------------------------------

    /**
     * R52's side on [today] (its known minutes) against the [previous] session's value area (r242arms `r52_signals`, as r250ref runs
     * it): +1 when the day's first open and the first 5-minute bar's close (its last close among 09:15 .. 09:19) are both above the
     * value area's high, -1 when both are below its low, else 0 (also when the session before has no value area).
     */
    fun r52Side(previous: PassedArms.DayBars, today: PassedArms.DayBars): Int {
        val lev = OovArm.valueArea(previous) ?: return 0
        val op = firstFinite(today.o)
        val cl = today.c.take(5).lastOrNull { it.isFinite() } ?: NAN
        return if (op > lev.vah && cl > lev.vah) 1 else if (op < lev.val_ && cl < lev.val_) -1 else 0
    }

    /** One index's work of the day: its sessions (today's cut at `upto`), [rowOf] today's bar b in its series (-1: no such bar), and what was computed on it. */
    private class Work(val und: String, val sessions: List<PassedArms.DayBars>, val rowOf: IntArray, val don: IntArray,
                       val barF: Map<String, DoubleArray>, val lib: Map<String, DoubleArray>, val feats: Map<String, DoubleArray>?)

    /** A proposal while its inputs are made: [conf] is its `confluence`. */
    private class Row(val strat: String, val w: Work, val b: Int, val side: Int) {
        val dm: Int get() = 5 * b + 4
        var conf = 0
        /** A minute input: at the bar's first minute when the index closed there; before 09:30 only the day's constants. */
        fun day(name: String): Double {
            val f = w.feats ?: return NAN
            return if (dm >= 15) (if (w.sessions.last().c[5 * b].isFinite()) f.getValue(name)[5 * b] else NAN) else if (name in DAILY) f.getValue(name)[0] else NAN
        }
        fun bar(name: String): Double = w.barF.getValue(name)[w.rowOf[b]]
        fun lib(name: String): Double = (w.lib[name] ?: throw IllegalArgumentException("AiSelInputs: the library has no $name"))[w.rowOf[b]]
    }

    private fun isLib(name: String) = LIB_PREFIX.any { name.startsWith(it) }
    private fun zeroIfNaN(x: Double) = if (x.isNaN()) 0.0 else x

    /** How one column is read off a proposal; a name the phone cannot compute is an error. */
    private fun reader(col: String): (Row) -> Double {
        val base = col.removePrefix("s_")
        return when {
            col == "strat_id" -> { r -> STRATS16.indexOf(r.strat).toDouble() }
            col == "und_id" -> { r -> UNDS.indexOf(r.w.und).toDouble() }
            col == "side_f" -> { r -> r.side.toDouble() }
            col == "confluence" -> { r -> r.conf.toDouble() }
            col == "s_tl" -> { r -> r.side * (zeroIfNaN(r.bar("tl_res_dist")) - zeroIfNaN(r.bar("tl_sup_dist"))) }
            col == "s_fut_net_fii" -> { r -> if (r.dm < 15) NAN else r.side * (r.day(base) - 0.0) }
            col in DAY_COLS -> { r -> r.day(col) }
            col in IND_COLS || col in TL_COLS -> { r -> r.bar(col) }
            isLib(col) -> { r -> r.lib(col) }
            col == base -> throw IllegalArgumentException("AiSelInputs: unknown column $col")
            base in SIGNED -> { r -> r.side * r.day(base) }
            base in SIGNED_C -> signed(SIGNED_C.getValue(base)) { it.day(base) }
            isLib(base) && base !in LIB_UNSIGNED -> signed(LIB_CENTER[base] ?: 0.0) { it.lib(base) }
            else -> throw IllegalArgumentException("AiSelInputs: unknown column $col")
        }
    }

    /** side x (the input - its middle). */
    private fun signed(mid: Double, of: (Row) -> Double): (Row) -> Double = { r -> r.side * (of(r) - mid) }

    /**
     * 11 Dec 2026 ([AiSelArm]): whether [col] is an input the phone computes, so [frame] takes it; false for the option chain's inputs
     * and any unknown name (a model asking for one cannot run on the phone).
     */
    fun computes(col: String): Boolean = runCatching { reader(col) }.isSuccess

    /**
     * r250ref `day_frame(W, d, cols, k = 20, upto = d.upto)`: every proposal of the session decided by [DayIn.upto], sorted by its
     * minute, index name and proposer name, each with its inputs in the order of [cols] (the model's phone columns; a name that is
     * not one of them is an error - the 45 blank ones included: they are not passed). [library] is r237lib's `library` on an index's
     * continuous 5-minute bars (open, high, low, close - the same rows as [bars5] gives): a value per bar of the WHOLE series and name
     * (another length is an error: a value would be read off another bar); it is asked only for an index that has a bar today.
     */
    fun frame(d: DayIn, cols: List<String>,
              library: (und: String, o: DoubleArray, h: DoubleArray, l: DoubleArray, c: DoubleArray) -> Map<String, DoubleArray>): List<Proposal> {
        require(d.upto in 0 until N && d.vixToday.size == N) { "AiSelInputs: upto ${d.upto}, ${d.vixToday.size} VIX minutes" }
        val readers = cols.map { reader(it) }
        val vix = DoubleArray(N) { if (it <= d.upto) d.vixToday[it] else NAN }
        val sessions = LinkedHashMap<String, List<PassedArms.DayBars>>()
        for (u in UNDS) {
            val all = d.bars[u] ?: continue
            require(all.isNotEmpty() && all.last().date == d.date) { "AiSelInputs: $u's last session must be ${d.date}" }
            sessions[u] = all.takeLast(K + 1).dropLast(1) + all.last().through(d.upto)
        }
        val works = ArrayList<Work>()
        val rows = ArrayList<Row>()
        for ((u, ses) in sessions) {
            val x = bars5(ses)
            val rowOf = IntArray(NB) { -1 }
            for (i in 0 until x.n) if (x.day[i] == ses.size - 1) rowOf[x.b[i]] = i
            val s = proposers(x)
            val ind = indicators(x)
            val today = ses.last()
            val c = ctx(ses.dropLast(1))
            val feats = if (c == null) null else dayFeatures(today, vix, c, d.date.dayOfWeek.value - 1, d.vixPrev, d.dte[u] ?: NAN, d.part, d.events,
                sessions.filterKeys { it != u }.values.map { it.last().c })
            val lib = if (rowOf.any { it >= 0 }) library(u, x.o, x.h, x.l, x.c) else emptyMap()
            for ((name, a) in lib) require(a.size == x.n) { "AiSelInputs: $u's library gives ${a.size} values of $name for ${x.n} bars" }
            val w = Work(u, ses, rowOf, s.getValue("DON20"), ind.f + trendLines(x), lib, feats)
            works += w
            for ((name, side) in s + ind.s) for (b in 0 until NB) if (rowOf[b] >= 0 && side[rowOf[b]] != 0) rows += Row(name, w, b, side[rowOf[b]])
            // R52: the open outside yesterday's value area, confirmed by the first bar's close; never on its index's expiry day
            if (ses.size >= 2 && (d.dte[u] ?: NAN) != 0.0 && d.upto >= 4) { val side = r52Side(ses[ses.size - 2], today); if (side != 0) rows += Row("R52", w, 0, side) }
        }
        // breadth Donchian: 4 of the indices the same way at the bar; never BANKNIFTY; the index's 100th bar of its series or later
        for (side in intArrayOf(1, -1)) for (b in 0 until NB) {
            if (works.count { it.rowOf[b] >= 0 && it.don[it.rowOf[b]] == side } < 4) continue
            for (w in works) if (w.und != "BANKNIFTY" && w.rowOf[b] >= 100 && w.don[w.rowOf[b]] == side) rows += Row("BREADTH", w, b, side)
        }
        // the entry minute dm + 1 within FIRST_E .. LAST_E (every bar's is at least FIRST_E), and decided by `upto`
        val kept = rows.filter { it.dm + 1 <= LAST_E && it.dm <= d.upto }.sortedWith(compareBy({ it.dm }, { it.w.und }, { it.strat }))
        // confluence: the other proposers on the same index and side within the last 15 minutes (this bar included)
        for (r in kept) r.conf = kept.filter { it.w === r.w && it.side == r.side && it.dm <= r.dm && it.dm >= r.dm - 15 && it.strat != r.strat }.map { it.strat }.toSet().size
        return kept.map { r -> Proposal(r.strat, r.w.und, r.b, r.dm, r.side, DoubleArray(cols.size) { readers[it](r) }) }
    }
}
