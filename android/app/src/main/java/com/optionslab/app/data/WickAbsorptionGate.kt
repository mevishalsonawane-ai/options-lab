package com.optionslab.app.data

import android.content.Context
import com.optionslab.app.security.SecurePrefs
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.LocalDateTime

/**
 * Opposing-wick absorption gate (R195: oppWick < 0.35 on R72 Breadth Donchian and Liquidity 15+5).
 * Follows the exact LiquidityFreshBar shadow-first safety pattern (CLAUDE.md):
 * - OFF by default (shadow): entries proceed unchanged; each absorbed bar is logged ONCE per day
 *   ("would have skipped (opposing wick)") in diagnostics and arm notes, and counted on Bot settings' card.
 * - ON (Boss's switch in Bot settings): skips absorbed entries (oppWick >= 35%). Turning on only lowers
 *   risk (needs no PIN); turning off restores those entries (takes the app PIN).
 * - Persisted via SecurePrefs ([K_ON]) and read in the background at app start ([init]).
 */
object WickAbsorptionGate {
    internal const val K_ON = "g.wickAbsorption.live"
    const val LABEL = "Opposing-wick absorption filter"
    const val WOULD = "would have skipped (opposing wick)"

    @Volatile private var on = false
    @Volatile private var loaded = false
    @Volatile private var switched = false
    private val lock = Any()
    private val seen = LinkedHashMap<String, Boolean>()
    private var seenDay: LocalDate? = null
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO + ScopeGuard.handler("WickAbsorptionGate"))

    data class View(
        val on: Boolean = false,
        val loaded: Boolean = false,
        val wouldSkipToday: Int = 0,
        val skippedToday: Int = 0,
    )

    private val _view = MutableStateFlow(View())
    val view: StateFlow<View> = _view

    fun init(@Suppress("UNUSED_PARAMETER") context: Context) {
        if (com.optionslab.app.BuildConfig.GOLD) return
        scope.launch { load() }
    }

    internal fun load() {
        val saved = runCatching { SecurePrefs.getBoolean(K_ON, false) }.getOrNull()
        synchronized(lock) {
            if (!switched && saved != null) on = saved
            loaded = true
        }
        publish()
    }

    fun refresh() {
        if (!loaded) load() else publish()
    }

    fun isOn(): Boolean = on
    fun isEnabled(): Boolean = on

    fun setEnabled(enabled: Boolean) {
        synchronized(lock) {
            on = enabled
            loaded = true
            switched = true
        }
        publish()
    }

    private fun dayOf(day: LocalDate) {
        if (seenDay != day) {
            seen.clear()
            seenDay = day
        }
    }

    /**
     * Judges an opposing-wick check ([passed] = true means clean bar, false means oppWick >= 35%).
     * Returns `true` to allow the entry (clean bar, or shadow mode while off), and `false` only when
     * the switch is ON and [passed] is `false`. Deduplicated per (armLabel, barTime) per day.
     */
    fun judge(
        armLabel: String,
        barTime: LocalDateTime,
        passed: Boolean,
        onShadowNote: ((String) -> Unit)? = null,
    ): Boolean = runCatching {
        if (passed) return true
        val applied = on
        val key = "$armLabel|$barTime"
        val first = synchronized(lock) {
            dayOf(barTime.toLocalDate())
            val before = seen[key]
            seen[key] = applied || before == true
            if (seen.size > 500) seen.remove(seen.keys.first())
            before == null || (applied && before == false)
        }
        if (first) {
            val msg = if (applied) {
                "$armLabel ${barTime.toLocalTime()} bar: skipped (opposing wick >= 35%, filter on)"
            } else {
                "$armLabel ${barTime.toLocalTime()} bar: $WOULD (opposing wick >= 35%; shadow, off by default)"
            }
            runCatching { Diag.record("orb", msg) }
            if (!applied) runCatching { onShadowNote?.invoke(msg) }
            publish()
        }
        !applied
    }.getOrDefault(true)

    fun judge(armLabel: String, barLabel: String, passed: Boolean): Boolean =
        judge(armLabel, LocalDateTime.of(LocalDate.now(), java.time.LocalTime.MIDNIGHT), passed, null)

    private fun publish() {
        runCatching {
            val v = synchronized(lock) {
                View(on, loaded, seen.values.count { !it }, seen.values.count { it })
            }
            _view.value = v
        }
    }

    fun set(on: Boolean, pinConfirmed: Boolean = false): String {
        if (!on && !pinConfirmed) {
            return "Turning the opposing-wick filter off lets >= 35% wick entries go again: it takes your PIN."
        }
        if (!loaded) load()
        synchronized(lock) {
            if (this.on == on) return "The opposing-wick filter is already ${if (on) "on" else "off (shadow)"}."
            this.on = on
            loaded = true
            switched = true
        }
        runCatching { SecurePrefs.putAllSoon(mapOf(K_ON to on)) }
        runCatching { Diag.record("orb", "$LABEL: ${if (on) "shadow -> on" else "on -> shadow"} (by you)") }
        publish()
        return if (on) {
            "On: R72 and Liquidity 15+5 entries on >= 35% opposing-wick candles are skipped."
        } else {
            "Off (shadow): such entries go as before; each is logged and counted."
        }
    }

    fun wipe() {
        synchronized(lock) {
            on = false
            loaded = true
            switched = true
            seen.clear()
            seenDay = null
        }
        publish()
    }

    internal fun holdsForErase(): Boolean = on || synchronized(lock) { seen.isNotEmpty() }

    internal fun resetForTest(on: Boolean = false, loaded: Boolean = true) {
        synchronized(lock) {
            this.on = on
            this.loaded = loaded
            switched = false
            seen.clear()
            seenDay = null
        }
        publish()
    }
}
