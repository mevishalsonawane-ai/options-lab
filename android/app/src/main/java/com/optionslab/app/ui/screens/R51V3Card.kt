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
import com.optionslab.app.data.R51V3Exit
import com.optionslab.app.ui.AppModel
import com.optionslab.app.ui.components.LedgerCard
import com.optionslab.app.ui.components.Note
import com.optionslab.engine.orb.R51V3
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** The PIN prompt's reason when the switch is turned on. */
internal const val R51_V3_PIN = "Enter your app PIN to switch R51 V3 on (it changes how R51's live trades enter and exit: a wider stop, held " +
    "longer; failed gates, Boss's exception)."

/**
 * 1 Dec 2026 (Boss's exception, failed gates): Bot settings' switch for "R51 V3: step lock 45 + breadth gate" ([R51V3Exit], [R51V3]). Off by
 * default; on takes the PIN (its gate only skips, but its exit holds a live R51 trade with a wider stop and longer than R51's own exits);
 * off is one tap. Each flip goes in the change timeline.
 */
@Composable
internal fun R51V3Card(model: AppModel) {
    val view by R51V3Exit.view.collectAsState(Dispatchers.Main.immediate)
    val scope = rememberCoroutineScope()
    var said by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) { withContext(Dispatchers.IO) { runCatching { R51V3Exit.refresh() } } }
    fun save(f: () -> String) {
        scope.launch(Dispatchers.IO) {
            val m = runCatching { f() }.getOrElse { "Could not save that." }
            withContext(Dispatchers.Main) { said = m }
        }
    }
    R51V3CardFlow(view, said, onOff = { save { R51V3Exit.set(false) } },
        onOnConfirmed = { save { R51V3Exit.set(true, pinConfirmed = true) } }) { onOk, onCancel ->
        Reauth(model, onOk = onOk, onCancel = onCancel, why = R51_V3_PIN)
    }
}

/** The card and its PIN step ([pin]: shown only when switching on; tests give their own). */
@Composable
internal fun R51V3CardFlow(view: R51V3Exit.View, said: String?, onOff: () -> Unit, onOnConfirmed: () -> Unit,
                           pin: @Composable (onOk: () -> Unit, onCancel: () -> Unit) -> Unit) {
    var askPin by remember { mutableStateOf(false) }
    LedgerCard(title = "R51 V3: step lock 45 + breadth gate") {
        Note("${R51V3.RULE}.")
        Note("Its record: ${R51V3.RECORD}. Failed gates, Boss's exception.", Modifier.padding(top = 2.dp))
        if (!view.loaded) Note("Reading the switch...", Modifier.padding(top = 4.dp))
        else ToggleRow(R51V3.SWITCH, if (view.on) "On: R51's new breaks take it (1 lot; paper and live, every live gate applies)"
            else "Off: R51's new breaks keep its own entries and exits", view.on, keepSub = true) { want -> if (want) askPin = true else onOff() }
        Note("On takes your PIN (a wider stop, held longer); off is one tap. Open trades keep the exit they entered with. Each change is in " +
            "the change timeline.", Modifier.padding(top = 2.dp))
        said?.let { Note(it, Modifier.padding(top = 4.dp)) }
    }
    if (askPin) pin({ askPin = false; onOnConfirmed() }, { askPin = false })
}
