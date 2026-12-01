package com.optionslab.app.ui.screens

import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.optionslab.app.data.LiqK75Exit
import com.optionslab.app.ui.AppModel
import com.optionslab.app.ui.components.LedgerCard
import com.optionslab.app.ui.components.Note
import com.optionslab.engine.orb.LiqK75
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** The PIN prompt's reason when the switch is turned on. */
internal const val LIQ_K75_PIN = "Enter your app PIN to switch Liquidity K75 on (it changes how Liquidity's live trades enter, size and exit: " +
    "1 lot, no rule stop - only the −80% disaster stop - out after 30 minutes; failed gates, Boss's exception)."

/**
 * 1 Dec 2026 (Boss's exception, failed gates): Bot settings' switch for "Liquidity K75: lock 750/250 + options-data gate + score skip, 1 lot"
 * ([LiqK75Exit], [LiqK75]). Off by default; on takes the PIN (its gate and skip only refuse, but its exit has no rule stop, only the -80%
 * disaster stop); off is one tap. Each flip goes in the change timeline.
 */
@Composable
internal fun LiqK75Card(model: AppModel) {
    val view by LiqK75Exit.view.collectAsState(Dispatchers.Main.immediate)
    val scope = rememberCoroutineScope()
    var said by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) { withContext(Dispatchers.IO) { runCatching { LiqK75Exit.refresh() } } }
    fun save(f: () -> String) {
        scope.launch(Dispatchers.IO) {
            val m = runCatching { f() }.getOrElse { "Could not save that." }
            withContext(Dispatchers.Main) { said = m }
        }
    }
    LiqK75CardFlow(view, said, onOff = { save { LiqK75Exit.set(false) } },
        onOnConfirmed = { save { LiqK75Exit.set(true, pinConfirmed = true) } }) { onOk, onCancel ->
        Reauth(model, onOk = onOk, onCancel = onCancel, why = LIQ_K75_PIN)
    }
}

/** The card and its PIN step ([pin]: shown only when switching on; tests give their own). */
@Composable
internal fun LiqK75CardFlow(view: LiqK75Exit.View, said: String?, onOff: () -> Unit, onOnConfirmed: () -> Unit,
                           pin: @Composable (onOk: () -> Unit, onCancel: () -> Unit) -> Unit) {
    var askPin by remember { mutableStateOf(false) }
    LedgerCard(title = "Liquidity K75: lock 750/250 + options-data gate + score skip, 1 lot") {
        Note("${LiqK75.RULE}.")
        Note("Its record: ${LiqK75.RECORD}. Failed gates, Boss's exception.", Modifier.padding(top = 2.dp))
        Note("As the phone runs it: ${LiqK75.PHONE_RECORD}.", Modifier.padding(top = 2.dp))
        Note("The disaster stop: ${LiqK75.STOP_RECORD}.", Modifier.padding(top = 2.dp))
        if (!view.loaded) Note("Reading the switch...", Modifier.padding(top = 4.dp))
        else ToggleRow(LiqK75.SWITCH, if (view.on) "On: Liquidity's new signals take it (1 lot; paper and live, every live gate applies)"
            else "Off: Liquidity's new signals keep its own entries and exits", view.on, keepSub = true) { want -> if (want) askPin = true else onOff() }
        if (view.on && (view.takenToday + view.gateToday + view.skipToday + view.readToday + view.failedToday + view.dayToday) > 0)
            Note("Today: ${view.takenToday} taken, ${view.gateToday} refused by the gate, ${view.skipToday} by the score" +
                (if (view.readToday > 0) ", ${view.readToday} refused because its options data or its decision came too late for its fill window" else "") +
                (if (view.failedToday > 0) ", ${view.failedToday} refused for a failure working out its inputs" else "") +
                (if (view.dayToday > 0) ", ${view.dayToday} refused on a day it was never researched on (expiry day, short session)" else "") + ".",
                Modifier.padding(top = 2.dp))
        Note("On takes your PIN (no rule stop, only the −80% disaster stop); off is one tap. Open trades keep the exit they entered with. Each " +
            "change is in the change timeline. Jarvis and voice can never switch it on.", Modifier.padding(top = 2.dp))
        said?.let { Note(it, Modifier.padding(top = 4.dp)) }
    }
    if (askPin) pin({ askPin = false; onOnConfirmed() }, { askPin = false })
}
