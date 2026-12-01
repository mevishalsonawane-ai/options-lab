package com.optionslab.engine.orb

import java.time.LocalDate
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * The R72 combo's sizing inputs ([R72Combo.Size]) on the edges the three real days do not reach: a put, BANKNIFTY (no model row: its leads
 * are 0), the index's own minutes or series missing, VIX missing, no expiry listed, a day before the SEBI change, flat and gappy minutes,
 * too little history, a missing window bar, and the helpers' own edges. Every unknown input is NaN (it takes its training median) - never a
 * failure, never a value made up.
 */
class R72ComboEdgesTest {
    private val day = LocalDate.of(2026, 12, 2)
    private val n = PassedArms.Session.N
    private val bases = mapOf("NIFTY" to 25_000.0, "BANKNIFTY" to 56_000.0, "FINNIFTY" to 26_500.0, "MIDCPNIFTY" to 13_000.0, "SENSEX" to 82_000.0)

    private fun nan() = DoubleArray(n) { Double.NaN }

    /** One session of minutes from [px] (NaN where it gives NaN), high +1, low -1. */
    private fun mins(date: LocalDate, px: (Int) -> Double): PassedArms.DayBars {
        val c = DoubleArray(n) { px(it) }
        return PassedArms.DayBars(date, c.copyOf(), DoubleArray(n) { c[it] + 1 }, DoubleArray(n) { c[it] - 1 }, c.copyOf())
    }

    /** Two flat sessions before [day] and today's minutes [today] (each index's series through row er - 1). */
    private fun input(und: String, er: Int, side: Int, today: Map<String, PassedArms.DayBars?>, date: LocalDate = day,
                      vix: PassedArms.DayBars? = mins(date) { 14.0 }, vixPrev: Double = 13.5, expiries: List<LocalDate> = listOf(date.plusDays(2), date.plusDays(30)),
                      raw: List<R72Combo.Cand> = emptyList(), history: Int = 2, series: Map<String, List<PassedArms.Bar5>>? = null): R72Combo.SizeInput {
        val ser = series ?: bases.mapValues { (u, b) ->
            (history downTo 1).flatMap { k -> PassedArms.bars5(mins(date.minusDays(k.toLong())) { b }) } +
                (today[u]?.let { PassedArms.bars5(it, er - 1) } ?: emptyList())
        }
        return R72Combo.SizeInput(und, date, er, side, ser, today, vix, vixPrev, expiries, { it.dayOfWeek.value <= 5 }, raw)
    }

    private fun f(x: DoubleArray, name: String) = x[R72ComboModel.FEATURES.indexOf(name)]

    /** All five up together from row 100 (a call break on bar 19, entry row 105), [und] moving [mult] more. */
    private fun upDay(mult: Double = 1.004, down: Boolean = false): Map<String, PassedArms.DayBars?> = bases.mapValues { (_, b) ->
        mins(day) { r -> if (r < 100) b + (r % 3) else if (down) b / mult else b * mult }
    }

    @Test fun aPutBreakReadsTheDownSide() {
        val x = R72Combo.Size.features(input("NIFTY", 105, -1, upDay(down = true)))
        assertTrue(f(x, "f_ret5") > 0, "a fall is a put's way")
        assertTrue(f(x, "f_brk_atr") > 0)
        assertEquals(0.0, f(x, "side_call"))
        assertEquals(0.0, f(x, "nf_lead_nf5"), "NIFTY's lead on itself is 0")
        assertTrue(f(x, "f_breadth5") >= 4)
        assertNotNull(R72Combo.Size.scoreOf(input("NIFTY", 105, -1, upDay(down = true))))
    }

    @Test fun banknittyHasZeroLeadsAndIsNeverScored() {
        val x = R72Combo.Size.features(input("BANKNIFTY", 105, 1, upDay()))
        assertEquals(0.0, f(x, "nf_lead_bn5")); assertEquals(0.0, f(x, "nf_lag_bn"))
        assertTrue(f(x, "nf_lead_nf5").isFinite())
        for (u in R72Combo.Size.MODEL_INDICES) assertEquals(0.0, f(x, "idx_$u"))
        assertNull(R72Combo.Size.scoreOf(input("BANKNIFTY", 105, 1, upDay())))
    }

    @Test fun theIndexsOwnMinutesOrSeriesMissing() {
        val t = upDay() - "FINNIFTY"
        val x = R72Combo.Size.features(input("FINNIFTY", 105, 1, t))
        for (n in listOf("f_ret5", "f_ret15", "f_ret60", "f_day_range", "f_dist_high", "f_dist_low", "f_gap", "nf_er_day", "nf_trend_share",
            "nf_rv30", "nf_lead_bn5", "nf_xret5", "f_breadth5", "f_breadth15")) assertTrue(f(x, n).isNaN(), n)
        assertFailsWith<R72Combo.Size.FeedGap> { R72Combo.Size.scoreOf(input("FINNIFTY", 105, 1, t)) }
        // Its series missing (not read): the bar's own inputs unknown.
        val noSeries = input("FINNIFTY", 105, 1, upDay()).let { y ->
            R72Combo.SizeInput(y.und, y.date, y.er, y.side, y.series - "FINNIFTY", y.today, y.vixToday, y.vixPrevClose, y.expiries, y.isSession, y.raw) }
        val z = R72Combo.Size.features(noSeries)
        for (n in listOf("f_brk_atr", "f_wick", "f_body", "f_gap", "f_prev_range", "f_breadth5", "nf_brk_breadth")) assertTrue(f(z, n).isNaN(), n)
        assertTrue(f(z, "f_ret5").isFinite(), "its minutes still give its move")
    }

    @Test fun vixNoExpiryAnOldDayAndNoCandidates() {
        val x = R72Combo.Size.features(input("SENSEX", 105, 1, upDay(), vix = null, vixPrev = Double.NaN, expiries = emptyList()))
        assertTrue(f(x, "f_vix").isNaN() && f(x, "f_vix_chg").isNaN() && f(x, "f_dte").isNaN() && f(x, "f_monthly").isNaN())
        assertTrue(f(x, "nf_since_last").isNaN()); assertEquals(0.0, f(x, "nf_nbrk_all"))
        val zero = R72Combo.Size.features(input("SENSEX", 105, 1, upDay(), vixPrev = 0.0))
        assertTrue(f(zero, "f_vix").isFinite() && f(zero, "f_vix_chg").isNaN(), "a zero previous close is no close")
        val old = LocalDate.of(2024, 11, 19)
        val o = R72Combo.Size.features(input("NIFTY", 105, 1, bases.mapValues { (_, b) -> mins(old) { r -> if (r < 100) b else b * 1.004 } }, date = old))
        assertEquals(0.0, f(o, "f_era"), "before the SEBI change")
        // A later expiry in the same month: not a monthly expiry; the last of its month: monthly.
        val e = R72Combo.Size.features(input("NIFTY", 105, 1, upDay(), expiries = listOf(LocalDate.of(2026, 12, 8), LocalDate.of(2026, 12, 15))))
        assertEquals(0.0, f(e, "f_monthly")); assertEquals(4.0, f(e, "f_dte"))
        val m = R72Combo.Size.features(input("NIFTY", 105, 1, upDay(), expiries = listOf(LocalDate.of(2026, 12, 29), LocalDate.of(2027, 1, 5))))
        assertEquals(1.0, f(m, "f_monthly"))
        // Candidates: only those entering strictly before; the same index's and the other side's counted apart.
        val raw = listOf(R72Combo.Cand("NIFTY", 50, -1), R72Combo.Cand("NIFTY", 80, 1), R72Combo.Cand("SENSEX", 80, 1), R72Combo.Cand("NIFTY", 105, 1))
        val c = R72Combo.Size.features(input("NIFTY", 105, 1, upDay(), raw = raw))
        assertEquals(2.0, f(c, "nf_nbrk_idx")); assertEquals(1.0, f(c, "nf_nbrk_opp")); assertEquals(3.0, f(c, "nf_nbrk_all")); assertEquals(25.0, f(c, "nf_since_last"))
    }

    @Test fun flatGappyAndEarlyMinutes() {
        // Flat all day: no move, no trend share, no ER; the break inputs from a flat bar.
        val flat = bases.mapValues { (_, b) -> mins(day) { b } }
        val x = R72Combo.Size.features(input("NIFTY", 105, 1, flat))
        assertTrue(f(x, "nf_er_day").isNaN() && f(x, "nf_trend_share").isNaN())
        assertEquals(0.0, f(x, "nf_rv30"), 0.0)
        assertTrue(f(x, "f_brk_atr") <= 0, "a flat bar is no break")
        // Only one printed close before the entry: too little for R200's day inputs; the opens all missing: no first open.
        val one = bases.mapValues { (_, b) -> PassedArms.DayBars(day, nan(), DoubleArray(n) { if (it == 3) b + 1 else Double.NaN },
            DoubleArray(n) { if (it == 3) b - 1 else Double.NaN }, DoubleArray(n) { if (it == 3) b else Double.NaN }) }
        val y = R72Combo.Size.features(input("NIFTY", 10, 1, one))
        assertTrue(f(y, "nf_er_day").isNaN() && f(y, "nf_rv30").isNaN() && f(y, "f_gap").isNaN())
        assertTrue(f(y, "f_ret5").isNaN(), "the close 5 minutes back is more than 4 minutes from any print")
        assertTrue(f(y, "f_day_range").isNaN(), "the signal minute's close is not within 4 minutes of a print")
        // Highs and lows missing on some rows: the day's range from the rows that have them.
        val gappy = bases.mapValues { (_, b) -> PassedArms.DayBars(day, DoubleArray(n) { b }, DoubleArray(n) { if (it % 2 == 0) Double.NaN else b + it * 0.1 },
            DoubleArray(n) { if (it % 3 == 0) Double.NaN else b - 1 }, DoubleArray(n) { b }) }
        val z = R72Combo.Size.features(input("NIFTY", 105, 1, gappy))
        assertEquals((b0("NIFTY") + 103 * 0.1 - (b0("NIFTY") - 1)) / b0("NIFTY"), f(z, "f_day_range"), 1e-12)
        // An index whose minutes have no high or low at all: no range.
        val noHl = bases.mapValues { (_, b) -> PassedArms.DayBars(day, DoubleArray(n) { b }, nan(), nan(), DoubleArray(n) { b }) }
        assertTrue(f(R72Combo.Size.features(input("NIFTY", 105, 1, noHl)), "f_day_range").isNaN())
        // The other four indices' minutes all missing: no cross-index move.
        val alone = mapOf("NIFTY" to upDay()["NIFTY"])
        val a = R72Combo.Size.features(input("NIFTY", 105, 1, alone))
        assertTrue(f(a, "nf_xret5").isNaN() && f(a, "nf_lead_bn5").isNaN())
    }

    private fun b0(u: String) = bases.getValue(u)

    @Test fun breakStrengthsEdges() {
        val s = (0 until 40).map { PassedArms.Bar5(day, it, 100.0, 101.0, 99.0, 100.0) }
        assertTrue(R72Combo.Size.breakStrength(s, 30, 0).isNaN(), "no side")
        assertTrue(R72Combo.Size.breakStrength(s, 10, 1).isNaN(), "under 20 bars before it")
        assertTrue(R72Combo.Size.breakStrength(s, 40, 1).isNaN(), "past the series")
        val gap = s.toMutableList().also { it[25] = it[25].copy(high = Double.NaN) }
        assertTrue(R72Combo.Size.breakStrength(gap, 30, 1).isNaN(), "a window bar unknown")
        val flat = (0 until 40).map { PassedArms.Bar5(day, it, 100.0, 100.0, 100.0, 100.0) }
        assertTrue(R72Combo.Size.breakStrength(flat, 30, 1).isNaN(), "no range: no ATR")
        // Only 4 of the ATR's 14 bars known: unknown.
        val thin = s.toMutableList().also { l -> for (j in 17..26) l[j] = l[j].copy(high = Double.NaN, low = Double.NaN) }
        assertTrue(R72Combo.Size.breakStrength(thin, 30, 1).isNaN())
        // A known one: (close - the 20 bars' high) / ATR, and the put's mirror.
        val up = s.toMutableList().also { it[30] = PassedArms.Bar5(day, 30, 100.0, 104.0, 99.5, 103.0) }
        assertTrue(R72Combo.Size.breakStrength(up, 30, 1) > 0)
        val dn = s.toMutableList().also { it[30] = PassedArms.Bar5(day, 30, 100.0, 100.5, 96.0, 97.0) }
        assertTrue(R72Combo.Size.breakStrength(dn, 30, -1) > 0)
        // The first bar of a series has no earlier close: its true range is its own range.
        val first = (0 until 21).map { PassedArms.Bar5(day, it, 100.0, 101.0, 99.0, 100.0) } + PassedArms.Bar5(day, 21, 100.0, 103.0, 99.0, 102.5)
        assertTrue(R72Combo.Size.breakStrength(first, 21, 1).isFinite())
        val unknownClose = s.toMutableList().also { it[30] = it[30].copy(close = Double.NaN) }
        assertTrue(R72Combo.Size.breakStrength(unknownClose, 30, 1).isNaN())
    }

    @Test fun breadthsEdges() {
        val five = bases.mapValues { (_, b) -> (0 until 30).map { PassedArms.Bar5(day, it, b, b + 1, b - 1, if (it == 25) b * 1.01 else b) } }
        assertEquals(5.0, R72Combo.Size.breadth(five, 1, day, 25, 1))
        assertEquals(5.0, R72Combo.Size.breadth(five, 1, day, 26, 3), "the break two bars back counts")
        assertEquals(0.0, R72Combo.Size.breadth(five, -1, day, 25, 1))
        assertTrue(R72Combo.Size.breadth(five, 0, day, 25, 1).isNaN())
        assertTrue(R72Combo.Size.breadth(five - "SENSEX", 1, day, 25, 1).isNaN(), "an index not read")
        assertTrue(R72Combo.Size.breadth(five, 1, day, 31, 1).isNaN(), "the bar not in")
        val short = five.mapValues { (_, l) -> l.drop(10) }
        assertTrue(R72Combo.Size.breadth(short, -1, day, 25, 1).isNaN(), "under 20 bars before it, no break found: unknown")
        // A window bar missing: unknown unless another window bar broke.
        val hole = five.mapValues { (_, l) -> l.filter { it.b != 24 } }
        assertEquals(5.0, R72Combo.Size.breadth(hole, 1, day, 25, 3))
        assertTrue(R72Combo.Size.breadth(hole, -1, day, 25, 3).isNaN())
    }

    @Test fun theHelpersEdges() {
        val c = DoubleArray(10) { 100.0 + it }
        assertTrue(R72Combo.lastValid(c, -1).isNaN())
        c[5] = 0.0; c[4] = -1.0
        assertEquals(103.0, R72Combo.lastValid(c, 5), "a zero or negative print is skipped")
        assertTrue(R72Combo.lastValid(c, 50).isNaN(), "past the array by more than 4 rows: none (R199's last_valid)")
        assertEquals(109.0, R72Combo.lastValid(c, 12), "past the array within 4 rows: its last")
        assertTrue(R72Combo.retDir(c, 9, 5, 0).isNaN(), "no side")
        assertTrue(R72Combo.retDir(DoubleArray(10) { Double.NaN }, 9, 5, 1).isNaN())
        val b = PassedArms.Bar5(day, 0, Double.NaN, 101.0, 99.0, 100.0)
        assertTrue(R72Combo.Size.bodyShare(b, 1).isNaN()); assertTrue(R72Combo.Size.bodyShare(b.copy(open = 100.0), 0).isNaN())
        assertFailsWith<IllegalArgumentException> { R72Combo.Size.score(DoubleArray(3)) }
        assertTrue(R72Combo.words(100.0, 65, 1).contains("1 lot;"))
        assertEquals(null, R72Combo.gatePasses(Double.POSITIVE_INFINITY))
    }
}
