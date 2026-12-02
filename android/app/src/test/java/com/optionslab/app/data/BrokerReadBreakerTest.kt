package com.optionslab.app.data

import com.optionslab.app.testing.FakeKite
import com.optionslab.app.testing.NetworkGuard
import com.optionslab.app.testing.RobolectricTest
import com.optionslab.ira.RateGate
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.robolectric.annotation.ConscryptMode

/**
 * 2 Dec 2026 (Boss's diagnostics: at 13:44-13:46 GET /portfolio/positions went about every 1-2 s while Zerodha did not answer): after
 * two network failures in a row a read of that endpoint in the entries' or the analysis lane is refused at once (nothing sent); a
 * stop's, an exit's and any read with no lane still go, and the first answer closes it.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class BrokerReadBreakerTest : RobolectricTest() {
    private lateinit var kite: FakeKite
    private val pos = "/portfolio/positions"

    @Before fun up() { kite = FakeKite(); kite.login(); Broker.breakerInTests = true; Broker.breakerNowForTest = 1_000_000L }   // the breaker's clock held still
    @After fun down() { Broker.resetBreakerForTest(); kite.close(); assertEquals(emptyList<String>(), NetworkGuard.blocked.toList()) }

    private fun sent() = kite.requests.count { it.path == pos }
    private fun read(lane: RateGate.Priority) = runBlocking { runCatching { withContext(Broker.Lane(lane)) { Broker.positionBook() } } }

    @Test fun anOutageHoldsBackTheLowerLanesButNeverAStopsOrAnExitsRead() {
        kite.drop += pos
        assertTrue(read(RateGate.Priority.ENTRY).isFailure)
        assertTrue(read(RateGate.Priority.ENTRY).isFailure)
        val before = sent()
        val held = read(RateGate.Priority.ENTRY)
        assertTrue("refused, as a failure (never an empty book)", held.exceptionOrNull() is java.io.IOException)
        assertTrue(held.exceptionOrNull()?.message, held.exceptionOrNull()!!.message!!.contains("Zerodha did not answer $pos"))
        assertTrue(read(RateGate.Priority.ANALYSIS).isFailure)
        assertEquals("nothing sent for the held-back reads", before, sent())
        // A stop's (SAFETY) and an exit's (EXIT) read still go, and so does one with no lane (a square-off's, the protections').
        assertTrue(runBlocking { runCatching { Broker.positionBook() } }.isFailure)
        assertTrue("the read with no lane was sent", sent() > before)
        val n = sent()
        assertTrue(read(RateGate.Priority.SAFETY).isFailure)
        assertTrue("the stop's read was sent", sent() > n)
        val m = sent()
        assertTrue(read(RateGate.Priority.EXIT).isFailure)
        assertTrue("the exit's read was sent", sent() > m)
        assertTrue(Broker.sharingLine(), Broker.sharingLine().contains("reads held back while Zerodha did not answer: 2 (now: $pos"))
        // Zerodha answers again: the next stop's read closes it, and the entries' reads go at once.
        kite.drop -= pos
        assertTrue(read(RateGate.Priority.SAFETY).isSuccess)
        assertTrue(read(RateGate.Priority.ENTRY).isSuccess)
        assertFalse(Broker.sharingLine().contains("(now:"))
    }

    @Test fun onlyPlainReadsWaitOnIt() {
        assertNull("a write never", Broker.breakerKey("POST", "/orders/regular", null))
        assertNull("an order's poll never", Broker.breakerKey("GET", "/orders/123", 2_000L))
        assertNull("the instrument list never", Broker.breakerKey("GET", "/instruments/NFO", null))
        assertNull("a quote never (a paper exit's price is read in the entries' lane)", Broker.breakerKey("GET", "/quote?i=NFO:X", null))
        assertEquals("/user/margins", Broker.breakerKey("GET", "/user/margins", null))
        assertEquals(pos, Broker.breakerKey("GET", "$pos?x=1", null))
        Broker.breakerInTests = false
        assertNull("off in tests unless asked", Broker.breakerKey("GET", pos, null))
        assertTrue(Broker.breakerPriority(Broker.Lane(RateGate.Priority.EXIT)))
        assertTrue(Broker.breakerPriority(Broker.Lane(RateGate.Priority.SAFETY)))
        assertTrue("no lane: always goes", Broker.breakerPriority(kotlin.coroutines.EmptyCoroutineContext))
        assertFalse(Broker.breakerPriority(Broker.Lane(RateGate.Priority.ENTRY)))
        assertFalse(Broker.breakerPriority(Broker.Lane(RateGate.Priority.ANALYSIS)))
    }
}
