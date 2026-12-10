package com.optionslab.app.data

import com.optionslab.ira.HeapWatch
import com.optionslab.ira.MemoryPlan
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.TimeUnit

/**
 * 10 Dec 2026 (Boss's out-of-memory crash at 10:35 on the DefaultExecutor thread, release 187d48c): the app's own heap watch
 * ([HeapWatch]). Every 30 s on its own background thread (never the screen's, the order path's or the socket's): the heap's two
 * numbers read, the price stream's unfollowed instruments let go every 5 minutes ([KiteStream.pruneScheduled]), and from 70% /
 * 85% of the heap's limit what [MemoryTrim] lets go at Android's matching levels. The position watch, its prices, checks and
 * cadence are never among it ([MemoryPlan.Never]). Memory only: no disk, vault or network here (the diary line is queued to its
 * own writer).
 */
object HeapWatchHost {
    @Volatile private var state = HeapWatch.State()
    @Volatile private var exec: ScheduledExecutorService? = null

    /** The last look, for the diagnostics' memory line (null: no look yet). */
    @Volatile var lastLine: String? = null
        private set

    @Volatile private var lastPrune: String? = null

    /** Starts the watch once (the app's start). Not in the unit tests' process: the tests call [look] themselves. */
    @Synchronized fun start() {
        if (exec != null || android.os.Build.FINGERPRINT == "robolectric") return
        exec = Executors.newSingleThreadScheduledExecutor { r -> Thread(r, "heap-watch").apply { isDaemon = true; priority = Thread.MIN_PRIORITY } }
            .also { it.scheduleWithFixedDelay({ runCatching { look() } }, HeapWatch.CHECK_MS, HeapWatch.CHECK_MS, TimeUnit.MILLISECONDS) }
    }

    /** One look: [used] of [max] heap bytes at [nowMs]. Returns what it did. Internal: the tests call it with made-up numbers. */
    internal fun look(
        used: Long = Runtime.getRuntime().let { it.totalMemory() - it.freeMemory() },
        max: Long = Runtime.getRuntime().maxMemory(),
        nowMs: Long = System.currentTimeMillis(),
    ): HeapWatch.Decision {
        val (ns, d) = synchronized(this) { HeapWatch.decide(state, used, max, nowMs).also { state = it.first } }
        val items = if (d.level > 0) MemoryPlan.releases(d.level) else emptyList()
        var pruned: KiteStream.Pruned? = null
        // A release that lets the idle paths go prunes the stream itself (harder than the scheduled prune): one pass, not two.
        if (d.pruneStream && MemoryPlan.Item.IDLE_PATHS !in items) pruned = runCatching { KiteStream.pruneScheduled(nowMs) }.getOrNull()
        if (d.level > 0) {
            // Pressure, as after Android's trim: what waits under pressure does not load straight back what is let go here (review).
            MemoryTrim.markPressure(nowMs)
            val done = runCatching { MemoryTrim.release(items, d.level, kind = "heap watch (heap ${d.pct}% of its limit)") }.getOrDefault(emptyList())
            runCatching {
                Diag.record("health", "heap ${d.pct}% of its limit: letting go " + done.joinToString(", ") { it.words } + "; the position watch untouched")
            }
        }
        pruned?.takeIf { it.paths + it.candles + it.ticks > 0 }?.let {
            lastPrune = "the stream's last prune let go ${it.paths} paths, ${it.candles} instruments' candles, ${it.ticks} last ticks"
        }
        lastLine = "heap ${d.pct}% of its limit now (highest ${ns.peakPct}%)" + (lastPrune?.let { " · $it" } ?: "")
        return d
    }

    /** TEST ONLY: as a fresh process. */
    internal fun resetForTest() { synchronized(this) { state = HeapWatch.State() }; lastLine = null; lastPrune = null }
}
