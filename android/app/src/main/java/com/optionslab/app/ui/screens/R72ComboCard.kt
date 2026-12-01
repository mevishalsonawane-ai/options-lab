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
import com.optionslab.app.data.R72ComboExit
import com.optionslab.app.ui.AppModel
import com.optionslab.app.ui.components.LedgerCard
import com.optionslab.app.ui.components.Note
import com.optionslab.engine.orb.R72Combo
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** The PIN prompt's reason when the switch is turned on. */
internal const val R72_COMBO_PIN = "Enter your app PIN to switch the R72 combo on (it changes how R72's live trades enter, size and exit: 2 " +
    "lots, no rule stop, held up to 90 minutes; failed gates, Boss's exception)."

/**
 * 1 Dec 2026 (Boss's exception, failed gates): Bot settings' switch for "R72 combo: lock 1500/1000 90 + 5-min move gate + 2/1 lots"
 * ([R72ComboExit], [R72Combo]). Off by default; on takes the PIN (its gate only skips, but its sizing buys 2 lots live and its exit has no rule
 * stop, only the -80% disaster stop, held up to 90 minutes); off is one tap. Each flip goes in the change timeline.
 */
@Composable
internal fun R72ComboCard(model: AppModel) {
    val view by R72ComboExit.view.collectAsState(Dispatchers.Main.immediate)
    val scope = rememberCoroutineScope()
    var said by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) { withContext(Dispatchers.IO) { runCatching { R72ComboExit.refresh() } } }
    fun save(f: () -> String) {
        scope.launch(Dispatchers.IO) {
            val m = runCatching { f() }.getOrElse { "Could not save that." }
            withContext(Dispatchers.Main) { said = m }
        }
    }
    R72ComboCardFlow(view, said, onOff = { save { R72ComboExit.set(false) } },
        onOnConfirmed = { save { R72ComboExit.set(true, pinConfirmed = true) } }) { onOk, onCancel ->
        Reauth(model, onOk = onOk, onCancel = onCancel, why = R72_COMBO_PIN)
    }
}

/** The card and its PIN step ([pin]: shown only when switching on; tests give their own). */
@Composable
internal fun R72ComboCardFlow(view: R72ComboExit.View, said: String?, onOff: () -> Unit, onOnConfirmed: () -> Unit,
                             pin: @Composable (onOk: () -> Unit, onCancel: () -> Unit) -> Unit) {
    var askPin by remember { mutableStateOf(false) }
    LedgerCard(title = "R72 combo: lock 1500/1000 90 + 5-min move gate + 2/1 lots") {
        Note("${R72Combo.RULE}.")
        Note("Its record: ${R72Combo.RECORD}. Failed gates, Boss's exception.", Modifier.padding(top = 2.dp))
        Note("The disaster stop: ${R72Combo.STOP_RECORD}.", Modifier.padding(top = 2.dp))
        if (!view.loaded) Note("Reading the switch...", Modifier.padding(top = 4.dp))
        else ToggleRow(R72Combo.SWITCH, if (view.on) "On: R72's new breaks take it (2 or 1 lots live, never more than your lots setting; paper " +
            "and live, every live gate applies)"
            else "Off: R72's new breaks keep its own entries and exits", view.on, keepSub = true) { want -> if (want) askPin = true else onOff() }
        Note("On takes your PIN (2 lots, no rule stop, held longer); off is one tap. Open trades keep the exit they entered with. Each change " +
            "is in the change timeline. Jarvis and voice can never switch it on.", Modifier.padding(top = 2.dp))
        said?.let { Note(it, Modifier.padding(top = 4.dp)) }
    }
    if (askPin) pin({ askPin = false; onOnConfirmed() }, { askPin = false })
}
