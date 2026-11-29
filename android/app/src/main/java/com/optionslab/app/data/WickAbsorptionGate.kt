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
 * 29 Nov 2026 (R195, PR 19): the opposing-wick filter on R72 Breadth Donchian and Liquidity 15+5. A break whose candle has an opposing
 * wick of 35% or more of its range (a call's upper wick, a put's lower wick; [com.optionslab.engine.orb.BreadthDonchianArm.passesAbsorptionGate],
 * [com.optionslab.engine.orb.LiquidityRules.passesAbsorptionGate]) is "absorbed".
 *
 * R195 found it helped both arms on 20 Nov 2024 - 13 Nov 2026 (R72 Rs 4,16,579 against Rs 3,56,892; Liquidity Rs 2,76,392 against
 * Rs 2,28,558; 1 lot, the app's exits), but on the same years the idea was chosen on: it has not passed the research gates. So, as
 * [LiquidityFreshBar] (CLAUDE.md: anything new that could skip a live trade starts in shadow, behind a switch that is off by default):
 *  - SHADOW by default: every entry goes exactly as before; each absorbed break is logged once ("would have skipped (opposing wick)")
 *    and counted for today on Bot settings' card.
 *  - ON (Boss's switch in Bot settings): a LIVE entry on an absorbed break is not made - Liquidity's live entry ([judge] with live), R72's
 *    live copy ([skipLive], from the mark its paper decision left with [markR72]). On only lowers risk, so it needs no PIN; OFF adds live
 *    entries back, so it takes the PIN.
 *  - PAPER is never skipped, on or off (the idea has not passed the gates): it is logged only.
 *
 * Memory only where the arms decide (under their locks: no settings read, no disk, no network); the switch is read once in the
 * background at the start ([init]), as [LiquidityFreshBar]. A mark lost to a restart lets that one live copy go as before (unknown is
 * never a skip).
 */
object WickAbsorptionGate {
    internal const val K_ON = "g.wickAbsorption.live"

    /** The card's and the diagnostics' name. */
    const val LABEL = "Opposing-wick filter (R72 and Liquidity)"
    /** The would-skip's words in the diary. */
    const val WOULD = "would have skipped (opposing wick)"

    @Volatile private var on = false
    @Volatile private var loaded = false
    /** Boss changed the switch in this process (the start's late read never overrides it). */
    @Volatile private var switched = false
    private val lock = Any()
    /** Today's absorbed breaks, by "book|bar": whether a live entry was skipped (true) or only logged (false). */
    private val seen = LinkedHashMap<String, Boolean>()
    /** Today's R72 breaks marked absorbed, by their decision key (PassedArmsHost's "day|source|index|bar|side"). */
    private val marks = LinkedHashSet<String>()
    private var seenDay: LocalDate? = null
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO + ScopeGuard.handler("WickAbsorptionGate"))

    /** Bot settings' card: the switch, whether it was read, today's counts. */
    data class View(val on: Boolean = false, val loaded: Boolean = false, val wouldSkipToday: Int = 0, val skippedToday: Int = 0)
    private val _view = MutableStateFlow(View())
    val view: StateFlow<View> = _view

    fun init(@Suppress("UNUSED_PARAMETER") context: Context) {
        if (com.optionslab.app.BuildConfig.GOLD) return
        scope.launch { load() }
    }

    /** The switch from the settings vault (a worker thread only). */
    internal fun load() {
        val saved = runCatching { SecurePrefs.getBoolean(K_ON, false) }.getOrNull()
        synchronized(lock) {
            if (!switched && saved != null) on = saved
            loaded = true
        }
        publish()
    }

    /** Read once if the start's read has not landed (a worker thread only: Bot settings' card). */
    fun refresh() { if (!loaded) load() else publish() }

    /** The switch now, from memory (off until the start's read lands: the shadow, which changes nothing). */
    fun isOn(): Boolean = on

    /** Today's day for the records, cleared when [day] is a new one. Under [lock]. */
    private fun dayOf(day: LocalDate) { if (seenDay != day) { seen.clear(); marks.clear(); seenDay = day } }

    /** Records [key] once for today: true the first time, or the first time it is applied after only being logged. Under [lock]. */
    private fun first(key: String, applied: Boolean): Boolean {
        val before = seen[key]
        seen[key] = applied || before == true
        if (seen.size > 500) seen.remove(seen.keys.first())
        return before == null || (applied && before == false)
    }

    /**
     * Liquidity 15+5: whether [book]'s entry on the bar starting at [bar] is skipped - only a [live] entry with the switch on, and only
     * when the bar is absorbed ([passed] false). Said once per book and bar and counted for today. Memory only; never throws (a failure
     * counts as not skipped: the entry goes as before).
     */
    fun judge(book: String, bar: LocalDateTime, passed: Boolean, live: Boolean): Boolean = runCatching {
        if (passed) return@runCatching false
        val applied = live && on
        val said = synchronized(lock) { dayOf(bar.toLocalDate()); first("$book|$bar", applied) }
        if (said) {
            runCatching {
                Diag.record("orb", "$book ${bar.toLocalTime()} bar: " + (if (applied) "live entry skipped (opposing wick >= 35%, filter on)"
                    else "$WOULD - ${if (live) "shadow: the live entry goes as before" else "paper: entered as before"}"))
            }
            publish()
        }
        applied
    }.getOrDefault(false)

    /**
     * R72: its paper decision on the break [key] (PassedArmsHost's decision key), at [bar] for [book]. An absorbed break ([passed] false)
     * is marked for its live copy ([absorbed], [skipLive]) and said once ("would have skipped" - the paper entry is never skipped); [say]
     * puts the same words in the arm's notes. What was said, or null. Memory only; never throws.
     */
    fun markR72(key: String, book: String, bar: LocalDateTime, passed: Boolean): String? = runCatching<String?> {
        if (passed) return@runCatching null
        val said = synchronized(lock) {
            dayOf(bar.toLocalDate())
            if (marks.size > 500) marks.remove(marks.first())
            marks.add(key)
            first("$book|$bar", false)
        }
        if (!said) return@runCatching null
        val words = "$book ${bar.toLocalTime()} break: $WOULD - paper enters as before; " +
            (if (on) "its live copy is not sent (filter on)" else "shadow: its live copy goes as before")
        runCatching { Diag.record("orb", words) }
        publish()
        words
    }.getOrNull()

    /** Whether any of [keys] (a paper entry's decision keys) is an R72 break marked absorbed today. Memory only. */
    fun absorbed(keys: List<String>): Boolean =
        runCatching { synchronized(lock) { keys.any { it in marks } } }.getOrDefault(false)

    /**
     * R72's live copy of an absorbed break ([ArmLive.Ask.wick]): not sent while the switch is on (counted as skipped, said once per [ref]);
     * off, it goes as before (its would-skip was counted at the paper decision). Memory only; never throws (a failure sends it as before).
     */
    fun skipLive(label: String, ref: String): Boolean = runCatching {
        if (!on) return@runCatching false
        val said = synchronized(lock) { first("$label|live|$ref", true) }   // keyed by its ref; the day is the paper decision's
        if (said) {
            runCatching { Diag.record("orb", "$label: live copy not sent (opposing wick >= 35%, filter on; the paper trade stays)") }
            publish()
        }
        true
    }.getOrDefault(false)

    private fun publish() {
        runCatching {
            val v = synchronized(lock) {
                // A skipped R72 live copy is counted once as skipped; its paper decision's "would have skipped" stays counted too.
                View(on, loaded, seen.values.count { !it }, seen.values.count { it })
            }
            _view.value = v
        }
    }

    /**
     * Boss's switch (Bot settings). On only lowers risk: at once. Off adds live entries back: it takes [pinConfirmed] (the card asks the
     * PIN). What to say. A worker thread only.
     */
    fun set(on: Boolean, pinConfirmed: Boolean = false): String {
        if (!on && !pinConfirmed) return "Turning the opposing-wick filter off lets live R72 and Liquidity entries on such candles go again: it takes your PIN. Nothing changed."
        if (!loaded) load()
        synchronized(lock) {
            if (this.on == on) return "The opposing-wick filter is already ${if (on) "on" else "off (shadow)"}."
            this.on = on
            loaded = true
            switched = true
        }
        runCatching { SecurePrefs.putAllSoon(mapOf(K_ON to on)) }
        runCatching { Diag.record("orb", "$LABEL: ${if (on) "shadow → on" else "on → shadow"} (by you)") }
        publish()
        return if (on) "On: a live R72 or Liquidity entry on a candle with a 35%+ opposing wick is not sent; paper enters as before."
        else "Off: in shadow - such entries go to Zerodha as before; each is logged."
    }

    /** Erase everything ([PersonalStores]): as on a fresh phone - off, nothing seen or marked. */
    fun wipe() {
        synchronized(lock) {
            on = false; loaded = true; switched = true
            seen.clear(); marks.clear(); seenDay = null
        }
        publish()
    }

    /** Whether Boss's choice or today's record is still in memory (the erase's check). */
    internal fun holdsForErase(): Boolean = on || synchronized(lock) { seen.isNotEmpty() || marks.isNotEmpty() }

    /** TEST ONLY: as a fresh start would have it (read, [on]), nothing switched, nothing seen. */
    internal fun resetForTest(on: Boolean = false, loaded: Boolean = true) {
        synchronized(lock) {
            this.on = on; this.loaded = loaded; switched = false
            seen.clear(); marks.clear(); seenDay = null
        }
        publish()
    }
}
