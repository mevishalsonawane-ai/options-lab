package com.optionslab.engine.orb

import java.util.Random
import java.util.zip.GZIPInputStream
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

/**
 * The AI selector's indicator library ([AiSelLib], 11 Dec 2026) held to the research's own code (research R237's `library`, run by
 * android/tools/ai_sel_lib_fixture.py into /aisel/lib.json.gz):
 *  - every one of the 55 outputs of every series - three real 21-session index series and the seeded edge cases (1 to 60 bars, flat,
 *    flat - moving - flat, monotone, alternating, huge jumps, no-range bars, small prices, NaN bars): NaN exactly where the research
 *    has NaN, else within 1e-9 x max(1, |research|); the worst difference of each output is printed (the test report's standard output);
 *  - the names and their order;
 *  - causality: cutting or scrambling the bars after i never changes a value at or before i (to the bit);
 *  - the pandas steps (rolling sum / mean / max / min / median / std / kurt / apply, ewm) on arrays with NaN and inf in them, to the bit;
 *  - the constants written as Python's doubles against their formulas, and the small helpers' edges.
 */
class AiSelLibTest {
    private companion object {
        const val TOL = 1e-9

        @Suppress("UNCHECKED_CAST")
        val FX: Map<String, Any?> by lazy {
            MiniJson.parse(GZIPInputStream(AiSelLibTest::class.java.getResourceAsStream("/aisel/lib.json.gz")!!).bufferedReader().readText())
                as Map<String, Any?>
        }
    }

    /** A fixture array: null is NaN, "inf" / "-inf" the infinities. */
    private fun doubles(x: Any?): DoubleArray {
        val l = x as List<*>
        return DoubleArray(l.size) {
            when (val v = l[it]) {
                null -> Double.NaN
                "inf" -> Double.POSITIVE_INFINITY
                "-inf" -> Double.NEGATIVE_INFINITY
                else -> v as Double
            }
        }
    }

    @Suppress("UNCHECKED_CAST")
    private fun series(): List<Map<String, Any?>> = FX["series"] as List<Map<String, Any?>>

    private fun run(s: Map<String, Any?>): Map<String, DoubleArray> = AiSelLib.library(doubles(s["o"]), doubles(s["h"]), doubles(s["l"]), doubles(s["c"]))

    /** |mine - research| over max(1, |research|); 0 when both are NaN or the same infinity; infinite when only one is a number. */
    private fun rel(mine: Double, research: Double): Double =
        if (research.isNaN() || mine.isNaN()) (if (research.isNaN() && mine.isNaN()) 0.0 else Double.POSITIVE_INFINITY)
        else if (mine == research) 0.0
        else abs(mine - research) / max(1.0, abs(research))

    private fun same(a: Double, b: Double) = java.lang.Double.doubleToLongBits(a) == java.lang.Double.doubleToLongBits(b)

    @Test fun theNamesAreTheResearchsInItsOrder() {
        assertEquals(FX["names"], AiSelLib.NAMES)
        assertEquals(55, AiSelLib.NAMES.size)
        assertEquals(55, AiSelLib.NAMES.toSet().size)
        for (s in series()) assertEquals(AiSelLib.NAMES, run(s).keys.toList(), s["name"] as String)
    }

    @Suppress("UNCHECKED_CAST")
    @Test fun everyOutputOfEverySeriesIsTheResearchs() {
        val worst = LinkedHashMap<String, Pair<Double, String>>()
        val worstReal = HashMap<String, Double>()
        val bad = ArrayList<String>()
        var values = 0
        var exact = 0
        for (s in series()) {
            val name = s["name"] as String
            val n = (s["n"] as Double).toInt()
            val mine = run(s)
            val out = s["out"] as Map<String, Any?>
            assertEquals(AiSelLib.NAMES, out.keys.toList(), name)
            for (k in AiSelLib.NAMES) {
                val want = doubles(out[k])
                val got = mine.getValue(k)
                assertEquals(n, got.size, "$name $k")
                assertTrue(want.size == n || (s["kind"] == "real" && want.size == 300), "$name $k: ${want.size} expected values")
                val from = n - want.size
                for (j in want.indices) {
                    val r = rel(got[from + j], want[j])
                    values++
                    if (same(got[from + j], want[j]) || got[from + j] == want[j]) exact++
                    if (r > (worst[k]?.first ?: -1.0)) worst[k] = r to "$name bar ${from + j}: ${got[from + j]} vs ${want[j]}"
                    if (s["kind"] == "real" && r > (worstReal[k] ?: -1.0)) worstReal[k] = r
                    if (r > TOL && bad.size < 40) bad.add("$name $k bar ${from + j}: ${got[from + j]} vs the research's ${want[j]}")
                }
            }
        }
        println("AiSelLib parity: $values values of ${series().size} series, $exact the same double; worst |mine - research| / max(1, |research|)")
        println("by output (all series; the three real series only; where the worst is):")
        for ((k, v) in worst.entries.sortedByDescending { it.value.first }) println("  %-14s %.3e  %.3e  %s".format(k, v.first, worstReal[k], v.second))
        println("the same double on every value: ${worst.values.count { it.first == 0.0 }} of ${worst.size} outputs")
        assertTrue(bad.isEmpty(), bad.joinToString("\n"))
        assertTrue(values > 150_000)
    }

    /** The research's own promise ("bar i reads bars <= i only"): the head is the same to the bit whatever comes after it. */
    @Test fun aBarNeverReadsALaterBar() {
        val rnd = Random(237)
        for (s in series().filter { (it["n"] as Double) >= 300 }.take(4)) {
            val o = doubles(s["o"]); val h = doubles(s["h"]); val l = doubles(s["l"]); val c = doubles(s["c"])
            val n = c.size
            val whole = AiSelLib.library(o, h, l, c)
            for (cut in listOf(0, 1, 13, 29, 99, 100, 119, 250, n - 2)) {
                // (a) the series cut after bar `cut`; (b) the bars after it reversed, shifted and stretched
                val head = AiSelLib.library(o.copyOf(cut + 1), h.copyOf(cut + 1), l.copyOf(cut + 1), c.copyOf(cut + 1))
                val o2 = o.copyOf(); val h2 = h.copyOf(); val l2 = l.copyOf(); val c2 = c.copyOf()
                for (i in cut + 1 until n) {
                    val j = n - 1 - (i - cut - 1)
                    val f = 0.5 + rnd.nextDouble()
                    o2[i] = o[j] * f; c2[i] = c[j] * f + 3.0
                    h2[i] = max(o2[i], c2[i]) + rnd.nextDouble() * 20
                    l2[i] = minOf(o2[i], c2[i]) - rnd.nextDouble() * 20
                }
                val scrambled = AiSelLib.library(o2, h2, l2, c2)
                var changed = false
                for (k in AiSelLib.NAMES) {
                    for (i in 0..cut) {
                        assertTrue(same(whole.getValue(k)[i], head.getValue(k)[i]), "${s["name"]} $k bar $i changed when the series was cut after $cut")
                        assertTrue(same(whole.getValue(k)[i], scrambled.getValue(k)[i]), "${s["name"]} $k bar $i changed when the bars after $cut were scrambled")
                    }
                    if (cut + 1 < n && !same(whole.getValue(k)[n - 1], scrambled.getValue(k)[n - 1])) changed = true
                }
                assertTrue(changed, "the scramble after $cut changed nothing")
            }
        }
    }

    /** pandas' own answers on arrays with NaN, inf, a run of equal values, and the ones built to trip its recompute and its sign rule. */
    @Suppress("UNCHECKED_CAST")
    @Test fun theRollingAndEwmStepsArePandasOnHoles() {
        val prims = FX["prims"] as Map<String, Map<String, Any?>>
        val fns: Map<String, (DoubleArray) -> DoubleArray> = mapOf(
            "sum5" to { x -> AiSelLib.rollSum(x, 5) }, "mean5" to { x -> AiSelLib.sma(x, 5) },
            "sum3" to { x -> AiSelLib.rollSum(x, 3) }, "mean3" to { x -> AiSelLib.sma(x, 3) },
            "max5" to { x -> AiSelLib.rollMax(x, 5) }, "min5" to { x -> AiSelLib.rollMin(x, 5) },
            "median4" to { x -> AiSelLib.rollMedian(x, 4) }, "median5" to { x -> AiSelLib.rollMedian(x, 5) },
            "std5" to { x -> AiSelLib.rollStd0(x, 5) }, "kurt6" to { x -> AiSelLib.rollKurt(x, 6) },
            "wsum3" to { x -> AiSelLib.wsum(x, doubleArrayOf(1.0, 2.0, 3.0)) }, "rank4" to { x -> AiSelLib.rollRankPct(x, 4) },
            "ema3" to { x -> AiSelLib.ema(x, 3) }, "ema5" to { x -> AiSelLib.ema(x, 5) },
            "rma14" to { x -> AiSelLib.rma(x, 14) }, "alpha01" to { x -> AiSelLib.ewmAlpha(x, 2.0 / 20) },
        )
        var checked = 0
        val seen = HashSet<String>()
        for ((tag, case) in prims) {
            val x = doubles(case["in"])
            for ((name, want0) in case["out"] as Map<String, Any?>) {
                val want = doubles(want0)
                val got = fns.getValue(name)(x)
                assertEquals(want.size, got.size, "$tag $name")
                seen.add(name)
                for (i in want.indices) {
                    // the weighted sum is numpy's dot (its adding order is the machine's): 1e-12; every other step to the bit
                    val ok = if (name == "wsum3") rel(got[i], want[i]) <= 1e-12 else same(got[i], want[i]) || got[i] == want[i]
                    assertTrue(ok, "$tag $name at $i: ${got[i]} vs pandas' ${want[i]}")
                    checked++
                }
            }
        }
        assertEquals(fns.keys, seen)
        assertTrue(checked > 2500, "$checked values checked")
        // the sign rule really fired: a window of 0, 0, 0.189 whose running sum is left negative answers 0, and the mirror for negatives
        assertEquals(0.0, AiSelLib.sma(doubles(prims.getValue("p")["in"]), 3)[7])
        assertEquals(0.0, AiSelLib.sma(doubles(prims.getValue("q")["in"]), 3)[7])
    }

    @Test fun theConstantsAreTheirFormulas() {
        val a = 0.7
        assertEquals(-(a * a * a), AiSelLib.T3_E6, 1e-15)
        assertEquals(3 * a * a + 3 * a * a * a, AiSelLib.T3_E5, 1e-15)
        assertEquals(-6 * a * a - 3 * a - 3 * a * a * a, AiSelLib.T3_E4, 1e-15)
        assertEquals(1 + 3 * a + a * a * a + 3 * a * a, AiSelLib.T3_E3, 1e-15)
        assertEquals(1.0, AiSelLib.T3_E6 + AiSelLib.T3_E5 + AiSelLib.T3_E4 + AiSelLib.T3_E3, 1e-14)
        for ((n, ab) in mapOf(15 to (AiSelLib.SSF15_A to AiSelLib.SSF15_B), 10 to (AiSelLib.SSF10_A to AiSelLib.SSF10_B))) {
            val a1 = exp(-sqrt(2.0) * Math.PI / n)
            assertEquals(a1, ab.first, 1e-15)
            assertEquals(2 * a1 * cos(sqrt(2.0) * Math.PI / n), ab.second, 1e-15)
        }
        val q = 2 * Math.PI / (48 * sqrt(2.0))
        assertEquals((cos(q) + sin(q) - 1) / cos(q), AiSelLib.ROOF_AL, 1e-15)
    }

    @Test fun noBarsGiveEmptyOutputsAndUnequalLengthsAreRefused() {
        val none = AiSelLib.library(DoubleArray(0), DoubleArray(0), DoubleArray(0), DoubleArray(0))
        assertEquals(AiSelLib.NAMES, none.keys.toList())
        assertTrue(none.values.all { it.isEmpty() })
        val a = doubleArrayOf(1.0, 2.0)
        val b = doubleArrayOf(1.0)
        assertFailsWith<IllegalArgumentException> { AiSelLib.library(b, a, a, a) }
        assertFailsWith<IllegalArgumentException> { AiSelLib.library(a, b, a, a) }
        assertFailsWith<IllegalArgumentException> { AiSelLib.library(a, a, b, a) }
        assertFailsWith<IllegalArgumentException> { AiSelLib.library(a, a, a, b) }
        // one call keeps nothing: the same bars twice give the same doubles, and the inputs are left as they were
        val s = series().first()
        val o = doubles(s["o"]); val h = doubles(s["h"]); val l = doubles(s["l"]); val c = doubles(s["c"])
        val c0 = c.copyOf()
        val one = AiSelLib.library(o, h, l, c)
        val two = AiSelLib.library(o, h, l, c)
        assertTrue(c.contentEquals(c0))
        for (k in AiSelLib.NAMES) for (i in c.indices) assertTrue(same(one.getValue(k)[i], two.getValue(k)[i]))
    }

    @Test fun theSmallHelpersAtTheirEdges() {
        val nan = Double.NaN
        val inf = Double.POSITIVE_INFINITY
        // numpy's where(x > 0, x, nan) and nan_to_num
        assertEquals(2.5, AiSelLib.gt0(2.5))
        assertTrue(AiSelLib.gt0(0.0).isNaN() && AiSelLib.gt0(-1.0).isNaN() && AiSelLib.gt0(nan).isNaN())
        assertEquals(0.0, AiSelLib.nanToNum(nan))
        assertEquals(50.0, AiSelLib.nanToNum(nan, 50.0))
        assertEquals(Double.MAX_VALUE, AiSelLib.nanToNum(inf))
        assertEquals(-Double.MAX_VALUE, AiSelLib.nanToNum(-inf, 50.0))
        assertEquals(-3.25, AiSelLib.nanToNum(-3.25))
        // inf -> NaN before a rolling pass; the shift
        assertTrue(AiSelLib.prep(doubleArrayOf(1.0, inf, -inf, nan)).let { it[0] == 1.0 && it[1].isNaN() && it[2].isNaN() && it[3].isNaN() })
        assertTrue(AiSelLib.lag(doubleArrayOf(1.0, 2.0, 3.0), 1).let { it[0].isNaN() && it[1] == 1.0 && it[2] == 2.0 })
        assertTrue(AiSelLib.lag(doubleArrayOf(1.0, 2.0), 5).all { it.isNaN() })
        assertTrue(AiSelLib.lag(doubleArrayOf(1.0, 2.0), 0).contentEquals(doubleArrayOf(1.0, 2.0)))
        // numpy's sum: one by one under 8, eight running sums and a tail from 8
        assertEquals(0.0, AiSelLib.npSum(DoubleArray(0)))
        assertEquals(28.0, AiSelLib.npSum(DoubleArray(7) { it + 1.0 }))
        assertEquals(36.0, AiSelLib.npSum(DoubleArray(8) { it + 1.0 }))
        assertEquals(210.0, AiSelLib.npSum(DoubleArray(20) { it + 1.0 }))
        val big = doubleArrayOf(1e16, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0)            // numpy: ((1e16 + 1) + (1 + 1)) + ... then + the 9th
        assertEquals(((1e16 + 1.0) + (1.0 + 1.0)) + ((1.0 + 1.0) + (1.0 + 1.0)) + 1.0, AiSelLib.npSum(big))
        // nothing in, nothing out
        assertEquals(0, AiSelLib.rollSum(DoubleArray(0), 5).size)
        assertEquals(0, AiSelLib.sma(DoubleArray(0), 5).size)
        assertEquals(0, AiSelLib.ema(DoubleArray(0), 5).size)
        assertEquals(0, AiSelLib.rollStd0(DoubleArray(0), 5).size)
        assertEquals(0, AiSelLib.rollKurt(DoubleArray(0), 5).size)
        // a window longer than the series never fills
        assertTrue(AiSelLib.rollSum(doubleArrayOf(1.0, 2.0), 3).all { it.isNaN() })
        assertTrue(AiSelLib.rollMax(doubleArrayOf(1.0, 2.0), 3).all { it.isNaN() } && AiSelLib.rollMin(doubleArrayOf(1.0, 2.0), 3).all { it.isNaN() })
        assertTrue(AiSelLib.rollMedian(doubleArrayOf(1.0, 2.0), 3).all { it.isNaN() } && AiSelLib.wma(doubleArrayOf(1.0, 2.0), 3).all { it.isNaN() })
        assertTrue(AiSelLib.rollRankPct(doubleArrayOf(1.0, 2.0), 3).all { it.isNaN() })
        // the plain cases by hand
        assertEquals(listOf(6.0, 9.0), AiSelLib.rollSum(doubleArrayOf(1.0, 2.0, 3.0, 4.0), 3).drop(2))
        assertEquals(listOf(2.0, 3.0), AiSelLib.sma(doubleArrayOf(1.0, 2.0, 3.0, 4.0), 3).drop(2))
        assertEquals((1.0 * 1 + 2.0 * 2 + 4.0 * 3) / 6, AiSelLib.wma(doubleArrayOf(1.0, 2.0, 4.0), 3)[2])
        assertEquals(listOf(2.0, 3.0), AiSelLib.rollMedian(doubleArrayOf(1.0, 3.0, 2.0, 5.0), 3).drop(2))
        assertEquals(2.5, AiSelLib.rollMedian(doubleArrayOf(1.0, 3.0, 2.0, 5.0), 4)[3])
        assertEquals(100.0, AiSelLib.rollRankPct(doubleArrayOf(1.0, 2.0, 3.0), 3)[2])
        assertEquals(50.0, AiSelLib.rollRankPct(doubleArrayOf(1.0, 5.0, 3.0), 3)[2])
        assertTrue(AiSelLib.rollRankPct(doubleArrayOf(1.0, 5.0, nan), 3)[2].isNaN() && AiSelLib.rollRankPct(doubleArrayOf(nan, 5.0, 6.0), 3)[2].isNaN())
        assertEquals(-3.0, AiSelLib.rollKurt(DoubleArray(6) { 7.0 }, 5)[5])               // all the same: pandas' -3
        assertTrue(AiSelLib.rollKurt(doubleArrayOf(1.0, 1.0 + 1e-9, 1.0, 1.0 + 1e-9, 1.0), 5)[4].isNaN())   // a variance near zero: NaN
        assertEquals(0.0, AiSelLib.rollStd0(DoubleArray(6) { 7.0 }, 5)[5])
        // ewm from a first NaN starts at the first real value
        assertTrue(AiSelLib.ema(doubleArrayOf(nan, nan, 4.0, 6.0), 3).let { it[0].isNaN() && it[1].isNaN() && it[2] == 4.0 && it[3] == 5.0 })
    }
}
