package com.optionslab.engine.risk

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/** 2 Dec 2026 (Boss's diagnostics, 1 Dec: protections' SELLs of options not held, refused by Zerodha for margin): never a short. */
class ProtectionCoverTest {
    private val lot = 65

    @Test fun heldLongCountsAFreshBuyTheRowTrailsAndNothingUnknown() {
        assertEquals(650, ProtectionCover.heldLong(650, 650, 650, 0), "the row shows the buy")
        assertEquals(650, ProtectionCover.heldLong(0, 0, 650, 650), "two buys filled, the row not moved yet: held")
        assertEquals(130, ProtectionCover.heldLong(65, 65, 130, 65), "a second buy the row trails")
        assertEquals(65, ProtectionCover.heldLong(65, null, 650, 650), "day buys unknown: no credit")
        assertEquals(65, ProtectionCover.heldLong(65, 130, 65, 0), "the row ahead of the orders: never less than the row")
        assertNull(ProtectionCover.heldLong(null, 0, 650, 650), "not read: unknown")
        assertEquals(-65, ProtectionCover.heldLong(-65, 0, 0, 0), "a short stays a short")
        // A conversion (MIS to NRML): the MIS buys are on the NRML row now - the contract shows them all, so no phantom long.
        assertEquals(0, ProtectionCover.heldLong(0, 0, 650, 0), "the contract shows every buy: no credit")
        assertEquals(65, ProtectionCover.heldLong(0, 0, 650, 65), "capped at what the whole contract does not show")
        assertEquals(0, ProtectionCover.heldLong(0, 0, 650), "the contract unknown: no credit")
        assertEquals(0, ProtectionCover.heldLong(0, 0, 650, -5))
        assertEquals(65, ProtectionCover.unshownBuys(65, 130))
        assertEquals(0, ProtectionCover.unshownBuys(130, 65))
        assertNull(ProtectionCover.unshownBuys(null, 65))
    }

    @Test fun roomIsHeldLongLessEveryWorkingSaleInWholeLots() {
        assertEquals(650, ProtectionCover.room(650, 0, 0, 0, lot))
        // Boss's own SL for 455 of the 650: only 195 left to cover.
        assertEquals(195, ProtectionCover.room(650, 455, 0, 0, lot))
        // Boss sold it all himself: nothing.
        assertEquals(0, ProtectionCover.room(0, 0, 0, 0, lot))
        // An existing SL of his covers it all.
        assertEquals(0, ProtectionCover.room(650, 650, 0, 0, lot))
        // A GTT's sale covers part.
        assertEquals(325, ProtectionCover.room(650, 0, 325, 0, lot))
        // A sale sent from here the book does not show yet.
        assertEquals(585, ProtectionCover.room(650, 0, 0, 65, lot))
        // Part of a lot left: whole lots only.
        assertEquals(65, ProtectionCover.room(100, 0, 0, 0, lot))
        assertEquals(0, ProtectionCover.room(64, 0, 0, 0, lot))
        // Short or flat: never a sale.
        assertEquals(0, ProtectionCover.room(-650, 0, 0, 0, lot))
        // More working than held (two exits already): 0, never negative.
        assertEquals(0, ProtectionCover.room(65, 130, 0, 0, lot))
        // Negative figures read as nothing working.
        assertEquals(650, ProtectionCover.room(650, -5, -5, -5, lot))
        assertEquals(10, ProtectionCover.room(10, 0, 0, 0, 0), "a lot of 0 reads as 1")
        // Unknown: nothing may be sent.
        assertNull(ProtectionCover.room(null, 0, 0, 0, lot))
        assertNull(ProtectionCover.room(650, null, 0, 0, lot))
        assertNull(ProtectionCover.room(650, 0, null, 0, lot))
        assertEquals(10, ProtectionCover.left(30, 20, 0))
        assertEquals(5, ProtectionCover.left(30, 20, 5))
    }

    @Test fun theDoorRefusesWithoutAFreshCheckOrBeyondItsRoom() {
        val now = 1_000_000L
        val g = ProtectionCover.Grant(650, now - 1_000)
        assertNull(ProtectionCover.doorRefusal(650, g, now, null))
        assertNull(ProtectionCover.doorRefusal(325, g, now, 650))
        assertNotNull(ProtectionCover.doorRefusal(715, g, now, null), "more than the room")
        assertNotNull(ProtectionCover.doorRefusal(650, null, now, null), "no fresh check")
        assertNotNull(ProtectionCover.doorRefusal(650, ProtectionCover.Grant(650, now - ProtectionCover.GRANT_MS - 1), now, null), "stale")
        assertNotNull(ProtectionCover.doorRefusal(650, ProtectionCover.Grant(650, now + 5_000), now, null), "from the future")
        assertNull(ProtectionCover.doorRefusal(650, ProtectionCover.Grant(650, now - ProtectionCover.GRANT_MS), now, null), "at the edge")
        assertNotNull(ProtectionCover.doorRefusal(0, g, now, null), "nothing to sell")
        // A newer shared read shows Boss sold since: refused.
        val why = ProtectionCover.doorRefusal(650, g, now, 0)
        assertTrue(why!!.contains("short"), why)
        // Sent since the check: what is left only (two slices never sell the same units twice).
        val after = ProtectionCover.spent(g, 390)
        assertEquals(390, after.sent)
        assertNull(ProtectionCover.doorRefusal(260, after, now, null))
        assertNotNull(ProtectionCover.doorRefusal(325, after, now, null))
        assertEquals(390, ProtectionCover.spent(after, -5).sent)
    }

    @Test fun aMarginRefusalIsNotTriedAgainOnTheSamePosition() {
        assertTrue(ProtectionCover.waitsAfterMarginRefusal(650, 650))
        assertTrue(ProtectionCover.waitsAfterMarginRefusal(650, 650, ProtectionCover.MARGIN_WAIT_MS - 1))
        assertFalse(ProtectionCover.waitsAfterMarginRefusal(650, 650, ProtectionCover.MARGIN_WAIT_MS), "it expires")
        assertFalse(ProtectionCover.waitsAfterMarginRefusal(650, 650, -1), "from the future: never held back")
        assertFalse(ProtectionCover.waitsAfterMarginRefusal(650, 715), "Boss bought more: a new look")
        assertFalse(ProtectionCover.waitsAfterMarginRefusal(650, 0), "sold: nothing to protect anyway")
        assertFalse(ProtectionCover.waitsAfterMarginRefusal(null, 650))
        assertFalse(ProtectionCover.waitsAfterMarginRefusal(650, null))
        assertTrue(ProtectionCover.marginRefusal("Insufficient funds. Required margin is 2158000.00 but available margin is 47660.00."))
        assertTrue(ProtectionCover.marginRefusal("RMS:Margin Exceeds, Required:21,58,000"))
        assertTrue(ProtectionCover.marginRefusal("Insufficient margin"))
        assertFalse(ProtectionCover.marginRefusal("Trigger price for stoploss sell orders should be lower than the last traded price"))
        assertFalse(ProtectionCover.marginRefusal(null))
    }
}
