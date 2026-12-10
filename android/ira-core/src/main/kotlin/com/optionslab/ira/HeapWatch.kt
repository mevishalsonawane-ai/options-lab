package com.optionslab.ira

/**
 * 10 Dec 2026 (Boss's out-of-memory crash at 10:35 on the DefaultExecutor thread, release 187d48c): the app's own look at its
 * Java heap, so memory is given back before the heap is full and not only when Android asks.
 *
 * The crash was a tiny allocation (a coroutine's delay() resuming) on a full heap: what filled it is elsewhere. Android's trim
 * calls ([MemoryPlan]) come when the PHONE runs short of memory, never when the app's own heap does, and a process kept by the
 * position watch's foreground service rarely gets one - so the price stream's memory of every instrument ever streamed
 * (tick paths, candles, last ticks: let go only by a trim) grew from day to day in a process that never restarted.
 *
 * Every [CHECK_MS] the app reads its heap (two numbers, no allocation) and asks [decide]:
 *  - every [STREAM_PRUNE_MS], the stream's instruments nothing follows are let go ([Decision.pruneStream]); what anything
 *    follows - the open positions, the live exits, the paper book, the armed arms' indices - never is;
 *  - from [HIGH_PCT] of the heap's limit, [MemoryPlan.RUNNING_MODERATE]'s items (the model and the small caches);
 *  - from [CRITICAL_PCT], every [MemoryPlan.Item] ([MemoryPlan.RUNNING_CRITICAL]);
 *  each at most once per [COOLDOWN_MS] for the same level or lower, so a heap that stays high is not trimmed in a loop.
 * [MemoryPlan.Never] holds here as for Android's trims: the position watch, its prices, its checks and their cadence are never
 * among what is let go. Pure; no Android, no clock.
 */
object HeapWatch {
    const val CHECK_MS = 30_000L
    const val STREAM_PRUNE_MS = 5 * 60_000L
    const val COOLDOWN_MS = 2 * 60_000L
    const val HIGH_PCT = 70
    const val CRITICAL_PCT = 85

    /** The last look's memory: when the stream was last pruned, and the last release (its time and level; 0: none). */
    data class State(val prunedAt: Long = 0L, val releasedAt: Long = 0L, val releasedLevel: Int = 0, val peakPct: Int = 0)

    /** What to do now: prune the stream's unfollowed instruments, and/or release [MemoryPlan.releases] of [level] (0: nothing). */
    data class Decision(val pruneStream: Boolean, val level: Int, val pct: Int)

    /** [used] of [max] bytes as a whole percent (0..100+); -1 when the limit is not known. */
    fun pct(used: Long, max: Long): Int =
        if (max <= 0 || max == Long.MAX_VALUE) -1 else ((used.coerceAtLeast(0) * 100) / max).toInt()

    /** The [MemoryPlan] level [pct] of the heap asks for (0: none). */
    fun levelFor(pct: Int): Int = when {
        pct >= CRITICAL_PCT -> MemoryPlan.RUNNING_CRITICAL
        pct >= HIGH_PCT -> MemoryPlan.RUNNING_MODERATE
        else -> 0
    }

    /** The look at [nowMs] with [used] of [max] heap bytes: what to do, and the state after it. */
    fun decide(s: State, used: Long, max: Long, nowMs: Long): Pair<State, Decision> {
        val p = pct(used, max)
        // A clock set back counts as due (never a stall until the clock catches up).
        val prune = s.prunedAt == 0L || nowMs - s.prunedAt !in 0 until STREAM_PRUNE_MS
        val want = if (p < 0) 0 else levelFor(p)
        val coolingDown = s.releasedAt > 0 && nowMs - s.releasedAt in 0 until COOLDOWN_MS && want <= s.releasedLevel
        val level = if (want == 0 || coolingDown) 0 else want
        // A release lets the stream's idle instruments go too (they are among its items at the critical level, and a high heap
        // is the time to do it anyway).
        val pruneNow = prune || level > 0
        val ns = s.copy(
            prunedAt = if (pruneNow) nowMs else s.prunedAt,
            releasedAt = if (level > 0) nowMs else s.releasedAt,
            releasedLevel = if (level > 0) level else s.releasedLevel,
            peakPct = maxOf(s.peakPct, p),
        )
        return ns to Decision(pruneNow, level, p)
    }
}
