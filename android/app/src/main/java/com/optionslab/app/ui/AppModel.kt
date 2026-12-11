package com.optionslab.app.ui

import android.app.Application
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.optionslab.app.data.Alarms
import com.optionslab.app.data.AppSettings
import com.optionslab.app.data.Ledger
import com.optionslab.app.data.Market
import com.optionslab.app.data.PriceAlarm
import com.optionslab.app.data.Store
import com.optionslab.app.security.Integrity
import com.optionslab.app.security.SecurePrefs
import com.optionslab.app.work.Jobs
import com.optionslab.app.work.Tasks
import com.optionslab.engine.BacktestReport
import com.optionslab.engine.Costs
import com.optionslab.engine.ExpiryPut
import com.optionslab.engine.Ic
import com.optionslab.engine.LinReg
import com.optionslab.engine.Manifest
import com.optionslab.engine.Monitor
import com.optionslab.engine.Provenance
import com.optionslab.engine.SignalBacktest
import com.optionslab.engine.Summary
import com.optionslab.engine.UtBot
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.LocalDate

sealed interface Load<out T> {
    data object Idle : Load<Nothing>
    data class Busy(val label: String, val progress: Float = -1f) : Load<Nothing>
    data class Done<T>(val value: T) : Load<T>
    data class Failed(val why: String) : Load<Nothing>
}

/** One arm of the comparison: a named variant of the strategy. */
data class Arm(val name: String, val note: String, val params: ExpiryPut.Params)

data class ArmResult(val arm: Arm, val summary: Summary?, val skipped: Int, val curve: List<Double>)

data class HealthResult(val source: String, val window: List<Monitor.Row>, val total: Int, val checks: List<Monitor.Check>) {
    val verdict: Monitor.Status get() = Monitor.verdict(checks)
}

data class BrokerState(val configured: Boolean, val linked: Boolean, val loggedIn: Boolean, val user: String?, val expires: java.time.ZonedDateTime?, val maskedKey: String)

data class Account(
    val funds: com.optionslab.app.data.Broker.Funds?,
    val book: com.optionslab.app.data.Broker.Positions,
    val orders: List<com.optionslab.app.data.Broker.OrderRow>,
    val trades: List<com.optionslab.app.data.Broker.Trade>,
    val holdings: List<com.optionslab.app.data.Broker.Holding>,
    val at: java.time.ZonedDateTime = Market.now(),
    /** Zerodha's own charges for today's orders ([com.optionslab.app.data.ZerodhaCharges]), or null: the estimate. */
    val exactCharges: Double? = null,
) {
    val positions: List<com.optionslab.app.data.Broker.Position> get() = book.net
    /**
     * Today's charges: Zerodha's exact figure when it answered ([exactCharges]), else estimated from today's filled
     * trades. Zerodha's P&L is before charges, and the screens show this on a small line under it - "Charges ₹X", or
     * "Charges ≈ ₹X (estimate)" ([chargesEstimate]). Display only: no limit reads it.
     */
    val charges: Double by lazy { exactCharges ?: com.optionslab.app.data.TradeBook.liveCharges(trades) }
    /** Is [charges] the estimate (Zerodha's exact figure not known for today's orders)? */
    val chargesEstimate: Boolean get() = exactCharges == null
}

/** Orders awaiting the owner's decision, with every gate's verdict attached. */
/** A bracket's exits: any of a fixed stop, a trailing distance (points) and a target. */
data class ProtectSpec(val stop: Double?, val trail: Double?, val target: Double?) {
    val any: Boolean get() = stop != null || trail != null || target != null
}

data class OrderPlan(
    val title: String,
    val session: LocalDate?,
    val legs: List<com.optionslab.engine.Kite.Order>,
    val quotes: Map<String, com.optionslab.app.data.Broker.Quote>,
    val refusals: List<List<String>>,
    val holdToSettlement: Boolean,
    /** Closing orders: each only reduces a position you already hold. */
    val exit: Boolean = false,
    /** Zerodha's basket margin for these legs, or why it could not be read. */
    val margin: com.optionslab.app.data.Broker.Margin? = null,
    /** A bracket: stop / trailing distance / target, set on the position once this order has filled. */
    val protect: ProtectSpec? = null,
    val marginNote: String? = null,
    /** Who is sending it, shown on its orders, trades, positions and fill notices ([com.optionslab.app.data.Origins]). */
    val source: String = com.optionslab.app.data.Origins.MANUAL,
    /**
     * 18 Oct (review): when its prices were read (the phone's clock, ms). The direct send checks it at the PIN: an entry priced
     * more than [com.optionslab.engine.Kite.PRICE_MAX_AGE_MS] ago is not sent, an exit is priced again ([AppModel.confirmDirect]).
     */
    val pricedAt: Long = System.currentTimeMillis(),
) {
    val sendable: Boolean get() = legs.isNotEmpty() && refusals.all { it.isEmpty() } && margin?.short != true

    /**
     * 22 Oct: each leg's verdict with the fingerprint of the exact leg the checks judged ([com.optionslab.app.data.OrderVerdicts]):
     * stamped whenever the checks run (the plan priced, a limit price typed, the final check at the send; [AppModel.stamped]). The
     * sender recomputes the fingerprint of what it sends and refuses a difference. Derived from the legs and the refusals, so not
     * part of the plan's equality (a stuck leg's plan is still the plan on the screen); empty until stamped, and on every copy.
     */
    @Volatile var verdicts: List<com.optionslab.engine.risk.OrderFingerprint.Verdict> = emptyList()

    /** The fields of leg [i] as it would be sent now (the fingerprint the review shows against its verdict's). */
    fun fieldsNow(i: Int, day: java.time.LocalDate): com.optionslab.engine.risk.OrderFingerprint.Fields =
        com.optionslab.app.data.OrderVerdicts.liveFields(legs[i], day, com.optionslab.app.data.OrderVerdicts.sourceOf(legs[i], null), protect?.stop, protect?.target)

    /** Every leg's verdict passed and still matches the leg as it stands today (gate 1 of the three gates). */
    fun fingerprintsMatch(day: java.time.LocalDate): Boolean =
        legs.isNotEmpty() && verdicts.size == legs.size && legs.indices.all { i -> com.optionslab.engine.risk.OrderFingerprint.refusal(verdicts[i], fieldsNow(i, day)) == null }
}

data class SignalResult(
    val underlying: String, val day: LocalDate, val indicator: String,
    val bars: SignalBacktest.Bars, val buys: BooleanArray, val sells: BooleanArray,
    val trades: List<SignalBacktest.Trade>, val expiry: LocalDate?,
)

/** 18 Oct: an exit of a real Zerodha position in Paper mode goes only with the PIN asked for it ([AppModel.sendPlan]). */
internal const val PAPER_EXIT_PIN = "This is Paper mode: closing a real Zerodha position needs your PIN. Tap Close on it and enter your PIN."
/**
 * 18 Oct (Boss: "Live like paper, arms too"): what the Live switch says before the PIN it always asks now. One PIN, one step:
 * Live and "AI trades go live" together ([AppModel.goLive]).
 */
internal const val LIVE_PIN_ASK = "Enter your PIN to switch to Live. Your own orders then go to Zerodha straight after your PIN, as on paper, and " +
    "\"AI trades go live\" turns on with it. Each arm keeps its own live choice. Every paper strategy starts in Shadow: it records what " +
    "it would trade and sends nothing to Zerodha until you turn its Shadow off with your PIN (beside the Live switch); only then, with " +
    "its own \"Trade live\" on and outside the paper-only period, does it trade live."
/** 23 Nov 2026 (B6 review, fifth round, #5): what ends every refusal of Boss's exit - it can always go from Kite. */
internal const val KITE_ADVICE = " If it must go now, close it in Kite."

/** [t] ending with [KITE_ADVICE] (once, after a full stop). */
internal fun kiteAdvised(t: String): String = if ("close it in Kite" in t) t else t.trimEnd().let { if (it.endsWith(".")) "$it$KITE_ADVICE" else "$it.$KITE_ADVICE" }

/** 18 Oct (review): an entry whose price is too old at the PIN ([AppModel.confirmDirect]). */
internal val PRICE_TOO_OLD = "Not sent: its price is more than ${com.optionslab.engine.Kite.PRICE_MAX_AGE_MS / 1000} seconds old. Tap Buy or Sell again for a fresh price."
/** 18 Oct: a new position never goes to Zerodha in Paper mode. */
/** 22 Oct: the typed-"yes" gate held a real entry. */
internal const val YES_FIRST = "Not sent: type yes for this order first (the three gates; Settings → Zerodha → Real orders)."

internal const val PAPER_NO_ENTRY = "This is Paper mode: switch to Live with the badge at the top (and your PIN) to send real orders."

class AppModel(app: Application) : AndroidViewModel(app) {
    private val ctx get() = getApplication<Application>()

    private val _settings = MutableStateFlow(AppSettings.load())
    val settings: StateFlow<AppSettings> = _settings

    val backtest = MutableStateFlow<Load<BacktestReport>>(Load.Idle)
    val arms = MutableStateFlow<Load<List<ArmResult>>>(Load.Idle)
    val health = MutableStateFlow<Load<HealthResult>>(Load.Idle)
    val quotes = MutableStateFlow<Map<String, Market.Quote>>(emptyMap())
    val quoteNote = MutableStateFlow<String?>(null)
    val livePositions = MutableStateFlow<List<com.optionslab.app.data.Broker.Position>>(emptyList())
    val pnlSeries = MutableStateFlow<List<com.optionslab.app.data.PnlTracker.Point>>(emptyList())
    val ledger = MutableStateFlow<List<Ledger.Entry>>(emptyList())
    val alarms = MutableStateFlow<List<PriceAlarm>>(emptyList())
    val draft = MutableStateFlow<Load<Market.TicketDraft>>(Load.Idle)
    val openMark = MutableStateFlow<Double?>(null)
    val ic = MutableStateFlow<Load<Ic.IcResult>>(Load.Idle)
    val signal = MutableStateFlow<Load<SignalResult>>(Load.Idle)
    val preset = MutableStateFlow<Load<com.optionslab.engine.strategy.Presets.Result>>(Load.Idle)
    val armsBacktest = MutableStateFlow<Load<com.optionslab.engine.orb.ArmsBacktest.Result>>(Load.Idle)
    val replay = MutableStateFlow<Load<com.optionslab.engine.Session>>(Load.Idle)
    val integrity = MutableStateFlow<List<Integrity.Finding>>(emptyList())
    val provenance = MutableStateFlow<Load<List<Provenance.Drift>>>(Load.Idle)
    val message = MutableStateFlow<String?>(null)
    val jobState: StateFlow<Tasks.LiveState> = Tasks.state

    init {
        refreshLedger()
        refreshAlarms()
        viewModelScope.launch(Dispatchers.IO) { integrity.value = Integrity.report(ctx) }
        viewModelScope.launch(Dispatchers.IO) { pnlSeries.value = com.optionslab.app.data.PnlTracker.today() }
        // The app started: the "Open" widget filled at once from what the phone holds (on its own thread; nothing when
        // none is placed or its switch is off), before any account is read.
        runCatching { com.optionslab.app.widget.OpenWidget.fillSoon(ctx) }
    }

    /** Every message the app gives shows as a banner at the top: green for success, red for an error. */
    fun say(text: String) { message.value = text; com.optionslab.app.work.Alerts.post(text) }

    // ---- NSE holidays ----------------------------------------------------------------------

    val holidays = MutableStateFlow(com.optionslab.app.data.Holidays.book())

    fun refreshHolidays() {
        viewModelScope.launch(Dispatchers.IO) {
            val h = com.optionslab.app.data.Holidays
            try { say("Holidays updated: ${h.refresh()} dates.") } catch (e: Exception) { say(e.message ?: "could not update the holidays") }
            holidays.value = h.book(); Jobs.scheduleAll(ctx)
        }
    }

    // Off the screen's thread (12 Oct): the holiday file and the alarms' re-arming (AlarmManager binder calls) never block it.
    fun addHoliday(d: LocalDate) { viewModelScope.launch(Dispatchers.IO) { com.optionslab.app.data.Holidays.add(d); holidays.value = com.optionslab.app.data.Holidays.book(); Jobs.scheduleAll(ctx) } }
    fun removeHoliday(d: LocalDate) { viewModelScope.launch(Dispatchers.IO) { com.optionslab.app.data.Holidays.remove(d); holidays.value = com.optionslab.app.data.Holidays.book(); Jobs.scheduleAll(ctx) } }

    /** One settings write at a time, so an older snapshot can never land on disk after a newer one. */
    private val settingsWriter = kotlinx.coroutines.sync.Mutex()
    /** Screen changes asked for and not yet in the vault (18 Oct, review): while any is queued, a reload never undoes it on screen. */
    private val settingsQueued = java.util.concurrent.atomic.AtomicInteger()

    /**
     * A settings change. 18 Oct, review: the change is applied to what the vault holds when it is written, never to the
     * screen's copy and saved whole. The guard turns the kill switch on by itself (a live drawdown, [com.optionslab.app.data.Guard.onRefusal]),
     * and so can Jarvis with no screen open; the screen's copy did not know, and the next theme or alert change wrote the
     * kill switch back off. [transform] runs twice: on the screen's copy at once (what is shown), then on the stored settings.
     */
    fun update(transform: (AppSettings) -> AppSettings) {
        val prev = _settings.value
        val next = transform(prev)
        settingsQueued.incrementAndGet()
        _settings.value = next
        // Switching Live <-> Paper: each side keeps its own books (nothing is cleared); the side switched to is read
        // again at once, so its P&L, positions, orders and funds show as they are now, with the last figures in view meanwhile.
        if (prev.live != next.live) {
            if (next.live) { if (com.optionslab.app.data.Broker.loggedIn) loadAccount(quiet = true) } else loadPaper(quiet = true)
        }
        // UNDISPATCHED: the (fair) lock is asked for here, so the changes reach the vault in the order they were made;
        // the vault's read and write are on the IO threads, never this one.
        viewModelScope.launch(start = kotlinx.coroutines.CoroutineStart.UNDISPATCHED) {
            settingsWriter.lock()
            // Released on the IO thread that wrote (a Mutex has no owning thread): the next change never waits for the screen's
            // thread. NonCancellable: once the lock is held the write and the release always run (a closing screen included).
            withContext(Dispatchers.IO + kotlinx.coroutines.NonCancellable) {
                try {
                    try {
                        val stored = AppSettings.load()
                        val saved = transform(stored)
                        val d = com.optionslab.app.data.Diag
                        // Which mode orders go to is the first thing to check when an order is "missing" at Zerodha.
                        if (stored.live != saved.live || stored.allowRealOrders != saved.allowRealOrders)
                            d.record("mode", "${if (saved.live) "LIVE (Zerodha)" else "Paper"} · real orders allowed: ${saved.allowRealOrders}")
                        if (stored.oneTapOrders != saved.oneTapOrders) d.record("mode", "live orders without PIN ${if (saved.oneTapOrders) "ON" else "off"}")
                        if (stored.guardKill != saved.guardKill) d.record("mode", "kill switch ${if (saved.guardKill) "ON" else "off"}")
                        // Only what this change changed: a value the guard wrote since the read above is kept.
                        AppSettings.saveChanged(stored, saved)
                    } catch (e: Exception) {
                        // Said, never a crash on this thread; the screen goes back to what the vault holds (below).
                        if (e is kotlinx.coroutines.CancellationException) throw e
                        runCatching { com.optionslab.app.data.Diag.record("settings", "not saved: ${e.message}") }
                        say("The setting was not saved: ${e.message ?: e.javaClass.simpleName}")
                    } finally {
                        // The last queued change written (or failed): the screen shows what the vault holds, guard writes included.
                        if (settingsQueued.decrementAndGet() == 0) showStoredSettings()
                    }
                    Jobs.scheduleAll(ctx)
                    // Live mode streams Zerodha's prices; Paper does not.
                    com.optionslab.app.data.KiteStream.ensure()
                } finally { settingsWriter.unlock() }
            }
        }
    }

    /**
     * 18 Oct, review: the screen's settings follow every save made outside [update] (the guard's kill switch, Jarvis with no
     * model). Read on the IO threads; skipped while a screen change is queued (that change's own write shows the result).
     */
    private fun followSavedSettings() {
        viewModelScope.launch(Dispatchers.IO) {
            AppSettings.saves.collect { showStoredSettings() }
        }
    }

    // After the fields above are set (an init block runs where it stands): the collector reads them at once.
    init { followSavedSettings() }

    /** The screen's settings set to the vault's (off the screen's thread), unless a screen change is queued or made meanwhile. */
    private fun showStoredSettings() {
        if (settingsQueued.get() != 0) return
        val seen = _settings.value
        val fresh = runCatching { AppSettings.load() }.getOrNull() ?: return
        // compareAndSet: a screen change made during the read is never overwritten by this older copy.
        if (settingsQueued.get() == 0) _settings.compareAndSet(seen, fresh)
    }

    // ---- the backtest ---------------------------------------------------------

    fun runBacktest(force: Boolean = false) {
        if (!force && backtest.value is Load.Busy) return
        val s = _settings.value
        backtest.value = Load.Busy("Reading 170 expiry sessions", 0f)
        viewModelScope.launch(Dispatchers.Default) {
            backtest.value = try {
                if (force) Store.invalidate()
                Load.Done(Store.backtest(s) { done, total -> backtest.value = Load.Busy("Settling session $done of $total", done.toFloat() / total) })
            } catch (e: Exception) {
                Load.Failed(e.message ?: "the backtest failed")
            }
            val h = health.value
            if (h !is Load.Done || h.value.source == "backtest") runHealth("backtest")
        }
    }

    val defaultArms = listOf(
        Arm("Naked 0.75%", "the published headline: quoted spread, lot 65", ExpiryPut.Params()),
        Arm("Naked 1.00%", "the 100% cell: roll spread, never billed a loss", ExpiryPut.Params(otmPct = 0.01, regime = "roll")),
        Arm("Hedged 0.75% + wing", "put spread, wing 0.75% wider, dated lots", ExpiryPut.Params(wingPct = 0.0075, lot = ExpiryPut.LotChoice.Dated)),
        Arm("Naked, dated lots", "each session at its own NSE lot", ExpiryPut.Params(lot = ExpiryPut.LotChoice.Dated)),
        Arm("Naked, stress spread", "sizing beyond top-of-book depth", ExpiryPut.Params(regime = "stress")),
    )

    /** Every arm over one pass of the data - the chains are decoded once. */
    fun runArms(extra: Arm? = null) {
        if (arms.value is Load.Busy) return
        val list = defaultArms + listOfNotNull(extra)
        val s = _settings.value
        arms.value = Load.Busy("Running ${list.size} arms", 0f)
        viewModelScope.launch(Dispatchers.Default) {
            arms.value = try {
                val trades = list.map { ArrayList<ExpiryPut.Trade>() }
                val skips = IntArray(list.size)
                var n = 0
                for (session in Store.expirySessions(s.includeDeviceSessions)) {
                    list.forEachIndexed { i, arm ->
                        val (t, k) = ExpiryPut.runBacktest(listOf(session), arm.params)
                        trades[i] += t; skips[i] += k.size
                    }
                    n++
                    arms.value = Load.Busy("Session $n: ${session.day}", n / 170f)
                }
                Load.Done(list.mapIndexed { i, arm ->
                    val sorted = trades[i].sortedBy { it.session }
                    var acc = 0.0
                    ArmResult(arm, Summary.of(arm.name, sorted, skips[i]), skips[i], sorted.map { acc += it.netPnl; acc })
                })
            } catch (e: Exception) {
                Load.Failed(e.message ?: "the comparison failed")
            }
        }
    }

    // ---- health ---------------------------------------------------------------

    private var imported: List<Monitor.Row>? = null

    fun runHealth(source: String) {
        val s = _settings.value
        health.value = Load.Busy("Checking the kill conditions")
        viewModelScope.launch(Dispatchers.Default) {
            health.value = try {
                val rows = when (source) {
                    "paper" -> Ledger.settledRows()
                    "imported" -> imported ?: emptyList()
                    else -> Monitor.rows(Store.backtest(s).all)
                }
                if (rows.isEmpty()) Load.Failed(
                    if (source == "paper") "No settled paper trades yet. No trades is not the same as no problems."
                    else "empty trade ledger; no trades is not the same as no problems")
                else {
                    // Never hand the dated sentinel to the lot check: use the lot the window actually traded.
                    val pinned = if (s.datedLot || source != "backtest") null else s.pinnedLot
                    val (window, checks) = Monitor.healthOf(rows, s.healthLast, s.otmPct, pinned)
                    // The nightly check compares against the backtest's verdict; a paper or
                    // imported ledger must not overwrite it (that raised false "health changed" alerts).
                    if (source == "backtest") SecurePrefs.put("health.verdict", Monitor.verdict(checks).name)
                    Load.Done(HealthResult(source, window, rows.size, checks))
                }
            } catch (e: Exception) {
                Load.Failed(e.message ?: "the health check failed")
            }
        }
    }

    /** `regime --ledger`: a trade CSV written by the PC's `expiry-put --out`. */
    fun importLedger(uri: Uri) {
        viewModelScope.launch(Dispatchers.IO) {
            try {
                val text = ctx.contentResolver.openInputStream(uri)?.use { it.readBytes().toString(Charsets.UTF_8) } ?: error("could not read the file")
                val lines = text.trim().lines()
                val head = lines.first().split(",").map { it.trim() }
                fun col(name: String) = head.indexOf(name).also { require(it >= 0) { "the CSV has no '$name' column" } }
                val iS = col("session"); val iK = col("strike"); val iC = col("credit"); val iT = col("settlement")
                val iF = col("forward"); val iL = col("lot_size")
                val iI = head.indexOf("intrinsic"); val iO = head.indexOf("otm_realised")
                imported = lines.drop(1).filter { it.isNotBlank() }.map { l ->
                    val c = l.split(",")
                    Monitor.Row(LocalDate.parse(c[iS].take(10)), c[iK].toDouble(), c[iC].toDouble(), c[iT].toDouble(), c[iF].toDouble(),
                        c[iL].toDouble().toInt(), c.getOrNull(iI)?.toDoubleOrNull(), c.getOrNull(iO)?.toDoubleOrNull())
                }
                runHealth("imported")
            } catch (e: Exception) {
                health.value = Load.Failed("That file is not a trade ledger: ${e.message}")
            }
        }
    }

    // ---- live -----------------------------------------------------------------

    private var quoteLoop: Job? = null

    /** Poll while the Almanac is on screen; every 30 s in market hours. */
    fun startQuotes() {
        if (quoteLoop?.isActive == true) return
        quoteLoop = viewModelScope.launch(Dispatchers.IO) {
            while (isActive) {
                try {
                    val live = _settings.value.live
                    if (live && !com.optionslab.app.data.Broker.loggedIn) {
                        // Live means Zerodha. With no session there is nothing live to show,
                        // and another feed's numbers would be a different thing wearing the label.
                        quotes.value = emptyMap(); livePositions.value = emptyList()
                        quoteNote.value = "LIVE mode: log in to Zerodha (More → Zerodha) to see live prices."
                        delay(15_000)
                        continue
                    }
                    var err: String? = null
                    val q = listOf("NIFTY", "BANKNIFTY", "INDIAVIX").mapNotNull { sym ->
                        try { Market.quote(sym) } catch (e: Exception) { err = e.message; null }
                    }
                    quotes.value = q.associateBy { it.symbol }
                    runCatching {
                        com.optionslab.app.widget.IraWidget.publish(ctx, quotes.value["NIFTY"]?.let { it.last to it.changePct },
                            quotes.value["BANKNIFTY"]?.let { it.last to it.changePct },
                            if (live) livePositions.value.takeIf { it.isNotEmpty() }?.sumOf { it.pnl } else null)
                    }
                    quoteNote.value = when {
                        q.isNotEmpty() -> if (live) null else "SANDBOX: public Upstox candles, not your broker."
                        err != null -> err
                        Market.isOpen() -> "No prints yet - the feed may be slow."
                        else -> "Market closed. Showing nothing rather than a stale print."
                    }
                    if (live) {
                        com.optionslab.app.data.KiteStream.ensure()
                        if (System.currentTimeMillis() - lastBookAt > 20_000) runCatching { com.optionslab.app.data.Broker.positionBook() }.onSuccess { book ->
                            lastBookAt = System.currentTimeMillis()
                            livePositions.value = book.net
                            com.optionslab.app.data.KiteStream.want("positions", book.net.filter { it.qty != 0 }.map { it.token })
                            trackPnl(book)
                        }
                    }
                    Ledger.openTicket()?.let { openMark.value = runCatching { Market.markOpenTicket(it) }.getOrNull() }
                    Tasks.checkAlarms(ctx, quotes.value.mapValues { it.value.last }, HashSet())
                } catch (e: Exception) {
                    quoteNote.value = e.message
                }
                val streaming = _settings.value.live && com.optionslab.app.data.KiteStream.status.value == com.optionslab.app.data.KiteStream.Status.LIVE
                delay(when { streaming -> 2_000; Market.isOpen() -> 30_000; else -> 300_000 })
            }
        }
    }

    @Volatile private var lastBookAt = 0L

    fun stopQuotes() { quoteLoop?.cancel(); quoteLoop = null }

    fun draftTicket() {
        draft.value = Load.Busy("Pricing the live chain")
        viewModelScope.launch(Dispatchers.IO) {
            draft.value = try { Load.Done(Market.draftTicket(_settings.value)) } catch (e: Exception) { Load.Failed(e.message ?: "could not price the chain") }
        }
    }

    fun recordDraft() {
        val d = (draft.value as? Load.Done<Market.TicketDraft>)?.value ?: return
        viewModelScope.launch(Dispatchers.IO) {
            try {
                Ledger.record(d.ticket, d.shortKey, d.wingKey)
                refreshLedger()
                say("Ticket recorded as PAPER. Nothing was sent - place it yourself if you want it.")
            } catch (e: Exception) { say("Not recorded: ${e.message}") }
        }
    }

    fun settle(session: LocalDate, manualSettlement: Double?) {
        viewModelScope.launch(Dispatchers.IO) {
            try {
                val e = Ledger.all().first { it.row.ticket.session == session }
                val price = manualSettlement ?: Market.settlement(e.row.ticket.underlying, session)
                val r = Ledger.settle(session, price, _settings.value.regime)
                refreshLedger()
                val tr = r.row.trade!!
                say("$session settled at %,.1f - net Rs %+,.0f (%s)".format(price, tr.netPnl, if (tr.won) "WIN" else "LOSS"))
            } catch (e: Exception) { say("Cannot settle: ${e.message}") }
        }
    }

    fun deleteTicket(session: LocalDate) {
        viewModelScope.launch(Dispatchers.IO) { Ledger.delete(session); refreshLedger() }
    }

    fun refreshLedger() { viewModelScope.launch(Dispatchers.IO) { ledger.value = Ledger.all() } }

    fun exportLedger(uri: Uri) {
        viewModelScope.launch(Dispatchers.IO) {
            try {
                ctx.contentResolver.openOutputStream(uri)?.use { it.write(Ledger.csv().toByteArray()) }
                say("Ledger exported. That file is NOT encrypted - keep it somewhere private.")
            } catch (e: Exception) { say("Export failed: ${e.message}") }
        }
    }

    fun exportBacktest(uri: Uri) {
        val r = (backtest.value as? Load.Done<BacktestReport>)?.value ?: return
        viewModelScope.launch(Dispatchers.IO) {
            try {
                val text = buildString {
                    append("session,strike,credit,settlement,intrinsic,lot_size,lots,qty,wing_strike,wing_debit,gross_pnl,cost,net_pnl,won,forward,otm_realised\n")
                    for (t in r.all) append(listOf(t.session, t.strike, t.credit, t.settlement, t.intrinsic, t.lotSize, t.lots, t.qty,
                        t.wingStrike ?: "", t.wingDebit, t.grossPnl, t.cost, t.netPnl, if (t.won) "True" else "False", t.forward, t.otmRealised).joinToString(",")).append('\n')
                }
                ctx.contentResolver.openOutputStream(uri)?.use { it.write(text.toByteArray()) }
                say("Backtest ledger exported (${r.all.size} trades).")
            } catch (e: Exception) { say("Export failed: ${e.message}") }
        }
    }

    // ---- alarms ---------------------------------------------------------------

    fun refreshAlarms() { viewModelScope.launch(Dispatchers.IO) { alarms.value = Alarms.all().sortedBy { it.id } } }
    fun saveAlarm(a: PriceAlarm) { viewModelScope.launch(Dispatchers.IO) { Alarms.upsert(a); refreshAlarms() } }
    fun removeAlarm(id: Long) { viewModelScope.launch(Dispatchers.IO) { Alarms.remove(id); refreshAlarms() } }

    // ---- research ---------------------------------------------------------------

    fun runIc(underlying: String, regime: String, completeOnly: Boolean) {
        ic.value = Load.Busy("Measuring signed flow against the cost bar")
        viewModelScope.launch(Dispatchers.Default) {
            ic.value = try {
                val allowed = if (completeOnly) Store.manifest(underlying).filter { it.scope == Manifest.SAME_DAY }.map { it.session }.toSet() else null
                var days = Store.barSessions(underlying)
                if (allowed != null) days = days.filter { it.day in allowed }
                val total = Store.barDays(underlying).size.coerceAtLeast(1)
                Load.Done(Ic.measure(underlying, days, regime) { n -> ic.value = Load.Busy("Session $n", n.toFloat() / total) })
            } catch (e: Exception) {
                Load.Failed(e.message ?: "nothing to measure")
            }
        }
    }

    /** Replay every ORB arm over the bundled month plus every BANKNIFTY day the phone has harvested, on the real option bars. */
    fun runArmsBacktest() {
        armsBacktest.value = Load.Busy("Replaying the arms")
        viewModelScope.launch(Dispatchers.Default) {
            armsBacktest.value = try {
                val r = com.optionslab.engine.orb.ArmsBacktest.run(Store.barSessions("BANKNIFTY"))
                if (r.days == 0) Load.Failed("No BANKNIFTY day with index and option bars yet.") else Load.Done(r)
            } catch (e: Exception) {
                Load.Failed(e.message ?: "The replay failed")
            }
        }
    }

    /** Replay a preset over every harvested session of [underlying]. */
    fun runPreset(id: String, underlying: String, lots: Int, entry: java.time.LocalTime, exit: java.time.LocalTime, stop: Double?, target: Double?) {
        val p = com.optionslab.engine.strategy.Presets.byId(id) ?: return
        preset.value = Load.Busy("Replaying ${p.name}")
        viewModelScope.launch(Dispatchers.Default) {
            preset.value = try {
                val total = Store.barDays(underlying).size.coerceAtLeast(1)
                val r = com.optionslab.engine.strategy.Presets.backtest(p, Store.barSessions(underlying),
                    { s -> s.lotHint ?: runCatching { com.optionslab.engine.Lots.lotSizeOn(underlying, s.day) }.getOrNull() },
                    lots, entry.hour * 60 + entry.minute, exit.hour * 60 + exit.minute, stop, target,
                ) { n -> preset.value = Load.Busy("Session $n of $total", n.toFloat() / total) }
                if (r.days.isEmpty()) Load.Failed("No harvested $underlying session could be priced at ${entry}.") else Load.Done(r)
            } catch (e: Exception) {
                Load.Failed(e.message ?: "The replay failed")
            }
        }
    }

    /** Save a preset as a strategy (sandbox, not armed). */
    fun addPreset(id: String, underlying: String, lots: Int, entry: java.time.LocalTime, exit: java.time.LocalTime, stop: Double?, target: Double?) {
        val p = com.optionslab.engine.strategy.Presets.byId(id) ?: return
        saveStrategy(com.optionslab.engine.strategy.Presets.def(p, underlying, lots, entry, exit, stop, target)) { err ->
            if (err != null) com.optionslab.app.work.Alerts.error(err) else com.optionslab.app.work.Alerts.success("${p.name} added to Strategies (paper, not armed)")
        }
    }

    /** Load one harvested day for the replay page. */
    fun loadReplay(underlying: String, day: LocalDate) {
        replay.value = Load.Busy("Loading $underlying $day")
        viewModelScope.launch(Dispatchers.IO) {
            replay.value = try {
                val s = Store.barSession(underlying, day) ?: error("No harvested bars for $underlying on $day")
                if (s.index == null) error("$day has no index bars")
                Load.Done(s)
            } catch (e: Exception) {
                Load.Failed(e.message ?: "Could not load $day")
            }
        }
    }

    fun replayDays(underlying: String): List<LocalDate> = runCatching { Store.barDays(underlying) }.getOrDefault(emptyList())

    fun runSignal(underlying: String, day: LocalDate, indicator: String, keyValue: Double, atrPeriod: Int, length: Int, lot: Int) {
        signal.value = Load.Busy("Replaying $day")
        viewModelScope.launch(Dispatchers.Default) {
            signal.value = try {
                val sess = Store.barSession(underlying, day) ?: error("no partition for $day")
                val ix = sess.index ?: error("$day has no index bars")
                val bars = SignalBacktest.Bars(ix.minutes, ix.open ?: ix.close, ix.high ?: ix.close, ix.low ?: ix.close, ix.close)
                val (b, s) = when (indicator) {
                    "linreg" -> LinReg.flipSignals(LinReg.rollingTrend(bars.close, length))
                    else -> UtBot.signals(bars.high, bars.low, bars.close, keyValue, atrPeriod)
                }
                val nearest = sess.options.mapNotNull { it.expiry }.filter { !it.isBefore(day) }.minOrNull()
                val chain = sess.options.filter { it.expiry == nearest }
                val trades = SignalBacktest.run(bars, chain, b, s, lot, 1, _settings.value.regime, underlying = underlying)
                Load.Done(SignalResult(underlying, day, indicator, bars, b, s, trades, nearest))
            } catch (e: Exception) {
                Load.Failed(e.message ?: "replay failed")
            }
        }
    }

    fun verifyProvenance() {
        provenance.value = Load.Busy("Re-reading all 170 chains")
        viewModelScope.launch(Dispatchers.Default) {
            provenance.value = try {
                val recorded = Provenance.parseCsv(Store.provenanceCsv())
                val drift = ArrayList<Provenance.Drift>()
                // Fingerprint each session as it streams; nothing is held.
                val have = HashMap<LocalDate, Provenance.Fingerprint>()
                var n = 0
                for (sess in Store.expirySessions(false)) {
                    have[sess.day] = Provenance.fingerprint(sess)
                    n++
                    provenance.value = Load.Busy("Session $n of ${recorded.size}", n.toFloat() / recorded.size)
                }
                val rec = recorded.associateBy { it.session }
                for ((day, r) in rec) {
                    val fp = have[day]
                    if (fp == null) drift += Provenance.Drift("missing", day, "$day is recorded but absent")
                    else if (fp.nRows != r.nRows || fp.nStrikes != r.nStrikes || fp.nSettlementBars != r.nSettlementBars)
                        drift += Provenance.Drift("changed", day, "$day no longer matches its recorded shape")
                }
                for (day in have.keys) if (day !in rec) drift += Provenance.Drift("unrecorded", day, "$day was never recorded")
                Load.Done(drift.sortedBy { it.session })
            } catch (e: Exception) {
                Load.Failed(e.message ?: "verification failed")
            }
        }
    }

    fun refreshIntegrity() { viewModelScope.launch(Dispatchers.IO) { integrity.value = Integrity.report(ctx) } }

    fun startJob(k: Jobs.Kind) = Jobs.start(ctx, k)
    fun stopLive() = Jobs.stopLive(ctx)
    fun ensureWatch() = Jobs.ensureWatch(ctx)

    fun costs(premium: Double, lot: Int, lots: Int, regime: String) = Triple(
        Costs.sellToSettle(premium, lot, lots, regime), Costs.buyToSettle(premium, lot, lots, regime), Costs.roundTrip(premium, lot, lots, regime),
    )
    // ---- Zerodha --------------------------------------------------------------------

    val broker = MutableStateFlow(brokerState())
    /** Everything erased: settings, the broker link and every loaded account view start again from the (empty) vault. */
    /** From a Zerodha position's notification: open that position's close popup (the square-off review and PIN follow). */
    fun openLiveClose(symbol: String) {
        viewModelScope.launch(Dispatchers.IO) {
            val b = com.optionslab.app.data.Broker
            if (!b.loggedIn) { say("Log in to Zerodha for today first, then close $symbol."); return@launch }
            val p = runCatching { b.positionBook() }.getOrNull()?.net?.firstOrNull { it.symbol == symbol && it.qty != 0 }
            if (p == null) { say("No open Zerodha position in $symbol."); return@launch }
            rowAction.value = com.optionslab.app.ui.screens.RowTarget.LivePosition(p)
        }
    }

    /**
     * From a paper position's notification card (the banner opened by tapping it): that position's own popup, where
     * closing is the usual slide to confirm - the same popup as tapping the position's row.
     */
    fun openPaperClose(symbol: String) {
        viewModelScope.launch(Dispatchers.IO) {
            val p = runCatching { com.optionslab.app.data.Paper.snapshot() }.getOrNull()?.positions?.positions
                ?.firstOrNull { it.symbol == symbol && it.quantity != 0 }
            if (p == null) { say("No open paper position in $symbol."); return@launch }
            rowAction.value = com.optionslab.app.ui.screens.RowTarget.PaperPosition(p)
        }
    }

    fun resetAfterWipe() {
        _settings.value = AppSettings.load()
        broker.value = brokerState()
        account.value = Load.Idle; plan.value = Load.Idle; sending.value = Load.Idle; gttPlan.value = Load.Idle
        paper.value = Load.Idle; stuck.value = null; orb.value = null; strategies.value = emptyList()
        orderOwners.value = emptyMap(); strategyPending.value = emptyMap(); botStopped.value = false; botStopWhy.value = null; botStopAt.value = null; mcxStop.value = McxStopState()
        dayLockLine.value = null; paperSinceLine.value = null
        // 26 Oct (the erase audit): every other screen copy of the account goes too - the positions, P&L, ledger, alarms, stops,
        // GTTs, the imported trades, the portfolio views, the open popup, the strategies' log and the login's secret.
        livePositions.value = emptyList(); pnlSeries.value = emptyList(); ledger.value = emptyList(); alarms.value = emptyList()
        protections.value = emptyList(); gtts.value = emptyList(); health.value = Load.Idle; imported = null
        draft.value = Load.Idle; openMark.value = null; rowAction.value = null; strategyAuto.value = emptyMap(); strategyLog.value = emptyList()
        portfolio.value = Load.Idle; sip.value = Load.Idle; analyzer.value = Load.Idle; message.value = null
        loginSecret = null; showKiteLogin.value = false; askLoginPin.value = false
    }

    // ---- protections: stops, trailing stops, targets ------------------------------------------

    val protections = MutableStateFlow<List<com.optionslab.app.data.Protections.Item>>(emptyList())

    fun refreshProtections() {
        viewModelScope.launch(Dispatchers.IO) {
            runCatching { com.optionslab.app.data.Protections.tick() }
            protections.value = runCatching { com.optionslab.app.data.Protections.active() }.getOrDefault(emptyList())
        }
    }

    /** Protect an open position. Zerodha: call only after the PIN or fingerprint (the screen asks first). */
    fun protect(live: Boolean, symbol: String, exchange: String, product: String, qty: Int, price: Double, spec: ProtectSpec) {
        viewModelScope.launch(Dispatchers.IO) {
            val d = com.optionslab.app.data.Protections
            // 20 Nov 2026 (audit): Boss's own Protect reads the position again before placing ([Protections.protectLive]'s recheck).
            say(if (live) { if (compromisedFresh()) "Refused: this device shows signs of compromise." else d.protectLive(symbol, exchange, product, qty, price, spec.stop, spec.trail, spec.target, recheck = true) }
                else d.protectPaper(symbol, product, qty, price, spec.stop, spec.trail, spec.target))
            protections.value = d.active()
            if (live) loadAccount(quiet = true) else loadPaper(quiet = true)
        }
    }

    fun removeProtection(id: Long) {
        viewModelScope.launch(Dispatchers.IO) {
            say(com.optionslab.app.data.Protections.remove(id))
            protections.value = com.optionslab.app.data.Protections.active()
        }
    }

    val account = MutableStateFlow<Load<Account>>(Load.Idle)

    // Declared after [account]: these start collecting at once and read it.
    init {
        // Zerodha's live price stream: the account's positions and P&L move with every tick,
        // and an order update from Zerodha refreshes the account straight away.
        viewModelScope.launch(Dispatchers.IO) { com.optionslab.app.data.KiteStream.ensure() }
        // Speed, round 3: re-marked off the screen's thread (every tick re-prices the whole book). The books are swapped in
        // atomically (MutableStateFlow.update), so an account read meanwhile on the IO lane is never written over by an older one.
        viewModelScope.launch(Dispatchers.Default) {
            com.optionslab.app.data.KiteStream.version.collect {
                val st = com.optionslab.app.data.KiteStream
                account.update { accountNow -> (accountNow as? Load.Done<Account>)?.value?.let { a -> Load.Done(a.copy(book = st.live(a.book))) } ?: accountNow }
                livePositions.update { positionsNow -> if (positionsNow.isNotEmpty()) positionsNow.map { st.live(it) } else positionsNow }
                com.optionslab.app.work.PositionCards.widgetFromStream(ctx, livePositions.value.takeIf { it.isNotEmpty() }?.sumOf { it.pnl })
            }
        }
        // A position closed from its notification: the paper books on screen follow at once.
        viewModelScope.launch {
            var first = true
            com.optionslab.app.work.PositionCards.closedFromShade.collect { if (first) first = false else loadPaper(quiet = true) }
        }
        viewModelScope.launch {
            var first = true
            com.optionslab.app.data.KiteStream.orderEvents.collect { if (first) first = false else if (_settings.value.live) loadAccount(quiet = true) }
        }
        viewModelScope.launch {
            var first = true
            com.optionslab.app.data.Broker.sessionEnded.collect { if (first) first = false else promptLoginIfExpired(force = true) }
        }
    }
    val plan = MutableStateFlow<Load<OrderPlan>>(Load.Idle)
    val sending = MutableStateFlow<Load<List<com.optionslab.app.data.Broker.Fill>>>(Load.Idle)
    val showKiteLogin = MutableStateFlow(false)

    private fun brokerState() = com.optionslab.app.data.Broker.let {
        BrokerState(it.configured, it.linked, it.loggedIn, it.userName, it.expiresAt(), it.maskedKey())
    }

    fun refreshBroker() { viewModelScope.launch(Dispatchers.IO) { broker.value = brokerState() } }

    /** Returns an error to show, or null when saved. */
    fun saveBrokerCredentials(key: String, secret: String, pin: String, bioSealed: String? = null): String? = try {
        // Sealed by the fingerprint alone: no PIN to check.
        if (pin.isBlank() && bioSealed != null) {
            com.optionslab.app.data.Broker.saveCredentials(key, secret, null, bioSealed)
            broker.value = brokerState()
            null
        } else when (val r = com.optionslab.app.security.PinLock.verify(pin.toCharArray(), _settings.value.wipeOnExhaustion)) {
            com.optionslab.app.security.PinLock.Result.Ok -> {
                com.optionslab.app.data.Broker.saveCredentials(key, secret, pin.toCharArray(), bioSealed)
                broker.value = brokerState()
                null
            }
            is com.optionslab.app.security.PinLock.Result.LockedOut -> "PIN locked for ${r.secondsLeft} s."
            com.optionslab.app.security.PinLock.Result.Wiped -> { eraseEverything(); "Too many wrong PINs: everything was erased." }
            else -> "That is not your app PIN."
        }
    } catch (e: IllegalArgumentException) { e.message }

    /** The PIN prompt shown before each Zerodha login: the API secret opens only with it. */
    val askLoginPin = MutableStateFlow(false)
    /** The unsealed secret, held in memory only while the login page is open. */
    @Volatile private var loginSecret: String? = null

    fun unlockForLogin(pin: String): String? {
        return when (val r = com.optionslab.app.security.PinLock.verify(pin.toCharArray(), _settings.value.wipeOnExhaustion)) {
            com.optionslab.app.security.PinLock.Result.Ok -> {
                val secret = com.optionslab.app.data.Broker.unsealSecret(pin.toCharArray()) ?: return if (!com.optionslab.app.data.Broker.pinSealed) "Your API secret was sealed with your fingerprint only: use the fingerprint, or set up the keys again." else "The API secret could not be opened; set up the keys again."
                loginSecret = secret
                askLoginPin.value = false
                showKiteLogin.value = true
                null
            }
            is com.optionslab.app.security.PinLock.Result.LockedOut -> "Locked for ${r.secondsLeft} s."
            com.optionslab.app.security.PinLock.Result.Wiped -> { askLoginPin.value = false; eraseEverything(); null }
            else -> "Not the right PIN."
        }
    }

    /** The fingerprint opened the API secret: straight to the Zerodha login page. */
    fun loginWithSecret(secret: String) {
        loginSecret = secret
        askLoginPin.value = false
        showKiteLogin.value = true
    }

    fun closeKiteLogin() { showKiteLogin.value = false; loginSecret = null }

    fun forgetBroker() {
        viewModelScope.launch(Dispatchers.IO) {
            runCatching { com.optionslab.app.data.Broker.logout() }
            com.optionslab.app.data.Broker.forget()
            broker.value = brokerState(); account.value = Load.Idle
            // Unlinked: nothing runs in the background any more.
            Jobs.stopLive(ctx); Jobs.scheduleAll(ctx)
            say("Zerodha credentials erased from this phone.")
        }
    }

    fun startKiteLogin() { if (com.optionslab.app.data.Broker.configured) askLoginPin.value = true else say("Add your Kite API key and secret first.") }

    @Volatile private var loginPromptedAt = 0L

    /**
     * Opening the app (or coming back to it) with a linked account whose Zerodha session has expired - every
     * morning, as Kite sessions end overnight - asks for the PIN / fingerprint and opens Zerodha's login page.
     * Cancelled, it stays quiet for 15 minutes; [force] (Zerodha just ended the session) asks again at once.
     */
    fun promptLoginIfExpired(force: Boolean = false) {
        if (!LoginPrompt.enabled) return
        viewModelScope.launch(Dispatchers.IO) {
            val b = com.optionslab.app.data.Broker
            val now = System.currentTimeMillis()
            if (!b.configured || !b.linked || b.loggedIn) return@launch
            broker.value = brokerState()
            if (askLoginPin.value || showKiteLogin.value) return@launch
            if (!force && now - loginPromptedAt < 15 * 60_000L) return@launch
            loginPromptedAt = now
            com.optionslab.app.data.Diag.record("info", "Zerodha session expired: asked to log in again")
            askLoginPin.value = true
        }
    }

    /** Called by the login page for every navigation; true means "stop, it was ours". */
    fun onKiteNavigation(url: String): Boolean {
        val registered = com.optionslab.app.data.Broker.redirect
        return when (val r = com.optionslab.engine.Kite.readRedirect(url, registered)) {
            com.optionslab.engine.Kite.Redirect.NotOurs -> false
            is com.optionslab.engine.Kite.Redirect.Refused -> { closeKiteLogin(); say("Zerodha login did not complete: ${r.why}"); true }
            is com.optionslab.engine.Kite.Redirect.Token -> {
                val secret = loginSecret
                closeKiteLogin()
                viewModelScope.launch(Dispatchers.IO) {
                    try {
                        val who = com.optionslab.app.data.Broker.completeLogin(r.requestToken, secret ?: error("the login was not unlocked with your PIN"))
                        broker.value = brokerState()
                        // Linked now: the background jobs may run, the market watch at once if the market is open.
                        Jobs.scheduleAll(ctx)
                        Jobs.ensureWatch(ctx)
                        // Warm the instrument list: the live expiry calendar reads it.
                        runCatching { com.optionslab.app.data.Broker.instruments() }
                        say("Logged in to Zerodha as $who until 06:00 tomorrow.")
                        loadAccount()
                    } catch (e: Exception) { say("Zerodha login failed: ${e.message}") }
                }
                true
            }
        }
    }

    fun brokerLogout() {
        viewModelScope.launch(Dispatchers.IO) {
            com.optionslab.app.data.Broker.logout()
            broker.value = brokerState(); account.value = Load.Idle
            say("Logged out of Zerodha.")
        }
    }

    /** Every refresh keeps the last figures on screen instead of a spinner; [quiet] is kept for the callers' intent. */
    @Suppress("UNUSED_PARAMETER")
    fun loadAccount(quiet: Boolean = false) {
        // A refresh keeps the books on screen while it reads (a spinner only while there is nothing to show yet).
        if (account.value !is Load.Done) account.value = Load.Busy("Reading your Zerodha account")
        viewModelScope.launch(Dispatchers.IO) {
            account.value = try {
                val b = com.optionslab.app.data.Broker
                // Every read at once: one round trip instead of six in a row (1-2 s on a phone network).
                val fundsQ = async { runCatching { b.funds() }.getOrNull() }
                val ordersQ = async { runCatching { b.orders() } }
                val tradesQ = async { runCatching { b.trades() }.getOrDefault(emptyList()) }
                val holdingsQ = async { runCatching { b.holdings() }.getOrDefault(emptyList()) }
                val gttsQ = async { runCatching { b.gtts() } }
                val book = try { b.positionBook() } catch (e: Exception) { listOf(fundsQ, ordersQ, tradesQ, holdingsQ, gttsQ).forEach { it.cancel() }; throw e }
                gttsQ.await().onSuccess { gtts.value = it }
                runCatching { orderOwners.value = com.optionslab.app.data.Strategies.owners() }
                trackPnl(book)
                livePositions.value = book.net
                com.optionslab.app.data.KiteStream.want("positions", book.net.filter { it.qty != 0 }.map { it.token })
                val trades = tradesQ.await()
                // Zerodha's P&L is before charges: the widgets show today's charges under it - Zerodha's exact figure when
                // already kept for exactly the day's orders (usefulness, round 35; no ask here), else the estimate from these trades.
                val liveCharges = com.optionslab.app.data.TradeBook.liveCharges(trades)
                val keptExact = ordersQ.await().getOrNull()?.let { com.optionslab.app.data.ZerodhaCharges.kept(it) }
                runCatching { com.optionslab.app.widget.OpenWidget.fromZerodha(ctx, book, liveCharges, keptExact) }
                runCatching { com.optionslab.app.widget.IraWidget.charges(ctx, keptExact ?: liveCharges, exact = keptExact != null) }
                runCatching { com.optionslab.app.data.TradeBook.recordLive(trades) }
                // Boss's hand exits waiting for their round trip get its net now (G6-4; memory only when none waits).
                runCatching { com.optionslab.app.ira.BossTradeLog.settleSoon() }
                // Today's Zerodha P&L for the calendar (Zerodha has no past days through its API).
                // Speed, round 5: the calendar reads again only when the day's figure changed (a refresh that changes
                // nothing no longer makes an open calendar re-read every book).
                if (book.net.isNotEmpty() || trades.isNotEmpty()) runCatching {
                    // The calendar's bump comes from DailyPnl.changes (see pnlDays).
                    com.optionslab.app.data.DailyPnl.record(true, book.m2m, trades.size, keptExact ?: liveCharges, exact = keptExact != null)
                }
                val dayOrders = ordersQ.await().getOrThrow()
                // Zerodha's exact charges when already kept for these orders (no ask here: the screen is not held for it).
                Load.Done(Account(fundsQ.await(), book, dayOrders, trades, holdingsQ.await(), exactCharges = keptExact))
            } catch (e: Exception) {
                broker.value = brokerState()
                Load.Failed(e.message ?: "could not read the account")
            }
            // Not kept yet (an order completed since, or none asked today): Zerodha's contract note is asked once the
            // account is on screen (at most once a minute, only when the day's complete orders changed), and its exact
            // figure replaces the estimate on the line if this read is still the one shown. Any failure: the estimate stays.
            val shown = (account.value as? Load.Done)?.value
            if (shown != null && shown.exactCharges == null) {
                val exact = com.optionslab.app.data.ZerodhaCharges.exact(shown.orders)
                if (exact != null) {
                    // Only over the very read it was asked for: a newer read that landed meanwhile is never replaced by it.
                    val current = account.value
                    if ((current as? Load.Done)?.value === shown && account.compareAndSet(current, Load.Done(shown.copy(exactCharges = exact)))) {
                        // Usefulness, round 35: the widgets' small line and the calendar's day say it too, in place of the
                        // estimate (for every order of the day; Zerodha's P&L itself stays as the widgets and calendar keep it).
                        runCatching { com.optionslab.app.widget.IraWidget.charges(ctx, exact, exact = true) }
                        runCatching { com.optionslab.app.widget.OpenWidget.exactCharges(ctx, exact) }
                        runCatching { com.optionslab.app.data.DailyPnl.recordCharges(true, exact, exact = true) }
                    }
                }
            }
        }
    }

    private fun gate(legs: List<com.optionslab.engine.Kite.Order>, hold: Boolean, exit: Boolean = false): List<List<String>> {
        val s = _settings.value
        val sent = com.optionslab.app.data.Broker.sentToday()
        // The account-wide guard judges each leg as if the legs before it had filled, so a basket's
        // wing counts as held when its short leg is checked.
        val g = com.optionslab.app.data.Guard
        var acct = (account.value as? Load.Done)?.value?.let { g.liveAccount(it.book, it.funds, it.orders.size) }
        if (acct == null && !exit) loadAccount(quiet = true)
        return legs.mapIndexed { i, o ->
            val order = g.liveOrder(o)
            val guard = g.check(order, acct, exit)
            acct = acct?.let { g.after(it, order) }
            com.optionslab.engine.Kite.refusals(o, s.limits(), sent + i, hold, exit) + guard +
                // 18 Oct: the paper-only period refuses every new live entry (memory only); exits never.
                listOfNotNull(if (exit) null else com.optionslab.app.data.PaperOnly.entryRefusal())
        }
    }

    /** The day's P&L curve: only sampled while you hold (or held today) something. */
    private fun trackPnl(book: com.optionslab.app.data.Broker.Positions) {
        if (book.net.isEmpty() && pnlSeries.value.isEmpty()) return
        pnlSeries.value = com.optionslab.app.data.PnlTracker.record(book.pnl)
    }

    // ---- closing what you hold ---------------------------------------------------------

    /**
     * Square off one open position: the opposite side, the whole open quantity. [direct] (18 Oct, Boss: "same as paper"): no
     * review card - the PIN is asked at once and the exit goes as soon as it is priced ([confirmDirect]); in Paper mode too,
     * for a real Zerodha position. Jarvis's own call (Live) passes false and sends it itself ([sendPlan]).
     */
    fun planSquareOff(pos: com.optionslab.app.data.Broker.Position, area: String = "Square off", direct: Boolean = false) {
        com.optionslab.app.data.Diag.record("tap", "Square off ${pos.symbol} qty ${pos.qty} ($area)")
        planExits("Square off ${pos.symbol}", listOf(pos), com.optionslab.app.data.Origins.manual(area), direct)
    }

    /** Square off [positions] together (shorts bought back first, as [planSquareOffAll]). */
    fun planSquareOffList(positions: List<com.optionslab.app.data.Broker.Position>, area: String, direct: Boolean = false) {
        val open = positions.filter { it.open }
        if (open.isEmpty()) { say("No open positions."); return }
        if (open.size == 1) { planSquareOff(open.single(), area, direct); return }
        com.optionslab.app.data.Diag.record("tap", "Square off ${open.size} ($area)")
        planExits("Square off all (${open.size})", open.sortedBy { if (it.qty < 0) 0 else 1 }, com.optionslab.app.data.Origins.manual(area), direct)
    }

    /**
     * Close every open position. Shorts are bought back FIRST: selling a
     * long hedge while its short is still open would leave a naked short.
     */
    fun planSquareOffAll(direct: Boolean = false) {
        com.optionslab.app.data.Diag.record("tap", "Square off all")
        val open = livePositions.value.filter { it.open }
        if (open.isEmpty()) { say("No open positions."); return }
        planExits("Square off all (${open.size})", open.sortedBy { if (it.qty < 0) 0 else 1 }, com.optionslab.app.data.Origins.manual("Square off all"), direct)
    }

    private fun planExits(title: String, positions: List<com.optionslab.app.data.Broker.Position>, source: String, direct: Boolean = false) {
        val g = startPlan(direct)
        plan.value = Load.Busy("Pricing the exit on Zerodha"); prewarm(entry = false)
        viewModelScope.launch(Dispatchers.IO) {
            publish(g, try {
                val b = com.optionslab.app.data.Broker
                val q = b.quotes(positions.map { "${it.exchange}:${it.symbol}" })
                // A position above the exchange freeze quantity goes out as several orders, each one it accepts.
                val legs = positions.flatMap { ps ->
                    val qt = q["${ps.exchange}:${ps.symbol}"]
                    com.optionslab.engine.Kite.squareOffSlices(b.spec(ps.exchange, ps.symbol), ps.product, ps.qty, qt?.bid, qt?.ask, qt?.last ?: ps.last)
                        .map { settleNow(it, qt?.bid, qt?.ask, qt?.last ?: ps.last) }
                }
                if (legs.isEmpty()) error("nothing is open")
                Load.Done(OrderPlan(title, null, legs, q, gate(legs, false, exit = true), false, exit = true, source = source))
            } catch (x: Exception) { Load.Failed(x.message ?: "could not prepare the exit") })
        }
    }

    /** Sell (part of) a delivery holding. */
    fun planSellHolding(h: com.optionslab.app.data.Broker.Holding, quantity: Int, direct: Boolean = false) {
        val g = startPlan(direct)
        plan.value = Load.Busy("Pricing the sale on Zerodha"); prewarm(entry = false)
        viewModelScope.launch(Dispatchers.IO) {
            publish(g, try {
                val b = com.optionslab.app.data.Broker
                val key = "${h.exchange}:${h.symbol}"
                val q = b.quotes(listOf(key))
                val qt = q[key]
                val legs = com.optionslab.engine.Kite.squareOffSlices(b.spec(h.exchange, h.symbol), "CNC", quantity.coerceIn(1, h.qty), qt?.bid, qt?.ask, qt?.last ?: h.last)
                    .ifEmpty { error("nothing to sell") }
                Load.Done(OrderPlan("Sell ${h.symbol} from holdings", null, legs, q, gate(legs, false, exit = true), false, exit = true,
                    source = com.optionslab.app.data.Origins.manual("Sell holding")))
            } catch (x: Exception) { Load.Failed(x.message ?: "could not prepare the sale") })
        }
    }

    /** What [takeOverLeg] did with the exits resting on a leg's contract. */
    private sealed interface Took {
        /** The one resting exit, modified into a LIMIT at [price]: it is the leg's exit. */
        data class Exit(val id: String, val price: Double) : Took
        /** They were cancelled (confirmed), or none rested: the leg goes as reviewed. */
        data object Cleared : Took
        /**
         * 23 Nov 2026 (B6 review, fourth round, M1): they are out, but [qty] of them filled as they came out (a stop that triggered): that much
         * is sold already - the leg is sized again on fresh reads before anything more goes ([bossExitRoom]). Fifth round, #11: [what] - whose
         * they were, from their tags ("your stop", "an arm's exit", "an order of yours").
         */
        data class Filled(val qty: Int, val what: String) : Took
    }

    /** 23 Nov 2026 (B6 review, fourth round): what [bossExitRoom] found for Boss's exit leg. */
    private sealed interface BossRoom {
        /** It goes as reviewed. */
        data object Go : BossRoom
        /**
         * Nothing goes now: [why] says why, for how long, and what he can do; [flat]: Zerodha shows it closed (nothing left to close); [short]:
         * Zerodha shows it short now (a long's sale refused because it turned round) - a hedge's sale must wait.
         */
        data class Refuse(val why: String, val flat: Boolean = false, val short: Boolean = false) : BossRoom
        /**
         * 23 Nov 2026 (B6 review, fifth round): only [safe] of this contract can go safely now - a part of what Boss confirmed, so it goes
         * under his confirmation (cut to whole lots and its freeze slices) and every later leg of the plan is held back; [other]: why the
         * rest does not go, in words after "the other N"; [open]: some of the rest may still be open at Zerodha (a sale not settled, exits
         * working) - not when it was sold or is no longer held.
         */
        data class Part(val safe: Int, val other: String, val open: Boolean) : BossRoom
    }

    /**
     * 2 Nov (Boss, live: "Square off, modify order not working; if I want to settle the order immediately, it should allow me"): an
     * exit Boss confirmed is not blocked by the exits resting on its contract (an arm's live stop, a protection's stop or GTT).
     * Done for each leg just before it goes (never for later legs ahead of time: a hedge's order and a failed leg leave the rest as
     * they were), and only while the position still holds what the leg closes (never into a short). The arms keep their hands off
     * the contract meanwhile ([com.optionslab.app.data.ArmLive.handsOff]).
     *  - One resting order covering the whole leg: MODIFIED into a LIMIT priced 5% through the fresh bid / offer ([marketableLimit]),
     *    so the stop itself is the exit and fills now; no second order, no gap for an arm to rest a new stop beside it.
     *  - Otherwise (several, a part, a sliced leg, no price, or the modify refused - e.g. Zerodha's limit on modifications): they
     *    are cancelled, the cancels confirmed, and the leg goes as reviewed.
     * A protection's day GTT on the contract is deleted first. null: nothing done (the check that follows says why).
     * 22 Nov 2026 (B6 review, second round, m-6: an app-watched target's sale, past its own hands-off check, could sell beside this exit): done
     * holding the position row's exit claim ([bossExitClaim]) - one seller at a time. (Third round: [sendFrom] takes it before this and holds
     * it until the leg is placed; taken here too - the same owner's, at once - so this is never done without it.)
     */
    private suspend fun takeOverLeg(legs: List<com.optionslab.engine.Kite.Order>, i: Int, taken: MutableList<String>? = null,
                                    owner: String = com.optionslab.app.data.SquareOffExit.BOSS_OWNER, notGoing: MutableSet<String> = HashSet(),
                                    /** 23 Nov 2026 (B6 review, eighth round, m2): the marks of deleted GTTs found fired, ended once the leg fills. */
                                    firedMarks: MutableList<String>? = null): Took? {
        val o = legs[i]
        if (o.product == "CNC") return null
        val claim = bossExitClaim(o, owner)
        try { return takeOverLegClaimed(legs, i, taken, notGoing, firedMarks) } finally { claim.release() }
    }

    /**
     * 22 Nov 2026 (B6 review, third round): the position row's exit claim for Boss's exit leg [o] ([com.optionslab.app.data.SquareOffExit.claimExit],
     * "boss": one seller at a time - a square-off, an arm's exit, a protection's target sale never sell beside his), waited for at most 3
     * seconds while another of the app's sales holds it, so his exit is never held up for long. Still held then: nothing is sent and he is
     * told who is selling it (thrown, said as "Not sent: ..."). The caller lets it go in a finally. [owner]: this send's own name ("boss#..."),
     * so two of his exits on one row at once (the screen and Jarvis, a second tap) never hold it together.
     */
    private suspend fun bossExitClaim(o: com.optionslab.engine.Kite.Order, owner: String): com.optionslab.app.data.SquareOffExit.ExitClaim {
        val sq = com.optionslab.app.data.SquareOffExit
        var claim = sq.claimExit(o.exchange, o.tradingSymbol, o.product, owner)
        val until = System.currentTimeMillis() + 3_000L
        while (claim == null && System.currentTimeMillis() < until) {
            kotlinx.coroutines.delay(200)
            claim = sq.claimExit(o.exchange, o.tradingSymbol, o.product, owner)
        }
        if (claim != null) return claim
        // (23 Nov 2026, B6 review, fourth round: a stop going back holds the row only a moment - said so; a sale is said as a sale.)
        val holder = sq.exitClaimedBy(o.exchange, o.tradingSymbol, o.product)
        throw java.io.IOException(if (sq.isStopOwner(holder))
            "${sq.claimWords(holder)} on ${o.tradingSymbol} - it holds the contract only a moment, so your exit was not sent beside it: plan the " +
                "exit again in a moment. If it must go now, close it in Kite."
        else "${sq.claimWords(holder)} is already selling ${o.tradingSymbol} at Zerodha, so your exit was not sent beside it - for a few seconds, " +
            "while that sale goes. Look at Kite's orders and positions: if that sale went, the position is closing; if not, plan the exit again. If it " +
            "must go now, close it in Kite.")
    }

    /**
     * 22 Nov 2026 (B6 review, third round: with nothing resting on the contract the leg went on the review's positions read alone - an
     * app-watched target's sale that filled just before Boss confirmed, which Zerodha's positions did not show yet, was sold again into a
     * short): just before exit leg [i] of [legs] goes, holding the row's claim ([bossExitClaim]), what is left to close is worked out from a
     * FRESH read of the orders and a positions read after it, through the lag guard ([com.optionslab.app.data.ExitCoordinator.held], forced
     * on: an exit fill the positions trail counts as sold), less every exit already working on that side (and a protection's GTT on it), and
     * less what the app's books may still be selling ([com.optionslab.app.data.SquareOffExit.pendingForBoss]: lost or on their way - never a
     * sale booked a moment ago, whose fill the lag guard counts already). Nothing goes while another exit sale on it, sent from the phone,
     * is not in the fresh read yet (its book read again for about 2 s first - this send's own earlier legs and Boss's own earlier send named
     * as his). [countWorking] false: the exits resting on it are about to be taken over for this leg ([takeOverLeg]) - not counted, so the
     * leg is sized BEFORE anything is taken out; after a takeover it is sized again with them ([filledOut]: a stop that filled as it came out).
     * [ownIds]: this send's own placed legs; [filledOut]: what of the exits taken over filled as they came out, and whose. 23 Nov 2026 (B6
     * review, fourth round): every refusal says why, for about how long, and "close it in Kite"; when only part can go safely - the size known - that part goes ([BossRoom.Part], fifth round: under his confirmation, the
     * rest of the plan held back); a size not known, or a read that failed, is refused. (Fifth round, #6: a protection's GTT that triggered is
     * a sale on its way - its order waited for in the fresh read like any other, never sold beside.)
     */
    private suspend fun bossExitRoom(legs: List<com.optionslab.engine.Kite.Order>, i: Int, countWorking: Boolean = true, ownIds: Set<String> = emptySet(),
                                     filledOut: Took.Filled? = null, notGoing: MutableSet<String> = HashSet()): BossRoom {
        val b = com.optionslab.app.data.Broker
        val ec = com.optionslab.app.data.ExitCoordinator
        val sq = com.optionslab.app.data.SquareOffExit
        val o = legs[i]
        val sym = o.tradingSymbol
        val kite = " If it must go now, close it in Kite."
        // (Fifth round, #11: who it was, from its tag.)
        val note = filledOut?.let { "${it.what} at Zerodha filled as it came out (${it.qty} sold)" }
        val pre = note?.let { "$it; " }.orEmpty()
        fun refuse(why: String, flat: Boolean = false, short: Boolean = false) = BossRoom.Refuse(pre + why, flat, short)
        fun same(l: com.optionslab.engine.Kite.Order) = l.tradingSymbol == o.tradingSymbol && l.exchange == o.exchange && l.product == o.product && l.side == o.side
        val total = legs.drop(i).filter { same(it) }.sumOf { it.quantity }
        val sale = o.side == com.optionslab.engine.Kite.Side.SELL
        // (23 Nov 2026, B6 review, seventh round: his own earlier exit on the row whose reply was lost may have gone - nothing beside it.)
        if (sq.bossExitLost(o.exchange, sym, o.product))
            return refuse("your earlier exit on $sym may have gone (Zerodha's reply to it was lost); the app checks for it for 2 minutes, so this one " +
                "was not sent beside it: plan the exit again then.$kite")
        val own = setOf("iraalgo", "yours")
        val exempt = if (sale) sq.lostPendingTags else emptySet()
        // (Review, m1/m4: what holds it back is read again for about 2 s first - a sale sent a moment ago, this send's own earlier leg among
        // them, usually shows in Zerodha's book by then.)
        fun blockers(rows: List<com.optionslab.app.data.Broker.OrderRow>) = ec.missingSends(o.exchange, sym, rows).filter { e ->
            e.state == com.optionslab.ira.ExitRegistry.State.ANSWERED ||
                (e.side.equals(o.side.name, ignoreCase = true) && (e.by !in exempt || e.type == "SL" || e.type == "SL-M"))
        }
        // (Fifth round, #6: a protection's GTT on it that triggered - its sale may not be in the book yet; read once, its orders waited for.)
        val key = "${o.exchange}:$sym"
        val protGtts = com.optionslab.app.data.Protections.dayGttHint[key].orEmpty().toSet()
        suspend fun readGtts() = if (protGtts.isEmpty()) emptyList() else b.gtts().filter { it.id in protGtts && it.symbol == sym && it.exchange == o.exchange }
        var gttRows = try { readGtts() } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) {
            return refuse("its protection's GTT on $sym could not be read just before your exit went, so it was not sent: plan the exit again.$kite")
        }
        // (Review: one that triggered with no order from Zerodha yet is a sale on its way too - read again in the wait.)
        // (Second review: one whose order Zerodha could not place is no sale at all.)
        fun idless() = gttRows.any { it.status.equals("triggered", ignoreCase = true) && it.orderIds.isEmpty() && !it.placeFailed }
        val until = System.currentTimeMillis() + 2_000L
        var orders: List<com.optionslab.app.data.Broker.OrderRow> = emptyList()
        var held: List<com.optionslab.ira.ExitRegistry.Sent> = emptyList()
        var unseenFired: Set<String> = emptySet()
        var asked = false
        // (Sixth round: one fired on an earlier day is no sale; one Zerodha does not know when first asked is asked again after the wait.)
        notGoing += gttRows.filter { firedBeforeToday(it) }.flatMap { it.orderIds }
        val unknownFired = HashSet<String>()
        while (true) {
            orders = runCatching { b.orders(fresh = true) }.getOrNull()
                ?: return refuse("Zerodha's orders could not be read just before your exit on $sym went, so it was not sent: plan the exit again.$kite")
            held = blockers(orders)
            // (Sixth round: a row with an order is a GTT that fired, whatever its status says - one deleted as it fired among them.)
            unseenFired = gttRows.flatMap { it.orderIds }.filter { id -> id !in notGoing && orders.none { it.id == id } }.toSet()
            // (Sixth round: asked once, before any wait - one Zerodha refused or cancelled is no sale, and is never waited for again in this
            // send; one it does not know yet is waited for once, below.)
            if (!asked && unseenFired.isNotEmpty()) {
                asked = true
                unseenFired.forEach { id -> when (firedSale(id)) { FiredSale.ENDED -> notGoing += id; FiredSale.UNKNOWN -> unknownFired += id; FiredSale.GOING -> Unit } }
                unseenFired = unseenFired - notGoing
            }
            if ((held.isEmpty() && unseenFired.isEmpty() && !idless()) || System.currentTimeMillis() >= until) break
            kotlinx.coroutines.delay(300)
            if (idless()) gttRows = runCatching { readGtts() }.getOrNull() ?: gttRows
        }
        if (idless())
            return refuse("its protection's GTT on $sym triggered and Zerodha has not given its sale's order yet, so your exit was not sent beside " +
                "it: plan the exit again in a few seconds.$kite")
        // (Sixth round: still not shown after the wait and still unknown to Zerodha - an earlier session's: no sale, never asked again in this send.)
        unseenFired.filter { it in unknownFired && firedSale(it) == FiredSale.UNKNOWN }.let { gone -> notGoing += gone; unseenFired = unseenFired - gone.toSet() }
        unseenFired.firstOrNull()?.let { id ->
            return refuse("its protection's GTT on $sym triggered and its sale (order $id) is not in Zerodha's order book yet, so your exit was " +
                "not sent beside it: plan the exit again in a few seconds.$kite")
        }
        if (held.isNotEmpty()) {
            // (Review, #11: the registry's own clock - the market's.)
            val now = com.optionslab.app.data.Market.now().toInstant().toEpochMilli()
            val secs = held.maxOf { (it.at + com.optionslab.ira.ExitDesk.KEEP_MS - now) / 1000 }.coerceIn(1L, 60L)
            val mine = held.filter { e -> e.id?.let { id -> id in ownIds } == true }
            val yours = held.filter { it !in mine && it.by in own }
            return when {
                mine.isNotEmpty() -> refuse("your previous leg on $sym (order ${mine.first().id}) is not in Zerodha's order book yet, so the rest was not " +
                    "sent beside it: plan the exit again for the rest in a few seconds.$kite")
                yours.isNotEmpty() -> yours.first().let { e -> refuse("your own earlier exit of ${e.qty} on $sym, sent ${((now - e.at) / 1000).coerceAtLeast(0L)} s ago" +
                    (if (e.state == com.optionslab.ira.ExitRegistry.State.LOST) " (Zerodha's answer to it was lost)" else "") + ", is not in Zerodha's order " +
                    "book yet and may still be selling, so this one was not sent beside it. The app waits up to $secs s more for it to show: send it " +
                    "again then.$kite") }
                else -> refuse("another exit sale on $sym (${held.joinToString { com.optionslab.app.data.Origins.fromTag(it.by) ?: it.by }}), sent a " +
                    "moment ago, is not in Zerodha's order book yet, so your exit was not sent beside it - for up to $secs s, until Zerodha's book " +
                    "shows it: plan the exit again then.$kite")
            }
        }
        // The books' own sales of it not settled yet (lost, or on their way): a size not known holds it back; a known one is taken off.
        val pend = if (sale) sq.pendingForBoss(sym, o.product) else emptyMap()
        pend.filterValues { it < 0 }.keys.takeIf { it.isNotEmpty() }?.let { who ->
            return refuse("${who.joinToString(" and ") { sq.claimWords(it) }} cannot tell yet whether a sale of its own on $sym is still going (up to 2 " +
                "minutes after the app starts, while its book is read, or until a lost sale is found - at most about 2 minutes), so your exit was " +
                "not sent beside it: plan the exit again then.$kite")
        }
        val lost = pend.values.filter { it > 0 }.sum()
        val lostWords = pend.filterValues { it > 0 }.keys.joinToString(" and ") { sq.claimWords(it) }
        val heldNow = runCatching { ec.held(o.exchange, sym, o.product, "your exit", orders, forceLag = true) }.getOrNull()
            ?: return refuse("Zerodha's positions could not be read just before your exit on $sym went, so it was not sent: plan the exit again.$kite")
        val closes = (sale && heldNow > 0) || (!sale && heldNow < 0)
        val gttBusy = if (!countWorking) 0 else gttRows.sumOf { it.covers(o.side.name, o.product) }
        val busy = if (!countWorking) 0 else orders.filter { it.working && it.symbol == sym && it.exchange == o.exchange && it.product == o.product &&
            it.side == o.side.name }.sumOf { com.optionslab.engine.risk.ExitQty.remaining(it.qty, it.filled, it.pending) } + gttBusy
        val heldAbs = kotlin.math.abs(heldNow)
        val left = if (closes) heldAbs - busy - lost else 0
        val lostSaid = "$lostWords on it ($lost) has not settled yet - its reply was lost or it is on its way, found or let go within about 2 minutes"
        if (left >= total) return BossRoom.Go
        val lot = o.lotSize.coerceAtLeast(1)
        val safe = left.coerceAtLeast(0) / lot * lot
        val busySaid = "exit orders already working at Zerodha cover $busy of the $heldAbs held"
        val why = when {
            heldNow == 0 -> "Zerodha shows $sym closed (an exit that filled a moment ago - a protection's target, an arm's exit - is counted even " +
                "before its positions show it)"
            !closes -> "Zerodha shows $sym the other way round now (net $heldNow)"
            lost > 0 && busy > 0 -> "$lostSaid, and $busySaid"
            lost > 0 -> lostSaid
            busy > 0 -> busySaid
            else -> "Zerodha holds only $heldAbs of $sym now (an exit that filled a moment ago is counted even before its positions show it)"
        }
        // (Sixth round: no Kite advice for a position Zerodha shows closed.)
        if (safe <= 0 && heldNow == 0) return refuse("$why, so nothing of it is left to sell and nothing was sent.", flat = true)
        if (safe <= 0 && !closes) return refuse("$why, so nothing of it is left to sell and nothing was sent: look at it in Kite.$kite", short = heldNow < 0)
        if (safe <= 0) return refuse(when {
            lost > 0 -> "$why, so nothing can go beside it now and nothing was sent: plan the exit again then.$kite"
            busy > 0 -> "$why, so nothing was sent - they may be filling now: cancel them in Kite first, or close it in Kite."
            else -> "$why - less than a lot ($lot), so nothing was sent.$kite"
        })
        // (Fifth round: the rest in words after "the other N" - each reason that holds it back.)
        val other = listOfNotNull(
            filledOut?.let { "were sold as ${it.what} at Zerodha filled as it came out" },
            if (lost > 0) "may still be selling by $lostWords ($lost not settled yet - found or let go within about 2 minutes)" else null,
            if (busy > 0) "are covered by exit orders already working at Zerodha ($busy)" else null,
            if (lost == 0 && busy == 0 && note == null) "are not held at Zerodha any more (Zerodha holds $heldAbs; an exit that filled a moment ago is " +
                "counted even before its positions show it)" else null,
            // (Sixth round: what is held but less than a lot stays open - said, and counted as open.)
            if (left > safe) "${left - safe} of them are less than a lot ($lot), so they cannot go as an order" else null,
        ).joinToString(" and ")
        return BossRoom.Part(safe, other, open = lost > 0 || busy > 0 || left > safe)
    }

    /** 23 Nov 2026 (B6 review, sixth round): what a fired GTT's order not in the order book is ([firedSale]). */
    private enum class FiredSale { GOING, ENDED, UNKNOWN }

    /**
     * 23 Nov 2026 (B6 review, fifth and sixth rounds): a protection's fired GTT's order [id], not in today's order book: [FiredSale.ENDED] when
     * Zerodha refused or cancelled it; [FiredSale.UNKNOWN] when Zerodha does not know it at all ([com.optionslab.app.data.Protections] reads
     * an earlier session's order so: its InputException) - but one placed a moment ago may not show yet either, so that is told apart only
     * after a wait; [FiredSale.GOING] otherwise (complete too - its fill is not in the book read to count it; a read that failed, an empty
     * history: not known, taken as going).
     */
    private suspend fun firedSale(id: String): FiredSale = try {
        if (com.optionslab.app.data.Broker.orderState(id)?.status?.uppercase() in setOf("REJECTED", "CANCELLED")) FiredSale.ENDED else FiredSale.GOING
    }
        catch (e: kotlinx.coroutines.CancellationException) { throw e }
        catch (e: com.optionslab.app.data.Broker.KiteError) { if (e.type == "InputException") FiredSale.UNKNOWN else FiredSale.GOING }
        catch (_: Exception) { FiredSale.GOING }

    /** 23 Nov 2026 (B6 review, sixth round): a GTT that fired on an earlier day ([com.optionslab.app.data.Broker.GttRow.firedAt]): its order is no sale today. */
    private fun firedBeforeToday(g: com.optionslab.app.data.Broker.GttRow): Boolean =
        runCatching { java.time.LocalDate.parse(g.firedAt.take(10)) < com.optionslab.app.data.Market.today() }.getOrDefault(false)

    /** 23 Nov 2026 (B6 review, fifth round, #11): whose a resting exit was, from its order's tag, in Boss's words. */
    private fun exitWords(tag: String, type: String): String = when (tag) {
        "iraprotect" -> if (type == "LIMIT") "your target" else "your stop"
        "iraarm" -> "an arm's exit"
        "iraorb" -> "an ORB or Liquidity exit"
        "irapine" -> "a Pine exit"
        "iraalgostrat" -> "a saved strategy's exit"
        "iraalgoexpiry" -> "the expiry square-off"
        "iraalgoflat" -> "the flat-by square-off"
        "", "iraalgo" -> "an order of yours"
        else -> "an order from Kite"
    }

    /** [takeOverLeg] with the position row's exit claim held. */
    private suspend fun takeOverLegClaimed(legs: List<com.optionslab.engine.Kite.Order>, i: Int, taken: MutableList<String>?,
                                           notGoing: MutableSet<String> = HashSet(), firedMarks: MutableList<String>? = null): Took? {
        val b = com.optionslab.app.data.Broker
        val o = legs[i]
        fun same(l: com.optionslab.engine.Kite.Order) = l.tradingSymbol == o.tradingSymbol && l.exchange == o.exchange && l.product == o.product && l.side == o.side
        if (legs.indexOfFirst { same(it) } != i) return Took.Cleared              // the contract's first leg took them over already
        val sym = o.tradingSymbol
        val kite = " If it must go now, close it in Kite."
        // 23 Nov 2026 (B6 review, fifth round, #5): a read that failed here is said - what, so nothing was sent, and the Kite advice - never
        // Zerodha's bare words.
        // (Review: what was taken out by then said as it is - a protection's GTT deleted for it is placed again by the protection.)
        var deleted = false
        fun takenOut() = if (deleted) " (a protection's GTT taken out for it is placed again by the protection)" else ""
        suspend fun <T> read(what: String, r: suspend () -> T): T = try { r() } catch (e: kotlinx.coroutines.CancellationException) { throw e }
            catch (e: Exception) { throw java.io.IOException("Zerodha's $what could not be read just before your exit on $sym went (${e.message?.take(120)}), so " +
                "it was not sent and " + (if (deleted) "its protection's GTT, taken out for it, is placed again by the protection" else
                    "nothing resting on it was taken out") + ": plan the exit again in a moment.$kite") }
        val row = read("positions") { b.positionBook() }.net.firstOrNull { it.symbol == o.tradingSymbol && it.exchange == o.exchange && it.product == o.product }
        val open = row?.qty ?: 0
        val closes = (o.side == com.optionslab.engine.Kite.Side.SELL && open > 0) || (o.side == com.optionslab.engine.Kite.Side.BUY && open < 0)
        val total = legs.drop(i).filter { same(it) }.sumOf { it.quantity }
        if (!closes || total > kotlin.math.abs(open)) return null
        // (23 Nov 2026, B6 review, fourth round: the lag-guarded check is [bossExitRoom]'s, made under the same claim just before this.)
        val key = "${o.exchange}:${o.tradingSymbol}"
        com.optionslab.app.data.ArmLive.handsOff(o.exchange, o.tradingSymbol)
        // 23 Nov 2026 (B6 review, fifth round, #6: a delete that failed was let pass, and a GTT that had triggered was deleted as if it were
        // still waiting - its sale could fill beside the full exit): the protection's GTTs are read first. One that triggered is not deleted -
        // its orders are sales on their way, waited for briefly in the book below and taken over there like any resting exit (never sold
        // beside); one whose delete failed is read again - still there, nothing goes.
        val gttIds = com.optionslab.app.data.Protections.dayGttHint[key].orEmpty()
        val gttNow = if (gttIds.isEmpty()) emptyList() else read("GTT list") { b.gtts() }.filter { it.id in gttIds }
        notGoing += gttNow.filter { firedBeforeToday(it) }.flatMap { it.orderIds }
        val fired = HashSet<String>()
        fun unmark(id: Long) {
            runCatching { com.optionslab.app.data.Protections.forgetTakenOver(listOf("gtt:$id")) }
            taken?.remove("gtt:$id")
        }
        // (Sixth round: one that fired - a row with an order, whatever its status, or triggered with none given yet - is never deleted.)
        fun firedRow(g: com.optionslab.app.data.Broker.GttRow) = g.orderIds.isNotEmpty() || g.status.equals("triggered", ignoreCase = true)
        fun idlessRow(g: com.optionslab.app.data.Broker.GttRow) = g.status.equals("triggered", ignoreCase = true) && g.orderIds.isEmpty() && !g.placeFailed
        val deletedIds = ArrayList<Long>()
        // (Seventh round, review: a deleted GTT found fired - its mark ends once its order may be a sale (going, filled, or not known yet); one
        // whose order Zerodha refused or cancelled keeps it, so the protection places that stop again. Eighth round, m2: it ends only once this
        // leg filled ([firedMarks], the send's settle) - until then the protection's put-back counts that order as cover and places the stop
        // again for what it leaves, never ending "NOT protected".)
        val firedGtts = HashMap<Long, List<String>>()
        gttIds.forEach { id ->
            val g = gttNow.firstOrNull { it.id == id }
            if (g != null && firedRow(g)) {
                // (Review: triggered with no order from Zerodha yet - its sale is on its way, unknown: nothing goes beside it.)
                if (idlessRow(g)) throw java.io.IOException("its protection's GTT on $sym triggered and Zerodha has not given its " +
                    "sale's order yet, so your exit was not sent beside it${takenOut()}: plan the exit again in a few seconds.$kite")
                fired += g.orderIds; return@forEach
            }
            // 15 Nov: told to the protections first, so a GTT deleted for an exit that then does not go is placed again ([Protections.noteTakenOver]).
            runCatching { com.optionslab.app.data.Protections.noteTakenOver(listOf("gtt:$id")) }
            taken?.add("gtt:$id")
            val del = try { b.deleteGtt(id); null } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) { e }
            if (del == null) {
                deleted = true; deletedIds += id
                runCatching { com.optionslab.app.data.Diag.record("orders", "square-off ${o.tradingSymbol}: its protection's GTT $id deleted first (you, the exit)") }
                return@forEach
            }
            val again = try { b.gtts().firstOrNull { it.id == id } } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) {
                unmark(id)
                throw java.io.IOException("its protection's GTT on $sym could not be deleted (${del.message?.take(120)}) nor read again, so your exit was " +
                    "not sent beside it${takenOut()} - it could still fire as your exit fills: plan the exit again in a moment, or delete the GTT in Kite first.$kite")
            }
            when {
                // (Sixth round: gone all the same - the delete may have taken; its mark stays, so the protection places it again - said so. Fired
                // before it went: its order is a sale.)
                again == null || again.status.lowercase() in setOf("deleted", "cancelled", "expired", "rejected", "disabled") -> {
                    deleted = true
                    // (Seventh round: fired before it went - its order is a sale: its mark ends below, so no stop is put back beside it.)
                    if (again != null && again.orderIds.isNotEmpty()) { firedGtts[id] = again.orderIds; fired += again.orderIds }
                }
                firedRow(again) -> {
                    unmark(id)
                    if (idlessRow(again)) throw java.io.IOException("its protection's GTT on $sym triggered and Zerodha has not " +
                        "given its sale's order yet, so your exit was not sent beside it${takenOut()}: plan the exit again in a few seconds.$kite")
                    fired += again.orderIds
                }
                else -> {
                    unmark(id)
                    throw java.io.IOException("its protection's GTT on $sym could not be deleted (${del.message?.take(120)}), so your exit was not sent " +
                        "beside it${takenOut()} - it could still fire as your exit fills: plan the exit again in a moment, or delete the GTT in Kite first.$kite")
                }
            }
        }
        // (Sixth round: one deleted as it fired - read again after the deletes: a row with an order is a sale on its way.)
        if (deletedIds.isNotEmpty()) read("GTT list") { b.gtts() }.filter { it.id in deletedIds }.forEach { g ->
            if (idlessRow(g)) { unmark(g.id); throw java.io.IOException("its protection's GTT on $sym triggered as it was deleted and Zerodha has not given its sale's " +
                "order yet, so your exit was not sent beside it${takenOut()}: plan the exit again in a few seconds.$kite") }
            // (Seventh round: its mark ends with it, below - the protection's put-back never places its stop again beside that sale.)
            if (g.orderIds.isNotEmpty()) { firedGtts[g.id] = g.orderIds; fired += g.orderIds }
        }
        fun resting(rows: List<com.optionslab.app.data.Broker.OrderRow>) = rows.filter { it.working && it.symbol == o.tradingSymbol && it.exchange == o.exchange &&
            it.product == o.product && it.side == o.side.name }
        // (Sixth round: a fresh read - a GTT's sale placed a moment ago is never missed for a book read before it.)
        var book = read("orders") { b.orders(fresh = true) }
        fired.removeAll(notGoing)
        // (Sixth round: an order of a fired GTT not in the book - asked once, before any wait: one Zerodha refused or cancelled is no sale and
        // is never waited for again in this send; one it does not know yet is asked again after the wait.)
        val unknownFired = HashSet<String>()
        fired.filter { id -> book.none { it.id == id } }.forEach { id ->
            when (firedSale(id)) { FiredSale.ENDED -> { notGoing += id; fired.remove(id) }; FiredSale.UNKNOWN -> unknownFired += id; FiredSale.GOING -> Unit }
        }
        // (A deleted GTT's mark ends - once the leg filled - unless every order it gave is a dead one, refused or cancelled, in the book or as asked;
        // its orders told to the protections meanwhile, so their put-back counts them even while Zerodha's book does not show them.)
        firedGtts.forEach { (gid, ids) ->
            val dead = ids.all { id -> id in notGoing || book.firstOrNull { it.id == id }?.let { it.status in setOf("REJECTED", "CANCELLED") && it.filled == 0 } == true }
            runCatching { com.optionslab.app.data.Protections.noteGttFired(gid, ids) }
            if (!dead) { if (firedMarks != null) firedMarks += "gtt:$gid" else unmark(gid) }
        }
        // (#6: a triggered GTT's sale not in the book yet - read again for about 2 s; still not there, nothing goes beside it.)
        if (fired.isNotEmpty()) {
            val until = System.currentTimeMillis() + 2_000L
            while (fired.any { id -> book.none { it.id == id } } && System.currentTimeMillis() < until) {
                kotlinx.coroutines.delay(300)
                book = read("orders") { b.orders(fresh = true) }
            }
            fired.filter { id -> book.none { it.id == id } && id in unknownFired && firedSale(id) == FiredSale.UNKNOWN }.forEach { id -> notGoing += id; fired.remove(id) }
            fired.firstOrNull { id -> book.none { it.id == id } }?.let { id ->
                throw java.io.IOException("its protection's GTT on $sym triggered and its sale (order $id) is not in Zerodha's order book yet, so your " +
                    "exit was not sent beside it${takenOut()}: plan the exit again in a few seconds.$kite")
            }
        }
        val rest = resting(book)
        if (rest.isEmpty()) return Took.Cleared
        val covered = rest.sumOf { com.optionslab.engine.risk.ExitQty.remaining(it.qty, it.filled, it.pending) }
        if (rest.size == 1 && covered == total && legs.count { same(it) } == 1) {
            val q = runCatching { b.quotes(listOf(key))[key] }.getOrNull()
            val ref = (if (o.side == com.optionslab.engine.Kite.Side.SELL) q?.bid else q?.ask)?.takeIf { it > 0 } ?: q?.last?.takeIf { it > 0 } ?: row?.last?.takeIf { it > 0 }
            val tick = runCatching { b.cachedInstruments().orEmpty().firstOrNull { it.tradingSymbol == o.tradingSymbol }?.tickSize }.getOrNull()?.takeIf { it > 0 }
                ?: if (o.exchange == "NFO" || o.exchange == "BFO") 0.05 else null
            if (ref != null && tick != null) {
                val r = rest.single()
                val px = marketableLimit(o.side, ref, tick)
                // (23 Nov 2026, B6 review, ninth round, with B6-H: the resting exit turned into his LIMIT is the app's own doing - marked first in
                // each book that may own it ([markOwnExits]), so that LIMIT ended cancelled while the marks hold (each book ends its own at its "a
                // cancel that never took" check once it is seen working on) puts the stop it was back; his cancel of it from the app later, stuck,
                // is marked afresh ([cancelStuckOrder]).)
                markOwnExits(listOf(r.id))
                val m = runCatching { b.modify(r, r.qty, "LIMIT", px, null) }
                runCatching { com.optionslab.app.data.Diag.record("orders", "square-off ${o.tradingSymbol}: its resting exit ${if (m.isSuccess) "turned into a LIMIT at $px" else
                    "could not be modified (${m.exceptionOrNull()?.message?.take(120)}); cancelled instead"} (you, the exit)") }
                if (m.isSuccess) return Took.Exit(r.id, px)
            }
        }
        // 15 Nov (Boss's diagnostics, 6 Nov: a protection's stop cancelled for his exit stayed gone when the sale did not go): the
        // protections are told these are the app's own cancels for this exit, so a stop of theirs found cancelled while the position
        // is still held (the exit refused, failed or part filled) is placed again once the exit is done ([Protections.noteTakenOver]),
        // never ended as his choice. The arms' own stops are rested again by their watch as before, once the contract is handed back.
        runCatching { com.optionslab.app.data.Protections.noteTakenOver(rest.map { it.id }) }
        // 19 Nov 2026 (audit batch 2, final review): and the arms' live book, so a restart after an exit that did not go never reads these
        // cancels as Boss's own in Kite (his 16 Nov rule) - an arm's stop is put back as before (memory at once; written off this path).
        // (Only the arms' own stops - every id while the arms' book is not read yet; taken back below for any still working.)
        val armIds = rest.map { it.id }.filter { id -> com.optionslab.app.data.ArmLive.view.value.let { v -> !v.loaded || v.open.any { it.stopOrderId == id } } }
        runCatching { com.optionslab.app.data.ArmLive.markOwnCancels(armIds) }
        // 20 Nov 2026 (integration review): and the ORB / Liquidity book's, so a stop of theirs found CANCELLED after a sale that did not go
        // is put back at Zerodha, never read as Boss's (memory at once; never a wait on that book's lock).
        val orbIds = rest.map { it.id }.filter { com.optionslab.app.data.OrbArms.mayOwnStop(it) }
        runCatching { com.optionslab.app.data.OrbArms.markOwnCancels(orbIds) }
        // (23 Nov 2026, B6 review, ninth round, with B6-H: and the saved strategies' book, so a leg's stop taken out here and found cancelled
        // while the leg is still held rests again - never read as Boss's own cancel in Kite, a restart included.)
        val stratIds = rest.map { it.id }
        runCatching { com.optionslab.app.data.Strategies.markOwnCancels(stratIds) }
        // (24 Nov 2026, B6-I round 7: and the Pine scripts' - only their holdings' stops - so a script's stop taken out here and found cancelled
        // while still held rests again, never read as gone from Zerodha.)
        val pineIds = rest.map { it.id }.filter { com.optionslab.app.data.PineAuto.mayOwnStop(it) }
        runCatching { com.optionslab.app.data.PineAuto.markOwnCancels(pineIds) }
        taken?.addAll(rest.map { it.id })
        for (r in rest) runCatching { b.cancel(r.id, r.variety) }
        // The cancels confirmed (or the check that follows sees what still works and says so).
        // 15 Nov (Boss's diagnostics, 6 Nov: a stop cancelled and about 11 minutes with none at Zerodha): a FAILED read of the order
        // book is not a confirmation - only a book that was read and no longer shows them is. Not confirmed after the tries: the check
        // that follows reads the book again and refuses the leg with what still works.
        // (Review: bounded - two failed reads in a row end the wait, so a dead connection never holds the exit for long.)
        var failed = 0
        for (k in 0 until 10) {
            val rows = runCatching { b.orders() }.getOrNull()
            if (rows != null && resting(rows).none { r -> rest.any { it.id == r.id } }) {
                // 23 Nov 2026 (B6 review, fourth round, M1: a stop that triggered as it came out was counted as gone, and the leg sold what it
                // had sold already): what of them filled since the read before the cancels is that much sold - said, and the leg sized again.
                fun soldOf(r: com.optionslab.app.data.Broker.OrderRow) = ((rows.firstOrNull { it.id == r.id }?.filled ?: r.filled) - r.filled).coerceAtLeast(0)
                val sold = rest.sumOf { soldOf(it) }
                // (Fifth round, #11: whose it was, from its tag - "your stop", "an arm's exit", "an order of yours".)
                return if (sold > 0) Took.Filled(sold, rest.filter { soldOf(it) > 0 }.map { if (it.id in fired) "your protection's GTT sale" else exitWords(it.tag, it.type) }.distinct().joinToString(" and ")) else Took.Cleared
            }
            failed = if (rows == null) failed + 1 else 0
            if (failed >= 2) break
            kotlinx.coroutines.delay(300)
        }
        // (19 Nov 2026, audit batch 2: a stop whose cancel did not take is still the arm's - its mark taken back, so Boss's own later cancel
        // of it in Kite is respected.)
        // (20 Nov 2026: one read of the book for both; the ORB / Liquidity marks the same way.)
        val working = runCatching { b.orders().filter { it.working }.map { it.id }.toSet() }.getOrNull()
        working?.filter { it in armIds }?.takeIf { it.isNotEmpty() }
            ?.let { still -> runCatching { com.optionslab.app.data.ArmLive.unmarkOwnCancels(still) } }
        working?.filter { it in orbIds }?.takeIf { it.isNotEmpty() }
            ?.let { still -> runCatching { com.optionslab.app.data.OrbArms.unmarkOwnCancels(still) } }
        working?.filter { it in stratIds }?.takeIf { it.isNotEmpty() }
            ?.let { still -> runCatching { com.optionslab.app.data.Strategies.unmarkOwnCancels(still) } }
        working?.filter { it in pineIds }?.takeIf { it.isNotEmpty() }
            ?.let { still -> runCatching { com.optionslab.app.data.PineAuto.unmarkOwnCancels(still) } }
        runCatching { com.optionslab.app.data.Diag.record("orders", "square-off ${o.tradingSymbol}: the cancel of its resting exits could not be confirmed (the order book did not answer); checked again before the leg goes") }
        return Took.Cleared
    }

    /**
     * Just before an exit is sent: is every leg still closing something you
     * hold, and no more than you hold less the exits already working on it
     * (a protection's stop or target, a bot's stop, an earlier limit of yours)?
     * A position closed elsewhere since the review, or an exit that is already
     * on its way, would otherwise turn the "exit" into a fresh position.
     */
    private suspend fun exitsStillValid(legs: List<com.optionslab.engine.Kite.Order>): String? {
        val b = com.optionslab.app.data.Broker
        // Read together (one round trip, not three); each is still read fresh, now.
        val (net, held, orders) = kotlinx.coroutines.coroutineScope {
            val net = async { b.positionBook().net }
            val held = async { if (legs.any { it.product == "CNC" }) b.holdings() else emptyList() }
            val orders = async { b.orders().filter { it.working } }
            Triple(net.await(), held.await(), orders.await())
        }
        // 21 Oct, enhancement round 4 (review): a protection's stop and target resting as one GTT (Bot settings) counts as an exit
        // already resting, as its two orders did: read only for a contract that has one.
        val protGtts = com.optionslab.app.data.Protections.dayGttHint.filterKeys { k -> legs.any { "${it.exchange}:${it.tradingSymbol}" == k } }.values.flatten().toSet()
        val gttRows = if (protGtts.isEmpty()) emptyList() else b.gtts().filter { it.id in protGtts }
        // Units already on their way out of this instrument and product on this side, whoever placed them.
        fun busy(o: com.optionslab.engine.Kite.Order): Int = orders.filter { it.symbol == o.tradingSymbol && it.exchange == o.exchange &&
            it.product == o.product && it.side == o.side.name }.sumOf { com.optionslab.engine.risk.ExitQty.remaining(it.qty, it.filled, it.pending) } +
            gttRows.filter { it.symbol == o.tradingSymbol && it.exchange == o.exchange }.sumOf { it.covers(o.side.name, o.product) }
        for (o in legs) {
            if (o.product == "CNC") {
                val h = held.firstOrNull { it.symbol == o.tradingSymbol && it.exchange == o.exchange }
                val sum = legs.filter { it.product == "CNC" && it.tradingSymbol == o.tradingSymbol && it.exchange == o.exchange }.sumOf { it.quantity }
                val w = busy(o)
                if (o.side != com.optionslab.engine.Kite.Side.SELL || h == null || sum + w > h.qty) return "${o.tradingSymbol}: you no longer hold ${o.quantity} to sell" +
                    (if (h != null && w > 0) " ($w already on sale in working orders; cancel or wait for them)" else "")
                continue
            }
            val ps = net.firstOrNull { it.symbol == o.tradingSymbol && it.exchange == o.exchange && it.product == o.product }
            val open = ps?.qty ?: 0
            val closes = (o.side == com.optionslab.engine.Kite.Side.BUY && open < 0) || (o.side == com.optionslab.engine.Kite.Side.SELL && open > 0)
            // Freeze-size slices of one position are checked together: their sum must not exceed what is open less what is working.
            val total = legs.filter { it.tradingSymbol == o.tradingSymbol && it.exchange == o.exchange && it.product == o.product && it.side == o.side }.sumOf { it.quantity }
            val w = busy(o)
            if (!closes || total + w > kotlin.math.abs(open)) return "${o.tradingSymbol} changed since the review (open now ${open}" +
                (if (w > 0) ", $w already in working exit orders such as a protection's stop: cancel them first or wait" else "") + "); review the exit again"
        }
        return null
    }

    /**
     * After an exit filled in full: an instrument now flat keeps no stop or target behind it. Its
     * protections here are cancelled and its GTTs at Zerodha deleted, so none of them can fire later
     * and open a position the other way round.
     */
    private suspend fun clearExitsOf(legs: List<com.optionslab.engine.Kite.Order>) {
        val b = com.optionslab.app.data.Broker
        val net = b.positionBook().net
        val held = if (legs.any { it.product == "CNC" }) (runCatching { b.holdings() }.getOrNull() ?: return) else emptyList()
        val flat = legs.map { it.exchange to it.tradingSymbol }.distinct().filter { (ex, sym) ->
            net.none { it.exchange == ex && it.symbol == sym && it.qty != 0 } && held.none { it.exchange == ex && it.symbol == sym && it.qty + it.t1 > 0 }
        }
        if (flat.isEmpty()) return
        val gone = ArrayList<String>()
        for ((ex, sym) in flat) {
            runCatching { com.optionslab.app.data.Protections.removeSymbol(true, ex, sym) }
            val ids = runCatching { b.gtts() }.getOrDefault(emptyList()).filter { it.exchange == ex && it.symbol == sym && it.status == "active" }
            for (g in ids) runCatching { b.deleteGtt(g.id) }.onSuccess { gone += "GTT #${g.id}" }
                .onFailure { say("$sym is closed but its GTT #${g.id} could not be deleted (${it.message}): delete it in Orders → GTT, or it may fire later.") }
        }
        if (gone.isNotEmpty()) say("Closed positions keep no GTT behind them: deleted ${gone.joinToString()}.")
        refreshProtections(); loadGtts()
    }

    // ---- GTT protection ------------------------------------------------------------------------

    val gtts = MutableStateFlow<List<com.optionslab.app.data.Broker.GttRow>>(emptyList())

    /** A GTT prepared for the owner's confirmation, or the reasons it cannot be placed. */
    data class GttPlan(val title: String, val gtt: com.optionslab.engine.Kite.Gtt?, val why: List<String>)
    val gttPlan = MutableStateFlow<Load<GttPlan>>(Load.Idle)

    fun loadGtts() { viewModelScope.launch(Dispatchers.IO) { runCatching { com.optionslab.app.data.Broker.gtts() }.onSuccess { gtts.value = it } } }

    fun planGtt(exchange: String, symbol: String, product: String, netQty: Int, stop: Double?, target: Double?) {
        gttPlan.value = Load.Busy("Pricing the protection")
        viewModelScope.launch(Dispatchers.IO) {
            gttPlan.value = try {
                val b = com.optionslab.app.data.Broker
                val spec = b.spec(exchange, symbol)
                val last = b.quotes(listOf("$exchange:$symbol"))["$exchange:$symbol"]?.last ?: error("no last price for $symbol")
                // 20 Nov 2026 (audit): the stop leg's limit 10% past its trigger, so a gap through the stop still fills.
                val (g, why) = com.optionslab.engine.Kite.protect(spec, product, netQty, last, stop, target,
                    stopSlippage = com.optionslab.engine.Kite.STOP_GTT_SLIPPAGE)
                Load.Done(GttPlan("Protect $symbol", g, why))
            } catch (e: Exception) { Load.Failed(e.message ?: "could not prepare the GTT") }
        }
    }

    fun dismissGtt() { gttPlan.value = Load.Idle }

    /** Called only after the owner's PIN or fingerprint. */
    fun placeGtt() {
        val g = (gttPlan.value as? Load.Done<GttPlan>)?.value?.gtt ?: return
        val s = _settings.value
        if (!s.live || !s.allowRealOrders) { say("A GTT is a real order: switch to Live with the badge at the top first."); return }
        viewModelScope.launch(Dispatchers.IO) {
            try {
                if (compromisedFresh()) error("this device shows signs of compromise")
                // 20 Nov 2026 (audit): the position read again just before placing (it may have been sold since the GTT was prepared).
                com.optionslab.app.data.Protections.gttStillFits(g)?.let { error(it) }
                val id = com.optionslab.app.data.Broker.placeGtt(g)
                say("GTT placed (#$id): Zerodha holds it even when the phone is off.")
                gttPlan.value = Load.Idle
            } catch (e: Exception) { say("GTT not placed: ${e.message}") }
            loadGtts()
        }
    }

    /** Called only after the owner's PIN or fingerprint: deleting a GTT removes protection. */
    fun deleteGtt(id: Long) {
        viewModelScope.launch(Dispatchers.IO) {
            try { com.optionslab.app.data.Broker.deleteGtt(id); say("GTT #$id deleted.") } catch (e: Exception) { say("Not deleted: ${e.message}") }
            loadGtts()
        }
    }

    // ---- changing a working order --------------------------------------------------------

    /** A modify's price against the order's own (the book says 0 for none). */
    private fun samePx(a: Double?, b: Double): Boolean = kotlin.math.abs((a ?: 0.0) - b) < 1e-6

    /** Modify a working order after the owner re-proved who they are. */
    fun modifyOrder(o: com.optionslab.app.data.Broker.OrderRow, quantity: Int, type: String, price: Double?, trigger: Double?) {
        com.optionslab.app.data.Diag.record("tap", "Modify order ${o.id}: qty $quantity $type price $price trigger $trigger")
        val s = _settings.value
        if (!s.live || !s.allowRealOrders) { say("Modifying is a real order change: switch to Live with the badge at the top first."); return }
        viewModelScope.launch(Dispatchers.IO) {
            try {
                if (compromisedFresh()) error("this device shows signs of compromise")
                val b = com.optionslab.app.data.Broker
                val now = b.orders().firstOrNull { it.id == o.id } ?: error("the order is gone")
                if (!now.working) error("it is ${now.status.lowercase()} now, so it cannot be changed")
                val spec = b.spec(now.exchange, now.symbol)
                val probe = com.optionslab.engine.Kite.Order(now.symbol, com.optionslab.engine.Kite.Side.valueOf(now.side), quantity, spec.lotSize,
                    now.product, type, price, spec.tickSize, now.exchange, triggerPrice = trigger)
                // A modify is not a new order, so the daily count does not apply; every other gate does.
                // A change to an order that closes a held position is an exit: only the kill switch stops it.
                val book = b.positionBook()
                val open = book.net.firstOrNull { it.symbol == now.symbol && it.exchange == now.exchange && it.product == now.product }?.qty ?: 0
                val exit = ((now.side == "BUY" && open < 0) || (now.side == "SELL" && open > 0)) && quantity <= kotlin.math.abs(open)
                // 18 Oct (review): the paper-only period - a change to a working ENTRY could add live exposure (a bigger size, a
                // price that fills), so it is refused; Cancel still works. A stop's or an exit's change always goes.
                // Only making a working entry smaller (nothing else changed) lowers risk, and goes.
                val smallerOnly = quantity < now.qty && type == now.type && samePx(price, now.price) && samePx(trigger, now.trigger)
                if (!exit && !smallerOnly) com.optionslab.app.data.PaperOnly.entryRefusal()?.let { error(it) }
                val acct = com.optionslab.app.data.Guard.liveAccount(book, runCatching { b.funds() }.getOrNull(), runCatching { b.orders().size }.getOrDefault(0))
                val why = com.optionslab.engine.Kite.refusals(probe, s.limits(), 0, false, exit) +
                    com.optionslab.app.data.Guard.check(com.optionslab.app.data.Guard.liveOrder(probe), acct, exit)
                if (why.isNotEmpty()) error(why.joinToString("; "))
                if (quantity < now.filled) error("it has already filled ${now.filled}")
                b.modify(now, quantity, type, price, trigger)
                say("Modify sent for ${o.id.takeLast(6)}.")
            } catch (e: Exception) { say("Not modified: ${e.message}") }
            loadAccount()
        }
    }

    /**
     * An order review is opening: get the send path ready while the owner reads it - the device check's
     * static part, the relay and a pooled connection to Zerodha, the static-IP reading. Nothing is sent,
     * and every check still runs at send; this only removes waiting from after the confirmation.
     */
    private fun prewarm(entry: Boolean) {
        viewModelScope.launch(Dispatchers.IO) { runCatching { Integrity.warmStatic(ctx) } }
        runCatching { com.optionslab.app.data.Broker.warmOrderRoute(entry) }
    }

    /** Ask Zerodha what the plan's legs would block together; a shortfall stops the send. */
    private suspend fun withMargin(p: OrderPlan): OrderPlan = try {
        p.copy(margin = com.optionslab.app.data.Broker.basketMargin(p.legs))
    } catch (e: Exception) {
        p.copy(marginNote = "Margin could not be checked: ${e.message}")
    }

    /** The strategy's ticket for [session], turned into Zerodha orders for review. */
    fun planTicket(e: Ledger.Entry) {
        val g = startPlan(false)
        plan.value = Load.Busy("Looking up the contracts on Zerodha"); prewarm(entry = true)
        viewModelScope.launch(Dispatchers.IO) {
            publish(g, try {
                val b = com.optionslab.app.data.Broker
                val tk = e.row.ticket
                val ins = b.instruments()
                val short = b.find(ins, tk.underlying, tk.expiry, tk.strike, com.optionslab.engine.Right.PE)
                    ?: error("${tk.underlying} ${tk.expiry} ${com.optionslab.engine.fmtG(tk.strike)} PE is not listed on Zerodha")
                val wing = tk.wingStrike?.let { w -> b.find(ins, tk.underlying, tk.expiry, w, com.optionslab.engine.Right.PE) ?: error("wing strike ${com.optionslab.engine.fmtG(w)} PE is not listed") }
                val q = b.quotes(listOfNotNull(short, wing).map { "NFO:${it.tradingSymbol}" })
                val sq = q["NFO:${short.tradingSymbol}"]
                val wq = wing?.let { q["NFO:${it.tradingSymbol}"] }
                // Sell at the best bid, buy at the best offer: a limit that fills,
                // never a market order into an expiry-day book.
                val legs = com.optionslab.engine.Kite.legsFor(tk, short, wing, _settings.value.orderProduct,
                    sq?.bid ?: sq?.last ?: (tk.credit + (tk.wingDebit ?: 0.0)), wq?.ask ?: wq?.last ?: tk.wingDebit)
                Load.Done(withMargin(OrderPlan("Today's ticket: ${tk.underlying} ${com.optionslab.engine.fmtG(tk.strike)} PE", tk.session, legs, q, gate(legs, true), true, source = "Expiry Put · ticket")))
            } catch (x: Exception) { Load.Failed(x.message ?: "could not prepare the order") })
        }
    }

    /**
     * One MCX order for review (9 Oct): Zerodha takes MCX in lots, so the order's quantity is [lots] (its value checks use
     * the lot's units); MCX's expiry refusals first; then the usual review - margin from Zerodha, every gate, the swipe and
     * the PIN or fingerprint. Nothing is sent from here.
     */
    fun planMcx(m: com.optionslab.engine.mcx.McxContract, side: com.optionslab.engine.Kite.Side, lots: Int, product: String, limit: Double?,
                protect: ProtectSpec? = null, area: String = "Commodities", direct: Boolean = false) {
        com.optionslab.app.data.Diag.record("tap", "Plan ${side.name} $lots lot ${m.tradingSymbol} $product ${limit?.let { "LIMIT $it" } ?: "MARKET"} ($area, ${if (_settings.value.live) "LIVE" else "Paper"})")
        val g = startPlan(direct)
        plan.value = Load.Busy("Looking up the contract"); prewarm(entry = true)
        viewModelScope.launch(Dispatchers.IO) {
            publish(g, try {
                com.optionslab.app.data.McxGuard.entryRefusal(m, side == com.optionslab.engine.Kite.Side.BUY)?.let { error(it) }
                if (!com.optionslab.app.data.McxMarket.acceptsOrders()) error(com.optionslab.app.data.McxMarket.CLOSED_FOR_ORDERS)
                if (m.token <= 0) error("${m.tradingSymbol} is not in Zerodha's MCX list yet; try again in a moment")
                val b = com.optionslab.app.data.Broker
                val q = b.quotes(listOf(m.kiteKey))
                val qt = q[m.kiteKey]
                val px = limit ?: (if (side == com.optionslab.engine.Kite.Side.SELL) qt?.bid else qt?.ask) ?: qt?.last ?: 0.0
                val o = com.optionslab.engine.Kite.Order(m.tradingSymbol, side, lots, 1, product, "LIMIT",
                    com.optionslab.engine.Kite.onTick(px, m.tick, side), m.tick, com.optionslab.engine.mcx.Mcx.EXCHANGE, multiplier = m.multiplier)
                Load.Done(withMargin(OrderPlan("${side.name} ${m.tradingSymbol}", null, listOf(o), q, gate(listOf(o), false), false,
                    protect = protect?.takeIf { it.any }, source = com.optionslab.app.data.Origins.manual(area))))
            } catch (x: Exception) { Load.Failed(x.message ?: "could not prepare the order") })
        }
    }

    /** A single order typed by hand on the Zerodha page. */
    fun planManual(underlying: String, expiry: LocalDate, strike: Double, right: com.optionslab.engine.Right,
                   side: com.optionslab.engine.Kite.Side, lots: Int, product: String, limit: Double?, protect: ProtectSpec? = null,
                   area: String = "Order form", direct: Boolean = false) {
        // An MCX option from an MCX chain (9 Oct): its own review ([planMcx]).
        if (com.optionslab.engine.mcx.Mcx.isMcxName(underlying)) {
            val m = com.optionslab.app.data.McxMarket.find(underlying, expiry, strike, right.takeIf { it != com.optionslab.engine.Right.IX })
            if (m != null) { planMcx(m, side, lots, product, limit, protect, area, direct); return }
            startPlan(direct)
            plan.value = Load.Failed("$underlying ${com.optionslab.engine.fmtG(strike)} ${right.name} is not in today's MCX list"); return
        }
        val g = startPlan(direct)
        com.optionslab.app.data.Diag.record("tap", "Plan ${side.name} $lots lot $underlying $expiry ${com.optionslab.engine.fmtG(strike)} $right $product ${limit?.let { "LIMIT $it" } ?: "MARKET"}${protect?.let { " protect=$it" } ?: ""} ($area, ${if (_settings.value.live) "LIVE" else "Paper"})")
        plan.value = Load.Busy("Looking up the contract"); prewarm(entry = true)
        viewModelScope.launch(Dispatchers.IO) {
            publish(g, try {
                val b = com.optionslab.app.data.Broker
                val ins = b.find(b.instruments(), underlying, expiry, strike, right) ?: error("that contract is not listed")
                val q = b.quotes(listOf("NFO:${ins.tradingSymbol}"))
                val qt = q["NFO:${ins.tradingSymbol}"]
                val px = limit ?: (if (side == com.optionslab.engine.Kite.Side.SELL) qt?.bid else qt?.ask) ?: qt?.last ?: 0.0
                val o = com.optionslab.engine.Kite.Order(ins.tradingSymbol, side, lots * ins.lotSize, ins.lotSize, product, "LIMIT",
                    com.optionslab.engine.Kite.onTick(px, ins.tickSize, side), ins.tickSize)
                Load.Done(withMargin(OrderPlan("${side.name} ${ins.tradingSymbol}", null, listOf(o), q, gate(listOf(o), false), false,
                    protect = protect?.takeIf { it.any }, source = com.optionslab.app.data.Origins.manual(area))))
            } catch (x: Exception) { Load.Failed(x.message ?: "could not prepare the order") })
        }
    }

    // ---- the direct send (18 Oct, Boss: "When i switch to live, i want same as paper, directly placing order with pin") ----

    /**
     * True while the plan being prepared is one of Boss's own orders sent straight after the PIN, as on paper: the order dialog
     * shows no review card, only the PIN prompt (at once, while the order is priced) and then the send's progress. Every check
     * the review ran still runs ([gate], the margin, [sendPlan], the order door); a refusal is said and nothing is sent.
     */
    val direct = MutableStateFlow(false)
    /** The plan the PIN was given for (its generation), so a PIN can never send a later order ([confirmDirect]). */
    private val planGen = java.util.concurrent.atomic.AtomicLong()
    /** The newest generation a PIN was confirmed for: a second confirm of the same order (fingerprint and PIN both) sends nothing. */
    private val confirmedGen = java.util.concurrent.atomic.AtomicLong()
    /**
     * The generation of the newest direct order (18 Oct review: the order the PIN prompt is for). The dialog asks the PIN afresh
     * for each new one, even while it stays open, and passes the generation it was opened for to [confirmDirect].
     */
    val directOrder = MutableStateFlow(0L)
    /**
     * 22 Oct (the three gates): the generation of the plan "yes" was typed for. [sendPlan] holds a real entry of Boss's own
     * until it is this plan's, when his "Type yes" setting is on: the gate lives here, so no path around the screen (a test, a
     * later caller) sends a real entry without it - with ONE exception, kept as it was: an order Boss gives Jarvis in words
     * ([com.optionslab.app.ira.IraActions.trade], source "Jarvis") goes through this review's checks and is sent without the swipe
     * or the PIN by Boss's own rule (the app must be open), and does not type "yes" either; the words were the order. Said in
     * RESULT.md for Boss to decide (25 Oct review).
     */
    private val yesGen = java.util.concurrent.atomic.AtomicLong(-1)

    /** "yes" was typed for the order being prepared now (the review card or the direct order's box). */
    fun yesTyped() { yesGen.set(planGen.get()) }

    /** Why the typed-"yes" gate holds [cur] now, or null when it does not apply or is open. */
    private fun yesRefusal(cur: OrderPlan): String? {
        val s = _settings.value
        if (!s.typedYes || !(s.live && s.allowRealOrders) || cur.exit) return null
        if (cur.source == com.optionslab.app.data.Origins.manual("Jarvis")) return null
        return if (yesGen.get() == planGen.get()) null else YES_FIRST
    }

    /**
     * The priced plan, only while it is still the order being prepared: a cancelled order's late answer never replaces the next
     * one's (18 Oct review: a PIN given for one order could otherwise send an earlier one).
     */
    private fun publish(gen: Long, v: Load<OrderPlan>) { if (planGen.get() == gen) plan.value = if (v is Load.Done) Load.Done(stamped(v.value)) else v }

    /**
     * 22 Oct: the plan with each leg's verdict stamped from its refusals as the checks ([gate]) just found them: the fingerprint
     * of the leg the checks judged, today, with the bracket's stop and target. Memory only.
     */
    private fun stamped(p: OrderPlan): OrderPlan {
        val day = com.optionslab.app.data.Market.today()
        return p.copy().also { q -> q.verdicts = p.legs.indices.map { i ->
            com.optionslab.app.data.OrderVerdicts.stamp(p.fieldsNow(i, day), p.refusals.getOrNull(i).orEmpty(), if (p.exit) "exit review" else "order review") } }
    }

    /** A new order is being prepared: its generation (what [publish] and [confirmDirect] check it by). */
    private fun startPlan(isDirect: Boolean): Long {
        val gen = planGen.incrementAndGet()
        // An earlier send's outcome is not this order's (a send still under way keeps its state; a stuck leg stays tracked).
        sending.update { if (it is Load.Busy) it else Load.Idle }
        direct.value = isDirect
        if (isDirect) directOrder.value = gen
        return gen
    }

    /**
     * The PIN (or fingerprint) was right for the direct order of generation [expectedGen] (the one the PIN prompt opened for,
     * [directOrder]): it goes as soon as it is priced and every check passes, with no review card. Refused or failed: said on
     * the dialog ([sending]) and nothing is sent. A wrong PIN or a cancel never calls this. In Paper mode only an exit can go
     * ([sendPlan]). 18 Oct review: nothing at all when that order is no longer the one being prepared (closed, or another one
     * started), or when it was confirmed already (a fingerprint's and a PIN's confirm both arriving): one PIN, one send.
     * A price read more than [com.optionslab.engine.Kite.PRICE_MAX_AGE_MS] ago: an entry is not sent (tap again for a fresh
     * price); an exit is priced again first, and goes even when the fresh price cannot be read (never refused for its age).
     */
    fun confirmDirect(expectedGen: Long) {
        val gen = expectedGen
        if (planGen.get() != gen || !direct.value) { com.optionslab.app.data.Diag.record("tap", "PIN confirmed for an order no longer open: nothing sent"); return }
        if (confirmedGen.getAndUpdate { maxOf(it, gen) } >= gen) { com.optionslab.app.data.Diag.record("tap", "PIN confirmed again for the same order: sent once only"); return }
        com.optionslab.app.data.Diag.record("tap", "PIN confirmed for the order")
        val checking = Load.Busy("Checking the order")
        sending.value = checking
        viewModelScope.launch {
            val ready = kotlinx.coroutines.withTimeoutOrNull(30_000) { plan.first { it !is Load.Busy } }
            // Closed, or another order started meanwhile: this PIN sends nothing.
            if (planGen.get() != gen || !direct.value) { sending.compareAndSet(checking, Load.Idle); return@launch }
            when (ready) {
                null -> sending.value = Load.Failed("Not sent: Zerodha did not answer in time while the order was priced.")
                is Load.Done -> {
                    var cur = ready.value
                    if (!cur.sendable) {
                        val why = (cur.refusals.flatten() + listOfNotNull(cur.margin?.takeIf { it.short }?.let { m ->
                            "Short of margin by ${"%,.0f".format(java.util.Locale.ENGLISH, m.required - m.available)}." })).distinct().joinToString(" ")
                            .ifBlank { "the app's checks refused it" }
                        sending.value = Load.Failed("Not sent: $why")
                        return@launch
                    }
                    if (com.optionslab.engine.Kite.priceTooOld(cur.pricedAt, System.currentTimeMillis())) {
                        if (!cur.exit) {
                            com.optionslab.app.data.Diag.record("tap", "Direct order not sent: its price was over ${com.optionslab.engine.Kite.PRICE_MAX_AGE_MS / 1000} s old at the PIN (${cur.title})")
                            sending.value = Load.Failed(PRICE_TOO_OLD)
                            return@launch
                        }
                        cur = repricedExit(cur)
                        // Closed, or another order started, while the fresh price was read: nothing goes.
                        if (planGen.get() != gen || !direct.value) { sending.compareAndSet(checking, Load.Idle); return@launch }
                        plan.value = Load.Done(cur)
                    }
                    sending.value = Load.Idle
                    sendPlan(reauthed = true)?.let { why -> sending.value = Load.Failed("Not sent: $why") }
                }
                else -> sending.value = Load.Idle  // failed while pricing (the dialog says why) or closed
            }
        }
    }

    /**
     * An exit's LIMIT legs priced again from a fresh quote ([com.optionslab.engine.Kite.repriced]), off the screen's thread and
     * bounded. The quote unreadable: the exit as it was (an exit is never held back for its price's age).
     */
    private suspend fun repricedExit(p: OrderPlan): OrderPlan {
        val keys = p.legs.map { "${it.exchange}:${it.tradingSymbol}" }.distinct()
        val q = try {
            kotlinx.coroutines.withTimeoutOrNull(5_000) { withContext(Dispatchers.IO) { com.optionslab.app.data.Broker.quotes(keys) } }
        } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) { null }
        if (q == null) {
            com.optionslab.app.data.Diag.record("tap", "Exit's price over ${com.optionslab.engine.Kite.PRICE_MAX_AGE_MS / 1000} s old; the fresh quote could not be read: sent as priced (${p.title})")
            return p
        }
        val legs = p.legs.map { l -> q["${l.exchange}:${l.tradingSymbol}"]?.let { qt -> settleNow(com.optionslab.engine.Kite.repriced(l, qt.bid, qt.ask, qt.last), qt.bid, qt.ask, qt.last) } ?: l }
        val moved = legs.indices.count { legs[it].price != p.legs[it].price }
        com.optionslab.app.data.Diag.record("tap", "Exit priced again at the PIN (its price was over ${com.optionslab.engine.Kite.PRICE_MAX_AGE_MS / 1000} s old): " +
            "$moved of ${legs.size} legs moved (${p.title})")
        return p.copy(legs = legs, quotes = p.quotes + q, pricedAt = System.currentTimeMillis())
    }

    // ---- one switch for Live (18 Oct, Boss: "Live like paper, arms too") -----------------------------------------

    /**
     * Live, after Boss's PIN or fingerprint (the Live switch asks it; never called without): Live mode, real orders allowed and
     * "AI trades go live" on, in one step. Each arm keeps its own live choice: an arm that is paper only, in shadow, or not
     * cleared for live with its own PIN stays on paper ([com.optionslab.app.data.OrbArms] liveOk, a strategy's live switch, Pine's);
     * Jarvis's own trades stay on paper (only ideas Boss approves can go live). The guard, kill switch, day lock, the paper-only
     * period and every limit still apply to every live order.
     */
    fun goLive() {
        update { it.copy(mode = "live", allowRealOrders = true) }
        com.optionslab.app.ui.screens.AI_LIVE_WRITES.launch {
            runCatching { com.optionslab.app.ira.IraNewsTrades.paperFirst = false }
            runCatching { com.optionslab.app.data.Diag.record("mode", "AI trades go live ON, with the switch to Live (PIN)") }
        }
    }

    /** Paper: Live and "AI trades go live" both off, in one step (no PIN: it lowers risk). Seen by every read at once. */
    fun goPaper() {
        update { it.copy(mode = "sandbox", allowRealOrders = false) }
        com.optionslab.app.ira.IraNewsTrades.paperNow()
        com.optionslab.app.ui.screens.AI_LIVE_WRITES.launch {
            runCatching { com.optionslab.app.ira.IraNewsTrades.paperFirst = true }
            runCatching { com.optionslab.app.data.Diag.record("mode", "AI trades go live off, with the switch to Paper") }
        }
    }

    /**
     * The Zerodha positions still open while the app is in Paper mode (18 Oct): read for the Trade tab's "still open at Zerodha"
     * card, so a leftover live position can be closed with the PIN without switching to Live. Reads only.
     */
    fun loadLivePositions() {
        if (!com.optionslab.app.data.Broker.loggedIn) { livePositions.value = emptyList(); return }
        viewModelScope.launch(Dispatchers.IO) {
            runCatching { com.optionslab.app.data.Broker.positionBook().net }.onSuccess { livePositions.value = it }
        }
    }

    fun setLegPrice(i: Int, price: Double) {
        // Once a send has started the plan is what went to Zerodha: prices are frozen, so the
        // screen never shows other prices and a stuck leg's controls stay tied to this plan.
        if (sending.value !is Load.Idle || stuck.value != null) return
        val cur = (plan.value as? Load.Done<OrderPlan>)?.value ?: return
        val legs = cur.legs.mapIndexed { j, o -> if (j == i) o.copy(price = price) else o }
        // 22 Oct: the typed price is another order: judged again and stamped again (the old verdict's fingerprint would refuse it).
        plan.value = Load.Done(stamped(cur.copy(legs = legs, refusals = gate(legs, cur.holdToSettlement, cur.exit))))
        // 25 Oct review: and "yes" typed for the old price does not cover it (the card asks again; so does this gate).
        yesGen.set(-1)
    }

    /**
     * Close the plan. A leg still working at Zerodha is not left resting unwatched once its plan is gone:
     * it is cancelled (the owner confirmed sending it; closing withdraws what has not filled), and the
     * outcome is said.
     */
    fun dismissPlan() {
        val st = stuck.value
        planGen.incrementAndGet(); direct.value = false
        plan.value = Load.Idle; sending.value = Load.Idle; stuck.value = null
        if (st == null) return
        viewModelScope.launch(Dispatchers.IO) {
            val b = com.optionslab.app.data.Broker
            val done = setOf("COMPLETE", "CANCELLED", "REJECTED")
            if (runCatching { b.orderState(st.orderId)?.status }.getOrNull() in done) return@launch
            try {
                cancelStuckOrder(st)
                val f = untilEnded(st.orderId, b.orderState(st.orderId))
                // (23 Nov 2026, B6 review, ninth round: as Cancel does - once Zerodha shows it ended, the leg covers nothing: its contract's
                // arms and protections may rest its stop again at once, never only when its hands-off runs out.)
                if (f?.status in done) st.plan.legs.getOrNull(st.index)?.let { com.optionslab.app.data.ArmLive.handsBack(it.exchange, it.tradingSymbol) }
                say("Leg ${st.index + 1} was still working at Zerodha: cancelled${f?.filled?.takeIf { it > 0 }?.let { " after $it filled - check Positions" } ?: ""}. " +
                    "The remaining legs were not sent.")
            } catch (e: Exception) {
                say("Leg ${st.index + 1} (order ${st.orderId.takeLast(6)}) may still be working at Zerodha and could not be cancelled: ${e.message}. Cancel it in Orders.")
            }
            loadAccount()
        }
    }

    /**
     * Send the reviewed plan. The UI calls this only after the hold-to-send
     * gesture AND a fresh PIN or fingerprint check. Every gate is re-run
     * here; legs go one at a time and the next is sent only once the previous
     * one has COMPLETELY filled, so a hedge can never leave a naked short.
     */
    /**
     * A leg that was accepted but has not (fully) filled when the send stopped:
     * the remaining legs are held until the owner decides what to do with it.
     */
    data class StuckLeg(val plan: OrderPlan, val index: Int, val orderId: String, val fills: List<com.optionslab.app.data.Broker.Fill>, val status: String,
                        /** 23 Nov 2026 (B6 review, fifth round): the part of Boss's exit going alone, carried to the legs sent after it. */
                        val part: PartSent? = null,
                        /** 23 Nov 2026 (B6 review, ninth round): [orderId] is a book's resting exit turned into his LIMIT ([Took.Exit]). */
                        val converted: Boolean = false)

    /**
     * 23 Nov 2026 (B6 review, fifth and sixth rounds): what of Boss's exit went and what did not when part of it could not go ([sendFrom]),
     * contract by contract in the plan's [order] (keys [keyOf]; [names], and what he [confirmed] of each), carried on a stuck leg to the legs
     * sent after it. [cuts]: a contract cut to what could go safely; [notSent]: one not sent (refused, or a hedge's sale held back while a
     * short may stay short), and why; [skipped]: the plan's legs (by their index as it goes) left unsent. What of each went is read from
     * the plan's legs ([said]).
     */
    data class PartSent(val order: List<String>, val names: Map<String, String>, val confirmed: Map<String, Int>,
                        val cuts: Map<String, Cut> = emptyMap(), val notSent: Map<String, NotSent> = emptyMap(), val skipped: Set<Int> = emptySet()) {
        /** Cut to [safe] in all (its slices sent before and the part); [other]: why the rest did not go, after "the other N"; [open]: some
         *  of the rest may still be open at Zerodha. */
        data class Cut(val safe: Int, val other: String, val open: Boolean)
        /** Not sent: [why]; [open]: it may still be open at Zerodha (not when Zerodha shows it closed). */
        data class NotSent(val why: String, val open: Boolean)

        /** Something was cut or not sent: there is something to say. */
        val any: Boolean get() = cuts.isNotEmpty() || notSent.isNotEmpty()

        /**
         * The words, from [legs] (the plan as it went): every leg before [upto] that is not [skipped] filled in full, and [partial] of leg
         * [upto] when the send stopped there. [done]: every leg went - each contract said, the Kite advice only while something may be left
         * to close; else what went so far ("On X, W of N went": only what went), with the advice.
         */
        fun said(legs: List<com.optionslab.engine.Kite.Order>, upto: Int, partial: Int, done: Boolean): String {
            val went = HashMap<String, Int>()
            legs.forEachIndexed { k, l -> if (k < upto && k !in skipped) went.merge(keyOf(l), l.quantity, Int::plus) }
            if (!done && partial > 0) legs.getOrNull(upto)?.let { went.merge(keyOf(it), partial, Int::plus) }
            val lines = order.mapNotNull { k ->
                val n = confirmed[k] ?: return@mapNotNull null
                val sym = names[k] ?: k
                val w = went[k] ?: 0
                val c = cuts[k]
                val ns = notSent[k]
                when {
                    ns != null && w > 0 -> "Sent $w of $n on $sym; the other ${n - w} not sent - ${bare(ns.why)}"
                    ns != null -> "$sym: not sent - ${bare(ns.why)}"
                    c != null && done -> "Sent $w of $n on $sym; the other ${n - w} ${c.other}"
                    c != null -> "On $sym, $w of $n went (only ${c.safe} could go safely; the other ${n - c.safe} ${c.other})"
                    done && order.size > 1 -> "$sym: all $w sent"
                    else -> null
                }
            }
            val open = cuts.values.any { it.open } || notSent.values.any { it.open }
            return lines.joinToString(". ", postfix = ".") + if (!done || open) KITE_ADVICE else ""
        }

        companion object {
            fun keyOf(l: com.optionslab.engine.Kite.Order) = "${l.exchange}:${l.tradingSymbol}:${l.product}:${l.side}"
            /** A refusal's words inside a line: without its own Kite advice and closing full stop. */
            private fun bare(why: String) = why.removeSuffix(KITE_ADVICE).trimEnd().removeSuffix(".")
            /** Nothing cut or refused yet, for the plan of [legs]. */
            fun of(legs: List<com.optionslab.engine.Kite.Order>) = PartSent(legs.map { keyOf(it) }.distinct(),
                legs.associate { keyOf(it) to it.tradingSymbol }, legs.groupBy { keyOf(it) }.mapValues { e -> e.value.sumOf { it.quantity } })
        }
    }

    /** 23 Nov 2026 (B6 review, sixth round): what [sendFrom] does with a leg after its room check. */
    private enum class Step { GO, STOP, SKIP }

    /**
     * 23 Nov 2026 (B6 review, sixth round): what went with Boss's last send when part of it could not go - said beside its fills (Jarvis says
     * it too); null when it all went, or before it ends.
     */
    val sendNote = MutableStateFlow<String?>(null)
    val stuck = MutableStateFlow<StuckLeg?>(null)

    private val WORKING = setOf("OPEN", "TRIGGER PENDING", "UNKNOWN", "OPEN PENDING", "VALIDATION PENDING", "PUT ORDER REQ RECEIVED", "MODIFY PENDING", "AMO REQ RECEIVED")
    /** 23 Nov 2026 (B6 review, ninth round): an order's states that are its end (nothing more can fill). */
    private val ORDER_ENDED = setOf("COMPLETE", "CANCELLED", "REJECTED")

    /**
     * Null when the send started; else why nothing was sent (18 Oct: Jarvis says it, never an earlier send's state).
     * [reauthed]: Boss's PIN (or fingerprint) was just checked for this very order. 18 Oct (Boss): in Paper mode an EXIT of a real
     * Zerodha position may go with it (a leftover live position is closed without switching to Live); an entry never does.
     */
    fun sendPlan(reauthed: Boolean = false): String? {
        val cur = (plan.value as? Load.Done<OrderPlan>)?.value ?: run { com.optionslab.app.data.Diag.record("tap", "Send pressed with no plan ready"); return "no order was ready to send" }
        com.optionslab.app.data.Diag.record("tap", "Send (confirmed${if (reauthed) ", PIN" else ""}) ${cur.title}")
        val s = _settings.value
        if (!s.live || !s.allowRealOrders) {
            val why = if (cur.exit) PAPER_EXIT_PIN else PAPER_NO_ENTRY
            if (!(cur.exit && reauthed)) { say(why); return why }
            com.optionslab.app.data.Diag.record("mode", "Paper mode: exit of a Zerodha position sent with the PIN (${cur.title})")
        }
        // 22 Oct: the typed-"yes" gate (Boss's setting, on by default) on a real entry of his own, whoever calls this.
        yesRefusal(cur)?.let { why -> com.optionslab.app.data.Diag.record("tap", "Not sent: yes not typed for ${cur.title}"); say(why); return why }
        val again = gate(cur.legs, cur.holdToSettlement, cur.exit)
        if (again.any { it.isNotEmpty() }) { plan.value = Load.Done(stamped(cur.copy(refusals = again))); return again.flatten().distinct().joinToString(" ") }
        stuck.value = null
        // 22 Oct: this final check is the verdict that clears the order: stamped with the fingerprint of these very legs, and
        // handed to the send, which recomputes it for each leg right before Zerodha ([com.optionslab.app.data.Broker.placeOrder]).
        val cleared = stamped(cur.copy(refusals = again))
        plan.value = Load.Done(cleared)
        sendFrom(cleared, 0, emptyList(), checks = true)
        return null
    }

    /** 23 Nov 2026 (B6 review, seventh round): Boss's exit whose reply was lost or unsure - it may have gone ([lostExit]). */
    private class ExitMaybeGone(msg: String) : java.io.IOException(msg)

    /**
     * 23 Nov 2026 (B6 review, seventh round: Boss's own exit whose reply was lost or unsure was said as not found, and once his hands-off
     * ended the protections and the arms could put back the stops taken out for it - on the full quantity, beside a sale that may exist):
     * [leg] noted as a lost reply under its row's key ([com.optionslab.app.data.SquareOffExit.bossLostKey], [known]: never adopted), looked
     * for in the background; while it is, nothing beside it sells or covers what it may be selling ([com.optionslab.app.data.SquareOffExit.lessBossLost]:
     * every exit sale and the protections' put-back; an arm's stop, watched at its level by the app, waits - [com.optionslab.app.data.ArmLive.noStopBeside]),
     * the square-offs count it, and his own send again on it is refused ([bossExitRoom]). Given up on only after a good read 2 minutes on.
     * Eighth round: told as an alert too (not only the Trade screen's words), and once found he is told what became of it - booked like any
     * exit of his ([com.optionslab.app.data.SquareOffExit.noteBossLost], kept across a restart with the protections' marks).
     * An entry (not an exit): said as before.
     */
    private fun lostExit(leg: com.optionslab.engine.Kite.Order, known: Collection<String>, e: Exception, plan: OrderPlan): java.io.IOException {
        if (!plan.exit || leg.product == "CNC")
            return java.io.IOException("${e.message}. No matching order was found at Zerodha; check the order book before trying again.")
        com.optionslab.app.data.SquareOffExit.noteBossLost(leg, known, plan.session, plan.source)
        runCatching { com.optionslab.app.data.Diag.record("zerodha", "Your exit on ${leg.tradingSymbol}: reply lost (${e.message?.take(160)}); looked for 2 minutes") }
        val words = "Zerodha's reply to your exit on ${leg.tradingSymbol} was lost; the exit may have gone. Checking for 2 minutes - no stop goes " +
            "back beside it meanwhile. Don't send it again; check Kite."
        runCatching { com.optionslab.app.work.Alerts.post(words, com.optionslab.app.work.Alerts.Kind.ERROR, "Zerodha") }
        return ExitMaybeGone(words)
    }

    /**
     * Send the plan's legs from [start], one at a time; each must COMPLETELY
     * fill before the next goes, so a hedge never leaves a naked short.
     */
    private fun sendFrom(cur: OrderPlan, start: Int, before: List<com.optionslab.app.data.Broker.Fill>, checks: Boolean, partBefore: PartSent? = null) {
        sending.value = Load.Busy("Sending to Zerodha")
        sendNote.value = null
        // 6 Nov (Boss: "manual settling the trades is taking too much time"; the day's orders: his SELLs at 10:08 and 11:55 were
        // REJECTED "Insufficient funds" and went 11 and 8 minutes later): an arm or a protection rested a stop on the contract
        // between the exit's check and its send, so his sale and that stop together sold more than he held and Zerodha read
        // the rest as a new short. From the moment he confirms an exit, nothing rests a new stop on its contracts until it is done.
        val handsOn = if (cur.exit) cur.legs.drop(start).map { it.exchange to it.tradingSymbol }.distinct() else emptyList()
        handsOn.forEach { (ex, sym) -> com.optionslab.app.data.ArmLive.handsOff(ex, sym) }
        viewModelScope.launch(Dispatchers.IO) {
            val b = com.optionslab.app.data.Broker
            val fills = ArrayList(before)
            // 22 Nov 2026 (B6 review, third round): this send's own name on its rows' exit claims ([bossExitClaim]).
            val owner = "${com.optionslab.app.data.SquareOffExit.BOSS_OWNER}#${java.util.UUID.randomUUID().toString().take(8)}"
            // 15 Nov, review: the exits taken over for this exit ([takeOverLeg]); once every leg filled in full they are never put back.
            val taken = ArrayList<String>()
            // 23 Nov 2026 (B6 review, seventh round): by contract ([PartSent.keyOf]), what was taken out for it in this send - a later slice of
            // one refused ends the send (its stops go back at once), and only the contracts a leg filled on are told filled ([filledBy]).
            val takenBy = HashMap<String, MutableList<String>>()
            // (Second review: what a takeover added is told from what [taken] held before it, never by place - a mark it ended may sit earlier.)
            fun addedSince(before: List<String>): List<String> { val left = before.toMutableList(); return taken.filter { !left.remove(it) } }
            fun noteTaken(l: com.optionslab.engine.Kite.Order, before: List<String>): Boolean {
                val added = addedSince(before)
                if (added.isNotEmpty()) takenBy.getOrPut(PartSent.keyOf(l)) { ArrayList() } += added
                return added.isNotEmpty()
            }
            // (Review: the contracts a leg of this send filled on, with their own orders' fills - whatever way the send ends, their stops come
            // back only once Zerodha's book shows those fills, sized on what is still held: [Protections.exitFilledFor], in the finally. Second
            // review: each contract waits on its own orders only, never another contract's leg that may never show filled.)
            val filledBy = HashMap<String, MutableMap<String, Int>>()
            // 23 Nov 2026 (B6 review, eighth round, m2): by contract, the marks of its protection's GTTs found fired as they were deleted - ended
            // only once a leg of that contract filled; otherwise kept, so the protection places its stop again beside what that order leaves.
            val firedBy = HashMap<String, MutableList<String>>()
            var settled = false
            fun settleFilled() {
                if (settled) return
                settled = true
                takenBy.forEach { (k, ids) -> filledBy[k]?.let { own -> runCatching { com.optionslab.app.data.Protections.exitFilledFor(ids, own) } } }
                firedBy.forEach { (k, marks) -> if (k in filledBy && marks.isNotEmpty()) {
                    runCatching { com.optionslab.app.data.Protections.forgetTakenOver(marks) }
                    taken.removeAll(marks.toSet())
                } }
            }
            // 23 Nov 2026 (B6 review, fifth round: the part that could go safely was offered as a new exit to review, a dead end on the screen):
            // the plan as it goes - when only part of a contract can go safely ([BossRoom.Part]), that part goes under this same confirmation,
            // this contract's legs cut to it ([cutPart]: whole lots, its own freeze slices, each leg checked and stamped again), and (sixth round)
            // the legs after it go on as far as that is safe ([split]). What went, why the rest did not, and the Kite advice: [part] - said as sent only once it filled, as
            // "could go safely" beside a part that did not (and carried on a stuck leg to the legs sent after it).
            var p = cur
            var part: PartSent = partBefore ?: PartSent.of(cur.legs)
            // (Sixth round: an order of a fired GTT that cannot be a sale - an earlier session's, refused, cancelled - asked once for this send.)
            val notGoing: MutableSet<String> = java.util.Collections.synchronizedSet(HashSet())
            /** The leg the send is at, for the words of a failure caught below. */
            var at = start
            /** [t] with the part's words after it (what went so far, the send stopped at leg [stop] with [partial] of it filled), when something
             *  was cut or not sent - the Kite advice once. */
            fun withPart(t: String, stop: Int, partial: Int = 0): String {
                if (!part.any) return t
                val words = part.said(p.legs, stop, partial, done = false)
                if (t.isBlank()) return words
                // (Review: the Kite advice once, at the end - after what went.)
                val head = t.trimEnd().removeSuffix(KITE_ADVICE.trim()).trimEnd().let { if (it.endsWith(".")) it else "$it." }
                return "$head $words"
            }
            try {
                // The device check and (for exits) the fresh read of the positions run side by side: both must pass before anything is sent.
                val (bad, stale) = kotlinx.coroutines.coroutineScope {
                    val exitCheck = async { if (checks && cur.exit) runCatching { exitsStillValid(cur.legs.drop(start)) } else Result.success(null) }
                    val bad = compromisedFresh()
                    if (bad) exitCheck.cancel()
                    bad to (if (bad) null else exitCheck.await())
                }
                if (bad) { sending.value = Load.Failed(withPart("Refused: this device shows signs of compromise, so no real order is sent from it.", start)); return@launch }
                // 2 Nov: an exit refused only because exits already rest on the contract (an arm's live stop, a protection) is not
                // refused: each leg, in turn, takes them over just before it goes ([takeOverLeg]) and is checked again then.
                val check = stale!!
                val takeOver = checks && cur.exit && check.getOrNull()?.contains("working exit orders") == true
                // (Fifth round, #5: with the Kite advice. Sixth round: a send after a stuck leg keeps the part's words.)
                if (!takeOver) check.getOrThrow()?.let { why -> sending.value = Load.Failed(withPart(kiteAdvised("Not sent: $why"), start)); loadAccount(); return@launch }
                // 23 Nov 2026 (B6 review, sixth round): after a contract was cut or refused, the legs after it go on when that is provably safe -
                // a short's buy-back never adds a short, so later buy-backs always go; a later sale (a hedge's long) is held back only while that
                // contract may stay short; after a long, or a short that will be flat, every leg goes. Each contract's outcome is said ([part]).
                /** The legs after leg [i] of other contracts: those that go on, and those held back ([mayStayShort]: leg [i]'s short may stay). */
                fun split(i: Int, mayStayShort: Boolean): Pair<List<com.optionslab.engine.Kite.Order>, List<com.optionslab.engine.Kite.Order>> {
                    val k = PartSent.keyOf(p.legs[i])
                    return p.legs.drop(i + 1).filter { PartSent.keyOf(it) != k }.partition { !mayStayShort || it.side == com.optionslab.engine.Kite.Side.BUY }
                }
                fun holdBack(hold: List<com.optionslab.engine.Kite.Order>, short: String) {
                    if (hold.isNotEmpty()) part = part.copy(notSent = part.notSent + hold.map { PartSent.keyOf(it) }.distinct()
                        .associateWith { PartSent.NotSent("held back while $short may stay short", open = true) })
                }
                /**
                 * The plan as it goes on: [head], then [keep] - each leg checked and stamped again; the review shows it (so its stuck-leg card
                 * follows it; only while it still shows this send's plan). Null, or why the app's checks refused legs [from] until [to].
                 */
                fun reshape(head: List<com.optionslab.engine.Kite.Order>, keep: List<com.optionslab.engine.Kite.Order>, from: Int, to: Int): String? {
                    val legs = head + keep
                    val next = stamped(cur.copy(legs = legs, refusals = gate(legs, cur.holdToSettlement, cur.exit)))
                    next.refusals.subList(from, to).flatten().distinct().takeIf { it.isNotEmpty() }?.let { return it.joinToString("; ") }
                    plan.compareAndSet(Load.Done(p), Load.Done(next))
                    p = next
                    return null
                }
                for (i in start until cur.legs.size) {
                    if (i >= p.legs.size) break
                    at = i
                    var leg = p.legs[i]
                    sending.value = Load.Busy("Leg ${i + 1} of ${p.legs.size}: ${leg.side} ${leg.tradingSymbol}")
                    // (Sixth round: a leg left unsent above is never said as gone.)
                    val went = (start until i).filter { it !in part.skipped }
                    val done = when {
                        went.isEmpty() -> ""
                        went.size == i - start -> "Legs ${start + 1} to $i went. "
                        else -> "Leg${if (went.size > 1) "s" else ""} ${went.joinToString(", ") { "${it + 1}" }} went. "
                    }
                    var tookNow: Took? = null
                    var placedId: String? = null
                    /**
                     * 23 Nov 2026 (B6 review, sixth round): leg [i] refused ([r]): it is not sent and its contract's later slices are dropped. The
                     * legs after it that are safe go on ([split]); none - or its resting exits were taken out for it already ([tookOut]: they go back
                     * at once, never left out while later legs fill) - the send ends here, said with the legs not sent.
                     */
                    fun refused(r: BossRoom.Refuse, tookOut: Boolean = false): Step {
                        val (keep, hold) = split(i, mayStayShort = (leg.side == com.optionslab.engine.Kite.Side.BUY && !r.flat) || r.short)
                        // (Seventh round: its stops taken out by this leg or an earlier slice of its contract - they go back at once; Zerodha
                        // showing it closed has nothing to put back, so its contract is done and the legs after it go on as [split] says.)
                        val out = !r.flat && (tookOut || PartSent.keyOf(leg) in takenBy.keys)
                        if (keep.isEmpty() || out) {
                            if (!out) holdBack(hold, leg.tradingSymbol)
                            val after = if (out && (keep + hold).isNotEmpty()) " The legs after it were not sent: its stops, taken out for it, go back first." else ""
                            sending.value = Load.Failed(withPart("${done}Not sent: ${r.why}$after", i))
                            refreshLedger(); loadAccount()
                            return Step.STOP
                        }
                        holdBack(hold, leg.tradingSymbol)
                        reshape(p.legs.take(i + 1), keep, 0, 0)
                        part = part.copy(notSent = part.notSent + (PartSent.keyOf(leg) to PartSent.NotSent(r.why, open = !r.flat)), skipped = part.skipped + i)
                        runCatching { com.optionslab.app.data.Diag.record("orders", "exit ${leg.tradingSymbol}: not sent (${r.why.take(160)}); the ${keep.size} leg(s) " +
                            "after it that are safe go on (you, the exit)") }
                        return Step.SKIP
                    }
                    /**
                     * 23 Nov 2026 (B6 review, fifth round: the part offered as a new exit to review was a dead end): only part of leg [i]'s contract
                     * can go safely ([r]) - its slices from leg [i] on cut to it (whole lots, its own freeze slices) and it goes under this same
                     * confirmation. Sixth round: the legs after it go on as [split] says.
                     */
                    fun cutPart(r: BossRoom.Part): Step {
                        val first = leg
                        val k = PartSent.keyOf(first)
                        var left = r.safe
                        val cut = ArrayList<com.optionslab.engine.Kite.Order>()
                        for (l in p.legs.drop(i).filter { PartSent.keyOf(it) == k }) {
                            if (left <= 0) break
                            val q = minOf(l.quantity, left)
                            cut += l.copy(quantity = q); left -= q
                        }
                        val (keep, hold) = split(i, mayStayShort = first.side == com.optionslab.engine.Kite.Side.BUY && r.open)
                        reshape(p.legs.take(i) + cut, keep, i, i + cut.size)?.let { bad ->
                            sending.value = Load.Failed(withPart(kiteAdvised("${done}Not sent: only ${r.safe} of ${first.tradingSymbol} could go safely now (the " +
                                "rest ${r.other}), and the app's checks refused that part: $bad"), i))
                            refreshLedger(); loadAccount()
                            return Step.STOP
                        }
                        holdBack(hold, first.tradingSymbol)
                        val safe = p.legs.take(i + cut.size).filter { PartSent.keyOf(it) == k }.sumOf { it.quantity }
                        part = part.copy(cuts = part.cuts + (k to PartSent.Cut(safe, r.other, r.open)))
                        leg = p.legs[i]
                        runCatching { com.optionslab.app.data.Diag.record("orders", "exit ${first.tradingSymbol}: only $safe of ${part.confirmed[k]} can go safely - " +
                            "that part goes; ${keep.size} later leg(s) go on, ${hold.size} held back (you, the exit)") }
                        return Step.GO
                    }
                    fun stopped(r: BossRoom): Step = when (r) {
                        BossRoom.Go -> Step.GO
                        is BossRoom.Refuse -> refused(r)
                        is BossRoom.Part -> cutPart(r)
                    }
                    // 22 Nov 2026 (B6 review, third round): an exit leg (not a holding's sale) holds its row's claim ([bossExitClaim]) from before
                    // anything resting on it is taken out until the leg is placed and answered, or looked for and not found - let go in the
                    // finally, never before it goes (a square-off's pass meanwhile sells nothing on the row). Its size is checked under it,
                    // before anything is taken out, on fresh reads through the lag guard ([bossExitRoom]), and it is noted as starting for the square-offs
                    // ([com.optionslab.app.data.SquareOffExit.saleStarting]). (Left to the square-offs' look at sales not shown yet - no count of
                    // its own.) Sixth round: another seller holding it is a refusal of this leg like any other ([refused]).
                    var claimWhy: String? = null
                    val claim = if (cur.exit && leg.product != "CNC") try { bossExitClaim(leg, owner) }
                        catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: java.io.IOException) { claimWhy = e.message ?: "another sale holds it"; null }
                        else null
                    val cw = claimWhy
                    if (cw != null) { if (refused(BossRoom.Refuse(cw)) == Step.STOP) return@launch; continue }
                    val own = fills.map { it.orderId }.toSet()
                    var skip = false
                    try {
                    // (Review: sized before anything resting is taken out for it - a refusal leaves every stop resting.)
                    if (claim != null) when (stopped(bossExitRoom(p.legs, i, countWorking = !takeOver, ownIds = own, notGoing = notGoing))) {
                        Step.STOP -> return@launch
                        Step.SKIP -> skip = true
                        Step.GO -> Unit
                    }
                    if (!skip && takeOver) {
                        // (Sixth round: the takeover's worded refusal - a GTT that could not be deleted, a read that failed - is this leg's refusal;
                        // anything already taken out for it ends the send, so its stops go back at once.)
                        val takenBefore = taken.toList()
                        var took: Took? = null
                        try { took = takeOverLeg(p.legs, i, taken, owner, notGoing, firedBy.getOrPut(PartSent.keyOf(leg)) { ArrayList() }) }
                        catch (e: kotlinx.coroutines.CancellationException) { throw e }
                        catch (e: java.io.IOException) {
                            val tookOut = noteTaken(leg, takenBefore)
                            if (e is com.optionslab.app.data.Broker.NotSent) throw e
                            if (refused(BossRoom.Refuse(kiteAdvised(e.message ?: "the exits resting on it could not be taken over")),
                                    tookOut = tookOut) == Step.STOP) return@launch
                            skip = true
                        }
                        if (!skip) {
                            val tookOut = noteTaken(leg, takenBefore)
                            tookNow = took
                            if (took !is Took.Exit) {
                                // Cleared (or nothing rested): this contract's legs are checked again now, before the leg goes.
                                // 23 Nov 2026 (B6 review, fourth round, M1): an exit leg on FRESH reads through the lag guard ([bossExitRoom], with what
                                // works on it now) - a stop that filled as it came out is counted as sold, and said; never on the raw positions.
                                if (claim != null) {
                                    val r2 = bossExitRoom(p.legs, i, countWorking = true, ownIds = own, filledOut = took as? Took.Filled, notGoing = notGoing)
                                    when (if (r2 is BossRoom.Refuse) refused(r2, tookOut = tookOut) else stopped(r2)) {
                                        Step.STOP -> return@launch
                                        Step.SKIP -> skip = true
                                        Step.GO -> Unit
                                    }
                                } else {
                                    val same = p.legs.drop(i).filter { it.tradingSymbol == leg.tradingSymbol && it.exchange == leg.exchange && it.product == leg.product && it.side == leg.side }
                                    exitsStillValid(same)?.let { why ->
                                        sending.value = Load.Failed(withPart(kiteAdvised("${done}Not sent: $why"), i)); refreshLedger(); loadAccount(); return@launch
                                    }
                                }
                            }
                        }
                    }
                    if (!skip && tookNow !is Took.Exit) {
                        if (claim != null) com.optionslab.app.data.SquareOffExit.saleStarting(leg.tradingSymbol, leg.product)
                        placedId = try {
                            b.placeOrder(leg, exit = cur.exit, verdict = p.verdicts.getOrNull(i), stop = cur.protect?.stop, target = cur.protect?.target)
                        } catch (e: Exception) {
                            if (b.definite(e)) throw e
                            // The reply was lost, not necessarily the order: look for it (the book can trail the POST) before saying "not sent".
                            // (23 Nov 2026, B6 follow-ups, item 1: Kite's unsure answer - [Broker.KiteUnsure] - was looked for in the door already:
                            // straight to the words below, never a second ~4 s search.)
                            (if (e is com.optionslab.app.data.Broker.KiteUnsure) null else runCatching { b.findRecentRetrying(leg, fills.map { it.orderId }) }.getOrNull())
                                ?: throw lostExit(leg, fills.map { it.orderId }, e, cur)
                        }
                    }
                    } finally { claim?.release() }
                    if (skip) continue
                    val took = tookNow
                    if (takeOver) {
                        if (took is Took.Exit) {
                            // The resting exit turned into this leg's exit: its fill is the leg's (no second order).
                            val f = runCatching { b.awaitOrder(took.id) }.getOrElse { e -> com.optionslab.app.data.Broker.Fill(took.id, "UNKNOWN", 0.0, 0, e.message ?: "status not confirmed") }
                            fills += f
                            if (f.filled > 0) filledBy.getOrPut(PartSent.keyOf(leg)) { HashMap() }[f.orderId] = f.filled
                            if (cur.exit) com.optionslab.app.data.SquareOffExit.noteBossExitOrder(took.id)    // (24 Nov 2026, round 7: his exit, never another book's to cancel)
                            launch { runCatching { com.optionslab.app.data.Strategies.tagOwner("kite:${took.id}", cur.source) } }
                            if (f.filled > 0) launch { runCatching { com.optionslab.app.work.Notifier.orderFilled(ctx, leg.side.name, f.filled, leg.tradingSymbol, f.avgPrice, "Live", cur.source, f.orderId) } }
                            if (f.filled > 0 && cur.source.startsWith(com.optionslab.app.data.Origins.MANUAL)) com.optionslab.app.ira.BossTradeLog.filled("kite:${f.orderId}",
                                leg.tradingSymbol, leg.side == com.optionslab.engine.Kite.Side.BUY, live = true, entry = f.avgPrice, closing = true)
                            // (6 Nov review: the contract stays hands-off until the whole exit is done - later slices go too - [finally].)
                            if (f.status != "COMPLETE" || f.filled < leg.quantity) {
                                if (f.status in WORKING) stuck.value = StuckLeg(p, i, took.id, fills.toList(), f.status, part, converted = true)
                                sending.value = Load.Failed("${done}Leg ${i + 1}: its stop at Zerodha was turned into a sell at %.2f, but it is %s%s%s. "
                                    .format(java.util.Locale.ENGLISH, took.price, f.status.lowercase(), if (f.filled > 0) " (${f.filled} of ${leg.quantity} filled)" else "",
                                        if (f.message.isNotBlank()) ": ${f.message.trimEnd().removeSuffix(".")}" else "") + (if (i + 1 < p.legs.size) "The remaining legs were NOT sent." else "")
                                    .let { tail -> withPart(tail, i, f.filled) })
                                refreshLedger(); loadAccount()
                                return@launch
                            }
                            continue
                        }
                    }
                    val id = placedId!!
                    // Named before the fill is awaited, so the order book shows who sent it from its first refresh.
                    if (cur.exit) com.optionslab.app.data.SquareOffExit.noteBossExitOrder(id)              // (24 Nov 2026, round 7: his exit, never another book's to cancel)
                    launch { runCatching { com.optionslab.app.data.Strategies.tagOwner("kite:$id", cur.source) } }
                    var f = runCatching { b.awaitOrder(id) }.getOrElse { com.optionslab.app.data.Broker.Fill(id, "UNKNOWN", 0.0, 0, "status not confirmed; check the order book") }
                    // (23 Nov 2026, B6 review, ninth round: a resting exit turned into this leg's exit when it went again, below - [StuckLeg.converted].)
                    var convertedId: String? = null
                    // 6 Nov: an exit Zerodha refused for margin ("Insufficient funds") means an exit already resting on the contract
                    // made his sale look like a new short. Once, at once: the resting exits are taken over ([takeOverLeg]) and the exit
                    // goes again (never into a short: takeOverLeg does nothing unless the position still holds what the leg closes).
                    if (cur.exit && f.filled == 0 && f.status == "REJECTED" && exitRefusedForMargin(f.message)) {
                        runCatching { com.optionslab.app.data.Diag.record("orders", "exit ${leg.tradingSymbol}: Zerodha refused it for margin (an exit rested on it); its resting exits taken over, sent again (you, the exit)") }
                        // (6 Nov review: from this slice on, so a later freeze slice is the contract's first and its resting exits are taken.)
                        // (22 Nov 2026, B6 review, third round: under the row's claim again, until the re-sent leg is placed; its size checked once
                        // more on fresh reads through the lag guard. Another seller holding it: not sent again, said.)
                        var again2: Took? = null
                        var id2: String? = null
                        var why2: String? = null
                        val claim2 = if (leg.product == "CNC") null else try { bossExitClaim(leg, owner) }
                            catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) { why2 = e.message; null }
                        val own2 = (fills.map { it.orderId } + f.orderId).toSet()
                        // (23 Nov 2026, B6 review, fourth round: a refusal's words as [bossExitRoom] gives them. Fifth round: only part safe - this
                        // contract cut to it as above ([cutPart]) and that part goes again; sixth round: the legs after it as [split] says. The cut
                        // refused by the app's checks: said there, nothing more sent.)
                        var cutRefused = false
                        fun room2(r: BossRoom): String? = when (r) {
                            BossRoom.Go -> null
                            is BossRoom.Refuse -> r.why
                            is BossRoom.Part -> if (cutPart(r) == Step.GO) null else { cutRefused = true; "only part could go safely, and the app's checks refused it" }
                        }
                        if (why2 == null) try {
                            why2 = if (claim2 != null) room2(bossExitRoom(p.legs, i, countWorking = false, ownIds = own2, notGoing = notGoing)) else null
                            if (cutRefused) return@launch
                            val takenBefore2 = taken.toList()
                            if (why2 == null) again2 = try { takeOverLeg(p.legs.drop(i), 0, taken, owner, notGoing, firedBy.getOrPut(PartSent.keyOf(leg)) { ArrayList() }) }
                                catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) { why2 = e.message; null }
                            noteTaken(leg, takenBefore2)
                            // (Fifth round, #5: nothing taken over because the position no longer holds what the leg closes - said, never Zerodha's
                            // old margin words alone.)
                            if (why2 == null && again2 == null) why2 = if (leg.product == "CNC") "a holding's sale is not taken over and sent again by the app: " +
                                "look at Kite's orders and holdings.$KITE_ADVICE"
                                else "Zerodha's positions show less of ${leg.tradingSymbol} held than this leg closes now (an exit may have filled meanwhile), so " +
                                    "it was not sent again: look at Kite's positions and orders.$KITE_ADVICE"
                            if (why2 == null && (again2 == Took.Cleared || again2 is Took.Filled)) {
                                // (M1: after the takeover, on fresh lag-guarded reads - a stop that filled as it came out counted as sold.)
                                why2 = if (claim2 != null) room2(bossExitRoom(p.legs, i, countWorking = true, ownIds = own2, filledOut = again2 as? Took.Filled,
                                    notGoing = notGoing))
                                else exitsStillValid(listOf(leg))?.let { kiteAdvised(it) }
                                if (cutRefused) return@launch
                                if (why2 == null) {
                                    if (claim2 != null) com.optionslab.app.data.SquareOffExit.saleStarting(leg.tradingSymbol, leg.product)
                                    id2 = try {
                                        b.placeOrder(leg, exit = true, verdict = p.verdicts.getOrNull(i))
                                    } catch (e: Exception) {
                                        if (b.definite(e)) throw e
                                        // A lost reply is not a lost order: looked for before anything is said ([findRecentRetrying]). (Kite's unsure
                                        // answer was looked for in the door already: not again.)
                                        (if (e is com.optionslab.app.data.Broker.KiteUnsure) null else runCatching { b.findRecentRetrying(leg, (fills.map { it.orderId } + f.orderId)) }.getOrNull())
                                            ?: throw lostExit(leg, fills.map { it.orderId } + f.orderId, e, cur)
                                    }
                                }
                            }
                        } finally { claim2?.release() }
                        val took2 = again2
                        when {
                            took2 is Took.Exit -> {
                                convertedId = took2.id
                                if (cur.exit) com.optionslab.app.data.SquareOffExit.noteBossExitOrder(took2.id)
                                launch { runCatching { com.optionslab.app.data.Strategies.tagOwner("kite:${took2.id}", cur.source) } }
                                f = runCatching { b.awaitOrder(took2.id) }.getOrElse { e -> com.optionslab.app.data.Broker.Fill(took2.id, "UNKNOWN", 0.0, 0, e.message ?: "status not confirmed") }
                            }
                            // Not sent again: the reason now, not Zerodha's old margin words.
                            why2 != null -> f = f.copy(message = "sent again was refused: $why2")
                            id2 != null -> {
                                val sent2 = id2
                                if (cur.exit) com.optionslab.app.data.SquareOffExit.noteBossExitOrder(sent2)
                                launch { runCatching { com.optionslab.app.data.Strategies.tagOwner("kite:$sent2", cur.source) } }
                                f = runCatching { b.awaitOrder(sent2) }.getOrElse { com.optionslab.app.data.Broker.Fill(sent2, "UNKNOWN", 0.0, 0, "status not confirmed; check the order book") }
                            }
                        }
                    }
                    fills += f
                    if (f.filled > 0) filledBy.getOrPut(PartSent.keyOf(leg)) { HashMap() }[f.orderId] = f.filled
                    // The notification is posted beside the send, not before the next leg or the fill shown.
                    if (f.filled > 0) launch { runCatching { com.optionslab.app.work.Notifier.orderFilled(ctx, leg.side.name, f.filled, leg.tradingSymbol, f.avgPrice, "Live", cur.source, f.orderId) } }
                    // S10: a hand order's fill (one memory write; the "why?" card and the context come off this path).
                    if (f.filled > 0 && cur.source.startsWith(com.optionslab.app.data.Origins.MANUAL)) com.optionslab.app.ira.BossTradeLog.filled("kite:${f.orderId}",
                        leg.tradingSymbol, leg.side == com.optionslab.engine.Kite.Side.BUY, live = true, entry = f.avgPrice, closing = if (cur.exit) true else null)
                    if (f.status != "COMPLETE" || f.filled < leg.quantity) {
                        val working = f.status in WORKING
                        if (working) stuck.value = StuckLeg(p, i, f.orderId, fills.toList(), f.status, part, converted = f.orderId == convertedId)
                        sending.value = Load.Failed(
                            "Leg ${i + 1} ${f.status.lowercase()}${if (f.filled > 0) " (${f.filled} of ${leg.quantity} filled)" else ""}" +
                                "${if (f.message.isNotBlank()) ": ${f.message.trimEnd().removeSuffix(".")}" else ""}. " +
                                when {
                                    working && i + 1 < p.legs.size -> "It is still working at Zerodha; the remaining legs are held until you decide below."
                                    working -> "It is still working at Zerodha; decide below."
                                    i + 1 < p.legs.size -> "The remaining legs were NOT sent."
                                    else -> ""
                                }.let { tail -> withPart(tail, i, f.filled) })
                        // 18 Oct, review: a ledger failure here never replaces what Zerodha said about the leg.
                        cur.session?.let { runCatching { Ledger.attachOrders(it, fills.map { x -> x.orderId }, null, null) } }
                        refreshLedger(); loadAccount()
                        return@launch
                    }
                }
                stuck.value = null
                // 15 Nov, review: every leg filled in full: the stops taken over for it wait while Zerodha's positions may trail the
                // fill, then come back only if the position is still held ([com.optionslab.app.data.Protections.exitFilledFor]).
                // Review (F1): with the exit's own orders, so a stop is put back only once Zerodha's order book shows them filled
                // (the stream told this app first): until then the lag guard would have no fill to count.
                // (23 Nov 2026, B6 review, seventh round: only for the contracts a leg filled on - here, before the fills are shown, and in the
                // finally whatever way the send ends; one nothing went on keeps its marks, so its stops go back as for an exit that did not go.)
                settleFilled()
                // (Fifth round: a part sent and filled - said as what went and why the rest did not, the screen left to close or plan again. Sixth
                // round: shown as what it is - the fills, with the words beside them as a success or an info alert - never a red failure.)
                // 18 Oct, review: every leg filled, so it is shown as filled now. The steps after (the ledger, the MCX watch, the
                // bracket's exits) each fail on their own and are said as "Filled, but ..." - never "Not sent", which could
                // lead Boss to send the same live orders again.
                val words = if (part.any) part.said(p.legs, p.legs.size, 0, done = true) else null
                sendNote.value = words
                sending.value = Load.Done(fills)
                words?.let { w ->
                    runCatching { com.optionslab.app.work.Alerts.post(w, if (part.cuts.values.none { it.open } && part.notSent.isEmpty())
                        com.optionslab.app.work.Alerts.Kind.SUCCESS else com.optionslab.app.work.Alerts.Kind.INFO, "Exit") }
                }
                val failed = ArrayList<String>()
                suspend fun afterFill(what: String, step: suspend () -> Unit) {
                    try { step() } catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; failed += "$what failed (${e.message})" }
                }
                // An MCX order filled (9 Oct): the watch keeps it in view through MCX's evening, and its expiry exit with it.
                if (cur.legs.any { it.exchange == com.optionslab.engine.mcx.Mcx.EXCHANGE }) afterFill("keeping the MCX order in view") {
                    com.optionslab.app.data.McxMarket.markLive()
                    runCatching { com.optionslab.app.work.Jobs.ensureWatch(ctx) }
                }
                cur.session?.let { day ->
                    val short = fills.last().avgPrice
                    val wing = if (fills.size > 1) fills.first().avgPrice else null
                    afterFill("saving the orders to the ledger") { Ledger.attachOrders(day, fills.map { it.orderId }, short, wing) }
                }
                // A square-off that left an instrument flat takes its protections and GTTs with it.
                if (cur.exit) runCatching { clearExitsOf(p.legs) }
                // A bracket rides on the same confirmation: its exits go to Zerodha now that the entry filled.
                var protectNote: String? = null
                cur.protect?.let { pr ->
                    val leg = cur.legs.single(); val f = fills.last()
                    val signed = if (leg.side == com.optionslab.engine.Kite.Side.BUY) f.filled else -f.filled
                    afterFill("placing the stop and target (set them by hand)") {
                        protectNote = com.optionslab.app.data.Protections.protectLive(leg.tradingSymbol, leg.exchange, leg.product, signed, f.avgPrice, pr.stop, pr.trail, pr.target)
                    }
                    protectNote?.let { say(it) }
                    runCatching { refreshProtections() }
                }
                refreshLedger(); loadAccount()
                val filled = "Filled: " + fills.joinToString(" · ") { "%s @ %.2f".format(it.orderId.takeLast(6), it.avgPrice) }
                val saidFills = if (failed.isEmpty()) filled else "$filled. But ${failed.joinToString("; ")}."
                // (Sixth round: when part of it could not go, the message keeps what went and why - the fills after it, never in its place.)
                if (words == null) say(saidFills) else { message.value = "$words $saidFills"; com.optionslab.app.work.Alerts.post(saidFills) }
            } catch (e: Exception) {
                // 18 Oct, review: legs that already filled are said, never hidden under "Not sent" (a resend would double them).
                val filledLegs = fills.count { it.filled > 0 }
                // (23 Nov 2026, B6 review, seventh round: an exit whose reply was lost may have gone - said so, never "Not sent".)
                if (e is ExitMaybeGone) {
                    val told = withPart((if (filledLegs > 0) "$filledLegs earlier leg${if (filledLegs == 1) "" else "s"} filled at Zerodha. " else "") + e.message, at)
                    sending.value = Load.Failed(told)
                    if (fills.isNotEmpty()) cur.session?.let { runCatching { Ledger.attachOrders(it, fills.map { x -> x.orderId }, null, null) } }
                    refreshLedger(); loadAccount()
                    return@launch
                }
                // (20 Nov 2026, audit B5: one that never left the phone is said as such - Zerodha never saw it, so it may be sent again.)
                val failWhy = if (e is com.optionslab.app.data.Broker.NotSent) "no connection to Zerodha (${e.message}); nothing reached it, so you can try again" else e.message
                // (23 Nov 2026, B6 review, fifth round, #5: an exit's refusal always ends with the Kite advice.)
                val said = if (filledLegs == 0) "Not sent: $failWhy"
                    else "Not all sent: ${e.message}. $filledLegs earlier leg${if (filledLegs == 1) "" else "s"} filled at Zerodha; check Positions before sending again."
                // (Second review: a part cut before it is said too.)
                val told = withPart(said, at)
                sending.value = Load.Failed(if (cur.exit) kiteAdvised(told) else told)
                if (fills.isNotEmpty()) cur.session?.let { runCatching { Ledger.attachOrders(it, fills.map { x -> x.orderId }, null, null) } }
                loadAccount()
            } finally {
                // (23 Nov 2026, B6 review, seventh round: the stops taken out for the contracts a leg filled on come back only once Zerodha's book
                // shows those fills, on what is still held - however the send ended. Memory only.)
                settleFilled()
                // 6 Nov: the exit is done (or refused): the arms and protections may rest stops on its contracts again. A leg still
                // working at Zerodha (a stuck leg Boss decides on) keeps them off until its hands-off runs out ([ArmLive.handsOff], 90 s at
                // most). (23 Nov 2026, B6 review, eighth round: a leg whose reply was lost is not stuck - its contract is handed back here, now;
                // its own hold is [com.optionslab.app.data.SquareOffExit.bossExitLost] and [com.optionslab.app.data.SquareOffExit.lessBossLost].)
                // (6 Nov review: only the stuck leg's own contract stays hands-off - Boss's working sale covers it; every other
                // contract, flat or never sent, is watched by its arm again at once.)
                val keep = stuck.value?.takeIf { it.plan === cur || it.plan === p }?.let { st -> st.plan.legs.getOrNull(st.index)?.let { it.exchange to it.tradingSymbol } }
                handsOn.filter { it != keep }.forEach { (ex, sym) -> com.optionslab.app.data.ArmLive.handsBack(ex, sym) }
            }
        }
    }

    /**
     * 23 Nov 2026 (B6 review, ninth round, with B6-H): [ids], resting exits the app turns into Boss's exit or cancels as his stuck exit,
     * marked the app's own - before the modify or cancel goes - in each book that may own them, so one found cancelled while the position is
     * still held is put back, never read as his cancel in Kite: the protections ([com.optionslab.app.data.Protections.noteTakenOver], only
     * their own orders - [com.optionslab.app.data.Protections.mayOwn]: no other book's order carries their hour-long mark), the arms' book,
     * the ORB / Liquidity book (each only its own stops, or every id while that book is not read yet) and the saved strategies' (which keeps
     * only its own). Memory at once; each book writes its marks off this path.
     * 24 Nov 2026 (B6-I round 6): Pine's too ([com.optionslab.app.data.PineAuto.markOwnCancels]: only its holdings' stops), so a script's stop
     * taken out for his exit is the app's to put back if his exit leaves it held - never read as gone from Zerodha.
     */
    private suspend fun markOwnExits(ids: List<String>): OwnExitMarks {
        val prot = ids.filter { com.optionslab.app.data.Protections.mayOwn(it) }
        runCatching { com.optionslab.app.data.Protections.noteTakenOver(prot) }
        val armIds = ids.filter { id -> com.optionslab.app.data.ArmLive.view.value.let { v -> !v.loaded || v.open.any { it.stopOrderId == id } } }
        runCatching { com.optionslab.app.data.ArmLive.markOwnCancels(armIds) }
        val orbIds = ids.filter { com.optionslab.app.data.OrbArms.mayOwnStop(it) }
        runCatching { com.optionslab.app.data.OrbArms.markOwnCancels(orbIds) }
        runCatching { com.optionslab.app.data.Strategies.markOwnCancels(ids) }
        val pineIds = ids.filter { com.optionslab.app.data.PineAuto.mayOwnStop(it) }
        runCatching { com.optionslab.app.data.PineAuto.markOwnCancels(pineIds) }
        return OwnExitMarks(prot, armIds, orbIds, ids, pineIds)
    }

    /** 23 Nov 2026 (B6 review, ninth round): what [markOwnExits] marked, book by book ([unmarkOwnExits] takes back only these). */
    private class OwnExitMarks(val protections: List<String>, val arms: List<String>, val orb: List<String>, val strategies: List<String>,
                               val pine: List<String> = emptyList())

    /** 23 Nov 2026 (B6 review, ninth round): [m]'s marks taken back, each in the book it was made in - a cancel Zerodha refused outright cancelled nothing of the app's. */
    private suspend fun unmarkOwnExits(m: OwnExitMarks) {
        runCatching { com.optionslab.app.data.Protections.forgetTakenOver(m.protections) }
        runCatching { com.optionslab.app.data.ArmLive.unmarkOwnCancels(m.arms) }
        runCatching { com.optionslab.app.data.OrbArms.unmarkOwnCancels(m.orb) }
        runCatching { com.optionslab.app.data.Strategies.unmarkOwnCancels(m.strategies) }
        runCatching { com.optionslab.app.data.PineAuto.unmarkOwnCancels(m.pine) }
    }

    /**
     * 23 Nov 2026 (B6 review, ninth round): [first] - the state of [id] read right after the app's cancel of it - read again briefly (about
     * 1.5 s at most) until Zerodha shows it ended ("CANCEL PENDING" may still fill); a read that fails keeps the last one.
     */
    private suspend fun untilEnded(id: String, first: com.optionslab.app.data.Broker.Fill?): com.optionslab.app.data.Broker.Fill? {
        var f = first
        var k = 0
        while (f?.status !in ORDER_ENDED && k++ < 5) {
            kotlinx.coroutines.delay(300)
            runCatching { com.optionslab.app.data.Broker.orderState(id) }.getOrNull()?.let { f = it }
        }
        return f
    }

    /**
     * 23 Nov 2026 (B6 review, ninth round, with B6-H): the stuck leg [st] cancelled from here (Cancel, or the plan closed). One that is a book's
     * resting exit turned into his LIMIT ([StuckLeg.converted]) and still working at Zerodha is the app's own cancel: marked afresh in each
     * book first ([markOwnExits]; the marks made when it was turned may have ended since, as it was seen working), so the stop it was goes
     * back while the position is held - never read as his cancel in Kite. One Zerodha shows ended already (he cancelled it in Kite, it
     * filled) is not marked; one whose state could not be read is (a cancel of his own in Kite that moment read as the app's is the lesser
     * harm than a held position left with no stop). A cancel Zerodha refuses outright takes the marks back ([unmarkOwnExits]); one that does
     * not take otherwise ends at each book's own check once it is seen working on. Throws as [com.optionslab.app.data.Broker.cancel].
     */
    private suspend fun cancelStuckOrder(st: StuckLeg) {
        val b = com.optionslab.app.data.Broker
        val marks = if (st.converted && runCatching { b.orderState(st.orderId)?.status }.getOrNull() !in ORDER_ENDED) markOwnExits(listOf(st.orderId)) else null
        try { b.cancel(st.orderId) }
        catch (e: kotlinx.coroutines.CancellationException) { throw e }
        catch (e: Exception) {
            if (marks != null && b.definite(e)) unmarkOwnExits(marks)
            throw e
        }
    }

    /** Cancel the stuck leg; the legs after it stay unsent. Called after PIN/biometric. */
    fun cancelStuck() {
        val st = stuck.value ?: return
        viewModelScope.launch(Dispatchers.IO) {
            try {
                cancelStuckOrder(st)
                val f = untilEnded(st.orderId, com.optionslab.app.data.Broker.orderState(st.orderId))
                // 6 Nov review: confirmed no longer working, the leg covers nothing: its contract's arm watches it again at once.
                // (23 Nov 2026, B6 review, ninth round: only once Zerodha shows it ended - "CANCEL PENDING" may still fill.)
                if (f?.status in ORDER_ENDED) st.plan.legs.getOrNull(st.index)?.let { com.optionslab.app.data.ArmLive.handsBack(it.exchange, it.tradingSymbol) }
                say("Leg ${st.index + 1} cancelled${f?.filled?.takeIf { it > 0 }?.let { " after $it filled - check Positions" } ?: ""}. The remaining legs were not sent.")
                stuck.value = null
            } catch (e: Exception) { say("Cancel failed: ${e.message}") }
            loadAccount()
        }
    }

    /** Re-price the stuck leg at the current best bid (sell) / offer (buy). Called after PIN/biometric. */
    fun repriceStuck() {
        val st = stuck.value ?: return
        val s = _settings.value
        viewModelScope.launch(Dispatchers.IO) {
            try {
                if (compromisedFresh()) error("this device shows signs of compromise")
                val b = com.optionslab.app.data.Broker
                val leg = st.plan.legs[st.index]
                // 18 Oct (review): in the paper-only period a stuck ENTRY is not moved to a price that fills (Cancel still works);
                // a stuck exit always is.
                if (!st.plan.exit) com.optionslab.app.data.PaperOnly.entryRefusal()?.let { error(it) }
                val key = "${leg.exchange}:${leg.tradingSymbol}"
                val q = b.quotes(listOf(key))[key] ?: error("no quote for ${leg.tradingSymbol}")
                val px = (if (leg.side == com.optionslab.engine.Kite.Side.SELL) q.bid else q.ask) ?: q.last
                val price = com.optionslab.engine.Kite.onTick(px, leg.tickSize, leg.side)
                val row = b.orders().firstOrNull { it.id == st.orderId } ?: error("the order is gone")
                if (!row.working) error("it is ${row.status.lowercase()} now")
                val probe = leg.copy(price = price)
                val why = com.optionslab.engine.Kite.refusals(probe, s.limits(), 0, st.plan.holdToSettlement, st.plan.exit)
                if (why.isNotEmpty()) error(why.joinToString("; "))
                b.modify(row, leg.quantity, "LIMIT", price, null)
                val f = b.awaitOrder(st.orderId, 15_000)
                stuck.value = st.copy(status = f.status)
                say(if (f.status == "COMPLETE") "Leg ${st.index + 1} filled at ${"%.2f".format(f.avgPrice)}. Continue to send the rest." else "Moved to ${"%.2f".format(price)}; still ${f.status.lowercase()}.")
            } catch (e: Exception) { say("Not moved: ${e.message}") }
            loadAccount()
        }
    }

    /** Send the legs after the stuck one, only once it has completely filled. Called after PIN/biometric. */
    fun continueAfterStuck() {
        val st = stuck.value ?: return
        viewModelScope.launch(Dispatchers.IO) {
            val f = runCatching { com.optionslab.app.data.Broker.orderState(st.orderId) }.getOrNull()
            val leg = st.plan.legs[st.index]
            // 23 Nov 2026 (B6 review, sixth round): when part of the exit could not go, its words stay with every answer here.
            fun withPart(t: String, filled: Int) = st.part?.takeIf { it.any }?.let { pt ->
                val words = pt.said(st.plan.legs, st.index, filled, done = false)
                "${t.trimEnd().let { if (it.endsWith(".")) it else "$it." }} $words"
            } ?: t
            if (f == null || f.status != "COMPLETE" || f.filled < leg.quantity) {
                say(withPart("Leg ${st.index + 1} is ${f?.status?.lowercase() ?: "unknown"}${f?.let { " (${it.filled} of ${leg.quantity})" } ?: ""}: the rest are sent only " +
                    "after it has completely filled.", f?.filled ?: 0))
                return@launch
            }
            val done = st.fills.dropLast(1) + f
            // Time has passed since the review: the mode, the kill switch, the account guard and
            // (for exits) the positions are checked again for the legs still to go.
            val s = _settings.value
            // 18 Oct: an exit's remaining legs still go in Paper mode (this is called after the PIN); an entry's never do.
            if ((!s.live || !s.allowRealOrders) && !st.plan.exit) { say("This is Paper mode now: the remaining legs were not sent."); return@launch }
            val rest = st.plan.legs.drop(st.index + 1)
            val again = gate(rest, st.plan.holdToSettlement, st.plan.exit)
            val why = again.flatten()
            if (why.isNotEmpty()) { say(withPart("The remaining legs were not sent: " + why.distinct().joinToString(" "), f.filled)); return@launch }
            stuck.value = null
            // 22 Oct: this check is the one that clears the remaining legs now: stamped afresh with their fingerprints (the sent legs keep theirs).
            val fresh = stamped(st.plan.copy(refusals = List(st.index + 1) { st.plan.refusals.getOrNull(it).orEmpty() } + again))
            withContext(Dispatchers.Main) { sendFrom(fresh, st.index + 1, done, checks = true, partBefore = st.part) }
        }
    }

    // ---- the strategy module ------------------------------------------------------------------

    val strategies = MutableStateFlow<List<com.optionslab.app.data.Strategies.Entry>>(emptyList())
    /** Venue order id ("paper:…", "kite:…") -> the strategy that placed it; absent means placed by hand. */
    val orderOwners = MutableStateFlow<Map<String, String>>(emptyMap())
    /** The order / position / trade row whose action popup is open, on any page. */
    val rowAction = MutableStateFlow<com.optionslab.app.ui.screens.RowTarget?>(null)
    /** Strategy id -> places its entry by itself (true) or asks (false). */
    val strategyAuto = MutableStateFlow<Map<Long, Boolean>>(emptyMap())
    /** Scheduled starts waiting for approval today: strategy id -> mode. */
    val strategyPending = MutableStateFlow<Map<Long, com.optionslab.engine.strategy.RunMode>>(emptyMap())
    val strategyLog = MutableStateFlow<List<com.optionslab.app.data.Strategies.LogLine>>(emptyList())

    /**
     * The device check, run fresh right before anything is sent: a debugger or
     * hooking framework attached after launch must still stop an order.
     */
    private fun compromisedFresh(maxAgeMs: Long = 0): Boolean {
        // Fresh: root, hooks, debugger and ADB are read now; the APK's own static findings (read when the review opened) are reused for a minute.
        val r = if (maxAgeMs == 0L) Integrity.reportForSend(ctx) else Integrity.reportWithin(ctx, maxAgeMs)
        integrity.value = r
        return Integrity.compromised(r)
    }

    fun refreshStrategies(tick: Boolean = false) {
        viewModelScope.launch(Dispatchers.IO) {
            val st = com.optionslab.app.data.Strategies
            if (tick) runCatching { st.tickAll(compromisedFresh(60_000)) }
            runCatching { orderOwners.value = st.owners() }
            runCatching { strategyAuto.value = st.automatic(); strategyPending.value = st.pending(); botStopped.value = st.stoppedToday(); botStopWhy.value = st.stoppedWhy() }
            // 30 Oct: each side's state and reason ("stopped by you 10:42", "stopped by the daily loss limit"), off the main thread.
            runCatching {
                val index = st.stoppedKept()
                botStopAt.value = index?.at
                val mcx = st.mcxStoppedKept() ?: if (com.optionslab.app.data.LossBreaker.bossStoppedToday()) com.optionslab.ira.DayStop.Kept(com.optionslab.ira.DayStop.Why.BOSS) else null
                val mcxLoss = com.optionslab.app.data.LossBreaker.mcxLossStop(index?.why)
                mcxStop.value = McxStopState(kept = mcx, loss = mcxLoss, sells = st.mcxStopSells())
            }
            runCatching { dayLockLine.value = com.optionslab.app.data.DayLockGuard.statusLine() }
            // The paper account's own day figures after charges, read only (Boss's 08 Oct wish).
            runCatching {
                val since = com.optionslab.engine.risk.PaperSince.startOf(com.optionslab.app.data.AppSettings.load().paperSince)
                val days = com.optionslab.app.data.DailyPnl.all(false).mapValues { it.value.net }
                // Honest paper (08 Oct): the line says the figures now pay the bid/ask spread, and from when.
                paperSinceLine.value = com.optionslab.engine.risk.PaperSince.line(com.optionslab.engine.risk.PaperSince.summary(days, since)) +
                    ". " + com.optionslab.engine.risk.PaperSince.spreadNote(since)
            }
            strategies.value = st.all()
            strategyLog.value = st.log()
            runCatching { com.optionslab.app.data.OrbArms.replayIfDue() }
            runCatching { orb.value = com.optionslab.app.data.OrbArms.view() }
        }
    }

    /** The ORB and ORB Fresh arms (TODO A1): state, arming and approvals. Entries follow the Paper/Live switch. */
    val orb = MutableStateFlow<com.optionslab.app.data.OrbArms.View?>(null)

    /** Arming an ORB arm starts the market watch if it should be running, so the arm is actually checked. */
    /**
     * 12 Oct (the screen stuck 3.9 s in BinderProxy.transactNative while Boss switched arms at 16:24): the watch's start
     * (a foreground-service start, a binder call into the system) is made here on the IO thread, never on the screen's -
     * [Jobs.ensureWatch] decides off the main thread itself. Likewise every start of the watch from this model.
     */
    fun armOrb(source: String, on: Boolean, automatic: Boolean, pinConfirmed: Boolean = false) = strategyDo {
        // 15 Nov: Boss's own switch on Home (Liquidity 15+5 needs no PIN of its own in Live; every other arm as before).
        val msg = com.optionslab.app.data.OrbArms.setArmed(source, on, automatic, pinConfirmed, bySwitch = true)
        if (on) Jobs.ensureWatch(ctx)
        msg
    }

    /** [pinConfirmed]: the UI took the PIN or fingerprint first (required when the app is in Live). */
    fun approveOrb(source: String, pinConfirmed: Boolean = false) = strategyDo { com.optionslab.app.data.OrbArms.approve(source, pinConfirmed) }
    fun skipOrb(source: String) = strategyDo { com.optionslab.app.data.OrbArms.skip(source) }

    /** A shadow re-armed on paper (Boss's yes) switched off again: back to recording only. */
    fun shadowOff(id: String) = strategyDo { com.optionslab.app.data.ShadowArms.disarm(id) }
    /**
     * Liquidity 15+5's size from its row (a raise was confirmed in the row's dialog first). 19 Nov 2026 (audit batch 2): [pinConfirmed],
     * the row took the PIN or fingerprint for a raise where the guard's rule asks it.
     */
    fun liquidityLots(n: Int, pinConfirmed: Boolean = false) = strategyDo { com.optionslab.app.data.OrbArms.setLiquidityLots(n, "Boss on the row", pinConfirmed) }
    /** A Liquidity 15+5 index parked on Boss's OK (9 Oct) switched back on from its row, on paper. */
    fun unparkLiquidity(index: String) = strategyDo { com.optionslab.app.data.OrbArms.unparkLiquidity(index) }
    /** Liquidity BANKNIFTY's live entries re-enabled after its stop rule (12 Oct): only with Boss's PIN, asked on the row first. */
    fun reenableLiquidityLive(pinConfirmed: Boolean) = strategyDo { com.optionslab.app.data.OrbArms.reenableLiquidityLive(pinConfirmed) }
    /** 15 Nov: Liquidity's self-review park to paper lifted from its row: only with Boss's PIN, asked on the row first. */
    fun liftLiquidityPark(pinConfirmed: Boolean) = strategyDo { com.optionslab.app.data.OrbArms.liftLiquidityPark(pinConfirmed) }
    /** Boss's tick on the go-live checklist: he watched the first live trade. */
    fun liquidityWatched(on: Boolean) = strategyDo { com.optionslab.app.data.OrbArms.setFirstLiveWatched(on); null }
    /** Liquidity BANKNIFTY unfrozen (or frozen again) for its paper test, from the Strategy lab card. */
    fun liquidityFreeze(unfrozen: Boolean) = strategyDo { com.optionslab.app.data.LiquidityTest.setUnfrozen(unfrozen) }
    /** Boss's own Rs 500 give-back trail on the Liquidity paper books (R19b failed: his choice), from the Strategy lab card. */
    fun liquidityTrail(on: Boolean) = strategyDo { com.optionslab.app.data.LiquidityTest.setTrail(on) }
    /** 22 Oct: Boss's own breakeven at +10% on the Liquidity paper books (the Strategy lab card's switch). */
    fun liquidityBreakeven(on: Boolean) = strategyDo { com.optionslab.app.data.LiquidityTest.setBreakeven(on) }
    /** 20 Oct, enhancement round 1: Boss's Liquidity no-twin switch (paper only; logged in the change timeline). */
    fun liquidityNoTwin(on: Boolean) = strategyDo { com.optionslab.app.data.LiquidityTest.setNoTwin(on) }

    private fun strategyDo(block: suspend () -> String?) {
        viewModelScope.launch(Dispatchers.IO) {
            try { block()?.let { say(it) } } catch (e: Exception) { say(e.message ?: "failed") }
            refreshStrategies()
        }
    }

    /** [automatic]: entries go out by themselves at the start time; false waits for approval. */
    fun armStrategy(id: Long, on: Boolean, automatic: Boolean = true) = strategyDo {
        val s = _settings.value
        if (on && s.live && automatic && !s.allowRealOrders) return@strategyDo "Switch to Live with the badge at the top before arming a strategy to trade live automatically."
        com.optionslab.app.data.Strategies.setArmed(id, on,
            if (s.live) com.optionslab.engine.strategy.RunMode.LIVE else com.optionslab.engine.strategy.RunMode.SANDBOX, automatic)
    }

    /** Approve a scheduled start that is waiting (a live one is PIN- or fingerprint-confirmed by the screen). */
    fun approveStrategy(id: Long) = strategyDo {
        val msg = com.optionslab.app.data.Strategies.approve(id, compromisedFresh())
        if (com.optionslab.app.data.Strategies.anyRunning()) Jobs.start(ctx, Jobs.Kind.LIVE)
        msg
    }

    /** The bot stopped for today (TODO A3). */
    val botStopped = MutableStateFlow(false)
    /** Why it was stopped for today (by Boss, the daily loss limit, the tile), said on Home's bar; null when it is not. */
    val botStopWhy = MutableStateFlow<com.optionslab.ira.DayStop.Why?>(null)
    /** The account day lock's line when reached today (08 Oct, [com.optionslab.app.data.DayLockGuard]); null when not. */
    val dayLockLine = MutableStateFlow<String?>(null)
    /** Home's paper running total since the Settings start date ("Paper since 1 Oct: +Rs 5,490 net over 5 days (avg ...)"). */
    val paperSinceLine = MutableStateFlow<String?>(null)

    /** 30 Oct: the main button stops the INDEX side only (NSE and BSE; every NSE arm). The MCX bots keep trading. */
    fun stopBotForToday(stopRunning: Boolean) = strategyDo {
        com.optionslab.app.data.Strategies.stopForToday(stopRunning, compromisedFresh())
    }

    /** 19 Nov 2026 (audit batch 2): [pinConfirmed], Home took the PIN first (asked in Live with a PIN set). */
    fun startBotAgain(pinConfirmed: Boolean = false) = strategyDo { com.optionslab.app.data.Strategies.startAgain(pinConfirmed = pinConfirmed) }

    /**
     * 19 Nov 2026 (Boss's choice): [limit] loosened from [old] to [new] in Account guard or Bot settings, after Boss's PIN
     * ([pinVerified]): today's stop that limit made is lifted when it may be ([com.optionslab.app.data.LossBreaker.liftForLoosened]),
     * once the settings change queued just before has been written (so the next look reads the new limit).
     */
    fun liftLossStop(limit: com.optionslab.app.data.LossBreaker.Limit, old: Double, new: Double, pinVerified: Boolean) {
        viewModelScope.launch(start = kotlinx.coroutines.CoroutineStart.UNDISPATCHED) {
            settingsWriter.lock(); settingsWriter.unlock()
            val r = withContext(Dispatchers.IO) {
                runCatching { com.optionslab.app.data.LossBreaker.liftForLoosened(limit, old, new, pinVerified) }.getOrDefault(com.optionslab.app.data.LossBreaker.Lift.FAILED)
            }
            runCatching {
                when (r) {
                    com.optionslab.app.data.LossBreaker.Lift.LIFTED -> com.optionslab.app.work.Alerts.success(r.say(limit, new))
                    com.optionslab.app.data.LossBreaker.Lift.NO_STOP -> Unit
                    else -> com.optionslab.app.work.Alerts.error(r.say(limit, new))
                }
            }
        }
    }

    /** The index side's stop time today ("10:42"), when known; null when it is not stopped. */
    val botStopAt = MutableStateFlow<String?>(null)

    /**
     * 30 Oct (Boss: "Make stop bot different for index and comodities"): the commodity side as read: its own stop ([kept]), whether a
     * loss stop holds on it ([loss]: never lifted today), whether its stop sells what the MCX arms hold.
     */
    data class McxStopState(val kept: com.optionslab.ira.DayStop.Kept? = null, val loss: Boolean = false, val sells: Boolean = false) {
        val stopped: Boolean get() = kept != null || loss
    }
    val mcxStop = MutableStateFlow(McxStopState())

    /** "Stop commodities" on the MCX card: no new MCX entries today; [sell]: the MCX arms sell what they hold through their own exits. */
    fun stopCommodities(sell: Boolean) = strategyDo { com.optionslab.app.data.Strategies.stopCommodities(sell) }

    /** The MCX card's "Start again": never lifts a loss-limit stop. 22 Nov 2026 (B6 review): [pinConfirmed], the card took the PIN (in Live). */
    fun startCommoditiesAgain(pinConfirmed: Boolean = false) = strategyDo { com.optionslab.app.data.Strategies.startCommoditiesAgain(pinConfirmed = pinConfirmed) }

    fun skipStrategy(id: Long) = strategyDo { com.optionslab.app.data.Strategies.skip(id); "Skipped for today." }

    fun importStrategies(text: String) {
        viewModelScope.launch(Dispatchers.IO) {
            say(com.optionslab.app.data.Strategies.importJson(text))
            refreshStrategies()
        }
    }

    /** Returns through [onResult] the validator's message, or null when saved. */
    fun saveStrategy(def: com.optionslab.engine.strategy.StrategyDef, onResult: (String?) -> Unit) {
        viewModelScope.launch(Dispatchers.IO) {
            val err = com.optionslab.app.data.Strategies.save(def)
            withContext(Dispatchers.Main) { onResult(err) }
            refreshStrategies()
        }
    }

    fun deleteStrategy(id: Long) = strategyDo { com.optionslab.app.data.Strategies.delete(id) ?: "Deleted." }
    fun setStrategyLive(id: Long, on: Boolean) = strategyDo { com.optionslab.app.data.Strategies.setLiveEnabled(id, on); null }

    /** Paper start, or a LIVE start after the UI's PIN/fingerprint check. */
    fun startStrategy(id: Long, live: Boolean) = strategyDo {
        val s = _settings.value
        if (live && (!s.live || !s.allowRealOrders)) return@strategyDo "A live run needs Live mode: switch with the badge at the top."
        val msg = com.optionslab.app.data.Strategies.start(id, if (live) com.optionslab.engine.strategy.RunMode.LIVE else com.optionslab.engine.strategy.RunMode.SANDBOX,
            "manual", confirmedByOwner = live, compromised = compromisedFresh())
        // A run's stops are only checked while something polls it: keep the watch running.
        if (com.optionslab.app.data.Strategies.anyRunning()) Jobs.start(ctx, Jobs.Kind.LIVE)
        msg
    }

    fun stopStrategy(id: Long) = strategyDo { com.optionslab.app.data.Strategies.stop(id, "manual", compromisedFresh()) }
    fun closeStrategyLeg(id: Long, legId: Int) = strategyDo { com.optionslab.app.data.Strategies.closeLeg(id, legId, compromisedFresh()) }

    // ---- portfolio and SIP backtesters -----------------------------------------------------

    data class PortfolioView(val result: com.optionslab.engine.portfolio.PortfolioResult, val sources: Set<String>)
    data class SipView(val result: com.optionslab.engine.portfolio.SipResult, val sources: Set<String>)
    data class AnalyzerView(val result: com.optionslab.engine.portfolio.AnalyzerResult, val sources: Set<String>)

    val portfolio = MutableStateFlow<Load<PortfolioView>>(Load.Idle)
    val sip = MutableStateFlow<Load<SipView>>(Load.Idle)
    val analyzer = MutableStateFlow<Load<AnalyzerView>>(Load.Idle)

    private fun failure(e: Exception) = when (e) {
        is com.optionslab.engine.portfolio.PortfolioException -> e.message ?: "refused"
        is com.optionslab.app.data.Net.Offline -> "No connection for price history."
        else -> e.message ?: "failed"
    }

    fun runPortfolio(holdings: List<com.optionslab.engine.portfolio.Holding>, start: LocalDate, end: LocalDate, benchmark: String?,
                     rebalance: String, capital: Double) {
        portfolio.value = Load.Busy("Reading price history")
        viewModelScope.launch(Dispatchers.IO) {
            portfolio.value = try {
                val h = com.optionslab.app.data.History.load(holdings.map { it.symbol.trim().uppercase() to it.exchange }, benchmark, start, end) {
                    portfolio.value = Load.Busy(it)
                }
                portfolio.value = Load.Busy("Backtesting ${holdings.size} holdings")
                val req = com.optionslab.engine.portfolio.PortfolioRequest(holdings, start, end, benchmark = benchmark, rebalance = rebalance,
                    initialCapital = capital, source = "api")
                Load.Done(PortfolioView(com.optionslab.engine.portfolio.PortfolioBacktest.run(req, h.bars), h.sources))
            } catch (e: Exception) { Load.Failed(failure(e)) }
        }
    }

    fun runSip(symbol: String, exchange: String, start: LocalDate, end: LocalDate, amount: Double, frequency: String, day: Int,
               stepUp: Double, benchmark: String?) {
        sip.value = Load.Busy("Reading price history")
        viewModelScope.launch(Dispatchers.IO) {
            sip.value = try {
                val sym = symbol.trim().uppercase()
                val h = com.optionslab.app.data.History.load(listOf(sym to exchange), benchmark, start, end) { sip.value = Load.Busy(it) }
                sip.value = Load.Busy("Running the SIP")
                val req = com.optionslab.engine.portfolio.SipRequest(sym, exchange, start, end, amount, frequency, day, stepUp, benchmark = benchmark)
                Load.Done(SipView(com.optionslab.engine.portfolio.SipBacktest.run(req, h.bars), h.sources))
            } catch (e: Exception) { Load.Failed(failure(e)) }
        }
    }

    /** IraAlgo's Portfolio Analyzer on your Zerodha holdings: today's weights, backtested over the last year. */
    fun analyzeHoldings() {
        analyzer.value = Load.Busy("Reading your holdings")
        viewModelScope.launch(Dispatchers.IO) {
            analyzer.value = try {
                val b = com.optionslab.app.data.Broker
                if (!b.loggedIn) error("Log in to Zerodha to analyse your holdings.")
                val held = b.holdings()
                if (held.isEmpty()) error("No delivery holdings on Zerodha.")
                val rows = held.map { mapOf("symbol" to it.symbol, "exchange" to it.exchange, "quantity" to (it.qty + it.t1).toDouble(),
                    "average_price" to it.avg, "last_price" to it.last, "pnl" to it.pnl, "product" to it.product) }
                val today = Market.today()
                val tradable = held.filter { it.exchange == "NSE" || it.exchange == "BSE" }.map { it.symbol to it.exchange }
                val h = com.optionslab.app.data.History.load(tradable, "NIFTY", today.minusDays(365), today) { analyzer.value = Load.Busy(it) }
                analyzer.value = Load.Busy("Analysing ${held.size} holdings")
                Load.Done(AnalyzerView(com.optionslab.engine.portfolio.PortfolioAnalyzer.analyze(rows, h.bars, today), h.sources))
            } catch (e: Exception) { Load.Failed(failure(e)) }
        }
    }

    // ---- options tools --------------------------------------------------------------------

    val tools = MutableStateFlow<Load<com.optionslab.engine.options.ChainSnapshot>>(Load.Idle)
    val toolsSource = MutableStateFlow("")

    /** Price the nearest-expiry chain (Zerodha in LIVE, Upstox in SANDBOX) and run every chain screen on it. */
    private var toolsJob: Job? = null

    /** The last chain per underlying, shown at once while a fresh one is priced behind it. */
    private val toolsCache = java.util.concurrent.ConcurrentHashMap<String, Pair<com.optionslab.engine.options.ChainSnapshot, String>>()

    /** [reuseRecent]: a chain this process read under 5 minutes ago is shown instead of pricing it again (app start only). */
    fun loadTools(underlying: String, quiet: Boolean = false, reuseRecent: Boolean = false) {
        val cached = toolsCache[underlying]
        if (cached != null) { tools.value = Load.Done(cached.first); toolsSource.value = cached.second + " · refreshing" }
        else if (!quiet || tools.value !is Load.Done) tools.value = Load.Busy("Pricing the $underlying chain")
        // A newer request (e.g. NIFTY -> BANKNIFTY) replaces the older one, so a slow
        // NIFTY answer can never land under the BANKNIFTY heading.
        toolsJob?.cancel()
        toolsJob = viewModelScope.launch(Dispatchers.IO) {
            tools.value = try {
                if (_settings.value.live && !com.optionslab.app.data.Broker.loggedIn) error("LIVE mode: log in to Zerodha for today to price the chain.")
                // Battery (round 7): at app start, a chain read in the last 5 minutes (Jarvis's pass, a question) is not priced again.
                val lc = (if (reuseRecent) Market.recentChain(underlying, 12) else null) ?: Market.liveChain(underlying, near = 12)
                val symbols = lc.contracts.associate { (it.strike to it.right) to it.tradingSymbol }
                val rows = com.optionslab.app.data.OiBaseline.apply(com.optionslab.engine.options.ChainSnapshot.rowsFrom(lc.series, symbols, lc.lotSize))
                val source = lc.source + (lc.pricedAt?.let { " · %02d:%02d".format(it / 60, it % 60) } ?: "")
                toolsSource.value = source
                val snap = com.optionslab.engine.options.ChainSnapshot.of(underlying, lc.expiry, lc.spot, lc.lotSize, rows, Market.now())
                toolsCache[underlying] = snap to source
                // The gamma regime from this same chain (at most every 5 minutes; display and the shadow log only).
                runCatching { com.optionslab.app.data.GammaLive.offer(snap) }
                Load.Done(snap)
            } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) {
                // A failed refresh keeps the last good chain on screen, saying why it is not fresh.
                if (cached != null) { toolsSource.value = cached.second + " · not refreshed: ${e.message}"; Load.Done(cached.first) }
                else Load.Failed(e.message ?: "could not price the chain")
            }
        }
    }

    /** The straddle / strangle tracker: a call and a put of one expiry, as one combined premium. */
    data class StraddleView(
        val minutes: List<Int>, val combined: List<Double>, val ceNow: Double, val peNow: Double,
        val open: Double, val high: Double, val low: Double, val heldPnl: Double?, val heldWhere: String?, val streamed: Boolean,
    ) { val now: Double get() = ceNow + peNow }

    suspend fun straddle(underlying: String, expiry: LocalDate, ceStrike: Double, peStrike: Double): StraddleView = withContext(Dispatchers.IO) {
        val list = Market.contracts().filter { it.underlying == underlying && it.expiry == expiry }
        val ce = list.firstOrNull { it.strike == ceStrike && it.right == com.optionslab.engine.Right.CE } ?: error("${com.optionslab.engine.fmtG(ceStrike)} CE is not listed")
        val pe = list.firstOrNull { it.strike == peStrike && it.right == com.optionslab.engine.Right.PE } ?: error("${com.optionslab.engine.fmtG(peStrike)} PE is not listed")
        val today = Market.today()
        val ceBars = async { com.optionslab.app.data.Net.intraday(ce.instrumentKey).filter { it.istDate == today }.associate { it.istMinute to it.close } }
        val peBars = async { com.optionslab.app.data.Net.intraday(pe.instrumentKey).filter { it.istDate == today }.associate { it.istMinute to it.close } }
        val cm = ceBars.await(); val pm = peBars.await()
        // Minute by minute, each side carried forward over a minute it did not trade.
        val minutes = (cm.keys + pm.keys).toSortedSet().toList()
        var lc: Double? = null; var lp: Double? = null
        val combined = ArrayList<Double>(); val mins = ArrayList<Int>()
        for (m in minutes) {
            cm[m]?.let { lc = it }; pm[m]?.let { lp = it }
            val c = lc; val q = lp
            if (c != null && q != null) { mins += m; combined += c + q }
        }
        var ceNow = lc ?: 0.0; var peNow = lp ?: 0.0
        // Live mode with the stream up: the latest trades, not the last minute's close.
        var streamed = false
        val b = com.optionslab.app.data.Broker
        if (_settings.value.live && b.loggedIn) b.cachedInstruments()?.let { ins ->
            val tc = b.find(ins, underlying, expiry, ceStrike, com.optionslab.engine.Right.CE)
            val tp = b.find(ins, underlying, expiry, peStrike, com.optionslab.engine.Right.PE)
            com.optionslab.app.data.KiteStream.touch(listOfNotNull(tc?.token, tp?.token))
            val xc = tc?.let { com.optionslab.app.data.KiteStream.tick(it.token) }; val xp = tp?.let { com.optionslab.app.data.KiteStream.tick(it.token) }
            if (xc != null && xp != null) {
                ceNow = xc.last; peNow = xp.last; streamed = true
                if (combined.isNotEmpty()) combined[combined.size - 1] = ceNow + peNow
            }
            // The pair's P&L when both legs are held at Zerodha.
            val held = livePositions.value.filter { it.qty != 0 && (it.symbol == tc?.tradingSymbol || it.symbol == tp?.tradingSymbol) }
            if (held.size == 2) return@withContext StraddleView(mins, combined, ceNow, peNow, combined.firstOrNull() ?: 0.0, combined.maxOrNull() ?: 0.0,
                combined.minOrNull() ?: 0.0, held.sumOf { com.optionslab.app.data.KiteStream.live(it).pnl }, "Zerodha", streamed)
        }
        // ...or on the paper account.
        val ps = runCatching { com.optionslab.app.data.Paper.snapshot() }.getOrNull()?.positions?.positions.orEmpty()
            .filter { it.quantity != 0 && (it.symbol == com.optionslab.app.data.Paper.symbolOf(ce) || it.symbol == com.optionslab.app.data.Paper.symbolOf(pe)) }
        StraddleView(mins, combined, ceNow, peNow, combined.firstOrNull() ?: 0.0, combined.maxOrNull() ?: 0.0, combined.minOrNull() ?: 0.0,
            if (ps.size == 2) ps.sumOf { it.pnl } else null, if (ps.size == 2) "Paper" else null, streamed)
    }

    /**
     * A strategy's legs as Zerodha orders for review. Buys go first so every
     * short is covered by its wing before it is sold.
     */
    fun planBasket(title: String, underlying: String, expiry: LocalDate, legs: List<com.optionslab.engine.options.StrategyLeg>,
                   area: String = "Strategy builder", direct: Boolean = false) {
        val g = startPlan(direct)
        plan.value = Load.Busy("Looking up the contracts on Zerodha"); prewarm(entry = true)
        viewModelScope.launch(Dispatchers.IO) {
            publish(g, try {
                val b = com.optionslab.app.data.Broker
                val ins = b.instruments()
                val found = legs.filter { it.active && it.strike != null && it.optionType != null }.map { l ->
                    val right = if (l.optionType == com.optionslab.engine.options.OptionType.CE) com.optionslab.engine.Right.CE else com.optionslab.engine.Right.PE
                    val i = b.find(ins, underlying, expiry, l.strike!!, right) ?: error("${com.optionslab.engine.fmtG(l.strike!!)} $right is not listed on Zerodha")
                    l to i
                }
                val q = b.quotes(found.map { "NFO:${it.second.tradingSymbol}" })
                val product = _settings.value.orderProduct
                val orders = found.sortedBy { if (it.first.side == com.optionslab.engine.options.Side.BUY) 0 else 1 }.map { (l, i) ->
                    val side = if (l.side == com.optionslab.engine.options.Side.BUY) com.optionslab.engine.Kite.Side.BUY else com.optionslab.engine.Kite.Side.SELL
                    val qt = q["NFO:${i.tradingSymbol}"]
                    val px = (if (side == com.optionslab.engine.Kite.Side.SELL) qt?.bid else qt?.ask) ?: qt?.last ?: l.price
                    com.optionslab.engine.Kite.Order(i.tradingSymbol, side, l.lots * i.lotSize, i.lotSize, product, "LIMIT",
                        com.optionslab.engine.Kite.onTick(px, i.tickSize, side), i.tickSize)
                }
                Load.Done(withMargin(OrderPlan(title, null, orders, q, gate(orders, false), false, source = com.optionslab.app.data.Origins.manual(area))))
            } catch (x: Exception) { Load.Failed(x.message ?: "could not prepare the basket") })
        }
    }

    /** The same legs as paper MARKET orders (sandbox), buys first. */
    fun paperBasket(underlying: String, expiry: LocalDate, legs: List<com.optionslab.engine.options.StrategyLeg>, area: String = "Strategy builder") = paperDo {
        var last = com.optionslab.app.data.Paper.Result(false, "no legs", emptyList())
        val tradable = legs.filter { it.active && it.strike != null && it.optionType != null }
        // Paper is practice: the owner's own paper orders are never refused by the account guard (it guards Zerodha).
        for (l in tradable.sortedBy { if (it.side == com.optionslab.engine.options.Side.BUY) 0 else 1 }) {
            val right = if (l.optionType == com.optionslab.engine.options.OptionType.CE) com.optionslab.engine.Right.CE else com.optionslab.engine.Right.PE
            val c = com.optionslab.app.data.Paper.contractFor(underlying, expiry, l.strike!!, right) ?: error("${com.optionslab.engine.fmtG(l.strike!!)} $right is not listed")
            last = com.optionslab.app.data.Paper.place(c, l.side.name, l.lots, "MARKET", "NRML", null, null)
            last.orderId?.let { com.optionslab.app.data.Strategies.tagOwner("paper:$it", com.optionslab.app.data.Origins.manual(area)) }
            if (!last.ok) return@paperDo com.optionslab.app.data.Paper.Result(false, "Stopped at ${c.symbol}: ${last.message}", last.events)
        }
        last.copy(message = "Paper basket placed: ${tradable.size} legs")
    }

    // ---- the sandbox paper account ------------------------------------------------------

    val paper = MutableStateFlow<Load<com.optionslab.app.data.Paper.Snapshot>>(Load.Idle)

    /**
     * Today's minute candles for one option contract, for the chain's price
     * chart: from Zerodha in LIVE mode (logged in), else Upstox's public feed.
     */
    suspend fun optionIntraday(underlying: String, expiry: LocalDate, strike: Double, right: com.optionslab.engine.Right): List<com.optionslab.engine.Upstox.Bar> =
        withContext(Dispatchers.IO) {
            val b = com.optionslab.app.data.Broker
            // MCX (9 Oct): Zerodha's minute candles over MCX's day (09:00 to the close) in Live mode, else Upstox's.
            if (com.optionslab.engine.mcx.Mcx.isMcxName(underlying)) {
                val mcx = com.optionslab.app.data.McxMarket
                val c = mcx.find(underlying, expiry, strike, right.takeIf { it != com.optionslab.engine.Right.IX })
                    ?: mcx.contracts().firstOrNull { it.name == underlying && it.expiry == expiry && it.strike == strike && it.right == right }
                    ?: error("that MCX contract is not listed")
                return@withContext if (_settings.value.live && b.loggedIn && c.token > 0) b.minuteBars(c.token, Market.today(), "09:00:00", "23:59:00")
                    else com.optionslab.app.data.Net.intraday(c.upstoxKey).filter { it.istDate == Market.today() }
            }
            if (_settings.value.live && b.loggedIn) {
                val ins = b.find(b.instruments(), underlying, expiry, strike, right) ?: error("that contract is not listed")
                b.minuteBars(ins.token, Market.today())
            } else {
                val c = Market.contracts().firstOrNull { it.underlying == underlying && it.expiry == expiry && it.strike == strike && it.right == right }
                    ?: error("that contract is not in the contract list")
                com.optionslab.app.data.Net.intraday(c.instrumentKey).filter { it.istDate == Market.today() }
            }
        }

    /** The Commodities page (9 Oct): every commodity's near and next future with its price; read when the page asks. */
    val commodities = MutableStateFlow<Load<List<com.optionslab.app.data.McxMarket.Quote>>>(Load.Idle)
    private var commoditiesJob: kotlinx.coroutines.Job? = null

    fun loadCommodities(quiet: Boolean = false) {
        if (!quiet || commodities.value !is Load.Done) commodities.value = Load.Busy("Reading MCX prices")
        commoditiesJob?.cancel()
        commoditiesJob = viewModelScope.launch(Dispatchers.IO) {
            commodities.value = try {
                if (_settings.value.live && !com.optionslab.app.data.Broker.loggedIn) error("LIVE mode: log in to Zerodha for today to read MCX prices.")
                val mcx = com.optionslab.app.data.McxMarket
                val list = mcx.nearFutures(mcx.contracts())
                runCatching { mcx.refreshMargins() }
                val q = mcx.quotes(list)
                Load.Done(list.mapNotNull { q[it.tradingSymbol] })
            } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) {
                // A failed quiet refresh keeps the prices on screen; otherwise it says why.
                commodities.value.takeIf { quiet && it is Load.Done } ?: Load.Failed(e.message ?: "could not read MCX prices")
            }
        }
    }

    /** BANKNIFTY daily closes for the Home chart (a year), read once a day; Zerodha in LIVE mode, else public candles. */
    val bankNiftyDaily = MutableStateFlow<List<Pair<LocalDate, Double>>>(emptyList())
    private var bankNiftyDay: LocalDate? = null

    fun loadBankNiftyDaily() {
        val today = Market.today()
        if (bankNiftyDay == today && bankNiftyDaily.value.isNotEmpty()) return
        bankNiftyDay = today
        viewModelScope.launch(Dispatchers.IO) {
            val from = today.minusDays(400)
            val b = com.optionslab.app.data.Broker
            val bars = (if (_settings.value.live && b.loggedIn)
                runCatching { b.indexToken("BANKNIFTY")?.let { b.dailyBars(it, from, today) } }.getOrNull() else null)
                ?: runCatching { com.optionslab.app.data.Net.daily(com.optionslab.engine.Upstox.INDEX_KEYS.getValue("BANKNIFTY"), from, today) }.getOrNull()
            if (bars.isNullOrEmpty()) { bankNiftyDay = null; return@launch }
            bankNiftyDaily.value = bars.map { it.istDate to it.close }
        }
    }

    /** Today's paper P&L for the calendar, on days the account did anything. */
    private fun recordPaperDay(snap: com.optionslab.app.data.Paper.Snapshot) = runCatching {
        val open = snap.positions.positions.any { it.quantity != 0 }
        val pnl = snap.dayPnl
        // Speed, round 5: bumped only when the day's figure changed (every 2 s on the stream it re-read every book).
        // The calendar's bump comes from DailyPnl.changes (see pnlDays).
        // Kept as always (after charges), with the day's charges beside it: the calendar shows it before charges.
        if (snap.trades.isNotEmpty() || open || pnl != 0.0) com.optionslab.app.data.DailyPnl.record(false, pnl, snap.trades.size, snap.dayCharges)
    }

    /**
     * Bumped whenever a day's figure is recorded, so an open P&L calendar redraws. Review (speed 5): driven by
     * [com.optionslab.app.data.DailyPnl.changes], so a figure the market watch (or anything else) recorded redraws it too,
     * not only the ones this model recorded itself.
     */
    val pnlDays = MutableStateFlow(0)

    init {
        // Declared after pnlDays, so it is set before the collector (which may start at once) touches it.
        viewModelScope.launch(Dispatchers.Default) {
            var firstChange = true
            com.optionslab.app.data.DailyPnl.changes.collect { if (firstChange) firstChange = false else pnlDays.update { n -> n + 1 } }
        }
    }

    private val paperLoading = java.util.concurrent.atomic.AtomicBoolean(false)
    /** A reload asked for while one was running: done right after it, so the book after an order is never missed. */
    private val paperAgain = java.util.concurrent.atomic.AtomicBoolean(false)

    /**
     * How often an open paper page re-prices: every 2 s while Zerodha's stream is live (the prices are in memory,
     * so nothing is fetched), 10 s on the public feed in market hours, 5 min when closed.
     */
    fun paperRefreshMs(): Long = when {
        com.optionslab.app.data.KiteStream.status.value == com.optionslab.app.data.KiteStream.Status.LIVE -> 2_000
        Market.isOpen() -> 10_000
        else -> 300_000
    }

    /**
     * Round 2 (Boss: "everything live"): an open paper page waits for the next price on Zerodha's stream (the stream's
     * version moves at most every 250 ms) when the stream is live, else [paperRefreshMs] - the fallback for prices the
     * stream does not carry or when it is down. Returns true when a tick woke it (the light re-mark is enough).
     */
    suspend fun paperWait(): Boolean {
        val st = com.optionslab.app.data.KiteStream
        val ms = paperRefreshMs()
        // Only when every paper holding streams (else a tick-paced re-mark would read the candle feed): read off the screen's thread.
        val covered = st.status.value == com.optionslab.app.data.KiteStream.Status.LIVE && kotlinx.coroutines.withContext(Dispatchers.IO) {
            runCatching { com.optionslab.app.data.Paper.streamCover().covered }.getOrDefault(false)
        }
        if (!covered) { kotlinx.coroutines.delay(ms); return false }
        val seen = st.version.value
        return kotlinx.coroutines.withTimeoutOrNull(ms) { st.version.first { it != seen } } != null
    }

    fun loadPaper(quiet: Boolean = false, light: Boolean = false) {
        // A quiet refresh while the last one is still running is not started beside it (the fast re-pricing never
        // piles up); it runs once as soon as that one ends, so what an order just changed is always read.
        if (quiet && paper.value is Load.Done) {
            // Flag first, then try: a load ending in between either sees the flag or leaves the way free.
            paperAgain.set(true)
            if (!paperLoading.compareAndSet(false, true)) return
            paperAgain.set(false)
        } else paperLoading.set(true)
        if (!quiet || paper.value !is Load.Done) paper.value = Load.Busy("Opening the paper account")
        viewModelScope.launch(Dispatchers.IO) {
          try {
            paper.value = try {
                // With a Zerodha session the paper account is priced from its live stream.
                runCatching { com.optionslab.app.data.KiteStream.ensure() }
                runCatching { com.optionslab.app.data.Paper.tick() }
                // [light]: a re-mark woken by a stream tick (up to four a second): the paper book only; the stops' own check
                // and the owners' labels keep their every-2-seconds pace (never a Zerodha read per tick).
                if (!light) {
                    runCatching { com.optionslab.app.data.Protections.tick(); protections.value = com.optionslab.app.data.Protections.active() }
                    runCatching { orderOwners.value = com.optionslab.app.data.Strategies.owners() }
                }
                val snap = com.optionslab.app.data.Paper.snapshot()
                recordPaperDay(snap)
                runCatching { com.optionslab.app.widget.OpenWidget.fromPaper(ctx, snap) }
                Load.Done(snap)
            } catch (e: Exception) { Load.Failed(e.message ?: "could not read the paper account") }
          } finally {
              paperLoading.set(false)
              if (paperAgain.getAndSet(false)) loadPaper(quiet = true)
          }
        }
    }

    /**
     * [inHoursOnly]: a new order, a close or a change is refused outside market hours, as at the exchange
     * (the paper account would otherwise fill it at the last close). Cancelling a working order is always allowed.
     */
    private fun paperDo(inHoursOnly: Boolean = true, mcx: Boolean = false, action: suspend () -> com.optionslab.app.data.Paper.Result) {
        // An MCX order by MCX's own hours (9 Oct: to 23:30, 23:55 in US winter; its own holidays); NSE's exactly as before.
        if (inHoursOnly && mcx && !com.optionslab.app.data.McxMarket.acceptsOrders()) {
            com.optionslab.app.work.Alerts.error(com.optionslab.app.data.McxMarket.CLOSED_FOR_ORDERS); message.value = com.optionslab.app.data.McxMarket.CLOSED_FOR_ORDERS; return
        }
        if (inHoursOnly && !mcx && !Market.acceptsOrders()) { com.optionslab.app.work.Alerts.error(Market.CLOSED_FOR_ORDERS); message.value = Market.CLOSED_FOR_ORDERS; return }
        viewModelScope.launch(Dispatchers.IO) {
            try { say(action().message) } catch (e: Exception) { say("Paper order failed: ${e.message}") }
            loadPaper(quiet = true)
        }
    }

    fun paperPlace(underlying: String, expiry: LocalDate, strike: Double, right: com.optionslab.engine.Right, action: String, lots: Int,
                   priceType: String, product: String, price: Double?, trigger: Double?, protect: ProtectSpec? = null,
                   area: String = "Order form") = paperDo(mcx = com.optionslab.engine.mcx.Mcx.isMcxName(underlying)) {
        val c = com.optionslab.app.data.Paper.contractFor(underlying, expiry, strike, right)
            ?: error("$underlying ${expiry} ${com.optionslab.engine.fmtG(strike)} $right is not listed")
        paperPlaceChecked(c, action, lots, priceType, product, price, trigger, protect, area)
    }

    /**
     * An MCX contract on paper (9 Oct; the Commodities page's futures, an MCX chain's options): MCX's hours, its expiry
     * refusals ([com.optionslab.app.data.McxGuard.entryRefusal]), then exactly as any paper order.
     */
    fun paperPlaceMcx(m: com.optionslab.engine.mcx.McxContract, action: String, lots: Int, priceType: String, product: String, price: Double?,
                      protect: ProtectSpec? = null, area: String = "Commodities") = paperDo(mcx = true) {
        paperPlaceChecked(com.optionslab.app.data.McxMarket.paperContract(m), action, lots, priceType, product, price, null, protect, area)
    }

    private suspend fun paperPlaceChecked(c: com.optionslab.app.data.Paper.Contract, action: String, lots: Int, priceType: String, product: String,
                                          price: Double?, trigger: Double?, protect: ProtectSpec?, area: String): com.optionslab.app.data.Paper.Result {
        if (c.isMcx) {
            val held = com.optionslab.app.data.Paper.state.positions.filter { it.symbol == c.symbol }.sumOf { it.quantity }
            val opens = if (action.equals("BUY", true)) held >= 0 else held <= 0
            if (opens) com.optionslab.app.data.McxGuard.entryRefusal(c, action.equals("BUY", true))?.let { return com.optionslab.app.data.Paper.Result(false, it, emptyList()) }
        }
        // Paper is practice: the owner's own paper orders are never refused by the account guard, the kill switch
        // included (it guards Zerodha orders and halts the bots). The one price read serves the fill.
        val quote = runCatching { com.optionslab.app.data.Paper.quote(c) }.getOrNull()
        val source = com.optionslab.app.data.Origins.manual(area)
        // 22 Oct: the paper order's own verdict (nothing refuses a paper order, so it passes), stamped with its fingerprint: the
        // paper book refuses it if what it places differs from this ([com.optionslab.app.data.OrderVerdicts]).
        val v = com.optionslab.app.data.OrderVerdicts.cleared(com.optionslab.app.data.OrderVerdicts.paperFields(c, action, lots, priceType, product, price, trigger,
            com.optionslab.app.data.Market.today(), source, protect?.stop, protect?.target), "paper order")
        val r = com.optionslab.app.data.Paper.place(c, action, lots, priceType, product, price, trigger, quote, verdict = v, stop = protect?.stop, target = protect?.target)
        r.orderId?.let { com.optionslab.app.data.Strategies.tagOwner("paper:$it", source) }
        val fills = r.events.filterIsInstance<com.optionslab.engine.sandbox.SandboxEvent.Fill>()
        fills.forEach { com.optionslab.app.work.Notifier.orderFilled(ctx, it.action, it.quantity, it.symbol, it.price, "Paper", source, it.orderId) }
        // S10: a hand fill - the optional "why?" card and the trade kept with its context (one memory write here; the rest off this path).
        fills.firstOrNull()?.let { fl -> com.optionslab.app.ira.BossTradeLog.filled("paper:${fl.orderId}", c.symbol, fl.action.equals("BUY", true), live = false, entry = fl.price,
            stop = protect?.stop, target = protect?.target) }
        // The bracket: the whole position gets the stop / trail / target once the entry has filled.
        val f = fills.firstOrNull()
        if (protect?.any == true && f != null) {
            val net = com.optionslab.app.data.Paper.state.positions.filter { it.symbol == c.symbol && it.product == product }.sumOf { it.quantity }
            if (net != 0) say(com.optionslab.app.data.Protections.protectPaper(c.symbol, product, net, f.price, protect.stop, protect.trail, protect.target))
            refreshProtections()
        } else if (protect?.any == true) say("The bracket is set once the order fills; set it from the position when it does.")
        // MCX trades into the evening: the watch is started for it (a no-op when it already runs).
        if (c.isMcx && r.ok) runCatching { com.optionslab.app.work.Jobs.ensureWatch(ctx) }
        return r
    }

    fun paperCancel(id: String) = paperDo(inHoursOnly = false) { com.optionslab.app.data.Paper.cancel(id, "you") }
    fun paperModify(id: String, qty: Int?, price: Double?, trigger: Double?) =
        // The book from memory (the screen's thread: never the vault, never the book's lock - ANR fix, 9 Oct).
        paperDo(mcx = com.optionslab.app.data.Paper.stateIfLoaded()?.orders?.firstOrNull { it.orderId == id }?.exchange == com.optionslab.engine.mcx.Mcx.EXCHANGE) {
            com.optionslab.app.data.Paper.modify(id, qty, price, trigger)
        }
    fun paperClose(symbol: String, product: String, area: String = "Close position") = paperDo(mcx = com.optionslab.app.data.Paper.contractIfLoaded(symbol)?.isMcx == true) {
        // 19 Nov 2026 (audit batch 2: closing a paper row by hand sold its live copy at market): a live copy of this paper row stops
        // following it first and keeps its own stop and exits - nothing at Zerodha is sold - and the answer says so.
        // 22 Nov 2026 (B6 review): one helper with the shade's close and Jarvis's ([com.optionslab.app.data.PaperHandClose]).
        com.optionslab.app.data.PaperHandClose.close(symbol, product, "paper row closed by hand").also { r ->
            r.orderId?.let { com.optionslab.app.data.Strategies.tagOwner("paper:$it", com.optionslab.app.data.Origins.manual(area)) }
            r.events.filterIsInstance<com.optionslab.engine.sandbox.SandboxEvent.Fill>().firstOrNull()?.let { fl ->
                com.optionslab.app.ira.BossTradeLog.filled("paper:${fl.orderId}", symbol, fl.action.equals("BUY", true), live = false, entry = fl.price, closing = true) }
        }
    }

    /**
     * 19 Nov 2026 (audit batch 2): before a paper reset, every open live copy of an arm stops following its paper trade and keeps its own
     * stop and exits ([com.optionslab.app.data.ArmLive.detachAll]); the words saying so (null: none open). A worker thread (reads the book).
     */
    private suspend fun liveCopiesKept(): Pair<List<com.optionslab.app.data.ArmLive.Pos>, String?> {
        runCatching { com.optionslab.app.data.ArmLive.refresh() }
        val open = runCatching { com.optionslab.app.data.ArmLive.liveCopiesOpen() }.getOrDefault(emptyList())
        val hit = runCatching { com.optionslab.app.data.ArmLive.detachAll("paper reset") }.getOrDefault(emptyList())
        // (Written before the paper book is emptied: a kill right after the reset still never sells them.)
        if (hit.isNotEmpty()) runCatching { com.optionslab.app.data.ArmLive.applyDetached() }
        return hit to com.optionslab.app.data.ArmLive.liveCopyWords(open)
    }

    /**
     * 19 Nov 2026 (audit batch 2: the paper book's read may now fail for a moment instead of starting an empty account): [capital] as the
     * paper account's new start, its live copies detached first ([liveCopiesKept]). False (said) when the book cannot be read or reset now -
     * nothing changed, the live copies given back to their paper trades - never an uncaught error on this worker.
     */
    private suspend fun resetPaperBook(capital: java.math.BigDecimal): Pair<Boolean, String?> {
        if (runCatching { com.optionslab.app.data.Paper.capital }.isFailure) {
            say("The paper account could not be read just now, so it was not reset. Try again in a moment."); return false to null
        }
        val (hit, words) = liveCopiesKept()
        return try {
            com.optionslab.app.data.Paper.reset(capital)
            // 11 Dec 2026 (the safety review): the R250 AI arm's open trades are in its own paper book, not on the account just emptied:
            // the reset ends them too, and sells each one's live copy with it (never detached), as the words above say.
            // (Second review: one that could not be closed just now is said - never left unsaid after "sold" - and its next exits look,
            // seconds on, closes it and sells its copy: [com.optionslab.app.data.PassedArmsHost.paperReset].)
            val ended = runCatching { com.optionslab.app.data.PassedArmsHost.paperReset() }.getOrDefault(-1)
            if (ended < 0) say("${com.optionslab.engine.orb.AiSelArm.LABEL}: its own-book trade could not be closed with the reset just now. " +
                "It is closed, and its live copy sold, on its next look in a few seconds.")
            true to words
        } catch (e: kotlinx.coroutines.CancellationException) { throw e
        } catch (e: Exception) {
            hit.forEach { runCatching { com.optionslab.app.data.ArmLive.undetach(it.ref) } }
            say("Paper reset failed (${e.message ?: e.javaClass.simpleName}); nothing changed."); false to null
        }
    }

    fun paperReset(capital: Double) {
        viewModelScope.launch(Dispatchers.IO) {
            // 19 Nov 2026 (audit batch 2: a paper reset made every mirrored arm sell its live copy at market): every live copy stops
            // following its paper trade first and keeps its own stop and exits - nothing at Zerodha is sold - and the answer says so.
            val (ok, words) = resetPaperBook(java.math.BigDecimal.valueOf(capital).setScale(2))
            if (!ok) return@launch
            com.optionslab.app.data.Guard.resetPeak(live = false)   // the drawdown peak starts again with the new capital
            say("Paper account reset to ${rs(capital)}." + (words?.let { " $it" } ?: ""))
            loadPaper()
        }
    }

    /**
     * Paper back to how the app first starts: the default amount, no orders, trades or positions, an empty paper
     * P&L calendar, and no paper positions, stops, runs or notes left in the arms, strategies, Pine scripts or
     * journal (every arm not armed for Zerodha is switched off). Nothing about Zerodha is touched.
     */
    fun paperResetAll() {
        viewModelScope.launch(Dispatchers.IO) {
            val default = com.optionslab.engine.sandbox.SandboxConfig().startingCapital
            // 19 Nov 2026 (audit batch 2): every live copy keeps its own stop and exits - never sold for the paper reset ([paperReset]).
            val (ok, words) = resetPaperBook(default)
            if (!ok) return@launch
            runCatching { com.optionslab.app.data.OrbArms.resetPaper() }
            runCatching { com.optionslab.app.data.PineAuto.resetPaper() }
            runCatching { com.optionslab.app.data.Strategies.resetPaper() }
            runCatching { com.optionslab.app.data.Protections.resetPaper() }
            runCatching { com.optionslab.app.data.Journal.resetPaper() }
            com.optionslab.app.data.DailyPnl.resetPaper()   // bumps pnlDays through DailyPnl.changes
            com.optionslab.app.data.Guard.resetPeak(live = false)
            runCatching { com.optionslab.app.work.PositionCards.dismissAll(ctx, "Paper") }
            say("Paper reset to default: ${rs(default.toDouble())}, nothing held, no history." + (words?.let { " $it" } ?: ""))
            loadPaper()
            runCatching { refreshStrategies() }
        }
    }

    /** Listed expiries (Upstox master) for the paper order form. */
    /** The listed strikes for one expiry, and the index level (the last session's when closed) to centre them on. */
    suspend fun paperStrikes(underlying: String, expiry: LocalDate): Pair<List<Double>, Double?> = withContext(Dispatchers.IO) {
        val strikes = runCatching { Market.contracts().filter { it.underlying == underlying && it.expiry == expiry }.map { it.strike }.distinct().sorted() }
            .getOrDefault(emptyList())
        strikes to runCatching { Market.quote(underlying)?.last }.getOrNull()
    }

    suspend fun paperExpiries(underlying: String): List<LocalDate> = withContext(Dispatchers.IO) {
        runCatching { Market.contracts().filter { it.underlying == underlying && !it.expiry.isBefore(Market.today()) }.map { it.expiry }.distinct().sorted().take(6) }
            .getOrDefault(emptyList())
    }

    fun cancelOrder(id: String, variety: String = "regular") {
        com.optionslab.app.data.Diag.record("tap", "Cancel order $id ($variety)")
        viewModelScope.launch(Dispatchers.IO) {
            try { com.optionslab.app.data.Broker.cancel(id, variety); say("Cancel requested for ${id.takeLast(6)}.") } catch (e: Exception) { say("Cancel failed: ${e.message}") }
            loadAccount()
        }
    }
}

/** The automatic "log in to Zerodha again" prompt. Screen tests switch it off (a dialog over every page); LoginPromptTest turns it on. */
object LoginPrompt { @Volatile var enabled = true }

/**
 * 6 Nov (Boss: "manual settling the trades is taking too much time"; a SELL priced at the bid sat unfilled at 14:34 and went as a
 * MARKET 3 minutes later): a manual exit's LIMIT is priced to fill at once - 5% through the bid (a sale) or the offer (a buy), as
 * the stop takeover prices it ([marketableLimit]). Zerodha fills it at the best price there is; the limit only caps a runaway fill.
 * A delivery sale (CNC), another order type, or no usable price: unchanged.
 */
internal fun settleNow(o: com.optionslab.engine.Kite.Order, bid: Double?, ask: Double?, last: Double?): com.optionslab.engine.Kite.Order {
    if (o.orderType != "LIMIT" || o.product == "CNC") return o
    val ref = (if (o.side == com.optionslab.engine.Kite.Side.SELL) bid else ask)?.takeIf { it > 0 && it.isFinite() }
        ?: last?.takeIf { it > 0 && it.isFinite() } ?: return o
    val tick = o.tickSize.takeIf { it > 0 } ?: return o
    return o.copy(price = marketableLimit(o.side, ref, tick))
}

/** 6 Nov: Zerodha's refusal of an order for margin ("Insufficient funds. Margin required ..."). */
internal fun exitRefusedForMargin(message: String?): Boolean =
    message != null && listOf("insufficient funds", "margin required", "margin exceeds").any { message.contains(it, ignoreCase = true) }

/**
 * 2 Nov: a LIMIT that fills at once: 5% through the last price (a sell under it, a buy over it), on the tick. It still fills at the
 * best price on the book; the 5% only bounds it. Never under one tick.
 */
internal fun marketableLimit(side: com.optionslab.engine.Kite.Side, ltp: Double, tick: Double): Double {
    val raw = if (side == com.optionslab.engine.Kite.Side.SELL) ltp * 0.95 else ltp * 1.05
    val steps = if (side == com.optionslab.engine.Kite.Side.SELL) kotlin.math.floor(raw / tick + 1e-9) else kotlin.math.ceil(raw / tick - 1e-9)
    return java.math.BigDecimal(maxOf(steps, 1.0) * tick).setScale(4, java.math.RoundingMode.HALF_UP).toDouble()
}
