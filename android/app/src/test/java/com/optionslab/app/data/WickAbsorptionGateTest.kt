package com.optionslab.app.data

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WickAbsorptionGateTest {

    @Test
    fun defaultsToShadowModeAndDoesNotSkipAbsorbedBars() {
        WickAbsorptionGate.setEnabled(false)
        assertFalse(WickAbsorptionGate.isEnabled())
        assertTrue(WickAbsorptionGate.judge("R72 NIFTY", "10:15", passed = false))
        assertTrue(WickAbsorptionGate.judge("Liquidity 15m", "10:30", passed = true))
    }

    @Test
    fun skipsAbsorbedBarsWhenExplicitlyEnabledAndAllowsCleanBars() {
        try {
            WickAbsorptionGate.setEnabled(true)
            assertTrue(WickAbsorptionGate.isEnabled())
            assertFalse(WickAbsorptionGate.judge("R72 NIFTY", "10:15", passed = false))
            assertFalse(WickAbsorptionGate.judge("Liquidity 15m", "10:30", passed = false))
            assertTrue(WickAbsorptionGate.judge("R72 NIFTY", "10:20", passed = true))
        } finally {
            WickAbsorptionGate.setEnabled(false)
        }
    }
}
