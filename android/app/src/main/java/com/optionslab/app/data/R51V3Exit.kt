package com.optionslab.app.data

import android.content.Context
import com.optionslab.app.security.SecurePrefs
import com.optionslab.engine.orb.R51V3
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

/**
 * 1 Dec 2026 (Boss: "Live, owner exception", R51's highest win-rate version; failed gates, Boss's exception): Bot settings' switch for
 * "R51 V3: step lock 45 + breadth gate" ([R51V3]) on R51 Donchian 20's NEW breaks, paper and live copy. The rule itself is the engine's; the
 * paper book ([PassedArmsHost]) gates a new R51 break by breadth15 and gives the trade the exit while this is on, and its live copy
 * ([ArmLive]) buys one lot and rests the -30% stop at Zerodha, modified up to the step lock worked out on its own fill. A trade keeps the
 * exit it entered with.
 *
 *  - OFF by default (a fresh phone, and after an erase).
 *  - ON takes the PIN: the gate only skips entries, but the exit holds a live trade with a wider stop (-30%, not -15%) and longer (45
 *    minutes, not 30) than R51's own exits - more live risk. OFF is one tap.
 *  - Every flip by Boss is in the Autopilot change timeline with an Undo ([com.optionslab.app.ira.Autopilot.logR51V3]); an Undo that turns it
 *    on takes the PIN (the change's live scope).
 *  - A backup carries only its "off" ([K_OFF_CARRIED]); its own key is under a private prefix (never carried nor taken from a file:
 *    [com.optionslab.ira.Upkeep]), so a restore can switch it off, never on.
 *
 * Memory only where the arms decide ([isOn]: no settings read on the paper or order path); the switch is read once in the background at
 * the start ([init]). Unread, it counts as off (R51's own entries and exits, as before).
 */
object R51V3Exit {
    /** This phone's switch (private: never in a backup). */
    internal const val K_ON = "r51V3.on"
    /** Boss's "off", the one part a backup carries (not under the private prefix): written with every off, removed with every on. */
    internal const val K_OFF_CARRIED = "armsR51V3Off"

    /** What [set] says when on is asked without the PIN. */
    const val PIN_ON = "Turning R51 V3 on changes how R51's live trades enter and exit (a wider stop, held longer; failed gates, Boss's " +
        "exception): it takes your PIN. Nothing changed."

    @Volatile private var on = false
    @Volatile private var loaded = false
    /** Boss changed the switch in this process (the start's late read never overrides it). */
    @Volatile private var switched = false
    private val lock = Any()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO + ScopeGuard.handler("R51V3Exit"))

    /** Bot settings' card: the switch and whether it was read. */
    data class View(val on: Boolean = false, val loaded: Boolean = false)
    private val _view = MutableStateFlow(View())
    val view: StateFlow<View> = _view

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

    /** The switch now, from memory (off until the start's read lands: R51's own entries and exits). */
    fun isOn(): Boolean = on

    private fun publish() { runCatching { _view.value = View(on, loaded) } }

    /** The diagnostics' and the shared settings' line. Memory only; no rupees. */
    fun line(): String = R51V3.DIAG + ": " + when {
        !loaded -> "not read yet (counts as off)"
        on -> "on - R51's new breaks need 4 of the 5 indices breaking the same way in the last 3 bars; 1 lot, stop -30 percent, step lock " +
            "from +1000 a lot, out after 45 minutes"
        else -> "off - R51's new breaks keep its own entries and exits"
    }

    /**
     * Boss's switch (Bot settings, or the change timeline's Undo with [log] false). Off: at once, one tap. On: only with [pinConfirmed].
     * What to say. A worker thread only.
     */
    fun set(on: Boolean, pinConfirmed: Boolean = false, log: Boolean = true): String {
        if (on && !pinConfirmed) return PIN_ON
        if (!loaded) load()
        synchronized(lock) {
            if (this.on == on) { switched = true; return "R51 V3 is already ${if (on) "on" else "off"}. Nothing changed." }
            this.on = on
            loaded = true
            switched = true
        }
        runCatching { SecurePrefs.putAllSoon(mapOf(K_ON to on, K_OFF_CARRIED to (if (on) null else true))) }
        runCatching { Diag.record("r51v3", "${R51V3.DIAG}: ${if (on) "off → on (by you, with your PIN)" else "on → off (by you)"}") }
        if (log) runCatching { com.optionslab.app.ira.Autopilot.logR51V3(on) }
        publish()
        return if (on) "On: R51's new breaks are taken only when 4 of the 5 indices broke the same way in the last 3 bars, and buy 1 lot " +
            "with a −30% stop and the step lock (+₹500 a lot once +₹1,000, then up ₹500 a step), out after 45 minutes; paper and live, " +
            "through every live gate. Open trades keep their exits."
        else "Off: R51's new breaks keep its own entries and exits. Open trades keep the exit they entered with."
    }

    /** Erase everything ([PersonalStores]): as a fresh phone - off. */
    fun wipe() {
        synchronized(lock) { on = false; loaded = true; switched = true }
        publish()
    }

    /** Whether Boss's "on" is still in memory (the erase's check). */
    internal fun holdsForErase(): Boolean = on

    /** TEST ONLY: as a fresh start would have it (read, [on]), nothing switched. */
    internal fun resetForTest(on: Boolean = false, loaded: Boolean = true) {
        synchronized(lock) { this.on = on; this.loaded = loaded; switched = false }
        publish()
    }
}
