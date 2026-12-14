package com.optionslab.engine.orb

import java.time.LocalDate
import java.time.LocalTime
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * "Quiet-day Breakout" ([QuietBreakout], 14 Dec 2026, Boss's exception): R220's S066 (k 0.5) with R231's S2 quiet-day filter, on
 * hand-made sessions - the day filter and its exact threshold, an unknown previous session, the signal window (the 09:19 bar first,
 * the 14:29 bar last), only the day's first signal, no look-ahead, the index exit and the premium stop levels, the strike (numpy's
 * half-to-even round), the expiry day and R218's account rules.
 */
class QuietBreakoutTest {
    private val day = LocalDate.of(2026, 12, 14)

    /** A session on [d]: each of [rows] at [px] (high 1 above, low 1 under), [closes] overriding a row's close (and its open after 09:15). */
    private fun session(px: Double = 25_000.0, rows: Iterable<Int> = 0 until 375, closes: Map<Int, Double> = emptyMap(),
                        d: LocalDate = day): PassedArms.DayBars {
        val o = DoubleArray(375) { Double.NaN }; val h = o.copyOf(); val l = o.copyOf(); val c = o.copyOf()
        for (r in rows) { val p = closes[r] ?: px; o[r] = if (r == 0) px else p; h[r] = p + 1; l[r] = p - 1; c[r] = p }
        return PassedArms.DayBars(d, o, h, l, c)
    }

    private val row919 = PassedArms.Session.row(9, 19)
    private val row1429 = PassedArms.Session.row(14, 29)

    @Test fun itsNamesAndNumbersAreTheResearchs() {
        assertEquals("r231_qbo", QuietBreakout.SOURCE)
        assertEquals("Quiet-day Breakout (failed gates, Boss's exception)", QuietBreakout.SHOWN)
        assertEquals("failed gates, Boss's exception", QuietBreakout.TAG)
        assertEquals(QuietBreakout.SHOWN, QuietBreakout.ARM.label)
        assertTrue(QuietBreakout.ARM.paperOnly)
        assertEquals(listOf("NIFTY", "SENSEX"), QuietBreakout.UNDERLYINGS)
        assertEquals(0.5, QuietBreakout.K)
        assertEquals(0.007226499415401289, QuietBreakout.MAX_PREV_RANGE_PCT)
        assertEquals(4, row919); assertEquals(row919, QuietBreakout.FIRST_ROW)
        assertEquals(314, row1429); assertEquals(row1429, QuietBreakout.LAST_ROW)
        assertEquals(LocalTime.of(15, 15), QuietBreakout.SQUARE_OFF)
        assertEquals(0.30, QuietBreakout.STOP_FRAC)
        assertEquals(1, QuietBreakout.MAX_OPEN); assertEquals(2, QuietBreakout.MAX_ENTRIES); assertEquals(-2_000.0, QuietBreakout.DAY_STOP)
        assertEquals(1, QuietBreakout.LOTS)
        assertTrue(QuietBreakout.NOT_PROVEN.startsWith("Failed research gates") && QuietBreakout.NOT_PROVEN.contains("q 1.00"))
        assertTrue(QuietBreakout.SIGNAL.contains("the index's own 1-minute bars"))
        assertTrue(QuietBreakout.RECORD.contains("389 trades") && QuietBreakout.RECORD.contains("2023 −₹26,246"))
    }

    // ---- the day filter -------------------------------------------------------------------------------------------------------

    @Test fun theQuietDayFilterHoldsAtItsExactThresholdAndNotAboveIt() {
        val m = QuietBreakout.MAX_PREV_RANGE_PCT
        assertTrue(QuietBreakout.dayOk(m, 0.0, 1.0), "exactly the threshold: traded")
        assertFalse(QuietBreakout.dayOk(Math.nextUp(m), 0.0, 1.0), "the smallest step above it: not")
        // 180 on 25,000 is 0.72% (quiet); 181 is 0.724% (not).
        assertTrue(QuietBreakout.dayOk(25_180.0, 25_000.0, 25_000.0))
        assertFalse(QuietBreakout.dayOk(25_181.0, 25_000.0, 25_000.0))
        // Unknown or impossible: never a trade.
        assertFalse(QuietBreakout.dayOk(Double.NaN, 25_000.0, 25_000.0))
        assertFalse(QuietBreakout.dayOk(25_100.0, 25_000.0, Double.NaN))
        assertFalse(QuietBreakout.dayOk(25_100.0, 25_000.0, 0.0))
        assertFalse(QuietBreakout.dayOk(25_000.0, 25_000.0, 25_000.0), "a zero range is not a quiet day, it is no data")
        assertFalse(QuietBreakout.dayOk(null))
    }

    @Test fun thePreviousSessionIsReadWholeOrNotAtAll() {
        // A quiet session: high 25,061, low 24,939 (122 = 0.49% of its close 25,000).
        val quiet = session(closes = mapOf(100 to 25_060.0, 200 to 24_940.0))
        val p = QuietBreakout.prevOf(quiet)
        assertNotNull(p)
        assertEquals(25_061.0, p.high); assertEquals(24_939.0, p.low); assertEquals(25_000.0, p.close)
        assertEquals(122.0, p.range, 1e-9); assertEquals(122.0 / 25_000.0, p.rangePct, 1e-12)
        assertTrue(QuietBreakout.dayOk(p))
        // A noisy one: a 300-point range (1.2%).
        val noisy = QuietBreakout.prevOf(session(closes = mapOf(100 to 25_200.0, 200 to 24_902.0)))!!
        assertFalse(QuietBreakout.dayOk(noisy))
        // Missing, read in part (no bar in its first five minutes), or no prices: unknown - no trade.
        assertNull(QuietBreakout.prevOf(null))
        assertNull(QuietBreakout.prevOf(session(rows = 5 until 375)), "its opening minutes missing: its range would be short")
        assertNotNull(QuietBreakout.prevOf(session(rows = 4 until 375)), "a bar in its first five minutes is enough")
        assertNull(QuietBreakout.prevOf(session(rows = emptyList())))
        val o = DoubleArray(375) { Double.NaN }; val flat = DoubleArray(375) { 25_000.0 }
        assertNull(QuietBreakout.prevOf(PassedArms.DayBars(day, flat, flat, flat, flat)), "high = low: no range")
        assertNull(QuietBreakout.prevOf(PassedArms.DayBars(day, flat, DoubleArray(375) { 25_010.0 }, DoubleArray(375) { -1.0 }, flat)), "a low under 0")
        assertNull(QuietBreakout.prevOf(PassedArms.DayBars(day, flat, o, o, flat)), "no high or low")
        assertNull(QuietBreakout.prevOf(PassedArms.DayBars(day, flat, DoubleArray(375) { 25_010.0 }, o, flat)), "no low")
        val hi = DoubleArray(375) { 25_010.0 }; val lo = DoubleArray(375) { 24_990.0 }
        assertNull(QuietBreakout.prevOf(PassedArms.DayBars(day, flat, hi, lo, DoubleArray(375) { if (it == 374) Double.POSITIVE_INFINITY else 25_000.0 })),
            "no last close")
        assertNull(QuietBreakout.prevOf(PassedArms.DayBars(day, flat, hi, lo, DoubleArray(375) { -1.0 })), "a close under 0")
        assertNotNull(QuietBreakout.prevOf(PassedArms.DayBars(day, flat, hi, lo, flat)))
    }

    /** An infinite price is no price, wherever it comes (a feed's garbage never makes a quiet day, a break, an exit or a stop). */
    @Test fun anInfinitePriceIsNeverAPrice() {
        val inf = Double.POSITIVE_INFINITY
        val nan = DoubleArray(375) { Double.NaN }
        val flat = DoubleArray(375) { 25_000.0 }
        val hi = DoubleArray(375) { 25_010.0 }; val lo = DoubleArray(375) { 24_990.0 }
        assertNull(QuietBreakout.prevOf(PassedArms.DayBars(day, nan, nan, nan, DoubleArray(375) { if (it == 0) inf else Double.NaN })), "an infinite opening close")
        assertNull(QuietBreakout.prevOf(PassedArms.DayBars(day, flat, DoubleArray(375) { if (it == 9) inf else 25_010.0 }, lo, flat)), "an infinite high")
        assertNull(QuietBreakout.prevOf(PassedArms.DayBars(day, flat, hi, DoubleArray(375) { if (it == 9) Double.NEGATIVE_INFINITY else 24_990.0 }, flat)),
            "an infinite low")
        assertFalse(QuietBreakout.dayOk(inf, 25_000.0, 25_000.0))
        assertFalse(QuietBreakout.dayOk(25_100.0, 25_000.0, inf))
        assertNull(QuietBreakout.openOf(PassedArms.DayBars(day, DoubleArray(375) { inf }, flat, flat, flat)))
        val t = session(closes = mapOf(QuietBreakout.FIRST_ROW to inf, QuietBreakout.FIRST_ROW + 1 to 25_200.0))
        assertNull(QuietBreakout.signal(inf, 150.0, t)); assertNull(QuietBreakout.signal(25_000.0, inf, t))
        assertEquals(QuietBreakout.FIRST_ROW + 1, QuietBreakout.signal(25_000.0, 150.0, t)!!.row, "an infinite close is skipped")
        assertFalse(QuietBreakout.indexExit(1, inf, 24_000.0)); assertFalse(QuietBreakout.indexExit(-1, 25_000.0, inf))
        assertNull(QuietBreakout.indexExitRow(1, 25_000.0, session(), 374, 374), "no bar after the session's last")
        assertFalse(QuietBreakout.premiumStopHit(100.0, inf)); assertFalse(QuietBreakout.premiumStopHit(inf, 50.0))
        assertNull(QuietBreakout.accountRefusal(0, null, 0, inf, 76))
        assertNull(QuietBreakout.accountRefusal(0, null, 0, Double.NEGATIVE_INFINITY, 76), "an unknown result is never a stop")
    }

    // ---- the signal -----------------------------------------------------------------------------------------------------------

    /** Today's 09:15 open 25,000; the previous range 150: the call level 25,075, the put level 24,925. */
    private val open = 25_000.0
    private val range = 150.0

    @Test fun theOpenIsThe0915MinutesOpen() {
        assertEquals(25_000.0, QuietBreakout.openOf(session()))
        // 14 Dec 2026 review: no 09:15 minute - the first open by the 09:19 bar (the research's first valid open); none by then: unknown.
        assertEquals(session(rows = 1 until 375).o[1], QuietBreakout.openOf(session(rows = 1 until 375)), "no 09:15 minute: the 09:16 open")
        assertNull(QuietBreakout.openOf(session(rows = 5 until 375)), "no open by the 09:19 bar: not known")
        val bad = DoubleArray(375) { -1.0 }
        assertNull(QuietBreakout.openOf(PassedArms.DayBars(day, bad, bad, bad, bad)), "a non-positive open is not a price")
    }

    @Test fun theFirstAllowedBarIs0919AndABreakBeforeItIsNeverRead() {
        // 09:17's bar (row 2) closes far above the level: before the window, never a signal.
        val early = session(closes = mapOf(2 to 25_200.0))
        assertNull(QuietBreakout.signal(open, range, early))
        // The 09:19 bar (row 4) at exactly the level: the call, its close at 09:20.
        val s = QuietBreakout.signal(open, range, session(closes = mapOf(2 to 25_200.0, row919 to 25_075.0)))
        assertNotNull(s)
        assertEquals(1, s.side); assertEquals(row919, s.row); assertEquals(25_075.0, s.close); assertEquals(25_075.0, s.level)
        assertEquals(LocalTime.of(9, 20), s.closesAt)
        // A tick under the level: nothing.
        assertNull(QuietBreakout.signal(open, range, session(closes = mapOf(row919 to 25_074.95))))
        // The put at exactly its level.
        val put = QuietBreakout.signal(open, range, session(closes = mapOf(row919 to 24_925.0)))!!
        assertEquals(-1, put.side); assertEquals(24_925.0, put.level)
        assertNull(QuietBreakout.signal(open, range, session(closes = mapOf(row919 to 24_925.05))))
    }

    @Test fun theLastAllowedBarIs1429() {
        val last = QuietBreakout.signal(open, range, session(closes = mapOf(row1429 to 24_900.0)))!!
        assertEquals(-1, last.side); assertEquals(row1429, last.row); assertEquals(LocalTime.of(14, 30), last.closesAt)
        assertNull(QuietBreakout.signal(open, range, session(closes = mapOf(row1429 + 1 to 24_900.0))), "the 14:30 bar is past the window")
        // Read only up to the bars known so far.
        assertNull(QuietBreakout.signal(open, range, session(closes = mapOf(200 to 25_100.0)), lastRow = 199))
        assertNotNull(QuietBreakout.signal(open, range, session(closes = mapOf(200 to 25_100.0)), lastRow = 200))
        assertNotNull(QuietBreakout.signal(open, range, session(closes = mapOf(200 to 25_100.0)), lastRow = 10_000))
        assertNull(QuietBreakout.signal(open, range, session(closes = mapOf(2 to 25_200.0)), lastRow = 3), "before 09:20: nothing to read")
    }

    @Test fun onlyTheDaysFirstSignalCountsEitherSide() {
        val s = QuietBreakout.signal(open, range, session(closes = mapOf(30 to 24_920.0, 40 to 25_090.0, 50 to 24_800.0)))!!
        assertEquals(-1, s.side); assertEquals(30, s.row)
        // A missing minute is skipped, never read as a price.
        val gap = session(rows = (0 until 375).filter { it != 30 }, closes = mapOf(30 to 24_920.0, 40 to 25_090.0))
        assertEquals(40, QuietBreakout.signal(open, range, gap)!!.row)
    }

    @Test fun unknownInputsGiveNoSignal() {
        val s = session(closes = mapOf(row919 to 25_200.0))
        assertNull(QuietBreakout.signal(Double.NaN, range, s))
        assertNull(QuietBreakout.signal(0.0, range, s))
        assertNull(QuietBreakout.signal(open, Double.NaN, s))
        assertNull(QuietBreakout.signal(open, 0.0, s))
        assertNull(QuietBreakout.signal(open, range, session(rows = emptyList())))
        val neg = session(closes = mapOf(row919 to -5.0, row919 + 1 to 25_200.0))
        assertEquals(row919 + 1, QuietBreakout.signal(open, range, neg)!!.row, "a non-positive close is not a price")
    }

    @Test fun aSignalNeverChangesWhenLaterBarsChange() {
        val base = mapOf(60 to 24_910.0)
        val first = QuietBreakout.signal(open, range, session(closes = base))!!
        // Every bar after the signal bar changed (a different break later, other prices): the same signal.
        for (later in listOf(mapOf(61 to 25_500.0), mapOf(70 to 24_000.0, 80 to 26_000.0), (61 until 375).associateWith { 25_300.0 })) {
            val got = QuietBreakout.signal(open, range, session(closes = base + later))!!
            assertEquals(first, got, "later bars changed: $later")
        }
        // Decided on the bars known at its close, it is already the day's signal.
        assertEquals(first, QuietBreakout.signal(open, range, session(closes = base).through(60)))
        assertNull(QuietBreakout.signal(open, range, session(closes = base).through(59)), "before its bar closed: nothing")
        // The day filter reads the previous session only: today's bars never change it.
        val prev = QuietBreakout.prevOf(session(d = day.minusDays(1), closes = mapOf(100 to 25_060.0)))
        assertTrue(QuietBreakout.dayOk(prev))
    }

    @Test fun theFillWindowIsTheThreeMinutesAfterTheBar() {
        assertFalse(QuietBreakout.mayFill(75, 75), "the bar's own minute")
        assertTrue(QuietBreakout.mayFill(75, 76)); assertTrue(QuietBreakout.mayFill(75, 78))
        assertFalse(QuietBreakout.mayFill(75, 79), "seen too late: never bought late")
    }

    // ---- the exits ------------------------------------------------------------------------------------------------------------

    @Test fun theIndexExitIsACloseBackThroughTodaysOpen() {
        // A call: out on a close at or under the open.
        assertTrue(QuietBreakout.indexExit(1, 25_000.0, 25_000.0)); assertTrue(QuietBreakout.indexExit(1, 25_000.0, 24_999.95))
        assertFalse(QuietBreakout.indexExit(1, 25_000.0, 25_000.05))
        // A put: out on a close at or over it.
        assertTrue(QuietBreakout.indexExit(-1, 25_000.0, 25_000.0)); assertTrue(QuietBreakout.indexExit(-1, 25_000.0, 25_000.05))
        assertFalse(QuietBreakout.indexExit(-1, 25_000.0, 24_999.95))
        // No price: no exit.
        assertFalse(QuietBreakout.indexExit(1, 25_000.0, Double.NaN)); assertFalse(QuietBreakout.indexExit(1, 25_000.0, 0.0))
        assertFalse(QuietBreakout.indexExit(1, Double.NaN, 24_000.0)); assertFalse(QuietBreakout.indexExit(-1, 0.0, 26_000.0))
    }

    @Test fun theIndexExitRowIsTheFirstCloseThroughAfterTheSignalBar() {
        // The call at row 60; row 61 still above; row 62 closes at 24,999 (through 25,000): out after row 62.
        val t = session(px = 25_100.0, closes = mapOf(62 to 24_999.0, 70 to 24_000.0))
        assertEquals(62, QuietBreakout.indexExitRow(1, open, t, 60, 374))
        assertNull(QuietBreakout.indexExitRow(1, open, t, 60, 61), "not finished yet")
        // The signal bar's own close never exits its trade.
        assertNull(QuietBreakout.indexExitRow(1, open, session(px = 25_100.0, closes = mapOf(60 to 24_000.0)), 60, 374))
        // A put held above nothing: the first close at or over the open.
        val p = session(px = 24_900.0, closes = mapOf(65 to 25_000.0))
        assertEquals(65, QuietBreakout.indexExitRow(-1, open, p, 60, 10_000))
        assertNull(QuietBreakout.indexExitRow(-1, open, session(px = 24_900.0), 60, 374))
    }

    @Test fun thePremiumStopIs70PercentOfTheFillOnTheTick() {
        assertEquals(70.0, QuietBreakout.premiumStop(100.0))
        assertEquals(70.2, QuietBreakout.premiumStop(100.3), "70.21 down to the 0.05 tick")
        assertEquals(84.0, QuietBreakout.premiumStop(120.0))
        assertEquals(0.05, QuietBreakout.premiumStop(0.05), "never under one tick")
        assertTrue(QuietBreakout.premiumStopHit(100.0, 70.0)); assertTrue(QuietBreakout.premiumStopHit(100.0, 50.0))
        assertFalse(QuietBreakout.premiumStopHit(100.0, 70.05))
        assertTrue(QuietBreakout.premiumStopHit(100.3, 70.2)); assertFalse(QuietBreakout.premiumStopHit(100.3, 70.25))
        assertFalse(QuietBreakout.premiumStopHit(100.0, null)); assertFalse(QuietBreakout.premiumStopHit(100.0, Double.NaN))
        assertFalse(QuietBreakout.premiumStopHit(100.0, 0.0)); assertFalse(QuietBreakout.premiumStopHit(Double.NaN, 50.0))
        assertFalse(QuietBreakout.premiumStopHit(0.0, 50.0))
    }

    // ---- the contract ---------------------------------------------------------------------------------------------------------

    @Test fun theStrikeIsTheAtmRoundedHalfToEvenAsTheResearch() {
        assertEquals(25_000, QuietBreakout.strike("NIFTY", 25_024.9))
        assertEquals(25_050, QuietBreakout.strike("NIFTY", 25_026.0))
        assertEquals(25_000, QuietBreakout.strike("NIFTY", 25_025.0), "500.5 steps: to the even 500")
        assertEquals(25_100, QuietBreakout.strike("NIFTY", 25_075.0), "501.5 steps: to the even 502")
        assertEquals(82_000, QuietBreakout.strike("SENSEX", 82_050.0), "SENSEX steps 100: 820.5 to 820")
        assertEquals(82_200, QuietBreakout.strike("SENSEX", 82_150.0))
        assertEquals(82_100, QuietBreakout.strike("SENSEX", 82_120.0))
    }

    @Test fun neverOnTheIndexsOwnExpiryDayElseTheNearestExpiry() {
        val next = day.plusDays(2)
        assertTrue(QuietBreakout.expiryDay(day, listOf(day, next)))
        assertNull(QuietBreakout.expiry(day, listOf(day, next)), "its own expiry day: no trade")
        assertFalse(QuietBreakout.expiryDay(day, listOf(next, next.plusDays(7))))
        assertEquals(next, QuietBreakout.expiry(day, listOf(next.plusDays(7), next, day.minusDays(5))))
        assertNull(QuietBreakout.expiry(day, emptyList()))
    }

    // ---- R218's account rules -------------------------------------------------------------------------------------------------

    @Test fun theAccountRulesAreR218s() {
        assertNull(QuietBreakout.accountRefusal(0, null, 0, 0.0, 76))
        assertNull(QuietBreakout.accountRefusal(0, 70, 1, -1_999.0, 76), "one entry, -1,999 and the last exit before the fill")
        assertTrue(QuietBreakout.accountRefusal(1, null, 1, 0.0, 76)!!.contains("still open"), "one at a time across both indices")
        assertTrue(QuietBreakout.accountRefusal(0, 76, 1, 0.0, 76)!!.contains("closed at this minute"))
        assertTrue(QuietBreakout.accountRefusal(0, null, 2, 500.0, 76)!!.contains("2 entries today"))
        val stop = QuietBreakout.accountRefusal(0, null, 1, -2_000.0, 76)!!
        assertTrue(stop.contains("−₹2,000") && stop.contains("no new entry"), stop)
        assertTrue(QuietBreakout.accountRefusal(0, null, 1, -3_456.0, 76)!!.contains("−₹3,456"))
        assertNull(QuietBreakout.accountRefusal(0, null, 1, Double.NaN, 76), "an unknown result is never a stop")
        // The research's order: the day's count first.
        assertTrue(QuietBreakout.accountRefusal(1, 76, 2, -5_000.0, 76)!!.contains("2 entries today"))
    }
}
