package com.optionslab.app.data

import com.optionslab.app.testing.AutomationSupport
import com.optionslab.app.testing.FakeUpstox
import com.optionslab.app.testing.NetworkGuard
import com.optionslab.app.testing.RobolectricTest
import com.optionslab.app.testing.TradeFixtures
import com.optionslab.engine.IST
import com.optionslab.engine.Right
import com.optionslab.engine.Upstox
import com.optionslab.engine.orb.Bar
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
import java.io.File
import java.time.Clock
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime

/**
 * 29 Nov 2026 (R195, PR 19): the opposing-wick filter ([WickAbsorptionGate]) on Liquidity 15+5's entry, over [LiquidityFreshBarTest]'s
 * synthetic BANKNIFTY day with one change: the 13:00 5-minute signal candle reaches 54,230 before closing at 54,140, so its upper wick
 * (90 of a 215-point range, 42%) is against the call it buys - an absorbed candle.
 *
 *  - Shadow (the default): paper enters and a live signal is asked for exactly as before; the candle is logged and counted.
 *  - The switch on: paper still enters (it is never skipped); a LIVE signal is not asked for.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class WickAbsorptionLiquidityTest : RobolectricTest() {
    @get:org.junit.Rule val watchdog = com.optionslab.app.testing.AutomationWatchdog()
    private lateinit var upstox: FakeUpstox
    private lateinit var day: LocalDate
    private val ceKey = "NSE_FO|WICKCE"
    /** Minutes the index feed does not have (yet). */
    private val missing = HashSet<LocalTime>()
    private lateinit var contracts: List<Upstox.Contract>

    private fun bar(k: Int): DoubleArray = when {
        k == 20 -> doubleArrayOf(54_050.0, 54_100.0, 54_040.0, 54_060.0)
        k == 26 -> doubleArrayOf(54_040.0, 54_070.0, 54_020.0, 54_030.0)
        k == 45 -> doubleArrayOf(54_020.0, 54_230.0, 54_015.0, 54_140.0)    // a 42% upper wick against the call
        k >= 46 -> doubleArrayOf(54_150.0, 54_150.0, 54_145.0, 54_150.0)
        else -> doubleArrayOf(54_000.0, 54_010.0, 53_990.0, 54_000.0)
    }

    private fun feed(t: LocalDateTime): List<Upstox.Bar> = (9 * 60 + 15 until 15 * 60 + 30)
        .map { day.atTime(it / 60, it % 60) }
        .filter { !it.plusMinutes(1).isAfter(t) && it.toLocalTime() !in missing }
        .map { start ->
            val b = bar((start.hour * 60 + start.minute - (9 * 60 + 15)) / 5)
            Upstox.Bar(start.atZone(IST).toEpochSecond(), b[0], b[1], b[2], b[3], 1000, 0)
        }

    @Before fun up() {
        upstox = FakeUpstox()
        TradeFixtures.paperSettings()
        AutomationSupport.clearAlerts()
        day = AutomationSupport.tradingDayAt(12, 50).toLocalDate()
        at(LocalTime.of(12, 50))
        val expiry = day.plusDays(7)
        contracts = listOf(
            Upstox.Contract("BANKNIFTY", expiry, 54_000.0, Right.CE, 30, ceKey, "BANKNIFTY-WICK-54000CE"),
            Upstox.Contract("BANKNIFTY", expiry, 54_200.0, Right.PE, 30, "NSE_FO|WICKPE", "BANKNIFTY-WICK-54200PE"),
            Upstox.Contract("BANKNIFTY", expiry, 54_000.0, Right.PE, 30, "NSE_FO|WICKPE0", "BANKNIFTY-WICK-54000PE"))
        AutomationSupport.contracts(context, contracts)
        upstox.price(ceKey, 300.0)
        OrbArms.testIndexBars = { t -> feed(t) }
        OrbArms.testHistoryBars = { emptyList() }
        runBlocking { OrbArms.setLiquidityLots(1, "test") }
    }

    @After fun down() {
        com.optionslab.ira.ArmExits.clear()
        WickAbsorptionGate.resetForTest()
        LiquidityFreshBar.resetForTest()
        AutomationSupport.realClocks()
        Market.testClock = null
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
    private fun diagHas(t: String): Boolean {
        val end = System.currentTimeMillis() + 10_000
        while (Diag.lines().none { it.contains(t) } && System.currentTimeMillis() < end) Thread.sleep(20)
        return Diag.lines().any { it.contains(t) }
    }

    /** Both books armed in Live in approve mode, cleared for Zerodha by Boss's switch: a signal asks for its LIVE approval. */
    private fun liveApproveMode() {
        AutomationSupport.liveSettings()
        val books = listOf("liquidity15", "liquidity5")
        fun flags(v: Boolean) = JSONObject().apply { books.forEach { put(it, v) } }
        AutomationSupport.orbState(context, JSONObject().put("armed", flags(true)).put("auto", flags(false)).put("liveOk", flags(true))
            .put("positions", JSONArray()).put("liqLots", 1).put("liqLotsChosen", true))
    }

    @Test fun theSignalCandleIsAbsorbed() {
        val c = Bar(day.atTime(13, 0), 54_020.0, 54_230.0, 54_015.0, 54_140.0)
        assertFalse(com.optionslab.engine.orb.LiquidityRules.passesAbsorptionGate(c, +1))
    }

    @Test fun inShadowAPaperEntryOnAnAbsorbedCandleGoesAsBeforeAndIsLogged() {
        armPaper()
        passes(LocalTime.of(12, 50), LocalTime.of(13, 6))
        val p = row().today.single()
        assertEquals(day.atTime(13, 0), p.signalBar)
        assertFalse(p.live)
        assertEquals(1, WickAbsorptionGate.view.value.wouldSkipToday)
        assertTrue(diagHas(WickAbsorptionGate.WOULD + " - paper: entered as before"))
    }

    @Test fun withTheSwitchOnPaperIsStillNeverSkipped() {
        WickAbsorptionGate.set(true)
        armPaper()
        passes(LocalTime.of(12, 50), LocalTime.of(13, 6))
        assertEquals(day.atTime(13, 0), row().today.single().signalBar)
        assertEquals(0, WickAbsorptionGate.view.value.skippedToday)
    }

    @Test fun inShadowALiveSignalOnAnAbsorbedCandleIsAskedForAsBefore() {
        liveApproveMode()
        passes(LocalTime.of(12, 50), LocalTime.of(13, 6))
        val pd = row().pending
        assertNotNull("asked for as before", pd)
        assertEquals(true, pd!!.live)
        assertEquals(day.atTime(13, 0), pd.signalBar)
        assertTrue(diagHas(WickAbsorptionGate.WOULD + " - shadow: the live entry goes as before"))
    }

    @Test fun withTheSwitchOnALiveSignalOnAnAbsorbedCandleIsNotAskedFor() {
        WickAbsorptionGate.set(true)
        liveApproveMode()
        passes(LocalTime.of(12, 50), LocalTime.of(13, 6))
        assertNull("not asked for", row().pending)
        assertTrue(diagHas("13:00 bar: live entry skipped (opposing wick >= 35%, filter on)"))
        assertEquals(1, WickAbsorptionGate.view.value.skippedToday)
        passes(LocalTime.of(13, 7), LocalTime.of(13, 9))
        assertNull("the bar is spent, never bought late", row().pending)
    }
}
