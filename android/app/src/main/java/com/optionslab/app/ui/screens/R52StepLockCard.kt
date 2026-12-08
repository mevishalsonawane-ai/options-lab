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
import com.optionslab.app.data.R52StepLockExit
import com.optionslab.app.ui.AppModel
import com.optionslab.app.ui.components.LedgerCard
import com.optionslab.app.ui.components.Note
import com.optionslab.engine.orb.R52StepLock
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** The PIN prompt's reason when the switch is turned on. */
internal const val R52_STEP_LOCK_PIN = "Enter your app PIN to switch the R52 step-lock exit on (it changes how R52's live trades exit; failed gates, Boss's exception)."

/**
 * 1 Dec 2026 (Boss's exception, failed gates): Bot settings' switch for the R52 step-lock exit ([R52StepLockExit], [R52StepLock]). Off by
 * default; on takes the PIN (it can hold a live R52 trade longer than R52's own exits); off is one tap. Each flip goes in the change timeline.
 */
@Composable
internal fun R52StepLockCard(model: AppModel) {
    val view by R52StepLockExit.view.collectAsState(Dispatchers.Main.immediate)
    val scope = rememberCoroutineScope()
    var said by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) { withContext(Dispatchers.IO) { runCatching { R52StepLockExit.refresh() } } }
    fun save(f: () -> String) {
        scope.launch(Dispatchers.IO) {
            val m = runCatching { f() }.getOrElse { "Could not save that." }
            withContext(Dispatchers.Main) { said = m }
        }
    }
    R52StepLockCardFlow(view, said, onOff = { save { R52StepLockExit.set(false) } },
        onOnConfirmed = { save { R52StepLockExit.set(true, pinConfirmed = true) } }) { onOk, onCancel ->
        Reauth(model, onOk = onOk, onCancel = onCancel, why = R52_STEP_LOCK_PIN)
    }
}

/** The card and its PIN step ([pin]: shown only when switching on; tests give their own). */
@Composable
internal fun R52StepLockCardFlow(view: R52StepLockExit.View, said: String?, onOff: () -> Unit, onOnConfirmed: () -> Unit,
                                 pin: @Composable (onOk: () -> Unit, onCancel: () -> Unit) -> Unit) {
    var askPin by remember { mutableStateOf(false) }
    LedgerCard(title = "R52 step-lock exit") {
        Note("${R52StepLock.RULE}.")
        Note("Its record: ${R52StepLock.RECORD}. Failed gates, Boss's exception.", Modifier.padding(top = 2.dp))
        if (!view.loaded) Note("Reading the switch...", Modifier.padding(top = 4.dp))
        else ToggleRow(R52StepLock.SWITCH, if (view.on) "On: R52's new trades take it (1 lot; paper and live, every live gate applies)"
            else "Off: R52's new trades keep its own exits", view.on, keepSub = true) { want -> if (want) askPin = true else onOff() }
        Note("On takes your PIN; off is one tap. Open trades keep the exit they entered with. Each change is in the change timeline.",
            Modifier.padding(top = 2.dp))
        said?.let { Note(it, Modifier.padding(top = 4.dp)) }
    }
    if (askPin) pin({ askPin = false; onOnConfirmed() }, { askPin = false })
}
