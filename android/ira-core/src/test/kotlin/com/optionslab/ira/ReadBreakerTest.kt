package com.optionslab.ira

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * 2 Dec 2026 (Boss's diagnostics: GET /portfolio/positions every 1-2 s while Zerodha did not answer): [ReadBreaker] holds back the
 * lower lanes' reads of an endpoint that failed twice in a row, never a stop's or an exit's, and closes on the first answer.
 */
class ReadBreakerTest {
    private var now = 0L
    private val b = ReadBreaker { now }
    private val pos = "/portfolio/positions"

    @Test fun oneFailureHoldsNothingBack() {
        assertNull(b.allow(pos, false))
        b.failed(pos)
        assertNull(b.allow(pos, false), "one failure in a row: the next read still goes")
        assertEquals("", b.openLine())
        assertEquals(0L, b.refused)
    }

    @Test fun twoFailuresOpenItAndTheWaitGrowsToItsCap() {
        b.failed(pos); b.failed(pos)
        assertEquals(ReadBreaker.BASE_WAIT_MS, b.allow(pos, false))
        assertEquals(1L, b.refused)
        assertTrue(b.openLine().startsWith("$pos 2 s"), b.openLine())
        now += 1_500
        assertEquals(500L, b.allow(pos, false))
        // A stop's or an exit's read is never held back.
        assertNull(b.allow(pos, true))
        // The wait over: one probe goes, the next caller waits for its answer.
        now += 500
        assertNull(b.allow(pos, false), "the probe goes")
        assertNotNull(b.allow(pos, false), "while the probe is out, the others wait")
        b.failed(pos)                                                     // the probe failed: twice as long
        assertEquals(4_000L, b.allow(pos, false))
        repeat(5) { b.failed(pos) }
        assertEquals(ReadBreaker.MAX_WAIT_MS, b.allow(pos, false), "never more than the cap")
        // Another endpoint is its own.
        assertNull(b.allow("/user/margins", false))
    }

    @Test fun anAnswerClosesIt() {
        b.failed(pos); b.failed(pos)
        assertNotNull(b.allow(pos, false))
        b.answered(pos)
        assertNull(b.allow(pos, false))
        b.failed(pos)
        assertNull(b.allow(pos, false), "the count started again")
        b.failed(pos); b.failed(pos)
        b.clear()
        assertNull(b.allow(pos, false))
        assertEquals("", b.openLine())
    }
}
