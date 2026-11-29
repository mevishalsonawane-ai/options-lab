package com.optionslab.engine.orb

import java.time.LocalTime
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class HybridBudgetSizingTest {

    @Test
    fun exitModeIsPureX1FastAcrossAllArms() {
        assertEquals(HybridBudgetSizing.ExitMode.X1_FAST, HybridBudgetSizing.exitModeFor(BreadthDonchianArm.SOURCE))
        assertEquals(HybridBudgetSizing.ExitMode.X1_FAST, HybridBudgetSizing.exitModeFor(BreadthDonchianArm.SOURCE, lots = 2))
        assertEquals(HybridBudgetSizing.ExitMode.X1_FAST, HybridBudgetSizing.exitModeFor(LiquidityRules.ARM15.source, lots = 5))
        assertEquals(HybridBudgetSizing.ExitMode.X1_FAST, HybridBudgetSizing.exitModeFor(LiquidityRules.MID15.source, lots = 5))
        assertTrue(HybridBudgetSizing.ExitMode.values().contains(HybridBudgetSizing.ExitMode.X4_HOLD_30M))
        assertTrue(HybridBudgetSizing.ExitMode.values().contains(HybridBudgetSizing.ExitMode.SPLIT_X1_X4))
    }

    @Test
    fun armAllowlistPriorityAndCapsIncludeBankNiftyPerR195() {
        assertEquals(10, HybridBudgetSizing.ALL_LIQUIDITY_SOURCES.size)
        for (book in (LiquidityRules.BOOKS + LiquidityRules.EX_BN_BOOKS).distinct()) {
            assertTrue(HybridBudgetSizing.isLiquidityArm(book.source))
            assertTrue(HybridBudgetSizing.isAllowedArm(book.source))
            assertEquals(1, HybridBudgetSizing.priorityFor(book.source))
            assertEquals(50_000.0, HybridBudgetSizing.budgetFor(book.source))
            assertEquals(5, HybridBudgetSizing.maxLotsFor(book.source))
        }
        assertTrue(HybridBudgetSizing.isLiquidityArm(LiquidityRules.ARM.source))
        assertTrue(HybridBudgetSizing.isAllowedArm(LiquidityRules.ARM15.source))
        assertTrue(HybridBudgetSizing.isAllowedArm(LiquidityRules.ARM5.source))
        assertTrue(HybridBudgetSizing.isAllowedArm(BreadthDonchianArm.SOURCE))
        assertEquals(2, HybridBudgetSizing.priorityFor(BreadthDonchianArm.SOURCE))
        assertEquals(3, HybridBudgetSizing.priorityFor("other_arm"))
        assertEquals(40_000.0, HybridBudgetSizing.budgetFor(BreadthDonchianArm.SOURCE))
        assertEquals(2, HybridBudgetSizing.maxLotsFor(BreadthDonchianArm.SOURCE))
        assertFalse(HybridBudgetSizing.isLiquidityArm(BreadthDonchianArm.SOURCE))
        assertFalse(HybridBudgetSizing.isAllowedArm("other_arm"))
    }

    @Test
    fun entryWindowAndDailyCapsEnforceOneThirtyCutoffAndNonNegativeCounts() {
        assertTrue(HybridBudgetSizing.isWithinEntryWindow(0))
        assertTrue(HybridBudgetSizing.isWithinEntryWindow(255))
        assertFalse(HybridBudgetSizing.isWithinEntryWindow(-1))
        assertFalse(HybridBudgetSizing.isWithinEntryWindow(256))

        assertTrue(HybridBudgetSizing.isWithinEntryWindow(LocalTime.of(9, 15)))
        assertTrue(HybridBudgetSizing.isWithinEntryWindow(LocalTime.of(13, 30)))
        assertFalse(HybridBudgetSizing.isWithinEntryWindow(LocalTime.of(9, 14)))
        assertFalse(HybridBudgetSizing.isWithinEntryWindow(LocalTime.of(13, 31)))

        assertTrue(HybridBudgetSizing.canEnterToday(LiquidityRules.ARM15.source, 0, 0, 120))
        assertFalse(HybridBudgetSizing.canEnterToday(LiquidityRules.ARM15.source, 0, 1, 120))
        assertFalse(HybridBudgetSizing.canEnterToday(LiquidityRules.ARM15.source, 0, -1, 120))
        assertFalse(HybridBudgetSizing.canEnterToday(LiquidityRules.ARM15.source, 0, 0, 260))

        assertTrue(HybridBudgetSizing.canEnterToday(BreadthDonchianArm.SOURCE, 0, 1, 255))
        assertFalse(HybridBudgetSizing.canEnterToday(BreadthDonchianArm.SOURCE, 1, 0, 120))
        assertFalse(HybridBudgetSizing.canEnterToday(BreadthDonchianArm.SOURCE, -1, 0, 120))
        assertFalse(HybridBudgetSizing.canEnterToday("other_arm", 0, 0, 120))
    }

    @Test
    fun planForAllocatesStrictBudgetAndIncludesBankNifty() {
        val liq5 = HybridBudgetSizing.planFor(LiquidityRules.MID15.source, entryPremium = 100.0, lotSize = 100)
        assertEquals(5, liq5.totalLots)
        assertEquals(5, liq5.x1Lots)
        assertEquals(0, liq5.x4Lots)
        assertEquals(500, liq5.totalQuantity)
        assertEquals(500, liq5.x1Quantity)
        assertEquals(0, liq5.x4Quantity)
        assertEquals(HybridBudgetSizing.ExitMode.X1_FAST, liq5.exitMode)
        assertFalse(liq5.isSplit)

        val bnLiq = HybridBudgetSizing.planFor(LiquidityRules.ARM15.source, entryPremium = 200.0, lotSize = 30)
        assertEquals(5, bnLiq.totalLots)

        val r72 = HybridBudgetSizing.planFor(BreadthDonchianArm.SOURCE, entryPremium = 200.0, lotSize = 75)
        assertEquals(2, r72.totalLots)
        assertEquals(150, r72.totalQuantity)
        assertFalse(r72.isSplit)

        val overR72Budget = HybridBudgetSizing.planFor(BreadthDonchianArm.SOURCE, entryPremium = 401.0, lotSize = 100)
        assertEquals(0, overR72Budget.totalLots)

        assertEquals(0, HybridBudgetSizing.planFor("other_arm", entryPremium = 200.0, lotSize = 75).totalLots)
        assertEquals(2, HybridBudgetSizing.planFor("other_arm", entryPremium = 200.0, lotSize = 75, allowAllArms = true).totalLots)
    }

    @Test
    fun compoundingPlanForScalesWithinStrictDeployBudget() {
        val liq50 = HybridBudgetSizing.compoundingPlanFor(LiquidityRules.NIFTY15.source, 50_000.0, 100.0, 100)
        assertEquals(5, liq50.totalLots)
        assertEquals(5, liq50.x1Lots)
        assertEquals(0, liq50.x4Lots)

        val r72At100 = HybridBudgetSizing.compoundingPlanFor(BreadthDonchianArm.SOURCE, 100_000.0, 200.0, 75, maxLotsOverride = 5)
        assertEquals(5, r72At100.totalLots)

        assertEquals(0, HybridBudgetSizing.compoundingPlanFor("other_arm", 50_000.0, 200.0, 75).totalLots)
        assertEquals(2, HybridBudgetSizing.compoundingPlanFor("other_arm", 50_000.0, 200.0, 75, allowAllArms = true).totalLots)
    }

    @Test
    fun lotsForEnforcesStrictEffectiveBudgetAndRejectsInvalidInputs() {
        assertEquals(2, HybridBudgetSizing.lotsFor(entryPremium = 200.0, lotSize = 75))
        assertEquals(150, HybridBudgetSizing.quantityFor(entryPremium = 200.0, lotSize = 75))
        assertEquals(1, HybridBudgetSizing.lotsFor(entryPremium = 400.0, lotSize = 100))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = 401.0, lotSize = 100))
        assertEquals(0, HybridBudgetSizing.quantityFor(entryPremium = 401.0, lotSize = 100))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = 0.0, lotSize = 75))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = -10.0, lotSize = 75))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = Double.NaN, lotSize = 75))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = Double.POSITIVE_INFINITY, lotSize = 75))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = 100.0, lotSize = 0))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = 100.0, lotSize = -25))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = 100.0, lotSize = 50, budgetRs = 0.0))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = 100.0, lotSize = 50, budgetRs = Double.NaN))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = 100.0, lotSize = 50, hardCapRs = 0.0))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = 100.0, lotSize = 50, hardCapRs = Double.POSITIVE_INFINITY))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = 100.0, lotSize = 50, maxLots = 0))
        assertEquals(0, HybridBudgetSizing.lotsFor(entryPremium = Double.MAX_VALUE, lotSize = 2))
        assertEquals(2, HybridBudgetSizing.lotsFor(entryPremium = 250.0, lotSize = 100, budgetRs = 80_000.0, maxLots = 4, hardCapRs = 50_000.0))
    }

    @Test
    fun compoundingLotsScalesUpWithProfitsAndRejectsOverBudget() {
        assertEquals(2, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 50_000.0, entryPremium = 200.0, lotSize = 75))
        assertEquals(150, HybridBudgetSizing.compoundingQuantityFor(currentEquityRs = 50_000.0, entryPremium = 200.0, lotSize = 75))
        assertEquals(5, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 100_000.0, entryPremium = 200.0, lotSize = 75, maxLots = 5))
        assertEquals(1, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 30_000.0, entryPremium = 200.0, lotSize = 75))
        assertEquals(0, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 18_000.0, entryPremium = 200.0, lotSize = 75))

        assertEquals(0, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 0.0, entryPremium = 200.0, lotSize = 75))
        assertEquals(0, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = Double.NaN, entryPremium = 200.0, lotSize = 75))
        assertEquals(0, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 50_000.0, entryPremium = 0.0, lotSize = 75))
        assertEquals(0, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 50_000.0, entryPremium = Double.POSITIVE_INFINITY, lotSize = 75))
        assertEquals(0, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 50_000.0, entryPremium = 200.0, lotSize = 0))
        assertEquals(0, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 50_000.0, entryPremium = 200.0, lotSize = 75, deployFraction = 0.0))
        assertEquals(0, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 50_000.0, entryPremium = 200.0, lotSize = 75, deployFraction = 1.5))
        assertEquals(0, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 50_000.0, entryPremium = 200.0, lotSize = 75, deployFraction = Double.NaN))
        assertEquals(0, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 50_000.0, entryPremium = 200.0, lotSize = 75, maxLots = 0))
        assertEquals(0, HybridBudgetSizing.compoundingLotsFor(currentEquityRs = 50_000.0, entryPremium = Double.MAX_VALUE, lotSize = 2))
    }
}
