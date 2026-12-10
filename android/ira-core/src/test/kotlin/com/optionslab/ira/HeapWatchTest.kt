package com.optionslab.ira

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/**
 * 10 Dec 2026 (Boss's out-of-memory crash on the DefaultExecutor thread): the app's own heap watch - the stream pruned on a
 * schedule, memory given back from 70% / 85% of the heap's limit, at most once per cool-down for a level, never in a loop.
 */
class HeapWatchTest {
    private val mb = 1L shl 20
    private val max = 512 * mb

    @Test fun percentOfTheLimit() {
        assertEquals(50, HeapWatch.pct(256 * mb, max))
        assertEquals(0, HeapWatch.pct(-5, max), "a negative read is 0")
        assertEquals(-1, HeapWatch.pct(10 * mb, 0), "no limit known")
        assertEquals(-1, HeapWatch.pct(10 * mb, Long.MAX_VALUE))
        assertEquals(100, HeapWatch.pct(max, max))
    }

    @Test fun levelsByThreshold() {
        assertEquals(0, HeapWatch.levelFor(69))
        assertEquals(MemoryPlan.RUNNING_MODERATE, HeapWatch.levelFor(70))
        assertEquals(MemoryPlan.RUNNING_MODERATE, HeapWatch.levelFor(84))
        assertEquals(MemoryPlan.RUNNING_CRITICAL, HeapWatch.levelFor(85))
        assertEquals(MemoryPlan.RUNNING_CRITICAL, HeapWatch.levelFor(100))
        // The critical level lets every item go; the high one only the model and the small caches.
        assertEquals(MemoryPlan.Item.entries, MemoryPlan.releases(MemoryPlan.RUNNING_CRITICAL))
        assertFalse(MemoryPlan.Item.IDLE_PATHS in MemoryPlan.releases(MemoryPlan.RUNNING_MODERATE))
    }

    @Test fun theFirstLookPrunesTheStreamThenEveryFiveMinutes() {
        var s = HeapWatch.State()
        val t0 = 1_000_000L
        val (s1, d1) = HeapWatch.decide(s, 100 * mb, max, t0)
        assertTrue(d1.pruneStream); assertEquals(0, d1.level)
        s = s1
        val (s2, d2) = HeapWatch.decide(s, 100 * mb, max, t0 + HeapWatch.CHECK_MS)
        assertFalse(d2.pruneStream)
        val (_, d3) = HeapWatch.decide(s2, 100 * mb, max, t0 + HeapWatch.STREAM_PRUNE_MS)
        assertTrue(d3.pruneStream)
    }

    @Test fun aHighHeapIsTrimmedOncePerCoolDownAndAWorseOneAtOnce() {
        val t0 = 5_000_000L
        val (s1, d1) = HeapWatch.decide(HeapWatch.State(prunedAt = t0), 380 * mb, max, t0 + 1)   // 74%
        assertEquals(MemoryPlan.RUNNING_MODERATE, d1.level)
        assertTrue(d1.pruneStream, "a release prunes the stream too")
        // Still high 30 s later: not again (no loop).
        val (s2, d2) = HeapWatch.decide(s1, 390 * mb, max, t0 + 1 + HeapWatch.CHECK_MS)
        assertEquals(0, d2.level)
        // Worse within the cool-down: the critical level at once.
        val (s3, d3) = HeapWatch.decide(s2, 450 * mb, max, t0 + 1 + 2 * HeapWatch.CHECK_MS)   // 87%
        assertEquals(MemoryPlan.RUNNING_CRITICAL, d3.level)
        // Still critical inside its own cool-down: nothing; after it: again.
        val (s4, d4) = HeapWatch.decide(s3, 450 * mb, max, t0 + 1 + 3 * HeapWatch.CHECK_MS)
        assertEquals(0, d4.level)
        val (_, d5) = HeapWatch.decide(s4, 450 * mb, max, t0 + 1 + 2 * HeapWatch.CHECK_MS + HeapWatch.COOLDOWN_MS)
        assertEquals(MemoryPlan.RUNNING_CRITICAL, d5.level)
        assertEquals(87, s4.peakPct)
    }

    @Test fun aClockSetBackNeverStallsTheWatch() {
        val s = HeapWatch.State(prunedAt = 10_000_000L, releasedAt = 10_000_000L, releasedLevel = MemoryPlan.RUNNING_CRITICAL)
        val (_, d) = HeapWatch.decide(s, 480 * mb, max, 9_000_000L)
        assertTrue(d.pruneStream)
        assertEquals(MemoryPlan.RUNNING_CRITICAL, d.level)
    }

    @Test fun anUnknownLimitOnlyPrunes() {
        val (_, d) = HeapWatch.decide(HeapWatch.State(), 900 * mb, Long.MAX_VALUE, 1L)
        assertTrue(d.pruneStream); assertEquals(0, d.level); assertEquals(-1, d.pct)
    }

    /** A long market day (09:00 - 15:45, a look every 30 s) with the heap climbing and falling: a bounded number of releases. */
    @Test fun aLongDayTrimsABoundedNumberOfTimes() {
        var s = HeapWatch.State()
        var releases = 0; var prunes = 0
        val start = 1_700_000_000_000L
        val looks = (6 * 60 + 45) * 2
        for (i in 0 until looks) {
            val pct = 50 + (i % 80) / 2   // a saw from 50% to 89%
            val (ns, d) = HeapWatch.decide(s, max * pct / 100, max, start + i * HeapWatch.CHECK_MS)
            s = ns
            if (d.level > 0) releases++
            if (d.pruneStream) prunes++
        }
        // At most one release per cool-down per level, and a prune at least every 5 minutes.
        assertTrue(releases <= 2 * looks * HeapWatch.CHECK_MS / HeapWatch.COOLDOWN_MS + 2, "releases $releases")
        assertTrue(prunes >= looks * HeapWatch.CHECK_MS / HeapWatch.STREAM_PRUNE_MS, "prunes $prunes")
        assertTrue(releases > 0)
    }

    @Test fun neverReleasesThePositionWatch() {
        // What any heap level lets go is MemoryPlan's items, none of which is the position watch (MemoryPlan.Never).
        for (pct in listOf(70, 85, 100)) {
            val items = MemoryPlan.releases(HeapWatch.levelFor(pct)).map { it.name }
            for (n in MemoryPlan.Never.entries) assertFalse(n.name in items, "$pct%: ${n.name}")
        }
    }
}
