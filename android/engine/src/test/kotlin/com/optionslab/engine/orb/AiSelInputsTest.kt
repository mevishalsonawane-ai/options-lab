package com.optionslab.engine.orb

import java.time.LocalDate
import java.util.Random
import java.util.zip.GZIPInputStream
import kotlin.math.abs
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * The AI selector's inputs on the phone ([AiSelInputs], research R250, 11 Dec 2026), held to the research's own reference
 * (`day_frame` in research/ai_trader/r250ref.py; fixtures written by android/tools/ai_sel_frame_fixture.py):
 *  - four real sessions (NIFTY's expiry day with R52 on the other four, SENSEX's expiry day, the day after Diwali's one-hour session and
 *    that one-hour session itself), each at several live minutes and as the whole day: the same proposals in the same order and every
 *    one of the 172 inputs - blank where the research is blank, else within 1e-9 (relative, of at least 1);
 *  - the value area R52 reads ([OovArm.valueArea]) against h37's `profile_levels`, to the last digit;
 *  - no look-ahead: the minutes after `upto`, scrambled or removed, never change the frame, and a frame at `upto` is the whole day's
 *    frame up to there, bit for bit;
 *  - then each piece on small hand-made series (the expected values are the research functions' own on the same series): pandas'
 *    rolling and exponential arithmetic, the bars, each proposer, the zones and pivots, the trend lines, the day's minute inputs, R52's
 *    side, and the frame's edges (a missing index, a short history, the day's first bars, an expiry day, an unknown column).
 */
class AiSelInputsTest {
    private val nan = Double.NaN

    // ---- the fixtures -------------------------------------------------------------------------------------------------------

    @Suppress("UNCHECKED_CAST")
    private class Fx(val day: String) {
        val f: Map<String, Any?> = MiniJson.parse(GZIPInputStream(AiSelInputsTest::class.java.getResourceAsStream("/aisel/frame_$day.json.gz")!!)
            .bufferedReader().readText()) as Map<String, Any?>
        val date: LocalDate = LocalDate.parse(day)
        val cols = f["cols"] as List<String>
        val unds = f["unds"] as List<String>
        fun arr(x: Any?): DoubleArray = (x as List<*>).map { (it as Double?) ?: Double.NaN }.toDoubleArray()
        val bars: Map<String, List<PassedArms.DayBars>> = unds.associateWith { u ->
            val b = (f["bars"] as Map<String, Any?>)[u] as Map<String, Any?>
            val days = b["days"] as List<String>
            days.indices.map { i ->
                PassedArms.DayBars(LocalDate.parse(days[i]), arr((b["o"] as List<*>)[i]), arr((b["h"] as List<*>)[i]), arr((b["l"] as List<*>)[i]), arr((b["c"] as List<*>)[i]))
            }
        }
        val vix = arr(f["vix"])
        fun doubles(k: String): Map<String, Double> = (f[k] as Map<String, Any?>).mapValues { (it.value as Double?) ?: Double.NaN }
        fun dayIn(upto: Int, bars: Map<String, List<PassedArms.DayBars>> = this.bars, vix: DoubleArray = this.vix, dte: Map<String, Double> = doubles("dte")) =
            AiSelInputs.DayIn(date, bars, vix, (f["vixPrev"] as Double?) ?: Double.NaN, doubles("part"), dte, doubles("events"), upto)
        val lib: Map<String, Map<String, DoubleArray>> = unds.associateWith { u ->
            (((f["lib"] as Map<String, Any?>)[u] as Map<String, Any?>)["f"] as Map<String, Any?>).mapValues { arr(it.value) }
        }
        /** The research library's values laid on the series' last rows (today's bars known by [upto]); the earlier rows blank. */
        fun library(upto: Int): (String, DoubleArray, DoubleArray, DoubleArray, DoubleArray) -> Map<String, DoubleArray> = { u, o, _, _, _ ->
            val today = bars.getValue(u).last()
            val nt = (0 until AiSelInputs.NB).count { b -> (5 * b..min(5 * b + 4, upto)).any { today.c[it].isFinite() } }
            lib.getValue(u).mapValues { (_, v) -> DoubleArray(o.size) { if (it >= o.size - nt) v[it - (o.size - nt)] else Double.NaN } }
        }
        val full = f["full"] as List<Map<String, Any?>>
        val upto = f["upto"] as Map<String, List<Map<String, Any?>>>
        fun x(row: Map<String, Any?>): DoubleArray = arr(row["x"] ?: full[(row["same"] as Double).toInt()]["x"])
        fun frame(upto: Int) = AiSelInputs.frame(dayIn(upto), cols, library(upto))
        fun col(name: String) = cols.indexOf(name).also { check(it >= 0) { name } }
    }

    private companion object {
        val DAYS = listOf("2026-11-03", "2026-07-23", "2026-11-09", "2026-11-08")
        private val cache = HashMap<String, Fx>()
        @Synchronized fun fx(day: String): Fx = cache.getOrPut(day) { Fx(day) }
    }

    private fun key(p: AiSelInputs.Proposal) = "${p.dm} ${p.und} ${p.strat} ${p.b} ${p.side}"
    private fun bits(p: AiSelInputs.Proposal) = p.x.map { it.toRawBits() }

    @Test fun everyProposalAndEveryInputIsTheResearchs() {
        var worst = 0.0; var worstAt = ""; var checked = 0; var blank = 0
        val strats = HashSet<String>()
        for (day in DAYS) {
            val fx = fx(day)
            assertEquals(172, fx.cols.size, "the model's phone columns")
            for ((upto, want) in fx.upto.map { it.key.toInt() to it.value } + (374 to fx.full)) {
                val got = fx.frame(upto)
                assertEquals(want.map { "${(it["dm"] as Double).toInt()} ${it["und"]} ${it["strat"]} ${(it["b"] as Double).toInt()} ${(it["side"] as Double).toInt()}" },
                    got.map { key(it) }, "$day upto $upto: the proposals, in the research's order")
                for ((k, w) in want.withIndex()) {
                    val x = fx.x(w); val g = got[k].x
                    strats += got[k].strat
                    assertEquals(got[k].dm, 5 * got[k].b + 4)
                    for (j in x.indices) {
                        val at = "$day upto $upto ${key(got[k])} ${fx.cols[j]}: research ${x[j]} kotlin ${g[j]}"
                        if (x[j].isNaN()) { assertTrue(g[j].isNaN(), at); blank++; continue }
                        val rel = abs(g[j] - x[j]) / max(1.0, abs(x[j]))
                        assertTrue(rel <= 1e-9, at)
                        if (rel > worst) { worst = rel; worstAt = at }
                        checked++
                    }
                }
            }
        }
        println("AiSelInputs parity: $checked inputs (and $blank blank), worst relative difference $worst at $worstAt")
        assertTrue(checked > 300_000 && blank > 10_000)
        assertEquals(AiSelInputs.STRATS16.toSet(), strats, "every one of the 16 proposers is in the fixtures")
    }

    @Test fun theValueAreaIsH37sToTheLastDigit() {
        var levels = 0; var none = 0
        for (day in DAYS) {
            val fx = fx(day)
            for (u in fx.unds) {
                val ses = fx.bars.getValue(u)
                val want = (fx.f["va"] as Map<*, *>)[u] as List<*>?
                val got = OovArm.valueArea(ses[ses.size - 2])
                if (want == null) { assertNull(got, "$day $u: no value area (a session under 200 minutes)"); none++; continue }
                assertNotNull(got)
                assertEquals(want, listOf(got.poc, got.vah, got.val_), "$day $u: POC, VAH, VAL")
                levels++
            }
        }
        assertEquals(15, levels)
        assertEquals(5, none, "the session after Diwali's one-hour session has no value area to read")
    }

    @Test fun laterMinutesNeverChangeTheFrame() {
        val rnd = Random(250)
        for (day in listOf("2026-11-03", "2026-11-08")) {
            val fx = fx(day)
            val whole = fx.frame(374).associateBy { key(it) }
            for (upto in fx.upto.keys.map { it.toInt() }) {
                val base = fx.frame(upto)
                // a frame at `upto` is the whole day's frame up to there, bit for bit: every bar read bars up to itself only
                assertEquals(whole.values.filter { it.dm <= upto }.map { key(it) }, base.map { key(it) }, "$day upto $upto")
                for (p in base) assertEquals(bits(whole.getValue(key(p))), bits(p), "$day upto $upto ${key(p)}")
                // the minutes after `upto` scrambled, then removed
                for (scramble in listOf(true, false)) {
                    fun cut(a: DoubleArray) = DoubleArray(a.size) { if (it <= upto) a[it] else if (scramble) 20000 + 9000 * rnd.nextDouble() else Double.NaN }
                    val bars = fx.bars.mapValues { (_, s) -> s.dropLast(1) + s.last().let { t -> PassedArms.DayBars(t.date, cut(t.o), cut(t.h), cut(t.l), cut(t.c)) } }
                    val got = AiSelInputs.frame(fx.dayIn(upto, bars = bars, vix = cut(fx.vix)), fx.cols, fx.library(upto))
                    assertEquals(base.map { key(it) }, got.map { key(it) }, "$day upto $upto scrambled $scramble")
                    for ((k, p) in got.withIndex()) assertEquals(bits(base[k]), bits(p), "$day upto $upto scrambled $scramble ${key(p)}")
                }
            }
        }
    }

    @Test fun theDaysFirstBarsGetOnlyTheDaysConstants() {
        val fx = fx("2026-11-03")
        assertTrue(fx.frame(3).isEmpty(), "09:18: the first bar has not closed")
        val early = fx.frame(14)
        assertTrue(early.isNotEmpty() && early.all { it.dm < 15 })
        assertTrue(early.all { it.b <= 2 } && early.any { it.b > 0 })
        val r52 = fx.frame(4).filter { it.strat == "R52" }
        assertEquals(listOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX"), r52.map { it.und }, "R52 at 09:19 on the four that are not on their expiry day")
        for (p in early + r52) {
            for (c in fx.cols) {
                val v = p.x[fx.col(c)]
                when {
                    c == "s_fut_net_fii" -> assertTrue(v.isNaN(), "the signed participant input stays blank before 09:30")
                    c in AiSelInputs.DAILY && c != "dte" -> assertTrue(v.isFinite(), "$c is a constant of the day")
                    c in AiSelInputs.DAY_COLS && c != "dte" -> assertTrue(v.isNaN(), "$c is a minute input: blank before 09:30")
                    c.startsWith("s_") && c.removePrefix("s_") in AiSelInputs.DAY_COLS -> assertTrue(v.isNaN(), c)
                }
            }
            assertEquals(1.0, p.x[fx.col("weekday")], "a Tuesday")
            assertEquals(AiSelInputs.STRATS16.indexOf(p.strat).toDouble(), p.x[fx.col("strat_id")])
            assertEquals(AiSelInputs.UNDS.indexOf(p.und).toDouble(), p.x[fx.col("und_id")])
            assertEquals(p.side.toDouble(), p.x[fx.col("side_f")])
        }
        val bank = r52.first { it.und == "BANKNIFTY" }
        assertEquals(15.0, bank.x[fx.col("strat_id")])
        assertTrue(bank.x[fx.col("dte")].isNaN() && bank.x[fx.col("is_expiry")] == 0.0, "BANKNIFTY's days to expiry are unknown: not an expiry day")
        assertEquals(7.0, r52.first { it.und == "SENSEX" }.x[fx.col("dte")])
        // after 09:30 the minute inputs are read at the bar's FIRST minute
        for (p in fx.frame(64).filter { it.dm >= 15 }) assertEquals(5.0 * p.b, p.x[fx.col("minute")], "dm ${p.dm}")
        assertTrue(fx.frame(64).any { it.dm >= 15 })
    }

    @Test fun r52IsDroppedOnlyOnItsIndexsExpiryDay() {
        val fx = fx("2026-11-03")
        assertEquals(0.0, fx.doubles("dte").getValue("NIFTY"))
        assertTrue(fx.frame(4).none { it.strat == "R52" && it.und == "NIFTY" })
        for (dte in listOf(nan, 1.0)) {
            val got = AiSelInputs.frame(fx.dayIn(4, dte = fx.doubles("dte") + ("NIFTY" to dte)), fx.cols, fx.library(4)).filter { it.strat == "R52" }
            assertEquals(listOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTY", "SENSEX"), got.map { it.und }, "days to expiry $dte")
            assertTrue(got.all { it.side == 1 && it.b == 0 && it.dm == 4 })
        }
        assertTrue(AiSelInputs.frame(fx.dayIn(4, dte = emptyMap()), fx.cols, fx.library(4)).any { it.strat == "R52" && it.und == "NIFTY" }, "no days-to-expiry at all: unknown")
        assertTrue(AiSelInputs.frame(fx.dayIn(4, dte = fx.doubles("dte") + ("NIFTY" to -0.0)), fx.cols, fx.library(4)).none { it.strat == "R52" && it.und == "NIFTY" })
    }

    @Test fun aMissingIndexLeavesTheOthersAndBreadthNeedsFour() {
        val fx = fx("2026-07-23")
        val all = fx.frame(374)
        val four = AiSelInputs.frame(fx.dayIn(374, bars = fx.bars - "SENSEX"), fx.cols, fx.library(374))
        assertTrue(four.none { it.und == "SENSEX" })
        fun own(ps: List<AiSelInputs.Proposal>) = ps.filter { it.strat != "BREADTH" && it.und != "SENSEX" }.map { key(it) }
        assertEquals(own(all), own(four), "each index's own proposers do not read the other indices")
        val breadthAll = all.filter { it.strat == "BREADTH" }.map { key(it) }.toSet()
        val breadthFour = four.filter { it.strat == "BREADTH" }.map { key(it) }.toSet()
        assertTrue(breadthFour.isNotEmpty() && breadthAll.containsAll(breadthFour) && breadthFour.size < breadthAll.size, "now all four must break together")
        assertTrue(all.none { it.strat == "BREADTH" && it.und == "BANKNIFTY" } && all.any { it.strat == "DON20" && it.und == "BANKNIFTY" })
        // the breadth inputs count the indices that are there
        val b = four.first { it.dm >= 60 && it.und == "NIFTY" && it.strat != "BREADTH" }; val a = all.first { key(it) == key(b) }
        assertEquals(a.x[fx.col("r5")], b.x[fx.col("r5")])
        assertTrue(listOf(0.0, 0.25, 0.5, 0.75, 1.0).contains(b.x[fx.col("br_up15")]) && listOf(0.0, 0.2, 0.4, 0.6, 0.8, 1.0).contains(a.x[fx.col("br_up15")]))
        val three = AiSelInputs.frame(fx.dayIn(374, bars = fx.bars - "SENSEX" - "NIFTY"), fx.cols, fx.library(374))
        assertTrue(three.isNotEmpty() && three.none { it.strat == "BREADTH" }, "three indices can never be four")
    }

    @Test fun underFifteenEarlierSessionsAnIndexHasNoMinuteInputs() {
        val fx = fx("2026-07-23")
        val short = fx.bars + ("FINNIFTY" to fx.bars.getValue("FINNIFTY").takeLast(15))      // 14 earlier sessions and today
        val got = AiSelInputs.frame(fx.dayIn(374, bars = short), fx.cols, fx.library(374))
        val fin = got.filter { it.und == "FINNIFTY" }
        assertTrue(fin.size > 10, "its proposals still come")
        for (p in fin) for (c in fx.cols) if (c in AiSelInputs.DAY_COLS || (c.startsWith("s_") && c.removePrefix("s_") in AiSelInputs.DAY_COLS))
            assertTrue(p.x[fx.col(c)].isNaN(), "FINNIFTY $c")
        assertTrue(fin.all { it.x[fx.col("confluence")].isFinite() && it.x[fx.col("strat_id")].isFinite() })
        assertTrue(got.filter { it.und == "NIFTY" && it.dm >= 15 }.all { it.x[fx.col("r5")].isFinite() }, "the others keep theirs")
        val fifteen = fx.bars + ("FINNIFTY" to fx.bars.getValue("FINNIFTY").takeLast(16))
        assertTrue(AiSelInputs.frame(fx.dayIn(374, bars = fifteen), fx.cols, fx.library(374)).filter { it.und == "FINNIFTY" && it.dm >= 15 }.all { it.x[fx.col("r5")].isFinite() })
    }

    @Test fun moreThanTwentyEarlierSessionsAreCutToTwenty() {
        val fx = fx("2026-11-09")
        val more = fx.bars.mapValues { (_, s) -> listOf(PassedArms.DayBars(s[0].date.minusDays(1), s[3].o, s[3].h, s[3].l, s[3].c)) + s }
        val base = fx.frame(374)
        val got = AiSelInputs.frame(fx.dayIn(374, bars = more), fx.cols, fx.library(374))
        assertEquals(base.map { key(it) }, got.map { key(it) })
        for ((k, p) in got.withIndex()) assertEquals(bits(base[k]), bits(p))
        // 19 earlier sessions are another warm-up (the caller must hand all 20); on this day the research's reference at k = 19 gives the
        // same proposals and the same inputs to 1e-9 - the library's are the caller's - and so does this
        val fewer = AiSelInputs.frame(fx.dayIn(374, bars = fx.bars.mapValues { it.value.drop(1) }), fx.cols, fx.library(374))
        assertEquals(base.map { key(it) }, fewer.map { key(it) })
        for ((k, p) in fewer.withIndex()) for (j in p.x.indices)
            assertTrue((p.x[j].isNaN() && base[k].x[j].isNaN()) || abs(p.x[j] - base[k].x[j]) <= 1e-9 * max(1.0, abs(base[k].x[j])), "${key(p)} ${fx.cols[j]}")
    }

    @Test fun anIndexWithNoBarYetIsNotAskedForItsLibrary() {
        val fx = fx("2026-11-08")
        assertTrue(AiSelInputs.frame(fx.dayIn(304), fx.cols) { _, _, _, _, _ -> error("no bar today: the library must not be asked") }.isEmpty())
        val asked = ArrayList<String>()
        AiSelInputs.frame(fx.dayIn(309), fx.cols) { u, o, h, l, c -> asked += u; assertTrue(o.size == h.size && l.size == c.size && o.size > 1000); fx.library(309)(u, o, h, l, c) }
        assertEquals(AiSelInputs.UNDS, asked, "once each, in the research's order")
    }

    @Test fun aColumnThePhoneCannotComputeIsAnError() {
        val fx = fx("2026-11-08")
        for (c in listOf("skew", "s_skew", "atm_iv", "vix_pct1y", "av_ratio", "gex_net", "s_gex_net", "s_os_kurt20", "s_minute", "nonsense", "s_", "s_confluence"))
            assertFailsWith<IllegalArgumentException>(c) { AiSelInputs.frame(fx.dayIn(374), listOf("r5", c), fx.library(374)) }
        // a library name the library does not give is an error when a proposal reads it
        assertFailsWith<IllegalArgumentException> { AiSelInputs.frame(fx.dayIn(374), listOf("ma_nope"), fx.library(374)) }
        assertFailsWith<IllegalArgumentException> { AiSelInputs.frame(fx.dayIn(374), listOf("s_os_nope"), fx.library(374)) }
        assertTrue(AiSelInputs.frame(fx.dayIn(304), listOf("ma_nope"), fx.library(304)).isEmpty())
        // the library must give a value for every bar of the series, not for today's bars only
        assertFailsWith<IllegalArgumentException> { AiSelInputs.frame(fx.dayIn(374), fx.cols) { u, _, _, _, _ -> fx.lib.getValue(u) } }
        for (upto in listOf(-1, 375)) assertFailsWith<IllegalArgumentException> { AiSelInputs.frame(fx.dayIn(upto), fx.cols, fx.library(374)) }
        assertFailsWith<IllegalArgumentException> { AiSelInputs.frame(fx.dayIn(374, vix = DoubleArray(374)), fx.cols, fx.library(374)) }
        assertFailsWith<IllegalArgumentException> { AiSelInputs.frame(fx.dayIn(374, bars = fx.bars + ("NIFTY" to emptyList())), fx.cols, fx.library(374)) }
        assertFailsWith<IllegalArgumentException> { AiSelInputs.frame(fx.dayIn(374, bars = fx.bars.mapValues { it.value.dropLast(1) }), fx.cols, fx.library(374)) }
        // every one of the 172 is known, and the constants are the research's
        assertEquals(172, AiSelInputs.frame(fx.dayIn(374), fx.cols, fx.library(374)).first().x.size)
        assertEquals(listOf("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX"), AiSelInputs.UNDS)
        assertEquals(16, AiSelInputs.STRATS16.size)
        assertEquals("DON20", AiSelInputs.STRATS16.first()); assertEquals("R52", AiSelInputs.STRATS16.last())
        assertEquals(20, AiSelInputs.K); assertEquals(75, AiSelInputs.NB); assertEquals(5, AiSelInputs.FIRST_E); assertEquals(330, AiSelInputs.LAST_E)
        assertEquals(15, AiSelInputs.MIN_SESSIONS); assertEquals(15, AiSelInputs.DAILY.size); assertEquals(41, AiSelInputs.DAY_COLS.size)
        assertTrue(AiSelInputs.DAY_COLS.containsAll(AiSelInputs.DAILY) && AiSelInputs.DAILY.containsAll(AiSelInputs.PART + AiSelInputs.EVENTS))
        assertEquals(6, AiSelInputs.PART.size); assertEquals(3, AiSelInputs.EVENTS.size)
        assertTrue(AiSelInputs.FIRST_E <= 5, "every bar's entry minute (5b + 5) is at least FIRST_E: the frame checks only LAST_E")
    }

    // ---- pandas and numpy, step for step ---------------------------------------------------------------------------------------

    private fun same(want: DoubleArray, got: DoubleArray, what: String) {
        assertEquals(want.size, got.size, what)
        for (i in want.indices) assertTrue((want[i].isNaN() && got[i].isNaN()) || want[i] == got[i], "$what [$i]: pandas ${want[i]} kotlin ${got[i]}")
    }

    @Test fun rollingWindowsArePandasToTheLastDigit() {
        val inf = Double.POSITIVE_INFINITY
        val a = doubleArrayOf(100000000.0, 1.0, 2.0, 3.0, nan, 5.0, 5.0, 5.0, inf, 2.0, -0.0, -1.0, -2.0, -2.0, -2.0, 7.0, 7.5, 9.0, 4.0)
        same(doubleArrayOf(nan, nan, 33333334.333333332, 2.0, nan, nan, nan, 5.0, nan, nan, nan, 0.3333333333333333, -1.0, -1.6666666666666667, -2.0, 1.0,
            4.166666666666667, 7.833333333333333, 6.833333333333333), AiSelInputs.rollMean(a, 3), "rolling(3).mean()")
        same(doubleArrayOf(nan, nan, 47140451.37199639, 0.816496580927726, nan, nan, nan, 0.0, nan, nan, nan, 1.247219128924647, 0.8164965809277263,
            0.47140452079103223, 0.0, 4.242640687119285, 4.365266951236265, 0.8498365855987962, 2.0949675149960885), AiSelInputs.rollStd(a, 3), "rolling(3).std(ddof=0)")
        same(doubleArrayOf(nan, nan, 100000000.0, 3.0, nan, nan, nan, 5.0, nan, nan, nan, 2.0, -0.0, -1.0, -2.0, 7.0, 7.5, 9.0, 9.0), AiSelInputs.rollMax(a, 3), "rolling(3).max()")
        same(doubleArrayOf(nan, nan, 1.0, 1.0, nan, nan, nan, 5.0, nan, nan, nan, -1.0, -2.0, -2.0, -2.0, -2.0, -2.0, 7.0, 4.0), AiSelInputs.rollMin(a, 3), "rolling(3).min()")
        val b = doubleArrayOf(nan, nan, 1.0, 2.0, nan, 4.0, 4.0, 6.0)
        same(doubleArrayOf(nan, nan, nan, 1.5, nan, nan, 4.0, 5.0), AiSelInputs.rollMean(b, 2), "leading gaps")
        same(doubleArrayOf(nan, nan, nan, 0.5, nan, nan, 0.0, 1.0), AiSelInputs.rollStd(b, 2), "leading gaps")
        same(doubleArrayOf(0.0, nan, 0.0), AiSelInputs.rollStd(doubleArrayOf(3.0, nan, 4.0), 1), "a window of one")
        // pandas' own floating-point guards: a sum of positives that comes out negative is 0, and the mirror
        val c = doubleArrayOf(0.623, 68865.669, 7098.127, 1412245224743035.0, 9897093.355, 3969233513661108.0, 0.22, 0.002)
        same(doubleArrayOf(nan, 34433.146, 37981.898, 706122612375066.6, 706122617320064.1, 1984616761779100.5, 1984616756830553.8, 0.0), AiSelInputs.rollMean(c, 2), "all positive")
        same(doubleArrayOf(nan, -34433.146, -37981.898, -706122612375066.6, -706122617320064.1, -1984616761779100.5, -1984616756830553.8, 0.0),
            AiSelInputs.rollMean(DoubleArray(c.size) { -c[it] }, 2), "all negative")
        // a huge value leaving the window: pandas rebuilds the window's variance (else the small values' spread is lost)
        val d = doubleArrayOf(3.0, 1000000000.0, 0.001, 0.002, 0.004, 0.001, 5.0, 5.0, 5.0, 1.0)
        same(doubleArrayOf(nan, nan, 471404520.0836892, 471404520.79032457, 0.0012472191289246471, 0.0012472191289246471, 2.355844411010389, 2.3565511994343677, 0.0,
            1.8856180831641267), AiSelInputs.rollStd(d, 3), "rebuilt after a huge value")
        assertEquals(0, AiSelInputs.rollMean(DoubleArray(0), 3).size + AiSelInputs.rollStd(DoubleArray(0), 3).size + AiSelInputs.rollMax(DoubleArray(0), 3).size)
        same(doubleArrayOf(nan, nan, 1.0, 2.0), AiSelInputs.lag(doubleArrayOf(1.0, 2.0, 3.0, 4.0), 2), "shift(2)")
    }

    @Test fun exponentialMeansArePandasToTheLastDigit() {
        val inf = Double.POSITIVE_INFINITY
        val a = doubleArrayOf(100000000.0, 1.0, 2.0, 3.0, nan, 5.0, 5.0, 5.0, inf, 2.0, -0.0, -1.0, -2.0, -2.0, -2.0, 7.0, 7.5, 9.0, 4.0)
        same(doubleArrayOf(100000000.0, 50000000.5, 25000001.25, 12500002.125, 12500002.125, 3125004.28125, 1562504.640625, 781254.8203125, 781254.8203125,
            195315.205078125, 97657.6025390625, 48828.30126953125, 24413.150634765625, 12205.575317382812, 6101.787658691406, 3054.393829345703, 1530.9469146728516,
            769.9734573364258, 386.9867286682129), AiSelInputs.ema(a, 3), "ewm(span=3, adjust=False).mean()")
        same(doubleArrayOf(100000000.0, 66666667.00000001, 44444445.33333334, 29629631.22222223, 29629631.22222223, 16931219.984126993, 11287481.656084662,
            7524989.437389776, 7524989.437389776, 4299994.821365587, 2866663.2142437254, 1911108.476162484, 1274071.6507749893, 849380.4338499929, 566252.9558999954,
            377504.3039333303, 251672.03595555355, 167784.3573037024, 111857.5715358016), AiSelInputs.rma(a, 3), "ewm(alpha=1/3, adjust=False).mean()")
        same(doubleArrayOf(nan, nan, 1.0, 1.3333333333333335, 1.3333333333333335, 2.476190476190476, 2.984126984126984, 3.9894179894179898),
            AiSelInputs.ema(doubleArrayOf(nan, nan, 1.0, 2.0, nan, 4.0, 4.0, 6.0), 5), "a gap ages the old weight")
        same(doubleArrayOf(7.0, 7.0, 7.0), AiSelInputs.ema(doubleArrayOf(7.0, 7.0, 7.0), 9), "a constant stays itself")
        assertEquals(0, AiSelInputs.ema(DoubleArray(0), 9).size)
    }

    @Test fun sumsAreNumpysOrder() {
        assertEquals(202.59571428571428, AiSelInputs.npSum(doubleArrayOf(31.40142857142857, 23.937142857142856, 39.30857142857143, 48.862857142857145, 59.08571428571429)))
        assertEquals(624.0928571428573, AiSelInputs.npSum(doubleArrayOf(52.792857142857144, 28.864285714285717, 20.37857142857143, 1.0714285714285714, 37.81142857142857,
            60.68, 43.33, 50.16857142857143, 57.47428571428571, 30.255714285714284, 80.74714285714286, 30.330000000000002, 48.19428571428572, 81.99428571428572)))
        assertEquals(811.7299999999999, AiSelInputs.npSum(doubleArrayOf(37.71857142857142, 60.05285714285714, 62.81285714285714, 47.38857142857143, 48.77285714285715,
            35.864285714285714, 29.798571428571428, 29.994285714285716, 28.594285714285714, 56.13142857142857, 42.05285714285714, 44.69, 33.714285714285715,
            27.31714285714286, 25.685714285714287, 30.834285714285716, 51.417142857142856, 43.12, 36.33142857142857, 39.43857142857143)))
        assertEquals(0.0, AiSelInputs.npSum(DoubleArray(0)))
        assertFailsWith<IllegalArgumentException> { AiSelInputs.npSum(DoubleArray(129)) }
        assertEquals(listOf(0.0, Double.MAX_VALUE, -Double.MAX_VALUE, -1.5), listOf(nan, Double.POSITIVE_INFINITY, Double.NEGATIVE_INFINITY, -1.5).map { AiSelInputs.nanToNum(it) })
    }

    // ---- the bars ---------------------------------------------------------------------------------------------------------------

    private val day0: LocalDate = LocalDate.of(2026, 12, 1)
    private fun blank() = DoubleArray(PassedArms.Session.N) { nan }

    /** A session from 5-minute bars (o, h, l, c): each bar printed at its first minute only; a null bar has no minute. */
    private fun session(date: LocalDate, bars: List<DoubleArray?>): PassedArms.DayBars {
        val o = blank(); val h = blank(); val l = blank(); val c = blank()
        for ((b, r) in bars.withIndex()) if (r != null) { o[5 * b] = r[0]; h[5 * b] = r[1]; l[5 * b] = r[2]; c[5 * b] = r[3] }
        return PassedArms.DayBars(date, o, h, l, c)
    }

    @Test fun fiveMinuteBarsAreTheResearchs() {
        val o = blank(); val h = blank(); val l = blank(); val c = blank()
        // bar 0: whole; bar 1: no minute; bar 2: only its 3rd and 5th minutes; bar 3: a close with no open, high or low; bar 74: its last minute
        for (m in 0..4) { o[m] = 100.0 + m; h[m] = 101.0 + m; l[m] = 99.0 - m; c[m] = 100.5 + m }
        o[12] = 110.0; h[12] = 111.0; l[12] = 109.0; c[12] = 110.5
        o[14] = 112.0; h[14] = 113.0; l[14] = 108.0; c[14] = 112.5
        c[16] = 120.0; o[17] = Double.POSITIVE_INFINITY; h[17] = Double.POSITIVE_INFINITY; l[18] = Double.NEGATIVE_INFINITY; c[19] = Double.POSITIVE_INFINITY
        c[22] = Double.NEGATIVE_INFINITY                                   // bar 4: only an infinite close: no bar
        o[374] = 130.0; h[374] = 131.0; l[374] = 129.0; c[374] = 130.5
        val x = AiSelInputs.bars5(listOf(PassedArms.DayBars(day0, blank(), blank(), blank(), blank()), PassedArms.DayBars(day0.plusDays(1), o, h, l, c)))
        assertEquals(4, x.n)
        assertEquals(listOf(1, 1, 1, 1), x.day.toList(), "the session with no bar is no row")
        assertEquals(listOf(0, 2, 3, 74), x.b.toList())
        assertEquals(listOf(100.0, 110.0, 120.0, 130.0), x.o.toList(), "the first minute's open; the close when no minute has one")
        assertEquals(listOf(105.0, 113.0, Double.NEGATIVE_INFINITY, 131.0), x.h.toList(), "a bar with a close and no high keeps the research's -inf")
        assertEquals(listOf(95.0, 108.0, Double.POSITIVE_INFINITY, 129.0), x.l.toList())
        assertEquals(listOf(104.5, 112.5, 120.0, 130.5), x.c.toList(), "the last minute's close")
        assertEquals(0, AiSelInputs.bars5(emptyList()).n)
    }

    // ---- the proposers on hand-made series (expected: r235meta.proposers on the same bars) -----------------------------------------

    private fun bars(rows: List<DoubleArray>, day: List<Int>? = null, b: List<Int>? = null) = AiSelInputs.Bars5(
        (day ?: rows.indices.map { it / 75 }).toIntArray(), (b ?: rows.indices.map { it % 75 }).toIntArray(),
        rows.map { it[0] }.toDoubleArray(), rows.map { it[1] }.toDoubleArray(), rows.map { it[2] }.toDoubleArray(), rows.map { it[3] }.toDoubleArray())
    private fun r(o: Double, h: Double, l: Double, c: Double) = doubleArrayOf(o, h, l, c)
    private val flat = r(100.0, 101.0, 99.0, 100.0)
    private fun fired(a: IntArray): Map<Int, Int> = a.withIndex().filter { it.value != 0 }.associate { it.index to it.value }
    private fun fired(s: Map<String, IntArray>): Map<String, Map<Int, Int>> = s.mapValues { fired(it.value) }.filterValues { it.isNotEmpty() }

    @Test fun channelBreakBigBarBollingerAndEngulfing() {
        val rows = List(20) { flat } + listOf(r(100.0, 106.0, 100.0, 105.5), r(105.5, 106.0, 105.0, 105.5), r(105.5, 105.5, 97.0, 97.5),
            // three lower closes, the last bar red, then a green bar engulfing it; then the mirror
            r(104.0, 104.5, 103.5, 104.0), r(104.0, 104.2, 102.8, 103.0), r(103.0, 103.2, 101.8, 102.0), r(102.0, 102.2, 100.8, 101.0), r(100.5, 103.0, 100.4, 102.5),
            r(102.5, 104.0, 102.4, 103.5), r(103.5, 105.0, 103.4, 104.5), r(104.5, 106.0, 104.4, 105.5), r(106.0, 106.1, 103.9, 104.0))
        val s = AiSelInputs.proposers(bars(rows))
        assertEquals(listOf("DON20", "ORB15", "PDHL", "EMA", "ST", "RSI", "BB", "SWEEP", "PIVOT", "BIGBAR", "ENGULF"), s.keys.toList(), "the 11 made per index (BREADTH needs all five)")
        assertEquals(mapOf("DON20" to mapOf(20 to 1, 22 to -1), "ORB15" to mapOf(20 to 1, 22 to -1), "EMA" to mapOf(20 to 1), "ST" to mapOf(22 to -1),
            "RSI" to mapOf(20 to 1, 22 to -1), "BB" to mapOf(20 to 1), "BIGBAR" to mapOf(20 to 1, 22 to -1), "ENGULF" to mapOf(27 to 1, 31 to -1)), fired(s))
        // bar 19 has only 19 bars before it: no channel yet; a flat bar is never a big bar
        assertEquals(0, AiSelInputs.proposers(bars(List(19) { flat } + listOf(r(100.0, 106.0, 100.0, 105.5)))).getValue("DON20")[19])
        assertTrue(AiSelInputs.proposers(bars(List(30) { r(100.0, 100.0, 100.0, 100.0) })).values.all { a -> a.all { it == 0 } })
        assertTrue(AiSelInputs.proposers(bars(emptyList())).values.all { it.isEmpty() })
    }

    @Test fun emaCrossSupertrendFlipAndRsi() {
        val rows = ArrayList(List(30) { r(100.0, 100.5, 99.5, 100.0) })
        var p = 100.0
        repeat(12) { rows += r(p, p + 0.5, p - 2.5, p - 2); p -= 2 }
        repeat(12) { rows += r(p, p + 3.5, p - 0.5, p + 3); p += 3 }
        repeat(10) { rows += r(p, p + 0.5, p - 3.5, p - 3); p -= 3 }
        assertEquals(mapOf("DON20" to ((30..41).associateWith { -1 } + (50..53).associateWith { 1 }), "ORB15" to mapOf(30 to -1, 50 to 1),
            "EMA" to mapOf(30 to -1, 49 to 1, 61 to -1), "ST" to mapOf(31 to -1, 44 to 1, 58 to -1), "RSI" to mapOf(44 to 1, 55 to -1), "BB" to mapOf(30 to -1, 51 to 1),
            "BIGBAR" to (30..34).associateWith { -1 }, "ENGULF" to mapOf(42 to 1, 54 to -1)), fired(AiSelInputs.proposers(bars(rows))))
        val st = AiSelInputs.supertrendDir(rows.map { it[1] }.toDoubleArray(), rows.map { it[2] }.toDoubleArray(), rows.map { it[3] }.toDoubleArray())
        assertEquals(List(31) { 1 } + List(13) { -1 } + List(14) { 1 } + List(6) { -1 }, st.toList(), "up until the fall's second bar, down until the rise's third, ...")
    }

    @Test fun openingRangeYesterdaysLevelsSweepAndPivot() {
        // three short sessions: 4 bars, 10 bars, 5 bars (the last one without its bar 2)
        val rows = listOf(r(100.0, 110.0, 90.0, 106.0), r(106.0, 107.0, 105.0, 106.0), r(106.0, 107.0, 105.0, 106.0), r(106.0, 107.0, 105.0, 106.0),
            r(106.0, 108.0, 104.0, 106.0), r(106.0, 109.0, 105.0, 107.0), r(107.0, 108.0, 103.0, 104.0), r(104.0, 109.5, 104.0, 109.2), r(109.2, 111.0, 109.0, 110.5),
            r(110.5, 115.0, 110.0, 114.5), r(114.5, 114.6, 102.0, 102.5), r(102.5, 103.0, 89.0, 91.0), r(91.0, 94.0, 88.0, 93.0), r(93.0, 112.0, 93.0, 109.0),
            r(109.0, 109.5, 108.5, 109.0), r(109.0, 109.5, 108.5, 109.0), r(109.0, 109.5, 108.5, 109.0), r(109.0, 109.5, 108.5, 109.0), r(109.0, 109.2, 80.0, 85.0))
        val x = bars(rows, day = List(4) { 0 } + List(10) { 1 } + List(5) { 2 }, b = listOf(0, 1, 2, 3) + (0..9).toList() + listOf(0, 1, 3, 4, 5))
        val s = fired(AiSelInputs.proposers(x))
        // session 1: range 103 .. 109 from its bars 0 .. 2; yesterday 110 / 90 / 106, so R1 = 114 and S1 = 94
        assertEquals(mapOf(7 to 1, 10 to -1, 18 to -1), s["ORB15"], "the first close over the range's high, the first under its low, once a session each")
        assertEquals(mapOf(8 to 1, 18 to -1), s["PDHL"], "the first close over yesterday's high (110.5), then under the next yesterday's low (85 < 88)")
        assertEquals(mapOf(10 to -1, 11 to 1, 12 to 1, 13 to -1), s["SWEEP"], "through yesterday's high / low and closed back inside")
        assertEquals(mapOf(9 to 1, 11 to -1, 18 to -1), s["PIVOT"], "114.5 > R1 114; 91 < S1 94")
        assertEquals(null, s["DON20"], "never 20 bars before")
        assertEquals(mapOf(5 to 1, 6 to -1, 7 to 1, 11 to -1, 16 to 1, 18 to -1), s["EMA"])
        assertEquals(mapOf(5 to 1, 6 to -1, 7 to 1, 10 to -1, 12 to 1), s["RSI"])
        assertEquals(mapOf(18 to -1), s["ST"]); assertEquals(mapOf(10 to -1), s["ENGULF"])
    }

    // ---- zones, pivots, trend lines (expected: r236ind.indicators / r245gex.tl_feats on the same bars) -----------------------------

    /** Six 5-minute bars walking from o to c: one 30-minute candle. */
    private fun candle30(o: Double, c: Double) = (0 until 6).map { k ->
        val a = o + (c - o) * k / 6; val b = o + (c - o) * (k + 1) / 6
        r(a, max(a, b) + 0.25, min(a, b) - 0.25, b)
    }
    private fun near(want: Double, got: Double, what: String) = assertTrue(abs(want - got) <= 1e-12, "$what: research $want kotlin $got")
    private fun known(a: DoubleArray) = a.indices.filter { !a[it].isNaN() }

    @Test fun supplyAndDemandZones() {
        val rows = List(75) { flat } +
            candle30(100.0, 101.0) + candle30(101.0, 98.0) +       // green, then a red one 3x its body: supply from 100 up to the pair's high
            listOf(r(98.0, 98.5, 97.5, 98.0), r(98.0, 100.2, 97.8, 99.0), r(99.0, 99.6, 98.4, 99.5), r(99.5, 100.5, 99.4, 100.3), r(100.3, 100.6, 99.8, 100.1), r(100.1, 100.2, 96.0, 96.5)) +
            candle30(96.5, 96.0) + candle30(96.0, 99.0) +          // red, then a green one 6x its body: demand from 96.5 down to the pair's low
            listOf(r(99.0, 99.5, 98.5, 99.0), r(99.0, 99.2, 96.3, 97.0), r(97.0, 97.4, 96.4, 96.45), r(96.45, 97.0, 96.2, 96.9), r(96.9, 103.0, 96.8, 102.5), r(102.5, 102.6, 94.0, 94.5))
        assertEquals(111, rows.size)
        val ind = AiSelInputs.indicators(bars(rows))
        assertEquals(AiSelInputs.IND_COLS, ind.f.keys.toList())
        assertEquals(mapOf("SDZ" to mapOf(88 to -1, 106 to 1), "PIVBRK" to mapOf(109 to 1, 110 to -1)), fired(ind.s))
        assertEquals(emptyMap(), fired(ind.s.getValue("PIVREJ")))
        // SDZ -1 at 88: the bar pokes into the supply zone (high 100.2 >= 100) and closes under it, the bar before under it too
        val supDist = ind.f.getValue("sd_sup_dist"); val demDist = ind.f.getValue("sd_dem_dist")
        assertEquals((87..108).toList(), known(supDist), "the supply zone is known from the bar after its candle, until a bar trades over its top")
        assertEquals(listOf(81, 82, 83, 84, 105, 106, 107, 108, 109), known(demDist))
        assertEquals(0.0, demDist[82], "the close on the zone's top")
        near(1.1029411764705883, supDist[87], "sd_sup_dist"); near(0.5555555555555556, supDist[88], "sd_sup_dist"); near(-0.16716196136701178, supDist[90], "inside: negative")
        near(1.9521410579345053, supDist[108], "sd_sup_dist")
        near(0.2640845070422535, demDist[81], "sd_dem_dist"); near(1.5599001663893513, demDist[105], "sd_dem_dist"); near(-0.031223980016651016, demDist[107], "sd_dem_dist")
        near(3.8167938931297716, demDist[109], "sd_dem_dist")
        assertEquals(listOf(82, 83, 84, 107), ind.f.getValue("sd_in_dem").indices.filter { ind.f.getValue("sd_in_dem")[it] == 1.0 })
        assertEquals(listOf(90, 91), ind.f.getValue("sd_in_sup").indices.filter { ind.f.getValue("sd_in_sup")[it] == 1.0 })
        assertTrue(ind.f.getValue("sd_in_dem").all { it == 0.0 || it == 1.0 }, "inside-a-zone is 0, never blank")
        val resDist = ind.f.getValue("pv_res_dist"); val sptDist = ind.f.getValue("pv_sup_dist")
        assertEquals((90..108).toList(), known(resDist)); assertEquals(listOf(81, 82, 83, 108, 109), known(sptDist))
        near(0.5293462109955439, resDist[90], "pv_res_dist"); near(2.7392947103274525, resDist[108], "pv_res_dist")
        near(0.7922535211267606, sptDist[81], "pv_sup_dist"); near(4.293893129770993, sptDist[109], "pv_sup_dist")
        // no mean range before 75 bars: the distances are blank, and nothing is inside a zone
        val young = AiSelInputs.indicators(bars(rows.drop(60)))
        assertTrue(young.f.getValue("sd_sup_dist").take(75).all { it.isNaN() } && young.f.getValue("pv_res_dist").take(75).all { it.isNaN() })
        assertEquals(0, AiSelInputs.indicators(bars(emptyList())).s.getValue("SDZ").size)
    }

    /** Three 5-minute bars with the middle one making the extremes: one 15-minute candle. */
    private fun candle15(hi: Double, lo: Double, c: Double) = listOf(r(c, hi - 0.5, lo + 0.5, c), r(c, hi, lo, c), r(c, hi - 0.5, lo + 0.5, c))

    @Test fun reversalPivots() {
        val rows = List(75) { flat } + listOf(101.0 to 99.0, 102.0 to 99.5, 103.0 to 100.0, 105.0 to 98.0, 104.0 to 99.0, 103.0 to 99.5).flatMap { candle15(it.first, it.second, 101.0) } +
            listOf(r(101.0, 104.9, 100.0, 101.0), r(101.0, 105.5, 100.5, 104.5), r(104.5, 106.0, 104.0, 105.6), r(105.6, 105.7, 98.2, 98.5), r(98.5, 99.0, 97.5, 98.6), r(98.6, 98.7, 97.0, 97.4))
        assertEquals(99, rows.size)
        val ind = AiSelInputs.indicators(bars(rows))
        // the 4th candle's high 105 and low 98 are pivots once two candles after them are in (known at bar 93)
        assertEquals(mapOf("PIVREJ" to mapOf(84 to 1, 94 to -1, 97 to 1)), fired(ind.s), "94: over the pivot high and closed back under; 97: under the pivot low and back")
        assertEquals(listOf(93, 94), known(ind.f.getValue("pv_res_dist")), "a pivot goes once a bar trades through it")
        near(1.7543859649122808, ind.f.getValue("pv_res_dist")[93], "pv_res_dist"); near(0.2156411730879816, ind.f.getValue("pv_res_dist")[94], "pv_res_dist")
        assertEquals(listOf(84, 93, 94, 95, 96, 97), known(ind.f.getValue("pv_sup_dist")))
        near(1.3157894736842106, ind.f.getValue("pv_sup_dist")[93], "pv_sup_dist"); near(0.24671052631578713, ind.f.getValue("pv_sup_dist")[97], "pv_sup_dist")
        // the same pivot high and low made again (never traded through) are the same pivots: 105 stays 4 above the close 101 and 98 stays
        // 3 below, whatever the mean range does
        val cycle = listOf(101.0 to 99.0, 102.0 to 99.5, 103.0 to 100.0, 105.0 to 98.0, 104.0 to 99.0, 103.0 to 99.5).flatMap { candle15(it.first, it.second, 101.0) }
        val twice = AiSelInputs.indicators(bars(List(75) { flat } + cycle + cycle + cycle))
        for (i in 93 until 75 + 54) near(4.0 / 3, twice.f.getValue("pv_res_dist")[i] / twice.f.getValue("pv_sup_dist")[i], "bar $i")
    }

    @Test fun onlyTheLastTwoHundredPivotsAreKept() {
        // a staircase down, 260 steps of six 15-minute candles: each step's 4th candle leaves a pivot high (base + 5) that no later bar trades
        // through; step k's is at 100005 - 10k. Then one bar closes far above: the pivots are read before the bar takes them out.
        fun down(jump: Double): Double {
            val rows = ArrayList<DoubleArray>()
            var p = 100000.0
            repeat(260) { for (up in listOf(0.0, 1.0, 2.0, 5.0, 1.0, 0.0)) rows += candle15(p + up, p - 10, p - 5); p -= 10 }
            val x = bars(rows + listOf(r(p, p + 1, p - 1, p), r(p, p + jump + 100, p - 1, p + jump)))
            val ind = AiSelInputs.indicators(x)
            near(1.3923267326732673, ind.f.getValue("pv_res_dist")[x.n - 2], "the latest pivot high, before the jump")
            assertEquals(1, ind.s.getValue("PIVBRK")[x.n - 1], "the jump closes over the nearest pivot above the close before")
            return ind.f.getValue("pv_res_dist")[x.n - 1]
        }
        near(0.46816479400749067, down(2000.0), "the close is just under step 60's pivot: the 200th latest, still kept")
        assertTrue(down(2015.0).isNaN(), "the close is over step 59's pivot too, under step 58's - which is no longer kept (only the 200 latest are)")
        fun up(jump: Double): Double {
            val rows = ArrayList<DoubleArray>()
            var p = 100000.0
            repeat(260) { for (dn in listOf(0.0, 1.0, 2.0, 5.0, 1.0, 0.0)) rows += candle15(p + 10, p - dn, p + 5); p += 10 }
            val x = bars(rows + listOf(r(p, p + 1, p - 1, p), r(p, p + 1, p - jump - 100, p - jump)))
            val ind = AiSelInputs.indicators(x)
            assertEquals(-1, ind.s.getValue("PIVBRK")[x.n - 1])
            return ind.f.getValue("pv_sup_dist")[x.n - 1]
        }
        near(0.46816479400749067, up(2000.0), "the mirror: the 200 latest pivot lows")
        assertTrue(up(2015.0).isNaN())
    }

    private fun leg(a: Double, b: Double, n: Int) = (0 until n).map { k ->
        val x = a + (b - a) * k / n; val y = a + (b - a) * (k + 1) / n
        r(x, max(x, y) + 0.1, min(x, y) - 0.1, y)
    }

    @Test fun trendLines() {
        val rows = List(70) { flat } + leg(100.0, 94.0, 8) + leg(94.0, 104.0, 8) + leg(104.0, 96.0, 8) + leg(96.0, 102.0, 8) + leg(102.0, 99.0, 8) + leg(99.0, 100.0, 8)
        assertEquals(118, rows.size)
        val t = AiSelInputs.trendLines(bars(rows))
        assertEquals(AiSelInputs.TL_COLS, t.keys.toList())
        // swing lows 94 then 96 (rising: a support line, known 6 bars after the second), swing highs 104 then 102 (falling: resistance)
        assertEquals((99..117).toList(), known(t.getValue("tl_sup_dist"))); assertEquals((99..117).toList(), known(t.getValue("tl_sup_slope")))
        assertEquals((107..117).toList(), known(t.getValue("tl_res_dist"))); assertEquals((107..117).toList(), known(t.getValue("tl_res_slope")))
        near(2.2998805256869796, t.getValue("tl_sup_dist")[99], "tl_sup_dist"); near(0.07467144563918776, t.getValue("tl_sup_slope")[99], "tl_sup_slope")
        near(0.7909875359539785, t.getValue("tl_sup_dist")[114], "tl_sup_dist"); near(-0.20097442143727678, t.getValue("tl_sup_dist")[115], "a third swing low moves the line")
        near(0.13702801461632225, t.getValue("tl_sup_slope")[115], "tl_sup_slope")
        near(1.040988939492518, t.getValue("tl_res_dist")[107], "tl_res_dist"); near(-0.08132726089785326, t.getValue("tl_res_slope")[107], "tl_res_slope")
        near(0.07554772097707997, t.getValue("tl_res_dist")[117], "tl_res_dist"); near(-0.09443465122135533, t.getValue("tl_res_slope")[117], "tl_res_slope")
        // falling swing lows are no support line, rising swing highs no resistance
        val falling = AiSelInputs.trendLines(bars(List(70) { flat } + leg(100.0, 96.0, 8) + leg(96.0, 104.0, 8) + leg(104.0, 94.0, 8) + leg(94.0, 106.0, 8) + leg(106.0, 100.0, 8) + leg(100.0, 101.0, 4)))
        assertTrue(falling.values.all { a -> a.all { it.isNaN() } })
        assertEquals(0, AiSelInputs.trendLines(bars(emptyList())).getValue("tl_sup_dist").size)
    }

    // ---- the day's minute inputs ---------------------------------------------------------------------------------------------------

    @Test fun theDaysHelpers() {
        same(doubleArrayOf(nan, 1.0, 1.0, 3.0, 3.0), AiSelInputs.ffill(doubleArrayOf(nan, 1.0, nan, 3.0, nan)), "_ffill")
        same(doubleArrayOf(nan, 10.0, 10.0, 10.0 + 2.0 / 4 * 4), AiSelInputs.emaDay(doubleArrayOf(nan, 10.0, nan, 14.0), 3), "_ema")
        same(doubleArrayOf(1.0, 3.0, 5.0, 3.0, 4.0), AiSelInputs.rsum(doubleArrayOf(1.0, 2.0, 3.0, nan, 4.0), 2), "_rsum: a missing value counts 0")
        // _rstd over 15: blank under 5 finite values; then the plain standard deviation of those in the window
        val v = doubleArrayOf(nan, 1.0, 2.0, 4.0, nan, 8.0, 16.0, 3.0)
        val sd = AiSelInputs.rstd(v, 15)
        assertTrue(sd.take(6).all { it.isNaN() })
        val six = listOf(1.0, 2.0, 4.0, 8.0, 16.0); val m5 = six.average()
        near(sqrt(six.sumOf { (it - m5) * (it - m5) } / 5), sd[6], "_rstd")
        near(sd[6], AiSelInputs.rstd(doubleArrayOf(nan, 1.0, 2.0, 4.0, Double.POSITIVE_INFINITY, 8.0, 16.0), 15)[6], "an infinity is no value")
        assertTrue(AiSelInputs.rstd(DoubleArray(30) { 1.0 }, 60).take(19).all { it.isNaN() } && AiSelInputs.rstd(DoubleArray(30) { 1.0 }, 60)[19] == 0.0, "60 minutes: 20 values")
    }

    @Test fun theSessionsBeforeGiveTheDaysConstants() {
        fun ses(i: Int, hi: Double, lo: Double, close: Double) = session(day0.plusDays(i.toLong()), listOf(r(close, hi, lo, close + 1), null, r(close, hi - 1, lo + 1, close)))
        val fifteen = (0 until 15).map { ses(it, 110.0 + it, 90.0 - it, 100.0 + it) }
        assertNull(AiSelInputs.ctx(fifteen.drop(1)), "14 earlier sessions: none")
        val c = AiSelInputs.ctx(fifteen)!!
        assertEquals(114.0, c.pc, "the last session's last close"); assertEquals(124.0, c.ph); assertEquals(76.0, c.pl)
        near((1..14).sumOf { 20.0 + 2 * it } / 14, c.atr, "the mean range of the last 14 (the first of the 15 is not read)")
        // a session with no bar is left out of the mean; with none at all there is no mean, and no last close
        val gap = fifteen.toMutableList().also { it[7] = PassedArms.DayBars(it[7].date, blank(), blank(), blank(), blank()) }
        near((1..14).filter { it != 7 }.sumOf { 20.0 + 2 * it } / 13, AiSelInputs.ctx(gap)!!.atr, "nanmean")
        val odd = fifteen.toMutableList().also { val t = it[14]; it[14] = PassedArms.DayBars(t.date, t.o, t.h, t.l, t.c.copyOf().also { c -> c[200] = Double.POSITIVE_INFINITY }) }
        assertEquals(114.0, AiSelInputs.ctx(odd)!!.pc, "an infinite close is no close")
        val none = AiSelInputs.ctx(List(15) { PassedArms.DayBars(day0, blank(), blank(), blank(), blank()) })!!
        assertTrue(none.pc.isNaN() && none.ph.isNaN() && none.pl.isNaN() && none.atr.isNaN())
    }

    @Test fun theDaysMinuteInputsByHand() {
        val o = blank(); val h = blank(); val l = blank(); val c = blank()
        o[0] = 99.5; h[0] = 100.5; l[0] = 99.0; c[0] = 100.0                 // minute 1 is missing
        o[2] = 100.0; h[2] = 102.5; l[2] = 100.0; c[2] = 102.0
        for (m in 3..20) { o[m] = 101.0; h[m] = 101.5; l[m] = 100.5; c[m] = 101.0 }
        o[21] = 101.0; h[21] = 103.0; l[21] = 101.0; c[21] = 103.0
        val vix = blank(); vix[2] = 15.0; for (m in 4..16) vix[m] = 16.0; for (m in 17..30) vix[m] = 15.5
        h[30] = Double.POSITIVE_INFINITY; l[30] = Double.NEGATIVE_INFINITY   // not prices: the day's range does not see them
        val other = blank(); for (m in 0..9) other[m] = 200.0; for (m in 10..40) other[m] = 201.0
        val zero = blank(); for (m in 40..49) zero[m] = 300.0; for (m in 50..60) zero[m] = 0.0     // a zero close: its log return is no number, it counts nowhere
        val f = AiSelInputs.dayFeatures(PassedArms.DayBars(day0, o, h, l, c), vix, AiSelInputs.Ctx(pc = 98.0, ph = 99.0, pl = 95.0, atr = 4.0), 3, 14.0, 0.0,
            mapOf("fut_net_fii" to -0.5), mapOf("ev_rbi" to 1.0), listOf(other, blank(), zero))
        assertEquals(AiSelInputs.DAY_COLS, f.keys)
        assertTrue(f.values.all { it.size == 375 })
        fun v(name: String, m: Int) = f.getValue(name)[m]
        // returns on the filled close
        assertTrue(v("r1", 0).isNaN()); assertEquals(0.0, v("r1", 1)); near(ln(102.0) - ln(100.0), v("r1", 2), "r1"); near(ln(101.0) - ln(102.0), v("r1", 3), "r1")
        assertTrue(v("r5", 4).isNaN()); near(ln(101.0) - ln(100.0), v("r5", 5), "r5"); near(ln(103.0) - ln(101.0), v("r15", 21), "r15"); assertTrue(v("r60", 59).isNaN())
        near(0.0, v("r60", 100), "r60 on a close carried forward")
        near(ln(102.0) - ln(99.5), v("r_open", 2), "r_open"); near(ln(99.5 / 98.0), v("gap", 0), "gap"); assertEquals(v("gap", 0), v("gap", 374))
        // where the close sits in the day's range so far, and the levels of the session before in mean ranges
        near(1.0 / 1.5, v("pos_day", 0), "pos_day"); assertEquals(v("pos_day", 0), v("pos_day", 1)); near(3.0 / 3.5, v("pos_day", 2), "pos_day")
        near(3.5 / 4, v("rng_so_far_atr", 2), "rng"); near(0.75, v("d_pdh_atr", 2), "pdh"); near(1.75, v("d_pdl_atr", 2), "pdl"); near(1.0, v("d_pdc_atr", 2), "pdc")
        assertEquals(1.0, v("prev_rng_atr", 200)); near(4.0 / 98, v("atr_pct", 200), "atr_pct")
        assertEquals(0.0, v("c_ema20", 0)); near(ln(102.0 / (100.0 + 2.0 / 21 * 2)), v("c_ema20", 2), "c_ema20")
        near(ln((100.0 + 2.0 / 21 * 2) / (100.0 + 2.0 / 61 * 2)), v("ema20_60", 2), "ema20_60")
        // realised volatility (5 values at least) and the efficiency ratio (blank on a flat path)
        assertTrue(v("rv15", 4).isNaN())
        val r5 = listOf(0.0, ln(102.0) - ln(100.0), ln(101.0) - ln(102.0), 0.0, 0.0); val m = r5.average()
        near(sqrt(r5.sumOf { (it - m) * (it - m) } / 5), v("rv15", 5), "rv15")
        assertTrue(v("rv60", 19).isNaN() && v("rv60", 20) > 0)
        near((ln(101.0) - ln(100.0)) / (abs(ln(102.0) - ln(100.0)) + abs(ln(101.0) - ln(102.0))), v("er15", 16), "er15")
        assertTrue(v("er15", 20).isNaN(), "the close did not move for 15 minutes: no path"); near(1.0, v("er15", 21), "er15")
        assertEquals(7.0, v("minute", 7)); assertEquals(3.0, v("weekday", 0))
        // VIX: carried forward from its first print
        assertTrue(v("vix", 1).isNaN()); assertEquals(15.0, v("vix", 3)); near(ln(16.0 / 15.0), v("vix_chg_day", 4), "vix_chg_day")
        assertTrue(v("vix_chg15", 16).isNaN()); near(ln(15.5 / 15.0), v("vix_chg15", 17), "vix_chg15"); near(ln(15.0 / 14.0), v("vix_vs_prev", 2), "vix_vs_prev")
        assertEquals(0.0, v("dte", 0)); assertEquals(1.0, v("is_expiry", 9))
        // breadth over the indices that have a return (the all-missing one counts nowhere)
        assertEquals(0.0, v("br_up15", 14), "no 15-minute return yet: 0, as numpy's count over nothing - not blank"); assertTrue(v("br_mean15", 14).isNaN())
        assertEquals(1.0, v("br_up15", 15)); assertEquals(0.5, v("br_up15", 17))
        near((ln(201.0 / 200.0) + ln(101.0 / 102.0)) / 2, v("br_mean15", 17), "br_mean15")
        assertEquals(0.5, v("br_upopen", 5)); assertEquals(1.0, v("br_upopen", 12)); assertEquals(0.0, v("br_up60", 100))
        near(ln(103.0 / 101.0) / 2, v("br_mean15", 30), "br_mean15: the other index did not move")
        assertEquals(0.0, v("br_up15", 55), "the zero close's return is no number: it counts nowhere"); assertEquals(0.0, v("br_mean15", 55))
        near(1.0, v("pos_day", 30), "the range of the day so far is still 99 .. 103")
        // the participant file and the events: a name not given is unknown
        assertEquals(-0.5, v("fut_net_fii", 0)); assertTrue(v("call_net_fii", 0).isNaN()); assertEquals(1.0, v("ev_rbi", 0)); assertTrue(v("ev_budget", 0).isNaN())
        // a day with no minute at all, VIX neither, and unknown days to expiry
        val empty = AiSelInputs.dayFeatures(PassedArms.DayBars(day0, blank(), blank(), blank(), blank()), blank(), AiSelInputs.Ctx(nan, nan, nan, nan), 0, nan, nan,
            emptyMap(), emptyMap(), emptyList())
        assertTrue(empty.getValue("r_open").all { it.isNaN() } && empty.getValue("vix_chg_day").all { it.isNaN() } && empty.getValue("pos_day").all { it.isNaN() })
        assertTrue(empty.getValue("dte").all { it.isNaN() } && empty.getValue("is_expiry").all { it == 0.0 } && empty.getValue("br_up15").all { it == 0.0 })
    }

    // ---- R52 and the frame on hand-made sessions --------------------------------------------------------------------------------

    private fun minutes(date: LocalDate, n: Int, at: (Int) -> DoubleArray): PassedArms.DayBars {
        val o = blank(); val h = blank(); val l = blank(); val c = blank()
        for (m in 0 until n) { val v = at(m); o[m] = v[0]; h[m] = v[1]; l[m] = v[2]; c[m] = v[3] }
        return PassedArms.DayBars(date, o, h, l, c)
    }

    @Test fun r52ReadsTheOpenAndTheFirstBarsCloseAgainstTheValueArea() {
        val prev = minutes(day0, 375) { m -> r(100.0, 101.0 + m % 7, 99.0 - m % 5, 100.0) }
        val lev = OovArm.valueArea(prev)!!
        assertTrue(lev.val_ < lev.poc && lev.poc < lev.vah)
        fun today(open: Double, close: Double, openAt: Int = 0, closeAt: Int = 4) = PassedArms.DayBars(day0.plusDays(1), blank().also { it[openAt] = open }, blank(), blank(),
            blank().also { it[closeAt] = close })
        assertEquals(1, AiSelInputs.r52Side(prev, today(lev.vah + 1, lev.vah + 0.5)), "opened and closed above the value area")
        assertEquals(-1, AiSelInputs.r52Side(prev, today(lev.val_ - 1, lev.val_ - 0.5)))
        assertEquals(0, AiSelInputs.r52Side(prev, today(lev.vah + 1, lev.vah)), "the close must be beyond it")
        assertEquals(0, AiSelInputs.r52Side(prev, today(lev.vah, lev.vah + 1)), "and the open")
        assertEquals(0, AiSelInputs.r52Side(prev, today(lev.val_ - 1, lev.val_)))
        assertEquals(0, AiSelInputs.r52Side(prev, today(lev.val_, lev.val_ - 1)))
        assertEquals(0, AiSelInputs.r52Side(prev, today(lev.vah + 1, lev.val_ - 1)), "opened above, closed below")
        assertEquals(1, AiSelInputs.r52Side(prev, today(lev.vah + 1, lev.vah + 0.5, openAt = 3, closeAt = 2)), "the day's first open, the bar's last close")
        assertEquals(0, AiSelInputs.r52Side(prev, today(lev.vah + 1, lev.vah + 0.5, closeAt = 5)), "no close in the first five minutes")
        val odd = today(lev.val_ - 1, lev.val_ - 0.5, openAt = 2, closeAt = 3).also { it.o[0] = Double.POSITIVE_INFINITY; it.c[4] = Double.POSITIVE_INFINITY }
        assertEquals(-1, AiSelInputs.r52Side(prev, odd), "an infinity is no price")
        assertEquals(0, AiSelInputs.r52Side(prev, PassedArms.DayBars(day0.plusDays(1), blank(), blank(), blank(), blank().also { it[4] = lev.vah + 1 })), "no open")
        assertEquals(0, AiSelInputs.r52Side(minutes(day0, 199) { r(100.0, 101.0, 99.0, 100.0) }, today(500.0, 500.0)), "under 200 minutes: no value area")
    }

    @Test fun aBarWhoseFirstMinuteIsMissingHasNoMinuteInputs() {
        // 16 flat sessions, then today: a break at bar 20 printed only at its SECOND minute (10:56), and one at bar 30 printed at its first
        val before = (0 until 16).map { session(day0.plusDays(it.toLong()), List(75) { flat }) }
        val date = day0.plusDays(16)
        val t = session(date, List(20) { flat } + listOf(null) + List(9) { r(102.5, 103.0, 102.0, 102.5) } + listOf(r(102.5, 106.0, 102.5, 105.0)))
        t.o[101] = 100.0; t.h[101] = 103.0; t.l[101] = 100.0; t.c[101] = 102.5
        val cols = listOf("minute", "weekday", "gap", "r5", "s_r5", "s_fut_net_fii", "s_pos_day", "confluence")
        val got = AiSelInputs.frame(AiSelInputs.DayIn(date, mapOf("NIFTY" to before + t), blank(), nan, mapOf("fut_net_fii" to 0.25), emptyMap(), emptyMap(), 374), cols) { _, _, _, _, _ -> emptyMap() }
        val first = got.first { it.strat == "DON20" && it.b == 20 }; val second = got.first { it.strat == "DON20" && it.b == 30 }
        assertTrue(first.x.take(7).all { it.isNaN() }, "no close at 10:55: every minute input is blank, the day's constants too")
        assertTrue(first.x[7] >= 0.0)
        assertEquals(150.0, second.x[0]); assertEquals((date.dayOfWeek.value - 1).toDouble(), second.x[1]); assertEquals(0.0, second.x[2], "opened at the last close")
        near(ln(105.0 / 102.5), second.x[3], "r5: 12:45 over 12:40 (the close carried forward)"); assertEquals(second.x[3], second.x[4])
        assertEquals(0.25, second.x[5]); near(1.0 * (6.0 / 7 - 0.5), second.x[6], "side x (place in the day's range 99 .. 106 - a half)")
    }

    @Test fun breadthNeedsFourTheIndexsHundredthBarAndIsNeverBankNifty() {
        // four indices with the same bars: one flat session before (75 bars), today flat, a break up at bar 20 (the series' 96th bar)
        // and again at bar 30 (its 106th)
        val today = List(20) { flat } + listOf(r(100.0, 103.0, 100.0, 102.5)) + List(9) { r(102.5, 103.0, 102.0, 102.5) } + listOf(r(102.5, 106.0, 102.5, 105.0))
        val ses = listOf(session(day0, List(75) { flat }), session(day0.plusDays(1), today))
        val four = listOf("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY").associateWith { ses }
        val noBars = (0..16).map { PassedArms.DayBars(day0.plusDays(it.toLong() - 15), blank(), blank(), blank(), blank()) }       // an index with no bar at all
        val cols = listOf("strat_id", "und_id", "side_f", "confluence", "r5", "minute", "sd_in_dem", "s_tl")
        fun run(bars: Map<String, List<PassedArms.DayBars>>, upto: Int = 374) = AiSelInputs.frame(
            AiSelInputs.DayIn(day0.plusDays(1), bars, blank(), nan, emptyMap(), emptyMap(), emptyMap(), upto), cols) { _, _, _, _, _ -> emptyMap() }
        val got = run(four + ("SENSEX" to noBars))
        assertEquals(listOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTY"), got.filter { it.strat == "DON20" && it.b == 20 }.map { it.und }, "sorted by minute, index name, proposer name")
        assertTrue(got.none { it.strat == "BREADTH" && it.b == 20 }, "bar 20 is the series' 96th: too early for breadth")
        assertEquals(listOf("FINNIFTY", "MIDCPNIFTY", "NIFTY"), got.filter { it.strat == "BREADTH" }.map { it.und }, "bar 30, never BANKNIFTY")
        assertTrue(got.filter { it.strat == "BREADTH" }.all { it.b == 30 && it.dm == 154 && it.side == 1 })
        assertTrue(got.none { it.und == "SENSEX" })
        assertEquals(got.sortedWith(compareBy({ it.dm }, { it.und }, { it.strat })).map { key(it) }, got.map { key(it) })
        // confluence: the OTHER proposers on the same index and side within the last 15 minutes, this bar included
        for (p in got) assertEquals(got.filter { it.und == p.und && it.side == p.side && it.dm in p.dm - 15..p.dm && it.strat != p.strat }.map { it.strat }.toSet().size.toDouble(),
            p.x[3], "confluence of ${key(p)}")
        assertTrue(got.first { it.strat == "BREADTH" }.x[3] >= 1.0, "Donchian fired with it")
        for (p in got) {
            assertEquals(listOf(AiSelInputs.STRATS16.indexOf(p.strat).toDouble(), AiSelInputs.UNDS.indexOf(p.und).toDouble(), p.side.toDouble()), p.x.take(3))
            assertTrue(p.x[4].isNaN() && p.x[5].isNaN(), "one earlier session: no minute inputs")
            assertEquals(0.0, p.x[6]); assertEquals(0.0, abs(p.x[7]), "no trend line: side x (0 - 0)")
        }
        // three indices: never breadth; and only what is decided by `upto`
        assertTrue(run(four - "MIDCPNIFTY").none { it.strat == "BREADTH" })
        assertTrue(run(four, upto = 153).none { it.b == 30 } && run(four, upto = 154).any { it.b == 30 })
        assertTrue(run(four, upto = 104).all { it.b == 20 } && run(four, upto = 103).isEmpty())
        // an index with today only: no channel of earlier bars, no R52 (no session before), and it still runs
        assertTrue(run(mapOf("NIFTY" to listOf(ses[1]))).all { it.und == "NIFTY" && it.strat != "R52" && it.strat != "BREADTH" })
        // the last bar that may propose is the 14:40 one (entry minute 330)
        val late = today + List(34) { r(105.0, 105.5, 104.5, 105.0) } + listOf(r(105.0, 109.0, 105.0, 108.0), r(108.0, 112.0, 108.0, 111.0))
        val lateRun = run(mapOf("NIFTY" to listOf(ses[0], session(day0.plusDays(1), late))))
        assertTrue(lateRun.any { it.b == 65 && it.strat == "DON20" } && lateRun.none { it.b == 66 })
    }
}
