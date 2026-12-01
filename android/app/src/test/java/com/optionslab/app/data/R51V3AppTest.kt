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
import com.optionslab.engine.orb.DonchianArm
import com.optionslab.engine.orb.R51V3
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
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
 * 1 Dec 2026 (Boss's exception, failed gates): "R51 V3: step lock 45 + breadth gate" in the app - its switch (off by default, on only with
 * the PIN, off one tap, kept across a restart, a backup carrying only its "off", an erase leaving it off, the timeline's Undo); R51's breaks
 * gated by breadth15 (4 of the five indices breaking the same way in the last 3 bars; a refused break kept as a would-be trade that holds its
 * side and counts in the caps; unknown: taken); R51's paper trade with V3's exit (1 lot; -30% stop; no target; out after 45 minutes; no
 * L25 / V4 / V5); an open trade keeping the exit it entered with; and the live copy - one lot whatever Boss's lots setting, its -30% SL at
 * Zerodha modified up to the step lock worked out on its own fill, never V4 / V5, rebuilt with its flag, never detached.
 *
 * NIFTY's lot is 65: on a fill at about 100 the first lock (+₹1,000 a lot gross) is earned at about 115.4 and keeps about 107.7.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class R51V3AppTest : RobolectricTest() {
    @get:org.junit.Rule val watchdog = com.optionslab.app.testing.AutomationWatchdog()
    private lateinit var upstox: FakeUpstox
    private lateinit var kite: FakeKite
    private lateinit var day: LocalDate
    private val niftyKey = Upstox.INDEX_KEYS.getValue("NIFTY")
    private val ce = "NSE_FO|VT25050CE"
    private val pe = "NSE_FO|VT25150PE"
    private val sym = "NIFTY26OCT25050CE"

    private val indexKeys = mapOf("NIFTY" to niftyKey, "BANKNIFTY" to "NSE_INDEX|Nifty Bank", "FINNIFTY" to "NSE_INDEX|Nifty Fin Service",
        "MIDCPNIFTY" to "NSE_INDEX|NIFTY MID SELECT", "SENSEX" to "BSE_INDEX|SENSEX")
    private val bases = mapOf("NIFTY" to 25_000.0, "BANKNIFTY" to 56_000.0, "FINNIFTY" to 26_500.0, "MIDCPNIFTY" to 13_000.0, "SENSEX" to 82_000.0)

    private fun at(t: LocalTime, seconds: Long = 20) {
        Market.testClock = Clock.fixed(day.atTime(t).plusSeconds(seconds).atZone(IST).toInstant(), IST)
    }

    private fun tick(t: LocalTime, seconds: Long = 20) { at(t, seconds); runBlocking { PassedArmsHost.tick() } }
    private fun manage(t: LocalTime) { at(t); runBlocking { PassedArmsHost.manageOnly() } }

    private fun minutes(key: String, until: LocalTime, px: (LocalTime) -> Double) {
        val out = ArrayList<FakeUpstox.Candle>()
        var t = LocalTime.of(9, 15)
        while (t.isBefore(until)) { val c = px(t); out += FakeUpstox.Candle(t, c, c + 1, c - 1, c); t = t.plusMinutes(1) }
        upstox.minutes[key] = out
    }

    /**
     * The five indices flat at their bases yesterday (high +1, low -1) and today until 09:18. NIFTY at 25,100 from 09:19 (R51's 09:20 call
     * break) and 25,200 from 09:24 (a 09:25 break); each index in [up1] +0.4% from 09:19 (a break on the 09:15 bar), each in [up2] +0.8% from
     * 09:24 (a break on the 09:20 bar); [off]: no bar today at all (its feed down). The 25,050 CE at [call] by minute; only NIFTY's options are
     * listed, so only NIFTY can be bought.
     */
    private fun market(until: LocalTime, up1: Set<String>, up2: Set<String> = emptySet(), off: Set<String> = emptySet(),
                       call: (LocalTime) -> Double = { 100.0 }) {
        for ((u, key) in indexKeys) {
            if (u in off) { upstox.minutes.remove(key); continue }
            val b = bases.getValue(u)
            minutes(key, until) { t ->
                when {
                    u == "NIFTY" -> if (t.isBefore(LocalTime.of(9, 19))) b else if (t.isBefore(LocalTime.of(9, 24))) 25_100.0 else 25_200.0
                    u in up2 && !t.isBefore(LocalTime.of(9, 24)) -> b * 1.008
                    u in up1 && !t.isBefore(LocalTime.of(9, 19)) -> b * 1.004
                    else -> b
                }
            }
        }
        minutes(ce, until, call)
        minutes(pe, until) { 90.0 }
    }

    private val four = setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY")
    private val three = setOf("BANKNIFTY", "FINNIFTY")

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
        val exp = day.plusDays(7)
        AutomationSupport.contracts(context, listOf(
            Upstox.Contract("NIFTY", exp, 25_050.0, Right.CE, 65, ce, "NIFTY-VT-25050CE"),
            Upstox.Contract("NIFTY", exp, 25_150.0, Right.PE, 65, pe, "NIFTY-VT-25150PE"),
            Upstox.Contract("NIFTY", exp.plusDays(7), 25_000.0, Right.CE, 65, "NSE_FO|VTNEXT", "NIFTY-VT-NEXT")))
        PassedArmsHost.testHistory = { u -> bases[u]?.let { b -> (0 until 375).map { Bar(day.minusDays(1).atTime(9, 15).plusMinutes(it.toLong()), b, b + 1, b - 1, b) } }.orEmpty() }
        PassedArmsHost.testDaily = { emptyList() }
        runBlocking { PassedArmsHost.prefetchNow(day) }
        OrphanWatch.wipe()
        // V4 / V5 on (as Boss has them), to show R51 V3's trades never take them.
        StepTrailExits.resetForTest(on = true, lock = true)
        R51V3Exit.resetForTest(on = false)
        kite.requests.clear()
        for (s in PassedArmsHost.SOURCES) runBlocking { PassedArmsHost.setArmed(s, s == DonchianArm.SOURCE, log = false) }
    }

    @After fun down() {
        com.optionslab.ira.ArmExits.clear()
        StepTrailExits.resetForTest(on = false)
        R51V3Exit.resetForTest(on = false)
        PassedArmsHost.testBeforeBuy = null
        Market.testClock = null
        PassedArmsHost.testNoAutoOn = true
        if (Autopilot.enabled()) Autopilot.resetForTest()
        runBlocking { RuleHighs.settleForTest() }; RuleHighs.clear()
        kite.close(); upstox.close()
        assertEquals("no test may reach the internet", emptyList<String>(), NetworkGuard.blocked.toList())
    }

    private fun r51Open() = PassedArmsHost.view.value.open.filter { it.arm == DonchianArm.SOURCE }
    private fun realOpen() = r51Open().filter { it.shadow == null }
    private fun realClosed() = PassedArmsHost.view.value.closed.filter { it.arm == DonchianArm.SOURCE && it.shadow == null }

    // ---- the switch ------------------------------------------------------------------------------------------------------------

    @Test fun offByDefaultOnOnlyWithThePinOffOneTapAndKeptAcrossARestart() {
        R51V3Exit.resetForTest(on = false, loaded = false)
        R51V3Exit.load()
        assertFalse("off on a fresh phone", R51V3Exit.isOn())
        assertEquals(R51V3Exit.PIN_ON, R51V3Exit.set(true, log = false))
        assertFalse("never on without the PIN", R51V3Exit.isOn())
        assertTrue(R51V3Exit.set(true, pinConfirmed = true, log = false).startsWith("On:"))
        assertTrue(R51V3Exit.isOn())
        assertTrue(R51V3Exit.set(true, pinConfirmed = true, log = false).endsWith("Nothing changed."))
        SecurePrefs.flush()
        R51V3Exit.resetForTest(on = false, loaded = false)
        R51V3Exit.load()
        assertTrue("on read back", R51V3Exit.isOn())
        assertNull("no carried off while it is on", SecurePrefs.getString(R51V3Exit.K_OFF_CARRIED))
        assertTrue("off is one tap", R51V3Exit.set(false, log = false).startsWith("Off:"))
        assertFalse(R51V3Exit.isOn())
        SecurePrefs.flush()
        R51V3Exit.resetForTest(on = true, loaded = false)
        R51V3Exit.load()
        assertFalse("off read back", R51V3Exit.isOn())
        assertTrue(R51V3Exit.line().contains("failed gates, Boss's exception"))
        assertFalse("its own key is not R52's", R51V3Exit.K_ON == R52StepLockExit.K_ON || R51V3Exit.K_OFF_CARRIED == R52StepLockExit.K_OFF_CARRIED)
    }

    @Test fun aBackupCarriesOnlyItsOffAndAnEraseLeavesItOff() {
        assertFalse(com.optionslab.ira.Upkeep.carried(R51V3Exit.K_ON))
        assertTrue(com.optionslab.ira.Upkeep.carried(R51V3Exit.K_OFF_CARRIED))
        R51V3Exit.set(true, pinConfirmed = true, log = false)
        R51V3Exit.set(false, log = false)
        SecurePrefs.flush()
        assertTrue("an off writes the carried off", SecurePrefs.getBoolean(R51V3Exit.K_OFF_CARRIED, false))
        SecurePrefs.putAll(mapOf(R51V3Exit.K_ON to true, R51V3Exit.K_OFF_CARRIED to true))
        R51V3Exit.resetForTest(on = true, loaded = false)
        R51V3Exit.load()
        assertFalse("a carried off wins", R51V3Exit.isOn())
        R51V3Exit.resetForTest(on = true)
        assertTrue(R51V3Exit.holdsForErase())
        R51V3Exit.wipe()
        assertFalse(R51V3Exit.isOn()); assertFalse(R51V3Exit.holdsForErase())
        R51V3Exit.load()
        assertFalse("a late start read never switches it back on", R51V3Exit.isOn())
    }

    @Test fun theTimelinesUndoTurnsItOffFreelyAndOnOnlyWithThePin() {
        R51V3Exit.resetForTest(on = true)
        assertTrue(Autopilot.apply(com.optionslab.ira.AutoChange.r51V3(false), pinConfirmed = false, ownUndo = true) != null)
        assertFalse(R51V3Exit.isOn())
        assertNull("no PIN: nothing changed", Autopilot.apply(com.optionslab.ira.AutoChange.r51V3(true), pinConfirmed = false, ownUndo = true))
        assertFalse(R51V3Exit.isOn())
        assertTrue(Autopilot.apply(com.optionslab.ira.AutoChange.r51V3(true), pinConfirmed = true, ownUndo = true) != null)
        assertTrue(R51V3Exit.isOn())
    }

    // ---- the gate ------------------------------------------------------------------------------------------------------------------

    @Test fun withItOnFourOfFiveBreakingIsTakenWithItsExit() {
        R51V3Exit.resetForTest(on = true)
        market(LocalTime.of(9, 20), up1 = four)
        tick(LocalTime.of(9, 20))
        val p = realOpen().single()
        assertTrue("entered with R51 V3", p.s51)
        assertEquals("1 lot", 65, p.qty)
        assertFalse("no V4 / V5 (its switch is on)", p.fx || p.sl)
        assertFalse("no L25 / R64 ladder", p.lock || p.l25)
        val x = PassedArmsHost.exitsOf(p, null)
        assertEquals("−30% of the fill", p.entry * 0.70, x.stop!!, 1e-9)
        assertNull("no target", x.target)
        assertTrue(x.toString(), x.note!!.contains(R51V3.LABEL) && x.note!!.contains("45 minutes"))
        assertTrue(PassedArmsHost.tradeLine(p, emptyMap()).contains("failed gates, Boss's exception"))
        assertTrue("nothing at Zerodha (Trade live unset)", kite.placed.isEmpty())
    }

    @Test fun withItOnThreeOfFiveIsRefusedKeptAsAWouldBeThatHoldsItsSideAndCountsInTheCaps() {
        R51V3Exit.resetForTest(on = true)
        // 09:20: NIFTY, BANKNIFTY and FINNIFTY break - three: refused, kept as a would-be call.
        market(LocalTime.of(9, 20), up1 = three)
        tick(LocalTime.of(9, 20))
        assertTrue("nothing bought", realOpen().isEmpty())
        val wb = r51Open().single { it.shadow == PassedArmsHost.SHADOW_BREADTH }
        assertEquals(1, wb.side)
        // Review: R51's OWN exits, as R202's walk that R209 priced held a refused break - never V3's 45 minutes.
        assertFalse("not V3's exit: no live copy", wb.s51)
        assertEquals(wb.entry * 0.85, PassedArmsHost.exitsOf(wb, null).stop!!, 1e-9)
        assertTrue(PassedArmsHost.shadowWords(wb).contains("R51 V3's breadth gate") && PassedArmsHost.shadowWords(wb).contains("failed gates, Boss's exception"))
        assertTrue(Paper.state.orders.isEmpty())
        assertTrue("never at Zerodha", kite.placed.isEmpty())
        // 09:25: NIFTY breaks again and MIDCPNIFTY joins (four in the last 3 bars): the gate passes, but the would-be call still holds the
        // call side (one position a side), as the refused trade would have - no place freed.
        market(LocalTime.of(9, 25), up1 = three, up2 = setOf("MIDCPNIFTY"))
        tick(LocalTime.of(9, 25))
        assertTrue("still nothing bought: the side is held", realOpen().isEmpty())
        assertEquals(1, r51Open().count { it.shadow == PassedArmsHost.SHADOW_BREADTH })
        assertTrue(PassedArmsHost.view.value.status.values.any { "one position a side" in it } ||
            PassedArmsHost.view.value.log.any { "one position a side" in it })
        // It holds the side for R51's own 30 minutes at most, not 45: out by its time stop at 09:50 (flat at 100).
        market(LocalTime.of(9, 51), up1 = three, up2 = setOf("MIDCPNIFTY"))
        manage(LocalTime.of(9, 51))
        val shut = PassedArmsHost.view.value.closed.single { it.arm == DonchianArm.SOURCE && it.shadow == PassedArmsHost.SHADOW_BREADTH }
        assertEquals("time", shut.why)
        assertTrue(r51Open().isEmpty())
    }

    /** Review: a would-be with a real live copy (here another arm holds the option on paper) is that copy's paper trade: it keeps V3's exit. */
    @Test fun aCopiedWouldBeKeepsV3sExitAndItsLiveCopyIsV3() {
        R51V3Exit.resetForTest(on = true)
        goLive()
        // (CI fix: the live flags read once, as the app's positions step does, so the break can be copied live.)
        runBlocking { ArmLive.refresh() }
        ArmLive.liveFlags()
        assertTrue(ExposureCapHost.liveMirrorPossible(DonchianArm.SOURCE))
        assertTrue(runBlocking { PassedArmsHost.setRefusalLive(true, pinConfirmed = true) }.startsWith("On"))
        market(LocalTime.of(9, 20), up1 = four)
        at(LocalTime.of(9, 20), 1)
        val c = Paper.ticketContract("NIFTY", day.plusDays(7), 25_050.0, Right.CE)!!
        val r = runBlocking { Paper.place(c, "BUY", 1, "MARKET", "MIS", null, null, com.optionslab.engine.sandbox.Quote(100.0), auto = com.optionslab.engine.orb.OovArm.LABEL) }
        assertTrue(r.ok)
        runBlocking { PassedArmsHost.addOpenForTest(PassedArmsHost.Pos(com.optionslab.engine.orb.OovArm.SOURCE, "NIFTY", c.symbol, "CE", 65, 100.0,
            day.atTime(9, 20), r.orderId, null, 100.0, null, null)) }
        kite.requests.clear()
        tick(LocalTime.of(9, 20))
        val wb = r51Open().single()
        assertEquals(PassedArmsHost.SHADOW_HELD, wb.shadow)
        assertTrue(wb.copied)
        assertTrue("a copied would-be keeps V3", wb.s51)
        assertTrue(ArmLive.view.value.open.single().r51V3)
        assertEquals("one lot", "65", kite.placed.first().form["quantity"])
    }

    /** Review: the switch is read once per pass - flipped between the gate and the buy, the trade follows what the gate used. */
    @Test fun aFlipMidPassNeverBuysAnUngatedBreakWithV3sExit() {
        // Off at the pass's start: three of five is not gated and is bought; flipped on before the buy, it still takes R51's own exits.
        PassedArmsHost.testBeforeBuy = { R51V3Exit.resetForTest(on = true) }
        market(LocalTime.of(9, 20), up1 = three)
        tick(LocalTime.of(9, 20))
        val p = realOpen().single()
        assertFalse("ungated: never V3's exit", p.s51)
        assertTrue(R51V3Exit.isOn())
    }

    @Test fun aFlipOffMidPassKeepsTheGatedBreaksV3Exit() {
        R51V3Exit.resetForTest(on = true)
        PassedArmsHost.testBeforeBuy = { R51V3Exit.resetForTest(on = false) }
        market(LocalTime.of(9, 20), up1 = four)
        tick(LocalTime.of(9, 20))
        assertTrue("gated and taken with V3's exit, as the pass read it", realOpen().single().s51)
    }

    /**
     * Review: a break still waiting for another index's late bar when its fill window ends holds its side (unknown would have taken it), and
     * the wait is counted from when the break was first judged, so a break first seen late in its window still waits.
     */
    @Test fun aBreakStillWaitingWhenItsWindowEndsHoldsItsSide() {
        R51V3Exit.resetForTest(on = true)
        // First judged at 09:22:30 (late in its 09:20 - 09:22 window), SENSEX's bar not in: it waits (its 60 s from 09:22:30).
        market(LocalTime.of(9, 22), up1 = three, off = setOf("SENSEX"))
        tick(LocalTime.of(9, 22), seconds = 30)
        assertTrue("waiting", r51Open().isEmpty())
        // The next look is 09:25: its window passed while waiting - held; the 09:25 break (four in the last 3 bars) finds the call side held.
        market(LocalTime.of(9, 25), up1 = three, up2 = setOf("MIDCPNIFTY"))
        tick(LocalTime.of(9, 25))
        assertTrue("no place freed by the wait", realOpen().isEmpty())
        assertTrue(PassedArmsHost.view.value.status.values.any { "one position a side" in it } ||
            PassedArmsHost.view.value.log.any { "one position a side" in it })
    }

    @Test fun unknownBreadthIsTakenAsBeforeAndSaid() {
        R51V3Exit.resetForTest(on = true)
        // SENSEX's feed is down: three known, one unknown - it could be four. Its first minute: the break waits a look for SENSEX's bar
        // (nothing decided, nothing bought); still not in a minute on: taken, and said.
        market(LocalTime.of(9, 20), up1 = three, off = setOf("SENSEX"))
        tick(LocalTime.of(9, 20))
        assertTrue("waiting a look for the late bar", realOpen().isEmpty() && r51Open().none { it.shadow == PassedArmsHost.SHADOW_BREADTH })
        market(LocalTime.of(9, 21), up1 = three, off = setOf("SENSEX"))
        tick(LocalTime.of(9, 21))
        assertTrue(realOpen().single().s51)
        assertTrue(PassedArmsHost.view.value.log.any { "could not tell" in it && "SENSEX" in it })
    }

    /** Review: a bar only a few seconds late never lets through a break its count refuses - the gate waits a look for it. */
    @Test fun aLateBarThatLandsFlatStillRefusesTheBreak() {
        R51V3Exit.resetForTest(on = true)
        market(LocalTime.of(9, 20), up1 = three, off = setOf("SENSEX"))
        tick(LocalTime.of(9, 20))
        assertTrue(realOpen().isEmpty())
        // SENSEX's minutes land, flat: three of five - refused, kept as a would-be trade.
        market(LocalTime.of(9, 21), up1 = three)
        tick(LocalTime.of(9, 21))
        assertTrue("never bought", realOpen().isEmpty())
        assertEquals(1, r51Open().count { it.shadow == PassedArmsHost.SHADOW_BREADTH })
        assertTrue(kite.placed.isEmpty())
    }

    @Test fun withItOffThreeOfFiveIsTakenWithR51sOwnExits() {
        market(LocalTime.of(9, 20), up1 = three)
        tick(LocalTime.of(9, 20))
        val p = realOpen().single()
        assertFalse(p.s51)
        assertTrue("V4 / V5 as before", p.fx && p.sl)
        assertEquals(p.entry * 0.85, PassedArmsHost.exitsOf(p, null).stop!!, 1e-9)
        assertTrue(r51Open().none { it.shadow == PassedArmsHost.SHADOW_BREADTH })
    }

    // ---- the exit ------------------------------------------------------------------------------------------------------------------

    @Test fun aFlatTradeIsSoldAfterFortyFiveMinutesNotThirty() {
        R51V3Exit.resetForTest(on = true)
        market(LocalTime.of(9, 20), up1 = four)
        tick(LocalTime.of(9, 20))
        assertTrue(realOpen().single().s51)
        market(LocalTime.of(9, 51), up1 = four) { 101.0 }
        manage(LocalTime.of(9, 51))
        assertTrue("still held after R51's own 30 minutes", realClosed().isEmpty())
        market(LocalTime.of(10, 6), up1 = four) { 101.0 }
        manage(LocalTime.of(10, 6))
        assertEquals("time", realClosed().single().why)
    }

    @Test fun theStopIsThirtyPercentAndTheStepLockSellsFromTheNextMinute() {
        R51V3Exit.resetForTest(on = true)
        market(LocalTime.of(9, 20), up1 = four)
        tick(LocalTime.of(9, 20))
        val p = realOpen().single()
        // 20% down at 09:22: R51's own -15% would have sold; V3 holds.
        market(LocalTime.of(9, 23), up1 = four) { t -> if (t.isBefore(LocalTime.of(9, 22))) 100.0 else 80.0 }
        manage(LocalTime.of(9, 23))
        assertTrue("held under R51's own -15%", realClosed().isEmpty())
        // 09:23 - 09:27 up 20 (the high +1,365 a lot gross: +500 locked); 09:28 on at 105 (under the lock): sold by the lock.
        val call: (LocalTime) -> Double = { t -> when { t.isBefore(LocalTime.of(9, 22)) -> 100.0; t.isBefore(LocalTime.of(9, 23)) -> 80.0
            t.isBefore(LocalTime.of(9, 28)) -> 120.0; else -> 105.0 } }
        market(LocalTime.of(9, 28), up1 = four, call = call)
        manage(LocalTime.of(9, 28))
        assertTrue("held while the lock is only earned", realClosed().isEmpty())
        val lock = R51V3.exits(p.qty).rsLock!!.level(p.entry, 121.0)!!
        assertTrue(lock > 105.0)
        market(LocalTime.of(9, 29), up1 = four, call = call)
        manage(LocalTime.of(9, 29))
        val x = realClosed().single()
        assertEquals("lock", x.why)
        assertEquals("booked at the minute's open, under the lock", 105.0, x.exit!!, 0.051)
    }

    @Test fun anOpenTradeKeepsTheExitItEnteredWith() {
        // Entered with the switch off: R51's own exits (and V4 / V5) even after the switch goes on - out after 30 minutes.
        market(LocalTime.of(9, 20), up1 = four)
        tick(LocalTime.of(9, 20))
        assertFalse(realOpen().single().s51)
        R51V3Exit.resetForTest(on = true)
        market(LocalTime.of(9, 51), up1 = four) { 101.0 }
        manage(LocalTime.of(9, 51))
        assertEquals("time", realClosed().single().why)
    }

    @Test fun theFlagIsKeptInTheBook() {
        R51V3Exit.resetForTest(on = true)
        market(LocalTime.of(9, 20), up1 = four)
        tick(LocalTime.of(9, 20))
        R51V3Exit.resetForTest(on = false)
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        val back = runBlocking { PassedArmsHost.refresh() }.open.single { it.arm == DonchianArm.SOURCE && it.shadow == null }
        assertTrue("kept across a restart, whatever the switch says now", back.s51)
        assertEquals("its exit with it", 0.30, PassedArmsHost.exitsOf(back, null).stop!!.let { 1 - it / back.entry }, 1e-9)
    }

    // ---- live ---------------------------------------------------------------------------------------------------------------------

    /** Live, R51 out of shadow, Boss's lots at [lots], the contract listed at Zerodha at 100. */
    private fun goLive(lots: Int = 3) {
        AppSettings.save(AppSettings.load().copy(armLiveLots = lots, maxLotsPerOrder = 5, guardMaxLots = 10))
        ArmLive.testDefaultOff = false
        ArmLive.testSync = true
        runBlocking { ArmLive.setShadow(DonchianArm.SOURCE, false, pinConfirmed = true, log = false) }
        kite.instruments += FakeKite.Ins(26_000_001, sym, "NIFTY", day.plusDays(7), 25_050.0, "CE", 65)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        File(context.filesDir, "kite_instruments.json").delete()
        runBlocking { Broker.instruments() }
        kite.requests.clear()
    }

    private val modifies: List<FakeKite.Req> get() = kite.requests.filter { it.method == "PUT" && it.path.startsWith("/orders/regular/") }

    private fun quoted(px: Double) { kite.quote("NFO:$sym", px, px - 0.05, px + 0.05); runBlocking { ArmLive.watch() } }

    @Test fun theLiveCopyBuysOneLotRestsTheStopAndModifiesItUpToTheLockOnItsOwnFill() {
        R51V3Exit.resetForTest(on = true)
        goLive(lots = 3)
        market(LocalTime.of(9, 20), up1 = four)
        tick(LocalTime.of(9, 20))
        assertTrue(realOpen().single().s51)
        val (buy, stop) = kite.placed
        assertEquals("one lot, whatever the lots setting (3)", "65", buy.form["quantity"])
        assertEquals("SL", stop.form["order_type"]); assertEquals("65", stop.form["quantity"])
        val live = ArmLive.view.value.open.single()
        assertTrue(live.r51V3)
        assertFalse("no V4 / V5 on it", live.fixed || live.lock)
        assertEquals("−30% of its own fill", com.optionslab.engine.Kite.onTick(live.entry * 0.7, 0.05, com.optionslab.engine.Kite.Side.SELL),
            stop.form["trigger_price"]!!.toDouble(), 1e-9)
        assertTrue(ArmLive.view.value.log.joinToString("\n"), ArmLive.view.value.log.any { R51V3.LABEL in it })
        val id = live.stopOrderId!!
        // Under +₹1,000 a lot gross on its own fill: nothing moves.
        quoted(live.entry + 999.0 / 65)
        assertTrue(modifies.isEmpty())
        // +₹1,000 a lot gross: the same SL modified up to +₹500 a lot on its own fill.
        quoted(live.entry + 1001.0 / 65)
        val k0 = com.optionslab.engine.Kite.onTick(live.entry + 500.0 / 65, 0.05, com.optionslab.engine.Kite.Side.SELL)
        assertEquals(k0, kite.order(id).trigger, 1e-9)
        assertEquals(k0, ArmLive.view.value.open.single().stopTrigger!!, 1e-9)
        // +₹1,500 a lot: up to +₹1,000; a dip: never down; never a second stop.
        quoted(live.entry + 1501.0 / 65)
        val k1 = com.optionslab.engine.Kite.onTick(live.entry + 1000.0 / 65, 0.05, com.optionslab.engine.Kite.Side.SELL)
        assertEquals(k1, kite.order(id).trigger, 1e-9)
        quoted(k1 + 0.5)
        assertEquals("never down", k1, kite.order(id).trigger, 1e-9)
        assertEquals("the same order moved: never a second stop", 1, kite.placed.count { it.form["order_type"] == "SL" })
        // Zerodha fills it there: the step lock's exit, no MARKET sale.
        kite.trigger(id, k1 - 0.5)
        runBlocking { ArmLive.watch() }
        assertEquals("its own word, never V5's", R51V3.WHY_LOCK, ArmLive.view.value.closed.single().why)
        assertTrue(ArmLive.view.value.log.joinToString("\n"), ArmLive.view.value.log.any { it.contains("(R51 V3 step lock (failed gates, Boss's exception))") })
        assertTrue(kite.placed.none { it.form["transaction_type"] == "SELL" && it.form["order_type"] == "MARKET" })
    }

    @Test fun aRefusedBreakNeverGoesLive() {
        R51V3Exit.resetForTest(on = true)
        goLive()
        market(LocalTime.of(9, 20), up1 = three)
        tick(LocalTime.of(9, 20))
        assertEquals(1, r51Open().count { it.shadow == PassedArmsHost.SHADOW_BREADTH })
        assertTrue("never at Zerodha", kite.placed.isEmpty())
        assertTrue(ArmLive.view.value.open.isEmpty())
    }

    @Test fun withItOffTheLiveCopyKeepsBosssLotsAndV4V5() {
        goLive(lots = 2)
        market(LocalTime.of(9, 20), up1 = four)
        tick(LocalTime.of(9, 20))
        assertFalse(realOpen().single().s51)
        assertEquals("Boss's 2 lots, as before", "130", kite.placed.first().form["quantity"])
        val live = ArmLive.view.value.open.single()
        assertFalse(live.r51V3)
        assertTrue("V4 / V5 as before", live.fixed && live.lock)
    }

    /** A live book damaged and rebuilt from Zerodha keeps R51 V3 when its paper trade entered with it (a confident match only). */
    @Test fun aRebuiltLiveCopyKeepsItsFlag() {
        R51V3Exit.resetForTest(on = true)
        goLive()
        market(LocalTime.of(9, 20), up1 = four)
        tick(LocalTime.of(9, 20))
        val live = ArmLive.view.value.open.single()
        assertTrue(live.r51V3)
        assertTrue("its paper leg says so", ArmLive.paperLegsNow().values.flatten().single { it.key == DonchianArm.SOURCE }.s51)
        val spec = com.optionslab.engine.orb.LiveMirror.spec(DonchianArm.SOURCE)!!
        assertTrue("matched by contract", ArmLive.rebuiltR51V3(spec, sym))
        assertFalse("no confident match: not taken", ArmLive.rebuiltR51V3(spec, "NIFTY26OCT99999CE"))
        assertFalse("never another arm", ArmLive.rebuiltR51V3(com.optionslab.engine.orb.LiveMirror.spec(com.optionslab.engine.orb.OovArm.SOURCE)!!, sym))
        // Boss switches it off meanwhile (new trades only): the rebuilt copy still keeps what its paper trade entered with.
        R51V3Exit.set(false, log = false)
        kite.reject(live.stopOrderId!!, message = "cancelled", status = "CANCELLED")
        val f = File(context.noBackupFilesDir, "arm_live.vault")
        val bytes = f.readBytes(); bytes[bytes.size / 2] = (bytes[bytes.size / 2].toInt() xor 0x5A).toByte(); f.writeBytes(bytes)
        ArmLive.forgetMemoryForTest()
        runBlocking { ArmLive.watch() }
        runBlocking { ArmLive.watch() }
        val rebuilt = (ArmLive.view.value.closed + ArmLive.view.value.open).single { it.ref.startsWith("recovered:") }
        assertTrue("the paper trade's R51 V3", rebuilt.r51V3)
        assertFalse("not V4 / V5 instead", rebuilt.fixed)
    }

    /** An R51 V3 copy is never detached (its 45-minute exit is its paper trade's): Boss's paper reset or hand close sells it with the paper. */
    @Test fun anR51V3CopyIsNeverDetachedItIsSoldWithItsPaperTrade() {
        R51V3Exit.resetForTest(on = true)
        goLive()
        market(LocalTime.of(9, 20), up1 = four)
        tick(LocalTime.of(9, 20))
        val live = ArmLive.view.value.open.single()
        assertTrue(live.r51V3)
        assertTrue(ArmLive.neverDetached(live))
        assertTrue("a hand close never detaches it", ArmLive.detachPaperSymbol(live.paperSymbol!!, "paper row closed by hand").isEmpty())
        // Review: a paper reset never detaches it, and the confirm words say it is sold with the paper trade - never "stays open".
        assertTrue("the reset leaves no detach note", ArmLive.detachAll("paper reset").isEmpty())
        val w = ArmLive.liveCopyWords(ArmLive.liveCopiesOpen())!!
        assertTrue(w, w.contains("sold at Zerodha with the paper trade") && !w.contains("nothing at Zerodha is sold") && !w.contains("stays open"))
        assertEquals(w, ArmLive.liveCopyWords(ArmLive.liveCopiesOpen(live.paperSymbol!!)))
        ArmLive.detach(live.ref, "paper reset by you")
        assertFalse("no detach note is kept for it", ArmLive.detachNotedForTest(live.ref))
        runBlocking { ArmLive.applyDetached() }
        assertFalse(ArmLive.view.value.open.single().detached)
        ArmLive.closed(live.ref, com.optionslab.engine.orb.LiveMirror.PAPER_CLOSED_ELSEWHERE)
        at(LocalTime.of(9, 22))
        runBlocking { ArmLive.watch() }
        assertTrue("sold with its paper trade", ArmLive.view.value.open.isEmpty())
        assertEquals("flat at Zerodha, never short", 0, kite.positions["NFO:$sym:MIS"]?.first ?: 0)
    }

    /**
     * CLAUDE.md: nothing on the order or tick path touches the settings vault. With R51 V3 on and its live copy open, the switch's own read
     * ([R51V3Exit.isOn]: memory) and a price tick on the stream's thread read nothing from the vault.
     */
    @Test fun withItOnItsSwitchReadAndAStreamTickReadNothingFromTheSettingsVault() {
        R51V3Exit.resetForTest(on = true)
        goLive()
        market(LocalTime.of(9, 20), up1 = four)
        tick(LocalTime.of(9, 20))
        assertTrue(ArmLive.view.value.open.single().r51V3)
        SecurePrefs.readsForTest.set(0)
        SecurePrefs.countedThread = Thread.currentThread()
        try {
            repeat(50) { R51V3Exit.isOn() }
            KiteStream.feedForTest(listOf(com.optionslab.engine.KiteTicks.Tick(26_000_001, 130.0, bid = 129.95, ask = 130.05,
                exchangeTime = System.currentTimeMillis() / 1000, bidQty = 750, askQty = 750)))
        } finally { SecurePrefs.countedThread = null }
        assertEquals("settings reads on the tick path with R51 V3 on", 0L, SecurePrefs.readsForTest.get())
        KiteStream.stop()
    }
}
