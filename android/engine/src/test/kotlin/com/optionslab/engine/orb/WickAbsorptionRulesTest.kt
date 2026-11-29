package com.optionslab.engine.orb

import java.time.LocalDate
import java.time.LocalDateTime
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/**
 * 29 Nov 2026 (R195): the opposing-wick check that the app's shadow-first switch reads ([BreadthDonchianArm.passesAbsorptionGate] for
 * R72's 5-minute break bar, [LiquidityRules.passesAbsorptionGate] for Liquidity's signal candle): a call's upper wick or a put's lower
 * wick of 35% or more of the bar's range is absorbed; a flat bar, a bar with a missing price and side 0 are handled.
 */
class WickAbsorptionRulesTest {
    private val day = LocalDate.of(2026, 11, 13)
    private fun b5(o: Double, h: Double, l: Double, c: Double) = PassedArms.Bar5(day, 5, o, h, l, c)
    private fun bar(o: Double, h: Double, l: Double, c: Double) = Bar(LocalDateTime.of(day, java.time.LocalTime.of(10, 0)), o, h, l, c)

    @Test fun r72CallBreakWithASmallUpperWickPassesAndALongOneIsAbsorbed() {
        val clean = b5(100.0, 120.0, 100.0, 118.0)                         // upper wick 2 of 20
        assertEquals(0.10, BreadthDonchianArm.opposingWick(clean, +1), 1e-9)
        assertTrue(BreadthDonchianArm.passesAbsorptionGate(clean, +1))
        val absorbed = b5(100.0, 120.0, 100.0, 111.0)                      // upper wick 9 of 20
        assertEquals(0.45, BreadthDonchianArm.opposingWick(absorbed, +1), 1e-9)
        assertFalse(BreadthDonchianArm.passesAbsorptionGate(absorbed, +1))
    }

    @Test fun r72PutBreakReadsTheLowerWick() {
        val clean = b5(120.0, 120.0, 100.0, 102.0)                         // lower wick 2 of 20
        assertTrue(BreadthDonchianArm.passesAbsorptionGate(clean, -1))
        val absorbed = b5(120.0, 120.0, 100.0, 109.0)                      // lower wick 9 of 20
        assertEquals(0.45, BreadthDonchianArm.opposingWick(absorbed, -1), 1e-9)
        assertFalse(BreadthDonchianArm.passesAbsorptionGate(absorbed, -1))
    }

    @Test fun exactly35PercentIsAbsorbedAndJustUnderPasses() {
        assertFalse(BreadthDonchianArm.passesAbsorptionGate(b5(0.0, 100.0, 0.0, 65.0), +1))
        assertTrue(BreadthDonchianArm.passesAbsorptionGate(b5(0.0, 100.0, 0.0, 65.1), +1))
        assertFalse(LiquidityRules.passesAbsorptionGate(bar(0.0, 100.0, 0.0, 65.0), +1))
        assertTrue(LiquidityRules.passesAbsorptionGate(bar(0.0, 100.0, 0.0, 65.1), +1))
    }

    @Test fun flatMissingAndNoSideBars() {
        assertEquals(0.0, BreadthDonchianArm.opposingWick(b5(100.0, 100.0, 100.0, 100.0), +1), 1e-12)
        assertTrue(BreadthDonchianArm.passesAbsorptionGate(b5(100.0, 100.0, 100.0, 100.0), +1), "a flat bar is not absorbed")
        assertEquals(0.0, BreadthDonchianArm.opposingWick(b5(Double.NaN, 120.0, 100.0, 110.0), +1), 1e-12)
        assertFalse(BreadthDonchianArm.passesAbsorptionGate(b5(100.0, 120.0, 100.0, 118.0), 0), "side 0 never passes")
        assertEquals(0.0, LiquidityRules.opposingWick(bar(100.0, 100.0, 100.0, 100.0), -1), 1e-12)
        assertEquals(0.0, LiquidityRules.opposingWick(bar(100.0, Double.NaN, 100.0, 110.0), -1), 1e-12)
        assertFalse(LiquidityRules.passesAbsorptionGate(bar(100.0, 120.0, 100.0, 118.0), 0))
    }

    @Test fun liquidityReadsTheSameWicksAsR72() {
        assertEquals(0.10, LiquidityRules.opposingWick(bar(100.0, 120.0, 100.0, 118.0), +1), 1e-9)
        assertFalse(LiquidityRules.passesAbsorptionGate(bar(100.0, 120.0, 100.0, 111.0), +1))
        assertTrue(LiquidityRules.passesAbsorptionGate(bar(120.0, 120.0, 100.0, 102.0), -1))
        assertFalse(LiquidityRules.passesAbsorptionGate(bar(120.0, 120.0, 100.0, 109.0), -1))
        assertEquals(BreadthDonchianArm.MAX_OPPOSING_WICK, LiquidityRules.MAX_OPPOSING_WICK, 0.0)
    }
}
