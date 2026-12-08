package com.optionslab.app.data

import com.optionslab.app.ira.Autopilot
import com.optionslab.app.security.SecurePrefs
import com.optionslab.app.testing.AutomationSupport
import com.optionslab.app.testing.FakeKite
import com.optionslab.app.testing.FakeUpstox
import com.optionslab.app.testing.NetworkGuard
import com.optionslab.app.testing.RobolectricTest
import com.optionslab.app.testing.TradeFixtures
import com.optionslab.engine.IST
import com.optionslab.engine.Right
import com.optionslab.engine.Upstox
import com.optionslab.engine.orb.LiqK75
import com.optionslab.engine.orb.LiquidityRules
import com.optionslab.engine.orb.StepTrail
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject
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
 * 1 Dec 2026 (Boss's exception, failed gates): "Liquidity K75: lock 750/250 + options-data gate + score skip, 1 lot" ([LiqK75], [LiqK75Exit]) on
 * Liquidity 15+5's PAPER book, over [StepTrailLiquidityTest]'s synthetic BANKNIFTY day (the 5-minute book's call signal on the 13:00 bar,
 * entered at 13:05 at about 600, lot 30):
 *  - the switch: off by default, on only with the PIN, off one tap, a backup carries only its off, an erase leaves it off, the timeline's Undo;
 *  - with it on, the options read is made before the lock and the gate refuses on it (a high IV: fk_semi30 under the threshold); a failed read
 *    refuses; a refused signal never orders anything and leaves the book free (the research's re-walk);
 *  - a taken signal (the rule's verdict given by [OrbArms.testK75Verdict]: the maths is held to the research in the engine's LiqK75Test) buys
 *    1 lot whatever the lots setting, rests the -80% disaster stop, moves it up by the step lock, never down, and sells at 30 minutes - never
 *    V4 / V5, even with that switch on; its flag survives a restart; the popup and the hand close say it; it is never copied to Zerodha by
 *    the arms' live copies; the pass reads the switch once; the price checks read nothing from the settings vault.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class LiqK75AppTest : RobolectricTest() {
    @get:org.junit.Rule val watchdog = com.optionslab.app.testing.AutomationWatchdog()
    private lateinit var upstox: FakeUpstox
    private lateinit var day: LocalDate
    private val ceKey = "NSE_FO|K75CE"
    private lateinit var expiry: LocalDate
    private val vixKey = "NSE_INDEX|India VIX"

    private fun bar(k: Int): DoubleArray = when {
        k == 20 -> doubleArrayOf(54_050.0, 54_100.0, 54_040.0, 54_060.0)
        k == 26 -> doubleArrayOf(54_040.0, 54_070.0, 54_020.0, 54_030.0)
        k == 45 -> doubleArrayOf(54_020.0, 54_150.0, 54_015.0, 54_140.0)
        k >= 46 -> doubleArrayOf(54_150.0, 54_150.0, 54_145.0, 54_150.0)
        else -> doubleArrayOf(54_000.0, 54_010.0, 53_990.0, 54_000.0)
    }

    private fun feed(t: LocalDateTime): List<Upstox.Bar> = (9 * 60 + 15 until 15 * 60 + 30)
        .map { day.atTime(it / 60, it % 60) }
        .filter { !it.plusMinutes(1).isAfter(t) }
        .map { start ->
            val b = bar((start.hour * 60 + start.minute - (9 * 60 + 15)) / 5)
            Upstox.Bar(start.atZone(IST).toEpochSecond(), b[0], b[1], b[2], b[3], 1000, 0)
        }

    /** A flat minute feed at [px] up to [t] (an option's or India VIX's), with volume and OI. */
    private fun flat(px: Double, t: LocalDateTime, oi: Long = 100_000): List<Upstox.Bar> = (9 * 60 + 15 until 15 * 60 + 30)
        .map { day.atTime(it / 60, it % 60) }
        .filter { !it.plusMinutes(1).isAfter(t) }
        .map { Upstox.Bar(it.atZone(IST).toEpochSecond(), px, px, px, px, 600, oi) }

    /** The options the K75 read asks for: the 13:04 ATM strike 54,100 at a 40% IV (54,100 CE ~1,290, PE ~1,250), its neighbours, India VIX. */
    private fun chainFeed(key: String, t: LocalDateTime): List<Upstox.Bar> = when (key) {
        "NSE_FO|K75C541" -> flat(1_290.0, t)
        "NSE_FO|K75P541" -> flat(1_250.0, t)
        vixKey -> flat(14.0, t)
        "$vixKey|daily" -> (1..25).map { Upstox.Bar(day.minusDays(it.toLong()).atTime(15, 29).atZone(IST).toEpochSecond(), 13.5, 13.5, 13.5, 13.5, 0, 0) }
        else -> flat(600.0, t)
    }

    @Before fun up() {
        upstox = FakeUpstox()
        TradeFixtures.paperSettings()
        AutomationSupport.clearAlerts()
        day = AutomationSupport.tradingDayAt(12, 50).toLocalDate()
        at(LocalTime.of(12, 50))
        expiry = day.plusDays(7)
        AutomationSupport.contracts(context, listOf(
            Upstox.Contract("BANKNIFTY", expiry, 54_000.0, Right.CE, 30, ceKey, "BANKNIFTY-K75-54000CE"),
            Upstox.Contract("BANKNIFTY", expiry, 54_000.0, Right.PE, 30, "NSE_FO|K75P540", "BANKNIFTY-K75-54000PE"),
            Upstox.Contract("BANKNIFTY", expiry, 54_100.0, Right.CE, 30, "NSE_FO|K75C541", "BANKNIFTY-K75-54100CE"),
            Upstox.Contract("BANKNIFTY", expiry, 54_100.0, Right.PE, 30, "NSE_FO|K75P541", "BANKNIFTY-K75-54100PE"),
            Upstox.Contract("BANKNIFTY", expiry, 54_200.0, Right.CE, 30, "NSE_FO|K75C542", "BANKNIFTY-K75-54200CE"),
            Upstox.Contract("BANKNIFTY", expiry, 54_200.0, Right.PE, 30, "NSE_FO|K75P542", "BANKNIFTY-K75-54200PE")))
        upstox.price(ceKey, 600.0)
        OrbArms.testIndexBars = { t -> feed(t) }
        OrbArms.testHistoryBars = { emptyList() }
        OrbArms.testK75Bars = { key, t -> chainFeed(key, t) }
        runBlocking { OrbArms.setLiquidityLots(1, "test") }
        LiqK75Exit.resetForTest(on = false)
        OrbArms.k75ReadsForTest.set(0)
    }

    @After fun down() {
        com.optionslab.ira.ArmExits.clear()
        LiqK75Exit.resetForTest(on = false)
        StepTrailExits.resetForTest(on = false)
        AutomationSupport.realClocks()
        Market.testClock = null
        if (Autopilot.enabled()) Autopilot.resetForTest()
        kotlinx.coroutines.runBlocking { RuleHighs.settleForTest() }; RuleHighs.clear()
        upstox.close()
        assertEquals("no test may reach the internet", emptyList<String>(), NetworkGuard.blocked.toList())
    }

    private fun at(t: LocalTime) {
        val z = day.atTime(t).atZone(IST)
        OrbArms.testNow = z
        Market.testClock = Clock.fixed(z.toInstant(), IST)
    }

    private fun tick(t: LocalTime) { at(t); runBlocking { OrbArms.tick() } }
    private fun passes(from: LocalTime, until: LocalTime) { var t = from; while (!t.isAfter(until)) { tick(t); t = t.plusMinutes(1) } }
    private fun row() = runBlocking { OrbArms.view() }.arms.single { it.arm.source == "liquidity" }
    private fun armPaper() { assertTrue(runBlocking { OrbArms.setArmed("liquidity", true, automatic = true) }.startsWith("Liquidity 15+5 armed on paper")) }

    /** The option at [px]: the paper book's own pass, then the arms' at [t]. */
    private fun priced(px: Double, t: LocalTime) {
        upstox.price(ceKey, px)
        at(t); runBlocking { Paper.tick() }
        tick(t)
    }

    private fun taken() = LiqK75.Verdict(true, 1.0, 0.6, "${LiqK75.DIAG}: taken (test)", LiqK75.Kind.TAKEN)
    private fun refused() = LiqK75.Verdict(false, 0.5, null, "${LiqK75.DIAG}: the options-data gate refused it - fk_semi30 0.5000 under 0.8128", LiqK75.Kind.GATE)

    /** The 13:05 entry with K75 on and its verdict "taken". */
    private fun entered(): OrbArms.Position {
        LiqK75Exit.resetForTest(on = true)
        OrbArms.testK75Verdict = { _, read -> assertTrue("the options read went before the lock", read); taken() }
        armPaper()
        passes(LocalTime.of(13, 0), LocalTime.of(13, 5))
        return row().today.single().also { assertTrue(it.open); assertFalse(it.live) }
    }

    // ---- the switch -----------------------------------------------------------------------------------------------------------------

    @Test fun offByDefaultOnOnlyWithThePinOffOneTapAndKeptAcrossARestart() {
        LiqK75Exit.resetForTest(on = false, loaded = false)
        LiqK75Exit.load()
        assertFalse("off on a fresh phone", LiqK75Exit.isOn())
        assertEquals(LiqK75Exit.PIN_ON, LiqK75Exit.set(true, log = false))
        assertFalse("never on without the PIN", LiqK75Exit.isOn())
        assertTrue(LiqK75Exit.set(true, pinConfirmed = true, log = false).startsWith("On:"))
        assertTrue(LiqK75Exit.isOn())
        SecurePrefs.flush()
        LiqK75Exit.resetForTest(on = false, loaded = false)
        LiqK75Exit.load()
        assertTrue("on read back", LiqK75Exit.isOn())
        assertTrue("off is one tap", LiqK75Exit.set(false, log = false).startsWith("Off:"))
        SecurePrefs.flush()
        LiqK75Exit.resetForTest(on = true, loaded = false)
        LiqK75Exit.load()
        assertFalse("off read back", LiqK75Exit.isOn())
        assertTrue(LiqK75Exit.line().contains("failed gates, Boss's exception"))
        assertFalse("the diagnostics' line has no rupee figure", LiqK75Exit.line().contains("₹"))
        assertFalse("its own keys", LiqK75Exit.K_ON == R72ComboExit.K_ON || LiqK75Exit.K_OFF_CARRIED == R72ComboExit.K_OFF_CARRIED ||
            LiqK75Exit.K_ON == R51V3Exit.K_ON || LiqK75Exit.K_OFF_CARRIED == R51V3Exit.K_OFF_CARRIED)
    }

    @Test fun aBackupCarriesOnlyItsOffAndAnEraseLeavesItOff() {
        assertFalse(com.optionslab.ira.Upkeep.carried(LiqK75Exit.K_ON))
        assertTrue(com.optionslab.ira.Upkeep.carried(LiqK75Exit.K_OFF_CARRIED))
        LiqK75Exit.set(true, pinConfirmed = true, log = false)
        LiqK75Exit.set(false, log = false)
        SecurePrefs.flush()
        assertTrue("an off writes the carried off", SecurePrefs.getBoolean(LiqK75Exit.K_OFF_CARRIED, false))
        SecurePrefs.putAll(mapOf(LiqK75Exit.K_ON to true, LiqK75Exit.K_OFF_CARRIED to true))
        LiqK75Exit.resetForTest(on = true, loaded = false)
        LiqK75Exit.load()
        assertFalse("a carried off wins", LiqK75Exit.isOn())
        LiqK75Exit.resetForTest(on = true)
        assertTrue(LiqK75Exit.holdsForErase())
        LiqK75Exit.wipe()
        assertFalse(LiqK75Exit.isOn()); assertFalse(LiqK75Exit.holdsForErase())
        LiqK75Exit.load()
        assertFalse("a late start read never switches it back on", LiqK75Exit.isOn())
    }

    @Test fun theTimelinesUndoTurnsItOffFreelyAndOnOnlyWithThePin() {
        LiqK75Exit.resetForTest(on = true)
        assertTrue(Autopilot.apply(com.optionslab.ira.AutoChange.liqK75(false), pinConfirmed = false, ownUndo = true) != null)
        assertFalse(LiqK75Exit.isOn())
        assertNull("no PIN: nothing changed", Autopilot.apply(com.optionslab.ira.AutoChange.liqK75(true), pinConfirmed = false, ownUndo = true))
        assertFalse(LiqK75Exit.isOn())
        assertTrue(Autopilot.apply(com.optionslab.ira.AutoChange.liqK75(true), pinConfirmed = true, ownUndo = true) != null)
        assertTrue(LiqK75Exit.isOn())
        assertTrue(LiqK75Exit.line().startsWith(LiqK75.DIAG))
    }

    // ---- the gate and the skip, before the walk --------------------------------------------------------------------------------------

    @Test fun withItOnAHighIvRefusesTheSignalOnTheGateAndNothingIsOrdered() {
        LiqK75Exit.resetForTest(on = true)
        // The research's own maths on this day: the index's 30-minute up semi-volatility (one 0.26% move) over a 40% ATM IV - under 0.8128.
        val c = DoubleArray(375) { 54_000.0 }.also { a -> for (r in 225..229) a[r] = 54_140.0; for (r in 100..104) a[r] = 54_060.0; for (r in 130..134) a[r] = 54_030.0 }
        val iv = listOf(LiqK75.ivPct(1_290.0, true, 54_140.0, 54_100.0, LiqK75.yearsTo(day, 229, expiry)),
            LiqK75.ivPct(1_250.0, false, 54_140.0, 54_100.0, LiqK75.yearsTo(day, 229, expiry))).average()
        val fk = LiqK75.fkSemi30(c, 229, 1, iv)
        assertTrue("fk $fk (IV $iv)", fk.isFinite() && fk < LiqK75.GATE)
        armPaper()
        passes(LocalTime.of(13, 0), LocalTime.of(13, 6))
        val r = row()
        assertTrue("no trade", r.today.isEmpty())
        assertNull("nothing waits for an approval", r.pending)
        assertTrue("no paper order", Paper.state.orders.none { it.symbol.startsWith("BANKNIFTY-K75") })
        assertTrue("its options were read for the signal", OrbArms.k75ReadsForTest.get() > 0)
        assertEquals("one refusal by the gate", listOf(1, 0, 0, 0), LiqK75Exit.countsForTest())
        val said = OrbArms.liquidityDecisions(day).map { it.verdict }
        assertTrue(said.toString(), said.any { it.startsWith("refused: ${LiqK75.DIAG}: the options-data gate refused it") })
        // The book holds nothing: its next bar is decided (the research's re-walk), never "holding".
        passes(LocalTime.of(13, 10), LocalTime.of(13, 11))
        assertTrue(row().status, row().status.contains("BANKNIFTY 5-min: Waiting for a close through a liquidity pool"))
    }

    @Test fun aFailedOptionsReadWaitsInItsFillWindowThenRefusesTheSignal() {
        LiqK75Exit.resetForTest(on = true)
        OrbArms.testK75Bars = { key, t -> if (key.startsWith("NSE_FO|")) throw java.io.IOException("down") else chainFeed(key, t) }
        armPaper()
        passes(LocalTime.of(13, 0), LocalTime.of(13, 6))
        assertTrue(row().today.isEmpty())
        assertTrue("it waits, decided again by the next look: ${row().status}", row().status.contains("waits for its options data"))
        assertEquals("nothing counted while it waits", listOf(0, 0, 0, 0), LiqK75Exit.countsForTest())
        passes(LocalTime.of(13, 7), LocalTime.of(13, 9))
        assertTrue("never bought late", row().today.isEmpty())
        assertEquals("one refusal for the read", listOf(0, 0, 1, 0), LiqK75Exit.countsForTest())
        assertTrue(OrbArms.liquidityDecisions(day).any { it.verdict == "refused: ${OrbArms.K75_LATE}" })
    }

    @Test fun anOptionsFeedThatCatchesUpInItsWindowIsReadAgainAndDecided() {
        LiqK75Exit.resetForTest(on = true)
        // the options' 13:04 minute not in at the 13:05 look: no ATM print at the signal minute yet
        var late = true
        OrbArms.testK75Bars = { key, t -> if (late && key.startsWith("NSE_FO|")) chainFeed(key, t.minusMinutes(1)) else chainFeed(key, t) }
        var seen = 0
        OrbArms.testK75Verdict = { _, read -> seen++; assertTrue(read); taken() }
        armPaper()
        passes(LocalTime.of(13, 0), LocalTime.of(13, 5))
        assertEquals("not decided on a feed behind the index", 0, seen)
        assertTrue(row().status, row().status.contains("waits for its options data"))
        late = false
        tick(LocalTime.of(13, 6))
        assertEquals(1, seen)
        assertTrue(row().today.single().k75)
    }

    /** Review, 1 Dec: an option's minute that lands a few seconds after the index's is asked again within the same pass - decided at 13:05, not 13:06. */
    @Test fun anOptionsMinuteThatLandsSecondsLaterIsDecidedInTheSamePass() {
        LiqK75Exit.resetForTest(on = true)
        OrbArms.k75LaterMsForTest = 5_000L to 10L
        val foCalls = java.util.concurrent.atomic.AtomicInteger()
        // the first ask's six option reads still end at 13:03 (no 13:04 print yet); the next ones have it
        OrbArms.testK75Bars = { key, t ->
            if (key.startsWith("NSE_FO|") && foCalls.getAndIncrement() < 6) chainFeed(key, t.minusMinutes(1)) else chainFeed(key, t)
        }
        var seen = 0
        OrbArms.testK75Verdict = { _, read -> seen++; assertTrue(read); taken() }
        armPaper()
        passes(LocalTime.of(13, 0), LocalTime.of(13, 4))
        assertEquals("no signal, no options read", 0, foCalls.get())
        tick(LocalTime.of(13, 5))
        assertTrue("asked again in the pass: ${foCalls.get()}", foCalls.get() > 6)
        assertEquals("decided once, in the same pass", 1, seen)
        assertTrue(row().today.single().k75)
    }

    /** Review, 1 Dec: switched off while its options reads go, the signal is not decided as K75; the next pass decides it as the switch says. */
    @Test fun switchedOffWhileItsReadsGoItIsNeverDecidedAsK75() {
        LiqK75Exit.resetForTest(on = true)
        OrbArms.testK75Verdict = { _, _ -> taken() }
        OrbArms.testK75Bars = { key, t -> LiqK75Exit.set(false, log = false); chainFeed(key, t) }
        armPaper()
        passes(LocalTime.of(13, 0), LocalTime.of(13, 5))
        assertTrue("nothing decided after Boss's off", row().today.isEmpty())
        assertEquals("nothing counted as K75's", listOf(0, 0, 0, 0), LiqK75Exit.countsForTest())
        tick(LocalTime.of(13, 6))
        val p = row().today.single()
        assertFalse("Liquidity's own entry, within its fill window", p.k75)
        assertEquals(LiquidityRules.stopTrigger(p.entry)!!, p.stopTrigger!!, 1e-9)
    }

    /**
     * Third review, 1 Dec: Boss goes to Paper while the K75 job's reads go - the job reads the account again and decides on paper: its signal
     * (approve mode, cleared for Zerodha) asks for a PAPER approval, never a live one, and nothing can go to Zerodha.
     */
    @Test fun goneToPaperWhileItsReadsGoTheJobDecidesOnPaper() {
        AutomationSupport.liveSettings()
        val books = listOf("liquidity15", "liquidity5")
        fun flags(v: Boolean) = JSONObject().apply { books.forEach { put(it, v) } }
        AutomationSupport.orbState(context, JSONObject().put("armed", flags(true)).put("auto", flags(false)).put("liveOk", flags(true))
            .put("positions", JSONArray()).put("liqLots", 1).put("liqLotsChosen", true))
        LiqK75Exit.resetForTest(on = true)
        OrbArms.testK75Verdict = { _, _ -> taken() }
        OrbArms.testK75Bars = { key, t -> TradeFixtures.paperSettings(); chainFeed(key, t) }
        passes(LocalTime.of(13, 0), LocalTime.of(13, 5))
        val pd = row().pending
        assertNotNull("decided by the job", pd)
        assertTrue(pd!!.k75)
        assertEquals("the account read again: paper, never the pass's Live", false, pd.live)
        assertFalse(OrbArms.liveNow())
    }

    /** Review, 1 Dec: the options read is made only for a signal - a pass with no Liquidity signal reads nothing. */
    @Test fun noSignalNoOptionsRead() {
        LiqK75Exit.resetForTest(on = true)
        armPaper()
        passes(LocalTime.of(12, 50), LocalTime.of(12, 59))
        assertEquals(0, OrbArms.k75ReadsForTest.get())
    }

    /** Review, 1 Dec: the reads took the clock past the signal's fill window - the decision after them uses the fresh clock: refused. */
    @Test fun aReadThatRunsPastTheFillWindowIsRefusedNeverBoughtLate() {
        LiqK75Exit.resetForTest(on = true)
        var seen = 0
        OrbArms.testK75Verdict = { _, _ -> seen++; taken() }
        OrbArms.testK75Bars = { key, t -> at(LocalTime.of(13, 8)); chainFeed(key, t) }
        armPaper()
        passes(LocalTime.of(13, 0), LocalTime.of(13, 5))
        assertTrue("never bought late", row().today.isEmpty())
        assertEquals("never decided past its window", 0, seen)
        assertEquals("one refusal for the read", listOf(0, 0, 1, 0), LiqK75Exit.countsForTest())
        assertTrue(OrbArms.liquidityDecisions(day).any { it.verdict == "refused: ${OrbArms.K75_LATE}" })
    }

    /** Review, 1 Dec: the clock is read again at the decision itself; a taken signal past its window is refused (counted once, as the read). */
    @Test fun aTakenSignalPastItsWindowAtTheDecisionIsRefused() {
        LiqK75Exit.resetForTest(on = true)
        OrbArms.testK75Verdict = { _, _ -> at(LocalTime.of(13, 8)); taken() }
        armPaper()
        passes(LocalTime.of(13, 0), LocalTime.of(13, 5))
        assertTrue(row().today.isEmpty())
        assertTrue("no paper order", Paper.state.orders.none { it.symbol.startsWith("BANKNIFTY-K75") })
        assertEquals(listOf(0, 0, 1, 0), LiqK75Exit.countsForTest())
    }

    /**
     * Review, 1 Dec: R199's candidates never had the index's own expiry day. On it K75 refuses the signal before reading anything - with the app's
     * own expiry choice, the entry would have bought the next series.
     */
    @Test fun onTheIndexsOwnExpiryDayItRefusesWithoutReading() {
        AutomationSupport.contracts(context, listOf(
            Upstox.Contract("BANKNIFTY", day, 54_000.0, Right.CE, 30, "NSE_FO|K75T540C", "BANKNIFTY-K75T-54000CE"),
            Upstox.Contract("BANKNIFTY", day, 54_000.0, Right.PE, 30, "NSE_FO|K75T540P", "BANKNIFTY-K75T-54000PE"),
            Upstox.Contract("BANKNIFTY", expiry, 54_000.0, Right.CE, 30, ceKey, "BANKNIFTY-K75-54000CE"),
            Upstox.Contract("BANKNIFTY", expiry, 54_000.0, Right.PE, 30, "NSE_FO|K75P540", "BANKNIFTY-K75-54000PE")))
        assertEquals("the app's own choice on its expiry day: the next series", expiry,
            com.optionslab.engine.orb.OrbRules.expiryAfter(day, listOf(day, expiry)))
        LiqK75Exit.resetForTest(on = true)
        var seen = 0
        OrbArms.testK75Verdict = { _, _ -> seen++; taken() }
        armPaper()
        passes(LocalTime.of(13, 0), LocalTime.of(13, 6))
        assertTrue(row().today.isEmpty())
        assertEquals(0, seen)
        assertEquals("nothing read", 0, OrbArms.k75ReadsForTest.get())
        assertEquals(1, LiqK75Exit.dayForTest())
        assertTrue(OrbArms.liquidityDecisions(day).any { it.verdict == "refused: ${LiqK75.EXPIRY_DAY}" })
    }

    /** Review, 1 Dec: a session already missing more than 75 of its index minutes by the signal can no longer reach R199's 300: refused. */
    @Test fun aSessionThatCanNoLongerReach300MinutesIsRefused() {
        fun minutes(from: Int) = (from..229).map { r ->
            val s = day.atTime(9, 15).plusMinutes(r.toLong()); com.optionslab.engine.orb.Bar(s, 1.0, 1.0, 1.0, 1.0)
        }
        val last = com.optionslab.engine.orb.Bar(day.atTime(13, 0), 1.0, 1.0, 1.0, 1.0)
        assertNull("75 missing: it may still reach 300", OrbArms.k75DayRefusal("BANKNIFTY", day, minutes(75), last, 5))
        assertEquals("76 missing", LiqK75.SHORT_SESSION, OrbArms.k75DayRefusal("BANKNIFTY", day, minutes(76), last, 5))
        // an earlier session's minutes never count for today
        val yesterday = (0..100).map { r -> com.optionslab.engine.orb.Bar(day.minusDays(1).atTime(9, 15).plusMinutes(r.toLong()), 1.0, 1.0, 1.0, 1.0) }
        assertEquals(LiqK75.SHORT_SESSION, OrbArms.k75DayRefusal("BANKNIFTY", day, yesterday + minutes(76), last, 5))
        assertEquals("the expiry day first", LiqK75.EXPIRY_DAY, OrbArms.k75DayRefusal("BANKNIFTY", expiry, minutes(0).map { it.copy(start = it.start.plusDays(7)) },
            last.copy(start = last.start.plusDays(7)), 5))
    }

    @Test fun aRefusedSignalByTheScoreIsCountedAsTheSkip() {
        LiqK75Exit.resetForTest(on = true)
        OrbArms.testK75Verdict = { _, _ -> LiqK75.Verdict(false, 1.0, 0.2, "${LiqK75.DIAG}: the score skip refused it - score 0.2000 under 0.3712", LiqK75.Kind.SKIP) }
        armPaper()
        passes(LocalTime.of(13, 0), LocalTime.of(13, 6))
        assertTrue(row().today.isEmpty())
        assertEquals(listOf(0, 1, 0, 0), LiqK75Exit.countsForTest())
    }

    @Test fun withItOffNothingIsReadAndTheEntryIsAsBefore() {
        OrbArms.testK75Verdict = { _, _ -> refused() }
        armPaper()
        passes(LocalTime.of(13, 0), LocalTime.of(13, 5))
        val p = row().today.single()
        assertFalse(p.k75)
        assertEquals("its own -15%", LiquidityRules.stopTrigger(p.entry)!!, p.stopTrigger!!, 1e-9)
        assertEquals("no options read with it off", 0, OrbArms.k75ReadsForTest.get())
        assertEquals(listOf(0, 0, 0, 0), LiqK75Exit.countsForTest())
    }

    @Test fun thePassReadsTheSwitchOnce() {
        LiqK75Exit.resetForTest(on = true)
        armPaper()
        val before = LiqK75Exit.passReads.get()
        tick(LocalTime.of(13, 5))
        assertEquals("one read for the pass, whatever the books", 1, LiqK75Exit.passReads.get() - before)
    }

    // ---- a taken signal: 1 lot, the disaster stop, the step lock, 30 minutes ---------------------------------------------------------

    @Test fun aTakenSignalBuysOneLotWithTheDisasterStopAndNoV4V5() {
        StepTrailExits.resetForTest(on = true)
        assertTrue(runBlocking { OrbArms.setLiquidityLots(2, "test") }.startsWith("Liquidity 15+5 now buys 2 lots"))
        val p = entered()
        assertTrue(p.k75)
        assertFalse("never V4 / V5 on a K75 trade", p.fixed)
        assertFalse(p.lock)
        assertNull(p.trail); assertNull(p.be)
        assertEquals("1 lot whatever the lots setting", 30, p.qty)
        assertEquals(LiqK75.disasterStop(p.entry)!!, p.stopTrigger!!, 1e-9)
        val stop = Paper.state.orders.single { it.action == "SELL" }
        assertEquals(p.stopOrderId, stop.orderId)
        assertEquals(30, stop.quantity)
        assertEquals(LiqK75.disasterStop(p.entry)!!, stop.triggerPrice!!.toDouble(), 1e-9)
        assertTrue(p.ownExits)
        assertTrue(p.ownExitsLabel!!.contains(LiqK75.LABEL))
        assertEquals(listOf(0, 0, 0, 1), LiqK75Exit.countsForTest())
        // The popup says the rule.
        val exits = com.optionslab.ira.ArmExits.line(false, p.symbol)!!
        assertTrue(exits, exits.contains(LiqK75.LABEL) && !exits.contains("20-minute check") && !exits.contains("target on the index"))
        // Never handed to the arms' live copies (Liquidity's live trade is its own, never a copy).
        assertTrue(ArmLive.view.value.open.none { it.symbol == p.symbol })
    }

    @Test fun theStepLockMovesTheStopUpNeverDownAndSellsThereAsTheLock() {
        val p = entered()
        val first = LiqK75.firstTrigger(p.entry, 30)
        priced(first - 0.05, LocalTime.of(13, 6))
        assertEquals("not yet", LiqK75.disasterStop(p.entry)!!, row().today.single().stopTrigger!!, 1e-9)
        priced(first + 0.05, LocalTime.of(13, 7))
        val l1 = LiqK75.lockLevel(p.entry, first + 0.05, 30)!!
        assertEquals("+₹500 a lot locked", l1, row().today.single().stopTrigger!!, 1e-9)
        assertEquals("the resting stop moved, never a second one", 1, Paper.state.orders.count { it.action == "SELL" })
        priced(p.entry + 20.0, LocalTime.of(13, 8))                // a dip that stays above it
        assertEquals("never down", l1, row().today.single().stopTrigger!!, 1e-9)
        priced(p.entry + 1_010.0 / 30, LocalTime.of(13, 9))
        val l2 = LiqK75.lockLevel(p.entry, p.entry + 1_010.0 / 30, 30)!!
        assertTrue("+₹1,000 a lot locks +₹750: $l2", l2 > l1)
        assertEquals(l2, row().today.single().stopTrigger!!, 1e-9)
        priced(l2 - 0.5, LocalTime.of(13, 10))
        val closed = row().today.single()
        assertFalse(closed.open)
        assertEquals(LiqK75.WHY_LOCK, closed.why)
    }

    @Test fun aFlatTradeIsSoldAtThirtyMinutesNotTwenty() {
        val p = entered()
        passes(LocalTime.of(13, 6), LocalTime.of(13, 26))
        assertTrue("held past Liquidity's 20 minutes", row().today.single().open)
        passes(LocalTime.of(13, 27), LocalTime.of(13, 34))
        assertTrue(row().today.single().open)
        tick(LocalTime.of(13, 35))
        val closed = row().today.single()
        assertFalse("out at the close of its 30th minute", closed.open)
        assertEquals(LiqK75.WHY_TIME, closed.why)
        assertEquals(p.entryTime.toLocalDate().atTime(13, 35), LiqK75.timeDueAt(p.entryTime))
    }

    /** Review, 1 Dec: its 30-minute exit reads no index candles - a dead index feed never holds it (the 15-second look sells it). */
    @Test fun theThirtyMinuteExitNeedsNoIndexRead() {
        entered()
        val asked = java.util.concurrent.atomic.AtomicInteger()
        OrbArms.testIndexBars = { asked.incrementAndGet(); throw java.io.IOException("index feed down") }
        at(LocalTime.of(13, 35))
        runBlocking { OrbArms.priceCheckOnly() }
        val closed = row().today.single()
        assertFalse("out at its 30th minute with the index feed down (asked ${asked.get()} times)", closed.open)
        assertEquals(LiqK75.WHY_TIME, closed.why)
    }

    @Test fun theDisasterStopsFillIsBookedAsSuch() {
        val p = entered()
        priced(LiqK75.disasterStop(p.entry)!! - 0.5, LocalTime.of(13, 7))
        val closed = row().today.single()
        assertFalse(closed.open)
        assertEquals(LiqK75.WHY_STOP, closed.why)
    }

    @Test fun theFlagSurvivesARestartAndASwitchOffAndTheOpenTradeKeepsItsExit() {
        val p = entered()
        priced(LiqK75.firstTrigger(p.entry, 30) + 0.05, LocalTime.of(13, 7))
        val l1 = row().today.single().stopTrigger!!
        assertTrue(LiqK75Exit.set(false, log = false).startsWith("Off:"))
        AutomationSupport.reloadFromDisk(OrbArms)
        val back = row().today.single()
        assertTrue("an open trade keeps the rule it entered with", back.k75)
        assertEquals("never back down after a restart", l1, back.stopTrigger!!, 1e-9)
        priced(l1 - 0.5, LocalTime.of(13, 8))
        assertEquals(LiqK75.WHY_LOCK, row().today.single().why)
    }

    @Test fun aHandCloseIsSaidAsBosssAndTheTradeKeepsItsLabel() {
        val p = entered()
        // Boss closes the paper position in Trade: the arm books it as closed by him (never its own rule's exit).
        at(LocalTime.of(13, 7))
        assertTrue(runBlocking { Paper.close(p.symbol, "MIS") }.ok)
        tick(LocalTime.of(13, 7))
        val closed = row().today.single()
        assertFalse(closed.open)
        assertEquals("closed_by_you", closed.why)
        assertTrue("still labelled with the rule it ran on", closed.ownExitsLabel!!.contains(LiqK75.LABEL))
        // Its own exits are said as its own, never as Liquidity's or V5's.
        assertEquals("K75 step lock", com.optionslab.ira.LiquidityNotice.short(LiqK75.WHY_LOCK))
        assertEquals("K75 30-minute exit", com.optionslab.ira.LiquidityNotice.short(LiqK75.WHY_TIME))
        assertEquals("closed by you", com.optionslab.ira.LiquidityNotice.short("closed_by_you"))
    }

    /**
     * CLAUDE.md: nothing on the order or tick path touches the settings vault. With K75 on and its trade open, the switch's read
     * ([LiqK75Exit.isOn] / [LiqK75Exit.forPass]: memory) and the price checks read nothing from the vault.
     */
    @Test fun itsSwitchAndThePriceChecksReadNothingFromTheSettingsVault() {
        val p = entered()
        val held = p.copy(peak = p.entry + 30.0)
        SecurePrefs.readsForTest.set(0)
        SecurePrefs.countedThread = Thread.currentThread()
        try {
            repeat(50) {
                LiqK75Exit.isOn(); LiqK75Exit.forPass()
                // the K75 trade's stop, its reason and its words on each look: pure maths and memory
                OrbArms.fixedStopOf(held); OrbArms.fixedWhy(held); OrbArms.ruleWhy(held)
            }
        } finally { SecurePrefs.countedThread = null }
        assertEquals("settings reads on the tick path with K75 on", 0L, SecurePrefs.readsForTest.get())
    }

    // ---- approve mode -------------------------------------------------------------------------------------------------------------

    @Test fun inApproveModeTheNoticeSaysTheRuleAppliesAndTheSignalKeepsItsFlag() {
        AutomationSupport.liveSettings()
        val books = listOf("liquidity15", "liquidity5")
        fun flags(v: Boolean) = JSONObject().apply { books.forEach { put(it, v) } }
        AutomationSupport.orbState(context, JSONObject().put("armed", flags(true)).put("auto", flags(false)).put("liveOk", flags(true))
            .put("positions", JSONArray()).put("liqLots", 2).put("liqLotsChosen", true))
        LiqK75Exit.resetForTest(on = true)
        OrbArms.testK75Verdict = { _, _ -> taken() }
        passes(LocalTime.of(13, 0), LocalTime.of(13, 5))
        val pd = row().pending
        assertNotNull(pd)
        assertTrue("the signal keeps K75's verdict for its approval", pd!!.k75)
        AutomationSupport.reloadFromDisk(OrbArms)
        assertTrue("kept across a restart", row().pending!!.k75)
        val words = OrbArms.approvalText("BANKNIFTY", 5, day.atTime(13, 0), 1, true, "1 lot", day.atTime(13, 10), cheaperOn = false, k75 = true)
        assertTrue(words, words.contains(OrbArms.K75_ON_APPROVAL) && words.contains("1 lot"))
        assertFalse(OrbArms.approvalText("BANKNIFTY", 5, day.atTime(13, 0), 1, true, "2 lots", day.atTime(13, 10), cheaperOn = false).contains("K75"))
        // Home's approval card says the same: 1 lot (not the setting's 2) and K75's exit
        val card = com.optionslab.app.ui.screens.approvalLine(pd, 2, true, k75On = true)
        assertTrue(card, card.contains("1 lot") && !card.contains("2 lots") && card.contains(OrbArms.K75_ON_APPROVAL) &&
            card.contains("−80% disaster stop") && card.contains("+₹750") && card.contains("30 minutes"))
        val off = com.optionslab.app.ui.screens.approvalLine(pd, 2, true, k75On = false)
        assertTrue(off, off.contains("1 lot") && off.contains("switched off") && off.contains("Liquidity's own exits"))
        val plain = com.optionslab.app.ui.screens.approvalLine(pd.copy(k75 = false), 2, true, k75On = true)
        assertTrue(plain, plain.contains("2 lots") && !plain.contains("K75"))
        val unread = com.optionslab.app.ui.screens.approvalLine(pd, 2, true, k75On = null)
        assertTrue(unread, unread.contains("1 lot") && unread.contains("still being read"))
    }
}

/**
 * 1 Dec 2026 (Boss's exception): Liquidity K75 LIVE against the fake Kite ([StepTrailLiquidityLiveTest]'s set-up: an approved entry at 600,
 * lot 30): with Liquidity's lots at 2 it buys 1 lot, rests the -80% disaster stop at Zerodha (120.00) from the entry, MODIFIES that same order
 * up to the step lock (never down, never a second stop) and Zerodha's fill there is the lock's exit; at 30 minutes it sells at market; a
 * restart keeps its flag; no V4 / V5 even with that switch on.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class LiqK75LiveTest : RobolectricTest() {
    @get:org.junit.Rule val watchdog = com.optionslab.app.testing.AutomationWatchdog()
    private lateinit var kite: FakeKite
    private val sym = "BANKNIFTY26OCT52000CE"
    private val expiry = AutomationSupport.expiryAfter(7)
    private lateinit var now: LocalDateTime

    @Before fun up() {
        kite = FakeKite()
        kite.login()
        AutomationSupport.liveSettings()
        AutomationSupport.security(compromised = false)
        AutomationSupport.clearAlerts()
        kite.instruments += FakeKite.Ins(22_000_001, sym, "BANKNIFTY", expiry, 52_000.0, "CE", 30)
        kite.instruments += FakeKite.Ins(22_000_002, "BANKNIFTY26OCT52000PE", "BANKNIFTY", expiry, 52_000.0, "PE", 30)
        kite.quote("NFO:$sym", 600.0, 599.95, 600.05)
        runBlocking { Broker.instruments() }
        AutomationSupport.contracts(context, listOf(
            Upstox.Contract("BANKNIFTY", expiry, 52_000.0, Right.CE, 30, "NSE_FO|K75LIVECE", "BANKNIFTY-K75LIVE-52000CE"),
            Upstox.Contract("BANKNIFTY", expiry, 52_000.0, Right.PE, 30, "NSE_FO|K75LIVEPE", "BANKNIFTY-K75LIVE-52000PE")))
        kite.requests.clear()
        val t = AutomationSupport.earlierToday()
        OrbArms.testNow = t
        now = t.toLocalDateTime().withNano(0)
        OrbArms.testIndexBars = { emptyList() }
        OrbArms.testHistoryBars = { emptyList() }
    }

    @After fun down() {
        StepTrailExits.resetForTest(on = false)
        LiqK75Exit.resetForTest(on = false)
        KiteStream.resetForTest()
        kotlinx.coroutines.runBlocking { RuleHighs.settleForTest() }; RuleHighs.clear()
        AutomationSupport.realClocks()
        kite.close()
        assertEquals("no test may reach the internet", emptyList<String>(), NetworkGuard.blocked.toList())
    }

    /** Both books armed in Live in approve mode, the 5-minute book's signal waiting with K75's verdict ([k75]), at [lots] lots. */
    private fun state(lots: Int, k75: Boolean = true, barAgo: Long = 1) {
        val books = listOf("liquidity15", "liquidity5")
        fun flags(v: Boolean) = JSONObject().apply { books.forEach { put(it, v) } }
        val bar = maxOf(now.minusMinutes(barAgo), now.toLocalDate().atStartOfDay())
        AutomationSupport.orbState(context, JSONObject()
            .put("armed", flags(true)).put("auto", flags(false)).put("liveOk", flags(true))
            .put("positions", JSONArray())
            .put("pending", JSONObject().put("liquidity5", JSONObject().put("right", "CE").put("bar", bar.toString())
                .put("expires", now.plusMinutes(9).toString()).put("strike", 52_000).put("level", 52_050.0).put("k75", k75)))
            .put("liqLots", lots).put("liqLotsChosen", true))
    }

    private fun row() = runBlocking { OrbArms.view() }.arms.single { it.arm.source == "liquidity" }
    private val marketSells: List<FakeKite.Req> get() = kite.placed.filter { it.form["transaction_type"] == "SELL" && it.form["order_type"] == "MARKET" }
    private val modifies: List<FakeKite.Req> get() = kite.requests.filter { it.method == "PUT" && it.path.startsWith("/orders/regular/") }
    private fun quoted(px: Double) { kite.quote("NFO:$sym", px, px - 0.05, px + 0.05); runBlocking { OrbArms.priceCheckOnly() } }

    private fun approved(lots: Int = 2): OrbArms.Position {
        StepTrailExits.resetForTest(on = true)
        LiqK75Exit.resetForTest(on = true)
        state(lots)
        assertEquals("Entered at Zerodha (live).", runBlocking { OrbArms.approve("liquidity", pinConfirmed = true) })
        return row().open!!
    }

    @Test fun itBuysOneLotAndRestsTheDisasterStopAtZerodha() {
        val p = approved(2)
        assertTrue(p.live); assertTrue(p.k75)
        assertFalse("no V4 / V5 beside it", p.fixed)
        assertEquals("1 lot, not the setting's 2", 30, p.qty)
        assertEquals("30", kite.placed.first { it.form["transaction_type"] == "BUY" }.form["quantity"])
        val stop = kite.placed.last { it.form["order_type"] == "SL" }
        val keys = setOf("transaction_type", "order_type", "quantity", "trigger_price")
        assertEquals(mapOf("transaction_type" to "SELL", "order_type" to "SL", "quantity" to "30",
            "trigger_price" to String.format(java.util.Locale.ENGLISH, "%.2f", LiqK75.disasterStop(p.entry)!!)), stop.form.filterKeys { it in keys })
        assertEquals(LiqK75.disasterStop(p.entry)!!, p.stopTrigger!!, 1e-9)
    }

    @Test fun theStepLockModifiesTheSameStopUpNeverDownAndZerodhasFillThereIsTheLock() {
        val p = approved(2)
        val id = p.stopOrderId!!
        val first = LiqK75.firstTrigger(p.entry, 30)
        quoted(first - 0.05)
        assertTrue("not yet", modifies.isEmpty())
        quoted(first + 0.05)
        val l1 = LiqK75.lockLevel(p.entry, first + 0.05, 30)!!
        assertEquals(1, modifies.size)
        assertEquals("/orders/regular/$id", modifies.single().path)
        assertEquals(l1, kite.order(id).trigger, 1e-9)
        assertEquals(l1, row().open!!.stopTrigger!!, 1e-9)
        quoted(p.entry + 20.0)                                       // a dip that stays above it
        assertEquals("never down", 1, modifies.size)
        assertEquals("the same order, moved (never a second stop)", 1, kite.placed.count { it.form["order_type"] == "SL" })
        kite.trigger(id, l1 - 0.5)
        runBlocking { OrbArms.priceCheckOnly() }
        assertEquals(LiqK75.WHY_LOCK, row().today.single().why)
        assertTrue(marketSells.isEmpty())
    }

    @Test fun atThirtyMinutesItSellsAtMarket() {
        val p = approved(2)
        OrbArms.testNow = LiqK75.timeDueAt(p.entryTime).minusSeconds(1).atZone(com.optionslab.engine.IST)
        runBlocking { OrbArms.priceCheckOnly() }
        assertTrue("not before", marketSells.isEmpty())
        OrbArms.testNow = LiqK75.timeDueAt(p.entryTime).atZone(com.optionslab.engine.IST)
        runBlocking { OrbArms.priceCheckOnly() }
        assertEquals(1, marketSells.size)
        assertEquals("30", marketSells.single().form["quantity"])
        assertEquals(LiqK75.WHY_TIME, row().today.single().why)
    }

    @Test fun aRestartKeepsTheFlagAndTheLock() {
        val p = approved(2)
        quoted(LiqK75.firstTrigger(p.entry, 30) + 0.05)
        val l1 = row().open!!.stopTrigger!!
        AutomationSupport.reloadFromDisk(OrbArms)
        val back = row().open!!
        assertTrue(back.k75); assertFalse(back.fixed)
        assertEquals(l1, back.stopTrigger!!, 1e-9)
    }

    @Test fun withoutItsVerdictTheApprovalTakesLiquiditysOwnRules() {
        StepTrailExits.resetForTest(on = true)
        // (Never the reverse: a signal judged with the switch off stays Liquidity's own, even with the switch on at the approval.)
        LiqK75Exit.resetForTest(on = true)
        state(1, k75 = false)
        assertEquals("Entered at Zerodha (live).", runBlocking { OrbArms.approve("liquidity", pinConfirmed = true) })
        val p = row().open!!
        assertFalse(p.k75); assertTrue(p.fixed)
        assertEquals(LiquidityRules.stopTrigger(p.entry)!!, p.stopTrigger!!, 1e-9)
        assertTrue(StepTrail.covers("liquidity5"))
    }

    /** Review, 1 Dec: switched off before Boss approves, a K75 signal takes Liquidity's own exits (lower risk) - still 1 lot, as its notice said. */
    @Test fun switchedOffBeforeTheApprovalItTakesLiquiditysOwnExitsStillOneLot() {
        StepTrailExits.resetForTest(on = true)
        LiqK75Exit.resetForTest(on = false)
        state(2, k75 = true)
        assertEquals("Entered at Zerodha (live).", runBlocking { OrbArms.approve("liquidity", pinConfirmed = true) })
        val p = row().open!!
        assertFalse("not K75 once switched off", p.k75)
        assertEquals("still 1 lot, as the notice said", 30, p.qty)
        assertEquals("30", kite.placed.first { it.form["transaction_type"] == "BUY" }.form["quantity"])
        assertEquals("Liquidity's own stop", LiquidityRules.stopTrigger(p.entry)!!, p.stopTrigger!!, 1e-9)
    }

    /** Third review, 1 Dec: a K75 live entry whose fill window has passed by the time its order would go is refused at the order door. */
    @Test fun aK75EntryPastItsWindowAtTheOrderDoorIsRefused() {
        org.junit.Assume.assumeTrue("needs a signal bar 8 minutes back today", now.toLocalTime().isAfter(java.time.LocalTime.of(0, 9)))
        StepTrailExits.resetForTest(on = true)
        LiqK75Exit.resetForTest(on = true)
        state(1, k75 = true, barAgo = 8)                    // the 5-minute bar closed 3 minutes ago: past its close + 2
        val said = runBlocking { OrbArms.approve("liquidity", pinConfirmed = true) }
        assertTrue("nothing bought: $said", kite.placed.none { it.form["transaction_type"] == "BUY" })
        assertNull(row().open)
    }

    /** Review, 1 Dec: right after a start, before K75's switch is read, a K75 signal's approval waits - never entered on a guess. */
    @Test fun anApprovalBeforeTheSwitchIsReadWaits() {
        StepTrailExits.resetForTest(on = true)
        LiqK75Exit.resetForTest(on = true, loaded = false)
        state(2, k75 = true)
        val said = runBlocking { OrbArms.approve("liquidity", pinConfirmed = true) }
        assertTrue(said, said.contains("still being read"))
        assertTrue("nothing bought", kite.placed.none { it.form["transaction_type"] == "BUY" })
        assertNotNull("the signal keeps waiting", row().pending)
        LiqK75Exit.resetForTest(on = true)
        assertEquals("Entered at Zerodha (live).", runBlocking { OrbArms.approve("liquidity", pinConfirmed = true) })
        assertTrue(row().open!!.k75)
    }

    /**
     * Review, 1 Dec (CLAUDE.md, the R51 / R72 checked best): one stray stream print far above a sane book never arms the step lock at Zerodha;
     * a real trade at the lock's level does.
     */
    @Test fun oneStrayHighPrintDoesNotArmTheLock() {
        val p = approved(2)
        val first = LiqK75.firstTrigger(p.entry, 30)
        val entrySec = p.entryTime.withSecond(0).withNano(0).atZone(com.optionslab.engine.IST).toEpochSecond()
        fun fed(last: Double, bid: Double, ask: Double, tradedAt: Long) = KiteStream.feedForTest(listOf(com.optionslab.engine.KiteTicks.Tick(22_000_001L,
            last, bid = bid, ask = ask, exchangeTime = System.currentTimeMillis() / 1000, bidQty = 30, askQty = 30, lastTradeTime = tradedAt)))
        // a print 20% over a book that sits at the fill, traded after the entry minute: far outside the book - not the price now
        fed(p.entry * 1.2, p.entry - 0.05, p.entry + 0.05, entrySec + 120)
        runBlocking { OrbArms.priceCheckOnly() }
        assertTrue("no lock armed by one stray print", modifies.isEmpty())
        assertTrue("its best never took the stray print", (row().open!!.peak ?: p.entry) < first)
        assertEquals(LiqK75.disasterStop(p.entry)!!, row().open!!.stopTrigger!!, 1e-9)
        // a real trade inside its book at the lock's level: armed
        fed(first + 0.05, first, first + 0.10, entrySec + 180)
        runBlocking { OrbArms.priceCheckOnly() }
        assertEquals(1, modifies.size)
        assertEquals(LiqK75.lockLevel(p.entry, first + 0.05, 30)!!, row().open!!.stopTrigger!!, 1e-9)
    }
}
