package com.optionslab.engine.orb

import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * The AI selector's indicator library (11 Dec 2026): research R237's `library(x)` (research/ai_trader/r237lib.py, PREREG_LIB.md, branch
 * claude/ai-trader-20261209) in plain Kotlin - 55 indicator inputs (19 moving averages as "close minus the average, in ATRs", 4 channel
 * positions, 32 oscillators) from ONE index's continuous 5-minute bars: many sessions back to back, oldest first (the phone feeds about
 * 21 sessions x 75 bars). The research's `day` and `b` columns are not read by the maths, so they are not taken here.
 *
 * Held to the research's own numbers by AiSelLibTest (android/tools/ai_sel_lib_fixture.py: three real series and seeded edge cases).
 * To get the same digits this file repeats what numpy and pandas (3.0.5) actually do, not only what the formulas say:
 *  - a rolling window answers NaN until it holds its n real values; a NaN is skipped, an inf is turned into NaN first ([prep]);
 *  - rolling sums, means, standard deviations and kurtosis are pandas' ONLINE ones (add the new bar, take the old one out, with its
 *    Kahan compensation and its "all the same value" / "recompute when unstable" rules) - a plain window sum differs in the last digits,
 *    and around zero that flips the research's "only when above zero" guards;
 *  - `ewm(adjust=False)` is pandas' recursion, seeded with the first value, with its division by (old weight + new weight);
 *  - NaN flows as in numpy: `maximum` and `clip` pass it on, `nan_to_num` makes it 0, a comparison with it is false.
 * The only known last-digit differences: the weighted sums (numpy's dot adds in the order its BLAS likes on that machine; here oldest
 * to newest) and the library functions exp / ln / sin / pow (the last digit may differ by JVM). On the test's series that is 2e-12
 * at worst on the real ones and 4e-12 on the synthetic ones (after a flat stretch, where the ATR under the difference is small), in
 * 7 outputs (ma_hull14, ma_alma9, ma_lsma14, ma_swma20, ma_frama20, os_cg10, os_fosc14); the other 48 come out the same double on
 * every bar.
 *
 * Every value at bar i reads bars <= i only (the test scrambles the bars after i). The numbers at a bar do depend on how far back the
 * series starts (the recursive averages remember their start; `os_roof` needs 100 bars, `os_crsi` 100, `os_estoch` 119), so the phone
 * must feed the same depth the research did.
 *
 * Signal source: the index (its own 5-minute bars). Pure: no clock, no I/O; one call makes its own arrays and keeps nothing.
 */
object AiSelLib {
    /** The outputs in the research's own order (the Python dict's insertion order). */
    val NAMES: List<String> = listOf(
        "ma_hull14", "ma_kama14", "ma_frama20", "ma_vidya9", "ma_mcg14", "ma_holt20", "ma_ahrens9", "ma_lag07", "ma_t3_5", "ma_zlema20",
        "ma_alma9", "ma_lsma14", "ma_ssf15", "ma_dema14", "ma_tma20", "ma_swma20", "ma_median14", "ma_wilder14", "ma_psar",
        "ch_don20", "ch_accel20", "ch_starc", "ch_mac20",
        "os_lrsi", "os_cmo9", "os_dem14", "os_cg10", "os_roof", "os_estoch", "os_erg", "os_fosc14", "os_imi14", "os_kri14", "os_kurt20",
        "os_rvgi10", "os_ppo", "os_pgo14", "os_pmo", "os_rwi14", "os_ravi", "os_rmi", "os_rvi", "os_sroc", "os_crsi", "os_smi",
        "os_tcf35", "os_tdi_dir", "os_tdi", "os_tii", "os_ttf15", "os_vhf28", "os_volratio14", "os_z20", "os_deriv", "os_rrsi14",
    )

    /**
     * {name: one value a bar} for one index's continuous 5-minute bars, in [NAMES] order. NaN where the research has NaN (a window
     * still filling, a guard that found nothing above zero, anything not finite). No bars: every output empty (the research cannot
     * be called with none).
     */
    fun library(o: DoubleArray, h: DoubleArray, l: DoubleArray, c: DoubleArray): Map<String, DoubleArray> {
        require(o.size == c.size && h.size == c.size && l.size == c.size) { "o, h, l and c must be the same length" }
        val f = LinkedHashMap<String, DoubleArray>(128)
        if (c.isEmpty()) {
            for (k in NAMES) f[k] = DoubleArray(0)
            return f
        }
        val x = Bars(o, h, l, c)
        // ---- moving averages: the close minus the average, in ATRs
        f["ma_hull14"] = x.inAtrs(hull14(x))
        f["ma_kama14"] = x.inAtrs(kama14(x))
        f["ma_frama20"] = x.inAtrs(frama20(x))
        f["ma_vidya9"] = x.inAtrs(vidya9(x))
        f["ma_mcg14"] = x.inAtrs(mcg14(x))
        f["ma_holt20"] = x.inAtrs(holt20(x))
        f["ma_ahrens9"] = x.inAtrs(ahrens9(x))
        f["ma_lag07"] = x.inAtrs(lag07(x))
        f["ma_t3_5"] = x.inAtrs(t3(x))
        f["ma_zlema20"] = x.inAtrs(zlema20(x))
        f["ma_alma9"] = x.inAtrs(alma9(x))
        f["ma_lsma14"] = x.inAtrs(x.lsma14)
        f["ma_ssf15"] = x.inAtrs(ssf15(x))
        f["ma_dema14"] = x.inAtrs(dema14(x))
        f["ma_tma20"] = x.inAtrs(tma20(x))
        f["ma_swma20"] = x.inAtrs(swma20(x))
        f["ma_median14"] = x.inAtrs(rollMedian(x.c, 14))
        f["ma_wilder14"] = x.inAtrs(rma(x.c, 14))
        f["ma_psar"] = x.inAtrs(psar(x))
        // ---- channels: where the close sits inside (0 the bottom, 1 the top, and beyond)
        f["ch_don20"] = donchian20(x)
        f["ch_accel20"] = accel20(x)
        f["ch_starc"] = starc(x)
        f["ch_mac20"] = mac20(x)
        // ---- oscillators
        f["os_lrsi"] = laguerreRsi(x)
        f["os_cmo9"] = x.cmo9
        f["os_dem14"] = demarker14(x)
        f["os_cg10"] = centreOfGravity10(x)
        f["os_roof"] = DoubleArray(x.n) { x.roof[it] / x.atr[it] }
        f["os_estoch"] = roofStochastic(x)
        f["os_erg"] = ergodic(x)
        f["os_fosc14"] = forecastOsc14(x)
        f["os_imi14"] = intradayMomentum14(x)
        f["os_kri14"] = kairi14(x)
        f["os_kurt20"] = rollKurt(x.d, 20)
        f["os_rvgi10"] = vigor10(x)
        f["os_ppo"] = ppo(x)
        f["os_pgo14"] = prettyGood14(x)
        f["os_pmo"] = pmo(x)
        f["os_rwi14"] = randomWalk14(x)
        f["os_ravi"] = ravi(x)
        f["os_rmi"] = relativeMomentum(x)
        f["os_rvi"] = relativeVolatility(x)
        f["os_sroc"] = smoothedRoc(x)
        f["os_crsi"] = connorsRsi(x)
        f["os_smi"] = stochasticMomentum(x)
        f["os_tcf35"] = trendContinuation35(x)
        f["os_tdi_dir"] = trendDetectionDir(x)
        f["os_tdi"] = trendDetection(x)
        f["os_tii"] = trendIntensity(x)
        f["os_ttf15"] = trendTrigger15(x)
        f["os_vhf28"] = verticalHorizontal28(x)
        f["os_volratio14"] = DoubleArray(x.n) { x.tr[it] / gt0(x.emaTr14[it]) }
        f["os_z20"] = zScore20(x)
        f["os_deriv"] = derivative(x)
        f["os_rrsi14"] = upShare(x.up, x.dn, 14)
        for (v in f.values) for (i in v.indices) if (!v[i].isFinite()) v[i] = Double.NaN       // the research's last line: not finite -> NaN
        return f
    }

    // =====================================================================================================================
    // The bars and the pieces more than one indicator reads (each made once).
    // =====================================================================================================================

    private class Bars(val o: DoubleArray, val h: DoubleArray, val l: DoubleArray, val c: DoubleArray) {
        val n = c.size
        /** The close before (the first bar: its own close). */
        val pc = DoubleArray(n) { if (it == 0) c[0] else c[it - 1] }
        /** True range. */
        val tr = DoubleArray(n) { max(h[it] - l[it], max(abs(h[it] - pc[it]), abs(l[it] - pc[it]))) }
        /** Wilder's ATR 14; NaN where it is not above zero (nothing has moved yet). */
        val atr = rma(tr, 14).also { a -> for (i in a.indices) a[i] = gt0(a[i]) }
        /** The close's change from the bar before (the first bar: 0), and its up and down parts. */
        val d = DoubleArray(n) { if (it == 0) 0.0 else c[it] - c[it - 1] }
        val up = DoubleArray(n) { max(d[it], 0.0) }
        val dn = DoubleArray(n) { max(-d[it], 0.0) }
        /** Highest high and lowest low of the last 10 and 20 bars. */
        val hh10 = rollMax(h, 10)
        val ll10 = rollMin(l, 10)
        val hh20 = rollMax(h, 20)
        val ll20 = rollMin(l, 20)
        /** The linearly weighted and the plain average of the last 14 closes, and the least-squares line's end value from the two. */
        val w14 = wma(c, 14)
        val s14 = sma(c, 14)
        val lsma14 = DoubleArray(n) { 3 * w14[it] - 2 * s14[it] }
        /** EMA 14 of the true range. */
        val emaTr14 = ema(tr, 14)
        /** Chande's momentum oscillator 9: (ups - downs) over (ups + downs) of the last 9 changes, x100. */
        val cmo9 = run {
            val su = rollSum(up, 9)
            val sd = rollSum(dn, 9)
            DoubleArray(n) { 100 * (su[it] - sd[it]) / gt0(su[it] + sd[it]) }
        }
        /** The four stages of the Laguerre filter (gamma 0.3), each seeded with the first close. */
        val stages = laguerre(c)
        /** Ehlers' roofing filter (48-bar high-pass, then a 10-bar super-smoother); NaN for the first 100 bars. */
        val roof = roofing(c)

        /** (close - v) / ATR. */
        fun inAtrs(v: DoubleArray) = DoubleArray(n) { (c[it] - v[it]) / atr[it] }

        /** Where the close sits between a bottom and a top (NaN unless the top is above the bottom). */
        fun position(top: DoubleArray, bottom: DoubleArray) =
            DoubleArray(n) { (c[it] - bottom[it]) / (if (top[it] > bottom[it]) top[it] - bottom[it] else Double.NaN) }
    }

    // =====================================================================================================================
    // Moving averages.
    // =====================================================================================================================

    /** Hull 14: a 4-bar weighted average of (twice the 7-bar weighted average minus the 14-bar one). */
    private fun hull14(x: Bars): DoubleArray {
        val w7 = wma(x.c, 7)
        return wma(DoubleArray(x.n) { 2 * w7[it] - x.w14[it] }, 4)
    }

    /** Kaufman's adaptive average 14: fast (2 bars) when the last 14 bars went straight, slow (30) when they went nowhere. */
    private fun kama14(x: Bars): DoubleArray {
        val c = x.c
        val vol14 = rollSum(DoubleArray(x.n) { abs(x.d[it]) }, 14)
        val out = DoubleArray(x.n)
        for (i in 0 until x.n) {
            val er = (if (i >= 14) abs(c[i] - c[i - 14]) else Double.NaN) / gt0(vol14[i])
            val sc = (nanToNum(er) * (2.0 / 3 - 2.0 / 31) + 2.0 / 31).let { it * it }
            out[i] = if (i == 0) c[0] else sc * c[i] + (1 - sc) * out[i - 1]
        }
        return out
    }

    /** Fractal adaptive average 20: its speed from the fractal dimension of the last 20 bars' range (two halves against the whole). */
    private fun frama20(x: Bars): DoubleArray {
        val c = x.c
        val out = DoubleArray(x.n)
        for (i in 0 until x.n) {
            val n1 = (x.hh10[i] - x.ll10[i]) / 10
            val n2 = (if (i >= 10) x.hh10[i - 10] - x.ll10[i - 10] else Double.NaN) / 10
            val n3 = (x.hh20[i] - x.ll20[i]) / 20
            val dim = (ln(n1 + n2) - ln(n3)) / LN2
            val fa = min(max(exp(-4.6 * (dim - 1)), 0.01), 1.0)
            val a = if (fa == fa) fa else 1.0
            out[i] = if (i == 0) c[0] else a * c[i] + (1 - a) * out[i - 1]
        }
        return out
    }

    /** Chande's variable-index average 9: an EMA 9 whose speed is scaled by |CMO 9|. */
    private fun vidya9(x: Bars): DoubleArray {
        val c = x.c
        val out = DoubleArray(x.n)
        for (i in 0 until x.n) {
            val vk = nanToNum(abs(x.cmo9[i]) / 100) * (2.0 / 10)
            out[i] = if (i == 0) c[0] else vk * c[i] + (1 - vk) * out[i - 1]
        }
        return out
    }

    /** McGinley dynamic 14: follows faster when the close is below it, slower when above. */
    private fun mcg14(x: Bars): DoubleArray {
        val c = x.c
        val out = DoubleArray(x.n)
        out[0] = c[0]
        for (i in 1 until x.n) {
            val m = out[i - 1]
            out[i] = m + (c[i] - m) / (0.6 * 14 * (c[i] / m).pow(4.0))
        }
        return out
    }

    /** Holt's double exponential smoothing (level and trend, both 2/21): the level. */
    private fun holt20(x: Bars): DoubleArray {
        val c = x.c
        val a = 2.0 / 21
        val level = DoubleArray(x.n)
        val trend = DoubleArray(x.n)
        level[0] = c[0]
        for (i in 1 until x.n) {
            level[i] = (1 - a) * (level[i - 1] + trend[i - 1]) + a * c[i]
            trend[i] = (1 - a) * trend[i - 1] + a * (level[i] - level[i - 1])
        }
        return level
    }

    /** Ahrens' average 9: steps towards the close from the middle of itself now and itself 9 bars ago. */
    private fun ahrens9(x: Bars): DoubleArray {
        val c = x.c
        val out = DoubleArray(x.n)
        out[0] = c[0]
        for (i in 1 until x.n) {
            val back = if (i >= 9) out[i - 9] else out[0]
            out[i] = out[i - 1] + (c[i] - (out[i - 1] + back) / 2) / 9
        }
        return out
    }

    /** The four Laguerre stages: L0 = 0.7 close + 0.3 L0 before; each next stage is an all-pass of the one above. */
    private fun laguerre(c: DoubleArray): Array<DoubleArray> {
        val n = c.size
        val s = Array(4) { DoubleArray(n) }
        for (k in 0 until 4) s[k][0] = c[0]
        for (i in 1 until n) {
            val p = i - 1
            s[0][i] = 0.7 * c[i] + 0.3 * s[0][p]
            s[1][i] = -0.3 * s[0][i] + s[0][p] + 0.3 * s[1][p]
            s[2][i] = -0.3 * s[1][i] + s[1][p] + 0.3 * s[2][p]
            s[3][i] = -0.3 * s[2][i] + s[2][p] + 0.3 * s[3][p]
        }
        return s
    }

    /** Laguerre filter: the four stages weighted 1, 2, 2, 1. */
    private fun lag07(x: Bars): DoubleArray {
        val s = x.stages
        return DoubleArray(x.n) { (s[0][it] + 2 * s[1][it] + 2 * s[2][it] + s[3][it]) / 6 }
    }

    /** Tillson's T3 (5, 0.7): six EMA 5s in a row, mixed by the volume factor's cubic. */
    private fun t3(x: Bars): DoubleArray {
        var e = x.c
        val es = ArrayList<DoubleArray>(6)
        for (k in 0 until 6) {
            e = ema(e, 5)
            es.add(e)
        }
        return DoubleArray(x.n) { T3_E6 * es[5][it] + T3_E5 * es[4][it] + T3_E4 * es[3][it] + T3_E3 * es[2][it] }
    }

    /** Zero-lag EMA 20: an EMA of the close pushed forward by its own 9-bar change (before bar 9: against the first close). */
    private fun zlema20(x: Bars): DoubleArray {
        val c = x.c
        return ema(DoubleArray(x.n) { c[it] + (c[it] - (if (it >= 9) nanToNum(c[it - 9], c[0]) else c[0])) }, 20)
    }

    /** Arnaud Legoux average 9: a Gaussian-weighted average leaning to the newest bars (offset 0.85, sigma 6). */
    private fun alma9(x: Bars): DoubleArray =
        wsum(x.c, DoubleArray(9) { k -> exp(-((k - 0.85 * 8).let { it * it }) / (2 * (9.0 / 6).let { it * it })) })

    /** Ehlers' two-pole super-smoother 15 of the close (from zero, so its first 30 bars are not used). */
    private fun ssf15(x: Bars): DoubleArray {
        val s = superSmooth(x.c, SSF15_A, SSF15_B)
        return DoubleArray(x.n) { if (it >= 30) s[it] else Double.NaN }
    }

    /** Double EMA 14: twice the EMA minus the EMA of the EMA. */
    private fun dema14(x: Bars): DoubleArray {
        val e = ema(x.c, 14)
        val ee = ema(e, 14)
        return DoubleArray(x.n) { 2 * e[it] - ee[it] }
    }

    /** Triangular average 20: an 11-bar average of the 10-bar average. */
    private fun tma20(x: Bars): DoubleArray = sma(sma(x.c, 10), 11)

    /** Sine-weighted average 20: the weights are half a sine wave. */
    private fun swma20(x: Bars): DoubleArray = wsum(x.c, DoubleArray(20) { sin((it + 1) * Math.PI / 21) })

    /** Parabolic SAR (start 0.02, step 0.02, most 0.2), starting long from the first bar's low. */
    private fun psar(x: Bars): DoubleArray {
        val h = x.h
        val l = x.l
        val sar = DoubleArray(x.n)
        var long = true
        var ep = h[0]
        var af = 0.02
        sar[0] = l[0]
        for (i in 1 until x.n) {
            var s = sar[i - 1] + af * (ep - sar[i - 1])
            if (long) {
                s = pyMin(pyMin(s, l[i - 1]), if (i > 1) l[i - 2] else l[i - 1])
                if (l[i] < s) {
                    long = false; s = ep; ep = l[i]; af = 0.02
                } else if (h[i] > ep) {
                    ep = h[i]; af = pyMin(af + 0.02, 0.2)
                }
            } else {
                s = pyMax(pyMax(s, h[i - 1]), h[i - 2])                        // a short trend starts at bar 1 at the earliest: i >= 2 here
                if (h[i] > s) {
                    long = true; s = ep; ep = h[i]; af = 0.02
                } else if (l[i] < ep) {
                    ep = l[i]; af = pyMin(af + 0.02, 0.2)
                }
            }
            sar[i] = s
        }
        return sar
    }

    // =====================================================================================================================
    // Channels.
    // =====================================================================================================================

    /** Donchian 20: between the lowest low and the highest high of the 20 bars BEFORE this one. */
    private fun donchian20(x: Bars): DoubleArray = x.position(lag(x.hh20, 1), lag(x.ll20, 1))

    /** Acceleration bands 20: the 20-bar averages of the high and the low, each pushed out by the bar's own range share. */
    private fun accel20(x: Bars): DoubleArray {
        val wide = DoubleArray(x.n) { 4 * (x.h[it] - x.l[it]) / (x.h[it] + x.l[it]) }
        return x.position(sma(DoubleArray(x.n) { x.h[it] * (1 + wide[it]) }, 20), sma(DoubleArray(x.n) { x.l[it] * (1 - wide[it]) }, 20))
    }

    /** STARC bands: the 6-bar average of the close plus and minus twice Wilder's ATR 15. */
    private fun starc(x: Bars): DoubleArray {
        val mid = sma(x.c, 6)
        val a15 = rma(x.tr, 15)
        return x.position(DoubleArray(x.n) { mid[it] + 2 * a15[it] }, DoubleArray(x.n) { mid[it] - 2 * a15[it] })
    }

    /** Moving-average channel 20: between the 20-bar average of the lows and of the highs. */
    private fun mac20(x: Bars): DoubleArray = x.position(sma(x.h, 20), sma(x.l, 20))

    // =====================================================================================================================
    // Oscillators.
    // =====================================================================================================================

    /** Laguerre RSI: the rises between the four Laguerre stages over rises plus falls (0 when there are neither). */
    private fun laguerreRsi(x: Bars): DoubleArray {
        val s = x.stages
        return DoubleArray(x.n) {
            val cu = max(s[0][it] - s[1][it], 0.0) + max(s[1][it] - s[2][it], 0.0) + max(s[2][it] - s[3][it], 0.0)
            val cd = max(s[1][it] - s[0][it], 0.0) + max(s[2][it] - s[1][it], 0.0) + max(s[3][it] - s[2][it], 0.0)
            if (cu + cd > 0) cu / (cu + cd) else 0.0
        }
    }

    /** DeMarker 14: the average rise of the highs over that plus the average fall of the lows. */
    private fun demarker14(x: Bars): DoubleArray {
        val a = sma(DoubleArray(x.n) { max(if (it >= 1) x.h[it] - x.h[it - 1] else Double.NaN, 0.0) }, 14)
        val b = sma(DoubleArray(x.n) { max(if (it >= 1) x.l[it - 1] - x.l[it] else Double.NaN, 0.0) }, 14)
        return DoubleArray(x.n) { a[it] / gt0(a[it] + b[it]) }
    }

    /** Ehlers' centre of gravity 10: where the weight of the last 10 closes sits, around zero. */
    private fun centreOfGravity10(x: Bars): DoubleArray {
        val w = wsum(x.c, DoubleArray(10) { (10 - it).toDouble() })
        val s = rollSum(x.c, 10)
        return DoubleArray(x.n) { -w[it] * 55 / s[it] + 5.5 }
    }

    /** Ehlers' roofing filter: a 48-bar two-pole high-pass of the close, its 2-bar mean, then the 10-bar super-smoother. */
    private fun roofing(c: DoubleArray): DoubleArray {
        val n = c.size
        val hp = DoubleArray(n)
        val k1 = (1 - ROOF_AL / 2) * (1 - ROOF_AL / 2)
        val k2 = 2 * (1 - ROOF_AL)
        val k3 = (1 - ROOF_AL) * (1 - ROOF_AL)
        for (i in 2 until n) hp[i] = k1 * (c[i] - 2 * c[i - 1] + c[i - 2]) + k2 * hp[i - 1] - k3 * hp[i - 2]
        val s = superSmooth(DoubleArray(n) { (hp[it] + (if (it == 0) 0.0 else hp[it - 1])) / 2 }, SSF10_A, SSF10_B)
        return DoubleArray(n) { if (it >= 100) s[it] else Double.NaN }
    }

    /** Stochastic of the roofing filter: where it sits in its own last 20 bars. */
    private fun roofStochastic(x: Bars): DoubleArray {
        val top = rollMax(x.roof, 20)
        val bottom = rollMin(x.roof, 20)
        return DoubleArray(x.n) { (x.roof[it] - bottom[it]) / (if (top[it] > bottom[it]) top[it] - bottom[it] else Double.NaN) }
    }

    /** Ergodic (true strength) 25, 13: the double-smoothed change over the double-smoothed absolute change. */
    private fun ergodic(x: Bars): DoubleArray {
        val a = ema(ema(x.d, 25), 13)
        val b = ema(ema(DoubleArray(x.n) { abs(x.d[it]) }, 25), 13)
        return DoubleArray(x.n) { 100 * a[it] / gt0(b[it]) }
    }

    /** Forecast oscillator 14: the close against the last bar's least-squares forecast of it, in percent. */
    private fun forecastOsc14(x: Bars): DoubleArray {
        val fc = DoubleArray(x.n) { x.lsma14[it] + 6 * (x.w14[it] - x.s14[it]) / 13 }
        return DoubleArray(x.n) { 100 * (x.c[it] - (if (it >= 1) fc[it - 1] else Double.NaN)) / x.c[it] }
    }

    /** Intraday momentum index 14: the up bars' bodies over all bodies. */
    private fun intradayMomentum14(x: Bars): DoubleArray =
        upShare(DoubleArray(x.n) { max(x.c[it] - x.o[it], 0.0) }, DoubleArray(x.n) { max(x.o[it] - x.c[it], 0.0) }, 14)

    /** Kairi 14: the close's distance from its 14-bar average, in percent. */
    private fun kairi14(x: Bars): DoubleArray = DoubleArray(x.n) { 100 * (x.c[it] - x.s14[it]) / x.s14[it] }

    /** Relative vigor 10: the average body over the average range. */
    private fun vigor10(x: Bars): DoubleArray {
        val body = sma(DoubleArray(x.n) { x.c[it] - x.o[it] }, 10)
        val range = sma(DoubleArray(x.n) { x.h[it] - x.l[it] }, 10)
        return DoubleArray(x.n) { body[it] / gt0(range[it]) }
    }

    /** Percentage price oscillator: EMA 12 against EMA 26, in percent. */
    private fun ppo(x: Bars): DoubleArray {
        val fast = ema(x.c, 12)
        val slow = ema(x.c, 26)
        return DoubleArray(x.n) { 100 * (fast[it] - slow[it]) / slow[it] }
    }

    /** Pretty good oscillator 14: the close's distance from its 14-bar average, in EMA-14 true ranges. */
    private fun prettyGood14(x: Bars): DoubleArray = DoubleArray(x.n) { (x.c[it] - x.s14[it]) / gt0(x.emaTr14[it]) }

    /** Price momentum oscillator: ten times the 1-bar percent change, smoothed by 2/35 and then by 2/20. */
    private fun pmo(x: Bars): DoubleArray = ewmAlpha(ewmAlpha(DoubleArray(x.n) { 100 * x.d[it] / x.pc[it] * 10 }, 2.0 / 35), 2.0 / 20)

    /** Random walk index 14, up side minus down side: the 14-bar reach over ATR x root 14. */
    private fun randomWalk14(x: Bars): DoubleArray {
        val a14 = rma(x.tr, 14)
        val root = sqrt(14.0)
        return DoubleArray(x.n) {
            val lowBack = if (it >= 14) x.l[it - 14] else Double.NaN
            val highBack = if (it >= 14) x.h[it - 14] else Double.NaN
            ((x.h[it] - lowBack) - (highBack - x.l[it])) / gt0(a14[it] * root)
        }
    }

    /** Chande's range action verification index: the 7-bar average against the 65-bar one, in percent. */
    private fun ravi(x: Bars): DoubleArray {
        val fast = sma(x.c, 7)
        val slow = sma(x.c, 65)
        return DoubleArray(x.n) { 100 * (fast[it] - slow[it]) / slow[it] }
    }

    /** Relative momentum index (5, 14): an RSI of the 5-bar change; not used before bar 20. */
    private fun relativeMomentum(x: Bars): DoubleArray {
        val m5 = DoubleArray(x.n) { if (it >= 5) x.c[it] - x.c[it - 5] else Double.NaN }
        val u = rma(DoubleArray(x.n) { nanToNum(max(m5[it], 0.0)) }, 14)
        val d = rma(DoubleArray(x.n) { nanToNum(max(-m5[it], 0.0)) }, 14)
        return DoubleArray(x.n) { if (it >= 20) 100 * u[it] / gt0(u[it] + d[it]) else Double.NaN }
    }

    /** Relative volatility index (10, 14): the 10-bar deviation of the close, summed on up bars against down bars; not before bar 24. */
    private fun relativeVolatility(x: Bars): DoubleArray {
        val sd10 = rollStd0(x.c, 10)
        val u = ema(DoubleArray(x.n) { nanToNum(if (x.d[it] > 0) sd10[it] else 0.0) }, 14)
        val d = ema(DoubleArray(x.n) { nanToNum(if (x.d[it] < 0) sd10[it] else 0.0) }, 14)
        return DoubleArray(x.n) { if (it >= 24) 100 * u[it] / gt0(u[it] + d[it]) else Double.NaN }
    }

    /** Smoothed rate of change: EMA 13 against itself 21 bars ago, in percent. */
    private fun smoothedRoc(x: Bars): DoubleArray {
        val e = ema(x.c, 13)
        return DoubleArray(x.n) {
            val back = if (it >= 21) e[it - 21] else Double.NaN
            100 * (e[it] - back) / back
        }
    }

    /** Connors RSI: the mean of RSI 3 of the close, RSI 2 of the up / down streak, and the 1-bar change's rank in its last 100. */
    private fun connorsRsi(x: Bars): DoubleArray {
        val streak = DoubleArray(x.n)
        for (i in 1 until x.n) {
            val p = streak[i - 1]
            streak[i] = if (x.d[i] > 0) (if (p > 0) p + 1 else 1.0) else if (x.d[i] < 0) (if (p < 0) p - 1 else -1.0) else 0.0
        }
        val a = rsi(x.c, 3)
        val b = rsi(streak, 2)
        val rank = rollRankPct(DoubleArray(x.n) { 100 * x.d[it] / x.pc[it] }, 100)
        return DoubleArray(x.n) { (a[it] + b[it] + rank[it]) / 3 }
    }

    /** Stochastic momentum index (10, 3, 3): the close against the middle of its 10-bar range, double-smoothed; not before bar 16. */
    private fun stochasticMomentum(x: Bars): DoubleArray {
        val rel = ema(ema(DoubleArray(x.n) { nanToNum(x.c[it] - (x.hh10[it] + x.ll10[it]) / 2) }, 3), 3)
        val range = ema(ema(DoubleArray(x.n) { nanToNum(x.hh10[it] - x.ll10[it]) }, 3), 3)
        return DoubleArray(x.n) { if (it >= 16) 200 * rel[it] / gt0(range[it]) else Double.NaN }
    }

    /** Trend continuation factor 35, plus side minus minus side, in ATRs a bar. */
    private fun trendContinuation35(x: Bars): DoubleArray {
        val runUp = DoubleArray(x.n)
        val runDown = DoubleArray(x.n)
        for (i in 1 until x.n) {
            runUp[i] = if (x.up[i] > 0) x.up[i] + runUp[i - 1] else 0.0
            runDown[i] = if (x.dn[i] > 0) x.dn[i] + runDown[i - 1] else 0.0
        }
        val su = rollSum(x.up, 35)
        val sd = rollSum(x.dn, 35)
        val ru = rollSum(runUp, 35)
        val rd = rollSum(runDown, 35)
        return DoubleArray(x.n) { ((su[it] - rd[it]) - (sd[it] - ru[it])) / (x.atr[it] * 35) }
    }

    /** The close's 20-bar change (NaN before bar 20). */
    private fun momentum20(x: Bars) = DoubleArray(x.n) { if (it >= 20) x.c[it] - x.c[it - 20] else Double.NaN }

    /** Trend detection index, its direction: the sum of the last 20 twenty-bar changes, in ATRs a bar. */
    private fun trendDetectionDir(x: Bars): DoubleArray {
        val s = rollSum(momentum20(x), 20)
        return DoubleArray(x.n) { s[it] / (x.atr[it] * 20) }
    }

    /** Trend detection index: |that sum| minus the absolute changes of the 20 bars before those, in ATRs a bar. */
    private fun trendDetection(x: Bars): DoubleArray {
        val m = momentum20(x)
        val s = rollSum(m, 20)
        val am = DoubleArray(x.n) { abs(m[it]) }
        val a40 = rollSum(am, 40)
        val a20 = rollSum(am, 20)
        return DoubleArray(x.n) { (abs(s[it]) - (a40[it] - a20[it])) / (x.atr[it] * 20) }
    }

    /** Trend intensity index (60, 30): how much of the last 30 bars' distance from the 60-bar average was above it. */
    private fun trendIntensity(x: Bars): DoubleArray {
        val s60 = sma(x.c, 60)
        return upShare(DoubleArray(x.n) { max(x.c[it] - s60[it], 0.0) }, DoubleArray(x.n) { max(-(x.c[it] - s60[it]), 0.0) }, 30)
    }

    /** Trend trigger factor 15: buying power (this 15-bar high over the last 15-bar low) against selling power. */
    private fun trendTrigger15(x: Bars): DoubleArray {
        val hh = rollMax(x.h, 15)
        val ll = rollMin(x.l, 15)
        return DoubleArray(x.n) {
            val bp = hh[it] - (if (it >= 15) ll[it - 15] else Double.NaN)
            val sp = (if (it >= 15) hh[it - 15] else Double.NaN) - ll[it]
            100 * (bp - sp) / (if (bp + sp != 0.0) 0.5 * (bp + sp) else Double.NaN)
        }
    }

    /** Vertical horizontal filter 28: the closes' 28-bar range over the sum of their absolute changes. */
    private fun verticalHorizontal28(x: Bars): DoubleArray {
        val top = rollMax(x.c, 28)
        val bottom = rollMin(x.c, 28)
        val path = rollSum(DoubleArray(x.n) { abs(x.d[it]) }, 28)
        return DoubleArray(x.n) { (top[it] - bottom[it]) / gt0(path[it]) }
    }

    /** Z-score 20: the close's distance from its 20-bar average, in 20-bar standard deviations. */
    private fun zScore20(x: Bars): DoubleArray {
        val mean = sma(x.c, 20)
        val sd = rollStd0(x.c, 20)
        return DoubleArray(x.n) { (x.c[it] - mean[it]) / gt0(sd[it]) }
    }

    /** Derivative oscillator: RSI 14 (50 where it has none) smoothed by EMA 5 then EMA 3, minus its own 9-bar average. */
    private fun derivative(x: Bars): DoubleArray {
        val r = rsi(x.c, 14)
        val s = ema(ema(DoubleArray(x.n) { nanToNum(r[it], 50.0) }, 5), 3)
        val m = sma(s, 9)
        return DoubleArray(x.n) { s[it] - m[it] }
    }

    /** 100 x the rolling sum of the ups over the sum of ups plus downs (the plain-sum RSI, the IMI and the TII share it). */
    private fun upShare(up: DoubleArray, down: DoubleArray, n: Int): DoubleArray {
        val a = rollSum(up, n)
        val b = rollSum(down, n)
        return DoubleArray(up.size) { 100 * a[it] / gt0(a[it] + b[it]) }
    }

    /** Wilder's RSI n of any series. */
    private fun rsi(x: DoubleArray, n: Int): DoubleArray {
        val u = rma(DoubleArray(x.size) { max(if (it == 0) 0.0 else x[it] - x[it - 1], 0.0) }, n)
        val d = rma(DoubleArray(x.size) { max(-(if (it == 0) 0.0 else x[it] - x[it - 1]), 0.0) }, n)
        return DoubleArray(x.size) { 100 * u[it] / gt0(u[it] + d[it]) }
    }

    /** Ehlers' two-pole super-smoother from its two constants (a NaN input counts as 0; it starts from zero). */
    private fun superSmooth(x: DoubleArray, a1: Double, b1: Double): DoubleArray {
        val c3 = -a1 * a1
        val c1 = 1 - b1 - c3
        val out = DoubleArray(x.size)
        for (i in x.indices) {
            val xi = if (x[i] == x[i]) x[i] else 0.0
            out[i] = c1 * xi + b1 * (if (i > 0) out[i - 1] else 0.0) + c3 * (if (i > 1) out[i - 2] else 0.0)
        }
        return out
    }

    // =====================================================================================================================
    // numpy's and pandas' own steps (internal: the test holds each to pandas on arrays with NaN and inf in them).
    // Every window here is 2 bars or more.
    // =====================================================================================================================

    /** Tillson's T3 mix at a = 0.7, as Python's own doubles: -a^3, 3a^2 + 3a^3, -6a^2 - 3a - 3a^3, 1 + 3a + a^3 + 3a^2. */
    internal const val T3_E6 = -0.3429999999999999
    internal const val T3_E5 = 2.4989999999999997
    internal const val T3_E4 = -6.068999999999999
    internal const val T3_E3 = 4.912999999999999
    /** The super-smoother's a1 = exp(-sqrt(2) pi / n) and b1 = 2 a1 cos(sqrt(2) pi / n) for n = 15 and n = 10, as numpy's doubles. */
    internal const val SSF15_A = 0.7436444888795796
    internal const val SSF15_B = 1.4225247465902122
    internal const val SSF10_A = 0.6412805169680226
    internal const val SSF10_B = 1.1580458998309644
    /** The roofing filter's high-pass alpha, (cos q + sin q - 1) / cos q at q = 2 pi / (48 sqrt 2), as numpy's double. */
    internal const val ROOF_AL = 0.08852627461467247
    private val LN2 = ln(2.0)
    /** pandas' "this update lost nearly every digit": the machine epsilon x 1,000. */
    private const val UNSTABLE = 2.220446049250313e-16 * 1e3

    /** x where it is above zero, else NaN (numpy's `where(x > 0, x, nan)`; NaN stays NaN). */
    internal fun gt0(x: Double): Double = if (x > 0) x else Double.NaN

    /** numpy's nan_to_num: NaN becomes [nan], +inf / -inf the largest / smallest double. */
    internal fun nanToNum(x: Double, nan: Double = 0.0): Double =
        if (x != x) nan else if (x == Double.POSITIVE_INFINITY) Double.MAX_VALUE else if (x == Double.NEGATIVE_INFINITY) -Double.MAX_VALUE else x

    /** Python's min(a, b) and max(a, b): b only when it is strictly smaller / larger (so a NaN never replaces, and is never replaced). */
    private fun pyMin(a: Double, b: Double): Double = if (b < a) b else a
    private fun pyMax(a: Double, b: Double): Double = if (b > a) b else a

    /** pandas turns +inf and -inf into NaN before every rolling and ewm pass. */
    internal fun prep(x: DoubleArray): DoubleArray = DoubleArray(x.size) { if (x[it].isInfinite()) Double.NaN else x[it] }

    /** x moved k bars later (the first k: NaN). */
    internal fun lag(x: DoubleArray, k: Int): DoubleArray = DoubleArray(x.size) { if (it >= k) x[it - k] else Double.NaN }

    /** numpy's sum of up to 128 numbers: under 8 one by one, else eight running sums joined in pairs and then the rest. */
    internal fun npSum(a: DoubleArray): Double {
        val n = a.size
        if (n < 8) {
            var s = 0.0
            for (v in a) s += v
            return s
        }
        val r = DoubleArray(8) { a[it] }
        var i = 8
        while (i < n - n % 8) {
            for (j in 0 until 8) r[j] += a[i + j]
            i += 8
        }
        var s = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]))
        while (i < n) s += a[i++]
        return s
    }

    /** pandas' rolling(n).sum(): online, Kahan-compensated adds and removes; n equal values in a row answer value x n. */
    internal fun rollSum(x0: DoubleArray, n: Int): DoubleArray = rollSumOrMean(x0, n, mean = false)

    /** pandas' rolling(n).mean(), [sma]: the same running sum over the count; never below zero when every value is above (and the reverse). */
    internal fun sma(x0: DoubleArray, n: Int): DoubleArray = rollSumOrMean(x0, n, mean = true)

    private fun rollSumOrMean(x0: DoubleArray, n: Int, mean: Boolean): DoubleArray {
        val x = prep(x0)
        val out = DoubleArray(x.size)
        var sum = 0.0
        var compAdd = 0.0
        var compRemove = 0.0
        var nobs = 0
        var negatives = 0
        var same = 0
        var prev = if (x.isEmpty()) Double.NaN else x[0]
        for (i in x.indices) {
            if (i >= n) {
                val v = x[i - n]
                if (v == v) {
                    nobs--
                    val y = -v - compRemove
                    val t = sum + y
                    compRemove = t - sum - y
                    sum = t
                    if (signBit(v)) negatives--
                }
            }
            val v = x[i]
            if (v == v) {
                nobs++
                val y = v - compAdd
                val t = sum + y
                compAdd = t - sum - y
                sum = t
                if (signBit(v)) negatives++
                same = if (v == prev) same + 1 else 1
                prev = v
            }
            out[i] = if (nobs < n) Double.NaN
            else if (!mean) (if (same >= nobs) prev * nobs else sum)
            else {
                val r = sum / nobs
                if (same >= nobs) prev else if (negatives == 0 && r < 0) 0.0 else if (negatives == nobs && r > 0) 0.0 else r
            }
        }
        return out
    }

    private fun signBit(v: Double): Boolean = java.lang.Double.doubleToRawLongBits(v) < 0

    /** pandas' rolling(n).max() / .min(): NaN until the window holds n real values (so any NaN in it gives NaN). */
    internal fun rollMax(x0: DoubleArray, n: Int): DoubleArray {
        val x = prep(x0)
        return DoubleArray(x.size) { i ->
            var m = Double.NaN
            if (i >= n - 1) {
                m = x[i]
                for (j in i - n + 1 until i) m = max(m, x[j])
            }
            m
        }
    }

    internal fun rollMin(x0: DoubleArray, n: Int): DoubleArray {
        val x = prep(x0)
        return DoubleArray(x.size) { i ->
            var m = Double.NaN
            if (i >= n - 1) {
                m = x[i]
                for (j in i - n + 1 until i) m = min(m, x[j])
            }
            m
        }
    }

    /** pandas' rolling(n).median(): the middle value, or the mean of the two middle ones. */
    internal fun rollMedian(x0: DoubleArray, n: Int): DoubleArray {
        val x = prep(x0)
        val w = DoubleArray(n)
        return DoubleArray(x.size) { i ->
            var m = Double.NaN
            if (i >= n - 1) {
                System.arraycopy(x, i - n + 1, w, 0, n)
                w.sort()                                                          // a NaN sorts last
                if (w[n - 1] == w[n - 1]) m = if (n % 2 == 1) w[n / 2] else (w[n / 2] + w[n / 2 - 1]) / 2
            }
            m
        }
    }

    /** pandas' rolling(n).std(ddof=0): Welford's running mean and squares with Kahan compensation, recomputed when an update was unstable. */
    internal fun rollStd0(x0: DoubleArray, n: Int): DoubleArray {
        val x = prep(x0)
        val out = DoubleArray(x.size)
        val s = VarState()
        for (i in x.indices) {
            if (i >= n) s.remove(x[i - n])
            s.add(x[i])
            if (s.unstable) {
                s.reset()
                var j = max(i - n + 1, 0)
                while (j <= i) s.add(x[j++])
                s.unstable = false
            }
            out[i] = if (s.nobs < n) Double.NaN else sqrt(max(s.ssq / s.nobs, 0.0))          // pandas' zsqrt: below zero counts as 0
        }
        return out
    }

    private class VarState {
        @JvmField var nobs = 0.0
        @JvmField var mean = 0.0
        @JvmField var ssq = 0.0
        @JvmField var compAdd = 0.0
        @JvmField var compRemove = 0.0
        @JvmField var unstable = false

        fun reset() { nobs = 0.0; mean = 0.0; ssq = 0.0; compAdd = 0.0; compRemove = 0.0 }

        fun add(v: Double) {
            if (v != v) return
            val before = ssq
            nobs += 1
            val prevMean = mean - compAdd
            val y = v - compAdd
            val t = y - mean
            compAdd = t + mean - y
            mean += t / nobs
            ssq += (v - prevMean) * (v - mean)
            if (before * UNSTABLE > ssq) unstable = true
        }

        fun remove(v: Double) {
            if (v != v) return
            val before = ssq
            nobs -= 1
            if (nobs != 0.0) {
                val prevMean = mean - compRemove
                val y = v - compRemove
                val t = y - mean
                compRemove = t + mean - y
                mean -= t / nobs
                ssq -= (v - prevMean) * (v - mean)
                if (before * UNSTABLE > ssq) unstable = true
            } else {
                mean = 0.0; ssq = 0.0; unstable = false
            }
        }
    }

    /**
     * pandas' rolling(n).kurt(): running central moments (mean, m2, m3, m4), added and removed bar by bar; once an update was unstable
     * every later window is computed afresh (pandas never clears that mark); n equal values answer -3, a variance near zero NaN.
     * A window that empties (its last real value leaves) divides by zero and pandas 3.0.5 then answers NaN to the end: so does this.
     */
    internal fun rollKurt(x0: DoubleArray, n: Int): DoubleArray {
        val x = prep(x0)
        val out = DoubleArray(x.size)
        val minp = max(n, 4)
        val s = KurtState()
        for (i in x.indices) {
            val start = max(i - n + 1, 0)
            if (i > 0) {
                if (i >= n) s.remove(x[i - n])
                s.add(x[i])
            }
            if (i == 0 || s.unstable) {
                s.reset(x[start])
                var j = start
                while (j <= i) s.add(x[j++])
            }
            out[i] = s.kurt(minp)
        }
        return out
    }

    private class KurtState {
        @JvmField var nobs = 0
        @JvmField var mean = 0.0
        @JvmField var m2 = 0.0
        @JvmField var m3 = 0.0
        @JvmField var m4 = 0.0
        @JvmField var unstable = false
        @JvmField var same = 0
        @JvmField var prev = Double.NaN

        fun reset(first: Double) { nobs = 0; mean = 0.0; m2 = 0.0; m3 = 0.0; m4 = 0.0; same = 0; prev = first }

        fun add(v: Double) {
            if (v != v) return
            nobs++
            val n = nobs.toDouble()
            val delta = v - mean
            val deltaN = delta / n
            val term1 = delta * deltaN * (n - 1.0)
            val m4Update = deltaN * (-4.0 * m3 + deltaN * (6 * m2 + term1 * (n * n - 3.0 * n + 3.0)))
            val newM4 = m4 + m4Update
            if ((abs(m4Update) + abs(m4)) * UNSTABLE > abs(newM4)) unstable = true
            m4 = newM4
            m3 += deltaN * (term1 * (n - 2.0) - 3.0 * m2)
            m2 += term1
            mean += deltaN
            same = if (v == prev) same + 1 else 1
            prev = v
        }

        fun remove(v: Double) {
            if (v != v) return
            nobs--
            val n = nobs.toDouble()
            val delta = v - mean
            val deltaN = delta / n
            val term1 = deltaN * delta * (n + 1.0)
            val m4Update = deltaN * (4.0 * m3 + deltaN * (6.0 * m2 - term1 * (n * n + 3.0 * n + 3.0)))
            val newM4 = m4 + m4Update
            if ((abs(m4Update) + abs(m4)) * UNSTABLE > abs(newM4)) unstable = true
            m4 = newM4
            m3 -= deltaN * (term1 * (n + 2.0) - 3.0 * m2)
            m2 -= term1
            mean -= deltaN
        }

        fun kurt(minp: Int): Double {
            if (nobs < minp) return Double.NaN
            if (same >= nobs) return -3.0
            val n = nobs.toDouble()
            if (m2 <= n * 1e-14) return Double.NaN
            val ratio = m4 / (m2 * m2)
            val inner = n * (n + 1.0) * ratio - 3.0 * (n - 1.0)
            return (n - 1.0) / ((n - 2.0) * (n - 3.0)) * inner
        }
    }

    /** `rolling(len(w)).apply(dot(window, w)) / w.sum()`: the weighted mean, w's last weight on the newest bar; a NaN in the window gives NaN. */
    internal fun wsum(x0: DoubleArray, w: DoubleArray): DoubleArray {
        val x = prep(x0)
        val n = w.size
        val total = npSum(w)
        return DoubleArray(x.size) { i ->
            var s = Double.NaN
            if (i >= n - 1) {
                s = 0.0
                for (j in 0 until n) s += x[i - n + 1 + j] * w[j]
            }
            s / total
        }
    }

    /** The linearly weighted average: weights 1 (oldest) .. n (newest). */
    internal fun wma(x: DoubleArray, n: Int): DoubleArray = wsum(x, DoubleArray(n) { it + 1.0 })

    /** `rolling(n).apply`: the percent of the window's earlier n - 1 values that are below its newest; NaN unless all n are real. */
    internal fun rollRankPct(x0: DoubleArray, n: Int): DoubleArray {
        val x = prep(x0)
        return DoubleArray(x.size) { i ->
            var r = Double.NaN
            if (i >= n - 1) {
                var below = 0
                var real = true
                for (j in i - n + 1 until i) {
                    if (x[j] != x[j]) real = false
                    if (x[j] < x[i]) below++
                }
                if (real && x[i] == x[i]) r = below.toDouble() / (n - 1) * 100
            }
            r
        }
    }

    /**
     * pandas' `ewm(com, adjust=False).mean()`: starts at the first value; each bar the old weight shrinks by (1 - alpha) and a real
     * value is mixed in, divided by (old weight + new weight); a NaN keeps the last answer (and lets the old weight shrink on).
     */
    internal fun ewm(x0: DoubleArray, com: Double): DoubleArray {
        val x = prep(x0)
        val out = DoubleArray(x.size)
        if (x.isEmpty()) return out
        val alpha = 1.0 / (1.0 + com)
        val keep = 1.0 - alpha
        var newWt = alpha
        var weighted = x[0]
        var oldWt = 1.0
        out[0] = weighted
        for (i in 1 until x.size) {
            val cur = x[i]
            if (weighted == weighted) {
                oldWt *= keep
                if (cur == cur) {
                    if (weighted != cur) {
                        if (com == 1.0) newWt = 1.0 - oldWt
                        weighted = oldWt * weighted + newWt * cur
                        weighted /= (oldWt + newWt)
                    }
                    oldWt = 1.0
                }
            } else if (cur == cur) {
                weighted = cur
            }
            out[i] = weighted
        }
        return out
    }

    /** `ewm(span=n, adjust=False).mean()`. */
    internal fun ema(x: DoubleArray, span: Int): DoubleArray = ewm(x, (span - 1) / 2.0)

    /** `ewm(alpha=a, adjust=False).mean()`. */
    internal fun ewmAlpha(x: DoubleArray, a: Double): DoubleArray = ewm(x, (1 - a) / a)

    /** Wilder's average: `ewm(alpha=1/n, adjust=False).mean()`. */
    internal fun rma(x: DoubleArray, n: Int): DoubleArray = ewmAlpha(x, 1.0 / n)
}
