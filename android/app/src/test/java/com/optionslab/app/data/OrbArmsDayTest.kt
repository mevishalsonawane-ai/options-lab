package com.optionslab.app.data

import com.optionslab.app.testing.AutomationSupport
import com.optionslab.app.testing.FakeUpstox
import com.optionslab.app.testing.ManagerShadow
import com.optionslab.app.testing.NetworkGuard
import com.optionslab.app.testing.RobolectricTest
import com.optionslab.app.testing.TradeFixtures
import com.optionslab.engine.IST
import com.optionslab.engine.Right
import com.optionslab.engine.Upstox
import com.optionslab.engine.orb.OrbRules
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.robolectric.annotation.ConscryptMode
import java.time.Clock
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime

/**
 * The ORB arm's whole minute cycle on the PAPER account: [OrbArms.tick] over a synthetic BANKNIFTY day
 * ([OrbArms.testIndexBars]), on a clock the test steps minute by minute ([OrbArms.testNow] and
 * [Market.testClock]), with option prices from the fake Upstox feed so the paper account really fills.
 *
 * The day: 1-minute bars from 09:15; the opening range 09:15-10:04 is 53,800-54,000; inside it until 10:29;
 * from 10:30 the index trades at 54,150, above the range, for the rest of the day. So the 10:30 bar is the
 * break, decided at 10:35. Normal minute passes, slow passes and the app being away all take the break;
 * arming while it is already under way waits one bar; stopped for today enters nothing.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class OrbArmsDayTest : RobolectricTest() {
    @get:org.junit.Rule val watchdog = com.optionslab.app.testing.AutomationWatchdog()
    private lateinit var upstox: FakeUpstox
    private lateinit var day: LocalDate
    private var strike = 0
    private val ceKey = "NSE_FO|ORBDAYCE"
    private val peKey = "NSE_FO|ORBDAYPE"

    /** The opening range's swing, one value a minute from 09:15 (high 54,000, low 53,800; 53,900 at 09:24). */
    private val swing = listOf(53_900.0, 53_950.0, 54_000.0, 53_950.0, 53_900.0, 53_850.0, 53_800.0, 53_850.0, 53_900.0, 53_900.0)

    /** A failed-break day for ORB Sweep: no break, but at 10:31 a wick to 54,060 that closes back at 53,950. */
    private var sweepDay = false

    /** The 10:05 bar dips to 53,700 (after the 09:15-10:00 range): inside a longer opening range only (review G2-7). */
    private var lateDip = false

    /** A failed-break day that then breaks above the range for good from this minute of day (null: never). */
    private var breakAt: Int? = null

    /** The index at the minute of day [m] (minutes since midnight). */
    private fun price(m: Int): Double = when {
        m < 10 * 60 + 5 -> swing[(m - (9 * 60 + 15)) % swing.size]
        m < 10 * 60 + 30 -> if (lateDip && m >= 10 * 60 + 5 && m < 10 * 60 + 10) 53_700.0 else 53_950.0
        sweepDay && breakAt.let { it == null || m < it } -> 53_950.0
        else -> 54_150.0
    }

    /** The minute's high: the price, except the sweep day's 10:31 wick above the range high. */
    private fun high(m: Int): Double = if (sweepDay && m == 10 * 60 + 31) 54_060.0 else price(m)

    /** The day's 1-minute bars the feed has at [t]: every minute that has finished by then. */
    private fun feed(t: LocalDateTime): List<Upstox.Bar> = (9 * 60 + 15 until 15 * 60 + 30)
        .map { day.atTime(it / 60, it % 60) }
        .filter { !it.plusMinutes(1).isAfter(t) }
        .map { start -> val p = price(start.hour * 60 + start.minute)
            Upstox.Bar(start.atZone(IST).toEpochSecond(), p, high(start.hour * 60 + start.minute), p, p, 1000, 0) }

    @Before fun up() {
        upstox = FakeUpstox()                               // (clears Market.testClock: set it after)
        TradeFixtures.paperSettings()
        AutomationSupport.clearAlerts()
        day = AutomationSupport.tradingDayAt(9, 50).toLocalDate()
        at(LocalTime.of(9, 50))
        strike = OrbRules.atmStrike(price(9 * 60 + 24))     // the 09:20 bar's close
        val expiry = day.plusDays(7)
        AutomationSupport.contracts(context, listOf(
            Upstox.Contract("BANKNIFTY", expiry, strike.toDouble(), Right.CE, 30, ceKey, "BANKNIFTY-ORB-${strike}CE"),
            Upstox.Contract("BANKNIFTY", expiry, strike.toDouble(), Right.PE, 30, peKey, "BANKNIFTY-ORB-${strike}PE")))
        upstox.price(ceKey, 300.0)
        upstox.price(peKey, 280.0)
        OrbArms.testIndexBars = { t -> feed(t) }
    }

    @After fun down() {
        com.optionslab.ira.ArmExits.clear()
        AutomationSupport.realClocks()
        Market.testClock = null
        upstox.close()
        assertEquals("no test may reach the internet", emptyList<String>(), NetworkGuard.blocked.toList())
    }

    // ---- the clock and the passes -------------------------------------------------------------------

    private fun at(t: LocalTime) {
        val z = day.atTime(t).atZone(IST)
        OrbArms.testNow = z
        Market.testClock = Clock.fixed(z.toInstant(), IST)
    }

    /** One pass of the market watch at [t]. */
    /** [looks]: the trade manager takes a look after each pass (the SHADOW re-runs, [ManagerShadow.rerun]). */
    private var looks = false

    private fun tick(t: LocalTime) { at(t); runBlocking { OrbArms.tick() }; if (looks) ManagerShadow.look() }

    /** A pass every [every] minutes from [from] to [until], both included when on the step. */
    private fun passes(from: LocalTime, until: LocalTime, every: Long = 1) {
        var t = from
        while (!t.isAfter(until)) { tick(t); t = t.plusMinutes(every) }
    }

    private fun armOrb(t: LocalTime) {
        at(t)
        val msg = runBlocking { OrbArms.setArmed("orb", true, automatic = true) }
        assertTrue(msg, msg.startsWith("ORB armed on paper, fully automatic"))
    }

    private fun arm(source: String = "orb") = runBlocking { OrbArms.view() }.arms.single { it.arm.source == source }
    private fun ceSymbol() = runBlocking { OrbArms.view() }.legs!!.ce.symbol

    /** Exactly one paper BUY of the day's CE, filled, with its resting stop 40 below the fill; the arm holds it. */
    private fun assertOneCeBuy(signalBar: LocalTime, entryTime: LocalTime) {
        val sym = ceSymbol()
        val view = runBlocking { OrbArms.view() }
        assertEquals(strike, view.legs!!.strike)
        assertEquals(54_000.0 to 53_800.0, view.range)
        val a = arm()
        val p = a.today.single()
        assertTrue(p.open)
        assertEquals("CE", p.right); assertEquals(sym, p.symbol); assertEquals(30, p.qty)
        assertTrue("premium ${p.entry} above 40", p.entry > 40.0)
        assertEquals("300 plus the 0.16% half-spread, up to the tick", 300.5, p.entry, 0.06)
        assertEquals(day.atTime(signalBar), p.signalBar)
        assertEquals(day.atTime(entryTime), p.entryTime)
        assertEquals(OrbRules.stopTrigger(p.entry), p.stopTrigger)
        // "entered" on the pass that bought, "holding" from the next pass on.
        assertTrue(a.status, a.status == "entered" || a.status == "holding")

        val orders = Paper.state.orders
        val buys = orders.filter { it.action == "BUY" }
        assertEquals("one paper buy, never two", 1, buys.size)
        assertEquals(sym, buys.single().symbol); assertEquals("complete", buys.single().status); assertEquals(p.entryOrderId, buys.single().orderId)
        val stop = orders.single { it.action == "SELL" }
        assertEquals(p.stopOrderId, stop.orderId); assertEquals("trigger pending", stop.status)
        assertEquals(30, Paper.state.positions.filter { it.symbol == sym && it.product == "MIS" }.sumOf { it.quantity })
        assertTrue("nothing bought on the PE", orders.none { it.symbol.endsWith("PE") })
    }

    private fun assertNothingBought() {
        assertTrue(arm().today.isEmpty())
        assertTrue("no paper order", Paper.state.orders.isEmpty())
    }

    // ---- the day ------------------------------------------------------------------------------------

    /**
     * 20 Oct, review: the ORB pass's own "index" stream set replaced the one the stream starts with, so with no arm armed
     * NIFTY, BANKNIFTY and VIX were dropped from the stream (and with one armed, the other two). Now they always stay.
     */
    /**
     * 2 Dec 2026 (Boss's diagnostics: every Liquidity line showed "range 55279.0-55630.4 · bar 11:10 close 63433.5" - an ORB range of an
     * older day, BANKNIFTY at about 63,400): a diagnostics line shows the ORB family's range only when it was set today, never on a
     * Liquidity or Hero book's line.
     */
    @Test fun theDiagnosticsShowOnlyTodaysRangeAndOnlyOnTheOrbFamilysLines() {
        val today = LocalDate.of(2026, 12, 2)
        val r = 55_630.4 to 55_279.0
        assertEquals(r, OrbArms.diagRange(r, today, orbFamily = true, day = today))
        assertNull("a range from an older day", OrbArms.diagRange(r, today.minusDays(5), orbFamily = true, day = today))
        assertNull("a range with no day", OrbArms.diagRange(r, null, orbFamily = true, day = today))
        assertNull("a Liquidity or Hero book's line", OrbArms.diagRange(r, today, orbFamily = false, day = today))
        assertNull("none set", OrbArms.diagRange(null, today, orbFamily = true, day = today))
    }

    @Test fun thePassNeverDropsTheStreamsIndices() {
        tick(LocalTime.of(9, 50))
        assertTrue("nothing armed: ${KiteStream.followed()}", KiteStream.followed().containsAll(KiteStream.INDEX_TOKENS))
        armOrb(LocalTime.of(9, 51))
        tick(LocalTime.of(9, 51))
        val bank = Broker.tokenOf(Broker.indexKey("BANKNIFTY")!!)!!
        assertTrue("armed on BANKNIFTY: ${KiteStream.followed()}", bank in KiteStream.followed())
        assertTrue("and the rest kept: ${KiteStream.followed()}", KiteStream.followed().containsAll(KiteStream.INDEX_TOKENS))
        runBlocking { OrbArms.setArmed("orb", false, automatic = true) }
        tick(LocalTime.of(9, 52))
        assertTrue("disarmed again: ${KiteStream.followed()}", KiteStream.followed().containsAll(KiteStream.INDEX_TOKENS))
    }

    @Test fun armedBeforeTenAndTickedEveryMinuteBuysTheCallOnTheBreak() {
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 34))
        assertNothingBought()
        assertEquals("inside_range", arm().status)
        tick(LocalTime.of(10, 35))                                  // the 10:30 bar closed above 54,000
        assertOneCeBuy(signalBar = LocalTime.of(10, 30), entryTime = LocalTime.of(10, 35))
        // 16 Oct: the position popup's Exits line is the arm's own resting stop and its 15:10 exit.
        val held = arm().today.single()
        val exits = com.optionslab.ira.ArmExits.line(false, held.symbol)!!
        assertTrue(exits, exits.startsWith("stop %.2f".format(java.util.Locale.ENGLISH, held.stopTrigger!!)) && "time 15:10" in exits)
        passes(LocalTime.of(10, 36), LocalTime.of(11, 30))
        assertOneCeBuy(signalBar = LocalTime.of(10, 30), entryTime = LocalTime.of(10, 35))
    }

    @Test fun slowPassesEvery12MinutesStillTakeTheBreak() {
        armOrb(LocalTime.of(9, 53))
        // 09:53, 10:05, 10:17, 10:29, 10:41: the first pass after the break sees the 10:35 bar, the 10:30 break already under way.
        passes(LocalTime.of(9, 53), LocalTime.of(10, 29), every = 12)
        assertNothingBought()
        tick(LocalTime.of(10, 41))
        assertOneCeBuy(signalBar = LocalTime.of(10, 35), entryTime = LocalTime.of(10, 41))
        passes(LocalTime.of(10, 53), LocalTime.of(11, 53), every = 12)
        assertOneCeBuy(signalBar = LocalTime.of(10, 35), entryTime = LocalTime.of(10, 41))
    }

    @Test fun theAppAwayForHalfAnHourAcrossTheBreakCatchesUp() {
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 25))
        // No pass from 10:26 to 10:55 (the phone killed the app); the break came at 10:30 and holds.
        tick(LocalTime.of(10, 56))
        assertOneCeBuy(signalBar = LocalTime.of(10, 50), entryTime = LocalTime.of(10, 56))
    }

    @Test fun armedWhileTheBreakIsUnderWayWaitsOneBarThenEnters() {
        armOrb(LocalTime.of(10, 40))
        tick(LocalTime.of(10, 40))                                  // the 10:35 bar continues the 10:30 break: not chased
        assertEquals("waiting_for_fresh_break_after_pause", arm().status)
        assertNothingBought()
        passes(LocalTime.of(10, 41), LocalTime.of(10, 44))
        assertNothingBought()
        tick(LocalTime.of(10, 45))                                  // the next bar out of the range is taken
        assertOneCeBuy(signalBar = LocalTime.of(10, 40), entryTime = LocalTime.of(10, 45))
    }

    @Test fun stoppedForTodayDuringTheBreakEntersNothing() {
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 20))
        at(LocalTime.of(10, 21))
        runBlocking { Strategies.stopForToday(stopRunning = false, compromised = false) }
        passes(LocalTime.of(10, 21), LocalTime.of(10, 50))
        assertEquals("stopped_for_today", arm().status)
        assertNothingBought()
        assertNull(arm().open)
        assertNotNull("the day's range was still read", runBlocking { OrbArms.view() }.range)
        // Started again after the stop: that was a real pause, so the bar under way is not chased; the next one is taken.
        runBlocking { Strategies.startAgain() }
        passes(LocalTime.of(10, 51), LocalTime.of(10, 54))
        assertEquals("waiting_for_fresh_break_after_pause", arm().status)
        assertNothingBought()
        tick(LocalTime.of(10, 55))
        assertOneCeBuy(signalBar = LocalTime.of(10, 50), entryTime = LocalTime.of(10, 55))
    }

    // ---- expiry day -----------------------------------------------------------------------------------

    @Test fun onAnExpiryDayTheOrbBuysTheOptionExpiringToday() {
        // Today's contracts and next month's are both listed: the ORB family takes today's (the owner's choice).
        AutomationSupport.contracts(context, listOf(
            Upstox.Contract("BANKNIFTY", day, strike.toDouble(), Right.CE, 30, "NSE_FO|ORBTODAYCE", "BANKNIFTY-ORB-TODAY-${strike}CE"),
            Upstox.Contract("BANKNIFTY", day, strike.toDouble(), Right.PE, 30, "NSE_FO|ORBTODAYPE", "BANKNIFTY-ORB-TODAY-${strike}PE"),
            Upstox.Contract("BANKNIFTY", day.plusDays(28), strike.toDouble(), Right.CE, 30, ceKey, "BANKNIFTY-ORB-NEXT-${strike}CE"),
            Upstox.Contract("BANKNIFTY", day.plusDays(28), strike.toDouble(), Right.PE, 30, peKey, "BANKNIFTY-ORB-NEXT-${strike}PE")))
        upstox.price("NSE_FO|ORBTODAYCE", 120.0)
        upstox.price("NSE_FO|ORBTODAYPE", 110.0)
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 35))
        val legs = runBlocking { OrbArms.view() }.legs!!
        assertEquals("today's expiry", day, legs.expiry)
        val p = arm().open!!
        assertEquals(legs.ce.symbol, p.symbol)
        assertEquals("120 plus the 0.16% half-spread, up to the tick", 120.2, p.entry, 0.06)
    }

    // ---- the profit lock (25 / 50 / 75 % of the target) ------------------------------------------------

    @Test fun aTradeThatGotAQuarterOfTheWayIsSoldAtThePricePaidNotTheFullStop() {
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 35))
        val p = arm().open!!
        assertTrue("entered under the ladder", p.ladder)
        upstox.price(ceKey, p.entry + 12)                           // +12: past 25% of the +40 target
        passes(LocalTime.of(10, 36), LocalTime.of(10, 37))
        assertTrue("still held while it runs", arm().open != null)
        assertEquals(p.entry + 12, arm().open!!.peak!!, 0.5)
        upstox.price(ceKey, p.entry - 1)                            // back under the price paid
        tick(LocalTime.of(10, 38))
        val closed = arm().today.single()
        assertEquals("profit_lock", closed.why)
        assertEquals(p.entry - 1, closed.exit!!, 0.6)                        // less the half-spread, on the tick
        assertTrue("the resting -40 stop came out of the book",
            Paper.state.orders.none { it.orderId == p.stopOrderId && it.status == "trigger pending" })
    }

    @Test fun theBreakevenRungCoversTheChargesSoAPointAboveThePricePaidIsSold() {
        // Boss's 06 Oct: a lock exit at +0.5 was a loss after ~Rs 70 of charges. The rung now sits at entry + charges.
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 35))
        val p = arm().open!!
        val cost = com.optionslab.engine.orb.ProfitLock.roundTripPerUnit(p.entry, p.qty)
        assertTrue("about 2 points a unit for one lot: $cost", cost > 1.0 && cost < 4.0)
        upstox.price(ceKey, p.entry + 12)                           // past 25% of the +40 target
        tick(LocalTime.of(10, 36))
        upstox.price(ceKey, p.entry + cost + 1)                     // above the after-charges breakeven: held
        tick(LocalTime.of(10, 37))
        assertTrue("held above entry + charges", arm().open != null)
        upstox.price(ceKey, p.entry + 0.5)                          // the old rung (the price paid) would have held this
        tick(LocalTime.of(10, 38))
        val closed = arm().today.single()
        assertEquals("profit_lock", closed.why)
        // The lock moved the resting stop up (07 Oct, F1) to breakeven after charges on the tick - never down.
        assertEquals(com.optionslab.engine.orb.ProfitLock.onTick(p.entry + cost), closed.stopTrigger!!, 1e-9)
        assertTrue("moved up from the -40", closed.stopTrigger!! > p.stopTrigger!!)
    }

    @Test fun threeQuartersOfTheWayLocksHalfTheTarget() {
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 35))
        val p = arm().open!!
        upstox.price(ceKey, p.entry + 31)                           // +31: past 75%, so +20 is locked
        tick(LocalTime.of(10, 36))
        upstox.price(ceKey, p.entry + 22)                           // above the lock: held
        tick(LocalTime.of(10, 37))
        assertTrue(arm().open != null)
        upstox.price(ceKey, p.entry + 19)                           // under +20: sold
        tick(LocalTime.of(10, 38))
        val closed = arm().today.single()
        assertEquals("profit_lock", closed.why)
        assertTrue("sold with a profit, not at the -40 stop", closed.exit!! > p.entry + 15)
    }

    @Test fun reachingARungMovesTheRestingPaperStopUpAndNeverDown() {
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 35))
        val p = arm().open!!
        val stopId = p.stopOrderId!!
        fun resting() = Paper.state.orders.single { it.orderId == stopId }
        upstox.price(ceKey, p.entry + 22)                           // +22: past 50%, so +10 is locked
        tick(LocalTime.of(10, 36))
        assertEquals("the same stop order, modified (not cancelled)", "trigger pending", resting().status)
        assertEquals(p.entry + 10, resting().triggerPrice!!.toDouble(), 0.051)
        assertEquals(resting().triggerPrice!!.toDouble(), arm().open!!.stopTrigger!!, 1e-9)
        upstox.price(ceKey, p.entry + 14)                           // above the lock, below the best: the stop stays where it is
        tick(LocalTime.of(10, 37))
        assertEquals(p.entry + 10, resting().triggerPrice!!.toDouble(), 0.051)
        assertTrue(arm().open != null)
    }

    // ---- 22 Oct (R100 audit C): a restart mid-trade - the lock counts the high the stream never saw -----------------------

    /** The open position's contract streams from now on (a new process's stream: only the ticks from now), at [last]. */
    private fun streamsNow(symbol: String, last: Double): Long {
        val token = 55_000_001L
        Paper.tokenForTest(symbol, token)
        KiteStream.feedForTest(listOf(com.optionslab.engine.KiteTicks.Tick(token, last, exchangeTime = System.currentTimeMillis() / 1000)))
        return token
    }

    private fun ceReads() = upstox.requests.count { it.contains("ORBDAYCE") }

    @Test fun afterARestartMidTradeTheLockCountsTheSpikeInTheGapOnce() {
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 35))
        val p = arm().open!!
        val be = com.optionslab.engine.orb.ProfitLock.onTick(p.entry + com.optionslab.engine.orb.ProfitLock.roundTripPerUnit(p.entry, p.qty))
        // 10:36-10:44 the phone was off: the option spiked to +15 at 10:40 (past a quarter of the +40 target) and is +6 now.
        upstox.minutes[ceKey] = listOf(FakeUpstox.Candle(LocalTime.of(10, 40), p.entry + 1, p.entry + 15, p.entry, p.entry + 6))
        try {
            OrbArms.forgetMemoryForTest(); Paper.forgetCandlesForTest()          // a new process
            streamsNow(p.symbol, p.entry + 6)
            tick(LocalTime.of(10, 45))
            val held = arm().open!!
            assertEquals("the gap's high counts", p.entry + 15, held.peak!!, 1e-6)
            assertEquals("the resting stop moved up to breakeven after charges", be, held.stopTrigger!!, 1e-9)
            // Read once: the next looks trust the stream again (no candle read every 15 s).
            val reads = ceReads()
            streamsNow(p.symbol, p.entry + 7)
            tick(LocalTime.of(10, 46))
            assertEquals(reads, ceReads())
            assertTrue("held above the lock", arm().open != null)
        } finally {
            Paper.tokenForTest(p.symbol, null); KiteStream.resetForTest()
        }
    }

    @Test fun theStreamsFastLookNeverReadsTheGapItLeavesItForTheRegularPass() {
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 35))
        val p = arm().open!!
        upstox.minutes[ceKey] = listOf(FakeUpstox.Candle(LocalTime.of(10, 40), p.entry + 1, p.entry + 15, p.entry, p.entry + 6))
        try {
            OrbArms.forgetMemoryForTest(); Paper.forgetCandlesForTest()
            streamsNow(p.symbol, p.entry + 6)
            at(LocalTime.of(10, 45))
            val reads = ceReads()
            runBlocking { OrbArms.priceCheckOnly(fast = true, stream = true) }
            assertEquals("no network on the fast look", reads, ceReads())
            assertTrue("the gap's high not counted yet", (arm().open!!.peak ?: p.entry) < p.entry + 15 - 1e-6)
            tick(LocalTime.of(10, 45))                                              // the regular pass reads it
            assertEquals(p.entry + 15, arm().open!!.peak!!, 1e-6)
        } finally {
            Paper.tokenForTest(p.symbol, null); KiteStream.resetForTest()
        }
    }

    @Test fun aSpikeInsideAMinuteEarnsTheRungFromItsHighAndThePaperStopFillsAtTheLock() {
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 35))
        val p = arm().open!!
        val be = com.optionslab.engine.orb.ProfitLock.onTick(p.entry + com.optionslab.engine.orb.ProfitLock.roundTripPerUnit(p.entry, p.qty))
        // 10:36: the option spiked to +15 inside the minute and closed at +6. The old sampled close never earned the first rung.
        val spike = FakeUpstox.Candle(LocalTime.of(10, 36), p.entry + 1, p.entry + 15, p.entry, p.entry + 6)
        upstox.minutes[ceKey] = listOf(spike)
        tick(LocalTime.of(10, 37))
        val held = arm().open!!
        assertEquals("the best price is the minute's high", p.entry + 15, held.peak!!, 1e-6)
        assertEquals("the resting stop moved up to breakeven after charges", be, held.stopTrigger!!, 1e-9)
        val so = Paper.state.orders.single { it.orderId == p.stopOrderId }
        assertEquals("trigger pending", so.status)
        assertEquals(be, so.triggerPrice!!.toDouble(), 1e-9)
        // 10:38 opened at +4 and traded down to -3 before the next look: the paper book fills the stop at its trigger, as an
        // SL-M at the exchange would (less the 0.16% half-spread, more than the 10 bps stop slip, down to the tick), not at the price the next look sees.
        upstox.minutes[ceKey] = listOf(spike, FakeUpstox.Candle(LocalTime.of(10, 38), p.entry + 4, p.entry + 4, p.entry - 3, p.entry - 2))
        at(LocalTime.of(10, 39))
        runBlocking { Paper.tick() }
        tick(LocalTime.of(10, 39))
        val closed = arm().today.single()
        assertEquals("profit_lock", closed.why)
        assertEquals(be * (1 - 0.0016), closed.exit!!, 0.051)
        assertTrue("sold at the lock, not at the -2 close", closed.exit!! > p.entry)
    }

    @Test fun belowTheFirstRungTheTradeKeepsItsUsualStop() {
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 35))
        val p = arm().open!!
        upstox.price(ceKey, p.entry + 8)                            // only +8 (20%): nothing locked
        tick(LocalTime.of(10, 36))
        upstox.price(ceKey, p.entry - 10)
        passes(LocalTime.of(10, 37), LocalTime.of(10, 40))
        assertTrue("held: -10 is above the -40 stop", arm().open != null)
    }

    // ---- ORB Sweep (paper only) ----------------------------------------------------------------------

    @Test fun orbSweepFadesAFailedBreakOfTheRangeOnPaper() {
        sweepDay = true
        at(LocalTime.of(9, 50))
        val msg = runBlocking { OrbArms.setArmed("orb_sweep", true, automatic = true) }
        assertTrue(msg, msg.startsWith("ORB Sweep armed on paper (its live trade at Zerodha follows only by its own \"Trade live\" switch, in Live with AI trades on)"))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 34))
        assertTrue("no sweep before the 10:30 bar closes", arm("orb_sweep").today.isEmpty())
        passes(LocalTime.of(10, 35), LocalTime.of(10, 40))
        // The 10:30 bar went above 54,000 and closed back at 53,950: the break failed, so the PUT is bought.
        val p = arm("orb_sweep").today.single()
        assertTrue(p.open)
        assertEquals("PE", p.right); assertEquals(30, p.qty); assertTrue("paper, never live", !p.live)
        assertEquals(day.atTime(10, 30), p.signalBar)
        assertTrue("the ORB itself stays off", arm("orb").today.isEmpty())
    }

    /**
     * 18 Oct (review D8): ORB Sweep's paper trades reach the live path ([ArmLive]). Its paper buy is told with its own key, its
     * reference, its quantity and its -40 stop; once its +80 target sells it on paper, the ORB book it registered shows that
     * trade at quantity 0, so its live copy is sold too.
     */
    @Test fun orbSweepsPaperTradeAndItsExitReachTheLivePath() {
        val heard = java.util.Collections.synchronizedList(ArrayList<String>())
        ArmLive.testHeard = heard
        sweepDay = true
        at(LocalTime.of(9, 50))
        runBlocking { OrbArms.setArmed("orb_sweep", true, automatic = true) }
        passes(LocalTime.of(9, 50), LocalTime.of(10, 40))
        val p = arm("orb_sweep").open!!
        assertEquals("PE", p.right); assertEquals(30, p.qty)
        val key = com.optionslab.engine.orb.SweepRules.ARM.source
        assertEquals(key, p.arm)
        val ref = "orb:${p.arm}:${p.entryOrderId ?: p.entryTime}"
        val entered = synchronized(heard) { heard.filter { it.startsWith("entered|") } }
        assertEquals("one paper buy told, with the arm's own key, its reference, quantity and stop",
            listOf("entered|$key|$ref|30|${p.stopTrigger}"), entered)
        assertEquals(OrbRules.stopTrigger(p.entry), p.stopTrigger)
        assertEquals("open: held at its quantity", 30,
            ArmLive.legsForTest(com.optionslab.engine.orb.LiveMirror.ORB)!!.single { it.ref == ref }.qty)

        upstox.price(peKey, p.entry + 90)                           // past the +80 target
        tick(LocalTime.of(10, 41))
        val closed = arm("orb_sweep").today.single()
        assertFalse("sold on paper", closed.open)
        val legs = ArmLive.legsForTest(com.optionslab.engine.orb.LiveMirror.ORB)!!
        val leg = legs.single { it.ref == ref }
        assertEquals(key, leg.key)
        assertTrue("closed: told by a closed line or by quantity 0 in its book",
            synchronized(heard) { heard.any { it.startsWith("closed|$ref|") } } || leg.qty == 0)
        assertEquals(0, leg.qty)
    }

    // ---- one index, one side (Boss's 06 Oct rule) -----------------------------------------------------

    @Test fun theOrbNeverBuysACallWhileOrbSweepHoldsAPutOnTheSameIndex() {
        // 06 Oct: ORB Sweep bought a BankNifty put, then ORB a call five minutes later. Now the call is refused.
        sweepDay = true; breakAt = 10 * 60 + 45                    // the 10:30 failed break, then a real break from 10:45
        at(LocalTime.of(9, 50))
        runBlocking { OrbArms.setArmed("orb_sweep", true, automatic = true) }
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 40))
        val put = arm("orb_sweep").open!!
        assertEquals("PE", put.right)
        passes(LocalTime.of(10, 41), LocalTime.of(10, 55))         // the 10:45 bar closed above the range: ORB wants the call
        assertTrue("ORB bought nothing", arm("orb").today.isEmpty())
        assertTrue(arm("orb").status, arm("orb").status.startsWith("opposite_position_open: ORB Sweep holds ${put.symbol}"))
        assertTrue("no call was ordered", Paper.state.orders.none { it.symbol.endsWith("CE") })
        assertTrue(OrbArms.describe(arm("orb").status), OrbArms.describe(arm("orb").status).contains("the other way on this index"))
    }

    @Test fun twoArmsNeverHoldTheSameSideOfOneIndexAtOnce() {
        // The 10:30 failed break is a signal for ORB Sweep and for Range Fade alike: the first buys the put, the second is refused.
        sweepDay = true
        at(LocalTime.of(9, 50))
        runBlocking { OrbArms.setArmed("orb_sweep", true, automatic = true); OrbArms.setArmed("range_fade", true, automatic = true) }
        passes(LocalTime.of(9, 50), LocalTime.of(10, 39))                  // (the 10:35 bar, decided at 10:40, is not a signal)
        val put = arm("orb_sweep").today.single()
        assertEquals("PE", put.right)
        assertTrue("Range Fade bought nothing", arm("range_fade").today.isEmpty())
        assertTrue(arm("range_fade").status, arm("range_fade").status.startsWith("same_side_already_held: ORB Sweep holds ${put.symbol}"))
        assertEquals("one paper buy", 1, Paper.state.orders.count { it.action == "BUY" })
    }

    @Test fun theOrbWaitsWhileLiquidityHoldsBankNiftyAndSaysLiquidityHasPriority() {
        // Boss's 07 Oct decision (research/HUNT_H21.md): Liquidity 15+5 holds a BankNifty call from 09:40; the 10:30 break is
        // ORB's call, refused while Liquidity holds the index - the old arms keep the guard, Liquidity goes first.
        OrbArms.testHistoryBars = { emptyList() }
        val t = day.atTime(9, 40)
        AutomationSupport.orbState(context, org.json.JSONObject()
            .put("positions", org.json.JSONArray().put(org.json.JSONObject().put("arm", "liquidity5")
                .put("symbol", "BANKNIFTY-LIQ-53000CE").put("right", "CE").put("qty", 30).put("entry", 250.0)
                .put("entryTime", t.toString()).put("signalBar", t.minusMinutes(5).toString()).put("level", 53_000.0))))
        armOrb(LocalTime.of(9, 50))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 40))
        assertTrue("ORB bought nothing", arm("orb").today.isEmpty())
        val s = arm("orb").status
        assertTrue(s, s.startsWith("same_side_already_held: Liquidity 5m holds BANKNIFTY-LIQ-53000CE; Liquidity has priority over ORB arms"))
        assertTrue(OrbArms.describe(s), OrbArms.describe(s).endsWith("Liquidity has priority over ORB arms."))
        assertTrue("no paper buy", Paper.state.orders.none { it.action == "BUY" })
    }

    // ---- the one-time switch-off (Boss's choice, 06 Oct) ------------------------------------------------

    @Test fun aBookFromBeforeThe6thRunsEveryChangeOnceAndEndsWithTheFourParked() {
        val books = listOf("orb_sweep", "range_fade", "liquidity15", "liquidity5", "orb")
        fun flags(v: Boolean) = org.json.JSONObject().apply { books.forEach { put(it, v) } }
        val t = day.atTime(9, 50)
        // Saved before both 06 Oct updates: no one-time change marked; Range Fade holds a put.
        AutomationSupport.orbState(context, org.json.JSONObject().put("migrated", org.json.JSONArray())
            .put("armed", flags(true)).put("auto", flags(true)).put("liveOk", flags(false))
            .put("positions", org.json.JSONArray().put(org.json.JSONObject().put("arm", "range_fade")
                .put("symbol", "BANKNIFTY-ORB-${strike}PE").put("right", "PE").put("qty", 30).put("entry", 280.0)
                .put("entryTime", t.minusMinutes(5).toString()).put("signalBar", t.minusMinutes(10).toString()))))
        at(LocalTime.of(9, 50))
        val v = runBlocking { OrbArms.view() }
        // The 06 Oct switch-off and retirement took ORB Sweep, Range Fade and ORB off; Boss's 07 Oct un-retirement then switched
        // all four back on - automatic, on paper only, never cleared for Zerodha - and Boss's 13 Oct choice parked them again.
        for (src in listOf("orb", "orb_fresh", "range_fade")) {
            val a = v.arms.single { it.arm.source == src }
            assertTrue("$src parked on 13 Oct", !a.armed && a.bossParked)
            assertTrue("$src paper only", !a.liveOk)
            assertEquals(com.optionslab.engine.orb.FamilyPark.PARKED, a.status)
            assertEquals("its record, as information", src, a.record!!.arm.source)
        }
        // ... and the 9 Oct parking (Boss's OK) then switched ORB Sweep off again, once, on paper terms.
        val sweep = v.arms.single { it.arm.source == "orb_sweep" }
        assertTrue("ORB Sweep parked", !sweep.armed && !sweep.liveOk)
        assertEquals(com.optionslab.engine.orb.ParkedArms.PARKED, sweep.status)
        assertEquals(listOf("FINNIFTY"), v.arms.single { it.arm.source == "liquidity" }.parked)
        val log = Diag.lines()
        assertTrue(log.toString(), log.any { it.contains("Range Fade: ${OrbArms.SWITCHED_OFF}") })
        assertTrue(log.toString(), log.any { it.contains("ORB: switched off: lost on 6 years of real data (Boss's choice 06 Oct)") })
        assertTrue(log.toString(), log.any { it.contains("ORB: switched back on, paper only (Boss un-retired it 07 Oct 2026)") })
        assertTrue(log.toString(), log.any { it.contains("Range Fade: ${com.optionslab.engine.orb.FamilyPark.PARKED}; its open position is still managed to its exit") })
        assertTrue(v.arms.single { it.arm.source == "orb_sweep" }.bossParked)
        // ... and the retirement switched Liquidity 15+5 back on, on paper only (the 13 Oct park leaves it alone).
        val liq = v.arms.single { it.arm.source == "liquidity" }
        assertTrue("both liquidity books back on", liq.armed)
        // In Paper it would not trade live now (15 Nov: the row's liveOk is "would trade live now"); the 15 Nov update then cleared the
        // books that were on for Zerodha, once, by Boss's request (they trade live only when the app is in Live).
        assertTrue("in Paper: not live now", !liq.liveOk)
        assertTrue(runBlocking { OrbArms.liquidityLiveCleared() }.let { c -> c.getValue("liquidity15") && c.getValue("liquidity5") })
        assertNull("Liquidity has no record line", liq.record)
        assertTrue(liq.status, liq.status.contains("switched back on, paper only (Boss's choice 06 Oct)"))
        assertNotNull("Range Fade's open put is kept, managed to its exit", v.arms.single { it.arm.source == "range_fade" }.open)
        // Boss switches ORB Sweep off (it already is) and ORB back on: no change runs a second time, even after a restart.
        runBlocking { OrbArms.setArmed("orb_sweep", false, automatic = true); OrbArms.setArmed("orb", true, automatic = true) }
        AutomationSupport.reloadFromDisk(OrbArms)
        assertTrue("never switched on twice", !arm("orb_sweep").armed)
        assertTrue("never parked twice", arm("orb").armed)
        assertTrue(arm("liquidity").armed)
    }

    // ---- the retirement (06 Oct) and the un-retirement (Boss's explicit choice, 07 Oct) ---------------------

    /** The book as the first 06 Oct update left it: its switch-off done, ORB and ORB Fresh armed, ORB holding a call. */
    private fun savedAfterTheFirstUpdate(extra: (org.json.JSONObject) -> Unit = {}) {
        val t = day.atTime(9, 50)
        fun flags(on: Boolean, vararg src: String) = org.json.JSONObject().apply { src.forEach { put(it, on) } }
        val o = org.json.JSONObject()
            .put("armed", flags(true, "orb", "orb_fresh").put("liquidity15", false).put("liquidity5", false).put("liquidity30_fin", false).put("liquidity5_fin", false))
            .put("auto", flags(true, "orb", "orb_fresh")).put("liveOk", flags(true, "orb"))
            .put("status", org.json.JSONObject().put("liquidity5", OrbArms.SWITCHED_OFF))
            // (13 Oct's park marked done: these tests are about the 06 and 07 Oct changes alone; the chain from an empty
            // list is aBookFromBeforeThe6thRunsEveryChangeOnceAndEndsWithTheFourParked.)
            .put("migrated", org.json.JSONArray().put(OrbArms.OFF_LOSERS).put(com.optionslab.engine.orb.FamilyPark.MIGRATION))
            .put("positions", org.json.JSONArray().put(org.json.JSONObject().put("arm", "orb")
                .put("symbol", "BANKNIFTY-ORB-${strike}CE").put("right", "CE").put("qty", 30).put("entry", 300.0)
                .put("entryTime", t.minusMinutes(5).toString()).put("signalBar", t.minusMinutes(10).toString())))
        extra(o)
        AutomationSupport.orbState(context, o)
    }

    @Test fun theRetirementThenTheUnretirementLeaveTheFourOnPaperOnlyAndLiquidityBackOnOnce() {
        savedAfterTheFirstUpdate()
        at(LocalTime.of(9, 50))
        val v = runBlocking { OrbArms.view() }
        // ORB was cleared for Zerodha before the 06 Oct retirement: back on 07 Oct on paper only - Live takes the PIN again.
        // (ORB Sweep, back on 07 Oct too, was then parked on 9 Oct: Boss's OK.)
        assertTrue("ORB Sweep parked on 9 Oct", !v.arms.single { it.arm.source == "orb_sweep" }.armed)
        assertEquals(com.optionslab.engine.orb.ParkedArms.PARKED, v.arms.single { it.arm.source == "orb_sweep" }.status)
        for (src in listOf("orb", "orb_fresh", "range_fade")) {
            val a = v.arms.single { it.arm.source == src }
            assertTrue("$src back on", a.armed)
            assertTrue("$src automatic", a.automatic)
            assertTrue("$src not cleared for Zerodha", !a.liveOk)
            assertEquals(com.optionslab.engine.orb.RetiredArms.UNRETIRED, a.status)
            assertEquals(src, a.record!!.arm.source)
        }
        assertNotNull("ORB's open call is kept, managed to its exit", v.arms.single { it.arm.source == "orb" }.open)
        val liq = v.arms.single { it.arm.source == "liquidity" }
        assertTrue(liq.armed); assertTrue("automatic", liq.automatic); assertTrue("paper only", !liq.liveOk)
        assertNull("Liquidity has no record line", liq.record)
        assertTrue(liq.status, liq.status.contains("BANKNIFTY 5-min: switched back on, paper only (Boss's choice 06 Oct)"))
        val log = Diag.lines()
        assertTrue(log.toString(), log.any { it.contains("ORB: switched off: lost on 6 years of real data (Boss's choice 06 Oct); its open position is still managed to its exit") })
        assertTrue(log.toString(), log.any { it.contains("Liquidity 5m: switched back on, paper only (Boss's choice 06 Oct)") })
        for (label in listOf("ORB", "ORB Fresh", "ORB Sweep", "Range Fade"))
            assertTrue(log.toString(), log.any { it.contains("$label: switched back on, paper only (Boss un-retired it 07 Oct 2026)") })
        // Boss switches Liquidity and ORB off: they stay off, even after a restart (each change ran once).
        runBlocking { OrbArms.setArmed("liquidity", false, automatic = true); OrbArms.setArmed("orb", false, automatic = true) }
        AutomationSupport.reloadFromDisk(OrbArms)
        assertTrue("never switched on twice", !arm("liquidity").armed)
        assertTrue("ORB stays off", !arm("orb").armed)
        assertTrue(arm("orb_fresh").armed)
    }

    @Test fun aBookSavedAfterTheRetirementGetsTheFourBackOnPaperOnceAndLeavesTheRestAlone() {
        val t = day.atTime(9, 50)
        AutomationSupport.orbState(context, org.json.JSONObject()
            .put("armed", org.json.JSONObject().put("liquidity5", true).put("orb_sweep", true).put("hero", false))
            .put("auto", org.json.JSONObject().put("liquidity5", true).put("orb_sweep", false))
            .put("liveOk", org.json.JSONObject().put("orb_sweep", false))
            .put("status", org.json.JSONObject().put("orb_sweep", "inside_range"))
            // (9 Oct's and 13 Oct's parking marked done: this test is about the 07 Oct un-retirement alone.)
            .put("migrated", org.json.JSONArray().put(OrbArms.OFF_LOSERS).put(com.optionslab.engine.orb.RetiredArms.MIGRATION)
                .put(com.optionslab.engine.orb.ParkedArms.MIGRATION).put(com.optionslab.engine.orb.FamilyPark.MIGRATION))
            .put("positions", org.json.JSONArray().put(org.json.JSONObject().put("arm", "range_fade")
                .put("symbol", "BANKNIFTY-ORB-${strike}PE").put("right", "PE").put("qty", 30).put("entry", 280.0)
                .put("entryTime", t.minusMinutes(5).toString()).put("signalBar", t.minusMinutes(10).toString()))))
        at(LocalTime.of(9, 50))
        val v = runBlocking { OrbArms.view() }
        for (src in listOf("orb", "orb_fresh", "range_fade")) {
            val a = v.arms.single { it.arm.source == src }
            assertTrue("$src on", a.armed); assertTrue(a.automatic); assertTrue("paper only", !a.liveOk)
            assertEquals(com.optionslab.engine.orb.RetiredArms.UNRETIRED, a.status)
        }
        // ORB Sweep, already armed (as Boss left it), is untouched; the Hero arm and Liquidity are as they were.
        assertTrue(arm("orb_sweep").armed); assertTrue("its own choice kept", !arm("orb_sweep").automatic)
        assertEquals("inside_range", arm("orb_sweep").status)
        assertTrue("the Hero arm stays off", !arm("hero").armed)
        assertTrue(arm("liquidity").armed)
        assertNotNull("Range Fade's open put is still managed", arm("range_fade").open)
        // Once: switched off by Boss, it stays off after a restart.
        runBlocking { OrbArms.setArmed("range_fade", false, automatic = true) }
        AutomationSupport.reloadFromDisk(OrbArms)
        assertTrue(!arm("range_fade").armed)
        assertTrue(arm("orb").armed)
    }

    @Test fun aRestoreNotYetDisarmedSwitchesNothingOn() {
        savedAfterTheFirstUpdate()
        com.optionslab.app.security.SecurePrefs.put(Backup.DISARM, true)
        try {
            at(LocalTime.of(9, 50))
            val v = runBlocking { OrbArms.view() }
            assertTrue("nothing restored is armed", v.arms.none { it.armed })
        } finally {
            com.optionslab.app.security.SecurePrefs.put(Backup.DISARM, null)
        }
        // The changes are done: the next start arms nothing either (not Liquidity, not one of the four).
        AutomationSupport.reloadFromDisk(OrbArms)
        assertTrue(!arm("liquidity").armed)
        for (src in listOf("orb", "orb_fresh", "orb_sweep", "range_fade")) assertTrue(src, !arm(src).armed)
    }

    @Test fun aNewBookArmsNothingByItself() {
        at(LocalTime.of(9, 50))
        assertTrue(runBlocking { OrbArms.view() }.arms.none { it.armed })
    }

    @Test fun theFourArmAndDisarmLikeAnyArmBySwitchOrByJarvis() {
        at(LocalTime.of(9, 50))
        assertTrue(runBlocking { OrbArms.setArmed("orb", true, automatic = true) }.startsWith("ORB armed on paper, fully automatic"))
        assertTrue(runBlocking { OrbArms.setArmed("orb_fresh", true, automatic = false) }.startsWith("ORB Fresh armed on paper, you approve each entry"))
        assertTrue(runBlocking { OrbArms.setArmed("orb_sweep", true, automatic = true) }.startsWith("ORB Sweep armed on paper (its live trade at Zerodha follows only by its own \"Trade live\" switch, in Live with AI trades on)"))
        for (src in listOf("orb", "orb_fresh", "orb_sweep")) assertTrue("$src armed", arm(src).armed)
        assertEquals("ORB disarmed.", runBlocking { OrbArms.setArmed("orb", false, automatic = true) })
        assertTrue(!arm("orb").armed)
        // "Start Range Fade": Jarvis puts it to Boss like any arm, and his yes arms it on paper.
        val (said, act) = runBlocking { com.optionslab.app.ira.IraActions.prepare(com.optionslab.ira.Command(com.optionslab.ira.Command.Kind.START_ONE, target = "range fade")) }
        assertNotNull(said, act)
        assertFalse(said, said.contains("retired"))
        val done = runBlocking { act!!() }
        assertTrue(done, done.startsWith("Range Fade armed on paper (its live trade at Zerodha follows only by its own \"Trade live\" switch, in Live with AI trades on)"))
        assertTrue(arm("range_fade").armed)
        // The Hero arm and Liquidity arm as before.
        assertTrue(runBlocking { OrbArms.setArmed("liquidity", true, automatic = true) }.startsWith("Liquidity 15+5 armed on paper"))
        assertTrue(runBlocking { OrbArms.setArmed("hero", true, automatic = true) }.startsWith("Hero (expiry) armed on paper"))
    }

    @Test fun liquidityIsAskedAboutOnlyFromFortyPaperTradesSinceTheSixth() {
        val t = day.atTime(9, 50)
        fun trades(n: Int, from: LocalDateTime) = org.json.JSONArray().apply {
            repeat(n) { i ->
                val at = from.plusMinutes(i.toLong())
                put(org.json.JSONObject().put("arm", "liquidity5").put("symbol", "BANKNIFTY-LIQ-${strike}CE").put("right", "CE").put("qty", 30)
                    .put("entry", 300.0).put("exit", 290.0).put("entryTime", at.toString()).put("signalBar", at.minusMinutes(5).toString())
                    .put("exitTime", at.plusMinutes(5).toString()).put("why", "stop").put("charges", 60.0).put("near", i % 2 == 0))
            }
        }
        fun state(positions: org.json.JSONArray) = AutomationSupport.orbState(context, org.json.JSONObject()
            .put("armed", org.json.JSONObject().put("liquidity5", true)).put("auto", org.json.JSONObject().put("liquidity5", true))
            .put("migrated", org.json.JSONArray().put(OrbArms.OFF_LOSERS).put(com.optionslab.engine.orb.RetiredArms.MIGRATION)
                .put(com.optionslab.engine.orb.RetiredArms.UNRETIRE)).put("positions", positions))
        at(LocalTime.of(9, 50))
        // 39 losing trades since 06 Oct (and older ones before it, which do not count): not yet asked.
        val before = com.optionslab.engine.orb.LiquidityShadow.SINCE.minusDays(3).atTime(10, 0)
        state(trades(20, before).also { a -> val more = trades(39, t.minusHours(1)); for (i in 0 until more.length()) a.put(more.get(i)) })
        val (liq, _) = runBlocking { com.optionslab.app.ira.IraBots.cutoffArms() }.first { it.first.name == "Liquidity 15+5" }
        assertEquals(39, liq.paper.size)
        assertEquals(40, liq.minTrades)
        assertTrue("39 is too few for Liquidity", !com.optionslab.ira.ArmCutoff.due(liq))
        // The row shows the shadow: 39 trades, half of them flagged by candidate (a).
        val s = arm("liquidity").shadow!!
        assertEquals(39, s.all.trades)
        assertEquals(19, s.withoutNear.trades)
        state(trades(40, t.minusHours(1)))
        val (liq40, _) = runBlocking { com.optionslab.app.ira.IraBots.cutoffArms() }.first { it.first.name == "Liquidity 15+5" }
        assertTrue("40 losing trades: asked", com.optionslab.ira.ArmCutoff.due(liq40))
        // 19 Nov (Boss: "Yes, Jarvis cutoff should leave them alone too"): its switch off, Liquidity is neither asked about nor switched off
        // by Jarvis's cutoff (other arms still are); while the switches are not read it waits; on again (one tap), as before.
        val rule = com.optionslab.ira.ArmAutoStops.Rule.JARVIS_CUTOFF
        assertTrue(ArmAutoStopsHost.set(rule, false, pinConfirmed = true, log = false).startsWith("Off"))
        val off = runBlocking { com.optionslab.app.ira.IraBots.cutoffArms() }
        assertTrue("left alone", off.none { it.first.name == "Liquidity 15+5" })
        assertTrue("another arm is still judged", off.any { it.first.name == "ORB" })
        // (The vault unreadable here, so the background re-read it starts changes nothing while the test goes on.)
        ArmAutoStopsHost.resetForTest(com.optionslab.ira.ArmAutoStops.State(), loaded = false)
        ArmAutoStopsHost.testReadFails = true
        assertTrue("not read yet: waits", runBlocking { com.optionslab.app.ira.IraBots.cutoffArms() }.none { it.first.name == "Liquidity 15+5" })
        Thread.sleep(500)                                       // the background re-read (it fails) has run
        ArmAutoStopsHost.resetForTest()
        assertTrue(ArmAutoStopsHost.set(rule, true, log = false).contains("already on"))
        assertTrue(runBlocking { com.optionslab.app.ira.IraBots.cutoffArms() }.any { it.first.name == "Liquidity 15+5" })
    }

    @Test fun anArmWithFifteenLosingPaperTradesIsPutToBossAndHisYesOnlySwitchesItOff() {
        // Boss's 06 Oct rule: 15+ closed paper trades and a net below zero after charges - asked; never armed again. ORB,
        // un-retired on 07 Oct, is judged only on its trades from then: its 15 older losers are not counted.
        val t = day.atTime(9, 50)
        val old = com.optionslab.engine.orb.RetiredArms.UNRETIRED_ON.minusDays(1).atTime(10, 0)
        val closed = org.json.JSONArray().apply {
            repeat(30) { n ->
                val i = n % 15
                val at = if (n < 15) old.minusDays(20L - i) else t.minusMinutes(10L * (15 - i))
                put(org.json.JSONObject().put("arm", "orb").put("symbol", "BANKNIFTY-ORB-${strike}CE").put("right", "CE").put("qty", 30)
                    .put("entry", 300.0).put("exit", 301.0).put("entryTime", at.toString()).put("signalBar", at.minusMinutes(5).toString())
                    .put("exitTime", at.plusMinutes(5).toString()).put("why", "profit_lock").put("charges", 62.0))   // +30 gross, -32 after charges
            }
        }
        AutomationSupport.orbState(context, org.json.JSONObject()
            .put("armed", org.json.JSONObject().put("orb", true)).put("auto", org.json.JSONObject().put("orb", true))
            // Saved after every one-time change (ORB armed on paper since Boss un-retired it).
            .put("migrated", org.json.JSONArray().put(OrbArms.OFF_LOSERS).put(com.optionslab.engine.orb.RetiredArms.MIGRATION)
                .put(com.optionslab.engine.orb.RetiredArms.UNRETIRE).put(com.optionslab.engine.orb.FamilyPark.MIGRATION)).put("positions", closed))
        at(LocalTime.of(9, 50))
        val arms = runBlocking { com.optionslab.app.ira.IraBots.cutoffArms() }
        val (orb, act) = arms.first { it.first.name == "ORB" }
        assertEquals(15, orb.paper.size)
        assertEquals(-32.0 * 15, orb.paper.sum(), 0.01)
        assertTrue("due: armed, 15 trades, negative after charges", com.optionslab.ira.ArmCutoff.due(orb))
        assertTrue("no other arm is due", arms.filter { it.first.name != "ORB" }.none { com.optionslab.ira.ArmCutoff.due(it.first) })
        val said = runBlocking { act() }
        assertTrue(said, said.startsWith("ORB disarmed"))
        assertTrue("switched off, never on", !arm("orb").armed)
    }

    // ---- Range Fade (paper only) ---------------------------------------------------------------------

    @Test fun rangeFadeBuysThePutWhenABarAtTheTopEdgeClosesBackInside() {
        sweepDay = true                                     // 10:05-10:25 sit mid-range; the 10:30 bar touches 54,060
        at(LocalTime.of(9, 50))
        val msg = runBlocking { OrbArms.setArmed("range_fade", true, automatic = true) }
        assertTrue(msg, msg.startsWith("Range Fade armed on paper (its live trade at Zerodha follows only by its own \"Trade live\" switch, in Live with AI trades on)"))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 34))
        assertTrue("nothing while the bars sit mid-range", arm("range_fade").today.isEmpty())
        passes(LocalTime.of(10, 35), LocalTime.of(10, 40))
        val p = arm("range_fade").today.single()
        assertTrue(p.open)
        assertEquals("PE", p.right); assertTrue("paper, never live", !p.live)
        assertEquals(day.atTime(10, 30), p.signalBar)
        assertTrue("the ORB itself stays off", arm("orb").today.isEmpty())
    }

    // ---- the trade manager in SHADOW (10 Oct; hooked, SHADOW by default): the same trades and P&L, its would-have exits recorded only ----

    /**
     * R12 round 2: ORB Fresh on PAPER with the trade manager in ACT (its default). 20 minutes without 3% progress: the
     * manager's exit closes the paper position through the arm's own exit (its stop taken out first, then a market sell),
     * the reason recorded, and the arm does not enter again today.
     */
    @Test fun orbFreshOnPaperTakesTheTradeManagersExitAndStaysOutForTheDay() {
        at(LocalTime.of(9, 50))
        val msg = runBlocking { OrbArms.setArmed("orb_fresh", true, automatic = true) }
        assertTrue(msg, msg.startsWith("ORB Fresh armed on paper"))
        passes(LocalTime.of(9, 50), LocalTime.of(10, 35))
        val p = arm("orb_fresh").today.single()
        assertTrue(p.open)
        val rec = TradeManagerHost.records.value.single { it.trade.family == "orb_fresh" }
        assertEquals(com.optionslab.ira.TradeManager.Mode.ACT, rec.mode)
        assertEquals(com.optionslab.ira.TradeManager.Account.PAPER, rec.trade.account)
        // The manager's readings: the option flat at 300 from the entry's minute (never 3% above the entry).
        TradeManagerHost.testNoWake = true
        val first = rec.trade.entryMs / 60_000L * 60_000L
        TradeManagerHost.testSnapshot = { _, now -> com.optionslab.ira.TradeManager.Snapshot(now, 300.0,
            minuteBars = (0 until 30).map { i -> com.optionslab.ira.TradeManager.Bar(first + i * 60_000L, 300.0, 301.0, 299.0, 300.0) }) }
        try {
            at(LocalTime.of(10, 55, 30))
            TradeManagerHost.evaluate(TradeManagerHost.nowMs())
            assertNotNull("20 minutes without progress: the manager wants it out", TradeManagerHost.exitDue(rec.trade.tradeId))
            tick(LocalTime.of(10, 56))
            val out = arm("orb_fresh").today.single()
            assertFalse(out.open)
            assertEquals(OrbArms.MANAGER_EXIT, out.why)
            val orders = Paper.state.orders.filter { it.symbol == p.symbol }
            assertEquals("the resting stop taken out first", "cancelled", orders.single { it.orderId == p.stopOrderId }.status)
            assertEquals(1, orders.count { it.action == "SELL" && it.status == "complete" })
            val done = TradeManagerHost.records.value.single { it.trade.family == "orb_fresh" }
            assertTrue(done.closed)
            assertTrue(done.notes.single { it.kind == com.optionslab.ira.TradeManager.EXIT_EARLY }.acted)
            // No re-entry today.
            passes(LocalTime.of(10, 57), LocalTime.of(11, 30))
            assertEquals(1, arm("orb_fresh").today.size)
            assertEquals(OrbArms.MANAGER_DONE, arm("orb_fresh").status)
        } finally {
            TradeManagerHost.resetForTest()
        }
    }

    @Test fun inShadowTheOrbTradesExactlyAsBefore() = ManagerShadow.rerun("orb", { looks = it }) { aTradeThatGotAQuarterOfTheWayIsSoldAtThePricePaidNotTheFullStop() }

    // ---- review G2-2 / G2-3 (11 Oct): one account for the signal's rules, the order and the lab's record ----

    /**
     * ORB armed for Live with the PIN (liveOk), the app since switched to Paper: its entries go to paper, so the PAPER account's
     * parameters decide them - never a live variant's (here a 13:00 last entry, applied only to Zerodha's account) - and the
     * strategy lab records the day as paper.
     */
    @Test fun armedForLiveWithTheAppInPaperItDecidesAndIsRecordedOnPaper() {
        org.junit.Assume.assumeTrue("the strategy lab is in IraAlgo with Jarvis only", VariantRunner.enabled())
        sweepDay = true; breakAt = 13 * 60 + 30                              // inside the range until the 13:30 bar breaks it
        AutomationSupport.orbState(context, org.json.JSONObject()
            .put("armed", org.json.JSONObject().put("orb", true)).put("auto", org.json.JSONObject().put("orb", true))
            .put("liveOk", org.json.JSONObject().put("orb", true)).put("positions", org.json.JSONArray()))
        VariantRunner.resetForTest()
        VariantRunner.setForTest(com.optionslab.ira.VariantLab.Book(tunes = listOf(com.optionslab.ira.VariantLab.Tune("orb", true,
            day.minusDays(1), mapOf(com.optionslab.ira.ArmParams.UNTIL to 13 * 60.0), "test"))), com.optionslab.ira.StrategyForge.Book())
        try {
            passes(LocalTime.of(12, 58), LocalTime.of(13, 36))
            val p = arm().today.single()
            assertTrue(p.open); assertFalse("the app is in Paper", p.live)
            assertEquals(day.atTime(13, 30), p.signalBar)
            assertEquals(com.optionslab.ira.VariantLab.Run.PAPER, VariantRunner.runsOn(day)["orb"])
        } finally {
            VariantRunner.resetForTest()
        }
    }

    /**
     * G2-6 / G2-7: under a variant (opening range to 10:15, last entry 13:00) ORB's words name its own range and entry times,
     * and the range on screen stays the standard 09:15-10:00 one (the variant's range dips to 53,700 at 10:05).
     */
    @Test fun aVariantsRangeAndTimesAreItsOwnInWordsAndTheScreensRangeIsTheStandardOne() {
        org.junit.Assume.assumeTrue("the strategy lab is in IraAlgo with Jarvis only", VariantRunner.enabled())
        lateDip = true
        VariantRunner.resetForTest()
        VariantRunner.setForTest(com.optionslab.ira.VariantLab.Book(tunes = listOf(com.optionslab.ira.VariantLab.Tune("orb", false,
            day.minusDays(1), mapOf(com.optionslab.ira.ArmParams.OR to 65.0, com.optionslab.ira.ArmParams.UNTIL to 13 * 60.0), "test"))),
            com.optionslab.ira.StrategyForge.Book())
        try {
            at(LocalTime.of(10, 0))
            val msg = runBlocking { OrbArms.setArmed("orb", true, automatic = true) }
            assertTrue(msg, msg.endsWith("It decides on 5-minute BANKNIFTY bars from 10:20."))
            passes(LocalTime.of(10, 20), LocalTime.of(10, 21))
            assertTrue("inside its own range: nothing bought", arm().today.isEmpty())
            assertEquals(54_000.0 to 53_800.0, runBlocking { OrbArms.view() }.range)
            assertEquals("Waiting for the opening range (09:15-10:15).", OrbArms.describe("waiting_for_opening_range", OrbRules.ORB))
            assertEquals("No decision bars now (entries 10:20-12:55).", OrbArms.describe("no_decision_bar", OrbRules.ORB))
            // An arm on its constants: the words as before.
            assertEquals(OrbArms.describe("no_decision_bar"), OrbArms.describe("no_decision_bar", com.optionslab.engine.orb.SweepRules.ARM))
        } finally {
            VariantRunner.resetForTest()
        }
    }

    // ---- R14: the re-entry cap on paper ---------------------------------------------------------------

    /**
     * R14: after its CE trade closes the index stays above the range all day; without the cap the next bar would buy the CE
     * again. On paper the ORB takes 1 entry a side a day, says why it does not re-enter, and shows what it paid in charges.
     */
    @Test fun onPaperTheOrbTakesOneEntryASideAndSaysWhyItDoesNotReEnter() {
        VariantRunner.resetForTest()          // an empty lab book: the arm's paper default (R14's cap) is in force
        try {
            armOrb(LocalTime.of(9, 50))
            passes(LocalTime.of(9, 50), LocalTime.of(10, 35))
            val p = arm().open!!
            upstox.price(ceKey, p.entry + 12)
            passes(LocalTime.of(10, 36), LocalTime.of(10, 37))
            upstox.price(ceKey, p.entry - 1)
            tick(LocalTime.of(10, 38))
            assertEquals("profit_lock", arm().today.single().why)
            passes(LocalTime.of(10, 39), LocalTime.of(11, 30))
            assertEquals("one CE a day on paper", 1, arm().today.size)
            assertEquals(1, Paper.state.orders.count { it.action == "BUY" })
            assertEquals("side_cap_reached:CE:1:1", arm().status)
            assertTrue(OrbArms.describe(arm().status, OrbRules.ORB),
                OrbArms.describe(arm().status, OrbRules.ORB).startsWith("Not re-entering CE: 1 of 1 entry on that side used today; saves charges"))
            // The charges line: what the arm paid today and this month (a buy and a sell).
            val a = arm()
            assertEquals(a.today.single().charges, a.chargesToday, 1e-9)
            assertEquals(a.chargesToday, a.chargesMonth, 1e-9)
            assertEquals(2, a.ordersMonth)
            assertTrue(a.chargesLine!!, a.chargesLine!!.startsWith("Charges ₹") && a.chargesLine!!.endsWith("this month (2 orders)"))
            assertEquals("Re-entries (research R14): paper at most 1 entry a side a day, live no cap (live changes only with your PIN in the Strategy lab).",
                OrbArms.capLine(OrbRules.ORB))
            assertNull(OrbArms.capLine(com.optionslab.engine.orb.SweepRules.ARM))
            // The usual words for the arm's range and times: the cap changes neither.
            assertEquals(OrbArms.describe("no_decision_bar"), OrbArms.describe("no_decision_bar", OrbRules.ORB))
        } finally {
            VariantRunner.resetForTest()
        }
    }

    /** R14 on paper only: a lab tune of the arm's own (Boss undid R14 on the card) rules over the paper default - no cap. */
    @Test fun aPaperTuneOfItsOwnRulesOverTheCap() {
        org.junit.Assume.assumeTrue("the strategy lab is in IraAlgo with Jarvis only", VariantRunner.enabled())
        VariantRunner.resetForTest()
        VariantRunner.setForTest(com.optionslab.ira.VariantLab.Book(tunes = listOf(com.optionslab.ira.VariantLab.Tune("orb", false,
            day.minusDays(1), mapOf(com.optionslab.ira.ArmParams.SIDE_CAP to 0.0), "R14-orb"))), com.optionslab.ira.StrategyForge.Book())
        try {
            assertEquals(0, VariantRunner.orbParams(OrbRules.ORB, day, false).sideCap)
            assertEquals("live: never by itself", 0, VariantRunner.orbParams(OrbRules.ORB, day, true).sideCap)
            assertEquals(com.optionslab.engine.orb.ReentryCap.PAPER_CAP, VariantRunner.orbParams(OrbRules.ORB_FRESH, day, false).sideCap)
            assertEquals(0, VariantRunner.orbParams(com.optionslab.engine.orb.SweepRules.ARM, day, false).sideCap)
        } finally {
            VariantRunner.resetForTest()
        }
    }
}
