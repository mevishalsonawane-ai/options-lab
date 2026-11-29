package com.optionslab.app.data

import com.optionslab.app.testing.RobolectricTest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.LocalDateTime

/**
 * 29 Nov 2026 (R195, PR 19): the opposing-wick filter's switch ([WickAbsorptionGate]), as [LiquidityFreshBarTest] checks its sibling:
 *  - off (shadow) by default; on with no PIN (it lowers risk); off only with the PIN; read back at the start, never over Boss's switch;
 *  - only a LIVE entry with the switch on is skipped (paper never), each absorbed bar said and counted once;
 *  - R72: the paper decision only marks an absorbed break; its live copy is held back only with the switch on;
 *  - erase clears it all.
 */
class WickAbsorptionGateTest : RobolectricTest() {
    private val day = LocalDate.of(2026, 11, 27)
    private val bar: LocalDateTime = day.atTime(13, 0)

    @After fun down() { WickAbsorptionGate.resetForTest() }

    private fun diagHas(t: String): Boolean {
        val end = System.currentTimeMillis() + 10_000
        while (Diag.lines().none { it.contains(t) } && System.currentTimeMillis() < end) Thread.sleep(20)
        return Diag.lines().any { it.contains(t) }
    }

    @Test fun offByDefaultOnWithNoPinOffOnlyWithThePin() {
        assertFalse("shadow by default", WickAbsorptionGate.isOn())
        assertTrue(WickAbsorptionGate.set(true).startsWith("On:"))
        assertTrue(WickAbsorptionGate.isOn())
        val refused = WickAbsorptionGate.set(false)
        assertTrue(refused, refused.contains("takes your PIN"))
        assertTrue("still on without the PIN", WickAbsorptionGate.isOn())
        assertTrue(WickAbsorptionGate.set(false, pinConfirmed = true).startsWith("Off:"))
        assertFalse(WickAbsorptionGate.isOn())
        assertTrue(diagHas("${WickAbsorptionGate.LABEL}: on → shadow (by you)"))
    }

    @Test fun theSwitchIsReadBackAtTheStartAndALateReadNeverOverridesBoss() {
        com.optionslab.app.security.SecurePrefs.put(WickAbsorptionGate.K_ON, true)
        WickAbsorptionGate.resetForTest(loaded = false)
        assertFalse("off until the start's read lands", WickAbsorptionGate.isOn())
        WickAbsorptionGate.load()
        assertTrue("read back on", WickAbsorptionGate.isOn())
        assertTrue(WickAbsorptionGate.view.value.loaded)
        WickAbsorptionGate.set(false, pinConfirmed = true)
        WickAbsorptionGate.load()                                          // a late start read
        assertFalse("Boss's switch stands", WickAbsorptionGate.isOn())
    }

    @Test fun onlyALiveEntryWithTheSwitchOnIsSkippedEachSaidOnce() {
        assertFalse("a clean candle is never skipped", WickAbsorptionGate.judge("Liquidity 5m", bar, passed = true, live = true))
        assertEquals(0, WickAbsorptionGate.view.value.wouldSkipToday)
        assertFalse("shadow: never skipped", WickAbsorptionGate.judge("Liquidity 5m", bar, passed = false, live = true))
        assertFalse("paper: never skipped", WickAbsorptionGate.judge("Liquidity 5m", bar.plusMinutes(5), passed = false, live = false))
        assertFalse("the same bar again: said once", WickAbsorptionGate.judge("Liquidity 5m", bar, passed = false, live = true))
        assertEquals(2, WickAbsorptionGate.view.value.wouldSkipToday)
        assertTrue(diagHas("13:00 bar: ${WickAbsorptionGate.WOULD} - shadow: the live entry goes as before"))
        assertTrue(diagHas("13:05 bar: ${WickAbsorptionGate.WOULD} - paper: entered as before"))
        WickAbsorptionGate.set(true)
        assertFalse("paper: never skipped, on or off", WickAbsorptionGate.judge("Liquidity 5m", bar.plusMinutes(10), passed = false, live = false))
        assertTrue(WickAbsorptionGate.judge("Liquidity 5m", bar.plusMinutes(15), passed = false, live = true))
        assertTrue("the same bar again: still skipped", WickAbsorptionGate.judge("Liquidity 5m", bar.plusMinutes(15), passed = false, live = true))
        assertEquals(1, WickAbsorptionGate.view.value.skippedToday)
        assertEquals(3, WickAbsorptionGate.view.value.wouldSkipToday)
        assertTrue(diagHas("13:15 bar: live entry skipped (opposing wick >= 35%, filter on)"))
    }

    @Test fun r72PaperIsOnlyMarkedAndItsLiveCopyIsHeldBackOnlyWithTheSwitchOn() {
        val key = "$day|breadth_donchian|NIFTY|45|1"
        assertNull("a clean break is not marked", WickAbsorptionGate.markR72(key, "R72 NIFTY", bar, passed = true))
        assertFalse(WickAbsorptionGate.absorbed(listOf(key)))
        val said = WickAbsorptionGate.markR72(key, "R72 NIFTY", bar, passed = false)
        assertNotNull(said)
        assertTrue(said!!, said.contains("paper enters as before") && said.contains("shadow: its live copy goes as before"))
        assertNull("said once", WickAbsorptionGate.markR72(key, "R72 NIFTY", bar, passed = false))
        assertTrue(WickAbsorptionGate.absorbed(listOf("other", key)))
        assertFalse("another break is not", WickAbsorptionGate.absorbed(listOf("$day|breadth_donchian|NIFTY|46|1")))
        assertEquals(1, WickAbsorptionGate.view.value.wouldSkipToday)
        assertFalse("off: the live copy goes as before", WickAbsorptionGate.skipLive("R72 Breadth Donchian", "ref-1"))
        assertEquals(0, WickAbsorptionGate.view.value.skippedToday)
        WickAbsorptionGate.set(true)
        assertTrue("on: the live copy is held back", WickAbsorptionGate.skipLive("R72 Breadth Donchian", "ref-1"))
        assertTrue("asked again: still held back, counted once", WickAbsorptionGate.skipLive("R72 Breadth Donchian", "ref-1"))
        assertEquals(1, WickAbsorptionGate.view.value.skippedToday)
        assertTrue(diagHas("R72 Breadth Donchian: live copy not sent (opposing wick >= 35%, filter on; the paper trade stays)"))
    }

    @Test fun aNewDayStartsWithNothingMarked() {
        val key = "$day|breadth_donchian|NIFTY|45|1"
        WickAbsorptionGate.markR72(key, "R72 NIFTY", bar, passed = false)
        assertTrue(WickAbsorptionGate.absorbed(listOf(key)))
        WickAbsorptionGate.judge("Liquidity 5m", bar.plusDays(1), passed = false, live = false)
        assertFalse("yesterday's mark is gone", WickAbsorptionGate.absorbed(listOf(key)))
        assertEquals(1, WickAbsorptionGate.view.value.wouldSkipToday)
    }

    @Test fun eraseClearsTheSwitchAndTodaysRecord() {
        WickAbsorptionGate.set(true)
        WickAbsorptionGate.markR72("k", "R72 NIFTY", bar, passed = false)
        assertTrue(WickAbsorptionGate.holdsForErase())
        WickAbsorptionGate.wipe()
        assertFalse(WickAbsorptionGate.isOn())
        assertFalse(WickAbsorptionGate.holdsForErase())
        assertFalse(WickAbsorptionGate.absorbed(listOf("k")))
        assertEquals(0, WickAbsorptionGate.view.value.wouldSkipToday)
    }
}
