package com.optionslab.app.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.optionslab.app.data.ArmLive
import com.optionslab.app.data.QuietBreakoutArm
import com.optionslab.app.ui.components.Rule
import com.optionslab.app.ui.theme.LocalPalette
import com.optionslab.app.ui.theme.Type
import com.optionslab.engine.orb.QuietBreakout
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

/**
 * Quiet-day Breakout's row on Home's Strategies card (14 Dec 2026, Boss: "Best one, prove on paper"; [QuietBreakoutArm]): named
 * "Quiet-day Breakout (failed gates, Boss's exception)", labelled on its status line and first in its name's dialog, its rules, signal
 * source and record there, today's decisions without rupee figures, its live copy's Trade live state (it starts off; switched only in
 * Bot settings' arms list, on with the PIN), and its one-tap switch - on PAPER, either way. Reads [QuietBreakoutArm.view] and the live
 * book's switches (memory only); every change goes through the arm off the main thread.
 */
@Composable
internal fun QuietBreakoutRow() {
    val v by QuietBreakoutArm.view.collectAsState(Dispatchers.Main.immediate)
    val live by ArmLive.view.collectAsState(Dispatchers.Main.immediate)
    val scope = rememberCoroutineScope()
    LaunchedEffect(Unit) { kotlinx.coroutines.withContext(Dispatchers.IO) { runCatching { QuietBreakoutArm.refresh() } } }
    QuietBreakoutRowContent(v, liveOn = live.on(QuietBreakout.SOURCE),
        onArm = { on -> scope.launch(Dispatchers.IO) { runCatching { QuietBreakoutArm.setArmed(on) } } })
}

/** What its name opens: the label first, the rules, the signal source, the record, the exits and live, today's decisions. */
internal fun quietBreakoutExplanation(v: QuietBreakoutArm.View, liveOn: Boolean): List<String> = listOf(
    QuietBreakout.NOT_PROVEN + ".",
    QuietBreakout.RULES + ".",
    "${QuietBreakout.SIGNAL}.",
    QuietBreakout.RECORD + ".",
    "On paper by your choice (14 Dec); one tap switches it off or on again (paper only). Off: it runs in shadow, nothing bought. Its live " +
        "copy's Trade live is ${if (liveOn) "ON: in Live it trades only through every live gate (your PIN, AI trades go live, the guard, the kill switch, the day lock, the funds rules)" else "OFF: it trades only on paper until you turn it on in Bot settings (with your PIN)"}.",
) + v.looks.map { l -> "${l.index}${if (l.time.isNotEmpty()) " ${l.time} ${if (l.side > 0) "call" else "put"}" else ""}: ${if (l.taken) "taken" else noRupees(l.why)}" } +
    v.waiting.entries.sortedBy { QuietBreakout.UNDERLYINGS.indexOf(it.key) }.map { (u, why) -> "$u (waiting): ${noRupees(why)}" }

@Composable
internal fun QuietBreakoutRowContent(v: QuietBreakoutArm.View, liveOn: Boolean, onArm: (Boolean) -> Unit) {
    val p = LocalPalette.current
    Rule()
    Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            ExplainedName(QuietBreakout.SHOWN, quietBreakoutExplanation(v, liveOn))
            Text(if (v.armed) "ON · PAPER · FAILED GATES, BOSS'S EXCEPTION" else "OFF · SHADOW · FAILED GATES, BOSS'S EXCEPTION",
                style = Type.label.copy(color = if (v.armed) p.verdigris else p.inkFaint, fontSize = 10.sp, fontWeight = FontWeight.Bold),
                modifier = Modifier.padding(top = 2.dp))
            if (v.open.isNotEmpty()) RowBadge("HOLDING ${v.open.size} · PAPER", p.verdigris, Modifier.padding(top = 2.dp))
            Text("Today: ${v.today.size} taken, ${v.looks.count { !it.taken }} decided not · ${v.nets.size} closed so far, ${v.wins} won",
                style = Type.bodySmall.copy(color = p.ink, fontSize = 12.sp))
            Text(if (liveOn) "Trade live: on (Bot settings) - only through every live gate" else "Trade live: off - paper only until you turn it on",
                style = Type.bodySmall.copy(color = p.inkSoft, fontSize = 12.sp))
            // Off, it runs in shadow - its would-be trades counted here (no rupee figure on the row).
            if (!v.armed) Text(com.optionslab.app.data.OffShadow.countWords(QuietBreakout.SOURCE), style = Type.bodySmall.copy(color = p.inkSoft, fontSize = 12.sp))
        }
        Switch(
            modifier = Modifier.semantics { contentDescription = "On paper: switch ${QuietBreakout.SHOWN}" },
            checked = v.armed, onCheckedChange = { on -> onArm(on) },
            colors = SwitchDefaults.colors(checkedTrackColor = p.verdigris, checkedThumbColor = p.card),
        )
    }
}
