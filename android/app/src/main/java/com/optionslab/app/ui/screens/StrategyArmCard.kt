package com.optionslab.app.ui.screens

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import com.optionslab.app.ui.components.AlertDialog
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import com.optionslab.app.ui.components.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import com.optionslab.app.ui.AppModel
import com.optionslab.app.ui.components.BrassButton
import com.optionslab.app.ui.components.LedgerCard
import com.optionslab.app.ui.components.Note
import com.optionslab.app.ui.components.Rule
import com.optionslab.app.ui.theme.LocalPalette
import com.optionslab.app.ui.theme.Type
import com.optionslab.engine.strategy.RunMode
import java.time.DayOfWeek
import java.time.format.TextStyle
import java.util.Locale

/**
 * Home's strategy switches: every saved strategy (e.g. ORB and ORB Fresh
 * imported from the desktop app) with an Arm toggle. Armed means the phone
 * starts it at its entry time on its weekdays, in the current mode; arming
 * live asks for the PIN or fingerprint first.
 */
@Composable
fun StrategyArmCard(model: AppModel, onManage: () -> Unit) {
    val s by model.settings.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    val all by model.strategies.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    val auto by model.strategyAuto.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    val pending by model.strategyPending.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    val botStopped by model.botStopped.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    val botStopWhy by model.botStopWhy.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    val botStopAt by model.botStopAt.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    val dayLock by model.dayLockLine.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    val paperSince by model.paperSinceLine.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    // 15 Oct (Boss's cleanup): the scheduled strategies' rows are hidden once none runs; the Hidden arms list restores them.
    val hidden by com.optionslab.app.data.HiddenArms.state.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    StrategyArmContent(
        live = s.live, killOn = s.guardKill, all = all, auto = auto, pending = pending, botStopped = botStopped,
        actions = object : StrategyArmActions {
            override fun arm(id: Long, on: Boolean, automatic: Boolean) { model.armStrategy(id, on, automatic) }
            override fun approve(id: Long) { model.approveStrategy(id) }
            override fun skip(id: Long) { model.skipStrategy(id) }
            override fun importText(text: String) = model.importStrategies(text)
            override fun say(text: String) = model.say(text)
            override fun clearKill() = model.update { it.copy(guardKill = false) }
            // 18 Oct, review: clearing the kill switch here asks for the PIN as the Account guard page does ([GuardPin]).
            override fun clearKillNeedsPin() = com.optionslab.app.security.GuardPin.clearKillAsks(s.live)
            override fun startBot(pinConfirmed: Boolean) { model.startBotAgain(pinConfirmed) }
            // 19 Nov 2026 (audit batch 2): lifting Stop for today in Live asks the PIN (with one set), as the timeline's Undo does.
            override fun startBotNeedsPin() = runCatching { com.optionslab.app.security.GuardPin.asks(true, com.optionslab.app.security.PinLock.isSet, s.live, zerodha = false) }.getOrDefault(true)
            override fun stopBot(alsoRunning: Boolean) { model.stopBotForToday(alsoRunning) }
        },
        onManage = onManage,
        orbRows = { OrbRows(model) },
        reauth = { onOk, onCancel -> Reauth(model, onOk = onOk, onCancel = onCancel) },
        reauthClearKill = { onOk, onCancel -> Reauth(model, onOk = onOk, onCancel = onCancel, why = com.optionslab.app.security.GuardPin.CLEAR_KILL_WHY) },
        reauthStartBot = { onOk, onCancel -> Reauth(model, onOk = onOk, onCancel = onCancel, why = com.optionslab.app.data.Strategies.LIFT_WHY) },
        stopWhy = botStopWhy,
        stopAt = botStopAt,
        dayLock = dayLock,
        paperSince = paperSince,
        // Night (R3), then VIX divergence (9 Oct, research R1 N13), then the Hero ₹1,000 ticket (15 Oct, Boss's choice; R50
        // failed): the NSE paper-only arms under the ORB rows.
        // MCX is its own Home card (11 Oct, Boss: "it should separate"); the trade manager, order flow and the Brain are lines of
        // Home's Automation card, each opening its section ([AutomationHomeCard]).
        nightRow = { NightRow(); VixDivRow(); HeroTicketRow()
            // 21 Oct (Boss: "Add FT3 to the app paper bot until live ..."): the R98 forward test FT3, under the Hero ticket. Not in IraGoldAlgo.
            if (!com.optionslab.app.BuildConfig.GOLD) Ft3Row()
            // 28 Oct (Boss: "just take orders from flow, and keep it for index only"): IraThinker's flow, paper, not proven. Not in IraGoldAlgo.
            if (!com.optionslab.app.BuildConfig.GOLD) FlowRow()
            // 28 Oct (Boss: "Add s5 trail to arms directly"): S5 Trail, paper, failed the research gates (Boss's exception). Not in IraGoldAlgo.
            if (!com.optionslab.app.BuildConfig.GOLD) S5Row()
            if (!com.optionslab.app.BuildConfig.GOLD) CisdRow()
            // 14 Dec 2026 (Boss: "Best one, prove on paper"): Quiet-day Breakout, paper, failed gates (Boss's exception). Not in IraGoldAlgo.
            if (!com.optionslab.app.BuildConfig.GOLD) QuietBreakoutRow()
            PassedArmRows(); WatchlistCard()
            // The Trend watch (16 Oct, research R63): every open position judged on its underlying's trend. Not in IraGoldAlgo.
            if (!com.optionslab.app.BuildConfig.GOLD) TrendWatchRow() },
        basketsVisible = com.optionslab.engine.orb.ArmsCleanup.visible(hidden, com.optionslab.engine.orb.ArmsCleanup.BASKETS),
        hiddenArms = { HiddenArmsEntry() },
    )
}

/** 30 Oct (Boss: "Make stop bot different for index and comodities"): the main button's words - the index side only. */
internal const val STOP_INDEX = "Stop index bots"
internal const val START_INDEX = "Start index bots"
internal const val INDEX_RUNNING = "Index bots running: armed NSE and BSE strategies start on time; the commodity bots have their own stop"

/** What the Strategies card's title opens (15 Oct, compact rows). */
internal const val STRATEGIES_NOTE = "Each arm's row shows its name, status, key numbers and switch; tap a name for its rules, research and notes."
internal const val AUTO_NOTE = "AUTO places the entry by itself at the start time; APPROVE waits for your tap. Stops, targets and square-off always run by themselves."

/**
 * Home's MCX paper bots, a card of their own under the Strategies card (11 Oct). 30 Oct (Boss: "Make stop bot different for index and
 * comodities"): with their own smaller "Stop commodities" / "Start again" control on top ([McxStopBar]).
 */
@Composable
fun McxHomeCard(model: AppModel) {
    val st by model.mcxStop.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    val s by model.settings.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    androidx.compose.runtime.LaunchedEffect(Unit) { model.refreshStrategies() }
    LedgerCard {
        // 22 Nov 2026 (B6 review): the MCX arms trade live too, so starting them again in Live asks the PIN (with one set), as the index side does.
        McxStopBar(st, onStop = { sell -> model.stopCommodities(sell) }, onStart = { pin -> model.startCommoditiesAgain(pinConfirmed = pin) },
            startNeedsPin = { runCatching { com.optionslab.app.security.GuardPin.asks(true, com.optionslab.app.security.PinLock.isSet, s.live, zerodha = false) }.getOrDefault(true) },
            pin = { onOk, onCancel -> Reauth(model, onOk = onOk, onCancel = onCancel, why = com.optionslab.app.data.Strategies.MCX_LIFT_WHY) })
        McxArmRows(divider = false)
    }
}

// The trade manager, order flow and the Brain (their own Home cards on 11 Oct) are sections of Home's Automation card
// ([AutomationHomeCard]) since 11 Oct's second change: one line each on Home, the section in full a tap away.

/** What Home's Strategies card asks the model to do (an interface so tests can record it without an [AppModel]). */
internal interface StrategyArmActions {
    fun arm(id: Long, on: Boolean, automatic: Boolean)
    fun approve(id: Long)
    fun skip(id: Long)
    fun importText(text: String)
    fun say(text: String)
    fun clearKill()
    /** Clearing the kill switch asks for the PIN or fingerprint first ([com.optionslab.app.security.GuardPin]). */
    fun clearKillNeedsPin(): Boolean
    /** Start the index bots again today; 19 Nov 2026 (audit batch 2): [pinConfirmed], the PIN was taken ([startBotNeedsPin]). */
    fun startBot(pinConfirmed: Boolean)
    /** 19 Nov 2026 (audit batch 2): lifting Stop for today asks the PIN first (in Live with a PIN set). */
    fun startBotNeedsPin(): Boolean = false
    fun stopBot(alsoRunning: Boolean)
}

/**
 * Home's Strategies card from plain state and callbacks: [orbRows] is the built-in ORB arms ([OrbRows] in the
 * app), [reauth] the PIN or fingerprint prompt ([Reauth] in the app).
 */
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
internal fun StrategyArmContent(
    live: Boolean, killOn: Boolean, all: List<com.optionslab.app.data.Strategies.Entry>, auto: Map<Long, Boolean>,
    pending: Map<Long, RunMode>, botStopped: Boolean, actions: StrategyArmActions, onManage: () -> Unit,
    orbRows: @Composable () -> Unit, reauth: @Composable (onOk: () -> Unit, onCancel: () -> Unit) -> Unit,
    stopWhy: com.optionslab.ira.DayStop.Why? = null,
    /** 30 Oct: when the index side was stopped today ("10:42"), said on the bar; null when not known. */
    stopAt: String? = null,
    /** The PIN prompt for clearing the kill switch (18 Oct, review: its own words; [reauth] when not given). */
    reauthClearKill: @Composable (onOk: () -> Unit, onCancel: () -> Unit) -> Unit = reauth,
    /** 19 Nov 2026 (audit batch 2): the PIN prompt for starting the index bots again in Live (its own words; [reauth] when not given). */
    reauthStartBot: @Composable (onOk: () -> Unit, onCancel: () -> Unit) -> Unit = reauth,
    /** The account day lock's line when reached today ("Day lock (paper): reached +Rs 8,000 at 14:11, no new entries"). */
    dayLock: String? = null,
    /** The paper account's running total since the Settings start date ("Paper since 1 Oct: +Rs 5,490 net over 5 days ..."). */
    paperSince: String? = null,
    /** Night (R3)'s row, paper only ([NightRow] in the app); nothing by default. */
    nightRow: @Composable () -> Unit = {},
    /** The MCX paper bots' "MCX (commodities)" group, paper only ([McxArmRows] in the app); nothing by default. */
    mcxRows: @Composable () -> Unit = {},
    /** 15 Oct (Boss's cleanup): false hides the saved strategies' rows (scheduled strategies hidden, none running). */
    basketsVisible: Boolean = true,
    /** The Hidden arms list's line ([HiddenArmsEntry] in the app); nothing by default. */
    hiddenArms: @Composable () -> Unit = {},
) {
    val p = LocalPalette.current
    // Imported copies of ORB / ORB Fresh are plain timed baskets; the built-in arms above replace them (TODO A4).
    val list = all.filter { !com.optionslab.app.data.Strategies.needsBreakoutRules(it.def) && (basketsVisible || it.running || pending.containsKey(it.def.id)) }
    val replaced = all.count { com.optionslab.app.data.Strategies.needsBreakoutRules(it.def) }
    var importing by remember { mutableStateOf(false) }
    // Arming asks how orders should go out; a live choice is then confirmed with the PIN or fingerprint.
    var choosing by remember { mutableStateOf<com.optionslab.engine.strategy.StrategyDef?>(null) }
    var reauthArm by remember { mutableStateOf<Pair<Long, Boolean>?>(null) }
    var reauthApprove by remember { mutableStateOf<Long?>(null) }
    var confirmBot by remember { mutableStateOf(false) }

    LedgerCard {
        Row(verticalAlignment = Alignment.CenterVertically) {
            // COMPACT (15 Oct): how the switches work is in the title's dialog.
            ExplainedName("Strategies", listOfNotNull(paperSince, STRATEGIES_NOTE, AUTO_NOTE), Modifier.weight(1f), style = Type.title.copy(color = p.ink, fontSize = 16.sp))
            Text("Import from desktop", style = Type.bodySmall.copy(color = p.ink, fontWeight = FontWeight.SemiBold),
                modifier = Modifier.clickable { importing = true }.padding(4.dp))
        }
        // One control for the INDEX side (30 Oct, Boss: "Make stop bot different for index and comodities"): stop it for today,
        // start it again, or clear the kill switch (which stays global). The MCX card has its own "Stop commodities".
        val (botState, botAction, botTone) = when {
            killOn -> Triple("Kill switch ON: Zerodha orders blocked", "Clear kill switch", p.oxblood)
            // Who stopped it is said (Boss, the daily loss limit, the tile), and when: the loss limit's stop holds until tomorrow.
            botStopped -> Triple(com.optionslab.ira.DayStop.bar(stopWhy ?: com.optionslab.ira.DayStop.Why.BOSS, stopAt), START_INDEX, p.verdigris)
            else -> Triple(INDEX_RUNNING, STOP_INDEX, p.oxblood)
        }
        Row(Modifier.fillMaxWidth().padding(top = 8.dp).background(botTone.copy(alpha = 0.10f), RoundedCornerShape(12.dp)).padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Text(botState, style = Type.bodySmall.copy(color = p.ink, fontWeight = FontWeight.SemiBold), modifier = Modifier.weight(1f))
            BrassButton(botAction, tone = botTone) { confirmBot = true }
        }
        // The account day lock (08 Oct): reached today, new automatic entries wait for tomorrow; open positions keep their exits.
        dayLock?.let { Note(it, Modifier.padding(top = 6.dp)) }
        // (The paper account's net since the start date is in the title's dialog: 15 Oct, compact.)
        orbRows()
        nightRow()
        hiddenArms()
        if (replaced > 0) Note("$replaced imported ORB strateg${if (replaced == 1) "y is" else "ies are"} hidden here: the built-in ORB arms above run the real breakout rules. They stay in Research → Strategies, blocked.",
            Modifier.padding(bottom = 6.dp))
        list.forEachIndexed { i, e ->
            if (i == 0) Rule()
            val d = e.def
            val sch = d.scheduler
            val armed = sch?.enabled == true
            if (i > 0) Rule()
            Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f).clickable(onClick = onManage)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(d.name, style = Type.body.copy(color = p.ink, fontSize = 15.sp, fontWeight = FontWeight.SemiBold), maxLines = 1)
                        Spacer(Modifier.width(8.dp))
                        val how = if (auto[d.id] ?: (sch?.defaultMode != RunMode.LIVE)) "AUTO" else "APPROVE"
                        val blocked = com.optionslab.app.data.Strategies.needsBreakoutRules(d)
                        val (label, color) = when {
                            blocked -> "BLOCKED · needs breakout rules" to p.amber
                            e.running -> "RUNNING" to p.verdigris
                            // The bot stopped for today: an armed strategy does not start today (never shown as normally ARMED).
                            armed && botStopped -> "STOPPED TODAY · ARMED" to p.oxblood
                            armed && sch?.defaultMode == RunMode.LIVE -> "ARMED · LIVE · $how" to p.oxblood
                            armed -> "ARMED · PAPER · $how" to p.verdigris
                            else -> "OFF" to p.inkFaint
                        }
                        Text(label, style = Type.label.copy(color = color, fontSize = 10.sp, fontWeight = FontWeight.Bold),
                            modifier = Modifier.background(color.copy(alpha = 0.12f), RoundedCornerShape(50)).padding(horizontal = 7.dp, vertical = 2.dp))
                    }
                    val start = (sch?.startTime ?: d.entryTime)?.toString()
                    val stop = (sch?.autoStopTime ?: d.exitTime)?.toString()
                    val days = (sch?.days?.takeIf { it.isNotEmpty() } ?: DayOfWeek.entries.take(5)).let { ds ->
                        if (ds.size == 5 && ds.containsAll(DayOfWeek.entries.take(5))) "Mon–Fri"
                        else ds.joinToString(" ") { it.getDisplayName(TextStyle.SHORT, Locale.ENGLISH) }
                    }
                    Text(listOfNotNull(d.underlying, start?.let { st -> "$st–${stop ?: "close"}" }, days, "${d.legs.size} leg${if (d.legs.size == 1) "" else "s"}").joinToString(" · "),
                        style = Type.bodySmall.copy(color = p.inkSoft, fontSize = 12.sp))
                    if (com.optionslab.app.data.Strategies.needsBreakoutRules(d))
                        Text("Would enter at the start time without a breakout check, so it cannot be armed until the ORB rules are added.",
                            style = Type.bodySmall.copy(color = p.amber, fontSize = 12.sp))
                }
                Switch(
                    modifier = Modifier.semantics { contentDescription = "Arm ${d.name}" },
                    enabled = !com.optionslab.app.data.Strategies.needsBreakoutRules(d),
                    checked = armed,
                    onCheckedChange = { on -> if (on) choosing = d else actions.arm(d.id, false, true) },
                    colors = SwitchDefaults.colors(checkedTrackColor = if (live) p.oxblood else p.verdigris, checkedThumbColor = p.card),
                )
            }
            pending[d.id]?.let { mode ->
                Column(Modifier.fillMaxWidth().padding(bottom = 10.dp).background(p.amber.copy(alpha = 0.12f), RoundedCornerShape(12.dp)).padding(12.dp)) {
                    Text("Start time reached: waiting for your approval (${if (mode == RunMode.LIVE) "live" else "paper"})",
                        style = Type.bodySmall.copy(color = p.ink, fontWeight = FontWeight.SemiBold))
                    // Side by side when both fit; on a narrow screen or a large font "Skip today" moves under the
                    // approval (side by side, "Approve & start" was squeezed until even two lines cut it).
                    androidx.compose.foundation.layout.FlowRow(Modifier.fillMaxWidth().padding(top = 8.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        BrassButton("Approve & start", Modifier.weight(1f), tone = if (mode == RunMode.LIVE) p.oxblood else p.verdigris) {
                            if (mode == RunMode.LIVE) reauthApprove = d.id else actions.approve(d.id)
                        }
                        BrassButton("Skip today", tone = p.inkSoft) { actions.skip(d.id) }
                    }
                }
            }
        }
        // The MCX paper bots (9 Oct, Boss: "it should be on home screen"): their own group, last, so no NSE row reads as MCX.
        mcxRows()
    }

    choosing?.let { d ->
        ApprovalChoice(d.name, live = live, onPick = { automatic ->
            choosing = null
            if (live) reauthArm = d.id to automatic else actions.arm(d.id, true, automatic)
        }, onCancel = { choosing = null })
    }
    reauthArm?.let { (id, automatic) -> reauth({ reauthArm = null; actions.arm(id, true, automatic) }, { reauthArm = null }) }
    reauthApprove?.let { id -> reauth({ reauthApprove = null; actions.approve(id) }, { reauthApprove = null }) }
    var reauthKill by remember { mutableStateOf(false) }
    if (reauthKill) reauthClearKill({ reauthKill = false; actions.clearKill() }, { reauthKill = false })
    // 19 Nov 2026 (audit batch 2): starting the index bots again in Live (with a PIN set): the PIN first.
    var reauthStart by remember { mutableStateOf(false) }
    if (reauthStart) reauthStartBot({ reauthStart = false; actions.startBot(true) }, { reauthStart = false })
    if (importing) ImportDialog(actions) { importing = false }
    if (confirmBot) BotDialog(actions, killOn = killOn, stopped = botStopped, anyRunning = list.any { it.running },
        lossStop = botStopped && stopWhy == com.optionslab.ira.DayStop.Why.LOSS,
        onClearKill = { if (actions.clearKillNeedsPin()) { reauthKill = true } else { actions.clearKill() } },
        onStart = { if (actions.startBotNeedsPin()) reauthStart = true else actions.startBot(false) }) { confirmBot = false }
}

/** The desktop app's local API lists strategies and returns each one in full; this is the command that collects them. */
private val EXPORT_COMMAND = """${'$'}k='YOUR_IRAALGO_API_KEY'; ${'$'}u='http://127.0.0.1:5000/api/v1/strategy'
${'$'}ids = (Invoke-RestMethod -Method Post "${'$'}u/list" -ContentType 'application/json' -Body (@{apikey=${'$'}k} | ConvertTo-Json)).data | ForEach-Object { ${'$'}_.id }
${'$'}ids | ForEach-Object { (Invoke-RestMethod -Method Post "${'$'}u/status" -ContentType 'application/json' -Body (@{apikey=${'$'}k; strategy_id=${'$'}_} | ConvertTo-Json)).data } | ConvertTo-Json -Depth 12 | Set-Content -Encoding utf8 iraalgo-strategies.json"""

@Composable
private fun ImportDialog(actions: StrategyArmActions, onClose: () -> Unit) {
    val p = LocalPalette.current
    val ctx = LocalContext.current
    var text by remember { mutableStateOf("") }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            val read = runCatching { ctx.contentResolver.openInputStream(uri)?.use { it.readBytes().toString(Charsets.UTF_8) } }.getOrNull()
            if (read != null) { actions.importText(read); onClose() } else actions.say("Could not read that file.")
        }
    }
    AlertDialog(
        onDismissRequest = onClose,
        properties = DialogProperties(securePolicy = com.optionslab.app.security.Capture.policy),
        title = { Text("Import from desktop", style = Type.title) },
        text = {
            Column(Modifier.heightIn(max = 460.dp).verticalScroll(rememberScrollState())) {
                Text("1. On the PC, with IraAlgo running, open PowerShell and run this (put your IraAlgo API key in the first line):",
                    style = Type.bodySmall.copy(color = p.ink))
                SelectionContainer {
                    Text(EXPORT_COMMAND, style = Type.bodySmall.copy(color = p.ink, fontFamily = FontFamily.Monospace, fontSize = 10.sp),
                        modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp).background(p.chip, RoundedCornerShape(8.dp)).padding(8.dp))
                }
                Text("2. Send iraalgo-strategies.json to this phone and choose it below, or paste its text.", style = Type.bodySmall.copy(color = p.ink))
                Spacer(Modifier.padding(top = 8.dp))
                BrassButton("Choose the .json file", Modifier.fillMaxWidth()) { pick.launch(arrayOf("application/json", "text/plain", "application/octet-stream")) }
                OutlinedTextField(text, { text = it }, label = { Text("…or paste the JSON") }, modifier = Modifier.fillMaxWidth().padding(top = 8.dp).heightIn(min = 90.dp, max = 160.dp))
                Note("Strategies arrive disarmed and paper-only. Arm them on Home; enable live per strategy in Research → Strategies.", Modifier.padding(top = 6.dp))
            }
        },
        confirmButton = { TextButton({ if (text.isNotBlank()) { actions.importText(text); onClose() } }, enabled = text.isNotBlank()) { Text("Import") } },
        dismissButton = { TextButton(onClose) { Text("Cancel") } },
    )
}

/** Asked when a strategy is armed: place orders by itself, or wait for approval. */
@Composable
private fun ApprovalChoice(name: String, live: Boolean, onPick: (Boolean) -> Unit, onCancel: () -> Unit) {
    val p = LocalPalette.current
    AlertDialog(
        onDismissRequest = onCancel,
        properties = DialogProperties(securePolicy = com.optionslab.app.security.Capture.policy),
        title = { Text("Arm $name${if (live) " (live)" else " (paper)"}", style = Type.title) },
        text = {
            Column {
                Text("How should its entry orders go out at the start time?", style = Type.bodySmall.copy(color = p.inkSoft))
                ChoiceRow("Automatic", if (live) "Real orders go to Zerodha at the start time without asking. You confirm once now with your PIN or fingerprint."
                    else "The paper entry is placed at the start time without asking.") { onPick(true) }
                ChoiceRow("Ask me to approve", "At the start time you get a notification; the entry is sent only when you tap Approve.") { onPick(false) }
                Note("Either way, stops, targets and the square-off run by themselves.", Modifier.padding(top = 8.dp))
            }
        },
        confirmButton = {},
        dismissButton = { TextButton(onCancel) { Text("Cancel") } },
    )
}

@Composable
private fun ChoiceRow(title: String, detail: String, onClick: () -> Unit) {
    val p = LocalPalette.current
    Column(Modifier.fillMaxWidth().padding(top = 10.dp).background(p.chip, RoundedCornerShape(12.dp)).clickable(onClick = onClick).padding(12.dp)) {
        Text(title, style = Type.body.copy(color = p.ink, fontWeight = FontWeight.SemiBold))
        Text(detail, style = Type.bodySmall.copy(color = p.inkSoft, fontSize = 12.sp))
    }
}

/** The confirmation behind Home's single bot button. */
@Composable
private fun BotDialog(actions: StrategyArmActions, killOn: Boolean, stopped: Boolean, anyRunning: Boolean, lossStop: Boolean = false,
                      onClearKill: () -> Unit, onStart: () -> Unit, onClose: () -> Unit) {
    val p = LocalPalette.current
    var alsoStop by remember { mutableStateOf(false) }
    AlertDialog(
        onDismissRequest = onClose,
        properties = DialogProperties(securePolicy = com.optionslab.app.security.Capture.policy),
        title = { Text(when { killOn -> "Clear the kill switch?"; stopped && lossStop -> "Stopped by the daily loss limit"; stopped -> "Start the index bots?"; else -> "Stop the index bots for today?" }, style = Type.title) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Text(when {
                    killOn -> "Orders are allowed again, within your Bot settings limits. Armed strategies start at their times" +
                        if (stopped) " once the index bots are started too." else "."
                    // The daily loss limit's stop holds today (plans only lower risk). 19 Nov 2026 (Boss's choice): switching that limit off,
                    // or raising it past today's loss, with the PIN lifts it.
                    stopped && lossStop -> "The daily loss limit stopped the index bots today: starting them again is refused while that stop holds. " +
                        "To lift it today, switch that limit off (or raise it past today's loss) with your PIN in Account guard or Bot settings. " +
                        "Tomorrow the armed strategies, NSE arms and Pine scripts run as usual."
                    stopped -> "Armed strategies start at their scheduled times again today, and the armed NSE arms and Pine scripts trade again. " +
                        "Nothing that is switched off is switched on. The commodity bots have their own stop on the MCX card."
                    else -> "Stops the index side today: NSE and BSE options and futures - strategies, every NSE arm, Pine scripts and Jarvis's trades. " +
                        "What they hold is sold now through their own exits. The commodity (MCX) bots keep trading: they have their own stop on the MCX card. " +
                        "Switches stay on; Start index bots (or \"start all\") resumes them today."
                }, style = Type.bodySmall)
                if (!killOn && !stopped && anyRunning) Row(Modifier.padding(top = 10.dp).clickable { alsoStop = !alsoStop }, verticalAlignment = Alignment.CenterVertically) {
                    androidx.compose.material3.Checkbox(alsoStop, { alsoStop = it })
                    Text("Also stop the strategies running now (their positions are closed)", style = Type.bodySmall.copy(color = p.ink))
                }
            }
        },
        confirmButton = {
            TextButton({
                when {
                    killOn -> onClearKill()
                    stopped && lossStop -> Unit
                    stopped -> onStart()
                    else -> actions.stopBot(alsoStop)
                }
                onClose()
            }) { Text(when { killOn -> "Clear"; stopped && lossStop -> "OK"; stopped -> "Start"; else -> "Stop index bots" }, color = if (killOn || stopped) p.verdigris else p.oxblood) }
        },
        dismissButton = { TextButton(onClose) { Text("Cancel") } },
    )
}
