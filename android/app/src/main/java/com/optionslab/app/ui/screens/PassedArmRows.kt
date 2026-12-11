package com.optionslab.app.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.optionslab.app.data.PassedArmsHost
import com.optionslab.app.data.WatchlistHost
import com.optionslab.app.ui.components.Rule
import com.optionslab.app.ui.theme.LocalPalette
import com.optionslab.app.ui.theme.Type
import com.optionslab.engine.orb.AiSelArm
import com.optionslab.engine.orb.BreadthDonchianArm
import com.optionslab.engine.orb.DonchianArm
import com.optionslab.engine.orb.OovArm
import com.optionslab.engine.orb.PassedArms
import com.optionslab.engine.orb.Solo2
import com.optionslab.engine.orb.Watchlist
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import java.util.Locale

/**
 * The paper arms that passed research on Home's Strategies card (15 Oct, Boss: "Both"; [PassedArmsHost]): R51 Donchian 20,
 * R52 Open outside value, Solo 2.0 and (16 Oct) R72 Breadth Donchian - whose dialog also carries its risk line and Boss's
 * comparison with R51 Donchian 20 on the same days - and (11 Dec 2026, Boss: "Add it to paper, and whenever i click live, it should go
 * live") "AI picks, small target (R250)" ([AiSelArm]): its row and dialog say what it is, its research record, that it is a paper /
 * forward test, and that live it trades only with its own Trade live switch on. COMPACT (Boss, 15 Oct): each row shows only its name, one short status line (on / off,
 * paper, today's state) and its key numbers (record, P&L, forward-test progress), with its Off switch. A tap on the NAME opens
 * a small dialog with the explanation - its settings, research id and result, its forward-test bar and the "paper only"
 * label - and one OK button. Reads [PassedArmsHost.view] (memory only); every change goes through the host off the main thread.
 */
@Composable
internal fun PassedArmRows() {
    val v by PassedArmsHost.view.collectAsState(Dispatchers.Main.immediate)
    val scope = rememberCoroutineScope()
    LaunchedEffect(Unit) { kotlinx.coroutines.withContext(Dispatchers.IO) { runCatching { PassedArmsHost.refresh() } } }
    // 19 Nov (Boss's choice): R51 / R72's automatic stops that are off, on their rows.
    val stops by com.optionslab.app.data.ArmAutoStopsHost.view.collectAsState(Dispatchers.Main.immediate)
    PassedArmsHost.SOURCES.forEach { s ->
        PassedArmRowContent(s, v, stops.rowLine(s)) { on ->
            scope.launch(Dispatchers.IO) { runCatching { PassedArmsHost.setArmed(s, on) } }
        }
    }
}

private fun rs(x: Double) = (if (x < 0) "−₹" else "+₹") + "%,.0f".format(Locale.ENGLISH, kotlin.math.abs(x))

// (11 Dec 2026: the AI arm named in each - it never falls through to Solo 2.0's words.)
internal fun passedRules(source: String): String = when (source) {
    DonchianArm.SOURCE -> DonchianArm.RULES
    BreadthDonchianArm.SOURCE -> BreadthDonchianArm.RULES
    OovArm.SOURCE -> OovArm.RULES + ". " + OovArm.STOP_ADDED
    AiSelArm.SOURCE -> AiSelArm.WHAT + ". " + AiSelArm.RULES
    else -> Solo2.RULES + ". " + Solo2.RETRAIN_TODO
}

internal fun passedRecord(source: String): String = when (source) {
    DonchianArm.SOURCE -> DonchianArm.RECORD
    BreadthDonchianArm.SOURCE -> BreadthDonchianArm.RECORD
    OovArm.SOURCE -> OovArm.RECORD
    AiSelArm.SOURCE -> AiSelArm.RECORD
    else -> Solo2.RECORD
}

/** 30 Oct (Boss: "If i switch any arm off, it should be always run in shadow"): an arm that is off, on its row. */
internal val RECORD_ONLY_ROW = com.optionslab.ira.PassedArmsTalk.RECORD_ONLY_WORDS.replaceFirstChar { it.uppercase() }

/** The short status line: on / record only / off, paper, today's state. */
internal fun passedStatusLine(source: String, v: PassedArmsHost.View): String {
    val t = v.todayOf(source)
    val state = when {
        v.paused[source] != null && !v.on(source) && t.none { it.open } -> "switched itself off (forward test)"
        // 19 Oct: what it "holds" in record only is a would-be trade, said so.
        // (11 Dec 2026: the AI arm's own-book trade is a real one, [PassedArmsHost.Pos.real] - never said "would-be".)
        t.any { it.open } -> "holding ${t.count { it.open }}" + t.count { it.open && !it.real }.let { n -> if (n > 0) " ($n would-be)" else "" }
        t.isNotEmpty() -> "${t.size} trade${if (t.size == 1) "" else "s"} today, ${rs(v.todayPnl(source))}"
        else -> "no trade today"
    }
    // 16 Oct (R73 review): breaks R51's Supertrend filter skipped today because it could not judge them, said on the row.
    val unjudged = if (source == DonchianArm.SOURCE && v.stOn && v.stUnjudged > 0) " · ${v.stUnjudged} not judged by Supertrend" else ""
    // 1 Dec 2026 (Boss's exception): R52's step-lock exit on its row while it is on (memory only).
    val r52 = if (source == OovArm.SOURCE && com.optionslab.app.data.R52StepLockExit.isOn()) " · ${com.optionslab.engine.orb.R52StepLock.LABEL} on" else ""
    // 1 Dec 2026 (Boss's exception): R51 V3 (step lock 45 + breadth gate) on R51's row while it is on (memory only).
    val r51 = if (source == DonchianArm.SOURCE && com.optionslab.app.data.R51V3Exit.isOn()) " · ${com.optionslab.engine.orb.R51V3.LABEL} on" else ""
    // 1 Dec 2026 (Boss's exception): the R72 combo on R72's row while it is on (memory only).
    val r72 = if (source == com.optionslab.engine.orb.BreadthDonchianArm.SOURCE && com.optionslab.app.data.R72ComboExit.isOn())
        " · ${com.optionslab.engine.orb.R72Combo.LABEL} on" else ""
    // 11 Dec 2026 (the AI arm): why it takes no entry now - its model could not be read, or its 20 earlier sessions are short or stale.
    val ai = if (source == AiSelArm.SOURCE) v.aiBlocked?.let { " · no entry: $it" }.orEmpty() else ""
    // (11 Dec 2026, the safety review: the AI arm's paper trades are in its own book, and its Trade live switch is said as it is.)
    val on = if (source == AiSelArm.SOURCE) "On · paper (its own book) · Trade live ${aiLiveState().short}" else "On · paper + its live switch"
    return (if (v.on(source)) on else RECORD_ONLY_ROW) + " · " + state + unjudged + r52 + r51 + r72 + ai
}

/** 11 Dec 2026 (the safety review): the AI arm's own Trade live switch as it is now, in words for its row ([short]) and its dialog ([long]). */
internal class AiLiveState(val short: String, val long: String)

/**
 * The AI arm's Trade live switch now, from memory ([com.optionslab.app.data.ArmLive.view]): on, off, or not read yet - never "off until
 * you switch it on" after Boss has switched it on.
 */
internal fun aiLiveState(): AiLiveState {
    val v = runCatching { com.optionslab.app.data.ArmLive.view.value }.getOrNull()
    return when {
        v == null || !v.loaded -> AiLiveState("not read yet", "whose state is not read yet")
        v.on(AiSelArm.SOURCE) -> AiLiveState("on", "which is ON now (you switched it on with your PIN; off is one tap)")
        else -> AiLiveState("off", "which is off now (it starts off; on takes your PIN)")
    }
}

/** The key numbers: its own record, the index reported apart, the forward test's progress. */
internal fun passedNumbersLine(source: String, v: PassedArmsHost.View): String {
    val c = v.closedOf(source)
    val ap = c.filter { it.index == PassedArmsHost.apart(source) }
    val n = if (source == Solo2.SOURCE) "${minOf(c.size, 60)}/60" else "${minOf(c.size, PassedArms.ForwardBar.TRADES)}/${PassedArms.ForwardBar.TRADES}"
    // 19 Oct: the would-be trades (record only, the twin rule, the cap: never bought) counted apart within that record.
    val wb = v.wouldBeOf(source)
    val apartWb = if (wb.isEmpty()) "" else " (${wb.size} would-be, ${rs(wb.sumOf { it.net ?: 0.0 })})"
    // (11 Dec 2026: the AI arm has no index reported apart.)
    val apart = if (PassedArmsHost.apart(source).isEmpty()) "" else " · ${PassedArmsHost.apart(source)} ${rs(ap.sumOf { it.net ?: 0.0 })}"
    // 11 Dec 2026 (the safety review): the AI arm's record is its own-book trades - their count, their net after the sandbox's charges
    // and how many won - said with where they are kept; its would-be trades (switched off, an expiry day) apart, never mixed in.
    if (source == AiSelArm.SOURCE) {
        val real = c.filter { it.real }
        val won = if (real.isEmpty()) "" else ", %.0f%% won".format(Locale.ENGLISH, 100.0 * real.count { (it.net ?: 0.0) > 0 } / real.size)
        val wbApart = if (wb.isEmpty()) "" else " · ${wb.size} would-be apart, ${rs(wb.sumOf { it.net ?: 0.0 })}"
        return "${real.size} closed, ${rs(real.sumOf { it.net ?: 0.0 })} after charges$won · ${AiSelArm.OWN_BOOK}$wbApart · forward test " +
            "${minOf(real.size, PassedArms.ForwardBar.TRADES)}/${PassedArms.ForwardBar.TRADES}"
    }
    return "${c.size} closed$apartWb, ${rs(c.sumOf { it.net ?: 0.0 })}$apart · forward test $n"
}

/** 6 Nov (R151 Amendment E, a shadow log): R51's picker in R51's dialog - its rule, record and what it has scored ([closed]: R51's). */
private fun r51PickerLine(closed: List<PassedArmsHost.Pos>): String {
    val p = com.optionslab.engine.orb.R51Picker
    val words = PassedArmsHost.pickerWords(true, closed, { rs(it) }, p.LABEL, p::takes, p.STATUS)
    return "${p.LABEL} on (${p.STATUS}): an R51 break it scores under ${p.THRESHOLD} is skipped, on paper and live (kept as a would-be " +
        "trade); one it cannot score yet is taken. ${p.RECORD}. $words."
}

/**
 * 15 Nov (Boss's exception): the breakeven at +10% on [source]'s new trades in words, when it is [on] and covers it; else null. 16 Nov: with
 * the fourth version's lock for the arm (R51 / R72's step lock, Liquidity's breakeven at +₹1,000) and its R186 record.
 */
internal fun stepTrailLine(source: String, on: Boolean, lock: Boolean = true): String? = if (!on || !com.optionslab.engine.orb.StepTrail.covers(source)) null
    else with(com.optionslab.engine.orb.StepTrail) {
        // 16 Nov (review): the fourth version only while its own switch is on ([lock]); else V4 alone, as new trades get it.
        if (lock) "${labelOf(lockFor(source))} on: $RULE; $LOCK_RULE. $LOCK_RECORD. Before it: $RECORD. " +
            "Live trades take their own on their live fill and lots; switch it off in Bot settings (PIN)."
        else "$LABEL on: $RULE. $RECORD. Live trades take their own on their live fill and lots; switch it off in Bot settings (PIN)."
    }

/** What the name's dialog says: the label, settings, research id and result, new trades' exits, the forward-test bar, the signal source. */
internal fun passedExplanation(source: String, v: PassedArmsHost.View): List<String> = listOfNotNull(
    // (11 Dec 2026: the AI arm's own line - R250's bar, a paper / forward test, live only with its own Trade live switch.)
    PassedArmsHost.passed(source),
    "Research: ${PassedArmsHost.research(source)}. ${passedRecord(source)}.",
    // 16 Oct (R73 review): R51's rules say its Supertrend filter when it is on, with the filter's own research record.
    (if (source == DonchianArm.SOURCE) DonchianArm.rules(v.stOn) else passedRules(source)) + ".",
    if (source == DonchianArm.SOURCE && v.stOn) DonchianArm.ST_RECORD + "." else null,
    // 1 Dec 2026 (Boss's exception): R52's step-lock exit while it is on, labelled, with its rule and record.
    if (source == OovArm.SOURCE && com.optionslab.app.data.R52StepLockExit.isOn())
        "${com.optionslab.engine.orb.R52StepLock.LABEL} on for new trades: ${com.optionslab.engine.orb.R52StepLock.RULE}. ${com.optionslab.engine.orb.R52StepLock.RECORD}." else null,
    // 1 Dec 2026 (Boss's exception): R51 V3 while it is on, labelled, with its rule and record.
    if (source == DonchianArm.SOURCE && com.optionslab.app.data.R51V3Exit.isOn())
        "${com.optionslab.engine.orb.R51V3.LABEL} on for new breaks: ${com.optionslab.engine.orb.R51V3.RULE}. ${com.optionslab.engine.orb.R51V3.RECORD}." else null,
    // 1 Dec 2026 (Boss's exception): the R72 combo while it is on, labelled, with its rule, record and the disaster stop's measured effect.
    if (source == com.optionslab.engine.orb.BreadthDonchianArm.SOURCE && com.optionslab.app.data.R72ComboExit.isOn())
        "${com.optionslab.engine.orb.R72Combo.LABEL} on for new breaks: ${com.optionslab.engine.orb.R72Combo.RULE}. ${com.optionslab.engine.orb.R72Combo.RECORD}; " +
            "${com.optionslab.engine.orb.R72Combo.STOP_RECORD}." else null,
    // 16 Oct (R72): its risk line, and the point of running it beside Donchian - the two on the same days.
    if (source == BreadthDonchianArm.SOURCE) "Risk: ${BreadthDonchianArm.RISK}." else null,
    // 1 Nov (Boss: "Make the change the arms"): R72's wide-day skip and R52's 09:25 exit, when on, with their records (paper; live in shadow).
    if (source == BreadthDonchianArm.SOURCE && v.wideOn) "Wide-day skip on: ${BreadthDonchianArm.WIDE_RULE}; ${BreadthDonchianArm.WIDE_RECORD}. " +
        "Paper only: while it may be copied live its breaks are taken and the skip is only logged." else null,
    // 6 Nov (Boss's exception, CLAUDE.md): R151's picker, acting on paper and live, when on, with its record and what it has done so far.
    if (source == BreadthDonchianArm.SOURCE && v.pickOn) "${com.optionslab.engine.orb.R72Picker.LABEL} on (" +
        "${com.optionslab.engine.orb.R72Picker.STATUS}): ${com.optionslab.engine.orb.R72Picker.RULE}. ${com.optionslab.engine.orb.R72Picker.RECORD}. " +
        "${PassedArmsHost.pickerWords(true, v.closedOf(source), m = { rs(it) })}." else null,
    // 6 Nov (Boss: "Do whatever you recommend", on R51): R150 B's W20, a log only, when on, with its record and what it has labelled.
    if (source == DonchianArm.SOURCE && v.w20On) "${com.optionslab.engine.orb.W20Rule.LABEL} on (${com.optionslab.engine.orb.W20Rule.STATUS}): " +
        "${com.optionslab.engine.orb.W20Rule.RULE}. ${com.optionslab.engine.orb.W20Rule.RECORD}. " +
        "${PassedArmsHost.w20Words(true, v.closedOf(source)) { rs(it) }}." else null,
    // 6 Nov (R151 Amendment E): R51's picker, under the same switch (a log only).
    if (source == DonchianArm.SOURCE && v.pickOn) r51PickerLine(v.closedOf(source)) else null,
    if (source == OovArm.SOURCE && v.np5On) "09:25 exit on: ${OovArm.NO_PROGRESS_RULE}; ${OovArm.NO_PROGRESS_RECORD}. " +
        "Paper only: a trade that may be copied live keeps the plain exits and the early exit is only logged." else null,
    if (source == BreadthDonchianArm.SOURCE) v.comparison() + "." else null,
    // 16 Oct: the premium exits NEW trades enter with (the 30-60-100 lock and R66's +5% once +25%, Boss's choices; paper only).
    // 11 Dec 2026: never said of the AI arm - its exits are R250's own alone - which says its inputs today and how it goes live instead.
    if (source == AiSelArm.SOURCE) "Its exits are its own alone: stop −15%, target +10% on the premium, out after 30 minutes, square-off 15:15; " +
        "no ladder, filter or picker. On an index's own expiry day it takes no entry on that index (${AiSelArm.EXPIRY_DAY}): the pick is " +
        "kept as a would-be trade, counted apart. Its paper trades are kept in ${AiSelArm.OWN_BOOK}: priced at the ask it would pay and the " +
        "bid it would get, with the sandbox's charges, so they never take an option, a place under the same-direction cap or a daily limit " +
        "from another arm; it yields to the other arms, never the other way round."
    else com.optionslab.ira.PassedArmsTalk.exitsWords(v.lockOn, v.l25On) + ".",
    if (source == AiSelArm.SOURCE) "Its inputs today: " + (v.aiInputs.takeIf { it.isNotEmpty() }?.joinToString("; ") ?: "not read yet") + "." else null,
    if (source == AiSelArm.SOURCE) AiSelArm.LIVE_WORDS + "." else null,
    // 15 Nov (Boss's exception, CLAUDE.md): R51 / R72's breakeven rule, when on (Bot settings), with R152's record.
    stepTrailLine(source, com.optionslab.app.data.StepTrailExits.isOn(), com.optionslab.app.data.StepTrailExits.lockOn()),
    PassedArms.SIGNAL_INDEX + ".",
    (if (source == Solo2.SOURCE) Solo2.bar() else PassedArms.ForwardBar.BAR) + ".",
    v.forwardLine(source) + ".",
    v.paused[source]?.let { "It switched itself off: $it. Switching it back on is your choice." },
    // 30 Oct: what off means now (shadow).
    if (v.recording(source)) "$RECORD_ONLY_ROW: its signals are still decided on the index; each is kept as a would-be trade, closed by its own " +
        "exits and counted apart. Nothing is bought, on paper or live." else
        // (11 Dec 2026: the AI arm's own Trade live switch starts off.)
        if (source == AiSelArm.SOURCE) "On: it trades on paper, in ${AiSelArm.OWN_BOOK}. Live only through your live gates - Live with your " +
            "PIN, AI trades go live, and its own Trade live switch, ${aiLiveState().long}."
        else "On: it buys on paper, and live only through your live gates (Live with your PIN, AI trades go live, its own Trade live switch).",
) + (if (source == Solo2.SOURCE) soloDecisions(v) else emptyList())

/**
 * Solo 2.0's own words for today's decisions (15 Oct, Boss: Solo explains itself): each candidate it took or skipped, with
 * the inputs that raised and lowered its score most, then the concepts it does NOT use, labelled as context. Explanation
 * only: the words are made from the numbers it already scored and never change what it trades.
 */
internal fun soloDecisions(v: PassedArmsHost.View): List<String> =
    (if (v.scores.isEmpty()) listOf("Today's decisions: none yet (it decides at each setup's entry minute).")
    else listOf("Today's decisions (its score against its bar; the words say what moved the score most):") + v.scores.map { "• $it." }) + (Solo2.CONTEXT_NOTE + ".")

/**
 * One arm's compact row from plain state ([v]) and its switch callback. 30 Oct (Boss: "dont keep any in paper only or record only"):
 * on or off - off runs in shadow (its breaks kept as would-be trades, nothing bought), so the 19 Oct "Record only" choice is gone.
 */
@Composable
internal fun PassedArmRowContent(source: String, v: PassedArmsHost.View, autoStop: String? = null, onArm: (Boolean) -> Unit) {
    val p = LocalPalette.current
    val label = PassedArmsHost.label(source)
    val on = v.on(source)
    Rule()
    Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            // ONE status line (15 Oct, Boss); its record and forward-test numbers are in the name's dialog with its explanation.
            ExplainedName(label, listOf(passedNumbersLine(source, v) + ".") + passedExplanation(source, v))
            Text(keepNumbersWhole(passedStatusLine(source, v)), style = Type.bodySmall.copy(color = if (on) p.verdigris else p.inkFaint, fontSize = 12.sp))
            // 19 Nov (Boss's choice): "auto-stop off by Boss's choice" - which automatic stops no longer apply to it ([ArmAutoStops.rowLine]).
            autoStop?.let { Text(it, style = Type.bodySmall.copy(color = p.inkSoft, fontSize = 11.sp), maxLines = 3) }
        }
        Switch(
            modifier = Modifier.semantics { contentDescription = "Paper only: switch $label" },
            checked = on,
            onCheckedChange = { x -> onArm(x) },
            colors = SwitchDefaults.colors(checkedTrackColor = p.verdigris, checkedThumbColor = p.card),
        )
    }
}

/**
 * The shadow Watchlist on Home's Strategies card (15 Oct; [WatchlistHost]), compact: its name (a tap: the explanation - "shadow,
 * not traded; information only, not a trade signal", the written selection rule, each rule with its research and C4 marked
 * NON-DEFAULT, what was left out - and OK), one status line, one numbers line per rule, and its switch.
 */
@Composable
internal fun WatchlistCard() {
    val v by WatchlistHost.view.collectAsState(Dispatchers.Main.immediate)
    val scope = rememberCoroutineScope()
    LaunchedEffect(Unit) { kotlinx.coroutines.withContext(Dispatchers.IO) { runCatching { WatchlistHost.on() } } }
    WatchlistCardContent(v) { on -> scope.launch(Dispatchers.IO) { runCatching { WatchlistHost.setOn(on) } } }
}

/** One record in words: rule, day and time, contract, entry and exit, the would-be P&L (Jarvis and the diagnostics). */
internal fun watchRecordLine(r: WatchlistHost.Rec): String {
    val s = r.s
    val head = "${s.rule.label} · ${s.entry.toLocalDate()} ${s.entry.toLocalTime()} · ${s.underlying} ${r.expiry ?: "?"} ${s.strike} ${s.right}"
    val p = r.p
    return when {
        p != null -> head + " · in %.2f @ %s, out %.2f @ %s (%s) · would-be %s".format(Locale.ENGLISH, p.entryFill, p.entryAt.toLocalTime(), p.exitFill,
            p.exitAt.toLocalTime(), p.why, rs(p.net))
        r.state == WatchlistHost.NOFILL -> "$head · would not have filled"
        r.state == WatchlistHost.UNPRICED -> "$head · not priced" + (r.note?.let { " ($it)" } ?: "")
        else -> "$head · open (shadow)"
    }
}

internal fun watchExplanation(v: WatchlistHost.View): List<String> = listOf(Watchlist.NOTE.replaceFirstChar { it.uppercase() } + ".", Watchlist.SELECTION) +
    Watchlist.Rule.entries.map { r -> "${r.label} (${r.research}, ${r.tag}): ${r.words}. ${r.record}." } + listOf(Watchlist.LEFT_OUT) +
    v.recs.takeLast(5).reversed().map { "Latest: " + watchRecordLine(it) }

/** One rule's numbers, short: trades, win rate, net, p (from 40). */
internal fun watchNumbers(c: Watchlist.Card): String = "${c.rule.label}${if (c.rule.nonDefault) " (non-default)" else ""}: ${c.trades}" +
    (c.winRate?.let { ", %.0f%% won".format(Locale.ENGLISH, it * 100) } ?: "") + ", ${rs(c.net)}" + (c.p?.let { ", p %.3f".format(Locale.ENGLISH, it) } ?: "")

@Composable
internal fun WatchlistCardContent(v: WatchlistHost.View, onSwitch: (Boolean) -> Unit) {
    val p = LocalPalette.current
    Rule()
    Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            // ONE status line (15 Oct, Boss); each rule's numbers are in the name's dialog.
            ExplainedName("Watchlist (shadow)", v.cards.map { watchNumbers(it) } + watchExplanation(v))
            Text(if (v.on) "On · shadow, not traded · ${v.recs.count { !it.final }} open" else "Off",
                style = Type.bodySmall.copy(color = if (v.on) p.verdigris else p.inkFaint, fontSize = 12.sp))
        }
        Switch(
            modifier = Modifier.semantics { contentDescription = "Shadow only: switch the Watchlist" },
            checked = v.on,
            onCheckedChange = { x -> onSwitch(x) },
            colors = SwitchDefaults.colors(checkedTrackColor = p.verdigris, checkedThumbColor = p.card),
        )
    }
}
