package com.optionslab.app.data

import android.content.Context
import com.optionslab.app.security.SecurePrefs
import com.optionslab.engine.orb.R72Combo
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

/**
 * 1 Dec 2026 (Boss: "Live, owner exception, 2/1 lots"; failed gates, Boss's exception): Bot settings' switch for "R72 combo: lock 1500/1000
 * 90 + 5-min move gate + 2/1 lots" ([R72Combo]) on R72 Breadth Donchian's NEW breaks, paper and live copy. The rule itself is the engine's;
 * the paper book ([PassedArmsHost]) gates a new R72 break by its 5-minute index move, sizes it and gives the trade the exit while this is on,
 * and its live copy ([ArmLive]) buys the sizing's lots (2 or 1, never more than Boss's lots setting, then the free-cash cut) and rests the
 * -80% disaster stop at Zerodha, modified up to the step lock worked out on its own fill. A trade keeps the exit it entered with.
 *
 *  - OFF by default (a fresh phone, and after an erase).
 *  - ON takes the PIN: the gate only skips entries, but the combo adds live risk - 2 lots, and no rule stop (only the -80% disaster stop;
 *    the research had none), held up to 90 minutes. OFF is one tap.
 *  - Every flip by Boss is in the Autopilot change timeline with an Undo ([com.optionslab.app.ira.Autopilot.logR72Combo]); an Undo that turns it
 *    on takes the PIN (the change's live scope). Jarvis and voice can never turn it on (no PIN there): they only say it.
 *  - A backup carries only its "off" ([K_OFF_CARRIED]); its own key is under a private prefix (never carried nor taken from a file:
 *    [com.optionslab.ira.Upkeep]), so a restore can switch it off, never on.
 *
 * Memory only where the arms decide ([isOn]: no settings read on the paper or order path); the switch is read once in the background at
 * the start ([init]). Unread, it counts as off (R72's own entries and exits, as before).
 */
object R72ComboExit {
    /** This phone's switch (private: never in a backup). */
    internal const val K_ON = "r72Combo.on"
    /** Boss's "off", the one part a backup carries (not under the private prefix): written with every off, removed with every on. */
    internal const val K_OFF_CARRIED = "armsR72ComboOff"

    /** What [set] says when on is asked without the PIN. */
    const val PIN_ON = "Turning the R72 combo on changes how R72's live trades enter, size and exit (2 lots, no rule stop, held up to 90 " +
        "minutes; failed gates, Boss's exception): it takes your PIN. Nothing changed."

    @Volatile private var on = false
    @Volatile private var loaded = false
    /** Boss changed the switch in this process (the start's late read never overrides it). */
    @Volatile private var switched = false
    private val lock = Any()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO + ScopeGuard.handler("R72ComboExit"))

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

    /** The switch now, from memory (off until the start's read lands: R72's own entries and exits). */
    fun isOn(): Boolean = on

    private fun publish() { runCatching { _view.value = View(on, loaded) } }

    /** The diagnostics' and the shared settings' line. Memory only; no rupees. */
    fun line(): String = R72Combo.DIAG + ": " + when {
        !loaded -> "not read yet (counts as off)"
        on -> "on - R72's new breaks need the index's 5-minute move its way at 0.102 percent or more; 2 lots or 1 by the sizing model (never " +
            "more than the lots setting); step lock from +1500 a lot, steps of 1000; only the minus 80 percent disaster stop; out after 90 minutes"
        else -> "off - R72's new breaks keep its own entries and exits"
    }

    /**
     * Boss's switch (Bot settings, or the change timeline's Undo with [log] false). Off: at once, one tap. On: only with [pinConfirmed].
     * What to say. A worker thread only.
     */
    fun set(on: Boolean, pinConfirmed: Boolean = false, log: Boolean = true): String {
        if (on && !pinConfirmed) return PIN_ON
        if (!loaded) load()
        synchronized(lock) {
            if (this.on == on) { switched = true; return "The R72 combo is already ${if (on) "on" else "off"}. Nothing changed." }
            this.on = on
            loaded = true
            switched = true
        }
        runCatching { SecurePrefs.putAllSoon(mapOf(K_ON to on, K_OFF_CARRIED to (if (on) null else true))) }
        runCatching { Diag.record("r72combo", "${R72Combo.DIAG}: ${if (on) "off → on (by you, with your PIN)" else "on → off (by you)"}") }
        if (log) runCatching { com.optionslab.app.ira.Autopilot.logR72Combo(on) }
        publish()
        return if (on) "On: R72's new breaks are taken only when the index moved 0.102% or more its way in the 5 minutes before, and live " +
            "copies buy 2 lots (1 when the sizing model scores the break low; never more than your lots setting), with only a −80% disaster " +
            "stop and the step lock (+₹500 a lot once +₹1,500, then up ₹1,000 a step), out after 90 minutes; paper and live, " +
            "through every live gate. Open trades keep their exits."
        else "Off: R72's new breaks keep its own entries and exits. Open trades keep the exit they entered with."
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
