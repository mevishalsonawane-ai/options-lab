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
import com.optionslab.engine.orb.OovArm
import com.optionslab.engine.orb.R52StepLock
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
 * 1 Dec 2026 (Boss's exception, failed gates): the R52 step-lock exit in the app - its switch (off by default, on only with the PIN, off one
 * tap, kept across a restart, a backup carrying only its "off", an erase leaving it off); R52's paper trade with it (1 lot; no L25 / R64
 * lock, no 09:25 exit; its step lock sells it from the minute after the high that earned it; out after 90 minutes); an open trade keeping
 * the exit it entered with; and the live copy - one lot whatever Boss's lots setting, its -30% SL at Zerodha moved up to the step lock on
 * its own fill, and sold with its paper trade.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class R52StepLockAppTest : RobolectricTest() {
    @get:org.junit.Rule val watchdog = com.optionslab.app.testing.AutomationWatchdog()
    private lateinit var upstox: FakeUpstox
    private lateinit var kite: FakeKite
    private lateinit var day: LocalDate
    private val niftyKey = Upstox.INDEX_KEYS.getValue("NIFTY")
    private val ce = "NSE_FO|PA25050CE"
    private val pe = "NSE_FO|PA25150PE"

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

    /** NIFTY yesterday: flat at 25,000 all day: its value area is about 24,995 - 25,005. */
    private fun yesterday(): List<Bar> {
        val d = day.minusDays(1)
        return (0 until 375).map { Bar(d.atTime(9, 15).plusMinutes(it.toLong()), 25_000.0, 25_001.0, 24_999.0, 25_000.0) }
    }

    /** NIFTY opens above yesterday's value (an R52 call at 09:20); the CE at [call] by minute. */
    private fun market(until: LocalTime, call: (LocalTime) -> Double = { 100.0 }) {
        minutes(niftyKey, until) { 25_100.0 }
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
            Upstox.Contract("NIFTY", exp, 25_050.0, Right.CE, 65, ce, "NIFTY-PA-25050CE"),
            Upstox.Contract("NIFTY", exp, 25_150.0, Right.PE, 65, pe, "NIFTY-PA-25150PE")))
        PassedArmsHost.testHistory = { u -> if (u == "NIFTY") yesterday() else emptyList() }
        PassedArmsHost.testDaily = { emptyList() }
        runBlocking { PassedArmsHost.prefetchNow(day) }
        for (s in PassedArmsHost.SOURCES) runBlocking { PassedArmsHost.setArmed(s, s == OovArm.SOURCE, log = false) }
        OrphanWatch.wipe()
        R52StepLockExit.resetForTest(on = false)
        kite.requests.clear()
    }

    @After fun down() {
        com.optionslab.ira.ArmExits.clear()
        Market.testClock = null
        PassedArmsHost.testNoAutoOn = true
        R52StepLockExit.resetForTest(on = false)
        if (Autopilot.enabled()) Autopilot.resetForTest()
        kite.close(); upstox.close()
        assertEquals("no test may reach the internet", emptyList<String>(), NetworkGuard.blocked.toList())
    }

    private fun realOpen() = PassedArmsHost.view.value.open.filter { it.shadow == null }
    private fun realClosed() = PassedArmsHost.view.value.closed.filter { it.shadow == null }

    // ---- the switch ------------------------------------------------------------------------------------------------------------

    @Test fun offByDefaultOnOnlyWithThePinOffOneTapAndKeptAcrossARestart() {
        R52StepLockExit.resetForTest(on = false, loaded = false)
        R52StepLockExit.load()
        assertFalse("off on a fresh phone", R52StepLockExit.isOn())
        assertEquals(R52StepLockExit.PIN_ON, R52StepLockExit.set(true, log = false))
        assertFalse("never on without the PIN", R52StepLockExit.isOn())
        assertTrue(R52StepLockExit.set(true, pinConfirmed = true, log = false).startsWith("On:"))
        assertTrue(R52StepLockExit.isOn())
        assertTrue(R52StepLockExit.set(true, pinConfirmed = true, log = false).endsWith("Nothing changed."))
        SecurePrefs.flush()
        R52StepLockExit.resetForTest(on = false, loaded = false)
        R52StepLockExit.load()
        assertTrue("on read back", R52StepLockExit.isOn())
        assertNull("no carried off while it is on", SecurePrefs.getString(R52StepLockExit.K_OFF_CARRIED))
        assertTrue("off is one tap", R52StepLockExit.set(false, log = false).startsWith("Off:"))
        assertFalse(R52StepLockExit.isOn())
        SecurePrefs.flush()
        R52StepLockExit.resetForTest(on = true, loaded = false)
        R52StepLockExit.load()
        assertFalse("off read back", R52StepLockExit.isOn())
        assertTrue(R52StepLockExit.line().contains("failed gates, Boss's exception"))
    }

    @Test fun aBackupCarriesOnlyItsOffAndAnEraseLeavesItOff() {
        // Its own key never goes into a backup nor comes from one; the "off" does.
        assertFalse(com.optionslab.ira.Upkeep.carried(R52StepLockExit.K_ON))
        assertTrue(com.optionslab.ira.Upkeep.carried(R52StepLockExit.K_OFF_CARRIED))
        R52StepLockExit.set(true, pinConfirmed = true, log = false)
        R52StepLockExit.set(false, log = false)
        SecurePrefs.flush()
        assertTrue("an off writes the carried off", SecurePrefs.getBoolean(R52StepLockExit.K_OFF_CARRIED, false))
        // A restore that brings an "off" onto a phone where it was on: off.
        SecurePrefs.putAll(mapOf(R52StepLockExit.K_ON to true, R52StepLockExit.K_OFF_CARRIED to true))
        R52StepLockExit.resetForTest(on = true, loaded = false)
        R52StepLockExit.load()
        assertFalse("a carried off wins", R52StepLockExit.isOn())
        // An erase leaves it off (as a fresh phone).
        R52StepLockExit.resetForTest(on = true)
        assertTrue(R52StepLockExit.holdsForErase())
        R52StepLockExit.wipe()
        assertFalse(R52StepLockExit.isOn()); assertFalse(R52StepLockExit.holdsForErase())
        R52StepLockExit.load()
        assertFalse("a late start read never switches it back on", R52StepLockExit.isOn())
    }

    @Test fun theTimelinesUndoTurnsItOffFreelyAndOnOnlyWithThePin() {
        R52StepLockExit.resetForTest(on = true)
        val off = Autopilot.apply(com.optionslab.ira.AutoChange.r52StepLock(false), pinConfirmed = false, ownUndo = true)
        assertTrue(off != null); assertFalse(R52StepLockExit.isOn())
        assertNull("no PIN: nothing changed", Autopilot.apply(com.optionslab.ira.AutoChange.r52StepLock(true), pinConfirmed = false, ownUndo = true))
        assertFalse(R52StepLockExit.isOn())
        assertTrue(Autopilot.apply(com.optionslab.ira.AutoChange.r52StepLock(true), pinConfirmed = true, ownUndo = true) != null)
        assertTrue(R52StepLockExit.isOn())
    }

    // ---- paper ------------------------------------------------------------------------------------------------------------------

    @Test fun withItOnR52BuysOneLotAndItsStepLockSellsItFromTheNextMinute() {
        R52StepLockExit.resetForTest(on = true)
        market(LocalTime.of(9, 20))
        tick(LocalTime.of(9, 20))
        val p = realOpen().single()
        assertEquals(OovArm.SOURCE, p.arm)
        assertTrue("entered with the step-lock exit", p.s52)
        assertEquals("1 lot", 65, p.qty)
        assertFalse("no R64 / L25 lock", p.lock || p.l25)
        assertFalse("no 09:25 exit", p.np5)
        val lock = R52StepLock.exits(p.qty).rsLock!!.level(p.entry, p.entry + 1000.0 / 65 + 2)!!
        // 09:25 - 09:29 up 20 (the high +1,300 a lot gross: +500 locked); 09:30 on at 105 (low 104, under the lock): sold by the lock.
        val call: (LocalTime) -> Double = { t -> when { t.isBefore(LocalTime.of(9, 25)) -> 100.0; t.isBefore(LocalTime.of(9, 30)) -> 120.0; else -> 105.0 } }
        market(LocalTime.of(9, 30), call)
        at(LocalTime.of(9, 30)); runBlocking { PassedArmsHost.manageOnly() }
        assertTrue("held while the lock is only earned", realClosed().isEmpty())
        market(LocalTime.of(9, 31), call)
        at(LocalTime.of(9, 31)); runBlocking { PassedArmsHost.manageOnly() }
        val x = realClosed().single()
        assertEquals("lock", x.why)
        assertEquals("booked at the minute's open, under the lock", 105.0, x.exit!!, 0.051)
        assertTrue(lock > 105.0)
        assertTrue("nothing at Zerodha (Trade live unset)", kite.placed.isEmpty())
    }

    @Test fun withItOnAFlatTradeIsSoldAfterNinetyMinutesNotSixty() {
        R52StepLockExit.resetForTest(on = true)
        market(LocalTime.of(9, 20))
        tick(LocalTime.of(9, 20))
        assertTrue(realOpen().single().s52)
        // (Flat: R52's own 09:25 exit would have sold it; this exit has none.)
        market(LocalTime.of(10, 21)) { 101.0 }
        at(LocalTime.of(10, 21)); runBlocking { PassedArmsHost.manageOnly() }
        assertTrue("still held at R52's own 60 minutes (and no 09:25 exit)", realClosed().isEmpty())
        market(LocalTime.of(10, 51)) { 101.0 }
        at(LocalTime.of(10, 51)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("time", realClosed().single().why)
    }

    @Test fun anOpenTradeKeepsTheExitItEnteredWith() {
        // Entered with the switch off: R52's own exits (out after 60 minutes) even after the switch goes on. (Up 6%: no 09:25 exit.)
        market(LocalTime.of(9, 20))
        tick(LocalTime.of(9, 20))
        assertFalse(realOpen().single().s52)
        R52StepLockExit.resetForTest(on = true)
        market(LocalTime.of(10, 21)) { 106.0 }
        at(LocalTime.of(10, 21)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("time", realClosed().single().why)
    }

    // ---- live ---------------------------------------------------------------------------------------------------------------------

    @Test fun theLiveCopyBuysOneLotRestsTheStopAndMovesItUpToTheLockOnItsOwnFill() {
        R52StepLockExit.resetForTest(on = true)
        AppSettings.save(AppSettings.load().copy(armLiveLots = 3, maxLotsPerOrder = 5, guardMaxLots = 10))
        ArmLive.testDefaultOff = false
        ArmLive.testSync = true
        runBlocking { ArmLive.setShadow(OovArm.SOURCE, false, pinConfirmed = true, log = false) }
        val sym = "NIFTY26OCT25050CE"
        kite.instruments += FakeKite.Ins(26_000_001, sym, "NIFTY", day.plusDays(7), 25_050.0, "CE", 65)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        File(context.filesDir, "kite_instruments.json").delete()
        runBlocking { Broker.instruments() }
        kite.requests.clear()
        market(LocalTime.of(9, 20))
        tick(LocalTime.of(9, 20))
        val p = realOpen().single()
        assertTrue(p.s52)
        val (buy, stop) = kite.placed
        assertEquals("one lot, whatever the lots setting (3)", "65", buy.form["quantity"])
        assertEquals("SL", stop.form["order_type"]); assertEquals("65", stop.form["quantity"])
        val live = ArmLive.view.value.open.single()
        assertTrue(live.r52Lock)
        assertEquals("-30% of its own fill", com.optionslab.engine.Kite.onTick(live.entry * 0.7, 0.05, com.optionslab.engine.Kite.Side.SELL),
            stop.form["trigger_price"]!!.toDouble(), 1e-9)
        // The paper trade earns its +500 lock: the live stop moves up by the same rupees a unit on the live fill.
        val call: (LocalTime) -> Double = { t -> if (t.isBefore(LocalTime.of(9, 25))) 100.0 else 120.0 }
        market(LocalTime.of(9, 27), call)
        kite.quote("NFO:$sym", 120.0, 119.95, 120.05)
        at(LocalTime.of(9, 27)); runBlocking { PassedArmsHost.manageOnly() }
        runBlocking { ArmLive.watch() }
        val paperLock = R52StepLock.exits(p.qty).rsLock!!.level(p.entry, 121.0)!!
        val now = ArmLive.view.value.open.single()
        val want = com.optionslab.engine.Kite.onTick(now.entry + (paperLock - p.entry), 0.05, com.optionslab.engine.Kite.Side.SELL)
        assertEquals("the SL modified up, never a second exit", want, kite.order(now.stopOrderId!!).trigger, 1e-9)
        assertEquals(live.stopOrderId, now.stopOrderId)
        assertEquals(2, kite.placed.size)
        // The paper lock sells the paper trade; its live copy follows (the Zerodha stop out first), flat at Zerodha.
        market(LocalTime.of(9, 29), { t -> when { t.isBefore(LocalTime.of(9, 25)) -> 100.0; t.isBefore(LocalTime.of(9, 28)) -> 120.0; else -> 105.0 } })
        kite.quote("NFO:$sym", 105.0, 104.95, 105.05)
        at(LocalTime.of(9, 29)); runBlocking { PassedArmsHost.manageOnly() }
        assertEquals("lock", realClosed().single().why)
        runBlocking { ArmLive.watch() }
        assertTrue(ArmLive.view.value.open.isEmpty())
        assertEquals("flat at Zerodha, never short", 0, kite.positions["NFO:$sym:MIS"]?.first ?: 0)
    }

    @Test fun withItOffTheLiveCopyKeepsBosssLotsAndR52sOwnExits() {
        AppSettings.save(AppSettings.load().copy(armLiveLots = 2, maxLotsPerOrder = 5, guardMaxLots = 10))
        ArmLive.testDefaultOff = false
        ArmLive.testSync = true
        runBlocking { ArmLive.setShadow(OovArm.SOURCE, false, pinConfirmed = true, log = false) }
        val sym = "NIFTY26OCT25050CE"
        kite.instruments += FakeKite.Ins(26_000_001, sym, "NIFTY", day.plusDays(7), 25_050.0, "CE", 65)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        File(context.filesDir, "kite_instruments.json").delete()
        runBlocking { Broker.instruments() }
        kite.requests.clear()
        market(LocalTime.of(9, 20))
        tick(LocalTime.of(9, 20))
        assertFalse(realOpen().single().s52)
        assertEquals("Boss's 2 lots, as before", "130", kite.placed.first().form["quantity"])
        assertFalse(ArmLive.view.value.open.single().r52Lock)
    }

    private val sym = "NIFTY26OCT25050CE"

    /** Live, R52 out of shadow, Boss's lots at [lots], the contract listed at Zerodha at 100. */
    private fun goLive(lots: Int = 3) {
        AppSettings.save(AppSettings.load().copy(armLiveLots = lots, maxLotsPerOrder = 5, guardMaxLots = 10))
        ArmLive.testDefaultOff = false
        ArmLive.testSync = true
        runBlocking { ArmLive.setShadow(OovArm.SOURCE, false, pinConfirmed = true, log = false) }
        kite.instruments += FakeKite.Ins(26_000_001, sym, "NIFTY", day.plusDays(7), 25_050.0, "CE", 65)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        File(context.filesDir, "kite_instruments.json").delete()
        runBlocking { Broker.instruments() }
        kite.requests.clear()
    }

    /** Review (1 Dec 2026): a live book damaged and rebuilt from Zerodha keeps the step-lock exit its paper trade entered with. */
    @Test fun aRebuiltLiveCopyKeepsTheStepLockExitOfItsPaperTrade() {
        R52StepLockExit.resetForTest(on = true)
        goLive()
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val live = ArmLive.view.value.open.single()
        assertTrue(live.r52Lock)
        assertTrue("its paper leg says so", ArmLive.paperLegsNow().values.flatten().single { it.key == OovArm.SOURCE }.s52)
        val spec = com.optionslab.engine.orb.LiveMirror.spec(OovArm.SOURCE)!!
        assertTrue("matched by contract", ArmLive.rebuiltR52(spec, sym))
        assertFalse("no confident match: not taken", ArmLive.rebuiltR52(spec, "NIFTY26OCT99999CE"))
        assertFalse("never another arm", ArmLive.rebuiltR52(com.optionslab.engine.orb.LiveMirror.spec(com.optionslab.engine.orb.DonchianArm.SOURCE)!!, sym))
        // Its stop gone at Zerodha and the book damaged: rebuilt from Zerodha's position.
        kite.reject(live.stopOrderId!!, message = "cancelled", status = "CANCELLED")
        val f = File(context.noBackupFilesDir, "arm_live.vault")
        val bytes = f.readBytes(); bytes[bytes.size / 2] = (bytes[bytes.size / 2].toInt() xor 0x5A).toByte(); f.writeBytes(bytes)
        ArmLive.forgetMemoryForTest()
        runBlocking { ArmLive.watch() }
        runBlocking { ArmLive.watch() }
        val rebuilt = (ArmLive.view.value.closed + ArmLive.view.value.open).single { it.ref.startsWith("recovered:") }
        assertTrue("the paper trade's step-lock exit", rebuilt.r52Lock)
    }

    /**
     * Review (1 Dec 2026): a step-lock copy is never detached (its lock and 90-minute exit are its paper trade's): Boss's paper reset or hand
     * close sells it with the paper trade, the lower-risk side.
     */
    @Test fun aStepLockCopyIsNeverDetachedItIsSoldWithItsPaperTrade() {
        R52StepLockExit.resetForTest(on = true)
        goLive()
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val live = ArmLive.view.value.open.single()
        assertTrue(live.r52Lock)
        assertTrue("a hand close never detaches it", ArmLive.detachPaperSymbol(live.paperSymbol!!, "paper row closed by hand").isEmpty())
        // 1 Dec 2026 (R51 V3 review): a paper reset never detaches it, and the confirm words say it is sold with the paper trade.
        assertTrue("the reset leaves no detach note", ArmLive.detachAll("paper reset").isEmpty())
        val w = ArmLive.liveCopyWords(ArmLive.liveCopiesOpen())!!
        assertTrue(w, w.contains("sold at Zerodha with the paper trade") && !w.contains("nothing at Zerodha is sold") && !w.contains("stays open"))
        ArmLive.detach(live.ref, "paper reset by you")
        runBlocking { ArmLive.applyDetached() }
        assertFalse(ArmLive.view.value.open.single().detached)
        ArmLive.closed(live.ref, com.optionslab.engine.orb.LiveMirror.PAPER_CLOSED_ELSEWHERE)
        at(LocalTime.of(9, 22))
        runBlocking { ArmLive.watch() }
        assertTrue("sold with its paper trade", ArmLive.view.value.open.isEmpty())
        assertFalse(ArmLive.view.value.closed.single().detached)
        assertEquals("flat at Zerodha, never short", 0, kite.positions["NFO:$sym:MIS"]?.first ?: 0)
    }

    /** Review (1 Dec 2026): the open-position popup says the exit, labelled. */
    @Test fun thePopupSaysTheStepLockExitLabelled() {
        R52StepLockExit.resetForTest(on = true)
        market(LocalTime.of(9, 20)); tick(LocalTime.of(9, 20))
        val p = realOpen().single()
        val e = PassedArmsHost.exitsOf(p, null)
        assertTrue(e.toString(), e.toString().contains("failed gates, Boss's exception") && e.toString().contains("then up ₹500 a lot a step"))
        assertNull("no target", e.target)
    }
}
