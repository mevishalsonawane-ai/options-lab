package com.optionslab.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.sizeIn
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import com.optionslab.app.ui.components.AlertDialog
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import com.optionslab.app.ui.components.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import com.optionslab.app.data.OrbArms
import com.optionslab.app.ui.AppModel
import com.optionslab.app.ui.components.BrassButton
import com.optionslab.app.ui.components.Expandable
import com.optionslab.app.ui.components.Note
import com.optionslab.app.ui.components.Rule
import com.optionslab.app.ui.theme.LocalPalette
import com.optionslab.app.ui.theme.Type
import kotlinx.coroutines.delay
import java.util.Locale

private fun rs(x: Double) = (if (x < 0) "−₹" else "₹") + String.format(Locale.ENGLISH, "%,.0f", kotlin.math.abs(x))
private fun px(x: Double) = String.format(Locale.ENGLISH, "%.2f", x)

/**
 * The built-in arms on Home's Strategies card: ORB, ORB Fresh, ORB Sweep, Range Fade (un-retired by Boss on 07 Oct, on
 * paper), the Hero arm and Liquidity 15+5, each with its switch, what the arm is doing now, a waiting approval, and a tap
 * for the day's detail (with the four's 2021–2026 record, as information). New entries follow the Paper/Live switch; in
 * Live arming takes the PIN (15 Nov: not Liquidity 15+5's - its switch clears it) and each entry not cleared for Zerodha is approved with it. An open position shows the account
 * it is in. Under the rows, the research shadows (no orders) and the tap for their records.
 */
@Composable
fun OrbRows(model: AppModel) {
    val v by model.orb.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    val settings by model.settings.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    // 15 Oct (Boss's cleanup): the hidden arms' rows are left out once they hold nothing (Home → Strategies → Hidden arms).
    val hidden by com.optionslab.app.data.HiddenArms.state.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    // Home's own poll (only while the app is on screen) refreshes the arm states every 20 s.
    val all = v ?: return
    val view = visibleOrbView(all, hidden)
    // 19 Nov (Boss's choice): Liquidity's automatic stops that are off, on its row.
    val stops by com.optionslab.app.data.ArmAutoStopsHost.view.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    OrbRowsContent(view, live = settings.live && settings.allowRealOrders, waiting = { it in hidden.waiting }, autoStop = { stops.rowLine(it) },
        // 19 Nov 2026 (audit batch 2): a raise of Liquidity's lots asks the PIN where the guard's rule does ([com.optionslab.app.security.GuardPin]).
        raiseAsksPin = { runCatching { com.optionslab.app.security.GuardPin.asks(true, settings.live) }.getOrDefault(true) },
        actions = object : OrbActions {
            override fun arm(source: String, on: Boolean, automatic: Boolean, pinConfirmed: Boolean) { model.armOrb(source, on, automatic, pinConfirmed) }
            override fun approve(source: String, pinConfirmed: Boolean) { model.approveOrb(source, pinConfirmed) }
            override fun skip(source: String) { model.skipOrb(source) }
            override fun shadowOff(id: String) { model.shadowOff(id) }
            override fun lots(n: Int, pinConfirmed: Boolean) { model.liquidityLots(n, pinConfirmed) }
            override fun unpark(index: String) { model.unparkLiquidity(index) }
            override fun reenableLiquidityLive(pinConfirmed: Boolean) { model.reenableLiquidityLive(pinConfirmed) }
            override fun liftLiquidityPark(pinConfirmed: Boolean) { model.liftLiquidityPark(pinConfirmed) }
            override fun firstLiveWatched(on: Boolean) { model.liquidityWatched(on) }
        },
        reauth = { why, onOk, onCancel -> if (why == null) Reauth(model, onOk = onOk, onCancel = onCancel) else Reauth(model, onOk = onOk, onCancel = onCancel, why = why) },
        paperRecord = { com.optionslab.app.data.ForwardRecords.liquidityEquity() },
        openRead = { p -> OrbArms.liquidityOpenNow(p.arm, p.symbol) })
}

/**
 * The arms' view as Home shows it after Boss's 15 Oct cleanup ([hidden]): the hidden arms' rows left out once they hold nothing
 * (ORB, ORB Fresh, ORB Sweep, Range Fade and the expiry Hero among them), and the research shadows with the re-armed shadows.
 */
internal fun visibleOrbView(all: OrbArms.View, hidden: com.optionslab.engine.orb.ArmsCleanup.State): OrbArms.View =
    all.copy(arms = all.arms.filter { com.optionslab.engine.orb.ArmsCleanup.visible(hidden, it.arm.source) },
        shadows = if (com.optionslab.engine.orb.ArmsCleanup.visible(hidden, com.optionslab.engine.orb.ArmsCleanup.SHADOW)) all.shadows else emptyList())

/** What the ORB rows ask the model to do (an interface so tests can record it without an [AppModel]). */
internal interface OrbActions {
    fun arm(source: String, on: Boolean, automatic: Boolean, pinConfirmed: Boolean)
    fun approve(source: String, pinConfirmed: Boolean)
    fun skip(source: String)
    /** A shadow re-armed on paper on Boss's yes ([OrbArms.View.shadows]) switched off again. */
    fun shadowOff(id: String) {}
    /**
     * Liquidity 15+5's size for its new entries ([OrbArms.setLiquidityLots]): a raise only after Boss's yes in the dialog, and (19 Nov
     * 2026, audit batch 2) the PIN where the guard's rule asks it ([pinConfirmed]).
     */
    fun lots(n: Int, pinConfirmed: Boolean) {}
    /** A Liquidity 15+5 index parked on Boss's OK (9 Oct: FINNIFTY) switched back on ([OrbArms.unparkLiquidity]), on paper. */
    fun unpark(index: String) {}
    /** Liquidity BANKNIFTY's live entries re-enabled after its stop rule ([OrbArms.reenableLiquidityLive]): only after the PIN. */
    fun reenableLiquidityLive(pinConfirmed: Boolean) {}
    /** 15 Nov: Liquidity's self-review park to paper lifted ([OrbArms.liftLiquidityPark]): only after the PIN. */
    fun liftLiquidityPark(pinConfirmed: Boolean) {}
    /** Boss's "first live trade watched" tick on the go-live checklist. */
    fun firstLiveWatched(on: Boolean) {}
}

/** 15 Nov: Liquidity's badges in Live when its entries go to paper: parked to paper, or not switched on by Boss himself on Home. */
internal const val LIQ_PARKED_BADGE = "ARMED · PARKED TO PAPER"
internal const val LIQ_PAUSED_BADGE = "ARMED · PAUSED BY ITS REVIEW"
internal const val LIQ_PAPER_BADGE = "ARMED · PAPER UNTIL YOU SWITCH IT ON"

/** 19 Nov 2026 (audit batch 2): the PIN prompt's words for raising Liquidity's lots. */
internal const val LIQ_LOTS_WHY = "Enter your app PIN to raise Liquidity 15+5's lots (more lots is more live risk)."

/** 15 Nov: the button that lifts Liquidity's self-review park to paper (its PIN asked first). */
internal const val LIFT_PARK = "Lift its review's park or pause (PIN)"

/** The ORB rows from the arms' [view] and callbacks; [reauth] is the PIN prompt ([Reauth] in the app), with its reason or the default. */
@Composable
internal fun OrbRowsContent(
    view: OrbArms.View, live: Boolean, actions: OrbActions,
    reauth: @Composable (why: String?, onOk: () -> Unit, onCancel: () -> Unit) -> Unit,
    /** A closed Liquidity 15+5 paper trade's replay (the detail's tap on it; [LiquidityReplayData] in the app). Reads only. */
    replay: suspend (OrbArms.Position) -> com.optionslab.ira.LiquidityReplay.Replay? = { LiquidityReplayData.load(it) },
    /**
     * Liquidity 15+5's paper record under its row ([LiquidityEquityCard]; [com.optionslab.app.data.ForwardRecords.liquidityEquity]
     * in the app), read off the main thread. Null: no card. Reads only.
     */
    paperRecord: (suspend () -> com.optionslab.ira.LiquidityEquity.Equity?)? = null,
    /**
     * Liquidity 15+5's open position as its live panel reads it ([LiquidityOpenPanel]; [OrbArms.liquidityOpenNow] in the
     * app), off the main thread on each refresh of the rows. Null: the panel shows the row's own position and mark. Reads only.
     */
    openRead: (suspend (OrbArms.Position) -> OrbArms.LiquidityOpenNow?)? = null,
    /** 15 Oct (Boss's cleanup): an arm to be hidden still holding a position (it says so until its exit). Memory only. */
    waiting: (String) -> Boolean = { false },
    /** 19 Nov (Boss's choice): an arm's automatic stops that are off, in words ([com.optionslab.ira.ArmAutoStops.rowLine]); null: none. */
    autoStop: (String) -> String? = { null },
    /** 19 Nov 2026 (audit batch 2): whether raising Liquidity's lots asks the PIN now (the guard's rule; tests give their own). */
    raiseAsksPin: () -> Boolean = { live },
) {
    val p = LocalPalette.current
    // (1 Dec 2026, review: Liquidity K75's switch as a state, so the approval card and the row's words follow it.)
    val k75View by com.optionslab.app.data.LiqK75Exit.view.collectAsState(kotlinx.coroutines.Dispatchers.Main.immediate)
    var choosing by remember { mutableStateOf<String?>(null) }
    var detail by remember { mutableStateOf(false) }
    var reauthFor by remember { mutableStateOf<String?>(null) }
    // Arming while in Live: (source, automatic), after the PIN or fingerprint.
    var armAuth by remember { mutableStateOf<Pair<String, Boolean>?>(null) }
    // Arming the Hero arm (not proven): its own confirmation, with the record, before it is switched on.
    var heroConfirm by remember { mutableStateOf<String?>(null) }
    // Liquidity's size raised: (from, to), asked before it applies (more lots is more risk); lowering applies at once.
    var lotsConfirm by remember { mutableStateOf<Pair<Int, Int>?>(null) }
    // 19 Nov 2026 (audit batch 2): the raise confirmed, waiting for the PIN (where the guard's rule asks it): the new size.
    var lotsAuth by remember { mutableStateOf<Int?>(null) }
    // Liquidity BANKNIFTY's live entries re-enabled after its stop rule: the PIN first, always.
    var reenableAuth by remember { mutableStateOf(false) }
    // 15 Nov: Liquidity's self-review park to paper lifted: the PIN first, always.
    var liftAuth by remember { mutableStateOf(false) }

    // Switching an arm on, by its switch or by the parked arm's tap (13 Oct): the same flow either way - the Hero arm's own
    // confirmation, a paper-only arm at once, any other the automatic / approve choice (and the PIN in Live).
    fun switchOn(a: OrbArms.ArmView) {
        if (a.arm.hero) heroConfirm = a.arm.source
        else if (a.arm.paperOnly) actions.arm(a.arm.source, true, true, false)
        else choosing = a.arm.source
    }

    view.arms.forEachIndexed { i, a ->
        if (i > 0) Rule()
        Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f).clickable { detail = true }) {
                // COMPACT (15 Oct, Boss): the name, a short badge, ONE status line and the switch. A tap on the name opens a dialog
                // with only this arm's details - its rules, books, size (the lots control), parked indices, paper test, record,
                // what-ifs, charges and labels - and OK. A tap elsewhere on the row opens the day's detail.
                Row(verticalAlignment = Alignment.CenterVertically) {
                    ExplainedName(a.arm.label, orbExplanation(a, view, k75View.on), extra = {
                        OrbDialogExtras(a, onLots = { n, pick ->
                            if (com.optionslab.engine.orb.LiquidityLots.raises(n, pick)) lotsConfirm = n to pick else if (pick != n || a.lotsAsk != null) actions.lots(pick, false)
                        }, onUnpark = { actions.unpark(it) }, onSwitchOn = { switchOn(a) },
                            onWatched = { on -> actions.firstLiveWatched(on) }, onReenable = { reenableAuth = true },
                            openRead = openRead, paperRecord = paperRecord)
                    })
                    Spacer(Modifier.width(8.dp))
                    // The bot stopped for today: an armed arm never looks normally ARMED (it makes no new entries today).
                    val dayStopped = view.stopped != null && a.armed
                    val (label, color) = when {
                        a.open != null -> if (a.open.live) "IN TRADE · LIVE" to p.oxblood else "IN TRADE · PAPER" to p.verdigris
                        dayStopped -> "STOPPED TODAY · ARMED" to p.oxblood
                        // 30 Oct (Boss: "dont keep any in paper only"): these trade live through their own Trade live switch (the mirror).
                        a.armed && a.arm.hero -> "ARMED · PAPER + ITS LIVE SWITCH" to p.amber
                        a.armed && a.arm.paperOnly -> "ARMED · AUTO · PAPER + ITS LIVE SWITCH" to p.verdigris
                        // 15 Nov: Liquidity in Live but on paper - its live entries parked to paper, or not switched on by Boss himself on
                        // Home; cleared but its park not read yet (the first moments after a start): said neutrally, never "switch it on".
                        a.armed && a.arm.liquidity && live && a.reviewPaused -> LIQ_PAUSED_BADGE to p.amber
                        a.armed && a.arm.liquidity && live && a.reviewParked -> LIQ_PARKED_BADGE to p.amber
                        a.armed && live && a.liveOk -> "ARMED · LIVE · ${if (a.automatic) "AUTO" else "APPROVE"}" to p.oxblood
                        a.armed && a.arm.liquidity && live && !a.cleared -> LIQ_PAPER_BADGE to p.amber
                        a.armed && a.arm.liquidity && live -> "ARMED · LIVE · CHECKING ITS PARK" to p.amber
                        a.armed && live -> "ARMED · LIVE · APPROVE (re-arm for auto)" to p.oxblood
                        a.armed -> "ARMED · PAPER · ${if (a.automatic) "AUTO" else "APPROVE"}" to p.verdigris
                        // 30 Oct (Boss): off never buys; it runs in shadow (would-be trades recorded).
                        else -> "OFF · SHADOW" to p.inkFaint
                    }
                    RowBadge(label, color)
                }
                // Safety, kept as short badges: an arm to be hidden still holding a position (it trades it to its exit first), and
                // Liquidity BANKNIFTY's live stop rule reached (its re-enable, with the PIN, is in the name's dialog).
                if (waiting(a.arm.source)) RowBadge("SWITCHING OFF AFTER ITS EXIT", p.amber, Modifier.padding(top = 2.dp))
                if (a.test?.stopped == true) RowBadge("LIVE ENTRIES STOPPED · PAPER", p.oxblood, Modifier.padding(top = 2.dp))
                Text(orbStatusLine(a, view), style = Type.bodySmall.copy(color = if (!a.armed && a.bossParked && a.open == null) p.amber else p.inkSoft, fontSize = 12.sp),
                    maxLines = 2, modifier = Modifier.testTag("orb-line:${a.arm.source}"))
                // 15 Nov: Liquidity's books on paper until Boss switches it on himself on Home, and its review's park (lifted with the PIN).
                if (a.armed && a.paperUntilSwitch.isNotEmpty())
                    Text("On paper until you switch it on yourself on Home (off, then on): ${a.paperUntilSwitch.joinToString(", ")}",
                        style = Type.bodySmall.copy(color = p.amber, fontSize = 12.sp), modifier = Modifier.testTag("orb-paper-until:${a.arm.source}"))
                if (a.reviewPaused) Text("Paused by its self-review: no new entries, paper or live. In Paper your switch on Home lifts it; " +
                    "in Live lifting it takes your PIN.", style = Type.bodySmall.copy(color = p.amber, fontSize = 12.sp))
                if (a.reviewParked) Text("Parked to paper (by its self-review or the change timeline's Undo): its next entries go to the " +
                    "paper account. Lifting the park takes your PIN.", style = Type.bodySmall.copy(color = p.amber, fontSize = 12.sp))
                if (a.reviewParked || a.reviewPaused) BrassButton(LIFT_PARK, Modifier.padding(top = 2.dp), tone = p.oxblood) { liftAuth = true }
                // 19 Nov (Boss's choice): "auto-stop off by Boss's choice" - which automatic stops no longer apply to Liquidity.
                autoStop(a.arm.source)?.let { Text(it, style = Type.bodySmall.copy(color = p.inkSoft, fontSize = 11.sp), maxLines = 3,
                    modifier = Modifier.testTag("orb-autostop:${a.arm.source}")) }
                // 30 Oct (Boss): an arm that is off runs in shadow - its would-be trades' record, under its line.
                a.offShadow?.let { Text(it, style = Type.bodySmall.copy(color = p.inkFaint, fontSize = 11.sp), maxLines = 2,
                    modifier = Modifier.testTag("orb-shadow:${a.arm.source}")) }
            }
            Switch(
                modifier = Modifier.semantics { contentDescription = "Arm ${a.arm.label}" },
                checked = a.armed,
                // The Hero arm takes its own confirmation (not proven); Liquidity 15+5 chooses automatic or approve.
                onCheckedChange = { on -> if (on) switchOn(a) else actions.arm(a.arm.source, false, a.automatic, false) },
                colors = SwitchDefaults.colors(checkedTrackColor = p.verdigris, checkedThumbColor = p.card),
            )
        }
        a.pending?.let { pd ->
            Column(Modifier.fillMaxWidth().padding(bottom = 10.dp).background(p.amber.copy(alpha = 0.12f), RoundedCornerShape(12.dp)).padding(12.dp)) {
                Text(approvalLine(pd, a.lots, live, k75View.on.takeIf { k75View.loaded }),
                    style = Type.bodySmall.copy(color = p.ink, fontWeight = FontWeight.SemiBold), modifier = Modifier.testTag("orb-approval:${a.arm.source}"))
                Row(Modifier.padding(top = 8.dp)) {
                    BrassButton(if (live) "Approve with PIN" else "Approve entry", Modifier.weight(1f), tone = if (live) p.oxblood else p.verdigris) {
                        if (live) reauthFor = a.arm.source else actions.approve(a.arm.source, false)
                    }
                    Spacer(Modifier.width(8.dp))
                    BrassButton("Skip", tone = p.inkSoft) { actions.skip(a.arm.source) }
                }
            }
        }
    }
    // The research shadows (no orders): for each arm that has them, one line - the only one, or the best of its two or three
    // (the tap lists them all) - then the new candidate. They never change what an arm trades.
    if (view.shadows.isNotEmpty()) {
        Rule()
        Column(Modifier.fillMaxWidth().padding(vertical = 8.dp).clickable { detail = true }) {
            Text("Shadows · no orders", style = Type.label.copy(color = p.inkFaint, fontSize = 11.sp, fontWeight = FontWeight.Bold))
            view.arms.forEach { a ->
                armShadowLine(view.shadows, a.arm.source)?.let { line ->
                    Text("${a.arm.label}: ${keepNumbersWhole(line)}", style = Type.bodySmall.copy(color = p.inkSoft, fontSize = 12.sp),
                        modifier = Modifier.padding(top = 2.dp))
                }
            }
            // The new candidate (no arm of its own): its own line and its shadow.
            view.shadows.filter { it.variant.arms.isEmpty() }.forEach { s ->
                Text("${s.variant.label}: new candidate, in the shadow only", style = Type.bodySmall.copy(color = p.inkSoft, fontSize = 12.sp),
                    modifier = Modifier.padding(top = 2.dp))
                Text(keepNumbersWhole(s.line), style = Type.bodySmall.copy(color = p.inkSoft, fontSize = 12.sp), modifier = Modifier.padding(start = 10.dp))
            }
            Text("Tap for every shadow's record and why its losers lost", style = Type.bodySmall.copy(color = p.inkFaint, fontSize = 12.sp),
                modifier = Modifier.padding(top = 2.dp))
        }
    }

    choosing?.let { src ->
        val label = view.arms.first { it.arm.source == src }.arm.label
        // 15 Nov (Boss: "no extra pin based approval needed"): Liquidity 15+5 is switched on in Live with no PIN of its own (going Live
        // took it); its live entries still pass every other gate. ORB and the others still take the PIN here.
        val liq = view.arms.first { it.arm.source == src }.arm.liquidity
        AlertDialog(
            onDismissRequest = { choosing = null },
            properties = DialogProperties(securePolicy = com.optionslab.app.security.Capture.policy),
            title = { Text("Arm $label" + if (live) " (LIVE)" else " (paper)", style = Type.title) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text(if (live) "The app is in LIVE: entries go to Zerodha, ${view.arms.first { it.arm.source == src }.lots?.let { com.optionslab.engine.orb.LiquidityLots.words(it) } ?: "1 lot"} MIS. " +
                        (if (liq) "No PIN of its own: it trades on Zerodha while this switch is on, through every live gate (AI trades go live, the guard, the kill switch, the day lock). "
                            else "Arming takes your PIN or fingerprint once. ") +
                        "An open position always exits in the account it entered."
                        else if (liq) "The app is in Paper: entries go to the paper account. When you switch the app to Live (with your PIN), it trades on Zerodha while this switch is on."
                        else "The app is in Paper: entries go to the paper account. To trade automatically on Zerodha, switch to Live and arm it again (PIN once).",
                        style = Type.bodySmall.copy(color = p.inkSoft))
                    OrbChoice("Automatic", "Buys on the breakout and sells on the stop, target or 15:10 by itself, every trading day, until you switch it off.") {
                        if (live && !liq) armAuth = src to true else actions.arm(src, true, true, false); choosing = null
                    }
                    OrbChoice("Ask me to approve", "You get a notification on a breakout; the entry goes only if you approve before the next bar closes.") {
                        if (live && !liq) armAuth = src to false else actions.arm(src, true, false, false); choosing = null
                    }
                    Note(if (view.arms.first { it.arm.source == src }.arm.liquidity)
                        "Either way the stop 15% below the price paid rests as an order (paper book, or an SL order at Zerodha), and the exits at the next liquidity, on a failed break, on new liquidity and at 15:10 run by themselves."
                        else view.arms.first { it.arm.source == src }.arm.let { arm ->
                            "Either way the −40 stop rests as an order (paper book, or an SL order at Zerodha) and the profit lock moves that order up, " +
                                "never down (${rungsOf(arm)}; breakeven is after charges), so at Zerodha it sells at the lock even with the app closed. " +
                                "The +${com.optionslab.engine.orb.OrbRules.targetFor(arm).toInt()} target and the 15:10 square-off run by themselves."
                        }, Modifier.padding(top = 8.dp))
                }
            },
            confirmButton = {},
            dismissButton = { TextButton({ choosing = null }) { Text("Cancel") } },
        )
    }
    // The ORB arms' own words (15 Nov: Liquidity 15+5 never asks here - its switch needs no PIN of its own).
    armAuth?.let { (src, auto) -> reauth("Enter your app PIN to arm ORB on Zerodha. It then trades real money by itself until you switch it off.",
        { armAuth = null; actions.arm(src, true, auto, true) }, { armAuth = null }) }
    reauthFor?.let { src -> reauth(null, { reauthFor = null; actions.approve(src, true) }, { reauthFor = null }) }
    if (liftAuth) reauth("Enter your app PIN to lift Liquidity's park to paper and its pause. Its books cleared by your switch then trade on Zerodha again while the app is in Live.",
        { liftAuth = false; actions.liftLiquidityPark(true) }, { liftAuth = false })
    if (reenableAuth) reauth("Enter your app PIN to let Liquidity BANKNIFTY take live entries again after its stop rule. Its stop rule then counts from now.",
        { reenableAuth = false; actions.reenableLiquidityLive(true) }, { reenableAuth = false })
    heroConfirm?.let { src ->
        // Final review F7: the live state is worked out on the IO threads, never in composition on the main thread.
        val heroLive by androidx.compose.runtime.produceState("live state not read yet", src) {
            value = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                com.optionslab.app.data.ArmLive.stateOf(com.optionslab.engine.orb.HeroRules.ARM.source)
            }
        }
        AlertDialog(
            onDismissRequest = { heroConfirm = null },
            properties = DialogProperties(securePolicy = com.optionslab.app.security.Capture.policy),
            title = { Text("Arm Hero (expiry) (paper)", style = Type.title) },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text(com.optionslab.engine.orb.HeroRules.NOT_PROVEN + ". Arming it here is paper; its live copy goes by its own " +
                        "Trade live and Shadow switches ($heroLive).",
                        style = Type.body.copy(color = p.oxblood, fontWeight = FontWeight.SemiBold))
                    Text("On NIFTY expiry days only, from 13:30 to 14:45: when the ATM straddle is 15% above its low since 12:00 and " +
                        "NIFTY has moved 0.25% in 15 minutes, it buys the nearest OTM option on that side priced Rs 1–5 with a LIMIT " +
                        "order, up to Rs 5,000 of premium, once a day. It sells half at 5× the price paid and the rest at 20× or 15:05, " +
                        "with a stop at −60% of the premium on a minute's close.", style = Type.bodySmall.copy(color = p.inkSoft))
                    Note("The study, with the old exits (all out at 15:05): +Rs 4.4 lakh in 2023–24, but three trades made all of it; " +
                        "2025–26 out of sample lost on all 13 trades (−Rs 64,190). The new exits are not proven either. Expect about " +
                        "Rs 5,000 lost on most firing days. It disarms itself after 12 losing expiry " +
                        "days in a row or Rs 50,000 lost.", Modifier.padding(top = 8.dp))
                }
            },
            confirmButton = { TextButton({ heroConfirm = null; actions.arm(src, true, true, false) }) { Text("Arm on paper") } },
            dismissButton = { TextButton({ heroConfirm = null }) { Text("Cancel") } },
        )
    }
    lotsConfirm?.let { (from, to) ->
        AlertDialog(
            onDismissRequest = { lotsConfirm = null },
            properties = DialogProperties(securePolicy = com.optionslab.app.security.Capture.policy),
            title = { Text("Liquidity 15+5: ${com.optionslab.engine.orb.LiquidityLots.words(to)}?", style = Type.title) },
            text = {
                Text(keepNumbersWhole("Each new entry will buy ${com.optionslab.engine.orb.LiquidityLots.words(to)} of its contract's lot instead of " +
                    "${com.optionslab.engine.orb.LiquidityLots.words(from)} - ${to}x the rupees won or lost a trade, the 15% stop and every exit on all of it. " +
                    "An open position keeps its own quantity." + if (live) " On Zerodha the Bot settings' max lots and daily loss still apply." else ""),
                    style = Type.bodySmall.copy(color = p.inkSoft))
            },
            confirmButton = { TextButton({ lotsConfirm = null; if (raiseAsksPin()) lotsAuth = to else actions.lots(to, false) }) { Text("Trade ${com.optionslab.engine.orb.LiquidityLots.words(to)}") } },
            dismissButton = { TextButton({ lotsConfirm = null }) { Text("Cancel") } },
        )
    }
    lotsAuth?.let { to -> reauth(LIQ_LOTS_WHY, { lotsAuth = null; actions.lots(to, true) }, { lotsAuth = null }) }
    if (detail) OrbDetail(view, onShadowOff = { actions.shadowOff(it) }, replay = replay) { detail = false }
}

/** Liquidity 15+5 in words (its name's dialog). */
internal const val LIQ_DESCRIPTION = "BANKNIFTY (15 + 5-min) + FINNIFTY (30 + 5-min) + MIDCPNIFTY (15 + 5-min) liquidity pool taken on a swing zone · " +
    "stop −15% · out 30 index pts back (FINNIFTY 15, MIDCPNIFTY 8) or not +5% in 20 min · else at the next liquidity"

/** The Hero (expiry) arm in words (its name's dialog). */
internal fun heroDescription(): String = "NIFTY expiry days only · 13:30–14:45 straddle +15% and a 0.25% move in 15 min · buys a Rs 1–5 OTM option, " +
    "Rs 5,000 · ${com.optionslab.engine.orb.HeroRules.EXITS} · ${com.optionslab.engine.orb.HeroRules.NOT_PROVEN}"

/**
 * An arm's one status line on its compact row (15 Oct): its open position with the mark, stop and lock; else the day's stop; its
 * park; "Off"; or what it waits for now. The rules, records and research are in its name's dialog ([orbExplanation]).
 */
internal fun orbStatusLine(a: OrbArms.ArmView, view: OrbArms.View): String = a.open?.let { o ->
    val m = a.mark
    "${o.right} ${o.symbol.takeLast(7).dropLast(2)} · in ${px(o.entry)}" + (m?.let { " · now ${px(it)} · ${rs((it - o.entry) * o.qty)}" } ?: "") +
        (o.stopTrigger?.let { " · stop ${px(it)}" } ?: "") +
        // The Hero arm: the part already sold at 5x.
        (o.soldAt?.takeIf { o.sold > 0 }?.let { " · ${o.sold} sold @ ${px(it)}" } ?: "") +
        // The profit lock earned so far (25 / 50 / 75 % of the target reached -> breakeven after charges / +25% / +50%).
        (com.optionslab.engine.orb.ProfitLock.targetOf(a.arm)?.takeIf { o.ladder }
            ?.let { tg -> com.optionslab.engine.orb.ProfitLock.level(o.entry, tg, o.peak ?: o.entry,
                com.optionslab.engine.orb.ProfitLock.roundTripPerUnit(o.entry, o.qty)) }
            ?.let { " · locked ${px(it)}" } ?: "")
} ?: when {
    view.stopped != null && a.armed -> view.stopped.orEmpty()
    // Parked on Boss's choice (13 Oct): said short; its tested record is in the name's dialog, the tap under it switches it back on.
    !a.armed && a.bossParked -> com.optionslab.engine.orb.FamilyPark.ROW
    !a.armed -> "Off"
    // The day's closed trades, when there are any: "Today: 2 closed · ₹1,773 after charges".
    a.today.any { !it.open } -> a.today.filter { !it.open }.let { c -> "Today: ${c.size} closed · ${rs(c.sumOf { (it.grossPnl ?: 0.0) - it.charges })} after charges" }
    a.arm.liquidity -> "Watching " + com.optionslab.engine.orb.LiquidityRules.UNDERLYINGS.filter { it !in a.parked }.joinToString(", ")
    a.arm.hero -> OrbArms.describe(a.status)
    else -> OrbArms.describe(a.status, a.arm) + (view.range?.let { r -> " Range ${px(r.second)}–${px(r.first)}." } ?: "")
}

/**
 * Home's approval card line for a waiting signal [pd]: the bar, the side, the size ([lots]: Boss's Liquidity lots; null: 1 lot), the account
 * ([live]) and when it lapses. 1 Dec 2026 (review): a signal Liquidity K75 took says 1 lot and K75's exit, as its notice ([OrbArms.approvalText])
 * - and, if the switch ([k75On]) went off since, that the approval takes Liquidity's own exits (still 1 lot); null: the switch not read yet
 * after a start (the approval waits for it). Pure.
 */
internal fun approvalLine(pd: com.optionslab.app.data.OrbArms.Pending, lots: Int?, live: Boolean, k75On: Boolean?): String {
    val size = if (pd.k75) com.optionslab.engine.orb.LiquidityLots.words(com.optionslab.engine.orb.LiqK75.LOTS)
        else lots?.let { com.optionslab.engine.orb.LiquidityLots.words(it) } ?: "1 lot"
    val k75 = when {
        !pd.k75 -> ""
        k75On == null -> " ${com.optionslab.app.data.OrbArms.K75_ON_APPROVAL}. (Its switch is still being read after the start: approve in a moment.)"
        k75On -> " ${com.optionslab.app.data.OrbArms.K75_ON_APPROVAL}."
        else -> " Liquidity K75 was switched off since this signal: approved, it takes Liquidity's own exits (still 1 lot)."
    }
    return "Breakout on the %02d:%02d bar: BUY ${pd.right}, $size, ${if (live) "LIVE on Zerodha" else "paper"}. Lapses at %02d:%02d."
        .format(pd.signalBar.hour, pd.signalBar.minute, pd.expires.hour, pd.expires.minute) + k75
}

/**
 * 1 Dec 2026 (Boss's exception, failed gates): Liquidity's row while Liquidity K75 ([com.optionslab.engine.orb.LiqK75]) is on for its new signals -
 * its rule, record and the phone's own figures, labelled - or null while it is off (V4 / V5's line then, as before).
 */
internal fun k75Line(on: Boolean): String? = if (!on) null else with(com.optionslab.engine.orb.LiqK75) {
    "$LABEL on for new signals: $RULE. $RECORD. As the phone runs it: $PHONE_RECORD. $STOP_RECORD. V4 / V5 do not act on these trades; " +
        "switch it off in Bot settings (one tap)."
}

/**
 * What an arm's name opens (15 Oct, compact rows): its rules and exits, its profit lock, its research record and park, its signal
 * source (the Hero arm's is not the default), Liquidity's books' states, sizes, parked indices and pre-registered candidates, its
 * best shadow, and its charges with the re-entry cap. One paragraph each.
 */
internal fun orbExplanation(a: OrbArms.ArmView, view: OrbArms.View, k75On: Boolean = com.optionslab.app.data.LiqK75Exit.isOn()): List<String> {
    val out = ArrayList<String>()
    val src = a.arm.source
    when {
        a.arm.liquidity -> {
            out += LIQ_DESCRIPTION + "."
            // 15 Nov (Boss's exception, CLAUDE.md): the breakeven rule on its new trades, when on (Bot settings).
            // 1 Dec 2026 (Boss's exception): Liquidity K75 on its new signals, when on (Bot settings) - in place of V4 / V5 for them.
            k75Line(k75On)?.let { out += it }
                ?: stepTrailLine(src, com.optionslab.app.data.StepTrailExits.isOn(), com.optionslab.app.data.StepTrailExits.lockOn())?.let { out += it }
            if (a.armed && a.status.isNotBlank()) out += a.status
            a.lots?.let { out += com.optionslab.engine.orb.LiquidityLots.line(it, a.lotSizes) }
            a.parked.forEach { idx -> out += "$idx parked on your OK (${com.optionslab.engine.orb.ParkedArms.record(idx)}): its books stay off with the switch." }
            a.shadow?.let { out += com.optionslab.engine.orb.LiquidityShadow.line(it) }
            out += com.optionslab.engine.orb.ArmsCleanup.NIFTY_NOTE + "."
        }
        a.arm.hero -> {
            out += heroDescription() + "."
            out += com.optionslab.engine.orb.HeroRules.SIGNAL_SOURCE + "."
        }
        else -> {
            out += when {
                a.arm.fade -> "BANKNIFTY touch of the range edge, faded to the middle · paper only · -40 / +40 · profit lock ${rungsOf(a.arm)}"
                a.arm.sweep -> "BANKNIFTY failed break of the opening range, faded · paper only · -40 / +80 · profit lock ${rungsOf(a.arm)}"
                else -> "BANKNIFTY opening-range break" + (if (a.arm.freshOnly) ", fresh breaks only" else "") + " · profit lock ${rungsOf(a.arm)}"
            }
            if (a.bossParked) out += com.optionslab.engine.orb.FamilyPark.rowLine(src) + "."
            a.record?.let { out += recordLine(it) }
            armShadowLine(view.shadows, src)?.let { out += "Shadow: $it" }
        }
    }
    // The day's closed trades (on the row only when nothing is open).
    a.today.filter { !it.open }.takeIf { it.isNotEmpty() }?.let { c -> out += "Today: ${c.size} closed · ${rs(c.sumOf { (it.grossPnl ?: 0.0) - it.charges })} after charges" }
    a.chargesLine?.let { out += it }
    OrbArms.capLine(a.arm)?.let { out += it }
    return out
}

/**
 * The controls and cards that belong to ONE arm, shown in that arm's own dialog (15 Oct, compact rows): a parked arm's switch-back,
 * Liquidity's size (the lots control and a restore's waiting size), its parked indices' switch-back, its BANKNIFTY paper test
 * (freeze, live stop rule and its PIN-only re-enable, the go-live checklist, fills), its open position's exits and its paper
 * record. Never another arm's.
 */
@Composable
private fun OrbDialogExtras(
    a: OrbArms.ArmView, onLots: (Int, Int) -> Unit, onUnpark: (String) -> Unit, onSwitchOn: () -> Unit, onWatched: (Boolean) -> Unit,
    onReenable: () -> Unit, openRead: (suspend (OrbArms.Position) -> OrbArms.LiquidityOpenNow?)?,
    paperRecord: (suspend () -> com.optionslab.ira.LiquidityEquity.Equity?)?,
) {
    val p = LocalPalette.current
    if (!a.armed && a.bossParked) {
        if (a.open != null) Text(keepNumbersWhole(com.optionslab.engine.orb.FamilyPark.ROW + ": its open position is still managed to its exit."),
            style = Type.bodySmall.copy(color = p.amber, fontSize = 12.sp))
        Text("Switch ${a.arm.label} back on", style = Type.bodySmall.copy(color = p.ink, fontSize = 12.sp, fontWeight = FontWeight.SemiBold),
            modifier = Modifier.testTag("orb-unpark:${a.arm.source}").heightIn(min = 48.dp).clickable { onSwitchOn() }.padding(vertical = 4.dp))
    }
    // Liquidity 15+5's size for new entries (a raise asks first, a cut applies at once); an open position keeps its own quantity.
    a.lots?.let { n ->
        LotsChooser(n) { pick -> onLots(n, pick) }
        // A restore's higher size waits for Boss: it never raised the size by itself.
        a.lotsAsk?.let { w -> Text(keepNumbersWhole("The backup had ${com.optionslab.engine.orb.LiquidityLots.words(w)}: it trades " +
            "${com.optionslab.engine.orb.LiquidityLots.words(n)} until you choose $w."), style = Type.bodySmall.copy(color = p.amber, fontSize = 12.sp)) }
    }
    a.parked.forEach { idx ->
        Text("Switch $idx back on", style = Type.bodySmall.copy(color = p.ink, fontSize = 12.sp, fontWeight = FontWeight.SemiBold),
            modifier = Modifier.heightIn(min = 48.dp).clickable { onUnpark(idx) }.padding(vertical = 4.dp))
    }
    a.test?.let { t -> LiquidityTestLines(t, onWatched = onWatched, onReenable = onReenable) }
    // Liquidity 15+5's open position, live: its exits as they stand and how far each is (reads only; never in the GOLD build).
    if (a.arm.liquidity && a.open != null && !com.optionslab.app.BuildConfig.GOLD) LiquidityOpenPanel(a.open, a.mark, openRead)
    // Its paper record since its forward test began, against its backtest (reads only, never in the GOLD build).
    if (a.arm.liquidity && paperRecord != null && !com.optionslab.app.BuildConfig.GOLD)
        LiquidityEquityCard(a.today.count { !it.open && !it.live }, paperRecord)
}

/** "Lots: 1 · 2 · 3": the size chosen in bold; each figure a 48 dp target. */
@Composable
private fun LotsChooser(lots: Int, onPick: (Int) -> Unit) {
    val p = LocalPalette.current
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text("Lots:", style = Type.bodySmall.copy(color = p.inkSoft, fontSize = 12.sp))
        com.optionslab.engine.orb.LiquidityLots.CHOICES.forEachIndexed { i, n ->
            if (i > 0) Text("·", style = Type.bodySmall.copy(color = p.inkFaint))
            val on = n == lots
            androidx.compose.foundation.layout.Box(
                Modifier.sizeIn(minWidth = 48.dp, minHeight = 48.dp)
                    .semantics { contentDescription = "Liquidity $n lot${if (n == 1) "" else "s"}" + if (on) ", chosen" else "" }
                    .clickable { onPick(n) },
                contentAlignment = Alignment.Center,
            ) {
                Text(keepNumbersWhole("$n"), style = Type.body.copy(color = if (on) p.verdigris else p.inkSoft, fontSize = 15.sp,
                    fontWeight = if (on) FontWeight.Bold else FontWeight.Normal),
                    modifier = if (on) Modifier.background(p.verdigris.copy(alpha = 0.12f), RoundedCornerShape(50)).padding(horizontal = 8.dp, vertical = 2.dp)
                        else Modifier.padding(horizontal = 8.dp, vertical = 2.dp))
            }
        }
    }
}

@Composable
private fun OrbChoice(title: String, detail: String, onClick: () -> Unit) {
    val p = LocalPalette.current
    Column(Modifier.fillMaxWidth().padding(top = 10.dp).background(p.chip, RoundedCornerShape(12.dp)).clickable(onClick = onClick).padding(12.dp)) {
        Text(title, style = Type.body.copy(color = p.ink, fontWeight = FontWeight.SemiBold))
        Text(detail, style = Type.bodySmall.copy(color = p.inkSoft, fontSize = 12.sp))
    }
}

/** The day in full: strike, contracts, range, every trade of both arms, the evening replay and the pass rule. */
@Composable
private fun OrbDetail(v: OrbArms.View, onShadowOff: (String) -> Unit = {},
                      replay: suspend (OrbArms.Position) -> com.optionslab.ira.LiquidityReplay.Replay? = { null }, onClose: () -> Unit) {
    val p = LocalPalette.current
    // A closed Liquidity 15+5 paper trade tapped: its replay over the detail (never in the GOLD build).
    var replaying by remember { mutableStateOf<OrbArms.Position?>(null) }
    AlertDialog(
        onDismissRequest = onClose,
        properties = DialogProperties(securePolicy = com.optionslab.app.security.Capture.policy),
        title = { Text("Arms · today", style = Type.title) },
        text = {
            Column(Modifier.heightIn(max = 520.dp).verticalScroll(rememberScrollState())) {
                val small = Type.bodySmall.copy(color = p.ink, fontSize = 12.sp)
                val soft = Type.bodySmall.copy(color = p.inkSoft, fontSize = 12.sp)
                val head = Type.body.copy(color = p.ink, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                v.legs?.let { l -> Text("Strike ${l.strike} (09:20 bar) · expiry ${l.expiry} · lot ${l.ce.lotSize}", style = small) }
                    ?: Text("No strike fixed yet today (set from the 09:20 bar once an arm runs).", style = soft)
                v.range?.let { r -> Text("Opening range ${px(r.second)} – ${px(r.first)}", style = small) }
                v.stopped?.let { s -> Text(s, style = small.copy(fontWeight = FontWeight.SemiBold), modifier = Modifier.padding(top = 8.dp)) }
                for (a in v.arms) {
                    Text(a.arm.label, style = head, modifier = Modifier.padding(top = 12.dp))
                    Text(OrbArms.describe(a.status, a.arm), style = soft)
                    // ORB, ORB Fresh, ORB Sweep, Range Fade: their 2021–2026 record, as information (never a block).
                    a.record?.let { r -> Text(keepNumbersWhole(recordLine(r)), style = soft) }
                    if (a.today.isEmpty()) Text("No trades today.", style = soft)
                    // The pre-trade checks in shadow (R17): what the costs took of the expected move, and the smart stop (memory only).
                    com.optionslab.app.data.PreTradeShadow.lines(a.arm.source, java.time.LocalDate.now(com.optionslab.engine.IST))
                        .forEach { Text(keepNumbersWhole("  Shadow · $it"), style = soft) }
                    // Liquidity 15+5: a closed paper trade opens its replay (the chart around it, the result and its lesson).
                    if (a.today.any { replayable(a, it) }) Text("Tap a closed trade to replay it.", style = soft)
                    a.today.forEach { t ->
                        val tail = if (t.open) "open" else "${px(t.exit ?: 0.0)} ${t.why?.replace('_', ' ')} · ${rs((t.grossPnl ?: 0.0) - t.charges)}"
                        // Liquidity 15+5's quantity said (its size can be 1-3 lots); the rupees are the trade's own at that quantity.
                        val qty = if (a.arm.liquidity) " ×${t.qty}" else ""
                        val line = "%02d:%02d".format(t.entryTime.hour, t.entryTime.minute) + " ${if (t.live) "LIVE" else "paper"} BUY ${t.right}$qty @ ${px(t.entry)} → $tail"  // no text in a format string (14 Oct)
                        if (replayable(a, t)) Text(line, style = small.copy(color = p.verdigris),
                            modifier = Modifier.heightIn(min = 48.dp).clickable(onClickLabel = "Replay this trade") { replaying = t }.padding(vertical = 4.dp))
                        else Text(line, style = small)
                        // 20 Nov 2026 (audit): a live entry Boss's free-cash cut made smaller says so ("bought 2 of 3 lots (free cash)").
                        t.askedWords?.let { Text("  $it", style = soft) }
                        // 22 Oct: the time machine's odds of this entry, once checked (shadow only).
                        TimeMachineLine(t.entryOrderId)
                        // The Hero arm: the half sold at 5x, and the book (bid / ask / quantities, or the last price) at the signal and each exit.
                        t.soldAt?.takeIf { t.sold > 0 }?.let { s ->
                            Text(keepNumbersWhole("  ${t.sold} sold @ ${px(s)} at 5×" + (t.soldTime?.let { " (%02d:%02d)".format(it.hour, it.minute) } ?: "") +
                                ", ${t.qty} held to the end"), style = soft)
                        }
                        t.seen.forEach { Text(keepNumbersWhole("  " + com.optionslab.engine.orb.HeroRules.seenLine(it)), style = soft) }
                    }
                }
                v.replay?.let { r ->
                    Text("Evening replay · ${v.replayDay}", style = head, modifier = Modifier.padding(top = 14.dp))
                    Text("Index closed ${if (r.optBoolean("up")) "up" else "down"}. Decide on a bar's close, fill on the next bar's open; no orders.", style = soft)
                    r.optString("note").takeIf { it.isNotEmpty() }?.let { Text(it, style = soft) }
                    for (a in v.arms) {
                        val arr = r.optJSONArray(a.arm.source) ?: continue
                        val total = (0 until arr.length()).sumOf { arr.getJSONObject(it).getDouble("pnl") }
                        Text("${a.arm.label}: ${arr.length()} trade(s), ${rs(total)} before charges", style = small)
                        for (i in 0 until arr.length()) arr.getJSONObject(i).let { t ->
                            Text("  ${t.getString("bar")} ${t.getString("right")} ${px(t.getDouble("entry"))} → ${px(t.getDouble("exit"))} ${t.getString("why").replace('_', ' ')}", style = soft)
                            // Liquidity has priority over the ORB arms: the app would not have taken this one.
                            t.optString("refused").takeIf { it.isNotEmpty() }?.let { Text("    not taken by the app: $it", style = soft) }
                        }
                    }
                }
                // The shadows (no orders): each variant's record and its trades, newest first.
                if (v.shadows.isNotEmpty()) {
                    Text("Shadows · no orders", style = head, modifier = Modifier.padding(top = 14.dp))
                    Text("What each rule would have done at live prices, paper fills and real charges. Nothing is ordered unless you " +
                        "say yes to re-arming one on paper.", style = soft)
                    for (s in v.shadows) {
                        Text("${s.variant.label} · ${s.variant.name}", style = small.copy(fontWeight = FontWeight.SemiBold), modifier = Modifier.padding(top = 8.dp))
                        Text(keepNumbersWhole(s.line), style = small)
                        Text(s.variant.description, style = soft)
                        // Why its losers lost (the losing-trades study's groups).
                        com.optionslab.engine.orb.ShadowStudy.reasonLine(s.losses)?.let { Text(keepNumbersWhole("Its losers: $it"), style = soft) }
                        if (s.trades.isEmpty()) Text("No shadow trades yet.", style = soft)
                        s.trades.asReversed().take(40).forEach { t ->
                            val tail = if (t.open) "open" else "${px(t.exit ?: 0.0)} ${t.why?.replace('_', ' ')} · ${rs(t.net ?: 0.0)}"
                            val hm = "%02d:%02d".format(t.entryTime.hour, t.entryTime.minute)
                            Text(keepNumbersWhole("${t.entryTime.toLocalDate()} $hm ${if (t.paper) "paper" else "shadow"} ${t.right} ${t.strike} @ ${px(t.entry)} → $tail"),
                                style = soft)
                        }
                        if (s.armed) TextButton({ onShadowOff(s.variant.id) }) { Text("Switch ${s.variant.name} off (back to the shadow)") }
                    }
                }
                val f = v.forward
                Text("ORB forward test (pre-registered)", style = head, modifier = Modifier.padding(top = 14.dp))
                Text("${f.trades} of 60 trades · ${f.days} of 40 days · net ${rs(f.net)} after charges" + if (f.finished) " · FINISHED" else "", style = small)
                f.checks.forEach { (name, ok) -> Text("${if (ok) "✓" else "✗"} $name", style = small.copy(color = if (ok) p.verdigris else p.oxblood)) }
                Note("A pass earns a longer forward test at the same size, not real money. Trades you close with Stop for today are left out.",
                    Modifier.padding(top = 8.dp))
            }
        },
        confirmButton = { TextButton(onClose) { Text("Close") } },
    )
    replaying?.let { t -> LiquidityReplayDialog(t, replay) { replaying = null } }
}

/** A trade the detail can replay: a closed Liquidity 15+5 paper trade (never in the GOLD build). */
private fun replayable(a: OrbArms.ArmView, t: OrbArms.Position): Boolean =
    a.arm.liquidity && !t.open && !t.live && !com.optionslab.app.BuildConfig.GOLD

/**
 * The record line in the day's detail for ORB, ORB Fresh, ORB Sweep or Range Fade: Boss un-retired it on 07 Oct 2026,
 * and what it lost on the 2021–2026 real data - information, never a block.
 */
internal fun recordLine(r: com.optionslab.engine.orb.RetiredArms.Retired): String =
    "You un-retired it on 07 Oct 2026. Its record: ${com.optionslab.engine.orb.RetiredArms.line(r)}."

/**
 * An arm's line in the Shadows section: its one shadow's line, or with two or three the best one's as
 * "Best of N shadows · ..." - the same best as Live vs backtest's ([com.optionslab.app.data.ForwardRecords.bestShadowIndex]:
 * against its own research, not the raw net); null with none.
 */
internal fun armShadowLine(shadows: List<com.optionslab.app.data.ShadowArms.Row>, source: String): String? {
    val mine = shadows.filter { s -> s.variant.arms.any { it.source == source } }
    val best = mine.getOrNull(com.optionslab.app.data.ForwardRecords.bestShadowIndex(mine)) ?: return null
    return com.optionslab.engine.orb.ShadowRules.bestOf(mine.size, best.line)
}

/** Money and counts never break across lines (word joiners inside each figure, e.g. "(+₹1,158"). */
private val FIGURE = Regex("""[(]?[+−-]?₹?\d[\d,.]*""")
internal fun keepNumbersWhole(s: String): String = FIGURE.replace(s) { m -> m.value.toList().joinToString("\u2060") }

/** The profit lock's rungs for [arm] in words ("+10 → breakeven, +20 → +10, +30 → +20"; ORB Sweep's on its +80). */
internal fun rungsOf(arm: com.optionslab.engine.orb.Arm): String =
    com.optionslab.engine.orb.ProfitLock.describeRungs(com.optionslab.engine.orb.OrbRules.targetFor(arm))
