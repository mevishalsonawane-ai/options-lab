package com.optionslab.app.data

import android.content.Context
import com.optionslab.app.security.SecurePrefs
import com.optionslab.engine.orb.LiqK75
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import java.time.LocalDate

/**
 * 1 Dec 2026 (Boss: "Highest win rate, 1 lot use this"; failed gates, Boss's exception): Bot settings' switch for "Liquidity K75: lock 750/250
 * + options-data gate + score skip, 1 lot" ([LiqK75]) on Liquidity 15+5's NEW signals, every book and index, paper and live. The rule itself is
 * the engine's; the Liquidity arm ([OrbArms]) reads this switch ONCE per pass (before its decisions), refuses a signal its gate or skip refuses
 * (logged and counted here; nothing goes to Zerodha), buys 1 lot of a signal they take and gives the trade the K75 exit (the -80% disaster
 * stop resting from the entry, the step lock moving it up, out after 30 minutes). A trade keeps the exit it entered with.
 *
 *  - OFF by default (a fresh phone, and after an erase).
 *  - ON takes the PIN: its gate and skip only refuse entries, but its exit adds live risk - no rule stop (only the -80% disaster stop; the
 *    research had none) and a lock that lets a trade give back to +₹500 a lot. OFF is one tap.
 *  - Every flip by Boss is in the Autopilot change timeline with an Undo ([com.optionslab.app.ira.Autopilot.logLiqK75]); an Undo that turns it
 *    on takes the PIN. Jarvis and voice can never turn it on (no PIN there): they only say it.
 *  - A backup carries only its "off" ([K_OFF_CARRIED]); its own key is under a private prefix (never carried nor taken from a file:
 *    [com.optionslab.ira.Upkeep]), so a restore can switch it off, never on.
 *
 * Memory only where the arms decide ([isOn]: no settings read on the order or tick path); the switch is read once in the background at the
 * start ([init]). Unread, it counts as off (Liquidity's own entries and exits, as before).
 */
object LiqK75Exit {
    /** This phone's switch (private: never in a backup). */
    internal const val K_ON = "liqK75.on"
    /** Boss's "off", the one part a backup carries (not under the private prefix): written with every off, removed with every on. */
    internal const val K_OFF_CARRIED = "armsLiqK75Off"

    /** What [set] says when on is asked without the PIN. */
    const val PIN_ON = "Turning Liquidity K75 on changes how Liquidity's live trades enter, size and exit (1 lot, no rule stop - only the " +
        "−80% disaster stop - a lock from +₹750 a lot, out after 30 minutes; failed gates, Boss's exception): it takes your PIN. Nothing changed."

    @Volatile private var on = false
    @Volatile private var loaded = false
    /** Boss changed the switch in this process (the start's late read never overrides it). */
    @Volatile private var switched = false
    private val lock = Any()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO + ScopeGuard.handler("LiqK75Exit"))

    /** Bot settings' card: the switch, whether it was read, and today's refusals (memory). */
    data class View(val on: Boolean = false, val loaded: Boolean = false, val gateToday: Int = 0, val skipToday: Int = 0,
                    val readToday: Int = 0, val takenToday: Int = 0, val failedToday: Int = 0,
                    /** 1 Dec 2026 (review): refused on a day the research never had (the index's expiry day, a short session). */
                    val dayToday: Int = 0)
    private val _view = MutableStateFlow(View())
    val view: StateFlow<View> = _view

    /**
     * Today's counts (memory only; a new day starts again): refused by the gate, by the skip, for an options read that failed or was not in
     * within the fill window, for a failure working out the inputs; taken.
     */
    private class Counts(val day: LocalDate, var gate: Int = 0, var skip: Int = 0, var read: Int = 0, var taken: Int = 0, var failed: Int = 0,
                         var notResearched: Int = 0)
    @Volatile private var counts: Counts? = null

    fun init(@Suppress("UNUSED_PARAMETER") context: Context) {
        if (com.optionslab.app.BuildConfig.GOLD) return
        scope.launch { load() }
    }

    /** The switch from the settings vault (a worker thread only): on only when this phone's switch says on and no carried "off" says off. */
    internal fun load() {
        val saved = runCatching { SecurePrefs.getBoolean(K_ON, false) && !SecurePrefs.getBoolean(K_OFF_CARRIED, false) }.getOrNull()
        synchronized(lock) {
            if (!switched && saved != null) on = saved
            loaded = true
        }
        publish()
    }

    /** Read once if the start's read has not landed (a worker thread only: Bot settings' card). */
    fun refresh() { if (!loaded) load() else publish() }

    /** The switch now, from memory (off until the start's read lands: Liquidity's own entries and exits). */
    fun isOn(): Boolean = on

    /** Whether the switch has been read since the start (an approval of a K75 signal waits until it is: [OrbArms]). */
    fun isLoaded(): Boolean = loaded

    /** The Liquidity pass's one read of the switch ([OrbArms.tick]): memory, counted for the tests. */
    fun forPass(): Boolean { passReads.incrementAndGet(); return on }

    /** TEST ONLY: how many passes read the switch ([forPass]). */
    internal val passReads = java.util.concurrent.atomic.AtomicInteger()

    private fun publish() {
        val c = counts?.takeIf { it.day == runCatching { Market.today() }.getOrNull() }
        runCatching { _view.value = View(on, loaded, c?.gate ?: 0, c?.skip ?: 0, c?.read ?: 0, c?.taken ?: 0, c?.failed ?: 0, c?.notResearched ?: 0) }
    }

    /**
     * One signal judged by the rule ([v]: its verdict) for the book [label] on [day]: counted for today and logged in the diagnostics (no
     * rupee figure). Memory and the diary's own thread only - safe under the arms' lock.
     */
    fun judged(label: String, day: LocalDate, v: LiqK75.Verdict) {
        synchronized(lock) {
            val c = counts?.takeIf { it.day == day } ?: Counts(day).also { counts = it }
            when (v.kind) {
                LiqK75.Kind.TAKEN -> c.taken++
                LiqK75.Kind.GATE -> c.gate++
                LiqK75.Kind.SKIP -> c.skip++
                LiqK75.Kind.READ -> c.read++
                LiqK75.Kind.FAILED -> c.failed++
                LiqK75.Kind.DAY -> c.notResearched++
            }
        }
        runCatching { Diag.record("liqk75", "$label: ${v.words}") }
        publish()
    }

    /** The diagnostics' and the shared settings' line. Memory only; no rupees. */
    fun line(): String = LiqK75.DIAG + ": " + when {
        !loaded -> "not read yet (counts as off)"
        on -> "on - Liquidity's new signals need the options-data gate (semi-volatility over ATM IV at 0.8128 or more) and a score of 0.3712 " +
            "or more; 1 lot; step lock from plus 750 a lot, steps of 250; only the minus 80 percent disaster stop; out after 30 minutes" +
            (counts?.let { c -> " (today: ${c.taken} taken, ${c.gate} refused by the gate, ${c.skip} by the score, ${c.read} for the options data, " +
                "${c.failed} for a failure, ${c.notResearched} on a day never researched)" } ?: "")
        else -> "off - Liquidity's new signals keep its own entries and exits"
    }

    /**
     * Boss's switch (Bot settings, or the change timeline's Undo with [log] false). Off: at once, one tap. On: only with [pinConfirmed].
     * What to say. A worker thread only.
     */
    fun set(on: Boolean, pinConfirmed: Boolean = false, log: Boolean = true): String {
        if (on && !pinConfirmed) return PIN_ON
        if (!loaded) load()
        synchronized(lock) {
            if (this.on == on) { switched = true; return "Liquidity K75 is already ${if (on) "on" else "off"}. Nothing changed." }
            this.on = on
            loaded = true
            switched = true
        }
        runCatching { SecurePrefs.putAllSoon(mapOf(K_ON to on, K_OFF_CARRIED to (if (on) null else true))) }
        runCatching { Diag.record("liqk75", "${LiqK75.DIAG}: ${if (on) "off → on (by you, with your PIN)" else "on → off (by you)"}") }
        if (log) runCatching { com.optionslab.app.ira.Autopilot.logLiqK75(on) }
        publish()
        return if (on) "On: Liquidity's new signals are taken only when the options-data gate and the score let them through; each buys 1 lot " +
            "(your Liquidity lots setting is not used for them), with only a −80% disaster stop and the step lock (+₹500 a lot once +₹750, then " +
            "up ₹250 a step), out after 30 minutes; every book, paper and live, through every live gate. Open trades keep their exits."
        else "Off: Liquidity's new signals keep its own entries and exits. Open trades keep the exit they entered with."
    }

    /** Erase everything ([PersonalStores]): as a fresh phone - off. */
    fun wipe() {
        synchronized(lock) { on = false; loaded = true; switched = true; counts = null }
        publish()
    }

    /** Whether Boss's "on" is still in memory (the erase's check). */
    internal fun holdsForErase(): Boolean = on

    /** TEST ONLY: as a fresh start would have it (read, [on]), nothing switched, no counts. */
    internal fun resetForTest(on: Boolean = false, loaded: Boolean = true) {
        synchronized(lock) { this.on = on; this.loaded = loaded; switched = false; counts = null }
        publish()
    }

    /** TEST ONLY: today's counts (gate, skip, read, taken; a failure is [failedForTest]). */
    internal fun countsForTest(): List<Int> = counts?.let { listOf(it.gate, it.skip, it.read, it.taken) } ?: listOf(0, 0, 0, 0)

    /** TEST ONLY: today's failures working out the inputs. */
    internal fun failedForTest(): Int = counts?.failed ?: 0

    /** TEST ONLY: today's refusals on a day the research never had. */
    internal fun dayForTest(): Int = counts?.notResearched ?: 0
}
