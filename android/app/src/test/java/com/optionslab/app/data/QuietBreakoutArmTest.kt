package com.optionslab.app.data

import com.optionslab.app.ira.Autopilot
import com.optionslab.app.security.SecurePrefs
import com.optionslab.app.testing.AutomationSupport
import com.optionslab.app.testing.FakeKite
import com.optionslab.app.testing.FakeUpstox
import com.optionslab.app.testing.NetworkGuard
import com.optionslab.app.testing.RobolectricTest
import com.optionslab.engine.IST
import com.optionslab.engine.KiteTicks
import com.optionslab.engine.Right
import com.optionslab.engine.Upstox
import com.optionslab.engine.orb.Bar
import com.optionslab.engine.orb.LiveMirror
import com.optionslab.engine.orb.PassedArms
import com.optionslab.engine.orb.QuietBreakout
import com.optionslab.ira.AutoChange
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.robolectric.annotation.ConscryptMode
import java.time.Clock
import java.time.LocalDate
import java.time.LocalTime

/**
 * Quiet-day Breakout ([QuietBreakoutArm], 14 Dec 2026, Boss: "Best one, prove on paper"): with the app in Live, logged in, real orders
 * allowed and "AI trades go live" on, NIFTY's first 1-minute close half the previous session's range beyond today's 09:15 open (after a
 * quiet previous session) buys the ATM call or put on PAPER only, 1 lot, its premium stop resting in the paper book; a noisy previous
 * day, an unknown one and the index's own expiry day buy nothing; one signal a day per index, one trade open at a time across NIFTY
 * and SENSEX, no new entry once the day is −₹2,000; the premium stop, the index exit (a finished close back through the open) and
 * 15:15 sell it; the kill switch refuses; switched off, a signal is a would-be trade in the shadow only; a restart restores an open
 * trade first; its switch is on once by the update, in the change timeline as Boss's, undone in one tap; its Trade live starts off;
 * it is labelled "failed gates, Boss's exception"; the erase takes its book; and not one order reaches Zerodha.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class QuietBreakoutArmTest : RobolectricTest() {
    @get:org.junit.Rule val watchdog = com.optionslab.app.testing.AutomationWatchdog()
    private lateinit var upstox: FakeUpstox
    private lateinit var kite: FakeKite
    private lateinit var day: LocalDate
    private lateinit var expiry: LocalDate
    private val ceToken = 34_000_001L
    private val peToken = 34_000_002L
    private val ce = "NSE_FO|QB25100CE"
    private val pe = "NSE_FO|QB24900PE"

    private fun at(t: LocalTime, s: Long = 0) { Market.testClock = Clock.fixed(day.atTime(t).plusSeconds(s).atZone(IST).toInstant(), IST) }

    private fun base(u: String) = if (u == "NIFTY") 25_000.0 else 82_000.0
    /** The previous session's range: NIFTY 122 points (0.49% of 25,000: quiet), SENSEX 400 (0.49% of 82,000). */
    private fun quiet(u: String) = if (u == "NIFTY") 122.0 else 400.0

    private fun prior(n: Int): List<LocalDate> = generateSequence(day.minusDays(1)) { it.minusDays(1) }.filter { Market.isTradingDay(it) }.take(n).toList().reversed()

    /** A whole session on [d] at [px] with a [range] from its high (11:00) to its low (13:00), closing at [px]. */
    private fun session(d: LocalDate, px: Double, range: Double): PassedArms.DayBars = PassedArms.DayBars.of(d, (0 until 375).map { r ->
        val t = d.atTime(9, 15).plusMinutes(r.toLong())
        when (r) {
            105 -> Bar(t, px, px + range / 2, px, px)
            225 -> Bar(t, px, px, px - range / 2, px)
            else -> Bar(t, px, px, px, px)
        }
    })

    /**
     * NIFTY today: 25,000 from the 09:15 open, 10:30's bar (row 75) closing at 25,080 (over 25,000 + 61: the call), then 25,040 (above
     * the open: held). SENSEX flat at 82,000 (no break). [over] closes replace a row's; minutes before row [through] only (finished).
     */
    private fun minutes(u: String, through: Int, over: Map<Int, Double>): List<Bar> = (0 until through).map { r ->
        val c = over[r] ?: when {
            u != "NIFTY" -> base(u)
            r == 75 -> 25_080.0
            r > 75 -> 25_040.0
            else -> base(u)
        }
        Bar(day.atTime(9, 15).plusMinutes(r.toLong()), if (r == 0) base(u) else c, c + 1, c - 1, c)
    }

    /** The reads: today's minutes, three earlier sessions (the last the previous trading day), and each index's options list. */
    private fun market(through: Int = 76, nifty: Map<Int, Double> = emptyMap(), sensex: Map<Int, Double> = emptyMap(),
                       niftyRange: Double = quiet("NIFTY"), withHistory: Boolean = true, lastSessionMissing: Boolean = false) {
        QuietBreakoutArm.testBars = { u -> minutes(u, through, if (u == "NIFTY") nifty else sensex) }
        QuietBreakoutArm.testHist = { u ->
            if (!withHistory) null else {
                val days = prior(3).let { if (lastSessionMissing) it.dropLast(1) else it }
                PassedArmsHost.Hist(day, days.map { d -> session(d, base(u), if (u == "NIFTY") niftyRange else quiet(u)) }, emptyList())
            }
        }
        QuietBreakoutArm.testListed = { u ->
            val st = PassedArms.step(u).toDouble()
            (-8..8).flatMap { i -> val k = base(u) + st * i; listOf(Right.CE, Right.PE).map { r ->
                Upstox.Contract(u, expiry, k, r, if (u == "NIFTY") 65 else 20, "TEST|$u${k.toInt()}${r.name}", "$u-QB-${k.toInt()}${r.name}") } }
        }
    }

    private fun option(token: Long, px: Double) = KiteStream.feedForTest(listOf(KiteTicks.Tick(token, px, bid = px - 0.1, ask = px + 0.1)))

    @Before fun up() {
        upstox = FakeUpstox()
        kite = FakeKite()
        kite.login(live = true)
        AutomationSupport.liveSettings()
        AutomationSupport.security(compromised = false)
        SecurePrefs.put("jarvis.trades.paper.v3", false)
        if (Autopilot.enabled()) { Autopilot.resetForTest(); Autopilot.init(context); Autopilot.testLive = false }
        day = AutomationSupport.tradingDayAt(10, 31).toLocalDate()
        expiry = day.plusDays(6)
        while (!Market.isTradingDay(expiry)) expiry = expiry.plusDays(1)
        at(LocalTime.of(10, 31))
        val strikes = (-8..8).map { 25_000.0 + 50 * it }
        AutomationSupport.contracts(context, strikes.flatMap { k -> listOf(
            Upstox.Contract("NIFTY", expiry, k, Right.CE, 65, if (k == 25_100.0) ce else "NSE_FO|QB${k.toInt()}CE", "NIFTY-QB-${k.toInt()}CE"),
            Upstox.Contract("NIFTY", expiry, k, Right.PE, 65, if (k == 24_900.0) pe else "NSE_FO|QB${k.toInt()}PE", "NIFTY-QB-${k.toInt()}PE")) })
        kite.instruments += FakeKite.Ins(ceToken, "NIFTYQB25100CE", "NIFTY", expiry, 25_100.0, "CE", 65)
        kite.instruments += FakeKite.Ins(peToken, "NIFTYQB24900PE", "NIFTY", expiry, 24_900.0, "PE", 65)
        java.io.File(context.filesDir, "kite_instruments.json").delete()
        runBlocking { Broker.instruments() }
        KiteStream.resetForTest()
        KiteStream.liveForTest(true)
        // The tests' app starts it off (TestApp): on here as Boss's update leaves it, unlogged.
        runBlocking { QuietBreakoutArm.setArmed(true, log = false) }
        kite.requests.clear(); upstox.requests.clear()
    }

    @After fun down() {
        Market.testClock = null
        QuietBreakoutArm.testNoAutoOn = true
        QuietBreakoutArm.wipeForErase()
        KiteStream.liveForTest(false)
        KiteStream.resetForTest()
        if (Autopilot.enabled()) Autopilot.resetForTest()
        kite.close(); upstox.close()
        assertEquals("no test may reach the internet", emptyList<String>(), NetworkGuard.blocked.toList())
    }

    private fun view() = runBlocking { QuietBreakoutArm.refresh() }
    private fun tick(t: LocalTime, s: Long = 0) { at(t, s); runBlocking { QuietBreakoutArm.tick() } }
    private fun manage(t: LocalTime, s: Long = 0) { at(t, s); runBlocking { QuietBreakoutArm.manageOnly() } }
    private fun buys() = Paper.state.orders.count { it.action == "BUY" }

    private fun assertNothingAtZerodha() {
        assertEquals("no order at Zerodha", emptyList<FakeKite.Req>(), kite.placed)
        assertEquals("nothing written at Zerodha", emptyList<FakeKite.Req>(), kite.writes)
    }

    /** NIFTY's call at 10:30's bar, decided at 10:31:03 with its option on the stream: bought. */
    private fun boughtCall(): QuietBreakoutArm.Pos {
        market()
        option(ceToken, 120.4); option(peToken, 110.4)
        tick(LocalTime.of(10, 31), 3)
        return view().open.single()
    }

    // ---- the entry --------------------------------------------------------------------------------------------------------

    @Test fun aBreakAboveBuysTheAtmCallOnPaperWithItsPremiumStopRestingAndIsLabelled() {
        assertTrue(view().armed)
        val heard = java.util.Collections.synchronizedList(ArrayList<String>())
        ArmLive.testHeard = heard
        try {
            val p = boughtCall()
            assertEquals("NIFTY", p.index); assertEquals("CE", p.right); assertTrue(p.symbol, p.symbol.endsWith("25100CE"))
            assertEquals(65, p.qty); assertEquals(1, p.lots); assertEquals(75, p.r0); assertEquals(25_000.0, p.dayOpen, 1e-9)
            assertEquals(QuietBreakout.premiumStop(p.entry), p.stop, 1e-9)
            val sl = Paper.state.orders.single { it.orderId == p.stopOrderId }
            assertEquals("SL-M", sl.priceType); assertEquals("SELL", sl.action); assertEquals(p.stop, sl.triggerPrice!!.toDouble(), 1e-9)
            val v = view()
            val l = v.looks.single()
            assertTrue(l.taken); assertEquals("NIFTY", l.index); assertEquals(1, l.side); assertEquals(75, l.row); assertEquals("10:31", l.time)
            assertTrue(l.why, l.why.startsWith("bullish break: 10:31's close 25080"))
            // SENSEX had no break yet: it waits (memory only), never a decided look.
            assertTrue(v.waiting["SENSEX"].orEmpty(), v.waiting["SENSEX"].orEmpty().contains("no break yet"))
            assertTrue(v.log.any { it.contains("bullish break at 10:31 - bought") && it.contains(QuietBreakout.NOT_PROVEN) })
            // Labelled wherever it is shown: its ticket, the position popup's exits line, the diagnostics.
            assertTrue(runBlocking { Strategies.owners() }["paper:${p.orderId}"].orEmpty().contains(QuietBreakout.SHOWN))
            assertTrue(com.optionslab.ira.ArmExits.line(false, p.symbol).orEmpty().contains("failed gates, Boss's exception"))
            assertTrue(QuietBreakoutArm.diagLine().startsWith(QuietBreakout.SHOWN) && QuietBreakoutArm.diagLine().contains("on (paper)"))
            assertTrue(QuietBreakoutArm.diagLine(hideNet = true).contains(PassedArmsHost.NET_HIDDEN))
            val rec = QuietBreakoutArm.recordLine(p)
            assertTrue(rec, rec.startsWith("r231_qbo ") && rec.contains("NIFTY CE in 10:31") && !rec.contains("₹"))
            // Offered to its live path (its Trade live is off: nothing goes) with its premium stop.
            assertTrue(heard.toString(), heard.any { it == "entered|${QuietBreakout.SOURCE}|${p.key}|65|${p.stop}" })
            assertEquals(listOf(ArmLive.PaperLeg(p.key, QuietBreakout.SOURCE, 65)), ArmLive.legsForTest(LiveMirror.QBO))
            // Held: the positions-first sources know it.
            assertTrue(HeldNow.sources().qbo)
            assertTrue(com.optionslab.ira.Held.line(HeldNow.sources()).contains("Quiet-day Breakout"))
            assertTrue(QuietBreakoutArm.wantsPass(15 * 60 + 30))
            // A second pass never buys it twice.
            tick(LocalTime.of(10, 32), 3)
            assertEquals(1, buys())
            assertNothingAtZerodha()
        } finally { ArmLive.testHeard = null }
    }

    @Test fun aBreakBelowBuysTheAtmPut() {
        market(nifty = mapOf(75 to 24_920.0))
        option(peToken, 110.4)
        tick(LocalTime.of(10, 31), 3)
        val p = view().open.single()
        assertEquals("PE", p.right); assertTrue(p.symbol, p.symbol.endsWith("24900PE"))
        assertEquals(-1, view().looks.single().side)
        assertNothingAtZerodha()
    }

    @Test fun aNoisyPreviousDayBuysNothing() {
        market(niftyRange = 300.0)                          // 1.20% of 25,000: over 0.72%
        option(ceToken, 120.4)
        tick(LocalTime.of(10, 31), 3)
        val l = view().looks.single { it.index == "NIFTY" }
        assertFalse(l.taken); assertEquals(0, l.side); assertEquals("", l.time)
        assertTrue(l.why, l.why.contains("not a quiet day") && l.why.contains("1.20%"))
        assertEquals(0, buys())
    }

    @Test fun theIndexsOwnExpiryDayBuysNothing() {
        market()
        QuietBreakoutArm.testListed = { u -> listOf(Upstox.Contract(u, day, base(u), Right.CE, 65, ce, "X")) }
        option(ceToken, 120.4)
        tick(LocalTime.of(10, 31), 3)
        assertTrue(view().looks.single { it.index == "NIFTY" }.why.contains("own expiry day"))
        assertEquals(0, buys())
    }

    @Test fun anUnknownPreviousSessionWaitsAndIsNoTradeAtTheEnd() {
        market(withHistory = false)
        option(ceToken, 120.4)
        tick(LocalTime.of(10, 31), 3)
        assertTrue(view().looks.isEmpty())
        assertTrue(view().waiting["NIFTY"].orEmpty().contains("earlier sessions"))
        // The history in, but its last session is not the previous trading day: not known whole, still no trade.
        market(lastSessionMissing = true)
        tick(LocalTime.of(10, 32), 3)
        assertTrue(view().looks.isEmpty())
        assertTrue(view().waiting["NIFTY"].orEmpty(), view().waiting["NIFTY"].orEmpty().contains("not known whole"))
        // The day's last decision minute: the reason is the day's.
        market(through = 318, lastSessionMissing = true)
        tick(LocalTime.of(14, 33), 3)
        val l = view().looks.single { it.index == "NIFTY" }
        assertFalse(l.taken); assertTrue(l.why, l.why.contains("not known whole"))
        assertEquals(0, buys())
    }

    @Test fun aSignalSeenPastItsFillWindowIsNeverBoughtLate() {
        market(through = 81)
        option(ceToken, 120.4)
        tick(LocalTime.of(10, 36), 3)                      // 10:31's signal, 5 minutes later
        val l = view().looks.single { it.index == "NIFTY" }
        assertFalse(l.taken); assertTrue(l.why, l.why.contains("past its fill window"))
        assertEquals(0, buys())
    }

    @Test fun onlyOneTradePerIndexPerDay() {
        boughtCall()
        // 10:35's close back under the open: out (the index exit).
        market(through = 81, nifty = mapOf(80 to 24_995.0))
        option(ceToken, 118.0)
        manage(LocalTime.of(10, 36), 3)
        assertTrue(view().open.isEmpty())
        // A second NIFTY break later (a put at 11:00's bar): the index is done for the day.
        market(through = 106, nifty = mapOf(80 to 24_995.0, 105 to 24_900.0))
        option(peToken, 110.4)
        tick(LocalTime.of(11, 1), 3)
        assertEquals(1, buys())
        assertEquals(1, view().looks.count { it.index == "NIFTY" })
        assertTrue(view().open.isEmpty())
    }

    @Test fun anEarlierSignalWaitingForItsPriceKeepsItsPlace() {
        // 14 Dec 2026 review: the research's order (r218sim.walk: the decision bar, then NIFTY before SENSEX). NIFTY breaks on the 10:29
        // bar (row 74) with no option price yet; SENSEX on the 10:30 bar (row 75): SENSEX waits behind NIFTY, never jumps ahead of it.
        market(through = 76, nifty = mapOf(74 to 25_080.0), sensex = mapOf(75 to 82_300.0))
        tick(LocalTime.of(10, 31), 3)
        assertEquals(0, buys())
        assertTrue(view().looks.none { it.index == "NIFTY" || it.index == "SENSEX" })
        val w = view().waiting["SENSEX"].orEmpty()
        assertTrue(w, w.contains("NIFTY's earlier signal is still being bought"))
        // NIFTY's price arrives inside its fill window: NIFTY is bought; SENSEX then meets the one-at-a-time rule.
        option(ceToken, 120.4)
        tick(LocalTime.of(10, 32), 3)
        assertEquals(1, buys())
        assertTrue(view().looks.single { it.index == "NIFTY" }.taken)
        assertFalse(view().looks.single { it.index == "SENSEX" }.taken)
        assertTrue(kite.placed.isEmpty())
    }

    @Test fun oneTradeOpenAtATimeAcrossBothIndices() {
        boughtCall()
        // SENSEX breaks at 10:35's bar while NIFTY's call is still open (NIFTY held above its open): skipped, and SENSEX is done today.
        market(through = 81, sensex = mapOf(80 to 82_300.0))
        option(ceToken, 121.0)
        tick(LocalTime.of(10, 36), 3)
        assertEquals(1, view().open.size)
        val l = view().looks.single { it.index == "SENSEX" }
        assertFalse(l.taken); assertEquals(1, l.side)
        assertTrue(l.why, l.why.contains("still open (one at a time, across both indices)"))
        assertEquals(1, buys())
    }

    @Test fun aDayAtMinus2000TakesNoNewEntry() {
        val p = boughtCall()
        // The premium stop: the option falls through 70% of the fill and the paper book's own SL-M sells it.
        option(ceToken, p.stop - 5)
        at(LocalTime.of(10, 40))
        runBlocking { Paper.tick() }
        manage(LocalTime.of(10, 40), 2)
        val done = view().closed.single()
        assertEquals("premium stop", done.why)
        assertTrue("${done.net}", done.net!! <= -2_000.0)
        // SENSEX breaks at 10:49's bar: refused by the day's stop (R218: no new entry at −₹2,000 or worse).
        market(through = 95, sensex = mapOf(94 to 82_300.0))
        tick(LocalTime.of(10, 50), 3)
        val l = view().looks.single { it.index == "SENSEX" }
        assertFalse(l.taken); assertTrue(l.why, l.why.contains("no new entry at −₹2,000 or worse"))
        assertEquals(1, buys())
        assertNothingAtZerodha()
    }

    // ---- the exits --------------------------------------------------------------------------------------------------------

    @Test fun thePremiumStopRestsAndIsTheExit() {
        val p = boughtCall()
        option(ceToken, p.stop - 1)
        at(LocalTime.of(10, 33))
        runBlocking { Paper.tick() }
        manage(LocalTime.of(10, 33), 2)
        assertEquals("premium stop", view().closed.single().why)
        assertTrue(QuietBreakoutArm.recordLine(view().closed.single()).contains("pts ("))
        assertNothingAtZerodha()
    }

    @Test fun theIndexExitSellsOnAFinishedCloseBackThroughTheOpen() {
        boughtCall()
        market(through = 81, nifty = mapOf(80 to 24_995.0))
        option(ceToken, 118.0)
        // 10:35's minute is still running at 10:35:30: never read before it ends.
        manage(LocalTime.of(10, 35), 30)
        assertEquals(1, view().open.size)
        // 14 Dec 2026 review: nor in the 3 s after it ends (its last ticks may still be coming; BarClose.AFTER_MS).
        manage(LocalTime.of(10, 36), 1)
        assertEquals(1, view().open.size)
        manage(LocalTime.of(10, 36), 3)
        val done = view().closed.single()
        // Named by its close time (10:36), as the signal is ("10:31's close" for the 10:30 bar).
        assertTrue(done.why, done.why!!.startsWith("index exit: 10:36's close 24995 back through today's open 25000"))
        assertTrue("its resting stop is taken out", Paper.state.orders.none { it.priceType == "SL-M" && it.status == "trigger pending" })
        assertNothingAtZerodha()
    }

    @Test fun theSquareOffSellsAt1515() {
        boughtCall()
        market(through = 360)
        option(ceToken, 121.0)
        manage(LocalTime.of(15, 14), 50)
        assertEquals(1, view().open.size)
        manage(LocalTime.of(15, 15), 1)
        val done = view().closed.singleOrNull()
        assertNotNull("sold by 15:15", done)
        assertTrue(done!!.why, done.why == "square-off 15:15" || done.why == "closed_elsewhere")
    }

    // ---- every guard; switched off; windows --------------------------------------------------------------------------------

    @Test fun theKillSwitchRefusesAndSaysSo() {
        AppSettings.save(AppSettings.load().copy(guardKill = true))
        market()
        option(ceToken, 120.4)
        tick(LocalTime.of(10, 31), 3)
        val l = view().looks.single { it.index == "NIFTY" }
        assertFalse(l.taken); assertTrue(l.why, l.why.contains("kill switch"))
        assertEquals(0, buys())
        assertNothingAtZerodha()
    }

    @Test fun switchedOffASignalIsAWouldBeTradeOnlyNothingOrdered() {
        val heard = java.util.Collections.synchronizedList(ArrayList<String>())
        ArmLive.testHeard = heard
        OffShadow.testSession = true
        OffShadow.testPrice = { Triple(120.4, 120.3, 120.5) }
        try {
            assertEquals("${QuietBreakout.SHOWN} off. Nothing new is bought.", runBlocking { QuietBreakoutArm.setArmed(false) })
            assertTrue("off: it still decides", QuietBreakoutArm.decisionDue(10 * 60 + 31) && QuietBreakoutArm.wantsPass(10 * 60 + 31))
            market()
            option(ceToken, 120.4)
            tick(LocalTime.of(10, 31), 3)
            assertTrue("no paper order", Paper.state.orders.isEmpty())
            assertTrue(view().open.isEmpty())
            assertTrue("nothing offered live: $heard", heard.none { it.startsWith("entered|") })
            val w = OffShadow.view.value.openOf(QuietBreakout.SOURCE).singleOrNull() ?: error("no would-be trade: ${OffShadow.view.value} ${view().looks}")
            assertEquals("NIFTY", w.underlying); assertEquals(1, w.view)
            assertEquals(25_000.0, w.exits.indexStop!!, 1e-9)
            assertEquals(QuietBreakout.premiumStop(120.4), w.exits.stop!!, 1e-9)
            assertTrue(view().looks.single().why.contains("switched off"))
            assertNothingAtZerodha()
        } finally { ArmLive.testHeard = null; OffShadow.wipe() }
    }

    @Test fun itsWindowsAndAClosedMarket() {
        assertFalse(QuietBreakoutArm.decisionDue(9 * 60 + 19)); assertTrue(QuietBreakoutArm.decisionDue(9 * 60 + 20))
        assertTrue(QuietBreakoutArm.decisionDue(14 * 60 + 33)); assertFalse(QuietBreakoutArm.decisionDue(14 * 60 + 34))
        assertFalse("before 08:45", QuietBreakoutArm.wantsPass(8 * 60 + 44)); assertTrue(QuietBreakoutArm.wantsPass(8 * 60 + 45))
        assertFalse("after its last decision", QuietBreakoutArm.wantsPass(14 * 60 + 34))
        assertTrue("on: real work in the pass", QuietBreakoutArm.realDue())
        // Before 09:20 nothing is decided.
        market(through = 4)
        tick(LocalTime.of(9, 19), 3)
        assertTrue(view().looks.isEmpty())
        // Both indices decided for the day (both noisy): no more passes wanted.
        market(niftyRange = 300.0)
        QuietBreakoutArm.testHist = { u -> PassedArmsHost.Hist(day, prior(3).map { d -> session(d, base(u), 0.02 * base(u)) }, emptyList()) }
        tick(LocalTime.of(10, 31), 3)
        assertEquals(2, view().looks.size)
        assertFalse(QuietBreakoutArm.wantsPass(10 * 60 + 32))
        // A market holiday: nothing decided.
        runBlocking { QuietBreakoutArm.setArmed(false) }
        assertFalse("off and flat: shadow only (the late job)", QuietBreakoutArm.realDue())
        var off = day.plusDays(1); while (Market.isTradingDay(off)) off = off.plusDays(1)
        Market.testClock = Clock.fixed(off.atTime(10, 31, 3).atZone(IST).toInstant(), IST)
        assertFalse(QuietBreakoutArm.wantsPass(10 * 60 + 31))
        runBlocking { QuietBreakoutArm.tick() }
        assertEquals(0, buys())
    }

    // ---- open positions first: a restart restores the trade ---------------------------------------------------------------

    @Test fun aRestartRestoresAnOpenTradeFirstAndItsExitsKeepRunning() {
        val p = boughtCall()
        AutomationSupport.reloadFromDisk(QuietBreakoutArm)
        assertEquals(p.symbol, runBlocking { QuietBreakoutArm.refresh() }.open.single().symbol)
        // After a restart the book is read first, with the other position books.
        QuietBreakoutArm.wipe()
        assertTrue(QuietBreakoutArm.view.value.open.isEmpty())
        assertTrue("something open: the watch is started first", runBlocking { PositionsFirst.restore() })
        assertEquals(p.key, QuietBreakoutArm.view.value.open.single().key)
        assertTrue("its minute lane and 15-second check keep running", QuietBreakoutArm.holding())
        assertTrue(HeldNow.any())
        // Its exits run on the restored book (the index exit), even switched off.
        runBlocking { QuietBreakoutArm.setArmed(false, log = false) }
        market(through = 82, nifty = mapOf(80 to 24_990.0))
        option(ceToken, 117.0)
        manage(LocalTime.of(10, 37), 1)
        assertTrue(view().closed.single().why!!.startsWith("index exit"))
        assertNothingAtZerodha()
    }

    @Test fun aRestartNeverOrdersTheSameSignalAgain() {
        boughtCall()
        AutomationSupport.reloadFromDisk(QuietBreakoutArm)
        tick(LocalTime.of(10, 32), 3)
        assertEquals(1, buys())
    }

    // ---- its switch: on once by the update, Boss's flips, the timeline and its Undo; its Trade live starts off --------------

    @Test fun theUpdateSwitchesItOnOnceOnPaperAndNeverAgain() {
        QuietBreakoutArm.wipeForErase()
        QuietBreakoutArm.testNoAutoOn = false
        val v = view()
        assertTrue("on after the update (Boss's choice)", v.armed)
        assertTrue(v.log.toString(), v.log.single { "switched on on paper by the 14 Dec update" in it }.contains("Best one, prove on paper"))
        assertEquals("${QuietBreakout.SHOWN} off. Nothing new is bought.", runBlocking { QuietBreakoutArm.setArmed(false) })
        AutomationSupport.reloadFromDisk(QuietBreakoutArm)
        assertFalse("Boss's off is kept", view().armed)
        assertEquals(1, view().log.count { "by the 14 Dec update" in it })
        assertTrue(runBlocking { QuietBreakoutArm.setArmed(true) }.startsWith("${QuietBreakout.SHOWN} on, on paper."))
        assertEquals("${QuietBreakout.SHOWN} is already on (paper).", runBlocking { QuietBreakoutArm.setArmed(true) })
    }

    @Test fun theUpdatesSwitchOnIsInTheChangeTimelineAsBossChoiceAndOneTapUndoesIt() {
        org.junit.Assume.assumeTrue("the change log is in IraAlgo with Jarvis only", Autopilot.enabled())
        QuietBreakoutArm.wipeForErase()
        QuietBreakoutArm.testNoAutoOn = false
        assertTrue(view().armed)
        fun entries() = Autopilot.book.value.entries.filter { it.change.kind == AutoChange.Kind.PAPER_ARM_ON && it.change.target == AutoChange.QBO_TARGET }
        val deadline = System.currentTimeMillis() + 10_000
        while (entries().isEmpty() && System.currentTimeMillis() < deadline) Thread.sleep(20)
        val e = entries().single()
        assertEquals(AutoChange.ON, e.change.to); assertEquals(AutoChange.Status.KEPT, e.status); assertEquals("your choice", e.by)
        assertTrue(e.change.reason, e.change.reason.contains("Best one, prove on paper") && e.change.reason.contains("failed gates, Boss's exception"))
        assertTrue(e.note, e.note.contains("Quiet-day Breakout switched on on paper (Boss's choice, 14 Dec"))
        assertFalse("no PIN: on paper", Autopilot.undoNeedsPin(e.id))
        val said = Autopilot.undo(e.id)
        assertTrue(said, said.startsWith("Undone"))
        assertFalse(view().armed)
        // Boss's own flips from its row are logged both ways.
        runBlocking { QuietBreakoutArm.setArmed(true) }
        val until = System.currentTimeMillis() + 10_000
        while (entries().size < 2 && System.currentTimeMillis() < until) Thread.sleep(20)
        assertEquals(AutoChange.ON, entries().last().change.to)
    }

    @Test fun theUndosSetterSwitchesItOffAndBackOn() {
        assertTrue(view().armed)
        val on = AutoChange.qboOn()
        assertEquals("${QuietBreakout.SHOWN} off. Nothing new is bought.", Autopilot.apply(AutoChange.inverse(on, "undone by you"), false))
        assertFalse(view().armed)
        assertTrue(Autopilot.apply(on, false)!!.contains("on paper"))
        assertTrue(view().armed)
    }

    @Test fun itsTradeLiveStartsOffAndOnlyBossesPinTurnsItOn() {
        val spec = LiveMirror.spec(QuietBreakout.SOURCE)!!
        assertFalse(spec.defaultOn); assertEquals(LiveMirror.QBO, spec.family); assertEquals(QuietBreakout.SHOWN, spec.label)
        assertFalse("starts off", ArmLive.view.value.on(QuietBreakout.SOURCE))
        val said = runBlocking { ArmLive.setLive(QuietBreakout.SOURCE, true, pinConfirmed = false, log = false) }
        assertTrue(said, said.contains("needs your PIN"))
        assertFalse(ArmLive.view.value.on(QuietBreakout.SOURCE))
        runBlocking { ArmLive.setLive(QuietBreakout.SOURCE, true, pinConfirmed = true, log = false) }
        assertTrue(ArmLive.view.value.on(QuietBreakout.SOURCE))
        runBlocking { ArmLive.setLive(QuietBreakout.SOURCE, false, pinConfirmed = false, log = false) }
        assertFalse("off is one tap", ArmLive.view.value.on(QuietBreakout.SOURCE))
    }

    @Test fun theEraseTakesItsBook() {
        boughtCall()
        assertTrue(QuietBreakoutArm.holdsForErase())
        assertTrue(QuietBreakoutArm.filesForErase().any { it.exists() })
        QuietBreakoutArm.wipeForErase()
        assertTrue(QuietBreakoutArm.filesForErase().none { it.exists() })
        assertFalse(QuietBreakoutArm.holdsForErase())
        // An erase leaves its live copy's Trade live off.
        assertFalse(ArmLive.view.value.on(QuietBreakout.SOURCE))
    }
}
