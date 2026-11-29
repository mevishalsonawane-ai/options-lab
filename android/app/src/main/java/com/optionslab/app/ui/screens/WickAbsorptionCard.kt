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
import com.optionslab.app.data.WickAbsorptionGate
import com.optionslab.app.ui.AppModel
import com.optionslab.app.ui.components.LedgerCard
import com.optionslab.app.ui.components.Note
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** 29 Nov 2026 (R195, PR 19): Bot settings' switch for [WickAbsorptionGate], beside the fresh-bar check (shadow by default). */
internal const val WICK_FILTER_PIN = "Enter your app PIN to switch the opposing-wick filter off (live R72 and Liquidity entries on such candles will go again)."
internal const val WICK_FILTER_SWITCH = "Skip live entries on a 35%+ opposing wick"

@Composable
internal fun WickAbsorptionCard(model: AppModel) {
    val view by WickAbsorptionGate.view.collectAsState(Dispatchers.Main.immediate)
    val scope = rememberCoroutineScope()
    var said by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) { withContext(Dispatchers.IO) { runCatching { WickAbsorptionGate.refresh() } } }
    fun save(f: () -> String) {
        scope.launch(Dispatchers.IO) {
            val m = runCatching { f() }.getOrElse { "Could not save that." }
            withContext(Dispatchers.Main) { said = m }
        }
    }
    WickAbsorptionCardFlow(
        view = view,
        said = said,
        onOn = { save { WickAbsorptionGate.set(true) } },
        onOffConfirmed = { save { WickAbsorptionGate.set(false, pinConfirmed = true) } },
    ) { why, onOk, onCancel ->
        Reauth(model, onOk = onOk, onCancel = onCancel, why = why)
    }
}

@Composable
internal fun WickAbsorptionCardFlow(
    view: WickAbsorptionGate.View,
    said: String?,
    onOn: () -> Unit,
    onOffConfirmed: () -> Unit,
    pin: @Composable (why: String, onOk: () -> Unit, onCancel: () -> Unit) -> Unit,
) {
    var ask by remember { mutableStateOf<String?>(null) }
    WickAbsorptionCardContent(view, said, onSwitch = { on -> if (on) onOn() else ask = WICK_FILTER_PIN })
    ask?.let { why ->
        pin(why, { ask = null; onOffConfirmed() }, { ask = null })
    }
}

@Composable
internal fun WickAbsorptionCardContent(
    view: WickAbsorptionGate.View,
    said: String?,
    onSwitch: (Boolean) -> Unit,
) {
    LedgerCard(title = WickAbsorptionGate.LABEL) {
        Note("R72 Breadth Donchian and Liquidity 15+5: a break whose candle has a wick against it of 35% or more of its range. On, its LIVE " +
            "entry is not sent; paper always enters. R195 backtest (Nov 2024 - Nov 2026, 1 lot): R72 Rs 4.17 lakh vs Rs 3.57 lakh, " +
            "Liquidity Rs 2.76 lakh vs Rs 2.29 lakh - on the years the idea was chosen on, so not proof; it has not passed the research gates.")
        if (!view.loaded) {
            Note("Reading the switch...", Modifier.padding(top = 4.dp))
        } else {
            ToggleRow(
                WICK_FILTER_SWITCH,
                if (view.on) "On: such a live entry is not sent; paper enters as before"
                else "Off (shadow): such entries go as before; each is logged",
                view.on,
                keepSub = true,
                onChange = onSwitch,
            )
        }
        Note(
            "Today: ${view.wouldSkipToday} it would have skipped" +
                (if (view.skippedToday > 0) ", ${view.skippedToday} skipped" else "") +
                ". Switching on needs no PIN (lowers risk); switching off takes your PIN.",
            Modifier.padding(top = 2.dp),
        )
        said?.let { Note(it, Modifier.padding(top = 4.dp)) }
    }
}
