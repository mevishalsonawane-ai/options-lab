package com.optionslab.app.data

import com.optionslab.app.testing.RobolectricTest
import com.optionslab.engine.KiteTicks
import com.optionslab.ira.HeapWatch
import com.optionslab.ira.MemoryPlan
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/**
 * 10 Dec 2026 (Boss's out-of-memory crash on the DefaultExecutor thread, release 187d48c): the price stream's memory of
 * instruments is let go on the app's own schedule and stays bounded over days of a process that never restarts - every
 * strike streamed once, reconnects that clear the subscriptions - while what anything follows (the open positions, the
 * paper book, the indices) is never touched; and a full heap gives memory back with the position watch untouched.
 */
class HeapWatchHostTest : RobolectricTest() {
    @Before fun up() { HeapWatchHost.resetForTest(); MemoryTrim.resetForTest(); KiteStream.resetForTest() }
    @After fun down() {
        HeapWatchHost.resetForTest(); MemoryTrim.resetForTest()
        KiteStream.want("positions", emptyList()); KiteStream.want("test-owner", emptyList()); KiteStream.resetForTest()
    }

    private val mb = 1L shl 20

    private fun tick(token: Long, price: Double, atMs: Long) = KiteTicks.Tick(token, price, exchangeTime = atMs / 1000, lastTradeTime = atMs / 1000)

    @Test fun theScheduledPruneKeepsWhatIsFollowedAndWhatTradedLately() {
        val held = 2_001L; val recent = 2_002L; val idle = 2_003L
        KiteStream.want("positions", listOf(held))
        val now = System.currentTimeMillis()
        val longAgo = now - 3 * 3_600_000L
        KiteStream.feedForTest(listOf(tick(held, 100.0, longAgo), tick(idle, 50.0, longAgo)), longAgo)
        KiteStream.feedForTest(listOf(tick(recent, 70.0, now - 60_000)), now - 60_000)
        val p = KiteStream.pruneScheduled(now)
        assertEquals("only the idle, unfollowed path", 1, p.paths)
        assertEquals("only the idle, unfollowed candles", 1, p.candles)
        assertEquals("ticks are kept six hours", 0, p.ticks)
        assertNotNull("held: kept however quiet", KiteStream.highSince(held, longAgo - 1_000))
        assertNotNull("traded a minute ago: kept (gentler than a trim)", KiteStream.highSince(recent, now - 120_000))
        assertNull(KiteStream.highSince(idle, longAgo - 1_000))
        // Past six hours an unfollowed instrument's last tick goes; the held one's never.
        val later = now + 7 * 3_600_000L
        val q = KiteStream.pruneScheduled(later)
        assertEquals(2, q.ticks)
        assertNotNull(KiteStream.seen(held))
        assertNull(KiteStream.seen(idle))
        assertNull(KiteStream.seen(recent))
    }

    /** Review (10 Dec 2026): a clock set back leaves an unfollowed path "in the future"; it still goes, a held one never. */
    @Test fun aClockSetBackStillPrunesUnfollowedPaths() {
        val held = 4_001L; val other = 4_002L
        KiteStream.want("positions", listOf(held))
        val now = System.currentTimeMillis()
        val ahead = now + 3_600_000L
        KiteStream.feedForTest(listOf(tick(held, 100.0, ahead), tick(other, 50.0, ahead)), ahead)
        assertEquals(1, KiteStream.pruneScheduled(now).paths)
        assertNotNull(KiteStream.highSince(held, ahead - 1_000))
        assertNull(KiteStream.highSince(other, ahead - 1_000))
    }

    @Test fun nothingStreamedNothingToDo() {
        assertEquals(KiteStream.Pruned(0, 0, 0), KiteStream.pruneScheduled(System.currentTimeMillis()))
    }

    /**
     * Five market days in one process: each day 600 new option strikes stream for a while (the chain moving with the spot, a
     * weekly expiry's roll), with a reconnect storm (subscriptions cleared, so nothing is ever unsubscribed); the watch's looks
     * every 5 minutes keep the kept instruments to those of the last two hours, not every one ever streamed.
     */
    @Test fun fiveDaysOfNewStrikesAndReconnectStormsStayBounded() {
        val held = 9_000_001L
        KiteStream.want("positions", listOf(held))
        val day0 = System.currentTimeMillis() - 5 * 86_400_000L
        var token = 10_000_000L
        var maxPaths = 0; var maxCandles = 0; var maxTicks = 0
        for (day in 0 until 5) {
            val open = day0 + day * 86_400_000L
            // 375 minutes; a new strike group of 8 every 5 minutes (600 a day), each ticking for 10 minutes.
            val live = ArrayDeque<Pair<Long, Long>>()
            for (m in 0 until 375) {
                val at = open + m * 60_000L
                if (m % 5 == 0) repeat(8) { live.addLast(token++ to at) }
                while (live.isNotEmpty() && at - live.first().second > 10 * 60_000L) live.removeFirst()
                KiteStream.feedForTest(live.map { tick(it.first, 100.0 + m % 7, at) } + tick(held, 200.0, at), at, conn = day * 1000 + m / 30)
                if (m % 5 == 0) {
                    HeapWatchHost.look(used = 100 * mb, max = 512 * mb, nowMs = at)
                    val (p, c) = KiteStream.keptCounts()
                    maxPaths = maxOf(maxPaths, p); maxCandles = maxOf(maxCandles, c); maxTicks = maxOf(maxTicks, KiteStream.ticksKept())
                }
                // A reconnect storm at 10:30 each day: twenty drops in as many minutes (each a new connection id above).
                if (m == 75) repeat(20) { KiteStream.feedForTest(listOf(tick(held, 200.0, at)), at, conn = 900_000 + day * 100 + it) }
            }
        }
        // Without the watch: 3,000 strikes' paths and candles. With it: those of the last 15 minutes / 2 hours, plus the held one.
        assertTrue("paths $maxPaths", maxPaths <= 8 * 7 + 1)
        assertTrue("candles $maxCandles", maxCandles <= 8 * 28 + 1)
        // Ticks are kept six hours: at most a day's worth, never five days'.
        assertTrue("ticks $maxTicks", maxTicks <= 600 + 1)
        assertNotNull("the held option's path is never let go", KiteStream.highSince(held, day0 + 4 * 86_400_000L))
    }

    @Test fun aFullHeapGivesMemoryBackAndTheHeldPathStays() {
        val held = 3_001L; val other = 3_002L
        KiteStream.want("positions", listOf(held))
        val now = System.currentTimeMillis()
        val old = now - 3 * 3_600_000L
        KiteStream.feedForTest(listOf(tick(held, 100.0, old)), old)
        // Traded a minute ago and followed by nothing: the scheduled prune keeps it, a full heap's release does not.
        KiteStream.feedForTest(listOf(tick(other, 40.0, now - 60_000)), now - 60_000)
        HeapWatchHost.look(used = 100 * mb, max = 512 * mb, nowMs = now)   // the first look: a prune
        assertNotNull("kept by the scheduled prune", KiteStream.highSince(other, now - 120_000))
        assertEquals(0L, MemoryTrim.lastAt)
        val d = HeapWatchHost.look(used = 460 * mb, max = 512 * mb, nowMs = now + HeapWatch.CHECK_MS)
        assertEquals(MemoryPlan.RUNNING_CRITICAL, d.level)
        val trim = MemoryTrim.lastLine.orEmpty()
        assertTrue(trim, trim.startsWith("heap watch (heap 89% of its limit): let go the language model"))
        assertTrue(trim, trim.endsWith("the position watch untouched"))
        // Pressure marked (review): what waits under pressure does not load it straight back.
        assertEquals(now + HeapWatch.CHECK_MS, MemoryTrim.lastAt)
        assertTrue(MemoryTrim.underPressure(now + HeapWatch.CHECK_MS + 60_000))
        assertNotNull(KiteStream.highSince(held, old - 1_000))
        assertNull("let go by the release", KiteStream.highSince(other, now - 120_000))
        val line = HeapWatchHost.lastLine.orEmpty()
        assertTrue(line, line.startsWith("heap 89% of its limit now (highest 89%)"))
        // Still full half a minute later: no second release (no loop).
        assertEquals(0, HeapWatchHost.look(used = 470 * mb, max = 512 * mb, nowMs = now + 2 * HeapWatch.CHECK_MS).level)
    }

    @Test fun notStartedInTheTestsProcess() {
        HeapWatchHost.start()   // a no-op here: the tests call look() themselves
        assertNull(HeapWatchHost.lastLine)
    }
}
