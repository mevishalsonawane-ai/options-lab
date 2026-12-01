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
import com.optionslab.engine.orb.R72Combo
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
 * 1 Dec 2026 (Boss's exception, failed gates: "Live, owner exception, 2/1 lots"): "R72 combo: lock 1500/1000 90 + 5-min move gate + 2/1 lots"
 * in the app - its switch (off by default, on only with the PIN, off one tap, kept across a restart, a backup carrying only its "off", an
 * erase leaving it off, the timeline's Undo); R72's breaks gated by the 5-minute index move (a refused break kept as a would-be trade on
 * R72's OWN exits that holds its side and counts in the caps; unknown: taken); R72's paper trade with the combo's exit (1 lot on paper with
 * its sizing's lots on it; only the -80% disaster stop; no target; out after 90 minutes; no ladder / V4 / V5); an open trade keeping the
 * exit it entered with; the switch read once per pass; and the live copy - its sizing's 2 or 1 lots (never more than Boss's lots setting,
 * then the free-cash cut), its -80% SL at Zerodha modified up to the step lock per lot on its own fill, never V4 / V5, rebuilt with its
 * flag, never detached; nothing read from the settings vault on the tick path.
 *
 * The market: the five indices flat yesterday; today four of them (NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY) break up together on the 09:20
 * bar (R72's 09:25 call on NIFTY, its 25,050 CE - the only listed option). NIFTY's move into that bar is the gate's f_ret5: from [b0] at
 * 09:19 to [n2] at 09:24. NIFTY's lot is 65: on a fill at about 100 the first lock (+₹1,500 a lot gross) is earned at about 123.1 and keeps
 * about 107.7.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class R72ComboAppTest : RobolectricTest() {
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
    private val others = setOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY")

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
     * NIFTY at its base until 09:18, [b0] from 09:19 (its bar-0 close, the gate's earlier close) and [n2] from 09:24 (its 09:20 bar's close);
     * the three [others] +0.8% from 09:24 ([upFrom]: from 09:19 makes the break the 09:15 bar's); SENSEX flat. The 25,050 CE at [call].
     * [b0] 25,000 and [n2] 25,100: NIFTY moved +0.40% in the 5 minutes (the gate passes); [b0] 25,090: +0.04% (refused).
     */
    private fun market(until: LocalTime, b0: Double = 25_000.0, n2: Double = 25_100.0, upFrom: LocalTime = LocalTime.of(9, 24),
                       call: (LocalTime) -> Double = { 100.0 }) {
        for ((u, key) in indexKeys) {
            val b = bases.getValue(u)
            minutes(key, until) { t ->
                when {
                    u == "NIFTY" -> if (t.isBefore(LocalTime.of(9, 19))) b else if (t.isBefore(upFrom)) b0 else n2
                    u in others && !t.isBefore(upFrom) -> b * 1.008
                    else -> b
                }
            }
        }
        minutes(ce, until, call)
        minutes(pe, until) { 90.0 }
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
        val exp = day.plusDays(7)
        AutomationSupport.contracts(context, listOf(
            Upstox.Contract("NIFTY", exp, 25_050.0, Right.CE, 65, ce, "NIFTY-VT-25050CE"),
            Upstox.Contract("NIFTY", exp, 25_150.0, Right.PE, 65, pe, "NIFTY-VT-25150PE"),
            Upstox.Contract("NIFTY", exp.plusDays(7), 25_000.0, Right.CE, 65, "NSE_FO|VTNEXT", "NIFTY-VT-NEXT")))
        PassedArmsHost.testHistory = { u -> bases[u]?.let { b -> (0 until 375).map { Bar(day.minusDays(1).atTime(9, 15).plusMinutes(it.toLong()), b, b + 1, b - 1, b) } }.orEmpty() }
        PassedArmsHost.testDaily = { emptyList() }
        runBlocking { PassedArmsHost.prefetchNow(day) }
        OrphanWatch.wipe()
        // V4 / V5 on (as Boss has them), to show the combo's trades never take them.
        StepTrailExits.resetForTest(on = true, lock = true)
        R72ComboExit.resetForTest(on = false)
        PassedArmsHost.forgetComboForTest()
        kite.requests.clear()
        for (s in PassedArmsHost.SOURCES) runBlocking { PassedArmsHost.setArmed(s, s == BreadthDonchianArm.SOURCE, log = false) }
    }

    @After fun down() {
        com.optionslab.ira.ArmExits.clear()
        StepTrailExits.resetForTest(on = false)
        R72ComboExit.resetForTest(on = false)
        PassedArmsHost.testBeforeBuy = null
        PassedArmsHost.testComboScore = null
        PassedArmsHost.forgetComboForTest()
        Market.testClock = null
        PassedArmsHost.testNoAutoOn = true
        if (Autopilot.enabled()) Autopilot.resetForTest()
        runBlocking { RuleHighs.settleForTest() }; RuleHighs.clear()
        kite.close(); upstox.close()
        assertEquals("no test may reach the internet", emptyList<String>(), NetworkGuard.blocked.toList())
    }

    private fun r72Open() = PassedArmsHost.view.value.open.filter { it.arm == BreadthDonchianArm.SOURCE && it.index == "NIFTY" }
    private fun realOpen() = r72Open().filter { it.shadow == null }
    private fun realClosed() = PassedArmsHost.view.value.closed.filter { it.arm == BreadthDonchianArm.SOURCE && it.index == "NIFTY" && it.shadow == null }
    private val t925 = LocalTime.of(9, 25)

    // ---- the switch ------------------------------------------------------------------------------------------------------------

    @Test fun offByDefaultOnOnlyWithThePinOffOneTapAndKeptAcrossARestart() {
        R72ComboExit.resetForTest(on = false, loaded = false)
        R72ComboExit.load()
        assertFalse("off on a fresh phone", R72ComboExit.isOn())
        assertEquals(R72ComboExit.PIN_ON, R72ComboExit.set(true, log = false))
        assertFalse("never on without the PIN", R72ComboExit.isOn())
        assertTrue(R72ComboExit.set(true, pinConfirmed = true, log = false).startsWith("On:"))
        assertTrue(R72ComboExit.isOn())
        assertTrue(R72ComboExit.set(true, pinConfirmed = true, log = false).endsWith("Nothing changed."))
        SecurePrefs.flush()
        R72ComboExit.resetForTest(on = false, loaded = false)
        R72ComboExit.load()
        assertTrue("on read back", R72ComboExit.isOn())
        assertNull("no carried off while it is on", SecurePrefs.getString(R72ComboExit.K_OFF_CARRIED))
        assertTrue("off is one tap", R72ComboExit.set(false, log = false).startsWith("Off:"))
        assertFalse(R72ComboExit.isOn())
        SecurePrefs.flush()
        R72ComboExit.resetForTest(on = true, loaded = false)
        R72ComboExit.load()
        assertFalse("off read back", R72ComboExit.isOn())
        assertTrue(R72ComboExit.line().contains("failed gates, Boss's exception"))
        assertFalse("its own keys", R72ComboExit.K_ON == R51V3Exit.K_ON || R72ComboExit.K_OFF_CARRIED == R51V3Exit.K_OFF_CARRIED ||
            R72ComboExit.K_ON == R52StepLockExit.K_ON || R72ComboExit.K_OFF_CARRIED == R52StepLockExit.K_OFF_CARRIED)
    }

    @Test fun aBackupCarriesOnlyItsOffAndAnEraseLeavesItOff() {
        assertFalse(com.optionslab.ira.Upkeep.carried(R72ComboExit.K_ON))
        assertTrue(com.optionslab.ira.Upkeep.carried(R72ComboExit.K_OFF_CARRIED))
        R72ComboExit.set(true, pinConfirmed = true, log = false)
        R72ComboExit.set(false, log = false)
        SecurePrefs.flush()
        assertTrue("an off writes the carried off", SecurePrefs.getBoolean(R72ComboExit.K_OFF_CARRIED, false))
        SecurePrefs.putAll(mapOf(R72ComboExit.K_ON to true, R72ComboExit.K_OFF_CARRIED to true))
        R72ComboExit.resetForTest(on = true, loaded = false)
        R72ComboExit.load()
        assertFalse("a carried off wins", R72ComboExit.isOn())
        R72ComboExit.resetForTest(on = true)
        assertTrue(R72ComboExit.holdsForErase())
        R72ComboExit.wipe()
        assertFalse(R72ComboExit.isOn()); assertFalse(R72ComboExit.holdsForErase())
        R72ComboExit.load()
        assertFalse("a late start read never switches it back on", R72ComboExit.isOn())
    }

    @Test fun theTimelinesUndoTurnsItOffFreelyAndOnOnlyWithThePin() {
        R72ComboExit.resetForTest(on = true)
        assertTrue(Autopilot.apply(com.optionslab.ira.AutoChange.r72Combo(false), pinConfirmed = false, ownUndo = true) != null)
        assertFalse(R72ComboExit.isOn())
        assertNull("no PIN: nothing changed", Autopilot.apply(com.optionslab.ira.AutoChange.r72Combo(true), pinConfirmed = false, ownUndo = true))
        assertFalse(R72ComboExit.isOn())
        assertTrue(Autopilot.apply(com.optionslab.ira.AutoChange.r72Combo(true), pinConfirmed = true, ownUndo = true) != null)
        assertTrue(R72ComboExit.isOn())
    }

    // ---- the gate and the paper trade ----------------------------------------------------------------------------------------------

    @Test fun withItOnABreakThatMovedEnoughIsTakenWithTheCombosExit() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { 0.9 }
        market(t925)
        tick(t925)
        val p = realOpen().single()
        assertTrue("entered with the combo", p.c72)
        assertEquals("the sizing's lots on it", 2, p.cl)
        assertEquals("the paper trade itself is 1 lot", 65, p.qty)
        assertFalse("no V4 / V5 (its switch is on)", p.fx || p.sl)
        assertFalse("no L25 / R64 ladder", p.lock || p.l25)
        val x = PassedArmsHost.exitsOf(p, null)
        assertEquals("only the −80% disaster stop", p.entry * 0.20, x.stop!!, 1e-9)
        assertNull("no target", x.target)
        assertTrue(x.toString(), x.note!!.contains(R72Combo.LABEL) && x.note!!.contains("90 minutes") && x.note!!.contains("2 lots"))
        assertTrue(PassedArmsHost.tradeLine(p, emptyMap()).contains("failed gates, Boss's exception"))
        assertTrue(PassedArmsHost.view.value.log.joinToString("\n"), PassedArmsHost.view.value.log.any { "passed the gate" in it && "2 lots" in it })
        assertTrue("nothing at Zerodha (Trade live unset)", kite.placed.isEmpty())
    }

    @Test fun aSmallMoveIsRefusedKeptAsAWouldBeOnR72sOwnExitsThatHoldsItsSide() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { 0.9 }
        // NIFTY 25,090 -> 25,100 into the 09:20 bar: +0.04%, under the gate - refused, kept as a would-be call.
        market(t925, b0 = 25_090.0)
        tick(t925)
        assertTrue("nothing bought", realOpen().isEmpty())
        val wb = r72Open().single { it.shadow == PassedArmsHost.SHADOW_COMBO }
        assertEquals(1, wb.side)
        assertFalse("R72's own exits: never the combo's", wb.c72)
        assertNull(wb.cl)
        assertEquals("R72's own −15%", wb.entry * 0.85, PassedArmsHost.exitsOf(wb, null).stop!!, 1e-9)
        assertTrue(PassedArmsHost.shadowWords(wb).contains("5-minute move gate") && PassedArmsHost.shadowWords(wb).contains("failed gates, Boss's exception"))
        assertTrue(Paper.state.orders.isEmpty())
        assertTrue("never at Zerodha", kite.placed.isEmpty())
        // It holds the call side for R72's own 30 minutes at most: out by its time stop at 09:55 (flat at 100).
        market(LocalTime.of(9, 56), b0 = 25_090.0)
        manage(LocalTime.of(9, 56))
        val shut = PassedArmsHost.view.value.closed.single { it.arm == BreadthDonchianArm.SOURCE && it.shadow == PassedArmsHost.SHADOW_COMBO }
        assertEquals("time", shut.why)
    }

    @Test fun aRefusedBreakHoldsTheSideAndCountsInTheCaps() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { 0.9 }
        market(t925, b0 = 25_090.0)
        tick(t925)
        assertEquals(1, r72Open().count { it.shadow == PassedArmsHost.SHADOW_COMBO })
        // 09:30: NIFTY and the three others break up again (a big move, the gate would pass), but the would-be call still holds the call side.
        val later: (String, LocalTime) -> Double = { u, t -> val b = bases.getValue(u)
            when { u == "NIFTY" -> if (t.isBefore(LocalTime.of(9, 19))) b else if (t.isBefore(LocalTime.of(9, 24))) 25_090.0
                else if (t.isBefore(LocalTime.of(9, 29))) 25_100.0 else 25_300.0
                u in others -> if (t.isBefore(LocalTime.of(9, 24))) b else if (t.isBefore(LocalTime.of(9, 29))) b * 1.008 else b * 1.016
                else -> b } }
        for ((u, key) in indexKeys) minutes(key, LocalTime.of(9, 30)) { t -> later(u, t) }
        minutes(ce, LocalTime.of(9, 30)) { 100.0 }
        tick(LocalTime.of(9, 30))
        assertTrue("no place freed by the refusal", realOpen().isEmpty())
        assertTrue(PassedArmsHost.view.value.status.values.any { "one position a side" in it } ||
            PassedArmsHost.view.value.log.any { "one position a side" in it })
    }

    @Test fun anUnknownMoveIsTakenAsBeforeAndSaid() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { 0.9 }
        // The four break on the 09:15 bar (entry 09:20): no close 5 minutes before the signal minute today - unknown, taken.
        market(LocalTime.of(9, 20), b0 = 25_100.0, n2 = 25_100.0, upFrom = LocalTime.of(9, 19))
        tick(LocalTime.of(9, 20))
        assertTrue(realOpen().single().c72)
        assertTrue(PassedArmsHost.view.value.log.any { "could not tell" in it })
    }

    @Test fun withItOffASmallMoveIsTakenWithR72sOwnExits() {
        market(t925, b0 = 25_090.0)
        tick(t925)
        val p = realOpen().single()
        assertFalse(p.c72); assertNull(p.cl)
        assertTrue("V4 / V5 as before", p.fx && p.sl)
        assertEquals(p.entry * 0.85, PassedArmsHost.exitsOf(p, null).stop!!, 1e-9)
        assertTrue(r72Open().none { it.shadow == PassedArmsHost.SHADOW_COMBO })
    }

    /** The switch is read once per pass - flipped between the gate and the buy, the trade follows what the gate used. */
    @Test fun aFlipMidPassNeverBuysAnUngatedBreakWithTheCombosExit() {
        PassedArmsHost.testBeforeBuy = { R72ComboExit.resetForTest(on = true) }
        market(t925, b0 = 25_090.0)
        tick(t925)
        val p = realOpen().single()
        assertFalse("ungated: never the combo's exit", p.c72)
        assertTrue(R72ComboExit.isOn())
    }

    @Test fun aFlipOffMidPassKeepsTheGatedBreaksCombo() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { 0.1 }
        PassedArmsHost.testBeforeBuy = { R72ComboExit.resetForTest(on = false) }
        market(t925)
        tick(t925)
        val p = realOpen().single()
        assertTrue("gated, sized and taken with the combo, as the pass read it", p.c72)
        assertEquals(1, p.cl)
    }

    // ---- the exit ------------------------------------------------------------------------------------------------------------------

    @Test fun aFlatTradeIsSoldAfterNinetyMinutesNotThirty() {
        R72ComboExit.resetForTest(on = true)
        market(t925)
        tick(t925)
        assertTrue(realOpen().single().c72)
        market(LocalTime.of(9, 56)) { 101.0 }
        manage(LocalTime.of(9, 56))
        assertTrue("still held after R72's own 30 minutes", realClosed().isEmpty())
        market(LocalTime.of(10, 56)) { 101.0 }
        manage(LocalTime.of(10, 56))
        assertEquals("time", realClosed().single().why)
    }

    @Test fun onlyTheDisasterStopAndTheStepLockSellsFromTheNextMinute() {
        R72ComboExit.resetForTest(on = true)
        market(t925)
        tick(t925)
        val p = realOpen().single()
        // 50% down at 09:27: R72's own −15% (and a −30% safety stop) would have sold; the combo holds (only −80%).
        val call: (LocalTime) -> Double = { t -> when { t.isBefore(LocalTime.of(9, 27)) -> 100.0; t.isBefore(LocalTime.of(9, 28)) -> 50.0
            t.isBefore(LocalTime.of(9, 33)) -> 125.0; else -> 105.0 } }
        market(LocalTime.of(9, 28), call = call)
        manage(LocalTime.of(9, 28))
        assertTrue("held at −50%", realClosed().isEmpty())
        // 09:28 - 09:32 at 125 (+₹1,625 a lot gross: +₹500 locked); 09:33 on at 105, under the lock: sold by the lock.
        market(LocalTime.of(9, 33), call = call)
        manage(LocalTime.of(9, 33))
        assertTrue("held while the lock is only earned", realClosed().isEmpty())
        val lock = R72Combo.exits(65).rsLock!!.level(p.entry, 126.0)!!
        assertTrue(lock > 105.0)
        market(LocalTime.of(9, 34), call = call)
        manage(LocalTime.of(9, 34))
        val x = realClosed().single()
        assertEquals("lock", x.why)
        assertEquals("booked at the minute's open, under the lock", 105.0, x.exit!!, 0.051)
    }

    @Test fun anOpenTradeKeepsTheExitItEnteredWith() {
        market(t925)
        tick(t925)
        assertFalse(realOpen().single().c72)
        R72ComboExit.resetForTest(on = true)
        market(LocalTime.of(9, 56)) { 101.0 }
        manage(LocalTime.of(9, 56))
        assertEquals("time", realClosed().single().why)
    }

    @Test fun theFlagAndLotsAreKeptInTheBook() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { 0.1 }
        market(t925)
        tick(t925)
        R72ComboExit.resetForTest(on = false)
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        val back = runBlocking { PassedArmsHost.refresh() }.open.single { it.arm == BreadthDonchianArm.SOURCE && it.index == "NIFTY" && it.shadow == null }
        assertTrue("kept across a restart, whatever the switch says now", back.c72)
        assertEquals(1, back.cl)
        assertEquals("its exit with it", 0.80, PassedArmsHost.exitsOf(back, null).stop!!.let { 1 - it / back.entry }, 1e-9)
    }

    // ---- live ---------------------------------------------------------------------------------------------------------------------

    /** Live, R72 out of shadow, Boss's lots at [lots], the contract listed at Zerodha at 100. */
    private fun goLive(lots: Int = 3) {
        AppSettings.save(AppSettings.load().copy(armLiveLots = lots, maxLotsPerOrder = 5, guardMaxLots = 10))
        ArmLive.testDefaultOff = false
        ArmLive.testSync = true
        runBlocking { ArmLive.setShadow(BreadthDonchianArm.SOURCE, false, pinConfirmed = true, log = false) }
        kite.instruments += FakeKite.Ins(26_000_001, sym, "NIFTY", day.plusDays(7), 25_050.0, "CE", 65)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        File(context.filesDir, "kite_instruments.json").delete()
        runBlocking { Broker.instruments() }
        kite.requests.clear()
    }

    private val modifies: List<FakeKite.Req> get() = kite.requests.filter { it.method == "PUT" && it.path.startsWith("/orders/regular/") }

    private fun quoted(px: Double) { kite.quote("NFO:$sym", px, px - 0.05, px + 0.05); runBlocking { ArmLive.watch() } }

    @Test fun aHighScoreBuysTwoLotsRestsTheDisasterStopAndModifiesItUpToTheLockPerLot() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { 0.9 }
        goLive(lots = 3)
        market(t925)
        tick(t925)
        assertTrue(realOpen().single().c72)
        val (buy, stop) = kite.placed
        assertEquals("its sizing's 2 lots (the lots setting is 3)", "130", buy.form["quantity"])
        assertEquals("SL", stop.form["order_type"]); assertEquals("130", stop.form["quantity"])
        val live = ArmLive.view.value.open.single()
        assertTrue(live.r72Combo)
        assertFalse("no V4 / V5 on it", live.fixed || live.lock)
        assertEquals("−80% of its own fill: the disaster stop", com.optionslab.engine.Kite.onTick(live.entry * 0.2, 0.05, com.optionslab.engine.Kite.Side.SELL),
            stop.form["trigger_price"]!!.toDouble(), 1e-9)
        assertTrue(ArmLive.view.value.log.joinToString("\n"), ArmLive.view.value.log.any { R72Combo.LABEL in it && "2 lots" in it })
        assertTrue(ArmLive.view.value.log.joinToString("\n"), ArmLive.view.value.log.any { "disaster stop" in it })
        val id = live.stopOrderId!!
        // Per LOT (65): under +₹1,500 a lot gross on its own fill nothing moves - at 2 lots too.
        quoted(live.entry + 1499.0 / 65)
        assertTrue(modifies.isEmpty())
        // +₹1,500 a lot gross: the same SL modified up to +₹500 a lot on its own fill.
        quoted(live.entry + 1501.0 / 65)
        val k0 = com.optionslab.engine.Kite.onTick(live.entry + 500.0 / 65, 0.05, com.optionslab.engine.Kite.Side.SELL)
        assertEquals(k0, kite.order(id).trigger, 1e-9)
        assertEquals(k0, ArmLive.view.value.open.single().stopTrigger!!, 1e-9)
        // +₹2,500 a lot: up to +₹1,500; a dip: never down; never a second stop.
        quoted(live.entry + 2501.0 / 65)
        val k1 = com.optionslab.engine.Kite.onTick(live.entry + 1500.0 / 65, 0.05, com.optionslab.engine.Kite.Side.SELL)
        assertEquals(k1, kite.order(id).trigger, 1e-9)
        quoted(k1 + 0.5)
        assertEquals("never down", k1, kite.order(id).trigger, 1e-9)
        assertEquals("the same order moved: never a second stop", 1, kite.placed.count { it.form["order_type"] == "SL" })
        kite.trigger(id, k1 - 0.5)
        runBlocking { ArmLive.watch() }
        assertEquals("its own word, never V5's or R51 V3's", R72Combo.WHY_LOCK, ArmLive.view.value.closed.single().why)
        assertTrue(ArmLive.view.value.log.joinToString("\n"), ArmLive.view.value.log.any { it.contains("(R72 combo step lock (failed gates, Boss's exception))") })
        assertTrue(kite.placed.none { it.form["transaction_type"] == "SELL" && it.form["order_type"] == "MARKET" })
    }

    @Test fun aLowScoreBuysOneLot() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { 0.1 }
        goLive(lots = 3)
        market(t925)
        tick(t925)
        assertEquals("1 lot: the model scored it under its cut", "65", kite.placed.first().form["quantity"])
        assertTrue(ArmLive.view.value.open.single().r72Combo)
    }

    @Test fun anUnscoredBreakBuysTwoLotsAsTheResearch() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { null }
        goLive(lots = 2)
        market(t925)
        tick(t925)
        assertEquals("130", kite.placed.first().form["quantity"])
        assertEquals(2, realOpen().single().cl)
    }

    @Test fun aLotsSettingOfOneAlwaysBuysOne() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { 0.9 }
        goLive(lots = 1)
        market(t925)
        tick(t925)
        assertEquals("never more than the lots setting", "65", kite.placed.first().form["quantity"])
        assertTrue(ArmLive.view.value.log.joinToString("\n"), ArmLive.view.value.log.any { "your lots setting 1" in it })
    }

    @Test fun twoLotsTheFreeCashFitsOnlyOneOfBuyOne() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { 0.9 }
        kite.cash = 9_000.0
        goLive(lots = 3)
        market(t925)
        tick(t925)
        assertEquals("Boss's 4 Nov rule: the cash fits one", "65", kite.placed.first().form["quantity"])
        val live = ArmLive.view.value.open.single()
        assertTrue(live.r72Combo)
        assertEquals(2, live.askedLots)
    }

    /** Review: a sizing that fails outright (not a break the research could not score) buys 1 lot, the lower-risk side, and says so. */
    @Test fun aFailedScoringBuysOneLot() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { throw IllegalStateException("broken input") }
        goLive(lots = 3)
        market(t925)
        tick(t925)
        assertEquals("65", kite.placed.first().form["quantity"])
        assertEquals(1, realOpen().single().cl)
        assertTrue(PassedArmsHost.view.value.log.joinToString("\n"), PassedArmsHost.view.value.log.any { "sizing failed" in it && "1 lot" in it })
    }

    /** Review: the −80% disaster stop filling at Zerodha is booked as the disaster stop, never a plain "stop". */
    @Test fun theDisasterStopsFillIsBookedAsSuch() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { 0.9 }
        goLive(lots = 2)
        market(t925)
        tick(t925)
        val live = ArmLive.view.value.open.single()
        assertTrue(live.r72Combo)
        kite.trigger(live.stopOrderId!!, live.stopTrigger!! - 0.5)
        runBlocking { ArmLive.watch() }
        assertEquals(ArmLive.R72_DISASTER_WHY, ArmLive.view.value.closed.single().why)
    }

    /**
     * Second review: a combo copy's stop is booked by where it rests - at or above its fill it is the step lock's (a lock stepped before the
     * modify landed, a refused modify, Boss moving it), at or near −80% the disaster stop's, anywhere else the plain stop - never a profitable
     * lock booked as the disaster stop.
     */
    @Test fun aStopFillIsBookedByWhereItRests() {
        R72ComboExit.resetForTest(on = true)
        PassedArmsHost.testComboScore = { 0.9 }
        goLive(lots = 2)
        market(t925)
        tick(t925)
        val live = ArmLive.view.value.open.single()
        assertTrue(live.r72Combo)
        // The best price has stepped the lock higher than the trigger the modify left resting: still the step lock's.
        val stale = live.copy(stopTrigger = live.entry + 500.0 / 65, best = live.entry + 2600.0 / 65)
        assertEquals(R72Combo.WHY_LOCK, ArmLive.sellWhy("stop", stale))
        // Boss moved it to just above the fill: the lock's word, never the disaster stop's.
        assertEquals(R72Combo.WHY_LOCK, ArmLive.sellWhy("stop", live.copy(stopTrigger = live.entry + 0.05)))
        val disaster = com.optionslab.engine.orb.LiveMirror.disasterLevel(live.entry, 1, live.tick)!!
        assertEquals(ArmLive.R72_DISASTER_WHY, ArmLive.sellWhy("stop", live.copy(stopTrigger = disaster)))
        // Moved to −40% by hand: the plain stop.
        assertEquals("stop", ArmLive.sellWhy("stop", live.copy(stopTrigger = com.optionslab.engine.Kite.onTick(live.entry * 0.6, live.tick,
            com.optionslab.engine.Kite.Side.SELL))))
    }

    @Test fun aRefusedBreakNeverGoesLive() {
        R72ComboExit.resetForTest(on = true)
        goLive()
        market(t925, b0 = 25_090.0)
        tick(t925)
        assertEquals(1, r72Open().count { it.shadow == PassedArmsHost.SHADOW_COMBO })
        assertTrue("never at Zerodha", kite.placed.isEmpty())
        assertTrue(ArmLive.view.value.open.isEmpty())
    }

    @Test fun withItOffTheLiveCopyKeepsBosssLotsAndV4V5() {
        PassedArmsHost.testComboScore = { 0.1 }
        goLive(lots = 2)
        market(t925)
        tick(t925)
        assertFalse(realOpen().single().c72)
        assertEquals("Boss's 2 lots, as before", "130", kite.placed.first().form["quantity"])
        val live = ArmLive.view.value.open.single()
        assertFalse(live.r72Combo)
        assertTrue("V4 / V5 as before", live.fixed && live.lock)
    }

    /** A live book damaged and rebuilt from Zerodha keeps the combo when its paper trade entered with it (a confident match only). */
    @Test fun aRebuiltLiveCopyKeepsItsFlag() {
        R72ComboExit.resetForTest(on = true)
        goLive()
        market(t925)
        tick(t925)
        val live = ArmLive.view.value.open.single()
        assertTrue(live.r72Combo)
        assertTrue("its paper leg says so", ArmLive.paperLegsNow().values.flatten().single { it.key == BreadthDonchianArm.SOURCE }.s72)
        val spec = com.optionslab.engine.orb.LiveMirror.spec(BreadthDonchianArm.SOURCE)!!
        assertTrue("matched by contract", ArmLive.rebuiltR72Combo(spec, sym))
        assertFalse("no confident match: not taken", ArmLive.rebuiltR72Combo(spec, "NIFTY26OCT99999CE"))
        assertFalse("never another arm", ArmLive.rebuiltR72Combo(com.optionslab.engine.orb.LiveMirror.spec(com.optionslab.engine.orb.DonchianArm.SOURCE)!!, sym))
        R72ComboExit.set(false, log = false)
        kite.reject(live.stopOrderId!!, message = "cancelled", status = "CANCELLED")
        val f = File(context.noBackupFilesDir, "arm_live.vault")
        val bytes = f.readBytes(); bytes[bytes.size / 2] = (bytes[bytes.size / 2].toInt() xor 0x5A).toByte(); f.writeBytes(bytes)
        ArmLive.forgetMemoryForTest()
        runBlocking { ArmLive.watch() }
        runBlocking { ArmLive.watch() }
        val rebuilt = (ArmLive.view.value.closed + ArmLive.view.value.open).single { it.ref.startsWith("recovered:") }
        assertTrue("the paper trade's combo", rebuilt.r72Combo)
        assertFalse("not V4 / V5 instead", rebuilt.fixed)
    }

    /** A combo copy is never detached (its 90-minute exit is its paper trade's): Boss's paper reset or hand close sells it with the paper. */
    @Test fun aComboCopyIsNeverDetachedAndTheWordsSaySo() {
        R72ComboExit.resetForTest(on = true)
        goLive()
        market(t925)
        tick(t925)
        val live = ArmLive.view.value.open.single()
        assertTrue(live.r72Combo)
        assertTrue(ArmLive.neverDetached(live))
        assertTrue("a hand close never detaches it", ArmLive.detachPaperSymbol(live.paperSymbol!!, "paper row closed by hand").isEmpty())
        assertTrue("the reset leaves no detach note", ArmLive.detachAll("paper reset").isEmpty())
        val w = ArmLive.liveCopyWords(ArmLive.liveCopiesOpen())!!
        assertTrue(w, w.contains("sold at Zerodha with the paper trade") && !w.contains("nothing at Zerodha is sold") && !w.contains("stays open"))
        ArmLive.detach(live.ref, "paper reset by you")
        assertFalse("no detach note is kept for it", ArmLive.detachNotedForTest(live.ref))
        runBlocking { ArmLive.applyDetached() }
        assertFalse(ArmLive.view.value.open.single().detached)
        ArmLive.closed(live.ref, com.optionslab.engine.orb.LiveMirror.PAPER_CLOSED_ELSEWHERE)
        at(LocalTime.of(9, 27))
        runBlocking { ArmLive.watch() }
        assertTrue("sold with its paper trade", ArmLive.view.value.open.isEmpty())
        assertEquals("flat at Zerodha, never short", 0, kite.positions["NFO:$sym:MIS"]?.first ?: 0)
    }

    /**
     * CLAUDE.md: nothing on the order or tick path touches the settings vault. With the combo on and its live copy open, the switch's own read
     * ([R72ComboExit.isOn]: memory) and a price tick on the stream's thread read nothing from the vault.
     */
    @Test fun withItOnItsSwitchReadAndAStreamTickReadNothingFromTheSettingsVault() {
        R72ComboExit.resetForTest(on = true)
        goLive()
        market(t925)
        tick(t925)
        assertTrue(ArmLive.view.value.open.single().r72Combo)
        SecurePrefs.readsForTest.set(0)
        SecurePrefs.countedThread = Thread.currentThread()
        try {
            repeat(50) { R72ComboExit.isOn() }
            KiteStream.feedForTest(listOf(com.optionslab.engine.KiteTicks.Tick(26_000_001, 130.0, bid = 129.95, ask = 130.05,
                exchangeTime = System.currentTimeMillis() / 1000, bidQty = 750, askQty = 750)))
        } finally { SecurePrefs.countedThread = null }
        assertEquals("settings reads on the tick path with the combo on", 0L, SecurePrefs.readsForTest.get())
        KiteStream.stop()
    }
}
