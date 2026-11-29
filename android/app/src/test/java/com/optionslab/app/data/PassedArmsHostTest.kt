package com.optionslab.app.data

import com.optionslab.app.ira.Autopilot
import com.optionslab.app.security.SecurePrefs
import com.optionslab.app.testing.AutomationSupport
import com.optionslab.app.testing.FakeKite
import com.optionslab.app.testing.FakeUpstox
import com.optionslab.app.testing.NetworkGuard
import com.optionslab.app.testing.RobolectricTest
import com.optionslab.engine.IST
import com.optionslab.engine.Right
import com.optionslab.engine.Upstox
import com.optionslab.engine.orb.Bar
import com.optionslab.engine.orb.BreadthDonchianArm
import com.optionslab.engine.orb.DonchianArm
import com.optionslab.engine.orb.OovArm
import com.optionslab.engine.orb.PassedArms
import com.optionslab.engine.orb.R72Picker
import com.optionslab.engine.orb.Solo2
import com.optionslab.ira.AutoChange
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
import java.io.File
import java.time.Clock
import java.time.LocalDate
import java.time.LocalTime

/**
 * The paper arms that passed research ([PassedArmsHost], 15 Oct, Boss: "Both") are PAPER ONLY: with the app in Live, logged in
 * to Zerodha and real orders allowed, R51 Donchian 20 and R52 Open outside value buy their 09:20 signals on paper - not one
 * order at Zerodha - and their exits (stop, target, time) sell them; the update switches all three on once (logged, undone in
 * one tap); a restart restores what they hold first; the kill switch refuses an entry; an index's expiry day trades nothing;
 * Solo 2.0's model is read from the assets once and scores its candidates (one trade a day at most); a forward bar that fails
 * switches its arm off by itself.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class PassedArmsHostTest : RobolectricTest() {
    @get:org.junit.Rule val watchdog = com.optionslab.app.testing.AutomationWatchdog()
    private lateinit var upstox: FakeUpstox
    private lateinit var kite: FakeKite
    private lateinit var day: LocalDate
    private val niftyKey = Upstox.INDEX_KEYS.getValue("NIFTY")
    private val ce = "NSE_FO|PA25050CE"
    private val pe = "NSE_FO|PA25150PE"
    private val bookFile get() = File(context.filesDir, "passed_arms.vault")

    private fun at(t: LocalTime, seconds: Long = 20) {
        Market.testClock = Clock.fixed(day.atTime(t).plusSeconds(seconds).atZone(IST).toInstant(), IST)
    }

    private fun tick(t: LocalTime, seconds: Long = 20) { at(t, seconds); runBlocking { PassedArmsHost.tick() } }

    private fun minutes(key: String, until: LocalTime, px: (LocalTime) -> Double) {
        val out = ArrayList<FakeUpstox.Candle>()
        var t = LocalTime.of(9, 15)
        while (t.isBefore(until)) { val c = px(t); out += FakeUpstox.Candle(t, c, c + 1, c - 1, c); t = t.plusMinutes(1) }
        upstox.minutes[key] = out
    }

    /** NIFTY yesterday: flat at 25,000 all day (high 25,001, low 24,999): its value area is about 24,995 - 25,005. */
    private fun yesterday(): List<Bar> {
        val d = day.minusDays(1)
        return (0 until 375).map { Bar(d.atTime(9, 15).plusMinutes(it.toLong()), 25_000.0, 25_001.0, 24_999.0, 25_000.0) }
    }

    @Before fun up() {
        upstox = FakeUpstox()
        kite = FakeKite()
        kite.login(live = true)
        AutomationSupport.liveSettings()
        AutomationSupport.security(compromised = false)
        SecurePrefs.put("jarvis.trades.paper.v3", false)
        if (Autopilot.enabled()) { Autopilot.resetForTest(); Autopilot.init(context); Autopilot.testLive = false }
        day = AutomationSupport.tradingDayAt(9, 20).toLocalDate()
        at(LocalTime.of(9, 0))
        // NIFTY expires in a week (today is not its expiry day): the 25,050 CE and the 25,150 PE are listed, lot 65.
        val exp = day.plusDays(7)
        AutomationSupport.contracts(context, listOf(
            Upstox.Contract("NIFTY", exp, 25_050.0, Right.CE, 65, ce, "NIFTY-PA-25050CE"),
            Upstox.Contract("NIFTY", exp, 25_150.0, Right.PE, 65, pe, "NIFTY-PA-25150PE"),
            Upstox.Contract("NIFTY", exp.plusDays(7), 25_000.0, Right.CE, 65, "NSE_FO|PANEXT", "NIFTY-PA-NEXT")))
        PassedArmsHost.testHistory = { u -> if (u == "NIFTY") yesterday() else emptyList() }
        PassedArmsHost.testDaily = { emptyList() }
        runBlocking { PassedArmsHost.prefetchNow(day) }
        OrphanWatch.wipe()
        kite.requests.clear()
    }

    @After fun down() {
        com.optionslab.ira.ArmExits.clear()
        Market.testClock = null
        PassedArmsHost.testNoAutoOn = true
        if (Autopilot.enabled()) Autopilot.resetForTest()
        kite.close(); upstox.close()
        assertEquals("no test may reach the internet", emptyList<String>(), NetworkGuard.blocked.toList())
    }

    private fun view() = runBlocking { PassedArmsHost.refresh() }
    private fun only(source: String) { for (s in PassedArmsHost.SOURCES) runBlocking { PassedArmsHost.setArmed(s, s == source, log = false) } }

    /** Nothing at Zerodha (18 Oct: these tests leave the arms' "Trade live" unset, which the tests' app counts as off). */
    private fun assertNothingAtZerodha() {
        assertEquals("no order at Zerodha", emptyList<FakeKite.Req>(), kite.placed)
        assertEquals("nothing written at Zerodha", emptyList<FakeKite.Req>(), kite.writes)
    }

    /** NIFTY today: 25,000 at 09:15-09:18, then [open] from 09:19 on; the CE at [call] and the PE at [put] by minute. */
    private fun market(until: LocalTime, open: Double = 25_100.0, call: (LocalTime) -> Double = { 100.0 }, put: (LocalTime) -> Double = { 90.0 }, firstOpen: Double = 25_000.0) {
        minutes(niftyKey, until) { t -> if (t.isBefore(LocalTime.of(9, 19))) firstOpen else open }
        minutes(ce, until, call)
        minutes(pe, until, put)
    }

    // ---- switched on once by the update; logged; one tap off ------------------------------------------------------------------

    @Test fun theUpdateSwitchesAllThreeOnOnceOnPaperAndNeverAgain() {
        PassedArmsHost.testNoAutoOn = false
        PassedArmsHost.wipe(); bookFile.delete()
        val v = view()
        // 19 Oct set R51 to record only; 30 Oct switched every record-only arm ON again: all four on.
        assertTrue(PassedArmsHost.SOURCES.all { v.on(it) })
        assertEquals(3, v.log.count { "switched on once by the 15 Oct update" in it && PassedArms.PASSED in it })
        assertTrue(PassedArmsHost.diagLine().contains("on (paper; live through the live gates)") && PassedArmsHost.diagLine().contains(PassedArms.PASSED))
        assertEquals("${DonchianArm.LABEL} off: it runs in shadow (would-be trades, nothing bought).", runBlocking { PassedArmsHost.setArmed(DonchianArm.SOURCE, false) })
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        // (30 Oct: off is shadow - "recording".)
        assertFalse(view().on(DonchianArm.SOURCE)); assertTrue(view().recording(DonchianArm.SOURCE))
        assertTrue(view().on(OovArm.SOURCE))
        // Three by the 15 Oct update, R72 Breadth Donchian by its own (16 Oct): four lines, never again.
        assertEquals(4, view().log.count { "switched on once" in it })
        // A book that cannot be read is never switched on by itself.
        PassedArmsHost.wipe(); bookFile.writeText("not a vault"); AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(PassedArmsHost.SOURCES.none { view().on(it) })
    }

    /**
     * 25 Oct (app audit): a read of the book that fails for a moment (a Keystore hiccup) is not a damaged file: the book is never
     * set aside for it (that switched every arm off and forgot what they held), nothing is cached, and the next read finds the
     * arms as they were. A file that fails authentication is still set aside.
     */
    @Test fun aReadThatFailsForAMomentNeverEmptiesTheBook() {
        only(OovArm.SOURCE)
        assertTrue(PassedArmsHost.awaitWrites(20_000L))
        assertTrue(bookFile.exists())
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        PassedArmsHost.testRead = { throw java.security.ProviderException("keystore busy") }
        try {
            assertTrue("the read is thrown, not an empty book", runCatching { runBlocking { PassedArmsHost.refresh() } }.isFailure)
            assertTrue("a switch flip waits for a readable book", runCatching { runBlocking { PassedArmsHost.setArmed(DonchianArm.SOURCE, true, log = false) } }.isFailure)
        } finally { PassedArmsHost.testRead = null }
        assertTrue("never set aside", bookFile.exists())
        assertTrue(context.filesDir.listFiles().orEmpty().none { it.name.startsWith("passed_arms.vault.unreadable") })
        val v = view()
        assertTrue("the arm is still on", v.on(OovArm.SOURCE))
        assertFalse(v.on(DonchianArm.SOURCE))
        // A failure that does not clear: after a few in a row the book is set aside as before (the orphan watch takes back what is held).
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        PassedArmsHost.testRead = { throw java.security.ProviderException("the key is gone") }
        try {
            repeat(PassedArmsHost.READ_FAILS_BEFORE_ASIDE - 1) { assertTrue(runCatching { runBlocking { PassedArmsHost.refresh() } }.isFailure) }
            assertTrue(bookFile.exists())
            assertTrue("set aside on the last one", runCatching { runBlocking { PassedArmsHost.refresh() } }.isSuccess)
        } finally { PassedArmsHost.testRead = null }
        assertTrue(context.filesDir.listFiles().orEmpty().any { it.name.startsWith("passed_arms.vault.unreadable") })
        assertTrue(PassedArmsHost.SOURCES.none { view().on(it) })
        // Bytes that fail authentication: set aside, as before (and never switched on by themselves).
        PassedArmsHost.wipe(); bookFile.writeText("not a vault"); AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(PassedArmsHost.SOURCES.none { view().on(it) })
        assertTrue(context.filesDir.listFiles().orEmpty().any { it.name.startsWith("passed_arms.vault.unreadable") })
    }

    /**
     * 25 Oct (merge review): a book whose read failed is not read yet, and the watch must still come back for it (outside the
     * trading window too), or the set-aside after [PassedArmsHost.READ_FAILS_BEFORE_ASIDE] failures is never reached and the
     * arms stay unread all day. Once it reads, an idle book with nothing held wants no pass out of hours.
     */
    @Test fun aBookNotReadYetWantsAPassUntilItReads() {
        only(OovArm.SOURCE)
        assertTrue(PassedArmsHost.awaitWrites(20_000L))
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        PassedArmsHost.testRead = { throw java.security.ProviderException("keystore busy") }
        try {
            assertTrue(runCatching { runBlocking { PassedArmsHost.refresh() } }.isFailure)
            assertTrue("unread: the watch comes back for it, even at midnight", PassedArmsHost.wantsPass(minute = 0))
        } finally { PassedArmsHost.testRead = null }
        runBlocking { PassedArmsHost.refresh() }
        assertTrue(view().on(OovArm.SOURCE))
        assertFalse("read, nothing held, out of hours: no pass", PassedArmsHost.wantsPass(minute = 0))
    }

    @Test fun theChangeLogsUndoSwitchesAnArmOffAndOnlyIt() {
        only(DonchianArm.SOURCE)
        val on = AutoChange.passedArmOn(DonchianArm.SOURCE, DonchianArm.LABEL, DonchianArm.RESEARCH_ID)
        assertNull(Autopilot.apply(on.copy(target = "paperarm:other"), false))
        assertEquals("${DonchianArm.LABEL} off: it runs in shadow (would-be trades, nothing bought).", Autopilot.apply(AutoChange.inverse(on, "undone by you"), false))
        assertFalse(view().on(DonchianArm.SOURCE))
        assertTrue(Autopilot.apply(on, false)!!.contains("live gates"))
        assertTrue(view().on(DonchianArm.SOURCE))
        assertFalse(view().on(OovArm.SOURCE))
    }

    // ---- R51 Donchian 20 ---------------------------------------------------------------------------------------------------

    @Test fun aDonchianBreakAtTheOpenBuysThe1ItmCallOnPaperAndItsStopSellsIt() {
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20))
        tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals(DonchianArm.SOURCE, p.arm); assertEquals("CE", p.right); assertEquals(65, p.qty)
        assertTrue(p.symbol, p.symbol.contains("25050"))
        assertTrue("paid the spread", p.entry >= 100.0)
        assertTrue(Paper.state.positions.any { it.symbol == p.symbol && it.quantity == 65 })
        assertNothingAtZerodha()
        // The bar is decided once: the next pass buys nothing more.
        market(LocalTime.of(9, 21)); tick(LocalTime.of(9, 21))
        assertEquals(1, PassedArmsHost.view.value.open.count { it.shadow != PassedArmsHost.SHADOW_OFF })
        // 09:24 trades at 84 (under -15%): the stop sells it in the minute lane.
        market(LocalTime.of(9, 25), call = { t -> if (t.isBefore(LocalTime.of(9, 24))) 100.0 else 84.0 })
        at(LocalTime.of(9, 25)); runBlocking { PassedArmsHost.manageOnly() }
        val sold = PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals("stop", sold.why)
        assertTrue("${sold.net}", sold.net!! < 0)
        assertEquals(0, Paper.state.positions.filter { it.symbol == p.symbol }.sumOf { it.quantity })
        // Its own record, read back from its own file.
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertEquals(1, view().closedOf(DonchianArm.SOURCE).size)
        assertTrue(view().forwardLine(DonchianArm.SOURCE).startsWith("Forward test: 1 of 40"))
        assertNothingAtZerodha()
    }

    /**
     * 18 Oct (Boss: every paper strategy present for live too): in Live with AI trades on and R51's "Trade live" on (its default), the
     * same break also buys the same option and lot at Zerodha, its -15% stop resting there as an SL order; the paper stop's exit
     * then sells the live trade too, the Zerodha stop taken out first. The paper record stays the paper book's.
     */
    @Test fun inLiveWithTradeLiveOnTheBreakAlsoTradesAtZerodhaAndThePaperStopSellsItThere() {
        com.optionslab.app.data.ArmLive.testDefaultOff = false
        com.optionslab.app.data.ArmLive.testSync = true
        // Out of shadow with Boss's PIN (every arm starts in shadow).
        runBlocking { com.optionslab.app.data.ArmLive.setShadow(DonchianArm.SOURCE, false, pinConfirmed = true, log = false) }
        val sym = "NIFTY26OCT25050CE"
        kite.instruments += FakeKite.Ins(26_000_001, sym, "NIFTY", day.plusDays(7), 25_050.0, "CE", 65)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        File(context.filesDir, "kite_instruments.json").delete()
        runBlocking { Broker.instruments() }
        kite.requests.clear()
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        val (buy, stop) = kite.placed
        // (19 Nov 2026, Boss: "Go": the arms' live buy goes as a marketable LIMIT, the offer plus its buffer.)
        assertEquals(mapOf("tradingsymbol" to sym, "transaction_type" to "BUY", "order_type" to "LIMIT", "quantity" to "65", "tag" to "iraarm"),
            buy.form.filterKeys { it in setOf("tradingsymbol", "transaction_type", "order_type", "quantity", "tag") })
        assertEquals(mapOf("transaction_type" to "SELL", "order_type" to "SL", "trigger_price" to "85.00", "quantity" to "65"),
            stop.form.filterKeys { it in setOf("transaction_type", "order_type", "trigger_price", "quantity") })
        val live = com.optionslab.app.data.ArmLive.view.value.open.single()
        assertEquals(DonchianArm.SOURCE, live.key)
        // 09:24 trades at 84: the paper stop sells it, and its live trade follows (the Zerodha stop out first).
        market(LocalTime.of(9, 25), call = { t -> if (t.isBefore(LocalTime.of(9, 24))) 100.0 else 84.0 })
        kite.quote("NFO:$sym", 86.0, 85.95, 86.05)
        at(LocalTime.of(9, 25)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("stop", PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }.why)
        runBlocking { com.optionslab.app.data.ArmLive.watch() }
        assertEquals("CANCELLED", kite.order(live.stopOrderId!!).status)
        assertEquals("the live trade closed with its paper trade", "stop", com.optionslab.app.data.ArmLive.view.value.closed.single().why)
        assertEquals("flat at Zerodha, never short", 0, kite.positions["NFO:$sym:MIS"]?.first ?: 0)
        // Its paper record is the paper book's alone; the live one is the live path's.
        assertEquals(1, view().closedOf(DonchianArm.SOURCE).size)
        assertTrue(p.symbol != sym)
    }

    /**
     * 19 Nov 2026 (audit batch 2, B2-B): R51's paper stop sale finds the paper book already flat (another paper close got there first): its
     * live copy is still sold by that stop - exactly once, booked "stop" - and the paper trade is booked closed elsewhere.
     */
    @Test fun aStopThatLosesTheRaceToAPaperCloseStillSellsTheLiveCopyOnce() {
        com.optionslab.app.data.ArmLive.testDefaultOff = false
        com.optionslab.app.data.ArmLive.testSync = true
        runBlocking { com.optionslab.app.data.ArmLive.setShadow(DonchianArm.SOURCE, false, pinConfirmed = true, log = false) }
        val sym = "NIFTY26OCT25050CE"
        kite.instruments += FakeKite.Ins(26_000_001, sym, "NIFTY", day.plusDays(7), 25_050.0, "CE", 65)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        File(context.filesDir, "kite_instruments.json").delete()
        runBlocking { Broker.instruments() }
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val live = com.optionslab.app.data.ArmLive.view.value.open.single()
        market(LocalTime.of(9, 25), call = { t -> if (t.isBefore(LocalTime.of(9, 24))) 100.0 else 84.0 })
        kite.quote("NFO:$sym", 86.0, 85.95, 86.05)
        try {
            Paper.testBeforeExit = { c -> Paper.close(c.symbol, "MIS") }
            at(LocalTime.of(9, 25)); runBlocking { PassedArmsHost.manageOnly() }
        } finally { Paper.testBeforeExit = null }
        runBlocking { com.optionslab.app.data.ArmLive.watch() }
        at(LocalTime.of(9, 25), 20); runBlocking { PassedArmsHost.manageOnly() }       // the next look books the paper trade
        runBlocking { com.optionslab.app.data.ArmLive.watch() }
        assertEquals("closed_elsewhere", PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }.why)
        assertEquals("CANCELLED", kite.order(live.stopOrderId!!).status)
        assertEquals("sold by the arm's own stop", "stop", com.optionslab.app.data.ArmLive.view.value.closed.single().why)
        assertEquals("exactly once", 1, kite.placed.count { it.form["transaction_type"] == "SELL" && it.form["order_type"] == "MARKET" })
        assertEquals("flat at Zerodha, never short", 0, kite.positions["NFO:$sym:MIS"]?.first ?: 0)
    }

    /**
     * 18 Oct (Boss: "add a shadow button"): end to end, in Live with AI trades and Trade live on but R51 in SHADOW (its default), the
     * same break sends nothing to Zerodha: its live path records a shadow trade, which closes with the paper stop.
     */
    @Test fun inShadowTheBreakSendsNothingAndItsShadowTradeFollowsThePaperStop() {
        com.optionslab.app.data.ArmLive.testDefaultOff = false
        com.optionslab.app.data.ArmLive.testSync = true
        val sym = "NIFTY26OCT25050CE"
        kite.instruments += FakeKite.Ins(26_000_001, sym, "NIFTY", day.plusDays(7), 25_050.0, "CE", 65)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        File(context.filesDir, "kite_instruments.json").delete()
        runBlocking { Broker.instruments() }
        kite.requests.clear()
        // 30 Oct: live shadow starts off now - Boss puts this arm in shadow himself (no PIN).
        runBlocking { com.optionslab.app.data.ArmLive.setShadow(DonchianArm.SOURCE, true, pinConfirmed = false, log = false) }
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        assertEquals(1, PassedArmsHost.view.value.open.count { it.shadow == null })
        assertTrue("nothing sent in shadow", kite.placed.isEmpty())
        val sh = com.optionslab.app.data.ArmLive.view.value.openShadow.single()
        assertEquals(DonchianArm.SOURCE, sh.key); assertEquals(65, sh.qty)
        market(LocalTime.of(9, 25), call = { t -> if (t.isBefore(LocalTime.of(9, 24))) 100.0 else 84.0 })
        kite.quote("NFO:$sym", 84.0, 83.95, 84.05)
        at(LocalTime.of(9, 25)); runBlocking { PassedArmsHost.manageOnly() }
        runBlocking { com.optionslab.app.data.ArmLive.watch() }
        val c = com.optionslab.app.data.ArmLive.view.value.shadowClosed.single()
        assertEquals("stop", c.why)
        assertTrue("still nothing sent", kite.placed.isEmpty())
        assertEquals(1, com.optionslab.app.data.ArmLive.view.value.shadowRecord(DonchianArm.SOURCE).trades)
    }

    /** 16 Oct (Boss: "+50% profit, still not selling"): the position popup's Exits line is the arm's own stop, target and time. */
    @Test fun theOpenTradesExitsAreInThePopupsLineUntilItCloses() {
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        val out = p.entryMinute.plusMinutes(30).toLocalTime()
        assertEquals("stop %.2f · target %.2f · time %02d:%02d".format(java.util.Locale.ENGLISH, p.entry * 0.85, p.entry * 1.3, out.hour, out.minute),
            com.optionslab.ira.ArmExits.line(false, p.symbol))
        assertNull("a paper arm's trade is never the Zerodha position's", com.optionslab.ira.ArmExits.line(true, p.symbol))
        market(LocalTime.of(9, 25), call = { t -> if (t.isBefore(LocalTime.of(9, 24))) 100.0 else 84.0 })
        at(LocalTime.of(9, 25)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("stop", PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }.why)
        assertNull("closed: no exits", com.optionslab.ira.ArmExits.line(false, p.symbol))
    }

    @Test fun theExitsOfALockedTradeTheSquareOffAndSoloTwosIndexStop() {
        val t0 = day.atTime(14, 50)
        val oov = PassedArmsHost.Pos(OovArm.SOURCE, "NIFTY", "X", "CE", 65, 100.0, t0, null)
        // Before +40%: the -30% stop and the lock to come; the 60 minutes run past the 15:10 square-off, so 15:10.
        val before = PassedArmsHost.exitsOf(oov, null)
        assertEquals(70.0, before.stop!!, 1e-9); assertNull(before.target)
        assertEquals(OovArm.EXITS.squareOff, before.at)
        assertEquals("+10% locked once +40%", before.note)
        // R64's lock (16 Oct): no target, breakeven worded (never "+NaN%").
        val lk = PassedArmsHost.exitsOf(oov.copy(lock = true), null)
        assertNull(lk.target); assertEquals("breakeven locked once +30%", lk.note)
        // The lock earned: the stop is raised to it.
        val locked = PassedArmsHost.exitsOf(oov, "${t0.plusMinutes(5)}|110.0")
        assertEquals(110.0, locked.stop!!, 1e-9); assertEquals("lock held", locked.note)
        // Donchian: no lock steps, no note.
        val d = PassedArmsHost.exitsOf(oov.copy(arm = DonchianArm.SOURCE, entryTime = day.atTime(10, 15, 30)), null)
        assertEquals(LocalTime.of(10, 45), d.at); assertNull(d.note); assertEquals(130.0, d.target!!, 1e-9)
        // Solo 2.0's S1: out on the index, by 14:30.
        val s1 = PassedArmsHost.exitsOf(oov.copy(arm = Solo2.SOURCE, setup = Solo2.Setup.S1.key, idx = 25_000.0, atr = 100.0), null)
        assertNull(s1.stop); assertNull(s1.target); assertEquals(LocalTime.of(14, 30), s1.at)
        assertTrue(s1.note!!, s1.note!!.startsWith("stop on the index at "))
        assertEquals("stop on the index, breakeven lock", PassedArmsHost.exitsOf(oov.copy(arm = Solo2.SOURCE, setup = Solo2.Setup.S1.key), null).note)
    }

    @Test fun theTargetAndTheThirtyMinuteExit() {
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        // Up to 131 at 09:30 (above +30%): sold, booked at the target at most.
        market(LocalTime.of(9, 31), call = { t -> if (t.isBefore(LocalTime.of(9, 30))) 105.0 else 140.0 })
        at(LocalTime.of(9, 31)); runBlocking { PassedArmsHost.manageOnly() }
        val sold = PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals("target", sold.why)
        assertTrue("${sold.exit}", sold.exit!! <= PassedArms.targetLevel(p.entry, DonchianArm.EXITS)!! + 1e-9)
        assertTrue(sold.net!! > 0)
    }

    // ---- R64's 30-60-100 lock (16 Oct, Boss's choice: "All three") ------------------------------------------------------------------

    @Test fun theUpdateSwitchesTheLockOnOnceAndTheChangeLogsUndoSwitchesItOff() {
        PassedArmsHost.testNoAutoOn = false
        PassedArmsHost.wipe(); bookFile.delete()
        assertTrue(view().lockOn)
        assertEquals(1, view().log.count { "30-60-100 lock turned on by the 16 Oct update" in it })
        // Once only: a restart does not log it again.
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(view().lockOn)
        assertEquals(1, view().log.count { "30-60-100 lock turned on" in it })
        // The change log's Undo switches it off (paper only, no PIN); a change for another target does nothing.
        val on = AutoChange.passedLock(true)
        assertNull(Autopilot.apply(on.copy(target = "lock:other"), false))
        assertTrue(Autopilot.apply(AutoChange.inverse(on, "undone by you"), false)!!.contains("research exits"))
        assertFalse(view().lockOn)
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse("its Undo stays undone after a restart", view().lockOn)
        assertTrue(Autopilot.apply(on, false)!!.contains("is on"))
        assertTrue(view().lockOn)
        // A book that cannot be read is never switched on by itself.
        PassedArmsHost.wipe(); bookFile.writeText("not a vault"); AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse(view().lockOn)
    }

    @Test fun withTheLockABigMoverIsHeldPastThirtyPercentAndTheLockSellsIt() {
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setLock(true) }
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertTrue("it entered with the lock", p.lock)
        // Up to 141 at 09:30 (+40%): the research exits would sell at the +30% target; with the lock it is held.
        market(LocalTime.of(9, 32), call = { t -> if (t.isBefore(LocalTime.of(9, 30))) 105.0 else 140.0 })
        at(LocalTime.of(9, 32)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals(1, PassedArmsHost.view.value.open.count { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertTrue(PassedArmsHost.view.value.closed.isEmpty())
        // A restart keeps the rule it entered with.
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(view().open.single().lock)
        // 09:33 trades at 95: under breakeven (the fill plus the round-trip charges), locked since +30% - sold by the lock.
        market(LocalTime.of(9, 34), call = { t -> if (t.isBefore(LocalTime.of(9, 30))) 105.0 else if (t.isBefore(LocalTime.of(9, 33))) 140.0 else 95.0 })
        at(LocalTime.of(9, 34)); runBlocking { PassedArmsHost.manageOnly() }
        val sold = PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals("lock", sold.why)
        // Labelled apart, so the research-exit record stays separable.
        assertTrue(PassedArmsHost.tradeLine(sold, emptyMap()).endsWith("30-60-100 lock"))
        assertTrue(PassedArmsHost.diagLine().contains("1 closed on it"))
        assertEquals(0, Paper.state.positions.filter { it.symbol == p.symbol }.sumOf { it.quantity })
        assertNothingAtZerodha()
    }

    @Test fun anOpenTradeKeepsTheExitsItEnteredWith() {
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setLock(false) }
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertFalse(p.lock)
        // The lock switched on while it is held: it still sells at its +30% target.
        assertEquals("The 30-60-100 lock is on for new paper trades.", runBlocking { PassedArmsHost.setLock(true) })
        assertEquals("The 30-60-100 lock is already on (paper only).", runBlocking { PassedArmsHost.setLock(true) })
        market(LocalTime.of(9, 31), call = { t -> if (t.isBefore(LocalTime.of(9, 30))) 105.0 else 140.0 })
        at(LocalTime.of(9, 31)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("target", PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }.why)
        // Switched off while a locked trade is held: the note says it keeps its lock.
        runBlocking { PassedArmsHost.setLock(false) }
        assertTrue(view().log.last().contains("30-60-100 lock off"))
    }

    // ---- R66's L25: +5% locked once +25% (16 Oct, Boss's choice: "Select the best") ------------------------------------------

    @Test fun theUpdateSwitchesL25OnOnceAndItsOwnUndoSwitchesItOff() {
        PassedArmsHost.testNoAutoOn = false
        PassedArmsHost.wipe(); bookFile.delete()
        assertTrue(view().l25On); assertTrue(view().lockOn)
        assertEquals(1, view().log.count { "L25 turned on by the 16 Oct update" in it })
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(view().l25On)
        assertEquals(1, view().log.count { "L25 turned on" in it })
        assertTrue(PassedArmsHost.diagLine().contains("L25 +5% once +25% on for new trades"))
        // Its own Undo (another target than the lock's): the step off, the lock stays on; paper only, no PIN.
        val on = AutoChange.passedL25(true)
        assertTrue(Autopilot.apply(AutoChange.inverse(on, "undone by you"), false)!!.contains("plain 30-60-100 lock"))
        assertFalse(view().l25On); assertTrue(view().lockOn)
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse("its Undo stays undone after a restart", view().l25On)
        assertTrue(PassedArmsHost.diagLine().contains("L25 +5% once +25% off for new trades"))
        assertTrue(Autopilot.apply(on, false)!!.contains("is on"))
        assertTrue(view().l25On)
        // The lock's Undo leaves the step's switch alone (it acts only with the lock: said so).
        assertTrue(Autopilot.apply(AutoChange.inverse(AutoChange.passedLock(true), "undone by you"), false)!!.contains("research exits"))
        assertTrue(view().l25On); assertFalse(view().lockOn)
        assertTrue(PassedArmsHost.diagLine().contains("acts only with the lock, which is off"))
        // A book that cannot be read is never switched on by itself.
        PassedArmsHost.wipe(); bookFile.writeText("not a vault"); AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse(view().l25On)
    }

    /** NIFTY's CE: 100 until 09:30, [peak] 09:30 - 09:32, then [after] (the minute candles' high is the close + 1). */
    private fun ride(until: LocalTime, peak: Double, after: Double) =
        market(until, call = { t -> if (t.isBefore(LocalTime.of(9, 30))) 100.0 else if (t.isBefore(LocalTime.of(9, 33))) peak else after })

    @Test fun withL25ATradeThatWasPlus25AndCameBackSellsAtAboutPlus5EvenAfterARestart() {
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setLock(true); PassedArmsHost.setL25(true) }
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertTrue("it entered with the lock and the step", p.lock && p.l25)
        assertTrue(PassedArmsHost.tradeLine(p, emptyMap()).contains("30-60-100 lock + L25"))
        // The popup before +25%: "+5% locked once +25%".
        assertTrue(com.optionslab.ira.ArmExits.line(false, p.symbol)!!, com.optionslab.ira.ArmExits.line(false, p.symbol)!!.contains("+5% locked once +25%"))
        // 09:30 - 09:32 at 126 (high 127: past +25%, under +30%): +5% earned, nothing sold.
        val peak = p.entry * 1.26
        ride(LocalTime.of(9, 33), peak, peak)
        at(LocalTime.of(9, 33)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals(1, view().open.count { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertTrue(com.optionslab.ira.ArmExits.line(false, p.symbol)!!.contains("lock held"))
        // A restart in the middle of the trade: it keeps the ladder it entered with, and the lock it earned.
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(view().open.single().l25)
        // 09:33 on at +5.5% (its low a rupee under, below +5%): through the +5% lock - sold by the lock at about +5%.
        ride(LocalTime.of(9, 35), peak, p.entry * 1.055)
        at(LocalTime.of(9, 35)); runBlocking { PassedArmsHost.manageOnly() }
        val sold = view().closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals("lock", sold.why)
        assertTrue("${sold.exit} vs ${p.entry}", sold.exit!! in p.entry * 1.02..p.entry * 1.07)
        assertTrue(PassedArmsHost.tradeLine(sold, emptyMap()).endsWith("30-60-100 lock + L25"))
        assertTrue(PassedArmsHost.diagLine().contains("1 closed on it"))
        assertEquals(0, Paper.state.positions.filter { it.symbol == p.symbol }.sumOf { it.quantity })
        assertNothingAtZerodha()
    }

    @Test fun withoutL25OrForATradeEnteredBeforeItTheSameRideIsHeld() {
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setLock(true); PassedArmsHost.setL25(false) }
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertTrue(p.lock); assertFalse(p.l25)
        assertTrue(com.optionslab.ira.ArmExits.line(false, p.symbol)!!.contains("breakeven locked once +30%"))
        // Switched on while it is held: this trade keeps the plain A4 ladder (open trades keep the exits they entered with).
        assertEquals("The +5% once +25% step is on for new paper trades.", runBlocking { PassedArmsHost.setL25(true) })
        assertEquals("The +5% once +25% step is already on (paper only).", runBlocking { PassedArmsHost.setL25(true) })
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse("an older trade reads as the plain A4 ladder", view().open.single().l25)
        val peak = p.entry * 1.26
        ride(LocalTime.of(9, 35), peak, p.entry * 1.055)
        at(LocalTime.of(9, 35)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("A4 alone: +26% then +5.5% is still held (its stop is −15%)", 1, view().open.count { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertTrue(view().closed.isEmpty())
        runBlocking { PassedArmsHost.setL25(false) }
        assertTrue(view().log.last().contains("L25 off"))
        assertNothingAtZerodha()
    }

    @Test fun l25WordsInThePopupTheBuyNoticeAndJarvis() {
        val t0 = day.atTime(10, 0)
        val oov = PassedArmsHost.Pos(OovArm.SOURCE, "NIFTY", "X", "CE", 65, 100.0, t0, null, lock = true, l25 = true)
        val e = PassedArmsHost.exitsOf(oov, null)
        assertNull(e.target); assertEquals(70.0, e.stop!!, 1e-9); assertEquals("+5% locked once +25%", e.note)
        val held = PassedArmsHost.exitsOf(oov, "${t0.plusMinutes(5)}|105.0")
        assertEquals(105.0, held.stop!!, 1e-9); assertEquals("lock held", held.note)
        // The plain A4 ladder is still worded as before.
        assertEquals("breakeven locked once +30%", PassedArmsHost.exitsOf(oov.copy(l25 = false), null).note)
        // Solo 2.0's S1 keeps its index exits, with the premium ladder beside them.
        val s1 = oov.copy(arm = Solo2.SOURCE, setup = Solo2.Setup.S1.key)
        assertEquals("stop on the index, breakeven lock; on the premium, +5% locked once +25%", PassedArmsHost.exitsOf(s1, null).note)
        assertEquals("stop on the index, breakeven lock; premium lock held", PassedArmsHost.exitsOf(s1, "${t0.plusMinutes(5)}|105.0").note)
        assertEquals("stop on the index, breakeven lock", PassedArmsHost.exitsOf(s1.copy(lock = false, l25 = false), null).note)
        // Jarvis: the exits new trades enter with.
        val f = PassedArmsHost.facts(PassedArmsHost.View(lockOn = true, l25On = true))
        assertTrue(f.exits!!, f.exits!!.contains("+5% locked once +25%"))
        assertTrue(PassedArmsHost.facts(PassedArmsHost.View(lockOn = true)).exits!!.contains("breakeven locked once +30%"))
    }

    @Test fun nothingOnTheIndexsOwnExpiryDayAndTheKillSwitchRefuses() {
        only(DonchianArm.SOURCE)
        // The kill switch: the break is not bought (refused), nothing placed.
        AppSettings.save(AppSettings.load().copy(guardKill = true))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        assertTrue(PassedArmsHost.view.value.open.none { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertTrue(PassedArmsHost.view.value.status["${DonchianArm.SOURCE}|NIFTY"].orEmpty().contains("kill switch"))
        AppSettings.save(AppSettings.load().copy(guardKill = false))
        // Today is NIFTY's expiry: no trade at all.
        AutomationSupport.contracts(context, listOf(Upstox.Contract("NIFTY", day, 25_050.0, Right.CE, 65, ce, "NIFTY-PA-25050CE")))
        market(LocalTime.of(9, 25)); tick(LocalTime.of(9, 25))
        assertTrue(PassedArmsHost.view.value.open.none { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertEquals("its expiry day: no trades", PassedArmsHost.view.value.status["${DonchianArm.SOURCE}|NIFTY"])
        assertTrue(Paper.state.orders.isEmpty())
    }

    // ---- R52 Open outside value --------------------------------------------------------------------------------------------

    @Test fun openingAboveYesterdaysValueBuysTheCallAt0920AndItsSixtyMinutesSellIt() {
        only(OovArm.SOURCE)
        market(LocalTime.of(9, 20), firstOpen = 25_100.0)
        tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals(OovArm.SOURCE, p.arm); assertEquals("CE", p.right)
        // 60 minutes later (10:20): out on the time stop.
        market(LocalTime.of(10, 21), firstOpen = 25_100.0, call = { 104.0 })
        at(LocalTime.of(10, 21)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("time", PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }.why)
        // One trade per index a day: nothing more.
        tick(LocalTime.of(10, 25))
        assertTrue(PassedArmsHost.view.value.open.none { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertNothingAtZerodha()
    }

    @Test fun openingInsideValueTradesNothingAndAMissedWindowIsSaid() {
        only(OovArm.SOURCE)
        market(LocalTime.of(9, 20), firstOpen = 25_000.0, open = 25_000.0)
        tick(LocalTime.of(9, 20))
        assertTrue(PassedArmsHost.view.value.open.none { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertTrue(PassedArmsHost.view.value.status["${OovArm.SOURCE}|NIFTY"].orEmpty().contains("inside"))
    }

    // ---- restart, positions first --------------------------------------------------------------------------------------------

    @Test fun aRestartRestoresTheOpenTradeFirstAndItsStopStillSells() {
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        assertEquals(1, PassedArmsHost.view.value.open.count { it.shadow != PassedArmsHost.SHADOW_OFF })
        // The app is killed: the start-up's positions-first step reads the book before anything else and finds it open.
        PassedArmsHost.wipe()
        assertFalse(PassedArmsHost.holding())
        assertTrue(runBlocking { PositionsFirst.restore() })
        assertTrue(PassedArmsHost.holding())
        assertTrue(PassedArmsHost.wantsPass(10 * 60))
        market(LocalTime.of(9, 27), call = { t -> if (t.isBefore(LocalTime.of(9, 25))) 100.0 else 80.0 })
        at(LocalTime.of(9, 27)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("stop", PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }.why)
        assertFalse(PassedArmsHost.holding())
    }

    // ---- 16 Oct: a second trade on the same option, and the safety net ----------------------------------------------------------

    /**
     * Boss's 16 Oct day on the test option: a 09:20 break bought, sold at its target at 09:30; a second break at 09:50 (NIFTY
     * 25,100 -> 25,105, the same 1-ITM 25,050 call) bought again at about 120. The call after 09:50 is [after]. The re-entry.
     */
    private fun reEntered(until: LocalTime, after: (LocalTime) -> Double): PassedArmsHost.Pos {
        only(DonchianArm.SOURCE)
        fun index(t: LocalTime) = when { t.isBefore(LocalTime.of(9, 19)) -> 25_000.0; t.isBefore(LocalTime.of(9, 45)) -> 25_100.0; else -> 25_105.0 }
        fun call(t: LocalTime) = when { t.isBefore(LocalTime.of(9, 30)) -> 100.0; t.isBefore(LocalTime.of(9, 45)) -> 140.0
            t.isBefore(LocalTime.of(9, 51)) -> 120.0; else -> after(t) }
        fun upto(t: LocalTime) { minutes(niftyKey, t, ::index); minutes(ce, t, ::call); minutes(pe, t) { 90.0 } }
        upto(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val first = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        upto(LocalTime.of(9, 31)); at(LocalTime.of(9, 31)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("target", PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }.why)
        upto(LocalTime.of(9, 50)); tick(LocalTime.of(9, 50))
        val second = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals(first.symbol, second.symbol)
        assertTrue("its own fill, not the first trade's: ${second.entry}", second.entry >= 120.0 && second.entry < 125.0)
        assertEquals(day.atTime(9, 50), second.entryMinute)
        // Booked in the book's own file at once (a restart now keeps it).
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertEquals(second.orderId, view().open.single().orderId)
        upto(until)
        return second
    }

    @Test fun aReEntryAfterAClosedTradeOnTheSameOptionSellsAtItsOwnTarget() {
        val p = reEntered(LocalTime.of(10, 1)) { t -> if (t.isBefore(LocalTime.of(9, 58))) 130.0 else 160.0 }
        at(LocalTime.of(10, 1)); runBlocking { PassedArmsHost.manageOnly() }
        val sold = PassedArmsHost.view.value.closed.filter { it.orderId == p.orderId }.single()
        assertEquals("target", sold.why)
        assertTrue("${sold.exit}", sold.exit!! <= PassedArms.targetLevel(p.entry, DonchianArm.EXITS)!! + 1e-9)
        assertEquals(2, PassedArmsHost.view.value.closed.size)
        assertFalse(PassedArmsHost.holding())
        assertEquals(0, Paper.state.positions.filter { it.symbol == p.symbol }.sumOf { it.quantity })
        assertNothingAtZerodha()
    }

    @Test fun aReEntrysThirtyMinutesAndItsStop() {
        val p = reEntered(LocalTime.of(10, 21)) { 121.0 }
        at(LocalTime.of(10, 19)); runBlocking { PassedArmsHost.manageOnly() }
        assertTrue("not before its 30 minutes", PassedArmsHost.holding())
        at(LocalTime.of(10, 21)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("time", PassedArmsHost.view.value.closed.single { it.orderId == p.orderId }.why)
    }

    @Test fun aReEntrysStop() {
        val p = reEntered(LocalTime.of(9, 56)) { 100.0 }
        at(LocalTime.of(9, 56)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("stop", PassedArmsHost.view.value.closed.single { it.orderId == p.orderId }.why)
    }

    @Test fun withTheOptionsFeedGoneItsTimeExitStillRuns() {
        val p = reEntered(LocalTime.of(10, 21)) { 121.0 }
        // The option's minutes stop at 09:55 (the feed lost it): no bars after that, the clock still sells it at 10:20.
        upstox.minutes[ce] = upstox.minutes[ce].orEmpty().filter { it.at.isBefore(LocalTime.of(9, 55)) }
        at(LocalTime.of(10, 21)); runBlocking { PassedArmsHost.manageOnly() }
        val v = PassedArmsHost.view.value
        val sold = v.closed.firstOrNull { it.orderId == p.orderId }
        assertTrue(v.status.toString(), sold?.why == "time" || v.status["${DonchianArm.SOURCE}|exit"].orEmpty().startsWith("exit_retry"))
    }

    /** A paper buy of the test call tagged [owner]'s, outside any arm's book (the record lost): the orphan. */
    private fun orphanBuy(owner: String): String {
        val c = Paper.ticketContract("NIFTY", day.plusDays(7), 25_050.0, Right.CE)!!
        val r = runBlocking { Paper.place(c, "BUY", 1, "MARKET", "MIS", null, null) }
        assertTrue(r.message, r.ok)
        runBlocking { Strategies.tagOwner("paper:${r.orderId}", "$owner · entry") }
        return r.orderId!!
    }

    @Test fun anArmsPositionWithNoRecordIsTakenBackWithItsArmsExitsFromItsRealFill() {
        only("none")
        minutes(niftyKey, LocalTime.of(10, 0)) { 25_000.0 }; minutes(ce, LocalTime.of(10, 0)) { 100.0 }
        at(LocalTime.of(10, 0))
        val id = orphanBuy(DonchianArm.LABEL)
        val fill = Paper.state.trades.single { it.orderId == id }
        assertFalse(PassedArmsHost.holding())
        // The first sighting does nothing (an entry may still be being booked); the second, 20 s later, takes it back.
        at(LocalTime.of(10, 1), 0); runBlocking { OrphanWatch.run(context) }
        assertFalse(PassedArmsHost.holding())
        at(LocalTime.of(10, 1), 30); runBlocking { OrphanWatch.run(context) }
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals(DonchianArm.SOURCE, p.arm); assertEquals(id, p.orderId); assertEquals(PassedArmsHost.ADOPT_FILL, p.adopted)
        assertEquals(fill.price.toDouble(), p.entry, 1e-9); assertEquals(fill.timestamp, p.entryTime); assertEquals(65, p.qty)
        assertTrue(PassedArmsHost.view.value.log.last().contains("taken back"))
        // Not taken twice.
        at(LocalTime.of(10, 2)); runBlocking { OrphanWatch.run(context) }
        assertEquals(1, PassedArmsHost.view.value.open.count { it.shadow != PassedArmsHost.SHADOW_OFF })
        // Its arm's own target sells it.
        minutes(ce, LocalTime.of(10, 6)) { t -> if (t.isBefore(LocalTime.of(10, 5))) 100.0 else 140.0 }
        at(LocalTime.of(10, 6)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("target", PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }.why)
        assertNothingAtZerodha()
    }

    @Test fun anotherArmsUnwatchedPositionGetsTheNetsStopAndTargetAndAHandOrderIsLeftAlone() {
        only("none")
        minutes(niftyKey, LocalTime.of(10, 0)) { 25_000.0 }; minutes(ce, LocalTime.of(10, 0)) { 100.0 }
        at(LocalTime.of(10, 0))
        orphanBuy(com.optionslab.engine.orb.HeroTicketRules.OWNER)
        at(LocalTime.of(10, 1), 0); runBlocking { OrphanWatch.run(context) }
        at(LocalTime.of(10, 1), 30); runBlocking { OrphanWatch.run(context) }
        val prot = runBlocking { Protections.active() }.single()
        assertTrue(prot.symbol.contains("25050"))
        assertTrue(Paper.state.orders.count { it.action == "SELL" && (it.status == "open" || it.status == "trigger pending") } >= 1)
        assertFalse("never adopted by the passed arms", PassedArmsHost.holding())
        assertNothingAtZerodha()
    }

    @Test fun aHandBuyIsNeverAnOrphan() {
        only("none")
        minutes(niftyKey, LocalTime.of(10, 0)) { 25_000.0 }; minutes(ce, LocalTime.of(10, 0)) { 100.0 }
        at(LocalTime.of(10, 0))
        orphanBuy(Origins.MANUAL)
        assertTrue(runBlocking { OrphanWatch.find() }.isEmpty())
        at(LocalTime.of(10, 1), 30); runBlocking { OrphanWatch.run(context) }
        assertTrue(runBlocking { Protections.active() }.isEmpty())
        assertFalse(PassedArmsHost.holding())
    }

    // ---- the forward bars ----------------------------------------------------------------------------------------------------

    @Test fun aFailedFortyTradeBarSwitchesTheArmOffByItselfOnce() {
        only(DonchianArm.SOURCE)
        val t0 = day.minusDays(3).atTime(10, 0)
        runBlocking { PassedArmsHost.addClosedForTest(List(40) { i ->
            PassedArmsHost.Pos(DonchianArm.SOURCE, "NIFTY", "X$i", "CE", 65, 100.0, t0.plusMinutes(i.toLong()), null, exit = 98.0, exitTime = t0, why = "stop") }) }
        tick(LocalTime.of(9, 0))
        val v = view()
        assertFalse(v.on(DonchianArm.SOURCE))
        assertTrue(v.paused[DonchianArm.SOURCE].orEmpty().contains("after 40 paper trades"))
        // Boss switches it back on: the bar is not judged again.
        runBlocking { PassedArmsHost.setArmed(DonchianArm.SOURCE, true) }
        tick(LocalTime.of(9, 1))
        assertTrue(view().on(DonchianArm.SOURCE))
        assertNull(view().paused[DonchianArm.SOURCE])
    }

    /**
     * 19 Nov (Boss's choice, [ArmAutoStopsHost]): with the forward-test switch-off off, R51 and R72 keep running on a failed bar; R52 (another
     * arm) still switches itself off; on again, the bar acts as before. An arm the bar had switched off before stays off (listed).
     */
    @Test fun theForwardBarOffLeavesR51AndR72RunningButR52StillSwitchesOff() {
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setArmed(BreadthDonchianArm.SOURCE, true, log = false); PassedArmsHost.setArmed(OovArm.SOURCE, true, log = false) }
        assertEquals("no arm off by it yet", emptyList<String>(), runBlocking { PassedArmsHost.forwardBarStopped() })
        assertTrue(ArmAutoStopsHost.set(com.optionslab.ira.ArmAutoStops.Rule.FORWARD_BAR, false, pinConfirmed = true, log = false).startsWith("Off"))
        val t0 = day.minusDays(3).atTime(10, 0)
        fun losers(src: String, tag: String) = List(40) { i ->
            PassedArmsHost.Pos(src, "NIFTY", "$tag$i", "CE", 65, 100.0, t0.plusMinutes(i.toLong()), null, exit = 98.0, exitTime = t0, why = "stop") }
        runBlocking { PassedArmsHost.addClosedForTest(losers(DonchianArm.SOURCE, "D") + losers(BreadthDonchianArm.SOURCE, "B") + losers(OovArm.SOURCE, "O")) }
        tick(LocalTime.of(9, 0))
        val v = view()
        assertTrue("R51 runs until Boss stops it", v.on(DonchianArm.SOURCE)); assertNull(v.paused[DonchianArm.SOURCE])
        assertTrue("R72 too", v.on(BreadthDonchianArm.SOURCE)); assertNull(v.paused[BreadthDonchianArm.SOURCE])
        assertFalse("R52 keeps its bar", v.on(OovArm.SOURCE))
        assertTrue(v.paused[OovArm.SOURCE].orEmpty().contains("after 40 paper trades"))
        // On again (one tap, no PIN): the bar acts as before.
        assertTrue(ArmAutoStopsHost.set(com.optionslab.ira.ArmAutoStops.Rule.FORWARD_BAR, true, log = false).startsWith("On"))
        tick(LocalTime.of(9, 1))
        assertFalse(view().on(DonchianArm.SOURCE)); assertFalse(view().on(BreadthDonchianArm.SOURCE))
        // What it holds stopped, for the change timeline (R52 is not one of the three).
        val listed = runBlocking { PassedArmsHost.forwardBarStopped() }!!
        assertEquals(2, listed.size)
        assertTrue(listed.toString(), listed.any { it.startsWith("${DonchianArm.LABEL} switched itself off on its forward-test bar (net") })
        assertTrue(listed.toString(), listed.none { it.contains(OovArm.LABEL) })
        // Off again does not switch them back on (Boss does that himself).
        ArmAutoStopsHost.set(com.optionslab.ira.ArmAutoStops.Rule.FORWARD_BAR, false, pinConfirmed = true, log = false)
        tick(LocalTime.of(9, 2))
        assertFalse(view().on(DonchianArm.SOURCE))
    }

    /**
     * 22 Oct (arms audit): a would-be trade (the cap, a twin, record only) was never bought and books no entry spread, so it no
     * longer counts toward the 40-trade bar: 35 real losers and 5 would-be ones are 35 of 40, not a failed bar.
     */
    @Test fun wouldBeTradesNeverCountTowardTheFortyTradeBar() {
        only(DonchianArm.SOURCE)
        val t0 = day.minusDays(3).atTime(10, 0)
        runBlocking { PassedArmsHost.addClosedForTest(List(40) { i ->
            PassedArmsHost.Pos(DonchianArm.SOURCE, "NIFTY", "X$i", "CE", 65, 100.0, t0.plusMinutes(i.toLong()), null, exit = 98.0, exitTime = t0,
                why = "stop", shadow = if (i < 5) PassedArmsHost.SHADOW_CAP else null) }) }
        tick(LocalTime.of(9, 0))
        val v = view()
        assertTrue("not judged on 35 real trades", v.on(DonchianArm.SOURCE))
        assertNull(v.paused[DonchianArm.SOURCE])
        assertTrue(v.forwardLine(DonchianArm.SOURCE), v.forwardLine(DonchianArm.SOURCE).startsWith("Forward test: 35 of 40"))
        // Five more REAL losers: now the bar is judged and fails.
        runBlocking { PassedArmsHost.addClosedForTest(List(5) { i ->
            PassedArmsHost.Pos(DonchianArm.SOURCE, "NIFTY", "Y$i", "CE", 65, 100.0, t0.plusMinutes(60L + i), null, exit = 98.0, exitTime = t0, why = "stop") }) }
        tick(LocalTime.of(9, 1))
        assertFalse(view().on(DonchianArm.SOURCE))
    }

    @Test fun soloTwoBreachingItsDrawdownSwitchesItselfOff() {
        only(Solo2.SOURCE)
        val t0 = day.minusDays(3).atTime(12, 0)
        runBlocking { PassedArmsHost.addClosedForTest(listOf(PassedArmsHost.Pos(Solo2.SOURCE, "NIFTY", "Y", "CE", 65, 500.0, t0, null, setup = "S2",
            exit = 50.0, exitTime = t0, why = "stop"))) }
        tick(LocalTime.of(9, 0))
        assertFalse(view().on(Solo2.SOURCE))
        assertTrue(view().paused[Solo2.SOURCE].orEmpty().contains("drawdown"))
    }

    // ---- Solo 2.0 ----------------------------------------------------------------------------------------------------------

    @Test fun soloTwosModelIsReadOnceAndItsCandidateIsScoredOnceAndAtMostOneTradeADay() {
        only(Solo2.SOURCE)
        assertTrue("read at the start-up's refresh", view().modelLoaded)
        market(LocalTime.of(9, 20), firstOpen = 25_100.0)
        tick(LocalTime.of(9, 20))
        val v = PassedArmsHost.view.value
        // S3 (open outside value) and S2 (the break) on NIFTY at 09:20, each scored once.
        assertTrue(v.scores.toString(), v.scores.any { it.startsWith("S3 NIFTY call") } || v.scores.any { it.startsWith("S2 NIFTY call") })
        val bought = v.open.filter { it.arm == Solo2.SOURCE }
        assertTrue(bought.size <= 1)
        if (bought.isNotEmpty()) assertTrue(v.scores.any { "bought" in it })
        // 15 Oct: each decision says why in words (what raised and lowered its score most), from the inputs it scored.
        assertTrue(v.scores.toString(), v.scores.all { " · raised by " in it || " · lowered by " in it })
        tick(LocalTime.of(9, 21))
        assertEquals(v.scores.size, PassedArmsHost.view.value.scores.size)
        assertTrue(PassedArmsHost.view.value.open.count { it.arm == Solo2.SOURCE } <= 1)
        assertNothingAtZerodha()
    }

    @Test fun nothingIsWantedWhenEverythingIsOffAndNothingHeld() {
        only("none")
        // 30 Oct: off, the arms still decide in shadow, so their hours want a pass on a trading day; outside them nothing does.
        assertTrue(PassedArmsHost.wantsPass(10 * 60))
        runBlocking { PassedArmsHost.setArmed(OovArm.SOURCE, true, log = false) }
        assertTrue(PassedArmsHost.wantsPass(10 * 60))
        assertFalse(PassedArmsHost.wantsPass(16 * 60))
        assertTrue(PassedArmsHost.entryMinute(LocalTime.of(9, 20)) && PassedArmsHost.entryMinute(LocalTime.of(12, 3)))
        assertFalse(PassedArmsHost.entryMinute(LocalTime.of(9, 23)) || PassedArmsHost.entryMinute(LocalTime.of(15, 20)))
        assertTrue(runBlocking { PassedArmsHost.setArmed("nope", true) }.contains("not ready"))
    }

    // ---- 19 Oct (Boss: "Resolve the issues"): order speed and the same-direction cap -----------------------------------------------

    /**
     * A 1.5 s vault write (as a Pixel's StrongBox) no longer holds the entry: the snapshot's write, the order's own, the arm's book
     * and the order's label used to run one after another before the next index's entry. The whole pass now takes less than one
     * write, decision to sent is well under a second, and everything is still on disk right after.
     */
    @Test fun aSlowVaultWriteNoLongerHoldsAPassedArmsEntry() {
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20))
        at(LocalTime.of(9, 20))
        OrderTiming.forget(); SecurePrefs.put("speed.day", null)
        Paper.writeInlineForTest = false; PassedArmsHost.writeInlineForTest = false; Strategies.writeInlineForTest = false
        com.optionslab.app.security.Vault.testWriteDelayMs = 1_500L
        val ms: Long
        try {
            val t0 = System.nanoTime()
            runBlocking { kotlinx.coroutines.withContext(OrderTiming.Trigger(System.currentTimeMillis(), null)) { PassedArmsHost.tick() } }
            ms = (System.nanoTime() - t0) / 1_000_000
        } finally {
            com.optionslab.app.security.Vault.testWriteDelayMs = 0L
            assertTrue(Paper.awaitWrites(20_000L) && PassedArmsHost.awaitWrites(20_000L) && Strategies.awaitWrites(20_000L))
            Paper.writeInlineForTest = true; PassedArmsHost.writeInlineForTest = true; Strategies.writeInlineForTest = true
        }
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertNull(p.shadow)
        assertTrue("the entry pass took $ms ms with a 1.5 s vault write (three or four writes in a row before)", ms < 1_500L)
        val ds = OrderTiming.paperDecisionToSent()!!
        assertTrue("decision to sent ${ds.first} ms", ds.first < 1_000L)
        // On disk all the same: a restart restores the trade and the paper lot.
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertEquals(p.symbol, view().open.single().symbol)
        Paper.forgetForTest()
        assertEquals(65, Paper.state.positions.filter { it.symbol == p.symbol }.sumOf { it.quantity })
        assertNothingAtZerodha()
    }

    /** The same-direction cap refuses R51's break: nothing is bought; it is kept as a would-be trade, decided once, run by its own stop. */
    @Test fun aBreakTheSameDirectionCapRefusesIsKeptAsAWouldBeTradeAndNeverBought() {
        ExposureCapHost.resetForTest(paperOn = true); ExposureCapHost.setMax(1)
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20))
        at(LocalTime.of(9, 20))
        // Another arm's automatic call already open (next week's NIFTY call).
        val other = Paper.contractFor("NIFTY", day.plusDays(14), 25_000.0, Right.CE)!!
        assertTrue(runBlocking { Paper.place(other, "BUY", 1, "MARKET", "MIS", null, null, com.optionslab.engine.sandbox.Quote(50.0), auto = "ORB") }.ok)
        tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals(PassedArmsHost.SHADOW_CAP, p.shadow)
        assertNull("never a paper order", p.orderId)
        assertEquals(0, Paper.state.positions.filter { it.symbol == p.symbol }.sumOf { it.quantity })
        assertEquals(DonchianArm.LABEL, ExposureCapHost.today().single().owner)
        assertTrue(PassedArmsHost.view.value.status.toString(), PassedArmsHost.view.value.status["${DonchianArm.SOURCE}|NIFTY"].orEmpty().contains("same-direction cap"))
        // Decided once: not tried again the next minute.
        market(LocalTime.of(9, 21)); tick(LocalTime.of(9, 21))
        assertEquals(1, PassedArmsHost.view.value.open.count { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertEquals(1, ExposureCapHost.today().size)
        // Its own stop closes the would-be trade at the price seen; nothing is sold on the account.
        market(LocalTime.of(9, 25), call = { t -> if (t.isBefore(LocalTime.of(9, 24))) 100.0 else 84.0 })
        at(LocalTime.of(9, 25)); runBlocking { PassedArmsHost.manageOnly() }
        val c = view().closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals("stop", c.why); assertEquals(PassedArmsHost.SHADOW_CAP, c.shadow)
        assertEquals("no paper trade in it", 0, Paper.state.trades.count { it.symbol == p.symbol })
        assertNothingAtZerodha()
    }

    // ---- 22 Oct: a break another arm's option blocked, and the words of a passed fill window -----------------------------------

    /** The 1-ITM call R51's 09:20 break buys (NIFTY 25,050 CE, next week's expiry). */
    private fun breakCall() = Paper.ticketContract("NIFTY", day.plusDays(7), 25_050.0, Right.CE)!!

    /**
     * 22 Oct (R72 FINNIFTY's 09:20 put: R52 had just bought that very put, R72 was refused "held by R52" until 09:22, then said
     * "missed (the fill window passed)"): another arm holding the option keeps the break as a would-be trade naming the holder -
     * nothing bought (one lot on the account, the holder's), decided once, never "missed", closed by its own exits.
     */
    @Test fun aBreakWhoseOptionAnotherArmHoldsIsAWouldBeTradeNamingItNeverMissed() {
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20))
        at(LocalTime.of(9, 20), 1)
        val c = breakCall()
        val r = runBlocking { Paper.place(c, "BUY", 1, "MARKET", "MIS", null, null, com.optionslab.engine.sandbox.Quote(100.0), auto = OovArm.LABEL) }
        assertTrue(r.ok)
        runBlocking { PassedArmsHost.addOpenForTest(PassedArmsHost.Pos(OovArm.SOURCE, "NIFTY", c.symbol, "CE", 65, 100.0, day.atTime(9, 20), r.orderId, null, 100.0, null, null)) }
        tick(LocalTime.of(9, 20))
        val wb = PassedArmsHost.view.value.open.single { it.arm == DonchianArm.SOURCE }
        assertEquals(PassedArmsHost.SHADOW_HELD, wb.shadow)
        assertNull("never a paper order", wb.orderId)
        assertEquals(c.symbol, wb.symbol)
        assertEquals("one lot on the account: R52's", 65, Paper.state.positions.filter { it.symbol == c.symbol }.sumOf { it.quantity })
        assertEquals(1, Paper.state.orders.count { it.symbol == c.symbol && it.action == "BUY" })
        val st = PassedArmsHost.view.value.status["${DonchianArm.SOURCE}|NIFTY"].orEmpty()
        assertTrue(st, st.startsWith("would-be ") && st.contains("another arm already held this option"))
        assertTrue(view().log.toString(), view().log.any { it.contains("not bought: ${c.symbol} is held by ${OovArm.LABEL}") })
        assertTrue(PassedArmsHost.tradeLine(wb, emptyMap()).contains("would-be"))
        // Decided once: the next checks neither buy nor say "missed".
        market(LocalTime.of(9, 21)); tick(LocalTime.of(9, 21))
        market(LocalTime.of(9, 25)); tick(LocalTime.of(9, 25))
        assertEquals(1, PassedArmsHost.view.value.open.count { it.arm == DonchianArm.SOURCE })
        assertFalse(view().log.toString(), view().log.any { "missed" in it || "not bought: refused" in it })
        // Its own stop closes it at the price seen; R52's real lot is never sold by it.
        market(LocalTime.of(9, 31), call = { t -> if (t.isBefore(LocalTime.of(9, 30))) 100.0 else 80.0 })
        at(LocalTime.of(9, 31)); runBlocking { PassedArmsHost.manageOnly() }
        val shut = view().closed.single { it.arm == DonchianArm.SOURCE }
        assertEquals("stop", shut.why); assertEquals(PassedArmsHost.SHADOW_HELD, shut.shadow)
        assertNull("nothing was ever sold for it", shut.orderId)
        assertEquals("the only BUY on the account is R52's", listOf(r.orderId), Paper.state.orders.filter { it.symbol == c.symbol && it.action == "BUY" }.map { it.orderId })
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertEquals(PassedArmsHost.SHADOW_HELD, view().closedOf(DonchianArm.SOURCE).single().shadow)
        assertNothingAtZerodha()
    }

    /**
     * 19 Nov 2026 (audit batch 2: a live R51 trade was silently skipped because another arm held the same option on PAPER): while the break
     * can be copied live, the paper side is kept as a would-be trade (its live copy asked) and the live entry goes through its own gates -
     * the same option and lot at Zerodha, its stop resting there; the would-be's own stop then sells the live copy as a paper trade's does.
     */
    @Test fun aBreakWhoseOptionAnotherArmHoldsOnPaperStillGoesLiveWhenItCan() {
        liveFor(DonchianArm.SOURCE)
        runBlocking { com.optionslab.app.data.ArmLive.refresh() }
        com.optionslab.app.data.ArmLive.liveFlags()
        assertTrue(ExposureCapHost.liveMirrorPossible(DonchianArm.SOURCE))
        // (B2-B: only with Bot settings' switch on, which takes the PIN.)
        assertTrue(runBlocking { PassedArmsHost.setRefusalLive(true) }.contains("needs your PIN"))
        assertFalse(view().refusalLiveOn)
        assertTrue(runBlocking { PassedArmsHost.setRefusalLive(true, pinConfirmed = true) }.startsWith("On"))
        assertTrue(view().refusalLiveOn)
        val sym = "NIFTY26OCT25050CE"
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20))
        at(LocalTime.of(9, 20), 1)
        val c = breakCall()
        val r = runBlocking { Paper.place(c, "BUY", 1, "MARKET", "MIS", null, null, com.optionslab.engine.sandbox.Quote(100.0), auto = OovArm.LABEL) }
        assertTrue(r.ok)
        runBlocking { PassedArmsHost.addOpenForTest(PassedArmsHost.Pos(OovArm.SOURCE, "NIFTY", c.symbol, "CE", 65, 100.0, day.atTime(9, 20), r.orderId, null, 100.0, null, null)) }
        kite.requests.clear()
        tick(LocalTime.of(9, 20))
        val wb = PassedArmsHost.view.value.open.single { it.arm == DonchianArm.SOURCE }
        assertEquals(PassedArmsHost.SHADOW_HELD, wb.shadow)
        assertTrue("its live copy was asked", wb.copied)
        assertNull("never a paper order", wb.orderId)
        assertEquals("one lot on the paper account: R52's", 65, Paper.state.positions.filter { it.symbol == c.symbol }.sumOf { it.quantity })
        val (buy, stop) = kite.placed
        assertEquals(mapOf("tradingsymbol" to sym, "transaction_type" to "BUY", "quantity" to "65", "tag" to "iraarm"),
            buy.form.filterKeys { it in setOf("tradingsymbol", "transaction_type", "quantity", "tag") })
        assertEquals(mapOf("transaction_type" to "SELL", "order_type" to "SL"), stop.form.filterKeys { it in setOf("transaction_type", "order_type") })
        val live = com.optionslab.app.data.ArmLive.view.value.open.single()
        assertEquals(DonchianArm.SOURCE, live.key)
        assertEquals(PassedArmsHost.mirrorRef(wb), live.ref)
        // 22 Nov 2026 (B6 review, item 6): its live reference is its own id, never the pass's time another would-be trade shares.
        assertNotNull(wb.wb)
        assertEquals("passed:${DonchianArm.SOURCE}:${wb.wb}", live.ref)
        assertTrue(PassedArmsHost.shadowWords(wb).contains("its live copy was asked"))
        // Its would-be's own stop sells the live copy too (the Zerodha stop out first).
        market(LocalTime.of(9, 31), call = { t -> if (t.isBefore(LocalTime.of(9, 30))) 100.0 else 80.0 })
        kite.quote("NFO:$sym", 86.0, 85.95, 86.05)
        at(LocalTime.of(9, 31)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("stop", view().closed.single { it.arm == DonchianArm.SOURCE }.why)
        runBlocking { com.optionslab.app.data.ArmLive.watch() }
        assertEquals("CANCELLED", kite.order(live.stopOrderId!!).status)
        assertEquals("stop", com.optionslab.app.data.ArmLive.view.value.closed.single().why)
        assertEquals("flat at Zerodha, never short", 0, kite.positions["NFO:$sym:MIS"]?.first ?: 0)
        // Persisted: a restart reads it back as copied, with the same live reference.
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(view().closedOf(DonchianArm.SOURCE).single().copied)
        assertEquals(live.ref, PassedArmsHost.mirrorRef(view().closedOf(DonchianArm.SOURCE).single()))
    }

    /**
     * 22 Nov 2026 (B6 review, item 6: two indices' would-be trades of one arm on one pass shared the pass's time as their live reference,
     * so the second's live copy was refused as the first's): each would-be trade's reference is its own id; a real paper trade keeps its
     * paper order's, and a would-be trade saved before (no id) keeps its old reference, so a live copy already asked with it still follows.
     */
    @Test fun wouldBeTradesOfOnePassNeverShareALiveReference() {
        val t = day.atTime(9, 20)
        fun pos(index: String, orderId: String? = null, wb: String? = null) = PassedArmsHost.Pos(DonchianArm.SOURCE, index, "$index-TEST-CE", "CE", 65,
            100.0, t, orderId, shadow = if (orderId == null) PassedArmsHost.SHADOW_HELD else null, copied = orderId == null, wb = wb)
        val a = pos("NIFTY", wb = "11111111-1111-1111-1111-111111111111")
        val b = pos("BANKNIFTY", wb = "22222222-2222-2222-2222-222222222222")
        assertTrue("two would-be trades of the pass: two references", PassedArmsHost.mirrorRef(a) != PassedArmsHost.mirrorRef(b))
        assertEquals("passed:${DonchianArm.SOURCE}:P1", PassedArmsHost.mirrorRef(pos("NIFTY", orderId = "P1")))
        assertEquals("saved before: as it was", "passed:${DonchianArm.SOURCE}:$t", PassedArmsHost.mirrorRef(pos("NIFTY")))
    }

    /** B2-B: with the switch off (the default: shadow), a break held on paper by another arm skips live as before and is only logged. */
    @Test fun withTheSwitchOffABreakHeldOnPaperSkipsLiveAndIsLoggedInShadow() {
        liveFor(DonchianArm.SOURCE)
        runBlocking { com.optionslab.app.data.ArmLive.refresh() }
        com.optionslab.app.data.ArmLive.liveFlags()
        assertFalse("off by default", view().refusalLiveOn)
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20))
        at(LocalTime.of(9, 20), 1)
        val c = breakCall()
        val r = runBlocking { Paper.place(c, "BUY", 1, "MARKET", "MIS", null, null, com.optionslab.engine.sandbox.Quote(100.0), auto = OovArm.LABEL) }
        runBlocking { PassedArmsHost.addOpenForTest(PassedArmsHost.Pos(OovArm.SOURCE, "NIFTY", c.symbol, "CE", 65, 100.0, day.atTime(9, 20), r.orderId, null, 100.0, null, null)) }
        kite.requests.clear()
        tick(LocalTime.of(9, 20))
        val wb = PassedArmsHost.view.value.open.single { it.arm == DonchianArm.SOURCE }
        assertEquals(PassedArmsHost.SHADOW_HELD, wb.shadow)
        assertFalse("never copied live", wb.copied)
        assertNothingAtZerodha()
        assertTrue(view().log.toString(), view().log.any { PassedArmsHost.REFUSAL_MARK in it && "held on paper" in it })
        assertEquals(1, view().refusalShadowToday)
    }

    /**
     * B2-B: no fresh price for the paper side (the option's feed has none) - with the switch off (the default: shadow) nothing goes live, as
     * before, and the would-have-gone-live is logged once. (The switch's on path is the same [ArmLive.entered] as the held case above.)
     */
    @Test fun noFreshPaperPriceSkipsLiveInShadow() {
        liveFor(DonchianArm.SOURCE)
        runBlocking { com.optionslab.app.data.ArmLive.refresh() }
        com.optionslab.app.data.ArmLive.liveFlags()
        assertFalse(view().refusalLiveOn)
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 20))
        upstox.minutes.remove(ce)                                      // the paper side has no price for the call
        kite.quotes.remove("NFO:NIFTY26OCT25050CE")                     // nor Zerodha
        at(LocalTime.of(9, 20), 1)
        kite.requests.clear()
        tick(LocalTime.of(9, 20))
        assertNothingAtZerodha()
        assertTrue(view().log.toString(), view().log.any { PassedArmsHost.REFUSAL_MARK in it && "no fresh paper price" in it })
        assertTrue(PassedArmsHost.view.value.open.none { it.arm == DonchianArm.SOURCE && it.copied })
        tick(LocalTime.of(9, 20), 20)
        assertEquals("logged once", 1, view().log.count { PassedArmsHost.REFUSAL_MARK in it && "no fresh paper price" in it })
    }

    /** A break tried in its window and refused (here the kill switch) says that reason once the window passes, never only "missed". */
    @Test fun aBreakRefusedInItsWindowSaysWhyWhenTheWindowPasses() {
        only(DonchianArm.SOURCE)
        AppSettings.save(AppSettings.load().copy(guardKill = true))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        assertTrue(PassedArmsHost.view.value.status["${DonchianArm.SOURCE}|NIFTY"].orEmpty().contains("tried again until 09:22"))
        AppSettings.save(AppSettings.load().copy(guardKill = false))
        market(LocalTime.of(9, 25)); tick(LocalTime.of(9, 25))
        assertTrue(PassedArmsHost.view.value.open.none { it.shadow != PassedArmsHost.SHADOW_OFF })
        val st = PassedArmsHost.view.value.status["${DonchianArm.SOURCE}|NIFTY"].orEmpty()
        assertEquals("09:20 call break not bought: refused: the kill switch is on (tried until 09:22, the end of its fill window)", st)
        assertTrue(Paper.state.orders.isEmpty())
    }

    /** The feed late: every check inside 09:20-09:22 lacked the 09:19 minute; the break shows at 09:25 and says so. */
    @Test fun aBreakFirstSeenAfterItsWindowSaysTheIndexsMinuteCameLate() {
        only(DonchianArm.SOURCE)
        for (t in listOf(LocalTime.of(9, 20), LocalTime.of(9, 21), LocalTime.of(9, 22))) {
            // NIFTY's minutes stop at 09:18: the 09:15 bar is never whole inside its window.
            market(LocalTime.of(9, 19)); tick(t, 30)
            assertTrue(PassedArmsHost.view.value.open.none { it.shadow != PassedArmsHost.SHADOW_OFF })
        }
        market(LocalTime.of(9, 25)); tick(LocalTime.of(9, 25))
        assertTrue("nothing bought late", PassedArmsHost.view.value.open.isEmpty())
        val st = PassedArmsHost.view.value.status["${DonchianArm.SOURCE}|NIFTY"].orEmpty()
        assertEquals("09:20 call break missed: the index's 09:19 minute had not reached the phone in its fill window (09:20-09:22; " +
            "the last check, 09:22:30, had minutes to 09:18)", st)
        assertTrue(Paper.state.orders.isEmpty())
    }

    /** No entry check inside the window at all (the first at 09:25): said as our own pace, nothing bought late. */
    @Test fun aBreakWithNoCheckInItsWindowSaysSo() {
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 25)); tick(LocalTime.of(9, 25))
        assertTrue(PassedArmsHost.view.value.open.none { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertEquals("09:20 call break missed: no entry check ran in its fill window (09:20-09:22)",
            PassedArmsHost.view.value.status["${DonchianArm.SOURCE}|NIFTY"])
    }

    /**
     * 22 Oct (R72's 09:20 breaks judged only at 09:21:24): with an arm on, the pass runs from 09:16 and follows the arms' indices on
     * the stream (a touch, renewed each pass), so each bar's last minute is built whole; never before 09:16 or after 15:12, never
     * with every arm off.
     */
    @Test fun theArmsIndicesAreFollowedOnTheStreamFrom0916ToTheLastEntry() {
        only(BreadthDonchianArm.SOURCE)
        val tokens = BreadthDonchianArm.UNDERLYINGS.mapNotNull { u -> runCatching { LocalCandles.tokenOf(ChartFeed.instrumentKey(u)) }.getOrNull() }
        assertEquals("all five, SENSEX too", BreadthDonchianArm.UNDERLYINGS.size, tokens.distinct().size)
        assertFalse(PassedArmsHost.wantsPass(9 * 60 + 15))
        assertTrue(PassedArmsHost.wantsPass(9 * 60 + 16))
        KiteStream.resetForTest(); tick(LocalTime.of(9, 15), 5)
        assertTrue("not before 09:16", tokens.none { it in KiteStream.touchedForTest() })
        KiteStream.resetForTest(); tick(LocalTime.of(9, 16), 5)
        assertTrue(KiteStream.touchedForTest().toString(), tokens.all { it in KiteStream.touchedForTest() })
        KiteStream.resetForTest(); tick(LocalTime.of(15, 13), 5)
        assertTrue("not after the last entry", tokens.none { it in KiteStream.touchedForTest() })
        for (s in PassedArmsHost.SOURCES) runBlocking { PassedArmsHost.setArmed(s, false, log = false) }
        KiteStream.resetForTest(); tick(LocalTime.of(10, 0), 5)
        // 30 Oct (Boss: "If i switch any arm off, it should be always run in shadow"): off, they are still followed (shadow).
        assertTrue("every arm off: still followed, in shadow", tokens.all { it in KiteStream.touchedForTest() })
        KiteStream.resetForTest()
    }

    // ---- 19 Oct: R51 record only (Boss: "Yes, keep only breadth donchain") ------------------------------------------------------

    private fun recordOnlyR51() {
        bothDonchians()
        assertEquals("${DonchianArm.LABEL} off: it runs in shadow (would-be trades, nothing bought).",
            runBlocking { PassedArmsHost.setMode(DonchianArm.SOURCE, PassedArmsHost.Mode.RECORD, log = false) })
    }

    private fun buyTitles(label: String) = com.optionslab.app.testing.Background.notifications(context).allNotifications
        .mapNotNull { com.optionslab.app.testing.Background.title(it) }.filter { it.startsWith("$label bought") }

    /**
     * R51 record only, R72 on, four indices breaking together: R51's break is a would-be trade (no paper order, no notice, never in
     * the same-direction cap, here at most 1); R72 on the same bar still buys the same option for real; each closes by its own stop.
     */
    @Test fun aRecordOnlyR51BreakIsAWouldBeTradeAndR72StillBuysTheSameBarForReal() {
        com.optionslab.app.testing.Background.grantNotifications(context)
        ExposureCapHost.resetForTest(paperOn = true); ExposureCapHost.setMax(1)
        recordOnlyR51()
        val v0 = view()
        assertFalse(v0.on(DonchianArm.SOURCE)); assertTrue(v0.recording(DonchianArm.SOURCE))
        assertEquals(PassedArmsHost.Mode.RECORD, v0.mode(DonchianArm.SOURCE)); assertEquals(PassedArmsHost.Mode.ON, v0.mode(BreadthDonchianArm.SOURCE))
        assertEquals("${DonchianArm.LABEL} is already off (it runs in shadow).",
            runBlocking { PassedArmsHost.setMode(DonchianArm.SOURCE, PassedArmsHost.Mode.RECORD, log = false) })
        breadthMarket(up = setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"), until = LocalTime.of(9, 20))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        // (30 Oct: the arms that are off keep their own would-be trades too; these two are the ones compared here.)
        val open = PassedArmsHost.view.value.open.filter { it.arm == DonchianArm.SOURCE || it.arm == BreadthDonchianArm.SOURCE }
        assertEquals(open.toString(), 2, open.size)
        val dn = open.single { it.arm == DonchianArm.SOURCE }
        val br = open.single { it.arm == BreadthDonchianArm.SOURCE }
        assertEquals("R51's is a would-be trade", PassedArmsHost.SHADOW_OFF, dn.shadow)
        assertNull("never a paper order", dn.orderId)
        assertTrue("priced at the ask or the last price", dn.entry >= 100.0)
        assertNull("R72's is a real paper trade", br.shadow)
        assertTrue(br.orderId != null)
        assertEquals(dn.symbol, br.symbol)
        assertEquals("R72's lot only", 65, Paper.state.positions.filter { it.symbol == br.symbol }.sumOf { it.quantity })
        assertEquals(1, Paper.state.orders.count { it.symbol == br.symbol && it.action == "BUY" })
        assertTrue("the would-be trade is never counted by the same-direction cap", ExposureCapHost.today().isEmpty())
        assertTrue("no buy notice for R51", buyTitles(DonchianArm.LABEL).isEmpty())
        assertEquals("R72's buy notice", 1, buyTitles(BreadthDonchianArm.LABEL).size)
        assertTrue(PassedArmsHost.view.value.status.toString(),
            PassedArmsHost.view.value.status["${DonchianArm.SOURCE}|NIFTY"].orEmpty().let { it.startsWith("would-be ") && "switched off" in it })
        assertTrue(PassedArmsHost.tradeLine(dn, emptyMap()).contains("would-be: switched off, it runs in shadow"))
        assertEquals("the position popup lists R72's only", listOf(BreadthDonchianArm.LABEL), com.optionslab.ira.ArmExits.of(false, br.symbol).map { it.label })
        // Decided once: the next pass adds nothing.
        market(LocalTime.of(9, 21)); breadthMarket(setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"), LocalTime.of(9, 21)); tick(LocalTime.of(9, 21))
        assertEquals(2, PassedArmsHost.view.value.open.count { it.arm == DonchianArm.SOURCE || it.arm == BreadthDonchianArm.SOURCE })
        // 09:24 trades at 84 (under -15%): R72's stop sells its lot; R51's would-be closes by its own stop at the price seen.
        market(LocalTime.of(9, 25), call = { t -> if (t.isBefore(LocalTime.of(9, 24))) 100.0 else 84.0 })
        at(LocalTime.of(9, 25)); runBlocking { PassedArmsHost.manageOnly() }
        val closed = view().closed
        val wb = closed.single { it.arm == DonchianArm.SOURCE }
        assertEquals("stop", wb.why); assertEquals(PassedArmsHost.SHADOW_OFF, wb.shadow); assertEquals(84.0, wb.exit!!, 1e-9)
        assertTrue("estimated charges of a real round trip", wb.charges > 0)
        assertEquals("stop", closed.single { it.arm == BreadthDonchianArm.SOURCE }.why)
        assertEquals(0, Paper.state.positions.filter { it.symbol == br.symbol }.sumOf { it.quantity })
        assertEquals("only R72's lot was ever sold", 1, Paper.state.orders.count { it.symbol == br.symbol && it.action == "SELL" })
        // Counted apart in its record, the diagnostics and Jarvis; read back from its own file.
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        val v = view()
        assertTrue(v.recording(DonchianArm.SOURCE))
        assertEquals(PassedArmsHost.SHADOW_OFF, v.wouldBeOf(DonchianArm.SOURCE).single().shadow)
        assertTrue(v.wouldBeOf(BreadthDonchianArm.SOURCE).isEmpty())
        val d = PassedArmsHost.diagLine()
        assertTrue(d, d.contains("${DonchianArm.LABEL}: off - runs in shadow (would-be trades, nothing bought) · open 0 · 1 closed -"))
        assertTrue(d, d.contains("of them 1 would-be -"))
        // 20 Oct: the uploaded diagnostics' copy hides every rupee figure and keeps the counts (Copy diagnostics, on the phone, keeps them).
        val up = PassedArmsHost.diagLine(hideNet = true)
        assertTrue(up, up.contains("${DonchianArm.LABEL}: off - runs in shadow (would-be trades, nothing bought) · open 0 · 1 closed (net hidden) after charges"))
        assertTrue(up, up.contains("of them 1 would-be (net hidden)"))
        assertTrue(up, up.contains("closed on it (net hidden)") && up.contains("on the research exits (net hidden)"))
        assertFalse(up, Regex("₹|\\bRs\\b").containsMatchIn(up))
        assertFalse(up, Regex("(closed|would-be|exits|rules|on it)\\s+[-+−]?\\d").containsMatchIn(up))
        // A comma-grouped figure is a rupee net here; the research's trade counts in brackets ("(1,029)") are not.
        assertFalse(up, Regex("(?<![(\\d,])\\d{1,3}(,\\d{2,3})+(?![\\d)])").containsMatchIn(up))
        val said = PassedArmsHost.facts(v).arms.single { it.source == DonchianArm.SOURCE }
        assertTrue(said.recordOnly && said.on == false); assertEquals(1, said.wouldBe)
        assertTrue(com.optionslab.ira.PassedArmsTalk.armWords(said).startsWith("${DonchianArm.LABEL}: off - runs in shadow (would-be trades, nothing bought)."))
        // On again: its forward bar counts from now, so would-be trades (never bought) can never switch it off at once; they stay in its record.
        assertTrue(runBlocking { PassedArmsHost.setArmed(DonchianArm.SOURCE, true, log = false) }.contains("live gates"))
        // 22 Oct (arms audit): the bar and its starting point count real trades only - the would-be trade is in neither.
        assertEquals(0, view().base[DonchianArm.SOURCE])
        assertEquals(1, view().closedOf(DonchianArm.SOURCE).size)
        assertNothingAtZerodha()
    }

    /** Record only is never mirrored live, even with R51's own Trade live on and out of shadow (Live, AI trades on). */
    @Test fun aRecordOnlyBreakIsNeverMirroredLiveEvenWithItsTradeLiveOn() {
        com.optionslab.app.data.ArmLive.testDefaultOff = false
        com.optionslab.app.data.ArmLive.testSync = true
        runBlocking { com.optionslab.app.data.ArmLive.setShadow(DonchianArm.SOURCE, false, pinConfirmed = true, log = false) }
        val sym = "NIFTY26OCT25050CE"
        kite.instruments += FakeKite.Ins(26_000_001, sym, "NIFTY", day.plusDays(7), 25_050.0, "CE", 65)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        File(context.filesDir, "kite_instruments.json").delete()
        runBlocking { Broker.instruments() }
        kite.requests.clear()
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setMode(DonchianArm.SOURCE, PassedArmsHost.Mode.RECORD, log = false) }
        assertTrue("its pass still runs while record only", PassedArmsHost.wantsPass(9 * 60 + 20))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        assertEquals(PassedArmsHost.SHADOW_OFF, PassedArmsHost.view.value.open.single { it.arm == DonchianArm.SOURCE }.shadow)
        runBlocking { com.optionslab.app.data.ArmLive.watch() }
        assertTrue("nothing sent to Zerodha", kite.placed.isEmpty())
        val lv = com.optionslab.app.data.ArmLive.view.value
        assertTrue(lv.open.none { it.key == DonchianArm.SOURCE } && lv.openShadow.none { it.key == DonchianArm.SOURCE })
        market(LocalTime.of(9, 25), call = { t -> if (t.isBefore(LocalTime.of(9, 24))) 100.0 else 84.0 })
        at(LocalTime.of(9, 25)); runBlocking { PassedArmsHost.manageOnly() }
        runBlocking { com.optionslab.app.data.ArmLive.watch() }
        assertEquals("stop", view().closed.single { it.arm == DonchianArm.SOURCE }.why)
        assertTrue(kite.placed.isEmpty())
        assertTrue(com.optionslab.app.data.ArmLive.view.value.shadowClosed.none { it.key == DonchianArm.SOURCE })
        assertNothingAtZerodha()
    }

    /**
     * The 19 Oct update set R51 to record only once (Boss's choice); 30 Oct (Boss: "dont keep any in paper only or record only")
     * every arm left record only is switched ON once - so a fresh book ends with R51 ON, both notes written once, R72 and the others
     * untouched; a restart never does either again; the 30 Oct switch-on is in the change log (one tap undoes it, back to off =
     * shadow).
     */
    @Test fun the19OctRecordOnlyIsSwitchedBackOnBy30OctOnce() {
        org.junit.Assume.assumeFalse(com.optionslab.app.BuildConfig.GOLD)
        val settings = AppSettings.load()
        PassedArmsHost.testNoAutoOn = false
        PassedArmsHost.wipe(); bookFile.delete()
        val v = view()
        assertTrue(v.on(DonchianArm.SOURCE)); assertTrue(v.recordOnly.isEmpty())
        for (s in listOf(BreadthDonchianArm.SOURCE, OovArm.SOURCE, Solo2.SOURCE)) assertTrue(s, v.on(s))
        assertEquals(1, v.log.count { "set to record only by the 19 Oct update" in it })
        val on = v.log.single { "switched ON by the 30 Oct update" in it }
        assertTrue(on, "dont keep any in paper only or record only" in on && "live gates" in on)
        assertEquals("no setting, guard or day lock touched", settings, AppSettings.load())
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(view().on(DonchianArm.SOURCE))
        assertEquals(1, view().log.count { "switched ON by the 30 Oct update" in it })
        assertTrue(PassedArmsHost.RECORD_ON_1030 in String(com.optionslab.app.security.Vault.readFileSteady(bookFile)!!, Charsets.UTF_8))
        // Boss switches it off: off runs in shadow (never record only beside it), and it stays off after a restart.
        assertTrue(runBlocking { PassedArmsHost.setArmed(DonchianArm.SOURCE, false, log = false) }.contains("runs in shadow"))
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse(view().on(DonchianArm.SOURCE)); assertTrue(view().recording(DonchianArm.SOURCE))
        // The change log's entry for the 30 Oct switch-on: from record only to on; its Undo puts it back off (shadow).
        org.junit.Assume.assumeTrue("the change log is in IraAlgo with Jarvis only", Autopilot.enabled())
        PassedArmsHost.wipe(); bookFile.delete(); view()
        fun entries() = Autopilot.book.value.entries.filter { it.change.kind == AutoChange.Kind.PAPER_ARM_ON &&
            it.change.target == "paperarm:${DonchianArm.SOURCE}" && it.change.from == AutoChange.RECORD_ONLY && it.change.to == AutoChange.ON }
        val deadline = System.currentTimeMillis() + 10_000
        while (entries().isEmpty() && System.currentTimeMillis() < deadline) Thread.sleep(20)
        val e = entries().last()
        assertTrue(Autopilot.undo(e.id).startsWith("Undone"))
        assertFalse(view().on(DonchianArm.SOURCE)); assertTrue(view().recording(DonchianArm.SOURCE))
        assertTrue("R72 untouched", view().on(BreadthDonchianArm.SOURCE))
    }

    /** A book from before 19 Oct (no record-only field): read as it was; then the update sets R51 to record only, once. */
    @Test fun anOlderBookIsReadAsBeforeAndRecordOnlyNeverSitsBesideOn() {
        val done = listOf(PassedArmsHost.AUTO_ON, PassedArmsHost.LOCK_ON, PassedArmsHost.L25_ON, PassedArmsHost.BREADTH_ON, PassedArmsHost.ST_ON)
        fun old(extra: org.json.JSONObject.() -> Unit = {}) {
            PassedArmsHost.wipe()
            com.optionslab.app.security.Vault.writeFile(bookFile, org.json.JSONObject()
                .put("armed", org.json.JSONObject().put(DonchianArm.SOURCE, true).put(BreadthDonchianArm.SOURCE, true).put(OovArm.SOURCE, false))
                .put("migrated", org.json.JSONArray(done)).put("lock306100", true).apply(extra).toString().toByteArray())
            AutomationSupport.reloadFromDisk(PassedArmsHost)
        }
        // With the tests' seam (the update does not act): R51 on, nothing record only.
        old()
        view().let { v -> assertTrue(v.on(DonchianArm.SOURCE)); assertTrue(v.recordOnly.isEmpty()); assertTrue(v.on(BreadthDonchianArm.SOURCE)); assertTrue(v.lockOn) }
        // Record only beside on in a book: on wins (the two never both); an unknown arm is dropped.
        old { put("recordOnly", org.json.JSONArray(listOf(DonchianArm.SOURCE, "nope", OovArm.SOURCE))) }
        view().let { v -> assertTrue(v.on(DonchianArm.SOURCE)); assertEquals(setOf(OovArm.SOURCE), v.recordOnly); assertTrue(v.recording(OovArm.SOURCE)) }
        // The updates themselves (IraAlgo): R51 on in the older book -> record only (19 Oct) -> ON again (30 Oct); R72 untouched.
        org.junit.Assume.assumeFalse(com.optionslab.app.BuildConfig.GOLD)
        PassedArmsHost.testNoAutoOn = false
        old()
        view().let { v -> assertTrue(v.on(DonchianArm.SOURCE)); assertTrue(v.recordOnly.isEmpty()); assertTrue(v.on(BreadthDonchianArm.SOURCE)) }
        assertTrue(PassedArmsHost.R51_RECORD in String(com.optionslab.app.security.Vault.readFileSteady(bookFile)!!, Charsets.UTF_8))
        // R72 off in that older book (Boss's switch, or its bar): R51 still set to record only, and the note says R72 is off, never "stays on".
        old { getJSONObject("armed").put(BreadthDonchianArm.SOURCE, false) }
        view().let { v ->
            assertTrue(v.on(DonchianArm.SOURCE)); assertFalse(v.on(BreadthDonchianArm.SOURCE))
            val l = v.log.single { "set to record only by the 19 Oct update" in it }
            assertTrue(l, "${BreadthDonchianArm.LABEL} is off: switching it on is your choice" in l && "stays on" !in l)
        }
        // R51 already off in an older book: left off.
        PassedArmsHost.wipe()
        com.optionslab.app.security.Vault.writeFile(bookFile, org.json.JSONObject().put("armed", org.json.JSONObject().put(DonchianArm.SOURCE, false))
            .put("migrated", org.json.JSONArray(done)).toString().toByteArray())
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        // (30 Oct: off is shadow - "recording" - for every arm that is off.)
        view().let { v -> assertFalse(v.on(DonchianArm.SOURCE)); assertTrue(v.recording(DonchianArm.SOURCE)) }
    }

    // ---- R72 Breadth Donchian (16 Oct, Boss: "Okay add it") --------------------------------------------------------------------

    private val indexKeys = mapOf("NIFTY" to niftyKey, "BANKNIFTY" to "NSE_INDEX|Nifty Bank", "FINNIFTY" to "NSE_INDEX|Nifty Fin Service",
        "MIDCPNIFTY" to "NSE_INDEX|NIFTY MID SELECT", "SENSEX" to "BSE_INDEX|SENSEX")
    private val bases = mapOf("NIFTY" to 25_000.0, "BANKNIFTY" to 56_000.0, "FINNIFTY" to 26_500.0, "MIDCPNIFTY" to 13_000.0, "SENSEX" to 82_000.0)

    /**
     * The four other indices (NIFTY is [market]'s, breaking up at 09:19): each flat at its base yesterday (high +1, low -1) and
     * today until 09:19; from 09:19 those in [up] +0.4% (a close above the channel on the 09:15 bar), the rest flat. [off]: no
     * bar today at all (its feed down). Only NIFTY's options are listed, so only NIFTY can be bought.
     */
    private fun breadthMarket(up: Set<String>, until: LocalTime, off: Set<String> = emptySet()) {
        PassedArmsHost.testHistory = { u -> bases[u]?.let { b -> (0 until 375).map { Bar(day.minusDays(1).atTime(9, 15).plusMinutes(it.toLong()), b, b + 1, b - 1, b) } }.orEmpty() }
        runBlocking { PassedArmsHost.prefetchNow(day) }
        for (u in indexKeys.keys - "NIFTY") {
            if (u in off) { upstox.minutes.remove(indexKeys.getValue(u)); continue }
            val b = bases.getValue(u)
            minutes(indexKeys.getValue(u), until) { t -> if (t.isBefore(LocalTime.of(9, 19)) || u !in up) b else b * 1.004 }
        }
    }

    private fun bothDonchians() {
        only(BreadthDonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setArmed(DonchianArm.SOURCE, true, log = false) }
    }

    @Test fun theUpdateSwitchesBreadthDonchianOnOnceBesideDonchianWithItsRiskAndNeverAgain() {
        PassedArmsHost.testNoAutoOn = false
        PassedArmsHost.wipe(); bookFile.delete()
        val v = view()
        // Never in IraGoldAlgo (its passes never run there either); in IraAlgo on at once, on paper, beside Donchian.
        assertEquals(!com.optionslab.app.BuildConfig.GOLD, v.on(BreadthDonchianArm.SOURCE))
        org.junit.Assume.assumeFalse(com.optionslab.app.BuildConfig.GOLD)
        // 19 Oct set R51 beside it to record only; 30 Oct (Boss: "dont keep any ... record only") switched it ON again.
        assertTrue(v.on(DonchianArm.SOURCE))
        val line = v.log.single { "switched on once by the 16 Oct update" in it }
        for (w in listOf(BreadthDonchianArm.LABEL, PassedArms.PASSED, BreadthDonchianArm.RESEARCH_ID, "Okay add it", "beside ${DonchianArm.LABEL}", BreadthDonchianArm.RISK))
            assertTrue(w, w in line)
        assertEquals(day, v.breadthSince)
        assertTrue(PassedArmsHost.diagLine().contains("${BreadthDonchianArm.LABEL}: on (paper; live through the live gates)"))
        assertTrue(PassedArmsHost.diagLine().contains("Breadth Donchian vs Donchian on paper since"))
        // Boss switches it off: a restart never switches it back on.
        assertEquals("${BreadthDonchianArm.LABEL} off: it runs in shadow (would-be trades, nothing bought).", runBlocking { PassedArmsHost.setArmed(BreadthDonchianArm.SOURCE, false) })
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse(view().on(BreadthDonchianArm.SOURCE))
        assertTrue("R51 stays on (30 Oct)", view().on(DonchianArm.SOURCE))
        assertEquals(1, view().log.count { "switched on once by the 16 Oct update" in it })
        assertEquals("the switch-on day is kept", day, view().breadthSince)
        // A book where the update ran without switching it on (here the tests' own seam) never switches it later; nor an unreadable one.
        PassedArmsHost.wipe(); bookFile.delete(); PassedArmsHost.testNoAutoOn = true; view()
        PassedArmsHost.testNoAutoOn = false; PassedArmsHost.wipe()
        assertFalse("marked done once", view().on(BreadthDonchianArm.SOURCE))
        PassedArmsHost.wipe(); bookFile.writeText("not a vault"); AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse(view().on(BreadthDonchianArm.SOURCE))
    }

    @Test fun breadthDonchiansSwitchOnIsInTheChangeLogOnceAndOneTapSwitchesItOff() {
        // The change log's Undo through Autopilot's own setter (every build).
        bothDonchians()
        val on = AutoChange.passedArmOn(BreadthDonchianArm.SOURCE, BreadthDonchianArm.LABEL, BreadthDonchianArm.RESEARCH_ID, "your choice")
        assertEquals("${BreadthDonchianArm.LABEL} off: it runs in shadow (would-be trades, nothing bought).", Autopilot.apply(AutoChange.inverse(on, "undone by you"), false))
        assertFalse(view().on(BreadthDonchianArm.SOURCE))
        assertTrue("Donchian is never touched", view().on(DonchianArm.SOURCE))
        assertTrue(Autopilot.apply(on, false)!!.contains("live gates"))
        assertTrue(view().on(BreadthDonchianArm.SOURCE))
        // The update's own entry: Boss's, kept, once; its Undo turns it off (paper only, no PIN).
        org.junit.Assume.assumeTrue("the change log is in IraAlgo with Jarvis only", Autopilot.enabled())
        PassedArmsHost.testNoAutoOn = false
        PassedArmsHost.wipe(); bookFile.delete(); view()
        fun entries() = Autopilot.book.value.entries.filter { it.change.kind == AutoChange.Kind.PAPER_ARM_ON && it.change.target == "paperarm:${BreadthDonchianArm.SOURCE}" }
        val deadline = System.currentTimeMillis() + 10_000
        while (entries().isEmpty() && System.currentTimeMillis() < deadline) Thread.sleep(20)
        val e = entries().single()
        assertEquals(AutoChange.Status.KEPT, e.status)
        assertEquals("your choice", e.by)
        assertTrue(e.change.reason, e.change.reason.contains("Okay add it"))
        assertTrue(e.note, e.note.contains(BreadthDonchianArm.RISK))
        assertFalse("no PIN: paper only", Autopilot.undoNeedsPin(e.id))
        AutomationSupport.reloadFromDisk(PassedArmsHost); view(); Thread.sleep(200)
        assertEquals(1, entries().size)
        assertTrue(Autopilot.undo(e.id).startsWith("Undone"))
        assertFalse(view().on(BreadthDonchianArm.SOURCE))
    }

    /**
     * 19 Oct (Boss: no duplicate Donchian contracts): four indices breaking together - the option is bought once. 22 Oct (Boss: R72
     * is "our primary arm"): R72 decides first, so R72 buys the 1-ITM call and R51 does NOT buy it again: its trade is a would-be
     * one (nothing on the account), run by its own exits, so its record and the R72-vs-R51 comparison still count it.
     */
    @Test fun fourIndicesBreakingTogetherBuyBreadthsCallOnceAndKeepDonchiansAsAWouldBeTrade() {
        // 30 Oct: live shadow starts off now; R51 in shadow (so its entry cannot go live) keeps the twin rule as before.
        runBlocking { com.optionslab.app.data.ArmLive.setShadow(DonchianArm.SOURCE, true, pinConfirmed = false, log = false) }
        bothDonchians()
        runBlocking { PassedArmsHost.setLock(true); PassedArmsHost.setL25(true) }
        breadthMarket(up = setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"), until = LocalTime.of(9, 20))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        // (30 Oct: the arms that are off keep their own would-be trades too; these two are the ones compared here.)
        val open = PassedArmsHost.view.value.open.filter { it.arm == DonchianArm.SOURCE || it.arm == BreadthDonchianArm.SOURCE }
        assertEquals(open.toString(), 2, open.size)
        val br = open.single { it.arm == BreadthDonchianArm.SOURCE }
        val dn = open.single { it.arm == DonchianArm.SOURCE }
        assertNull("R72's is a real paper trade", br.shadow)
        assertTrue(br.orderId != null)
        assertEquals("R51's is a would-be trade", PassedArmsHost.SHADOW_TWIN, dn.shadow)
        assertNull("never a paper order", dn.orderId)
        // The same 1-ITM call, one lot on the account only; breadth's with Donchian's exits plus the lock and L25 (the book's switches).
        assertEquals(dn.symbol, br.symbol); assertTrue(br.symbol, br.symbol.contains("25050")); assertEquals("CE", br.right); assertEquals(65, br.qty)
        assertTrue(br.lock && br.l25)
        assertNull(br.breadth); assertEquals("Donchian's break labelled as confirmed", true, dn.breadth)
        assertEquals("one lot, never two", 65, Paper.state.positions.filter { it.symbol == br.symbol }.sumOf { it.quantity })
        assertEquals(1, Paper.state.orders.count { it.symbol == br.symbol && it.action == "BUY" })
        val x = PassedArmsHost.exitsOf(br, null)
        assertEquals(br.entry * 0.85, x.stop!!, 1e-9); assertNull(x.target); assertEquals("+5% locked once +25%", x.note)
        assertTrue(PassedArmsHost.tradeLine(dn, emptyMap()).contains("would-be"))
        assertTrue(PassedArmsHost.view.value.status["${DonchianArm.SOURCE}|NIFTY"].orEmpty().startsWith("would-be "))
        assertTrue(PassedArmsHost.view.value.status["${BreadthDonchianArm.SOURCE}|NIFTY"].orEmpty().startsWith("bought "))
        assertNothingAtZerodha()
        // The bar is decided once: the next pass buys nothing more.
        market(LocalTime.of(9, 21)); breadthMarket(setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"), LocalTime.of(9, 21)); tick(LocalTime.of(9, 21))
        assertEquals(2, PassedArmsHost.view.value.open.count { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertEquals(65, Paper.state.positions.filter { it.symbol == br.symbol }.sumOf { it.quantity })
        // 09:24 trades at 84 (under -15%): R72's stop sells its lot; R51's would-be trade closes on its own stop at the price seen.
        market(LocalTime.of(9, 25), call = { t -> if (t.isBefore(LocalTime.of(9, 24))) 100.0 else 84.0 })
        at(LocalTime.of(9, 25)); runBlocking { PassedArmsHost.manageOnly() }
        val closed = view().closed
        assertEquals(setOf(DonchianArm.SOURCE, BreadthDonchianArm.SOURCE), closed.map { it.arm }.toSet())
        assertTrue(closed.toString(), closed.all { it.why == "stop" && it.qty == 65 })
        val wb = closed.single { it.arm == DonchianArm.SOURCE }
        assertEquals(84.0, wb.exit!!, 1e-9)
        assertTrue("estimated charges of a real round trip", wb.charges > 0)
        assertEquals(0, Paper.state.positions.filter { it.symbol == br.symbol }.sumOf { it.quantity })
        // Its own record, from its own rows (read back from its file); the comparison for Boss still counts both.
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertEquals(PassedArmsHost.SHADOW_TWIN, view().closedOf(DonchianArm.SOURCE).single().shadow)
        assertNull(view().closedOf(BreadthDonchianArm.SOURCE).single().shadow)
        assertTrue(view().forwardLine(BreadthDonchianArm.SOURCE).startsWith("Forward test: 1 of 40"))
        val cmp = view().comparison()
        assertTrue(cmp, cmp.contains("R72 Breadth Donchian 1 trade, −₹") && cmp.contains("R51 Donchian 20 1 trade, −₹") &&
            cmp.contains("Donchian's trades breadth did not confirm: 0 trades, +₹0"))
        assertNothingAtZerodha()
    }

    /**
     * 22 Oct (Boss: "No breadth donchain ran today, which is our primary arm right now"): R72 decided last, so R52's entry in the
     * same pass took the same-direction cap's place and R72's break was kept only as a would-be trade. Now R72 decides first: with
     * room for one call, R72 buys it and R52's call is the would-be one.
     */
    /**
     * 22 Oct (Boss: "reserve R72's place"): with R72 on, at its bar close (09:20-09:22, ...) another arm may take only the first
     * call place of two; the last is kept for R72 and the refusal says so. Outside its bar close (09:23) the plain cap; R72 off, the
     * plain cap too.
     */
    @Test fun atR72sBarCloseTheLastPlaceIsKeptForItAndOnlyThen() {
        ExposureCapHost.resetForTest(paperOn = true); ExposureCapHost.setMax(2)
        only(BreadthDonchianArm.SOURCE)
        market(LocalTime.of(9, 25))
        val other = Paper.contractFor("NIFTY", day.plusDays(14), 25_000.0, Right.CE)!!
        fun buy(owner: String) = runBlocking { Paper.place(other, "BUY", 1, "MARKET", "MIS", null, null, com.optionslab.engine.sandbox.Quote(50.0), auto = owner) }
        at(LocalTime.of(9, 20), 2)
        assertEquals(BreadthDonchianArm.LABEL, PassedArmsHost.placeKeptFor(LocalTime.of(9, 20, 2)))
        // 25 Oct (Boss's decision on the arms audit): kept only while R72 has a break due that way. Before R72 has looked at this
        // bar: kept, as before (its break may be due). Looked, none due: nothing kept.
        PassedArmsHost.r72DueForTest(emptyMap())
        assertEquals(BreadthDonchianArm.LABEL, PassedArmsHost.placeKeptFor(day.atTime(9, 20, 2), 1))
        PassedArmsHost.r72DueForTest(emptyMap(), day.atTime(9, 20))
        assertNull(PassedArmsHost.placeKeptFor(day.atTime(9, 20, 2), 1))
        // A call break due until 09:23 (its fill window): the last call place is kept; a put is not.
        PassedArmsHost.r72DueForTest(mapOf(1 to day.atTime(9, 23)), day.atTime(9, 20))
        assertEquals(BreadthDonchianArm.LABEL, PassedArmsHost.placeKeptFor(day.atTime(9, 20, 2), 1))
        assertNull(PassedArmsHost.placeKeptFor(day.atTime(9, 20, 2), -1))
        assertTrue(buy("ORB").ok)
        val kept = buy("Liquidity 5m")
        assertTrue(kept.capped); assertTrue(kept.message, kept.message.contains("kept for ${BreadthDonchianArm.LABEL}"))
        // 09:23 is not a bar close: the second place goes to whoever comes.
        PassedArmsHost.r72DueForTest(emptyMap())
        at(LocalTime.of(9, 23), 0)
        assertNull(PassedArmsHost.placeKeptFor(LocalTime.of(9, 23)))
        assertTrue(buy("Liquidity 5m").ok)
        // R72 off: nothing is kept at any bar close; nor after 15:12.
        runBlocking { PassedArmsHost.setArmed(BreadthDonchianArm.SOURCE, false, log = false) }
        assertNull(PassedArmsHost.placeKeptFor(LocalTime.of(9, 25)))
        runBlocking { PassedArmsHost.setArmed(BreadthDonchianArm.SOURCE, true, log = false) }
        assertNull(PassedArmsHost.placeKeptFor(LocalTime.of(15, 15)))
        assertNull(PassedArmsHost.placeKeptFor(LocalTime.of(9, 15)))
        assertNothingAtZerodha()
    }

    /**
     * 25 Oct (Boss's decision on the arms audit; 22 Oct's diagnostics: Liquidity 15m refused at 09:30 while R72 had no signal): at a
     * bar close with no R72 break due, another arm takes the last place.
     */
    @Test fun withNoR72BreakDueTheLastPlaceIsNotKept() {
        ExposureCapHost.resetForTest(paperOn = true); ExposureCapHost.setMax(2)
        only(BreadthDonchianArm.SOURCE)
        market(LocalTime.of(9, 30))
        PassedArmsHost.r72DueForTest(emptyMap(), day.atTime(9, 30))
        val other = Paper.contractFor("NIFTY", day.plusDays(14), 25_000.0, Right.CE)!!
        fun buy(owner: String) = runBlocking { Paper.place(other, "BUY", 1, "MARKET", "MIS", null, null, com.optionslab.engine.sandbox.Quote(50.0), auto = owner) }
        at(LocalTime.of(9, 30), 3)
        assertTrue(buy("ORB").ok)
        assertTrue("the second place goes: R72 has no break due", buy("Liquidity 15m").ok)
        // A put break due: the call places are still free for others (the full cap refuses the third call as before).
        PassedArmsHost.r72DueForTest(mapOf(-1 to day.atTime(9, 33)), day.atTime(9, 30))
        assertTrue(buy("Liquidity 5m").message.startsWith("same-direction cap: 2 calls already open"))
        assertNothingAtZerodha()
    }

    @Test fun breadthDonchianTakesTheCapsPlaceBeforeOpenOutsideValueInTheSamePass() {
        ExposureCapHost.resetForTest(paperOn = true); ExposureCapHost.setMax(1)
        only(BreadthDonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setArmed(OovArm.SOURCE, true, log = false) }
        breadthMarket(up = setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"), until = LocalTime.of(9, 20))
        // NIFTY opens above yesterday's value (R52's call) and breaks its 20-bar high (R72's call), in the same 09:20 pass.
        market(LocalTime.of(9, 20), firstOpen = 25_100.0); tick(LocalTime.of(9, 20))
        val open = PassedArmsHost.view.value.open
        val br = open.single { it.arm == BreadthDonchianArm.SOURCE }
        assertNull("the primary arm's trade is real", br.shadow)
        assertTrue(br.orderId != null)
        val oov = open.single { it.arm == OovArm.SOURCE }
        assertTrue(oov.toString(), oov.shadow == PassedArmsHost.SHADOW_CAP || oov.shadow == PassedArmsHost.SHADOW_HELD)
        assertNull(oov.orderId)
        assertEquals("one call on the account: R72's", 1, Paper.state.orders.count { it.action == "BUY" })
        assertNothingAtZerodha()
    }

    /**
     * 19 Oct review (CLAUDE.md's LIVE rule): while R72's own entry could also go live (Live, AI trades on, its "Trade live" on and
     * out of shadow), the no-twin rule steps aside - keeping R72 off the option would skip its live trade too - so both buy, as
     * before. An arm still in shadow (R51 here) is never live-mirrored, so the rule (and the cap) apply to it: 22 Oct, with R72
     * deciding first, R72 buys (its live trade never skipped) and R51 keeps the would-be.
     */
    @Test fun whileBreadthCanGoLiveItsTwinIsBoughtAsBeforeSoItsLiveTradeIsNeverSkipped() {
        com.optionslab.app.data.ArmLive.testDefaultOff = false
        runBlocking {
            com.optionslab.app.data.ArmLive.setLive(BreadthDonchianArm.SOURCE, true, pinConfirmed = true, log = false)
            com.optionslab.app.data.ArmLive.setShadow(BreadthDonchianArm.SOURCE, false, pinConfirmed = true, log = false)
            // 30 Oct: live shadow starts off now - R51 is put in shadow here (Boss's own choice).
            com.optionslab.app.data.ArmLive.setShadow(DonchianArm.SOURCE, true, pinConfirmed = false, log = false)
        }
        runBlocking { com.optionslab.app.data.ArmLive.refresh() }
        com.optionslab.app.data.ArmLive.liveFlags()
        assertTrue(ExposureCapHost.liveMirrorPossible(BreadthDonchianArm.SOURCE))
        assertFalse("R51 is still in shadow", ExposureCapHost.liveMirrorPossible(DonchianArm.SOURCE))
        bothDonchians()
        breadthMarket(up = setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"), until = LocalTime.of(9, 20))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        // (30 Oct: the arms that are off keep their own would-be trades too; these two are the ones compared here.)
        val open = PassedArmsHost.view.value.open.filter { it.arm == DonchianArm.SOURCE || it.arm == BreadthDonchianArm.SOURCE }
        assertEquals(open.toString(), 2, open.size)
        val br = open.single { it.arm == BreadthDonchianArm.SOURCE }
        assertTrue("R72's own trade is real (its live trade is never skipped)", br.shadow == null && br.orderId != null)
        assertEquals("R51, in shadow, keeps the would-be", PassedArmsHost.SHADOW_TWIN, open.single { it.arm == DonchianArm.SOURCE }.shadow)
        assertEquals(65, Paper.state.positions.filter { it.symbol == br.symbol }.sumOf { it.quantity })
    }

    /**
     * 22 Oct, merge review (CLAUDE.md's LIVE rule): R72 decides first only while no other arm's entry could also go live. Here R51
     * could (Live, AI trades on, its "Trade live" on, out of shadow): R72 deciding first would take the option and skip R51's live
     * trade, so the order stays as before - R51 buys, R72 (paper only) keeps the would-be.
     */
    @Test fun whileAnotherArmCanGoLiveR72DoesNotDecideFirstSoThatLiveTradeIsNeverSkipped() {
        com.optionslab.app.data.ArmLive.testDefaultOff = false
        runBlocking {
            com.optionslab.app.data.ArmLive.setLive(DonchianArm.SOURCE, true, pinConfirmed = true, log = false)
            com.optionslab.app.data.ArmLive.setShadow(DonchianArm.SOURCE, false, pinConfirmed = true, log = false)
            // 30 Oct: live shadow starts off now - R72 is put in shadow here (Boss's own choice).
            com.optionslab.app.data.ArmLive.setShadow(BreadthDonchianArm.SOURCE, true, pinConfirmed = false, log = false)
        }
        runBlocking { com.optionslab.app.data.ArmLive.refresh() }
        com.optionslab.app.data.ArmLive.liveFlags()
        assertTrue(ExposureCapHost.liveMirrorPossible(DonchianArm.SOURCE))
        assertFalse("R72 is still in shadow", ExposureCapHost.liveMirrorPossible(BreadthDonchianArm.SOURCE))
        bothDonchians()
        breadthMarket(up = setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"), until = LocalTime.of(9, 20))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        // (30 Oct: the arms that are off keep their own would-be trades too; these two are the ones compared here.)
        val open = PassedArmsHost.view.value.open.filter { it.arm == DonchianArm.SOURCE || it.arm == BreadthDonchianArm.SOURCE }
        assertEquals(open.toString(), 2, open.size)
        val dn = open.single { it.arm == DonchianArm.SOURCE }
        assertTrue("R51's own trade is real (its live trade is never skipped)", dn.shadow == null && dn.orderId != null)
        assertEquals("R72, deciding after it, keeps the would-be", PassedArmsHost.SHADOW_TWIN, open.single { it.arm == BreadthDonchianArm.SOURCE }.shadow)
        assertEquals(65, Paper.state.positions.filter { it.symbol == dn.symbol }.sumOf { it.quantity })
    }

    /**
     * A book carried over from before 19 Oct: R51's trade (bought by the arm at 09:20) and R72's own lot of the very same option
     * (each with its own paper lot), as the arms bought them then. Today the arms never buy one option twice (the test above).
     */
    private fun legacyShared(): List<PassedArmsHost.Pos> {
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setArmed(BreadthDonchianArm.SOURCE, true, log = false) }
        breadthMarket(up = setOf("BANKNIFTY"), until = LocalTime.of(9, 20))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val dn = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals(DonchianArm.SOURCE, dn.arm)
        val c = Paper.contractOf(dn.symbol)!!
        val r = runBlocking { Paper.place(c, "BUY", 1, "MARKET", "MIS", null, null) }
        assertTrue(r.message, r.ok)
        val fill = Paper.state.trades.last { it.orderId == r.orderId }
        runBlocking { PassedArmsHost.addOpenForTest(PassedArmsHost.Pos(BreadthDonchianArm.SOURCE, "NIFTY", dn.symbol, "CE", 65, fill.price.toDouble(),
            dn.entryTime, r.orderId, entryRef = 100.0, charges = fill.charges.toDouble())) }
        val open = PassedArmsHost.view.value.open
        assertEquals(listOf(DonchianArm.SOURCE, BreadthDonchianArm.SOURCE), open.map { it.arm })
        assertEquals(130, Paper.state.positions.filter { it.symbol == dn.symbol }.sumOf { it.quantity })
        return open
    }

    /** Both arms' lots of the same option sold elsewhere in one sale (a square-off): each closes, each with only its share of its charges. */
    @Test fun aSharedOptionSoldElsewhereInOneSaleClosesBothWithTheirShareOfItsCharges() {
        val open = legacyShared()
        assertEquals(2, open.size)
        val c = Paper.contractOf(open.first().symbol)!!
        market(LocalTime.of(9, 22)); at(LocalTime.of(9, 22))
        val r = runBlocking { Paper.place(c, "SELL", 2, "MARKET", "MIS", null, null) }
        assertTrue(r.message, r.ok)
        val sale = Paper.state.trades.last { it.symbol == c.symbol && it.action == "SELL" }
        assertEquals(130, sale.quantity)
        runBlocking { PassedArmsHost.manageOnly() }
        val closed = view().closed
        assertEquals(2, closed.size)
        for (x in closed) {
            assertEquals("closed_elsewhere", x.why)
            val entryCharges = open.single { it.arm == x.arm }.charges
            assertEquals(entryCharges + sale.charges.toDouble() / 2, x.charges, 1e-6)
        }
        assertNothingAtZerodha()
    }

    /** Both arms in the same option; one lot sold elsewhere at [t] (at the call's price then): that sale, as a paper trade. */
    private fun sharedThenSold(t: LocalTime, call: Double = 100.0): Pair<List<PassedArmsHost.Pos>, com.optionslab.engine.sandbox.Trade> {
        val open = PassedArmsHost.view.value.open.takeIf { it.size == 2 } ?: legacyShared()
        assertEquals(2, open.size)
        val c = Paper.contractOf(open.first().symbol)!!
        market(t.plusMinutes(1), call = { call }); at(t)
        val r = runBlocking { Paper.place(c, "SELL", 1, "MARKET", "MIS", null, null) }
        assertTrue(r.message, r.ok)
        val sale = Paper.state.trades.last { it.symbol == c.symbol && it.action == "SELL" }
        assertEquals(65, sale.quantity)
        return open to sale
    }

    /**
     * 16 Oct (R72 review): one lot of the two sold elsewhere is noticed at once and closes the OLDEST trade (entry, then book
     * order) at that sale, with all its charges; the other's own stop later sells the last lot and is never taken for a sale
     * elsewhere - each sale's charges booked once.
     */
    @Test fun oneLotOfASharedOptionSoldElsewhereClosesTheOldestTradeAndTheOthersOwnExitIsItsOwn() {
        val (open, sale) = sharedThenSold(LocalTime.of(9, 22))
        runBlocking { PassedArmsHost.manageOnly() }
        val gone = view().closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals(open.first().arm, gone.arm)
        assertEquals("closed_elsewhere", gone.why)
        assertEquals(sale.price.toDouble(), gone.exit!!, 1e-9)
        assertEquals(open.first().charges + sale.charges.toDouble(), gone.charges, 1e-6)
        assertEquals("${sale.orderId}:65", gone.soldBy)
        assertEquals(open.last().arm, view().open.single().arm)
        // 09:24 trades at 84 (under -15%): the other's own stop sells the last lot.
        market(LocalTime.of(9, 25), call = { t -> if (t.isBefore(LocalTime.of(9, 24))) 100.0 else 84.0 })
        at(LocalTime.of(9, 25)); runBlocking { PassedArmsHost.manageOnly() }
        val closed = view().closed
        assertEquals(2, closed.size)
        val own = closed.single { it.arm == open.last().arm }
        assertEquals("stop", own.why)
        val exit = Paper.state.trades.last { it.symbol == sale.symbol && it.action == "SELL" }
        assertTrue(exit.orderId != sale.orderId)
        assertEquals(open.last().charges + exit.charges.toDouble(), own.charges, 1e-6)
        assertEquals("the first is never re-booked", gone, closed.single { it.arm == open.first().arm })
        assertEquals(0, Paper.state.positions.filter { it.symbol == sale.symbol }.sumOf { it.quantity })
        // Kept in the book: read back, the next look books nothing more.
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        at(LocalTime.of(9, 26)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals(closed.toSet(), view().closed.toSet())
        assertNothingAtZerodha()
    }

    /** 16 Oct (R72 review): two separate sales elsewhere, one lot each: each trade books its own sale's price and charges. */
    @Test fun twoSalesElsewhereOfASharedOptionEachBookTheirOwnPriceAndCharges() {
        val (open, first) = sharedThenSold(LocalTime.of(9, 22), call = 100.0)
        // Not looked at in between (the app was asleep): the second sale, at another price, before the next look.
        val (_, second) = sharedThenSold(LocalTime.of(9, 23), call = 120.0)
        assertTrue(first.orderId != second.orderId)
        runBlocking { PassedArmsHost.manageOnly() }
        val closed = view().closed
        assertEquals(2, closed.size)
        assertTrue(closed.all { it.why == "closed_elsewhere" })
        val a = closed.single { it.arm == open.first().arm }
        val b = closed.single { it.arm == open.last().arm }
        assertEquals(first.price.toDouble(), a.exit!!, 1e-9); assertEquals(open.first().charges + first.charges.toDouble(), a.charges, 1e-6)
        assertEquals(second.price.toDouble(), b.exit!!, 1e-9); assertEquals(open.last().charges + second.charges.toDouble(), b.charges, 1e-6)
        // Each booked to its own sale (so the first sale is never lost, nor the second counted twice).
        assertEquals("${first.orderId}:65", a.soldBy); assertEquals("${second.orderId}:65", b.soldBy)
        assertNothingAtZerodha()
    }

    /** 16 Oct (R72 review): Boss switching R72 back on from its row is logged with his "Okay add it", never the 15 Oct "Both". */
    @Test fun bossSwitchingBreadthBackOnFromItsRowIsLoggedAsHisOkayAddIt() {
        org.junit.Assume.assumeTrue("the change log is in IraAlgo with Jarvis only", Autopilot.enabled())
        bothDonchians()
        assertEquals("${BreadthDonchianArm.LABEL} off: it runs in shadow (would-be trades, nothing bought).", runBlocking { PassedArmsHost.setArmed(BreadthDonchianArm.SOURCE, false) })
        assertTrue(runBlocking { PassedArmsHost.setArmed(BreadthDonchianArm.SOURCE, true) }.contains("live gates"))
        fun kept() = Autopilot.book.value.entries.filter { it.change.kind == AutoChange.Kind.PAPER_ARM_ON &&
            it.change.target == "paperarm:${BreadthDonchianArm.SOURCE}" && it.status == AutoChange.Status.KEPT && it.change.to == AutoChange.ON }
        val deadline = System.currentTimeMillis() + 10_000
        while (kept().isEmpty() && System.currentTimeMillis() < deadline) Thread.sleep(20)
        val e = kept().single()
        assertEquals("your choice", e.by)
        assertTrue(e.change.reason, e.change.reason.startsWith("your \"Okay add it\" (16 Oct, after R72): "))
        assertFalse(e.change.reason, "Both" in e.change.reason)
    }

    /**
     * 25 Oct (app audit; 23 Oct: R51, R52 and Solo 2.0 were switched off between 09:49 and 10:36 and the timeline showed only "off →
     * on"): Boss's "off" from the row is logged too, dated today, as his choice; its Undo puts the arm back on; then "on" again closes
     * that entry and logs its own. Every flip, both ways, with who and when.
     */
    @Test fun bossSwitchingAnArmOffFromItsRowIsInTheTimelineTooAndItsUndoPutsItBackOn() {
        org.junit.Assume.assumeTrue("the change log is in IraAlgo with Jarvis only", Autopilot.enabled())
        only(OovArm.SOURCE)
        val target = "paperarm:${OovArm.SOURCE}"
        fun all() = Autopilot.book.value.entries.filter { it.change.kind == AutoChange.Kind.PAPER_ARM_ON && it.change.target == target }
        fun keptOff() = all().filter { it.status == AutoChange.Status.KEPT && it.change.to == AutoChange.SWITCHED_OFF }
        assertEquals("${OovArm.LABEL} off: it runs in shadow (would-be trades, nothing bought).", runBlocking { PassedArmsHost.setArmed(OovArm.SOURCE, false) })
        var deadline = System.currentTimeMillis() + 10_000
        while (keptOff().isEmpty() && System.currentTimeMillis() < deadline) Thread.sleep(20)
        val off = keptOff().single()
        assertEquals("your choice", off.by)
        assertEquals(AutoChange.ON, off.change.from)
        assertEquals(Market.today(), off.day)
        assertTrue(off.change.reason, off.change.reason.startsWith("you switched it off from its row"))
        val today = com.optionslab.ira.ChangeTimeline.fromAutopilot(Autopilot.book.value, Market.today())
        assertTrue(today.toString(), today.any { it.what == "${OovArm.LABEL}'s switch (paper): on → off" && it.agent == "You (logged by Autopilot)" })
        assertFalse("no PIN: paper only", Autopilot.undoNeedsPin(off.id))
        assertTrue(Autopilot.undo(off.id).startsWith("Undone"))
        assertTrue(view().on(OovArm.SOURCE))
        // Off and on again from the row: the off entry is closed and the on one logged, each dated today.
        assertEquals("${OovArm.LABEL} off: it runs in shadow (would-be trades, nothing bought).", runBlocking { PassedArmsHost.setArmed(OovArm.SOURCE, false) })
        assertTrue(runBlocking { PassedArmsHost.setArmed(OovArm.SOURCE, true) }.contains("live gates"))
        fun keptOn() = all().filter { it.status == AutoChange.Status.KEPT && it.change.to == AutoChange.ON }
        deadline = System.currentTimeMillis() + 10_000
        while (keptOn().isEmpty() && System.currentTimeMillis() < deadline) Thread.sleep(20)
        assertEquals(1, keptOn().size)
        assertTrue("the second off is closed, not left to undo later", keptOff().isEmpty())
        assertEquals(2, all().count { it.change.to == AutoChange.SWITCHED_OFF })
    }

    @Test fun threeIndicesBreakingIsNoBreadthTradeButDonchiansAndAFeedDownCountsAsNotBreaking() {
        bothDonchians()
        // NIFTY, BANKNIFTY and FINNIFTY break: Donchian buys NIFTY's call, breadth nothing.
        breadthMarket(up = setOf("BANKNIFTY", "FINNIFTY"), until = LocalTime.of(9, 20))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals(DonchianArm.SOURCE, p.arm)
        assertEquals("labelled: breadth did not confirm it", false, p.breadth)
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertEquals("the label is kept in the book", false, view().open.single().breadth)
    }

    @Test fun withSensexsFeedDownTheOtherFourBreakingStillBuy() {
        only(BreadthDonchianArm.SOURCE)
        breadthMarket(up = setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"), until = LocalTime.of(9, 20), off = setOf("SENSEX"))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        assertEquals(BreadthDonchianArm.SOURCE, PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }.arm)
        assertNothingAtZerodha()
    }

    @Test fun withSensexsFeedDownThreeBreakingBuyNothing() {
        only(BreadthDonchianArm.SOURCE)
        breadthMarket(up = setOf("BANKNIFTY", "FINNIFTY"), until = LocalTime.of(9, 20), off = setOf("SENSEX"))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        assertTrue(PassedArmsHost.view.value.open.none { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertTrue(Paper.state.orders.isEmpty())
    }

    @Test fun aBreadthTradeThatWasPlus25AndCameBackSellsAtAboutPlus5() {
        only(BreadthDonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setLock(true); PassedArmsHost.setL25(true) }
        breadthMarket(up = setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX"), until = LocalTime.of(9, 20))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals(BreadthDonchianArm.SOURCE, p.arm); assertTrue(p.lock && p.l25)
        val peak = p.entry * 1.26
        ride(LocalTime.of(9, 33), peak, peak)
        at(LocalTime.of(9, 33)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals(1, view().open.count { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertTrue(com.optionslab.ira.ArmExits.line(false, p.symbol)!!.contains("lock held"))
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        ride(LocalTime.of(9, 35), peak, p.entry * 1.055)
        at(LocalTime.of(9, 35)); runBlocking { PassedArmsHost.manageOnly() }
        val sold = view().closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals("lock", sold.why)
        assertTrue("${sold.exit} vs ${p.entry}", sold.exit!! in p.entry * 1.02..p.entry * 1.07)
        assertNothingAtZerodha()
    }

    @Test fun aRestartRestoresBreadthsOpenTradeFirstAndItsStopStillSells() {
        only(BreadthDonchianArm.SOURCE)
        breadthMarket(up = setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"), until = LocalTime.of(9, 20))
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        assertEquals(BreadthDonchianArm.SOURCE, PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }.arm)
        // The app is killed: the start-up's positions-first step reads the book before anything else and finds it open.
        PassedArmsHost.wipe()
        assertFalse(PassedArmsHost.holding())
        assertTrue(runBlocking { PositionsFirst.restore() })
        assertTrue(PassedArmsHost.holding())
        assertTrue("watched at full cadence, whatever the time", PassedArmsHost.wantsPass(16 * 60))
        market(LocalTime.of(9, 27), call = { t -> if (t.isBefore(LocalTime.of(9, 25))) 100.0 else 80.0 })
        at(LocalTime.of(9, 27)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("stop", PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }.why)
        assertFalse(PassedArmsHost.holding())
    }

    @Test fun breadthsFailedFortyTradeBarSwitchesItOffByItselfAndLeavesDonchianOn() {
        bothDonchians()
        val t0 = day.minusDays(3).atTime(10, 0)
        runBlocking { PassedArmsHost.addClosedForTest(List(40) { i ->
            PassedArmsHost.Pos(BreadthDonchianArm.SOURCE, "NIFTY", "B$i", "CE", 65, 100.0, t0.plusMinutes(i.toLong()), null, exit = 98.0, exitTime = t0, why = "stop") }) }
        tick(LocalTime.of(9, 0))
        val v = view()
        assertFalse(v.on(BreadthDonchianArm.SOURCE))
        assertTrue(v.paused[BreadthDonchianArm.SOURCE].orEmpty().contains("after 40 paper trades"))
        assertTrue(v.log.any { "${BreadthDonchianArm.LABEL} switched itself off on its forward-test bar" in it })
        assertTrue(v.on(DonchianArm.SOURCE))
    }

    // ---- R73 T7: R51 Donchian 20 takes a break only when Supertrend (10, 3) agrees (16 Oct, Boss) ------------------------------

    /** NIFTY yesterday: falling from 30,000 to 25,000 by 13:35, then flat at 25,000: Supertrend (10, 3) is down at the close. */
    private fun fallingYesterday(): List<Bar> {
        val d = day.minusDays(1)
        return (0 until 375).map { i -> val c = if (i < 260) 30_000.0 - 5_000.0 * i / 259 else 25_000.0
            Bar(d.atTime(9, 15).plusMinutes(i.toLong()), c, c + 1, c - 1, c) }
    }

    private val ce24950 = "NSE_FO|PA24950CE"

    /** Today's history read again from [h] (the day's earlier read dropped first). */
    private fun historyNow(h: (String) -> List<Bar>) {
        PassedArmsHost.testHistory = h
        PassedArmsHost.wipe()
        runBlocking { PassedArmsHost.prefetchNow(day) }
    }

    /**
     * After [fallingYesterday]: a 25,010 break at 09:19 (above the last 20 bars' 25,001 high; Supertrend stays down - it would
     * flip only above about 25,031), with the 24,950 CE listed too (the 1-ITM call of 25,010), priced at 100.
     */
    private fun fallingMarket(until: LocalTime) {
        val exp = day.plusDays(7)
        AutomationSupport.contracts(context, listOf(
            Upstox.Contract("NIFTY", exp, 25_050.0, Right.CE, 65, ce, "NIFTY-PA-25050CE"),
            Upstox.Contract("NIFTY", exp, 24_950.0, Right.CE, 65, ce24950, "NIFTY-PA-24950CE"),
            Upstox.Contract("NIFTY", exp, 25_150.0, Right.PE, 65, pe, "NIFTY-PA-25150PE"),
            Upstox.Contract("NIFTY", exp.plusDays(7), 25_000.0, Right.CE, 65, "NSE_FO|PANEXT", "NIFTY-PA-NEXT")))
        market(until, open = 25_010.0)
        minutes(ce24950, until) { 100.0 }
    }

    @Test fun theUpdateSwitchesTheSupertrendFilterOnOnceAndItsOwnUndoSwitchesItOff() {
        PassedArmsHost.testNoAutoOn = false
        PassedArmsHost.wipe(); bookFile.delete()
        assertTrue(view().stOn)
        assertEquals(1, view().log.count { "Supertrend filter turned on by the 16 Oct update" in it })
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(view().stOn)
        assertEquals(1, view().log.count { "Supertrend filter turned on" in it })
        assertTrue(PassedArmsHost.diagLine().contains("Supertrend filter (R73 T7) on for new breaks"))
        // Its own Undo: back to the plain rules (the lock and L25 untouched); paper only, no PIN; it stays undone after a restart.
        val on = AutoChange.passedSupertrend(true)
        assertNull(Autopilot.apply(on.copy(target = "filter:other"), false))
        assertTrue(Autopilot.apply(AutoChange.inverse(on, "undone by you"), false)!!.contains("plain rules"))
        assertFalse(view().stOn); assertTrue(view().lockOn); assertTrue(view().l25On)
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse("its Undo stays undone after a restart", view().stOn)
        assertTrue(PassedArmsHost.diagLine().contains("Supertrend filter (R73 T7) off for new breaks"))
        assertTrue(Autopilot.apply(on, false)!!.contains("Supertrend (10, 3) agrees"))
        assertTrue(view().stOn)
        assertEquals("${DonchianArm.LABEL}'s Supertrend filter is already on (paper only).", runBlocking { PassedArmsHost.setSupertrend(true) })
        // A book that cannot be read is never switched on by itself.
        PassedArmsHost.wipe(); bookFile.writeText("not a vault"); AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse(view().stOn)
    }

    @Test fun withTheFilterOnABreakSupertrendAgreesWithIsBoughtAndLabelled() {
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setSupertrend(true) }
        market(LocalTime.of(9, 20))
        tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals("CE", p.right); assertTrue(p.st)
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue("the label is kept on disk", view().open.single().st)
        assertNothingAtZerodha()
    }

    /**
     * 4 Nov (Boss's diagnostics: after Android closed the app at 13:40, R51's FINNIFTY and SENSEX breaks were skipped,
     * "Supertrend cannot be judged yet"): right after a restart the earlier sessions are still loading, so a break waits (not
     * decided) and the next look inside its fill window judges it - here Supertrend agrees, and it is bought and labelled.
     */
    @Test fun afterARestartABreakWaitsForTheEarlierSessionsAndIsJudgedInsideItsWindow() {
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setSupertrend(true) }
        val h0 = PassedArmsHost.testHistory!!
        val loaded = java.util.concurrent.CountDownLatch(1)
        try {
            PassedArmsHost.testHistory = { u -> loaded.await(10, java.util.concurrent.TimeUnit.SECONDS); h0(u) }
            PassedArmsHost.wipe()                                        // the restart: the day's memory is gone, the book's file stays
            assertTrue(PassedArmsHost.historyPending("NIFTY", day))
            // Flat at 25,000 until 10:58, then 25,100: today's 21st 5-minute bar breaks up (entry 11:00), as late in the day as
            // the 13:40 breaks of 4 Nov (the break needs no earlier session; only Supertrend's judgement does).
            fun market11(until: LocalTime) {
                minutes(niftyKey, until) { t -> if (t.isBefore(LocalTime.of(10, 59))) 25_000.0 else 25_100.0 }
                minutes(ce, until) { 100.0 }; minutes(pe, until) { 90.0 }
            }
            market11(LocalTime.of(11, 0))
            tick(LocalTime.of(11, 0))                                    // its history read starts in the background and waits
            assertTrue("nothing bought yet", PassedArmsHost.view.value.open.none { it.shadow != PassedArmsHost.SHADOW_OFF })
            assertFalse("not skipped: it waits", view().log.any { "Supertrend cannot be judged yet" in it })
            assertTrue(view().status.values.toString(), view().status.values.any { "waiting for the earlier sessions to load" in it })
            assertEquals(0, view().stUnjudged)
            loaded.countDown()
            val end = System.currentTimeMillis() + 10_000
            while (PassedArmsHost.historyPending("NIFTY", day) && System.currentTimeMillis() < end) Thread.sleep(20)
            assertFalse(PassedArmsHost.historyPending("NIFTY", day))
            market11(LocalTime.of(11, 1))
            tick(LocalTime.of(11, 1))                                    // inside its 11:00-11:02 fill window: judged now
            assertFalse("judged with the earlier sessions in", view().log.any { "Supertrend cannot be judged yet" in it })
            assertEquals(0, view().stUnjudged)
            val bought = PassedArmsHost.view.value.open.filter { it.shadow != PassedArmsHost.SHADOW_OFF }
            val against = view().log.any { "call break skipped: Supertrend (10, 3) is against it (R73 T7)" in it }
            assertTrue("Supertrend decided it: bought with the label, or skipped as against ($bought)", (bought.size == 1 && bought.single().st) != against)
        } finally {
            loaded.countDown()
            PassedArmsHost.testHistory = h0
        }
        assertNothingAtZerodha()
    }

    /** 4 Nov: the day's earlier sessions are kept on the phone, so a restart reads them back from the file (no Upstox read). */
    @Test fun theEarlierSessionsComeBackFromThePhoneAfterARestart() {
        val h0 = PassedArmsHost.testHistory
        val d0 = PassedArmsHost.testDaily
        try {
            val ones = yesterday()
            PassedArmsHost.writeHistCache("NIFTY", day, ones, emptyList())
            PassedArmsHost.writeHistCache(PassedArmsHost.VIX, day, ones.map { it.copy(open = 15.0, high = 15.5, low = 14.5, close = 15.0) }, emptyList())
            assertEquals(ones, PassedArmsHost.readHistCache("NIFTY", day)!!.first)
            assertNull("another day's file is never used", PassedArmsHost.readHistCache("NIFTY", day.plusDays(1)))
            PassedArmsHost.testHistory = null; PassedArmsHost.testDaily = null
            PassedArmsHost.wipe()
            assertNull(PassedArmsHost.history("NIFTY", day))
            runBlocking { PassedArmsHost.prefetchNow(day, listOf("NIFTY")) }
            assertEquals(1, PassedArmsHost.history("NIFTY", day)!!.sessions.size)
            assertNotNull(PassedArmsHost.history(PassedArmsHost.VIX, day))
            assertFalse(PassedArmsHost.historyPending("NIFTY", day))
        } finally {
            PassedArmsHost.testHistory = h0; PassedArmsHost.testDaily = d0
        }
    }

    @Test fun withTheFilterOnABreakSupertrendIsAgainstIsSkipped() {
        historyNow { u -> if (u == "NIFTY") fallingYesterday() else emptyList() }
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setSupertrend(true) }
        fallingMarket(LocalTime.of(9, 20))
        tick(LocalTime.of(9, 20))
        assertTrue("nothing bought", PassedArmsHost.view.value.open.isEmpty())
        assertTrue(view().log.any { "break skipped: Supertrend (10, 3) is against it (R73 T7)" in it })
        assertTrue(Paper.state.positions.none { it.quantity != 0 })
        // Decided once: the next pass does not buy it either.
        fallingMarket(LocalTime.of(9, 21)); tick(LocalTime.of(9, 21))
        assertTrue(PassedArmsHost.view.value.open.none { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertNothingAtZerodha()
    }

    @Test fun withTheFilterOffTheSameBreakIsBoughtOnThePlainRules() {
        historyNow { u -> if (u == "NIFTY") fallingYesterday() else emptyList() }
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setSupertrend(false) }
        fallingMarket(LocalTime.of(9, 20))
        tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals("CE", p.right); assertTrue(p.symbol, p.symbol.contains("24950")); assertFalse("a plain-rules trade", p.st)
        assertNothingAtZerodha()
    }

    @Test fun withTheFilterOnABreakWithNoEarlierSessionIsNotJudgedSoNotTaken() {
        historyNow { emptyList() }
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setSupertrend(true) }
        // Flat at 25,000 until 10:55, then 25,100: today's 21st bar breaks up (entry 11:00), with no earlier session in.
        val until = LocalTime.of(11, 0)
        minutes(niftyKey, until) { t -> if (t.isBefore(LocalTime.of(10, 59))) 25_000.0 else 25_100.0 }
        minutes(ce, until) { 100.0 }; minutes(pe, until) { 90.0 }
        tick(LocalTime.of(11, 0))
        assertTrue(PassedArmsHost.view.value.open.none { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertTrue(view().log.any { "Supertrend cannot be judged yet" in it })
        // 16 Oct (R73 review): counted where Boss sees it - the row, Jarvis and the diagnostics - and kept over a restart.
        assertEquals(1, view().stUnjudged)
        assertTrue(PassedArmsHost.diagLine(), PassedArmsHost.diagLine().contains("Supertrend filter (R73 T7) on for new breaks, 1 not judged today"))
        assertFalse("said once, not again from its kept line", PassedArmsHost.diagLine().contains("Supertrend not judged"))
        assertTrue(com.optionslab.app.ui.screens.passedStatusLine(DonchianArm.SOURCE, view()).endsWith(" · 1 not judged by Supertrend"))
        val said = runBlocking { PassedArmsHost.talk(com.optionslab.ira.PassedArmsTalk.Topic.DONCHIAN) }
        assertTrue(said, "Today Supertrend could not judge 1 break (no earlier session in), so it was not taken." in said)
        assertTrue(said, DonchianArm.ST_RULE in said)
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertEquals(1, view().stUnjudged)
        assertNothingAtZerodha()
    }

    /** Flat at 25,000 (high 25,001, low 24,999) on [d], 09:15 - 15:29. */
    private fun flat(d: LocalDate, base: Double = 25_000.0): List<Bar> =
        (0 until 375).map { Bar(d.atTime(9, 15).plusMinutes(it.toLong()), base, base + 1, base - 1, base) }

    @Test fun theSupertrendFilterIsR51sOnlyBreadthDonchianStillBuysABreakSupertrendIsAgainst() {
        // 16 Oct (R73 review): the filter is passed to R51's taking only; R72 keeps its own rules (R73: it does not help R72).
        bothDonchians()
        runBlocking { PassedArmsHost.setSupertrend(true) }
        breadthMarket(up = setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"), until = LocalTime.of(9, 20))
        historyNow { u -> if (u == "NIFTY") fallingYesterday() else bases[u]?.let { flat(day.minusDays(1), it) }.orEmpty() }
        fallingMarket(LocalTime.of(9, 20))
        tick(LocalTime.of(9, 20))
        val open = PassedArmsHost.view.value.open
        assertEquals(open.toString(), listOf(BreadthDonchianArm.SOURCE), open.map { it.arm })
        assertTrue(open.single().symbol, open.single().symbol.contains("24950")); assertFalse("R72's trade is never labelled as filtered", open.single().st)
        assertTrue(view().log.any { DonchianArm.LABEL in it && "call break skipped: Supertrend (10, 3) is against it (R73 T7)" in it })
        assertNothingAtZerodha()
    }

    @Test fun supertrendIsSeededFromEveryEarlierSessionInMemoryNotOnlyTheLastTwo() {
        // 16 Oct (R73 review): a fall three sessions back, then two flat sessions. Over the whole series (the research's way)
        // Supertrend is still down at 25,004 (its band sits near 25,006); seeded from the last two flat sessions only it starts
        // up. Donchian's own break (a close above the last 20 bars' 25,001) is the same either way.
        historyNow { u -> if (u != "NIFTY") emptyList() else
            fallingYesterday().map { it.copy(start = it.start.minusDays(2)) } + flat(day.minusDays(2)) + flat(day.minusDays(1)) }
        assertEquals(3, PassedArmsHost.history("NIFTY", day)!!.sessions.size)
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setSupertrend(true) }
        fallingMarket(LocalTime.of(9, 20))
        minutes(niftyKey, LocalTime.of(9, 20)) { t -> if (t.isBefore(LocalTime.of(9, 19))) 25_000.0 else 25_004.0 }
        tick(LocalTime.of(9, 20))
        assertTrue(PassedArmsHost.view.value.open.toString(), PassedArmsHost.view.value.open.isEmpty())
        assertTrue(view().log.any { "call break skipped: Supertrend (10, 3) is against it (R73 T7)" in it })
        assertEquals(0, view().stUnjudged)
        assertNothingAtZerodha()
    }

    // ---- 26 Oct (research R105: the paper Donchian trades against the backtest) -----------------------------------------------

    /** The option's own candles: 100 flat from 09:15 to [flatUntil] (exclusive), then [after] as they are. */
    private fun optionMinutes(key: String, flatUntil: LocalTime, vararg after: FakeUpstox.Candle) {
        val out = ArrayList<FakeUpstox.Candle>()
        var t = LocalTime.of(9, 15)
        while (t.isBefore(flatUntil)) { out += FakeUpstox.Candle(t, 100.0, 101.0, 99.0, 100.0); t = t.plusMinutes(1) }
        upstox.minutes[key] = out + after
    }

    /**
     * R105 lead 4 (21 Oct: R72's BANKNIFTY put sold Rs 216 below its +5% lock): a stop reached on a minute that opened above it is
     * booked at the stop's level - where a resting order fills it, and where the research books it - even when the look that saw
     * it came later and the paper account's market sale filled lower. The account's own fill is kept beside it, labelled.
     */
    @Test fun aStopReachedBetweenLooksIsBookedAtItsLevelNotTheLaterFill() {
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setLock(false) }
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        val level = p.entry * (1 - DonchianArm.EXITS.stop!!)
        // 09:24 opens at 95 and trades down to 84 (through the stop), 09:25 at 80: the look at 09:26 sees it only then.
        optionMinutes(ce, LocalTime.of(9, 24), FakeUpstox.Candle(LocalTime.of(9, 24), 95.0, 95.0, 84.0, 84.0),
            FakeUpstox.Candle(LocalTime.of(9, 25), 80.0, 81.0, 79.0, 80.0))
        at(LocalTime.of(9, 26)); runBlocking { PassedArmsHost.manageOnly() }
        val sold = PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals("stop", sold.why)
        assertEquals("booked at the stop's level", level, sold.exit!!, 1e-6)
        val fill = Paper.state.trades.last { it.symbol == p.symbol && it.action == "SELL" }.price.toDouble()
        assertTrue("the account sold at the later price: $fill", fill < level - 1.0)
        assertEquals("the account's own fill is kept beside it", fill, sold.paperFill!!, 1e-9)
        assertEquals(0, Paper.state.positions.filter { it.symbol == p.symbol }.sumOf { it.quantity })
        assertNothingAtZerodha()
    }

    /** A gap through the stop (09:24 opens at 78): the research fills at that open, and so is it booked - never the level above it. */
    @Test fun aGapThroughTheStopIsBookedAtTheMinutesOpen() {
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setLock(false) }
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        optionMinutes(ce, LocalTime.of(9, 24), FakeUpstox.Candle(LocalTime.of(9, 24), 78.0, 79.0, 77.0, 78.0))
        at(LocalTime.of(9, 25)); runBlocking { PassedArmsHost.manageOnly() }
        val sold = PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals("stop", sold.why)
        assertEquals("the gap's open, never the level above it", 78.0, sold.exit!!, 1e-9)
        assertTrue(sold.exit!! < p.entry * 0.85)
    }

    /**
     * R105 lead 4 (OPEN POSITIONS FIRST): a held option whose minutes are slow to come (a slow feed) never holds its exit look:
     * the look waits [PassedArmsHost.EXIT_READ_WAIT_MS] at most and decides on what it has; the read finishes by itself.
     */
    @Test fun aSlowMinuteReadNeverHoldsTheExitLook() {
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setLock(false) }
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        market(LocalTime.of(9, 22)); at(LocalTime.of(9, 22)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals(1, PassedArmsHost.view.value.open.count { it.shadow != PassedArmsHost.SHADOW_OFF })
        val released = java.util.concurrent.CountDownLatch(1)
        upstox.gate = { key -> if (key == ce) released.await(6, java.util.concurrent.TimeUnit.SECONDS) }
        try {
            at(LocalTime.of(9, 23))
            val t0 = System.nanoTime()
            runBlocking { PassedArmsHost.manageOnly() }
            val ms = (System.nanoTime() - t0) / 1_000_000
            assertTrue("the look took $ms ms", ms < PassedArmsHost.EXIT_READ_WAIT_MS + 1_500)
            assertEquals("still held: nothing reached its exit", 1, PassedArmsHost.view.value.open.count { it.shadow != PassedArmsHost.SHADOW_OFF })
        } finally { released.countDown(); upstox.gate = null }
        Thread.sleep(1_500)      // the held read ends by itself
        // The read came back by itself: the next look has it (09:24 under the stop: sold).
        market(LocalTime.of(9, 25), call = { t -> if (t.isBefore(LocalTime.of(9, 24))) 100.0 else 84.0 })
        at(LocalTime.of(9, 25)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("stop", PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }.why)
        assertNothingAtZerodha()
    }

    /**
     * Review (26 Oct): when a held option's minute read fails, the minutes kept from an earlier look are used for the walk only - an
     * old close never stands in for the price now. Here the kept minutes end at 09:21 (all at 100) and the read at 09:30 hangs: the
     * price is read as a quote (84, under the stop) and the stop sells, where the old close would have held it.
     */
    @Test fun aFailedReadNeverLetsAnOldCloseStandInForThePriceNow() {
        only(DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setLock(false) }
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        market(LocalTime.of(9, 22)); at(LocalTime.of(9, 22)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals(1, PassedArmsHost.view.value.open.count { it.shadow != PassedArmsHost.SHADOW_OFF })
        // The option trades at 84 from 09:24; the next exit read hangs (past the look's wait), the quote after it does not.
        market(LocalTime.of(9, 30), call = { t -> if (t.isBefore(LocalTime.of(9, 24))) 100.0 else 84.0 })
        val released = java.util.concurrent.CountDownLatch(1)
        val first = java.util.concurrent.atomic.AtomicBoolean(true)
        upstox.gate = { key -> if (key == ce && first.getAndSet(false)) released.await(6, java.util.concurrent.TimeUnit.SECONDS) }
        try {
            at(LocalTime.of(9, 30)); runBlocking { PassedArmsHost.manageOnly() }
        } finally { released.countDown(); upstox.gate = null }
        Thread.sleep(1_500)      // the held read ends by itself
        val sold = PassedArmsHost.view.value.closed.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals("stop", sold.why)
        assertTrue("${sold.exit}", sold.exit!! < 90.0)
        assertNothingAtZerodha()
    }

    /**
     * R105 lead 3 ("the fill window passed"): at 09:20:20 the index's 09:19 minute has not come yet, so the 09:15 bar cannot be judged;
     * the entry check plans to look again 10 s on (not the next full pass), reads the index again within the same minute, and buys
     * the break inside its window. Past the window nothing is planned.
     */
    @Test fun aBarNotWholeAtTheBarCloseIsTriedAgainTenSecondsOnAndBoughtInItsWindow() {
        only(DonchianArm.SOURCE)
        market(LocalTime.of(9, 19))
        tick(LocalTime.of(9, 20))
        assertTrue(PassedArmsHost.view.value.open.none { it.shadow != PassedArmsHost.SHADOW_OFF })
        assertEquals(day.atTime(9, 20, 30), PassedArmsHost.plannedRetry)
        // The minute lands; the retry (same minute) reads the index again and buys.
        market(LocalTime.of(9, 20))
        tick(LocalTime.of(9, 20), seconds = 30)
        val p = PassedArmsHost.view.value.open.single { it.shadow != PassedArmsHost.SHADOW_OFF }
        assertEquals("CE", p.right)
        assertNothingAtZerodha()
        // Outside a bar's first minutes (or once nothing is pending) no retry is planned.
        tick(LocalTime.of(9, 23), seconds = 10)
        assertNull(PassedArmsHost.plannedRetry)
    }

    /** The retry is paper only: while one of these arms could be mirrored live, nothing is planned (a live entry is never added). */
    @Test fun noRetryIsPlannedWhileAnArmCouldTradeLive() {
        com.optionslab.app.data.ArmLive.testDefaultOff = false
        runBlocking { com.optionslab.app.data.ArmLive.setShadow(DonchianArm.SOURCE, false, pinConfirmed = true, log = false) }
        only(DonchianArm.SOURCE)
        // Nothing has read the live flags yet (as after a fresh start: the test app wipes them): the cap's memory-only check cannot
        // tell, so the retry reads them itself before planning.
        market(LocalTime.of(9, 19))
        tick(LocalTime.of(9, 20))
        assertTrue("Live is known now", ExposureCapHost.liveMirrorPossible(DonchianArm.SOURCE))
        assertNull(PassedArmsHost.plannedRetry)
        assertNothingAtZerodha()
    }

    /** The plain-rules record keeps the same-direction cap's would-be trades: counted in R72's record, apart from the forward bar. */
    @Test fun capRefusedBreaksStayInThePlainRulesRecordLabelledApart() {
        val v = view()
        val wb = PassedArmsHost.Pos(BreadthDonchianArm.SOURCE, "NIFTY", "NIFTY-X", "PE", 65, 100.0, day.atTime(9, 20), null, exit = 90.0,
            exitTime = day.atTime(9, 40), why = "stop", shadow = PassedArmsHost.SHADOW_CAP)
        runBlocking { PassedArmsHost.addClosedForTest(listOf(wb)) }
        val after = view()
        assertEquals(v.closedOf(BreadthDonchianArm.SOURCE).size + 1, after.closedOf(BreadthDonchianArm.SOURCE).size)
        assertEquals(1, after.wouldBeOf(BreadthDonchianArm.SOURCE).count { it.shadow == PassedArmsHost.SHADOW_CAP })
        assertTrue(after.forwardLine(BreadthDonchianArm.SOURCE), after.forwardLine(BreadthDonchianArm.SOURCE).startsWith("Forward test: 0 of 40"))
    }

    // ---- 1 Nov (Boss: "Make the change the arms"): R72's wide-day skip and R52's 09:25 no-progress exit -----------------------

    @Test fun theUpdateSwitchesTheWideDaySkipAndTheNoProgressExitOnOnceAndTheirUndoSwitchesThemOff() {
        PassedArmsHost.testNoAutoOn = false
        PassedArmsHost.wipe(); bookFile.delete()
        org.junit.Assume.assumeFalse(com.optionslab.app.BuildConfig.GOLD)
        assertTrue(view().wideOn); assertTrue(view().np5On)
        assertEquals(1, view().log.count { "wide-day skip turned on by the 1 Nov update" in it })
        assertEquals(1, view().log.count { "09:25 no-progress exit turned on by the 1 Nov update" in it })
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(view().wideOn); assertTrue(view().np5On)
        assertEquals("once only", 1, view().log.count { "wide-day skip turned on" in it })
        assertTrue(PassedArmsHost.diagLine().contains("wide-day skip (R140) on for new breaks (live in shadow)"))
        assertTrue(PassedArmsHost.diagLine().contains("09:25 no-progress exit (R142) on for new trades (live in shadow)"))
        // Each Undo flips only its own switch (paper only, no PIN); another target does nothing.
        val wide = AutoChange.passedWideSkip(true)
        assertNull(Autopilot.apply(wide.copy(target = "filter:other"), false))
        assertTrue(Autopilot.apply(AutoChange.inverse(wide, "undone by you"), false)!!.contains("after a wide day again"))
        assertFalse(view().wideOn); assertTrue(view().np5On)
        val np5 = AutoChange.passedNoProgress(true)
        assertTrue(Autopilot.apply(AutoChange.inverse(np5, "undone by you"), false)!!.contains("plain exits"))
        assertFalse(view().np5On)
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse("its Undo stays undone after a restart", view().wideOn); assertFalse(view().np5On)
        assertTrue(Autopilot.apply(wide, false)!!.contains("no new paper break"))
        assertTrue(Autopilot.apply(np5, false)!!.contains("09:25"))
        assertTrue(view().wideOn && view().np5On)
        // A book that cannot be read is never switched on by itself.
        PassedArmsHost.wipe(); bookFile.writeText("not a vault"); AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse(view().wideOn); assertFalse(view().np5On)
    }

    /** 21 daily candles of NIFTY up to the previous session (the calendar's; [lag] sessions earlier): ranges 100, the newest's [last]. */
    private fun niftyDaily(last: Double, lag: Long = 0): List<Bar> {
        val prev = PassedArmsHost.previousSession(day)!!.minusDays(lag)
        return (20 downTo 0).map { k ->
            val r = if (k == 0) last else 100.0
            Bar(prev.minusDays(k.toLong()).atStartOfDay(), 25_000.0, 25_000.0 + r / 2, 25_000.0 - r / 2, 25_000.0)
        }
    }

    /**
     * R72 on, its wide-day skip [skipOn], NIFTY's daily candles with yesterday's range [last] ([candles] false: none read), the
     * history read first (so no write of the book is pending when it is), then the 09:20 breadth break (NIFTY + 3 others).
     */
    private fun wideDay(last: Double, skipOn: Boolean = true, candles: Boolean = true, lag: Long = 0, paper: Boolean = true,
                        arm: String = BreadthDonchianArm.SOURCE) {
        PassedArmsHost.testDaily = { u -> if (u == "NIFTY" && candles) niftyDaily(last, lag) else emptyList() }
        PassedArmsHost.testHistory = { u -> if (u == "NIFTY") yesterday() else bases[u]?.let { b ->
            (0 until 375).map { Bar(day.minusDays(1).atTime(9, 15).plusMinutes(it.toLong()), b, b + 1, b - 1, b) } }.orEmpty() }
        PassedArmsHost.wipe(); runBlocking { PassedArmsHost.prefetchNow(day) }
        only(arm)
        runBlocking { PassedArmsHost.setWideSkip(skipOn) }
        if (paper) paperOnly(arm)
        market(LocalTime.of(9, 21))
        for (u in setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY")) {
            val b = bases.getValue(u)
            minutes(indexKeys.getValue(u), LocalTime.of(9, 21)) { t -> if (t.isBefore(LocalTime.of(9, 19))) b else b * 1.004 }
        }
    }

    // ---- 6 Nov (Boss: "R72 picker (shadow log)"): R151's picker scores and logs R72's breaks, never changing a trade ------------

    @Test fun theUpdateSwitchesThePickerOnOnceAndItsUndoSwitchesItOff() {
        PassedArmsHost.testNoAutoOn = false
        PassedArmsHost.wipe(); bookFile.delete()
        org.junit.Assume.assumeFalse(com.optionslab.app.BuildConfig.GOLD)
        assertTrue(view().pickOn)
        assertEquals(1, view().log.count { "R72 picker and R51 picker: turned on by the 6 Nov update" in it && "failed gates, Boss's exception" in it })
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(view().pickOn)
        assertEquals("once only", 1, view().log.count { "R72 picker and R51 picker: turned on by the 6 Nov update" in it })
        assertTrue(PassedArmsHost.diagLine(), PassedArmsHost.diagLine().contains("R72 picker on (failed gates, Boss's exception)"))
        assertTrue(PassedArmsHost.diagLine(), PassedArmsHost.diagLine().contains("R51 picker on (failed gates, Boss's exception)"))
        val pick = AutoChange.passedPicker(true)
        // Off adds live trades back: without the PIN it is refused and the pickers stay on; with it they go off.
        assertNull(Autopilot.apply(AutoChange.inverse(pick, "undone by you"), false))
        assertTrue(view().pickOn)
        assertTrue(Autopilot.apply(AutoChange.inverse(pick, "undone by you"), true)!!.contains("taken without them"))
        assertFalse(view().pickOn)
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse("its Undo stays undone after a restart", view().pickOn)
        assertTrue(Autopilot.apply(pick, false)!!.contains("is skipped, on paper and live"))
        assertTrue(view().pickOn)
        // A book that cannot be read is never switched on by itself.
        PassedArmsHost.wipe(); bookFile.writeText("not a vault"); AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse(view().pickOn)
    }

    /** All six of the picker's histories (the five indices and India VIX): 25 sessions of minutes and 300 daily candles each. */
    private fun pickerHistory() {
        val prev = PassedArmsHost.previousSession(day)!!
        val base = bases + ("INDIAVIX" to 14.0)
        val sessions = generateSequence(prev) { it.minusDays(1) }.filter { Market.isTradingDay(it) }.take(25).toList()
        PassedArmsHost.testHistory = { u -> base[u]?.let { b -> sessions.flatMap { d ->
            (0 until 375).map { m -> val x = b * (1 + 0.0004 * (m % 9)); Bar(d.atTime(9, 15).plusMinutes(m.toLong()), x, x + 1, x - 1, x) } } }.orEmpty() }
        PassedArmsHost.testDaily = { u -> base[u]?.let { b -> (300 downTo 1).map { k ->
            Bar(prev.minusDays(k.toLong() - 1).atStartOfDay(), b, b * 1.01, b * 0.99, b * (1 + 0.001 * (k % 7))) } }.orEmpty() }
        runBlocking { PassedArmsHost.prefetchPickerNow(day) }
    }

    /** R72 on an ordinary day (its 09:20 breadth break), the picker [on]; [history]: its six histories read first. */
    private fun pickerDay(on: Boolean, history: Boolean = true) {
        wideDay(110.0)
        runBlocking { PassedArmsHost.setPicker(on) }
        if (history) pickerHistory()
    }

    /**
     * Boss's exception (CLAUDE.md): with the picker on, R72's 09:20 break is scored before its buy - taken when the score is at or
     * above 0.4656, else skipped (a would-be trade, never at Zerodha); either way logged once and the score kept on the position.
     */
    @Test fun thePickerDecidesR72sBreakAndLogsItOnce() {
        pickerDay(true)
        tick(LocalTime.of(9, 21))
        val v = view()
        val mine = v.open.filter { it.arm == BreadthDonchianArm.SOURCE }
        assertEquals(v.log.toString(), 1, mine.size)
        val p = mine.single()
        val score = p.pick
        assertNotNull("its score is kept on the position", score)
        if (score!! >= R72Picker.THRESHOLD) assertNull("taken: a real paper trade", p.shadow)
        else {
            assertEquals("skipped: a would-be trade", PassedArmsHost.SHADOW_PICK, p.shadow)
            val said = v.status["${BreadthDonchianArm.SOURCE}|NIFTY"].orEmpty()
            assertTrue(said, said.contains("break skipped: R151's picker scored it") && said.contains("your exception"))
        }
        assertEquals(v.log.toString(), 1, v.log.count { "R72 picker 09:20" in it && "breaks: NIFTY " in it })
        tick(LocalTime.of(9, 22))
        assertEquals("decided and logged once", 1, view().log.count { "R72 picker 09:20" in it })
        assertEquals(1, view().open.count { it.arm == BreadthDonchianArm.SOURCE })
        assertNothingAtZerodha()
    }

    /** A break the picker skips is a would-be trade only: nothing bought, so nothing for the live copy either. */
    @Test fun aSkippedBreakIsAWouldBeTradeNeverBought() {
        pickerDay(true)
        PassedArmsHost.testPickThreshold = 1.1                  // every score under it: the break is skipped
        try {
            tick(LocalTime.of(9, 21))
            val p = view().open.single { it.arm == BreadthDonchianArm.SOURCE }
            assertEquals(PassedArmsHost.SHADOW_PICK, p.shadow)
            assertNull(p.orderId)
            assertTrue(view().open.none { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
        } finally { PassedArmsHost.testPickThreshold = null }
    }

    @Test fun withThePickerOffNothingIsScoredAndTheTradeIsTheSame() {
        pickerDay(false)
        tick(LocalTime.of(9, 21))
        val v = view()
        val r72 = v.open.filter { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null }
        assertEquals(1, r72.size)
        assertNull(r72.single().pick)
        assertTrue(v.log.none { "R72 picker 09:20" in it })
    }

    @Test fun beforeThePickersHistoryIsInTheBreakIsTakenAndScoredOnceItComes() {
        pickerDay(true, history = false)
        tick(LocalTime.of(9, 21))
        tick(LocalTime.of(9, 21), seconds = 40)
        var v = view()
        assertEquals("taken as always", 1, v.open.count { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
        assertNull(v.open.single { it.arm == BreadthDonchianArm.SOURCE }.pick)
        assertEquals("said once", 1, v.log.count { "history is still loading" in it })
        assertTrue(v.log.none { "R72 picker 09:20" in it })
        // The history comes in: the break is scored on the next look and its trade gets the score.
        pickerHistory()
        tick(LocalTime.of(9, 22))
        v = view()
        assertEquals(1, v.log.count { "R72 picker 09:20" in it })
        assertNotNull(v.open.single { it.arm == BreadthDonchianArm.SOURCE }.pick)
        assertEquals(1, v.open.count { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
    }

    /** A history with too few sessions is not kept: nothing is scored from less than the research had. */
    @Test fun aShortHistoryIsNeverScoredFrom() {
        pickerDay(true, history = false)
        val base = bases + ("INDIAVIX" to 14.0)
        PassedArmsHost.testHistory = { u -> base[u]?.let { b -> (0 until 375).map { Bar(day.minusDays(1).atTime(9, 15).plusMinutes(it.toLong()), b, b + 1, b - 1, b) } }.orEmpty() }
        PassedArmsHost.testDaily = { u -> base[u]?.let { b -> (300 downTo 1).map { k -> Bar(day.minusDays(k.toLong()).atStartOfDay(), b, b, b, b) } }.orEmpty() }
        runBlocking { PassedArmsHost.prefetchPickerNow(day) }
        tick(LocalTime.of(9, 21))
        val v = view()
        assertEquals(1, v.open.count { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
        assertNull(v.open.single { it.arm == BreadthDonchianArm.SOURCE }.pick)
        assertTrue(v.log.none { "R72 picker 09:20" in it })
    }

    /** CLAUDE.md (open positions first): the picker's download hanging never holds up a pass or the open trade's exit check. */
    @Test fun aStuckPickerDownloadNeverHoldsUpTheWatch() {
        pickerDay(true, history = false)
        val hold = java.util.concurrent.CountDownLatch(1)
        val plain = PassedArmsHost.testHistory
        PassedArmsHost.testHistory = { u -> hold.await(30, java.util.concurrent.TimeUnit.SECONDS); plain?.invoke(u).orEmpty() }
        try {
            val t0 = System.nanoTime()
            tick(LocalTime.of(9, 21))                        // the buy; the picker's download starts in the background and hangs
            runBlocking { PassedArmsHost.manageOnly() }       // the open trade's exit check
            tick(LocalTime.of(9, 22))
            val ms = (System.nanoTime() - t0) / 1_000_000
            assertTrue("the passes did not wait for the download ($ms ms)", ms < 20_000)
            assertEquals(1, view().open.count { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
        } finally { hold.countDown(); PassedArmsHost.testHistory = plain }
    }

    // ---- 6 Nov (Boss: "Do whatever you recommend", on R51): R150 B's W20 labels R51's breaks, never changing a trade ---------

    @Test fun theUpdateSwitchesW20OnOnceAndItsUndoSwitchesItOff() {
        PassedArmsHost.testNoAutoOn = false
        PassedArmsHost.wipe(); bookFile.delete()
        org.junit.Assume.assumeFalse(com.optionslab.app.BuildConfig.GOLD)
        assertTrue(view().w20On)
        assertEquals(1, view().log.count { "R51 shadow (W20 + picker): turned on by the 6 Nov update" in it })
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertEquals("once only", 1, view().log.count { "R51 shadow (W20 + picker): turned on by the 6 Nov update" in it })
        assertTrue(PassedArmsHost.diagLine(), PassedArmsHost.diagLine().contains("R51 W20 (shadow) on (failed gates; a shadow log only)"))
        assertTrue(PassedArmsHost.diagLine(), PassedArmsHost.diagLine().contains("R51 picker on (failed gates, Boss's exception)"))
        val w = AutoChange.passedW20(true)
        assertTrue(Autopilot.apply(AutoChange.inverse(w, "undone by you"), false)!!.contains("no longer labelled"))
        assertFalse(view().w20On)
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse(view().w20On)
        assertTrue(Autopilot.apply(w, false)!!.contains("nothing is skipped"))
        assertTrue(view().w20On)
        PassedArmsHost.wipe(); bookFile.writeText("not a vault"); AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse(view().w20On)
    }

    /** R51 alone on an ordinary day (its 09:20 NIFTY break), W20 [on], the picker's history (which W20 reads) in. */
    private fun w20Day(on: Boolean) {
        wideDay(110.0, arm = DonchianArm.SOURCE)
        runBlocking { PassedArmsHost.setW20(on) }
        pickerHistory()
    }

    @Test fun w20LabelsR51sBreakOnceAndTheTradeGoesOnAsBefore() {
        w20Day(true)
        tick(LocalTime.of(9, 21))
        val v = view()
        val r51 = v.open.filter { it.arm == DonchianArm.SOURCE && it.shadow == null }
        assertEquals("the trade is taken as without W20", 1, r51.size)
        assertNotNull("its W20 label is kept on the trade", r51.single().w20)
        val score = r51.single().pick
        assertNotNull("and its R51 picker score", score)
        val said = v.log.filter { "R51 shadow (W20 + picker) 09:20 breaks: NIFTY " in it }
        assertEquals(v.log.toString(), 1, said.size)
        assertTrue(said.single(), said.single().contains("W20 " + if (r51.single().w20 == true) "would skip" else "would keep"))
        assertTrue(said.single(), said.single().contains("picker " + "%.3f".format(java.util.Locale.ENGLISH, score!!)))
        tick(LocalTime.of(9, 22))
        assertEquals("labelled once", 1, view().log.count { "R51 shadow (W20 + picker) 09:20" in it })
        assertEquals(1, view().open.count { it.arm == DonchianArm.SOURCE && it.shadow == null })
        assertNothingAtZerodha()
    }

    /** Boss's exception: R51's picker skips too - a would-be trade labelled as the picker's skip, its score kept, nothing at Zerodha. */
    @Test fun r51sPickerSkipsALowScoredBreakAsAWouldBeTrade() {
        w20Day(true)
        runBlocking { PassedArmsHost.setPicker(true) }
        PassedArmsHost.testPickThreshold = 1.1                  // every score under it: the break is skipped
        try {
            tick(LocalTime.of(9, 21))
            val p = view().open.single { it.arm == DonchianArm.SOURCE }
            assertEquals(PassedArmsHost.SHADOW_PICK, p.shadow)
            assertNull(p.orderId)
            assertNotNull("its score is kept on the would-be trade", p.pick)
            assertTrue(PassedArmsHost.shadowWords(p), PassedArmsHost.shadowWords(p).contains("skipped by R151's picker"))
            val said = view().status["${DonchianArm.SOURCE}|NIFTY"].orEmpty()
            assertTrue(said, said.contains("break skipped: R151's picker scored it") && said.contains("kept as a would-be trade"))
            // Decided once: a later look in the window neither buys it nor books a second would-be.
            tick(LocalTime.of(9, 22))
            assertEquals(1, view().open.count { it.arm == DonchianArm.SOURCE })
            assertNothingAtZerodha()
        } finally { PassedArmsHost.testPickThreshold = null }
    }

    @Test fun withW20OffR51sTradeIsUnlabelled() {
        w20Day(false)
        tick(LocalTime.of(9, 21))
        val v = view()
        assertEquals(1, v.open.count { it.arm == DonchianArm.SOURCE && it.shadow == null })
        assertNull(v.open.single { it.arm == DonchianArm.SOURCE }.w20)
        assertNull(v.open.single { it.arm == DonchianArm.SOURCE }.pick)
        assertTrue(v.log.none { "R51 shadow (W20 + picker) 09:20" in it })
    }

    @Test fun onlyR72AndR51TradesHaveAnEntryKey() {
        val p = PassedArmsHost.Pos(OovArm.SOURCE, "NIFTY", "NIFTY-X", "CE", 65, 100.0, day.atTime(9, 20, 30), null)
        assertNull(PassedArmsHost.pickKey(p))
        assertEquals("$day|${DonchianArm.SOURCE}|NIFTY|0|1", PassedArmsHost.pickKey(p.copy(arm = DonchianArm.SOURCE)))
        assertEquals("$day|${BreadthDonchianArm.SOURCE}|NIFTY|0|1", PassedArmsHost.pickKey(p.copy(arm = BreadthDonchianArm.SOURCE)))
        assertEquals("$day|${BreadthDonchianArm.SOURCE}|NIFTY|0|-1", PassedArmsHost.pickKey(p.copy(arm = BreadthDonchianArm.SOURCE, right = "PE", entryTime = day.atTime(9, 22, 59))))
    }

    @Test fun afterAVeryWideDayR72TakesNoBreakOnPaperAndSaysWhy() {
        wideDay(200.0)
        tick(LocalTime.of(9, 21))
        val v = view()
        assertTrue("nothing bought, no would-be either", v.open.none { it.arm == BreadthDonchianArm.SOURCE })
        val said = v.status["${BreadthDonchianArm.SOURCE}|NIFTY"].orEmpty()
        assertTrue(said, said.contains("break skipped") && said.contains("very wide day") && said.contains("R140 FB-R72-A10"))
        // Decided once: a later pass in the window never buys it.
        tick(LocalTime.of(9, 22))
        assertTrue(view().open.none { it.arm == BreadthDonchianArm.SOURCE })
        assertNothingAtZerodha()
    }

    @Test fun afterAnOrdinaryDayR72BuysAsBefore() {
        wideDay(110.0)
        tick(LocalTime.of(9, 21))
        assertEquals(1, view().open.count { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
    }

    @Test fun withTheSkipOffAWideDayIsTradedAsBefore() {
        wideDay(200.0, skipOn = false)
        tick(LocalTime.of(9, 21))
        assertEquals(1, view().open.count { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
    }

    @Test fun candlesThatLagASessionAreNeverReadAsYesterday() {
        // The newest candle is the session before the previous one (a late read): unknown, so never a skip on the wrong day.
        wideDay(200.0, lag = 1)
        tick(LocalTime.of(9, 21))
        assertEquals(1, view().open.count { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
    }

    @Test fun thePreviousSessionSkipsWeekendsAndHolidays() {
        val prev = PassedArmsHost.previousSession(day)!!
        assertTrue(prev.isBefore(day))
        assertTrue(Market.isTradingDay(prev))
        var d = prev.plusDays(1)
        while (d.isBefore(day)) { assertFalse("$d is not a session", Market.isTradingDay(d)); d = d.plusDays(1) }
    }

    @Test fun withNoDailyCandlesReadTheSkipNeverActs() {
        wideDay(200.0, candles = false)
        tick(LocalTime.of(9, 21))
        assertEquals("unknown never skips", 1, view().open.count { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
    }

    /** Live with AI trades on and [source] out of shadow with the PIN (CLAUDE.md's live gates): its trades may be copied live. */
    private fun liveFor(source: String) {
        com.optionslab.app.data.ArmLive.testDefaultOff = false
        com.optionslab.app.data.ArmLive.testSync = true
        runBlocking { com.optionslab.app.data.ArmLive.setShadow(source, false, pinConfirmed = true, log = false) }
        val sym = "NIFTY26OCT25050CE"
        kite.instruments += FakeKite.Ins(26_000_001, sym, "NIFTY", day.plusDays(7), 25_050.0, "CE", 65)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        File(context.filesDir, "kite_instruments.json").delete()
        runBlocking { Broker.instruments() }
        kite.requests.clear()
    }

    @Test fun whileR72MayBeCopiedLiveAWideDayIsOnlyLoggedAndItsBreakIsTakenAsBefore() {
        liveFor(BreadthDonchianArm.SOURCE)
        wideDay(200.0, paper = false)
        tick(LocalTime.of(9, 21))
        val v = view()
        assertEquals("taken as before (live in shadow)", 1, v.open.count { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
        assertEquals(1, v.log.count { "wide-day skip in shadow" in it && "logged only" in it })
        assertEquals("its live copy goes as before", "BUY", kite.placed.first().form["transaction_type"])
    }

    // ---- 29 Nov 2026 (R195, PR 19): the opposing-wick filter on R72 ([WickAbsorptionGate]): paper never skipped; live copy only when on ----

    /** R72's 09:15 NIFTY break bar reaches 25,300 at 09:18 before closing at 25,100: a 67% upper wick against the call it buys. */
    private fun absorbedBreak() {
        minutes(niftyKey, LocalTime.of(9, 21)) { t ->
            when { t == LocalTime.of(9, 18) -> 25_300.0; t.isBefore(LocalTime.of(9, 19)) -> 25_000.0; else -> 25_100.0 }
        }
    }

    @Test fun inShadowAnAbsorbedR72BreakIsTakenOnPaperAndItsLiveCopyGoesAsBefore() {
        liveFor(BreadthDonchianArm.SOURCE)
        wideDay(200.0, skipOn = false, paper = false)
        absorbedBreak()
        tick(LocalTime.of(9, 21))
        val v = view()
        assertEquals("taken on paper", 1, v.open.count { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
        assertEquals(1, v.log.count { WickAbsorptionGate.WOULD in it && "shadow: its live copy goes as before" in it })
        assertEquals(1, WickAbsorptionGate.view.value.wouldSkipToday)
        assertEquals("its live copy goes as before", "BUY", kite.placed.first().form["transaction_type"])
    }

    @Test fun withTheSwitchOnAnAbsorbedR72BreakIsStillTakenOnPaperButItsLiveCopyIsNotSent() {
        WickAbsorptionGate.set(true)
        liveFor(BreadthDonchianArm.SOURCE)
        wideDay(200.0, skipOn = false, paper = false)
        absorbedBreak()
        tick(LocalTime.of(9, 21))
        assertEquals("paper is never skipped", 1, view().open.count { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
        assertTrue("no live buy", kite.placed.none { it.form["transaction_type"] == "BUY" })
        assertEquals(1, WickAbsorptionGate.view.value.skippedToday)
    }

    @Test fun withTheSwitchOnACleanR72BreakGoesLiveAsBefore() {
        WickAbsorptionGate.set(true)
        liveFor(BreadthDonchianArm.SOURCE)
        wideDay(200.0, skipOn = false, paper = false)
        tick(LocalTime.of(9, 21))
        assertEquals(1, view().open.count { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
        assertEquals("its live copy goes", "BUY", kite.placed.first().form["transaction_type"])
        assertEquals(0, WickAbsorptionGate.view.value.wouldSkipToday)
    }

    @Test fun withTheNoProgressExitR52SellsAt0925WhenTheOptionIsNotUpFivePercent() {
        only(OovArm.SOURCE)
        paperOnly(OovArm.SOURCE)
        runBlocking { PassedArmsHost.setNoProgress(true) }
        market(LocalTime.of(9, 20), firstOpen = 25_100.0)
        tick(LocalTime.of(9, 20))
        val p = view().open.single { it.arm == OovArm.SOURCE && it.shadow == null }
        assertTrue("it entered with the 09:25 exit", p.np5)
        // 09:24 not closed yet: held.
        market(LocalTime.of(9, 25), firstOpen = 25_100.0, call = { 100.0 })
        at(LocalTime.of(9, 24, 30), 0); runBlocking { PassedArmsHost.manageOnly() }
        assertTrue(view().open.any { it.arm == OovArm.SOURCE })
        market(LocalTime.of(9, 26), firstOpen = 25_100.0, call = { 100.0 })
        at(LocalTime.of(9, 26)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("no_progress", view().closed.single { it.arm == OovArm.SOURCE && it.shadow == null }.why)
        // Kept across a restart: the flag is in the book.
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(view().closedOf(OovArm.SOURCE).single { it.shadow == null }.np5)
        assertNothingAtZerodha()
    }

    @Test fun theNoProgressExitIsSaidInThePopupOnlyForTheTradesThatEnteredWithIt() {
        val t0 = day.atTime(9, 20)
        val oov = PassedArmsHost.Pos(OovArm.SOURCE, "NIFTY", "X", "CE", 65, 100.0, t0, null, lock = true, l25 = true, np5 = true)
        assertEquals("+5% locked once +25%; out after 5 minutes unless up 5%", PassedArmsHost.exitsOf(oov, null).note)
        assertEquals("+5% locked once +25%", PassedArmsHost.exitsOf(oov.copy(np5 = false), null).note)
        assertEquals("out after 5 minutes unless up 5%", PassedArmsHost.exitsOf(oov.copy(lock = false, l25 = false), null).note?.substringAfter("; "))
        // Never on another arm, whatever its flag says.
        assertFalse(PassedArmsHost.exitsOf(oov.copy(arm = DonchianArm.SOURCE), null).note.orEmpty().contains("unless up"))
    }

    @Test fun aR52TradeThatWasUpFivePercentOrEnteredWithTheExitOffKeepsItsPlainExits() {
        only(OovArm.SOURCE)
        paperOnly(OovArm.SOURCE)
        runBlocking { PassedArmsHost.setNoProgress(true) }
        market(LocalTime.of(9, 20), firstOpen = 25_100.0)
        tick(LocalTime.of(9, 20))
        market(LocalTime.of(9, 27), firstOpen = 25_100.0, call = { t -> if (t == LocalTime.of(9, 22)) 106.0 else 101.0 })
        at(LocalTime.of(9, 27)); runBlocking { PassedArmsHost.manageOnly() }
        assertTrue("it reached +5%: held", view().open.any { it.arm == OovArm.SOURCE && it.shadow == null })
        // Switched off: an open trade keeps the exits it entered with; a new one enters without it.
        assertTrue(runBlocking { PassedArmsHost.setNoProgress(false) }.contains("plain exits"))
        assertTrue(view().open.single { it.arm == OovArm.SOURCE && it.shadow == null }.np5)
    }

    /**
     * [source]'s own "Trade live" off (free, no PIN): its entries cannot be copied live, so the 1 Nov paper rules act. (The tests' app
     * is in Live with AI trades on, and an unset switch reads as on, so without this every entry "may be copied live".)
     */
    private fun paperOnly(source: String) {
        runBlocking { com.optionslab.app.data.ArmLive.setLive(source, false, pinConfirmed = false, log = false) }
        assertFalse(ExposureCapHost.liveMirrorPossible(source))
    }

    /** 1 Nov: with the arm's live copy possible (the tests' default: Live, AI trades on, its switch unset), R52 keeps its plain exits. */
    @Test fun withALiveCopyPossibleR52KeepsItsPlainExits() {
        only(OovArm.SOURCE)
        runBlocking { PassedArmsHost.setNoProgress(true) }
        market(LocalTime.of(9, 20), firstOpen = 25_100.0)
        tick(LocalTime.of(9, 20))
        assertFalse(view().open.single { it.arm == OovArm.SOURCE && it.shadow == null }.np5)
    }

    /** 1 Nov (review): in Live with AI trades on, a live book not read yet counts as "may be copied live": the rules never act on a guess. */
    @Test fun anUnreadLiveBookInLiveCountsAsMayBeCopiedLive() {
        only(OovArm.SOURCE)
        runBlocking { PassedArmsHost.setNoProgress(true) }
        org.junit.Assume.assumeFalse("needs the live book unread", com.optionslab.app.data.ArmLive.view.value.loaded)
        market(LocalTime.of(9, 20), firstOpen = 25_100.0)
        tick(LocalTime.of(9, 20))
        assertFalse(view().open.single { it.arm == OovArm.SOURCE && it.shadow == null }.np5)
    }

    @Test fun aTradeThatEnteredWithTheExitOffIsNeverSaidToBeKeptForLive() {
        only(OovArm.SOURCE)
        market(LocalTime.of(9, 20), firstOpen = 25_100.0)
        tick(LocalTime.of(9, 20))
        assertFalse(view().open.single { it.arm == OovArm.SOURCE && it.shadow == null }.np5)
        // Switched on after its entry: the trade keeps the exits it entered with, and no shadow line claims it was kept for live.
        runBlocking { PassedArmsHost.setNoProgress(true) }
        market(LocalTime.of(9, 26), firstOpen = 25_100.0, call = { 100.0 })
        at(LocalTime.of(9, 26)); runBlocking { PassedArmsHost.manageOnly() }
        assertTrue(view().open.any { it.arm == OovArm.SOURCE && it.shadow == null })
        assertTrue(view().log.none { "would have been sold at" in it })
    }

    @Test fun whileR52MayBeCopiedLiveItsTradeKeepsThePlainExitsAndThe0925ExitIsOnlyLogged() {
        liveFor(OovArm.SOURCE)
        only(OovArm.SOURCE)
        runBlocking { PassedArmsHost.setNoProgress(true) }
        market(LocalTime.of(9, 20), firstOpen = 25_100.0)
        tick(LocalTime.of(9, 20))
        val p = view().open.single { it.arm == OovArm.SOURCE && it.shadow == null }
        assertFalse("may be copied live: plain exits", p.np5)
        assertTrue(view().log.any { "keeps its plain exits" in it && "live in shadow" in it })
        market(LocalTime.of(9, 26), firstOpen = 25_100.0, call = { 100.0 })
        kite.quote("NFO:NIFTY26OCT25050CE", 100.0, 99.95, 100.05)
        at(LocalTime.of(9, 26)); runBlocking { PassedArmsHost.manageOnly() }
        assertTrue("not sold: it keeps its plain exits", view().open.any { it.arm == OovArm.SOURCE && it.shadow == null })
        assertEquals(1, view().log.count { "would have been sold at 09:25 by the 09:25 no-progress exit" in it })
        // Said once.
        at(LocalTime.of(9, 27)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals(1, view().log.count { "would have been sold at" in it })
    }

    // ---- 20 Nov 2026 (audit B5, item 4): a picker history that does not reach the last trading day, and scores from part of the inputs --

    /** The picker's six histories as [pickerHistory], but ending one trading day early (the last trading day missing). */
    private fun stalePickerHistory() {
        val prev = PassedArmsHost.previousSession(day)!!
        val before = PassedArmsHost.previousSession(prev)!!
        val base = bases + ("INDIAVIX" to 14.0)
        val sessions = generateSequence(before) { it.minusDays(1) }.filter { Market.isTradingDay(it) }.take(25).toList()
        PassedArmsHost.testHistory = { u -> base[u]?.let { b -> sessions.flatMap { d ->
            (0 until 375).map { m -> val x = b * (1 + 0.0004 * (m % 9)); Bar(d.atTime(9, 15).plusMinutes(m.toLong()), x, x + 1, x - 1, x) } } }.orEmpty() }
        PassedArmsHost.testDaily = { u -> base[u]?.let { b -> (300 downTo 1).map { k ->
            Bar(before.minusDays(k.toLong() - 1).atStartOfDay(), b, b * 1.01, b * 0.99, b * (1 + 0.001 * (k % 7))) } }.orEmpty() }
        runBlocking { PassedArmsHost.prefetchPickerNow(day) }
    }

    @Test fun aStalePickerHistoryIsMarkedReadAgainAndNeverPutOverAWholeOne() {
        pickerDay(true, history = false)
        // (Replaced by a whole one only with the stale-history check on; off, the first kept stays: [offAStalePickerHistoryInUseStays].)
        runBlocking { PassedArmsHost.setStaleSkip(true, pinConfirmed = true) }
        stalePickerHistory()
        val prev = PassedArmsHost.previousSession(day)!!
        val why = PassedArmsHost.pickerStale("NIFTY", day)
        assertNotNull("marked", why)
        assertTrue(why!!, why.contains("not $prev"))
        // It still scores as before (a break is never taken differently for it): the trade gets its score.
        tick(LocalTime.of(9, 21))
        assertNotNull(view().open.single { it.arm == BreadthDonchianArm.SOURCE }.pick)
        // Its score is never kept as whole.
        assertEquals(false, PassedArmsHost.pickScoreKept("$day|${BreadthDonchianArm.SOURCE}|NIFTY|0|1")?.second)
        // A whole read replaces it; a stale read after it never puts it back.
        pickerHistory()
        assertNull(PassedArmsHost.pickerStale("NIFTY", day))
        stalePickerHistory()
        assertNull("a whole one is never replaced by a stale one", PassedArmsHost.pickerStale("NIFTY", day))
    }

    @Test fun offAStalePickerHistoryInUseStays() {
        pickerDay(true, history = false)
        stalePickerHistory()
        assertNotNull(PassedArmsHost.pickerStale("NIFTY", day))
        pickerHistory()
        assertNotNull("the check off: the one in use stays", PassedArmsHost.pickerStale("NIFTY", day))
    }

    /**
     * 20 Nov 2026 (deep review): the first score that decides a break fixes the decision - a later, different score (whole inputs by
     * then, the would-be booking tried again) never flips a skip into a buy, nor a take into a skip. Unscored: taken and not fixed.
     */
    @Test fun aPickerDecisionNeverFlipsOnALaterScore() {
        val bar = PassedArms.Bar5(day, 1, 25_000.0, 25_010.0, 24_990.0, 25_005.0)
        val skip = DonchianArm.Signal("NIFTY", 1, bar, 25_000)
        val take = DonchianArm.Signal("NIFTY", -1, bar, 25_000)
        val loose = DonchianArm.Signal("BANKNIFTY", 1, bar, 56_000)
        val words = { sc: Double -> if (sc < 0.5) "skip %.2f".format(java.util.Locale.ENGLISH, sc) else null }
        val src = BreadthDonchianArm.SOURCE
        assertEquals("skip 0.10", PassedArmsHost.pickDecide(null, day, src, skip, { 0.1 }, words))
        assertEquals("a whole score later: still skipped", "skip 0.10", PassedArmsHost.pickDecide(null, day, src, skip, { 0.9 }, words))
        assertNull(PassedArmsHost.pickDecide(null, day, src, take, { 0.9 }, words))
        assertNull("a take never turns into a skip", PassedArmsHost.pickDecide(null, day, src, take, { 0.1 }, words))
        assertNull("not scored: taken", PassedArmsHost.pickDecide(null, day, src, loose, { null }, words))
        assertEquals("not fixed until scored", "skip 0.20", PassedArmsHost.pickDecide(null, day, src, loose, { 0.2 }, words))
        // R51's own: apart from R72's.
        assertNull(PassedArmsHost.pickDecide(null, day, DonchianArm.SOURCE, skip, { 0.9 }, words))
        // Kept in the book's decisions: a restart (memory gone) never decides it again.
        val decided = HashSet<String>()
        val other = DonchianArm.Signal("FINNIFTY", 1, bar, 26_500)
        assertEquals("skip 0.30", PassedArmsHost.pickDecide(decided, day, src, other, { 0.3 }, words))
        PassedArmsHost.wipe()
        assertEquals("skip 0.30", PassedArmsHost.pickDecide(decided, day, src, other, { 0.9 }, words))
        // With another threshold since, a fixed skip stays a skip.
        assertNotNull(PassedArmsHost.pickDecide(decided, day, src, other, { 0.9 }, { null }))
    }

    @Test fun aSkipOnAPartialScoreIsNeverBoughtOnALaterLook() {
        // Everything skipped by the picker; the 09:20 break is decided on this pass's partial inputs (SENSEX and VIX not read).
        PassedArmsHost.testPickThreshold = 1.0
        try {
            pickerDay(true)
            tick(LocalTime.of(9, 21))
            val key = "$day|${BreadthDonchianArm.SOURCE}|NIFTY|0|1"
            assertEquals(false, PassedArmsHost.pickScoreKept(key)?.second)
            assertTrue(view().open.filter { it.arm == BreadthDonchianArm.SOURCE }.all { it.shadow == PassedArmsHost.SHADOW_PICK })
            // The threshold back to the model's and all inputs whole: the next look inside the window never buys it.
            PassedArmsHost.testPickThreshold = null
            minutes(indexKeys.getValue("SENSEX"), LocalTime.of(9, 22)) { bases.getValue("SENSEX") }
            minutes(com.optionslab.engine.Upstox.INDEX_KEYS.getValue("INDIAVIX"), LocalTime.of(9, 22)) { 14.0 }
            tick(LocalTime.of(9, 22))
            assertTrue(view().open.none { it.arm == BreadthDonchianArm.SOURCE && it.shadow == null })
            assertNothingAtZerodha()
        } finally { PassedArmsHost.testPickThreshold = null }
    }

    @Test fun aScoreIsKeptAsWholeOnlyWhenAllItsInputsAreIn() {
        // SENSEX's and India VIX's minutes are not in this pass (the tests' market lists four indices): the score decides, as before,
        // but is not whole.
        pickerDay(true)
        tick(LocalTime.of(9, 21))
        val key = "$day|${BreadthDonchianArm.SOURCE}|NIFTY|0|1"
        val part = PassedArmsHost.pickScoreKept(key)
        assertNotNull(part)
        assertFalse("made from part of the inputs", part!!.second)
        assertEquals("the trade carries the score its decision used", part.first, view().open.single { it.arm == BreadthDonchianArm.SOURCE }.pick!!, 1e-12)
        assertEquals("logged once", 1, view().log.count { "R72 picker 09:20" in it })
    }

    @Test fun withAllFiveIndicesInTheScoreIsKeptAsWhole() {
        val key = "${day}|${BreadthDonchianArm.SOURCE}|NIFTY|0|1"
        pickerDay(true)
        minutes(indexKeys.getValue("SENSEX"), LocalTime.of(9, 21)) { bases.getValue("SENSEX") }
        minutes(com.optionslab.engine.Upstox.INDEX_KEYS.getValue("INDIAVIX"), LocalTime.of(9, 21)) { 14.0 }
        tick(LocalTime.of(9, 21))
        assertEquals(true, PassedArmsHost.pickScoreKept(key)?.second)
    }
}
