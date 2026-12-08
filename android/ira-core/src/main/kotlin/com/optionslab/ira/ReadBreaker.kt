package com.optionslab.ira

/**
 * 2 Dec 2026 (Boss's diagnostics: at 13:44-13:46, while Zerodha did not answer, GET /portfolio/positions went about every 1-2 s, each
 * timing out after 5 s, with /user/margins and /user/profile beside it): one outage multiplied the requests. This remembers, per read
 * ([key]: the endpoint), the network failures in a row; after [OPEN_AFTER] of them it opens for [BASE_WAIT_MS], then twice as long on
 * each further failure, up to [MAX_WAIT_MS]. While it is open a caller that may be refused ([allow] with priority false: the entries',
 * screens', Jarvis's and warm-up reads) fails at once instead of sending another request; once the wait is over ONE such read goes as
 * the probe (the others still wait), and an answer from any read closes it.
 *
 * The stops' and exits' reads (priority true) are never refused - CLAUDE.md: open positions and their stops come first - but their
 * failures and answers count. Only network failures count ([failed]); Zerodha's own refusal or a lost login never opens it.
 * A refusal is a failure (never an empty answer), so every caller's "could not read" path stays as it was. Memory only; thread-safe;
 * no clock of its own ([clock]).
 */
class ReadBreaker(private val clock: () -> Long = { System.currentTimeMillis() }) {
    private class State(var fails: Int = 0, var waitMs: Long = 0, var openUntil: Long = 0)

    private val states = HashMap<String, State>()

    /** Reads refused so far (not sent), for the diagnostics. */
    @Volatile var refused = 0L
        private set

    /**
     * Null: [key]'s read may go now. Else how many ms are left before it may (a refusal, counted). [priority] (a stop's or an
     * exit's read): always null.
     */
    fun allow(key: String, priority: Boolean): Long? {
        if (priority) return null
        val now = clock()
        synchronized(this) {
            val s = states[key] ?: return null
            if (s.fails < OPEN_AFTER) return null
            if (now < s.openUntil) { refused++; return s.openUntil - now }
            // The wait is over: this read is the probe; the others wait for its answer (at most this wait again).
            s.openUntil = now + s.waitMs
            return null
        }
    }

    /** [key]'s read failed for the network (no answer, a timeout, a reset): counted, and the breaker opens or waits longer. */
    fun failed(key: String) {
        val now = clock()
        synchronized(this) {
            val s = states.getOrPut(key) { State() }
            s.fails++
            if (s.fails < OPEN_AFTER) return
            s.waitMs = if (s.waitMs <= 0) BASE_WAIT_MS else minOf(s.waitMs * 2, MAX_WAIT_MS)
            s.openUntil = now + s.waitMs
        }
    }

    /** [key]'s read was answered (Zerodha's refusal counts as an answer): closed. */
    fun answered(key: String) {
        synchronized(this) { states.remove(key) }
    }

    /** Every read closed, the count kept (a new login, or a test). */
    fun clear() { synchronized(this) { states.clear() } }

    /** The reads open now, with the seconds left: for the diagnostics ("" when none). */
    fun openLine(): String {
        val now = clock()
        return synchronized(this) {
            states.filter { it.value.fails >= OPEN_AFTER && it.value.openUntil > now }
                .entries.joinToString(", ") { "${it.key} ${(it.value.openUntil - now + 999) / 1000} s" }
        }
    }

    companion object {
        /** Network failures in a row before a read is held back. */
        const val OPEN_AFTER = 2
        const val BASE_WAIT_MS = 2_000L
        const val MAX_WAIT_MS = 15_000L
    }
}
