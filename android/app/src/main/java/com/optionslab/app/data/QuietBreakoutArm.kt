package com.optionslab.app.data

import android.content.Context
import com.optionslab.app.security.Vault
import com.optionslab.engine.Right
import com.optionslab.engine.Upstox
import com.optionslab.engine.orb.Bar
import com.optionslab.engine.orb.LiveMirror
import com.optionslab.engine.orb.PassedArms
import com.optionslab.engine.orb.QuietBreakout
import com.optionslab.engine.sandbox.SandboxEvent
import com.optionslab.engine.signals.NtfyParser
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.util.Locale

/**
 * "Quiet-day Breakout" (14 Dec 2026, Boss, after research R229 - R231 found no LuxAlgo indicator passing the gates: "Best one, prove on
 * paper"): R229's L0277 Volatility Breakout (R220's S066, k 0.5) with R231's quiet-day filter ([QuietBreakout]) as a PAPER arm, so new
 * days decide. IT FAILED THE RESEARCH GATES (Benjamini-Hochberg q 1.00; 2023 and 2024 lost money) - Boss's exception of 14 Dec, labelled
 * [QuietBreakout.SHOWN] ("failed gates, Boss's exception") on its row, its dialog, its tickets, the position popup and the diagnostics.
 *
 * SIGNAL SOURCE: the index (the default). On NIFTY and SENSEX, once a minute from 09:20, today's finished 1-minute index bars and the
 * earlier sessions the passed arms already read ([PassedArmsHost.indexBars], [PassedArmsHost.history]; never on the tick or order path):
 * only after a quiet previous session (its range at most 0.72% of its close; one not known whole - missing, stale or read in part - is
 * "unknown": no trade), never on the index's own expiry day, the day's FIRST close from the 09:19 bar to the 14:29 bar at least half the
 * previous range beyond today's 09:15 open buys the ATM call (above) or put (below) of the nearest weekly expiry, 1 lot, a MARKET BUY on
 * the PAPER account right after that bar - within the research's fill window (the 3 minutes after it), never later. One signal a day per
 * index: after it that index is done for the day, whatever happens to the trade.
 *
 * R218's account rules for this arm: one trade open at a time across both indices, at most 2 entries a day, none once today's realised
 * result is −₹2,000 or worse ([QuietBreakout.accountRefusal]; switched off, its would-be trades count the same). Every other gate as
 * every arm (none bypassed): market days, the kill switch, the bot's stop for today, the day lock, the account guard (its 14:30 entry
 * cut-off included, so the 14:29 bar's signal is refused there), the paper account's limits and the same-direction cap (inside
 * [Paper.place]).
 *
 * Exits, the first that comes (each a MARKET sale): the premium stop at 70% of the fill, resting in the paper book as a SELL SL-M (and
 * checked by the arm itself when none rests); a finished 1-minute index close back through today's open (a call's at or under it, a
 * put's at or over it), judged on the pass's minutes and, between passes, on the stream's whole minutes; 15:15. No target, no trail, no
 * lock. Boss's own paper close or reset closes it as any paper arm's.
 *
 * Its switch: ON on paper by this update, once (Boss's choice; logged in Autopilot's change timeline as Boss's, undone in one tap);
 * after that only Boss switches it - one tap either way, paper only. Off, it still decides every day and each signal it would have
 * bought goes to the switched-off shadow ([OffShadow]): nothing is ordered. Its LIVE copy ([ArmLive], [LiveMirror.QBO]) starts with its
 * Trade live OFF: it trades live only if Boss turns that on himself (with the PIN), then through every live gate.
 *
 * Open positions first: its open trades are watched in the minute lane and the 15-second stop check ([manageOnly]: memory, the stream
 * and the paper book only), and its book is read FIRST after a restart ([PositionsFirst]).
 */
object QuietBreakoutArm {
    private const val FILE = "quiet_breakout_arm.vault"
    /** Its key on the position popup's "Exits" line ([com.optionslab.ira.ArmExits]). */
    const val EXITS_KEY = "r231_qbo"
    private const val STREAM_OWNER = "r231_qbo"
    private val lock = Mutex()
    private val passLock = Mutex()
    @Volatile private var file: File? = null
    private val written = Vault.LastWrite()

    fun init(context: Context) {
        file = File(context.applicationContext.noBackupFilesDir, FILE)
        // Its paper trades for the live mirror (memory only): today's and the open ones, each with what it still holds; null while its
        // book is not read (nothing is decided on an unread book: a live trade is never sold for want of it). Its Trade live starts off.
        ArmLive.register(LiveMirror.QBO) { if (cache == null) null else legs(_view.value) }
    }

    /** [v]'s paper trades for the live mirror: the open ones and today's closed ones (0 held). */
    internal fun legs(v: View): List<ArmLive.PaperLeg> =
        (v.open + v.today.filter { !it.open }).distinctBy { it.key }.map { ArmLive.PaperLeg(it.key, QuietBreakout.SOURCE, if (it.open) it.qty else 0) }

    /** The one-time switch-on of 14 Dec 2026 (Boss's choice); in [Book.migrated] once done, never again. */
    internal const val AUTO_ON = "boss_on_2026-12-14"

    /** TEST SEAM: true in the JVM tests' app, so other tests' books start with this arm off. Throws in a release build. */
    @Volatile internal var testNoAutoOn: Boolean = false
        set(v) { check(com.optionslab.app.BuildConfig.DEBUG) { "the test seam exists only in debug builds" }; field = v }

    /** The square-off (15:15, the paper book's own MIS square-off; no expiry-day trades, so 15:05 never applies). */
    val SQ: LocalTime = QuietBreakout.SQUARE_OFF

    /**
     * One paper trade: [dayOpen] today's 09:15 open of [index] (its index exit), [r0] the signal bar's row, [stop] the premium stop
     * (70% of the fill) resting as [stopOrderId]; [exitDue]: an exit decided whose sale has not filled yet (sold again at every look,
     * never judged again).
     */
    data class Pos(
        val index: String, val symbol: String, val right: String, val lots: Int, val qty: Int, val entry: Double, val entryTime: LocalDateTime,
        val orderId: String?, val dayOpen: Double, val r0: Int, val stop: Double, val stopOrderId: String?,
        val exit: Double? = null, val exitTime: LocalDateTime? = null, val why: String? = null, val charges: Double = 0.0,
        val exitDue: String? = null,
    ) {
        val open: Boolean get() = exit == null
        val day: LocalDate get() = entryTime.toLocalDate()
        val key: String get() = "qbo:$index:$entryTime"
        val put: Boolean get() = right == "PE"
        val side: Int get() = if (put) -1 else 1
        /** Rupees after charges, once sold. */
        val net: Double? get() = exit?.let { (it - entry) * qty - charges }
        /** The result in premium points and in % of the premium paid, once sold (the forward record's units). */
        val points: Double? get() = exit?.let { it - entry }
        val pct: Double? get() = exit?.let { if (entry > 0) (it - entry) / entry * 100 else null }
        val exitRow: Int? get() = exitTime?.let { PassedArms.Session.row(it.toLocalTime()) }
    }

    /**
     * One index's day, decided: its signal's [side] (+1 call, -1 put; 0 none) at bar [row] (-1: none), [taken] or not and [why]. Kept
     * once decided; a reason that may still change (no break yet, the list or history not in) is only in memory ([View.waiting]).
     */
    data class Look(val day: LocalDate, val index: String, val at: LocalDateTime, val side: Int, val row: Int, val why: String, val taken: Boolean) {
        val key: String get() = "$day|$index"
        /** The signal bar's close time ("10:31"), or "" with no signal. */
        val time: String get() = if (row >= 0) PassedArms.Session.time(row + 1).toString() else ""
    }

    private class Book(
        var armed: Boolean = false,
        val positions: MutableList<Pos> = ArrayList(),
        val looks: MutableMap<String, Look> = LinkedHashMap(),
        val log: ArrayList<String> = ArrayList(),
        val migrated: MutableSet<String> = HashSet(),
        /** "day|index": an entry being placed (written before the order: a restart in between never orders it again). */
        val ordering: MutableSet<String> = HashSet(),
    )

    /** What the row and the diagnostics read (memory only). */
    data class View(
        val armed: Boolean = false, val open: List<Pos> = emptyList(), val closed: List<Pos> = emptyList(), val today: List<Pos> = emptyList(),
        val looks: List<Look> = emptyList(), val waiting: Map<String, String> = emptyMap(), val log: List<String> = emptyList(),
        val nets: List<Double> = emptyList(), val lastPassMs: Long = 0L,
    ) {
        val wins: Int get() = nets.count { it > 0 }
    }

    private val _view = MutableStateFlow(View())
    val view: StateFlow<View> = _view
    @Volatile private var cache: Book? = null
    @Volatile private var wipes = 0
    private const val LOG_KEPT = 200
    private const val CLOSED_KEPT = 400

    /** Each index's reason for waiting today (no break yet, a read not in): memory only, never written. */
    private val waiting = java.util.concurrent.ConcurrentHashMap<String, String>()
    @Volatile private var waitingDay: LocalDate? = null

    private fun ready() = file != null

    // ---- the book -----------------------------------------------------------------------------------------------------

    private fun posJson(p: Pos) = JSONObject().put("index", p.index).put("symbol", p.symbol).put("right", p.right).put("lots", p.lots).put("qty", p.qty)
        .put("entry", p.entry).put("at", p.entryTime.toString()).put("dayOpen", p.dayOpen).put("r0", p.r0).put("stop", p.stop).put("charges", p.charges)
        .apply {
            p.orderId?.let { put("order", it) }; p.stopOrderId?.let { put("stopOrder", it) }; p.exitDue?.let { put("exitDue", it) }
            p.exit?.let { put("exit", it) }; p.exitTime?.let { put("exitAt", it.toString()) }; p.why?.let { put("why", it) }
        }

    private fun dbl(o: JSONObject, k: String): Double? = if (o.has(k) && !o.isNull(k)) o.getDouble(k) else null
    private fun str(o: JSONObject, k: String): String? = o.optString(k).ifEmpty { null }

    private fun posOf(o: JSONObject) = Pos(o.getString("index"), o.getString("symbol"), o.getString("right"), o.getInt("lots"), o.getInt("qty"),
        o.getDouble("entry"), LocalDateTime.parse(o.getString("at")), str(o, "order"), o.getDouble("dayOpen"), o.getInt("r0"), o.getDouble("stop"),
        str(o, "stopOrder"), dbl(o, "exit"), str(o, "exitAt")?.let { LocalDateTime.parse(it) }, str(o, "why"), o.optDouble("charges", 0.0),
        str(o, "exitDue"))

    private fun lookJson(l: Look) = JSONObject().put("day", l.day.toString()).put("index", l.index).put("at", l.at.toString()).put("side", l.side)
        .put("row", l.row).put("why", l.why).put("taken", l.taken)

    private fun lookOf(o: JSONObject) = Look(LocalDate.parse(o.getString("day")), o.getString("index"), LocalDateTime.parse(o.getString("at")),
        o.optInt("side"), o.optInt("row", -1), o.optString("why"), o.optBoolean("taken"))

    private fun book(): Book {
        cache?.let { return it }
        val gen = wipes
        val b = Book()
        val f = file
        var unreadable = false
        if (f != null) runCatching {
            val o = JSONObject(String(Vault.readFileSteady(f) ?: return@runCatching, Charsets.UTF_8))
            b.armed = o.optBoolean("armed")
            o.optJSONArray("positions")?.let { a -> for (i in 0 until a.length()) b.positions += posOf(a.getJSONObject(i)) }
            o.optJSONArray("looks")?.let { a -> for (i in 0 until a.length()) lookOf(a.getJSONObject(i)).let { b.looks[it.key] = it } }
            o.optJSONArray("log")?.let { a -> for (i in 0 until a.length()) b.log += a.getString(i) }
            o.optJSONArray("migrated")?.let { a -> for (i in 0 until a.length()) b.migrated += a.getString(i) }
            o.optJSONArray("ordering")?.let { a -> for (i in 0 until a.length()) b.ordering += a.getString(i) }
        }.onFailure { unreadable = true; if (f.exists() && !Vault.isErasing) runCatching { Vault.setAside(f) } }
        synchronized(written) { if (gen == wipes) cache = b }
        // 14 Dec 2026, Boss's choice ("Best one, prove on paper"): on once, on PAPER. A book that could not be read is never switched on
        // by itself (Boss may have switched it off): only marked done. Never in IraGoldAlgo.
        if (AUTO_ON !in b.migrated) {
            b.migrated += AUTO_ON
            val on = !unreadable && !testNoAutoOn && !com.optionslab.app.BuildConfig.GOLD
            if (on && !b.armed) {
                b.armed = true
                note(b, "switched on on paper by the 14 Dec update (your choice: \"Best one, prove on paper\"); ${QuietBreakout.NOT_PROVEN}")
                runCatching { com.optionslab.app.ira.Autopilot.logQboOn() }
            }
            save(b)
        } else publish(b)
        return b
    }

    private fun save(b: Book): Boolean {
        val closed = b.positions.count { !it.open }
        if (closed > CLOSED_KEPT) { var drop = closed - CLOSED_KEPT; b.positions.removeAll { !it.open && drop-- > 0 } }
        val keepFrom = today().minusDays(10)
        b.looks.entries.removeAll { it.value.day.isBefore(keepFrom) }
        b.ordering.removeAll { k -> runCatching { LocalDate.parse(k.substringBefore('|')).isBefore(today()) }.getOrDefault(true) }
        val o = JSONObject().put("armed", b.armed)
            .put("positions", JSONArray(b.positions.map { posJson(it) }))
            .put("looks", JSONArray(b.looks.values.map { lookJson(it) }))
            .put("log", JSONArray(b.log.takeLast(LOG_KEPT)))
            .put("migrated", JSONArray(b.migrated.sorted()))
            .put("ordering", JSONArray(b.ordering.toList()))
        return synchronized(written) {
            if (cache !== b) return false
            val ok = file?.let { f -> runCatching { written.write(f, o.toString().toByteArray(Charsets.UTF_8)) }.getOrDefault(false) } ?: false
            publish(b)
            ok
        }
    }

    private fun publish(b: Book) {
        if (b !== cache) return
        val today = today()
        if (waitingDay != today) { waiting.clear(); waitingDay = today }
        val closed = b.positions.filter { !it.open }
        val looks = b.looks.values.filter { it.day == today }.sortedBy { QuietBreakout.UNDERLYINGS.indexOf(it.index) }
        _view.value = View(b.armed, b.positions.filter { it.open }, closed.takeLast(50), b.positions.filter { it.day == today }, looks,
            waiting.filterKeys { u -> looks.none { it.index == u } }, b.log.takeLast(30), closed.map { it.net ?: 0.0 }, lastPassMs)
        runCatching { com.optionslab.ira.ArmExits.set(EXITS_KEY, b.positions.filter { it.open }.map { exitsOf(it) }) }
        follow(b)
    }

    /** The position popup's "Exits" line (memory only): labelled "failed gates, Boss's exception" first. */
    internal fun exitsOf(p: Pos) = com.optionslab.ira.ArmExits.Entry(EXITS_KEY, QuietBreakout.SHOWN, false, p.symbol, p.stop, null, SQ,
        "${QuietBreakout.LABEL}, ${QuietBreakout.TAG} · ${p.index} index exit on a 1-minute close back through today's open " +
            "${NtfyParser.num(p.dayOpen)} · no target")

    /** The held options and their indices followed on Zerodha's stream at full speed while held (memory only). */
    private fun follow(b: Book) {
        val toks = b.positions.filter { it.open }.flatMap { p -> listOfNotNull(indexToken(p.index), optionToken(p.symbol)) }.toSet()
        runCatching { KiteStream.want(STREAM_OWNER, toks) }
    }

    private fun note(b: Book, text: String) {
        b.log += "${now()} $text"
        while (b.log.size > LOG_KEPT) b.log.removeAt(0)
        runCatching { Diag.record("qbo", "${QuietBreakout.SHOWN}: $text") }
    }

    private fun now(): LocalDateTime = runCatching { Market.now().toLocalDateTime().withNano(0) }.getOrElse { LocalDateTime.now().withNano(0) }
    private fun today(): LocalDate = runCatching { Market.today() }.getOrElse { LocalDate.now() }
    private fun rowOf(t: LocalDateTime): Int = PassedArms.Session.row(t.toLocalTime())

    /** Read the book (start-up's positions-first step and the row call it, off the main thread). */
    suspend fun refresh(): View { if (ready()) lock.withLock { book() }; return _view.value }

    /** An open paper trade is held (memory only). */
    fun holding(): Boolean = _view.value.open.isNotEmpty()

    @Volatile var lastPassMs: Long = 0L
        private set

    // ---- when it decides ------------------------------------------------------------------------------------------------

    /** The minutes it decides in: from the 09:19 bar's close (09:20) to the end of the 14:29 bar's fill window, and one more to close the day. */
    private val FIRST_DECIDE = 9 * 60 + 20
    private val LAST_DECIDE = 9 * 60 + 15 + QuietBreakout.LAST_ROW + QuietBreakout.FILL_MINUTES + 1

    /** A decision is due at [minute] (memory only): inside its minutes, every minute. */
    fun decisionDue(minute: Int = runCatching { Market.minuteNow() }.getOrDefault(0)): Boolean =
        !com.optionslab.app.BuildConfig.GOLD && minute in FIRST_DECIDE..LAST_DECIDE

    /**
     * The watch's pass runs this arm in front of the stops only when it has real work - switched on, or holding (or a book not read yet;
     * [ensureRead] reads it first). Switched off and flat it only decides for the switched-off shadow, which the pass leaves to its own
     * job after the stops ([OffShadow.runLate]). Memory only.
     */
    fun realDue(): Boolean = ready() && (cache == null || _view.value.armed || holding())

    /** The book read once (a restart), on the watch's worker, so [realDue] knows the switch and what is held. */
    suspend fun ensureRead() { if (ready() && cache == null) refresh() }

    /**
     * The watch needs this arm's pass now (memory only): a trade held; or, on a trading day, 08:45 (the earlier sessions' reads) to its
     * last decision minute while an index is still undecided today. On or off: off, it still decides (would-be trades in the shadow).
     */
    fun wantsPass(minute: Int = runCatching { Market.minuteNow() }.getOrDefault(0)): Boolean {
        if (com.optionslab.app.BuildConfig.GOLD) return false
        if (holding()) return true
        if (minute !in (8 * 60 + 45)..LAST_DECIDE) return false
        val today = today()
        if (cache != null && _view.value.looks.count { it.day == today } >= QuietBreakout.UNDERLYINGS.size) return false
        return runCatching { Market.isTradingDay() }.getOrDefault(false)
    }

    // ---- Boss's switch --------------------------------------------------------------------------------------------------

    /**
     * Switch it on or off - on PAPER only, one tap either way (its live copy has its own Trade live switch). Off buys nothing new (its
     * signals go to the switched-off shadow); what it holds still closes by its own exits. [log]: Boss's flip (logged in Autopilot's
     * timeline); false for the timeline's own Undo.
     */
    suspend fun setArmed(on: Boolean, log: Boolean = true): String {
        if (!ready()) return "${QuietBreakout.SHOWN} is not ready yet."
        return lock.withLock {
            val b = book()
            if (b.armed == on) return@withLock "${QuietBreakout.SHOWN} is already ${if (on) "on" else "off"} (paper)."
            b.armed = on
            note(b, if (on) "switched on, on paper (${QuietBreakout.NOT_PROVEN})" else "switched off - runs in shadow (would-be trades recorded, nothing bought)" +
                if (b.positions.any { it.open }) "; what it holds still closes by its own exits" else "")
            save(b)
            if (log) runCatching { com.optionslab.app.ira.Autopilot.qboSwitchedByBoss(on) }
            if (on) "${QuietBreakout.SHOWN} on, on paper. ${QuietBreakout.NOT_PROVEN}." else "${QuietBreakout.SHOWN} off. Nothing new is bought."
        }
    }

    /**
     * The diagnostics' line: the switch and counts, then each recent trade as its forward record. [hideNet] (the uploaded file) hides the
     * rupee total ([PassedArmsHost.NET_HIDDEN]).
     */
    fun diagLine(hideNet: Boolean = false): String {
        val v = _view.value
        val net = if (hideNet) PassedArmsHost.NET_HIDDEN else "%,.0f".format(Locale.ENGLISH, v.nets.sum())
        val state = if (v.armed) "on (paper)" else if (hideNet) com.optionslab.engine.orb.OffShadow.OFF_WORDS
            else "${com.optionslab.engine.orb.OffShadow.OFF_WORDS}; ${runCatching { OffShadow.line(QuietBreakout.SOURCE) }.getOrDefault("")}"
        val head = "${QuietBreakout.SHOWN}: $state · open ${v.open.size} · today ${v.today.size} taken, ${v.looks.count { !it.taken }} decided not · " +
            "${v.nets.size} closed ($net after charges) · ${QuietBreakout.NOT_PROVEN}"
        return head + (v.closed.takeLast(10) + v.open).joinToString("") { "\n  " + recordLine(it) }
    }

    /** One trade of the forward record (no rupees: its points and % of the premium). */
    internal fun recordLine(p: Pos): String = "${QuietBreakout.SOURCE} ${p.day} ${p.index} ${p.right} in ${p.entryTime.toLocalTime()} @ ${NtfyParser.num(p.entry)}" +
        " · signal bar closed ${PassedArms.Session.time(p.r0 + 1)} · open ${NtfyParser.num(p.dayOpen)} · stop ${NtfyParser.num(p.stop)}" +
        (if (p.open) " · open" else " · out ${p.exitTime?.toLocalTime()} (${p.why}) @ ${NtfyParser.num(p.exit ?: 0.0)} · " +
            "${"%+.2f".format(Locale.ENGLISH, p.points ?: 0.0)} pts (${"%+.1f".format(Locale.ENGLISH, p.pct ?: 0.0)}% of premium)")

    private fun rs(x: Double) = (if (x < 0) "−₹" else "+₹") + "%,.0f".format(Locale.ENGLISH, kotlin.math.abs(x))

    // ---- the pass ------------------------------------------------------------------------------------------------------

    /** The minute lane and the 15-second stop check (open positions first): only the open trades' exits. Nothing held: returns at once. */
    suspend fun manageOnly() {
        if (com.optionslab.app.BuildConfig.GOLD || !ready() || !holding()) return
        lock.withLock {
            val b = book()
            val changed = runCatching { exits(b, now()) }.getOrElse { note(b, "exit check failed: ${it.javaClass.simpleName}"); true }
            if (changed) save(b) else publish(b)
            Unit
        }
    }

    /** The account guard's snapshot, read before the lock for a signal that needs it: (when, snapshot). */
    @Volatile private var snapNow: Pair<Long, Paper.Snapshot>? = null
    private const val SNAP_FRESH_MS = 30_000L

    /** The watch's pass: the open trades' exits first; then, in its minutes, each undecided index's look. */
    suspend fun tick() {
        if (com.optionslab.app.BuildConfig.GOLD || !ready()) return
        passLock.withLock {
            val now = now()
            val minute = now.hour * 60 + now.minute
            val day = now.toLocalDate()
            val trading = runCatching { Market.isTradingDay(day) }.getOrDefault(false)
            // 0. The held indices' minutes since the open (network reads, outside the lock): the index exit is judged on them, so a stream
            //    gap or a restart never hides a close back through the open (between passes the stop lanes read the stream's minutes).
            val minutes = _view.value.open.map { it.index }.toSet().associateWith { u -> bars(u, now) }
            // 1. Exits first, under the lock; and the indices still undecided today.
            val due = lock.withLock {
                val b = book()
                val changed = runCatching { exits(b, now, minutes) }.getOrElse { note(b, "exit check failed: ${it.javaClass.simpleName}"); true }
                lastPassMs = System.currentTimeMillis()
                val list = if (!trading || minute !in FIRST_DECIDE..LAST_DECIDE) emptyList()
                    else QuietBreakout.UNDERLYINGS.filter { "$day|$it" !in b.looks }
                if (changed) save(b) else publish(b)
                list
            }
            if (trading) runCatching { PassedArmsHost.prefetch(now, QuietBreakout.UNDERLYINGS) }
            if (due.isEmpty()) return@withLock
            // 2. The reads and the signal, outside the lock (network reads; never the tick or order path).
            val verdicts = due.map { u -> runCatching { decideOne(u, now, minutes[u]) }.getOrElse { Verdict(u, "the look failed: ${it.javaClass.simpleName}", final = false) } }
            // 3. A signal waits for the account guard's snapshot: read now, outside the lock.
            if (verdicts.any { it.signal != null }) snapNow = runCatching { Paper.snapshot() }.getOrNull()?.let { System.currentTimeMillis() to it }
            // 4. The book: each decided index recorded, each signal taken through every gate (or kept in the shadow), under the lock.
            lock.withLock {
                val b = book()
                // 14 Dec 2026 review: the research's order (r218sim.walk: the decision bar, then NIFTY before SENSEX), not the list's. A
                // signal still waiting for its price (inside its fill window) keeps its place: a later signal waits behind it this pass,
                // so a late-priced index never loses its turn to one that broke after it.
                val ordered = verdicts.sortedWith(compareBy({ it.signal?.row ?: Int.MAX_VALUE }, { QuietBreakout.UNDERLYINGS.indexOf(it.index) }))
                var held: String? = null
                for (v in ordered) {
                    val key = "$day|${v.index}"
                    if (key in b.looks) continue
                    if (v.signal != null && held != null) { waiting[v.index] = "${v.why}; waiting: $held's earlier signal is still being bought"; continue }
                    val (look, wait) = if (v.signal != null) runCatching { take(b, v, now) }
                        .getOrElse { Look(day, v.index, now, v.signal.side, v.signal.row, "${v.why}; not taken: ${it.javaClass.simpleName}", false) to null }
                        else (if (v.final) Look(day, v.index, now, 0, -1, v.why, false) to null else null to v.why)
                    if (look == null) { waiting[v.index] = wait ?: v.why; if (v.signal != null) held = v.index; continue }
                    waiting.remove(v.index)
                    b.looks[key] = look
                    if (!look.taken) note(b, "${v.index}: not taken - ${look.why}")
                }
                snapNow = null
                save(b)
            }
        }
    }

    /**
     * One index's look: [why] in words; [final]: nothing a later look today could change; [signal] the day's first break (then [dayOpen]
     * today's 09:15 open and [listed] the index's options saved on the phone today).
     */
    internal class Verdict(val index: String, val why: String, val final: Boolean, val signal: QuietBreakout.Signal? = null,
                           val dayOpen: Double = Double.NaN, val listed: List<Upstox.Contract> = emptyList())

    /** TEST SEAMS: the index minutes (the pass's and the stream's between passes), the earlier sessions, the listed contracts (JVM tests only). */
    @Volatile internal var testBars: ((String) -> List<Bar>?)? = null
    @Volatile internal var testHist: ((String) -> PassedArmsHost.Hist?)? = null
    @Volatile internal var testListed: ((String) -> List<Upstox.Contract>)? = null

    private suspend fun bars(u: String, now: LocalDateTime): List<Bar>? = testBars?.let { return it(u) } ?: runCatching { PassedArmsHost.indexBars(u, now) }.getOrNull()
    private fun hist(u: String, day: LocalDate): PassedArmsHost.Hist? = testHist?.let { return it(u) } ?: PassedArmsHost.history(u, day)

    /** The index's listed options saved on the phone today (SENSEX: BSE's list); never a download in the pass. */
    private fun listed(u: String): List<Upstox.Contract> {
        testListed?.let { return it(u) }
        val bfo = u == Paper.BFO_UNDERLYING
        val saved = runCatching { if (bfo) Market.cachedBfoContracts() else Market.cachedContracts() }.getOrNull()
        if (saved == null || saved.first != today()) {
            runCatching { if (bfo) Market.refreshBfoInBackground() else Market.refreshContractsInBackground() }
            return emptyList()
        }
        return saved.second.filter { it.underlying == u }
    }

    private fun pct(x: Double) = "%.2f%%".format(Locale.ENGLISH, x * 100)

    /**
     * [u]'s look at [now] (the pass's worker, outside the lock): its expiry day, its previous session (the day filter), then today's first
     * break - the research's rule, read on finished minutes only. A reason that may still change waits (not final) until the end of its
     * minutes, when it is the day's.
     */
    private suspend fun decideOne(u: String, now: LocalDateTime, held: List<Bar>?): Verdict {
        val day = now.toLocalDate()
        val over = now.hour * 60 + now.minute >= LAST_DECIDE
        fun wait(why: String) = Verdict(u, why, final = over)
        val list = listed(u)
        if (list.isEmpty()) return wait("waiting for today's $u options list")
        if (QuietBreakout.expiryDay(day, list.map { it.expiry })) return Verdict(u, "$u's own expiry day: no trade (as the research)", final = true)
        // The previous session (the day filter): the trading calendar's, whole (its opening minutes and its last 20 five-minute bars).
        val h = hist(u, day) ?: return wait("waiting for $u's earlier sessions (read from 08:45)")
        val prevDay = PassedArmsHost.previousSession(day) ?: return wait("$u's previous session is unknown (no trading day in the ten before): no trade")
        val earlier = h.sessions.filter { it.date.isBefore(day) }
        val stale = PassedArmsHost.staleWhy(earlier, prevDay)
        val prev = QuietBreakout.prevOf(earlier.lastOrNull { it.date == prevDay })
        if (stale != null || prev == null) return wait("$u's previous session ($prevDay) is not known whole (${stale ?: "missing or read in part"}): no trade until it is")
        if (!QuietBreakout.dayOk(prev)) return Verdict(u, "not a quiet day: $u's previous session ranged ${pct(prev.rangePct)} of its close " +
            "(${NtfyParser.num(prev.range)} points; over ${pct(QuietBreakout.MAX_PREV_RANGE_PCT)})", final = true)
        // Today's finished minutes and the day's first break.
        val mins = held ?: bars(u, now)
        if (mins.isNullOrEmpty()) return wait("no $u minutes yet today")
        val today = PassedArms.DayBars.of(day, mins)
        val open = QuietBreakout.openOf(today) ?: return wait("$u's open has not printed by 09:19")
        val up = open + QuietBreakout.K * prev.range
        val dn = open - QuietBreakout.K * prev.range
        val s = QuietBreakout.signal(open, prev.range, today)
        if (s == null) {
            warm(u, day, list, today)
            return wait("a quiet day (${pct(prev.rangePct)}); no break yet - a close at or over ${NtfyParser.num(up)} buys the call, at or under ${NtfyParser.num(dn)} the put")
        }
        return Verdict(u, "${if (s.side > 0) "bullish" else "bearish"} break: ${s.closesAt}'s close ${NtfyParser.num(s.close)} " +
            "${if (s.side > 0) "at or over" else "at or under"} ${NtfyParser.num(s.level)} (today's open ${NtfyParser.num(open)} " +
            "${if (s.side > 0) "+" else "-"} half the previous range ${NtfyParser.num(prev.range)})", final = true, signal = s, dayOpen = open, listed = list)
    }

    /**
     * 14 Dec 2026 review: on a quiet day before its break, the ATM call and put at the latest close are asked for once a minute, so
     * the stream follows them (three minutes a touch) and a signal finds a fresh price at once - SENSEX's options are not in the tick
     * zone's set, and without this its first look found none and bought a minute late. Memory and the stream only (the pass's worker).
     */
    private fun warm(u: String, day: LocalDate, list: List<Upstox.Contract>, today: PassedArms.DayBars) {
        val last = (PassedArms.Session.N - 1 downTo 0).firstOrNull { today.c[it].isFinite() && today.c[it] > 0 } ?: return
        val exp = QuietBreakout.expiry(day, list.map { it.expiry }) ?: return
        val k = QuietBreakout.strike(u, today.c[last]).toDouble()
        for (r in listOf(Right.CE, Right.PE)) runCatching { Paper.ticketContract(u, exp, k, r)?.let { optionQuote(it) } }
    }

    // ---- prices from the stream (memory only) ------------------------------------------------------------------------------

    private fun indexToken(u: String): Long? = runCatching { Broker.indexToken(u) }.getOrNull()

    /** Each held option's Kite token, found once (memory): the stop lane never re-reads the instruments list. */
    private val tokens = java.util.concurrent.ConcurrentHashMap<String, Long>()

    private fun optionToken(symbol: String): Long? = tokens[symbol] ?: runCatching {
        val c = Paper.contractOf(symbol) ?: return@runCatching null
        val list = Broker.cachedInstruments() ?: return@runCatching null
        Broker.find(list, c.underlying, c.expiry, c.strike, c.right)?.token?.takeIf { it > 0 }
    }.getOrNull()?.also { tokens[symbol] = it }

    /** [c]'s price from Zerodha's stream (at most 5 s old; the option followed from now on), or null. Memory only. */
    private fun optionQuote(c: Paper.Contract, anyAge: Boolean = false): com.optionslab.engine.sandbox.Quote? = runCatching {
        val list = Broker.cachedInstruments() ?: return@runCatching null
        val tok = Broker.find(list, c.underlying, c.expiry, c.strike, c.right)?.token?.takeIf { it > 0 } ?: return@runCatching null
        KiteStream.touch(listOf(tok))
        val t = (if (anyAge) KiteStream.seen(tok)?.tick else KiteStream.tick(tok)) ?: return@runCatching null
        if (t.last <= 0) null else com.optionslab.engine.sandbox.Quote(t.last, bid = t.bid ?: 0.0, ask = t.ask ?: 0.0)
    }.getOrNull()

    // ---- the entry -------------------------------------------------------------------------------------------------------

    private suspend fun stoppedToday(): Boolean =
        runCatching { Strategies.stoppedToday() }.getOrDefault(true) || runCatching { LossBreaker.trippedToday() }.getOrDefault(false)

    private fun chargesOf(orderId: String?): Double =
        if (orderId == null) 0.0 else Paper.state.trades.filter { it.orderId == orderId }.sumOf { it.charges.toDouble() }

    /** This run's own orders being placed (memory): one in [Book.ordering] but not here was interrupted by a restart. */
    private val placing: MutableSet<String> = java.util.Collections.synchronizedSet(HashSet())

    /** Today's account for R218's rules: its paper trades, and the switched-off shadow's would-be trades of this arm (memory). */
    private class Acct(val open: Int, val lastExitRow: Int?, val entries: Int, val realised: Double)

    private fun account(b: Book, day: LocalDate): Acct {
        val mine = b.positions.filter { it.day == day }
        val sh = runCatching { OffShadow.view.value }.getOrNull()
        val shOpen = sh?.openOf(QuietBreakout.SOURCE)?.filter { it.day == day }.orEmpty()
        val shClosed = sh?.closedOf(QuietBreakout.SOURCE)?.filter { it.day == day }.orEmpty()
        val lastExit = (mine.mapNotNull { it.exitRow } + shClosed.mapNotNull { p -> p.exitTime?.let { rowOf(it) } }).maxOrNull()
        return Acct(mine.count { it.open } + shOpen.size, lastExit, mine.size + shOpen.size + shClosed.size,
            mine.sumOf { it.net ?: 0.0 } + shClosed.sumOf { it.net ?: 0.0 })
    }

    /**
     * A signal ([v]): every gate, then the paper order (or, switched off, the shadow). The day's record for the index, or (null, why) for a
     * reason that may pass inside the signal's fill window (no fresh price, the guard's snapshot not read). Under the lock.
     */
    private suspend fun take(b: Book, v: Verdict, decidedAt: LocalDateTime): Pair<Look?, String?> {
        val s = v.signal!!
        // The clock read again: the reads before this take time, and the guards judge the order's own moment.
        val now = now().takeIf { !it.isBefore(decidedAt) } ?: decidedAt
        val day = now.toLocalDate()
        val key = "$day|${v.index}"
        val nowRow = rowOf(now)
        fun no(why: String): Pair<Look?, String?> = Look(day, v.index, now, s.side, s.row, "${v.why}; not taken: $why", false) to null
        // A reason that may pass: tried again at the next look while the fill window lasts; after it, the day's record.
        fun later(why: String): Pair<Look?, String?> = if (QuietBreakout.mayFill(s.row, nowRow + 1)) null to "${v.why}; waiting: $why" else no(why)
        if (key in b.ordering && key !in placing) { b.ordering.remove(key); return no("interrupted while its order was placed - not ordered again (check Paper for a fill)") }
        if (!QuietBreakout.mayFill(s.row, nowRow))
            return no("seen at ${now.toLocalTime()}, past its fill window (the research bought within ${QuietBreakout.FILL_MINUTES} minutes of the bar; never bought late)")
        val refusal = when {
            !runCatching { Market.isTradingDay(day) }.getOrDefault(false) -> "not a trading day"
            runCatching { AppSettings.load().guardKill }.getOrDefault(true) -> "the kill switch is on"
            stoppedToday() -> "the bot is stopped for today"
            else -> runCatching { DayLockGuard.refusal(false) }.getOrNull()
                ?: if (!now.toLocalTime().isBefore(SQ)) "too late in the day" else null
        }
        if (refusal != null) return no(refusal)
        // R218's account rules for this arm (its paper trades today; switched off, its would-be trades too).
        val a = account(b, day)
        QuietBreakout.accountRefusal(a.open, a.lastExitRow, a.entries, a.realised, s.row + 1)?.let { return no(it) }
        val exp = QuietBreakout.expiry(day, v.listed.map { it.expiry }) ?: return no("no expiry (its own expiry day, or none listed)")
        val strike = QuietBreakout.strike(v.index, s.close).toDouble()
        val right = if (s.side > 0) Right.CE else Right.PE
        val pc = Paper.ticketContract(v.index, exp, strike, right)
            ?: return no("${v.index} ${NtfyParser.num(strike)} ${right.name} of $exp is not in the phone's options list")
        if (pc.lotSize <= 0) return no("lot size unknown")
        // Switched off (Boss: "If i switch any arm off, it should be always run in shadow and record only"): the signal is a would-be trade
        // in the switched-off shadow with its own exits (the premium stop on the stream's price - the real one is 70% of the fill, a few
        // paise apart -, the index exit at today's open, judged there on the minutes' lows / highs, a little earlier than a close; 15:15).
        // Nothing is bought, nothing goes to the paper book or live.
        if (!b.armed) {
            val px = optionQuote(pc)?.ltp ?: optionQuote(pc, anyAge = true)?.ltp
            val said = OffShadow.enter(OffShadow.Ask(QuietBreakout.SOURCE, QuietBreakout.SHOWN, "${v.index}|${s.row}", pc, s.side,
                com.optionslab.engine.orb.OffShadow.Exits(stop = px?.let { QuietBreakout.premiumStop(it) }, indexStop = v.dayOpen, exitAt = SQ),
                "${if (s.side > 0) "bullish" else "bearish"} break at ${s.closesAt} (${QuietBreakout.RESEARCH_ID})"))
            return no("switched off - $said")
        }
        if (b.positions.any { it.open && it.symbol == pc.symbol } || Paper.state.positions.any { it.symbol == pc.symbol && it.quantity != 0 })
            return no("${pc.symbol} is already held - never two positions on one contract")
        val q = optionQuote(pc) ?: return later("no fresh price for ${pc.symbol}")
        val snap = snapNow?.takeIf { System.currentTimeMillis() - it.first in 0..SNAP_FRESH_MS }?.second ?: return later("the account guard's check could not be read")
        val stop0 = QuietBreakout.premiumStop(q.ltp)
        val refusals = Guard.check(Guard.paperOrder(pc, "BUY", QuietBreakout.LOTS, q.ltp), Guard.paperAccount(snap), paper = true)
        if (refusals.isNotEmpty()) return no("refused by the account guard: " + refusals.joinToString(" "))
        val verdict = OrderVerdicts.stamp(OrderVerdicts.paperFields(pc, "BUY", QuietBreakout.LOTS, "MARKET", "MIS", null, null, day, QuietBreakout.OWNER,
            stop = stop0), refusals, "paper guard")
        // Written before the order: a restart between the order and the book's save never orders it again.
        b.ordering += key; placing += key
        if (!save(b)) { b.ordering.remove(key); placing.remove(key); return later("the book could not be saved before the order") }
        val res = try {
            Paper.place(pc, "BUY", QuietBreakout.LOTS, "MARKET", "MIS", null, null, known = q, auto = QuietBreakout.OWNER, mirror = QuietBreakout.SOURCE,
                verdict = verdict, stop = stop0)
        } finally { b.ordering.remove(key); placing.remove(key) }
        val fill = res.events.filterIsInstance<SandboxEvent.Fill>().firstOrNull()
            ?: return no("the paper order did not fill (${res.message})").also { res.orderId?.takeIf { res.ok }?.let { id -> runCatching { Paper.cancel(id, "unfilled_market") } } }
        val pos = entered(b, v, pc, res.orderId, fill.quantity, fill.price, now)
        return Look(day, v.index, now, s.side, s.row, "${v.why}; taken: ${pos.symbol} ${pos.qty} @ ${NtfyParser.num(pos.entry)} · paper", true) to null
    }

    /** A filled entry booked: its ticket labelled, its premium stop resting in the paper book, its live path told, the diary's line. */
    private suspend fun entered(b: Book, v: Verdict, pc: Paper.Contract, orderId: String?, qty: Int, price: Double, now: LocalDateTime): Pos {
        val s = v.signal!!
        orderId?.let { id -> runCatching { Strategies.tagOwner("paper:$id", "${QuietBreakout.OWNER} · ${QuietBreakout.SHOWN} · entry") } }
        val lots = (qty / pc.lotSize.coerceAtLeast(1)).coerceAtLeast(1)
        val stop = QuietBreakout.premiumStop(price)
        // The premium stop rests in the paper book as a SELL SL-M (the paper book's own ticks trigger it at full speed).
        val stopId = runCatching { Paper.place(pc, "SELL", lots, "SL-M", "MIS", null, stop, known = com.optionslab.engine.sandbox.Quote(price)) }
            .getOrNull()?.takeIf { it.ok }?.orderId?.also { runCatching { Strategies.tagOwner("paper:$it", "${QuietBreakout.OWNER} · stop") } }
        val pos = Pos(v.index, pc.symbol, pc.right.name, lots, qty, price, now, orderId, v.dayOpen, s.row, stop, stopId, charges = chargesOf(orderId))
        b.positions += pos
        // Offered to its live path (memory only; nothing goes unless Boss turned its Trade live on and every switch and guard allows it):
        // its premium stop rests at Zerodha by the same share of the live fill; its index exit and the square-off are paper exits it follows.
        runCatching { ArmLive.entered(ArmLive.Ask(QuietBreakout.SOURCE, pos.key, pc, 1, qty, price, stop = stop)) }
        // The time machine's reality check (shadow only; background): the index exit's distance as the stop, out by 15:15.
        runCatching { TimeMachineHost.afterEntry(TimeMachineHost.Entry(QuietBreakout.SOURCE, QuietBreakout.SHOWN, pos.key, v.index, s.side, now,
            kotlin.math.abs(s.close - v.dayOpen).takeIf { it.isFinite() && it > 0 }, null, exitAt = SQ)) }
        note(b, "${v.index}: ${if (s.side > 0) "bullish" else "bearish"} break at ${s.closesAt} - bought ${pc.symbol} $qty @ ${NtfyParser.num(price)} · paper · " +
            "premium stop ${NtfyParser.num(stop)}${if (stopId == null) " (watched: it could not rest)" else " resting"} · index exit at today's open " +
            "${NtfyParser.num(v.dayOpen)} · out by 15:15 · ${QuietBreakout.NOT_PROVEN}")
        return pos
    }

    // ---- the exits -------------------------------------------------------------------------------------------------------

    /** Each open trade's exits, when due. Memory, the stream and the paper book only (and [minutes], the pass's reads). True when [b] changed. */
    private suspend fun exits(b: Book, now: LocalDateTime, minutes: Map<String, List<Bar>?> = emptyMap()): Boolean {
        var changed = false
        for (i in b.positions.indices) {
            val p = b.positions[i]
            if (!p.open) continue
            val next = runCatching { exitOne(p, now, minutes[p.index]) }.getOrNull() ?: continue
            if (next != p) {
                b.positions[i] = next; changed = true
                if (!next.open) note(b, "sold ${p.symbol} (${next.why}): ${"%+.2f".format(Locale.ENGLISH, next.points ?: 0.0)} pts, " +
                    "%s after charges · paper".format(Locale.ENGLISH, rs(next.net ?: 0.0)))
            }
        }
        return changed
    }

    /**
     * The finished 1-minute closes of [p]'s index after its signal bar, by row: the pass's minutes [pass] first (the feed's), then the
     * stream's whole minutes (memory: [KiteStream.candles]) for any the pass has not read. Only minutes ended by [now].
     */
    private fun closesAfter(p: Pos, now: LocalDateTime, pass: List<Bar>?): Map<Int, Double> {
        val out = java.util.TreeMap<Int, Double>()
        // 14 Dec 2026 review: only minutes that ended at least [BarClose.AFTER_MS] ago (as the bar-close checks wait), so a look in a
        // minute's first seconds never judges the minute before on a close its last ticks have not settled yet.
        val settled = now.minusNanos(com.optionslab.engine.orb.BarClose.AFTER_MS * 1_000_000)
        val lastWhole = if (p.day.isBefore(settled.toLocalDate())) PassedArms.Session.N - 1 else minOf(rowOf(settled) - 1, PassedArms.Session.N - 1)
        val seen = pass ?: testBars?.invoke(p.index)
        for (m in seen.orEmpty()) {
            if (m.start.toLocalDate() != p.day) continue
            val r = PassedArms.Session.row(m.start.toLocalTime())
            if (r > p.r0 && r <= lastWhole && m.close.isFinite() && m.close > 0) out.putIfAbsent(r, m.close)
        }
        if (testBars != null) return out
        val tok = indexToken(p.index) ?: return out
        val last = lastWhole
        for (r in (p.r0 + 1)..last) {
            if (r in out) continue
            val start = p.day.atTime(PassedArms.Session.time(r)).atZone(com.optionslab.engine.IST).toEpochSecond()
            val c = runCatching { KiteStream.candles.candle(tok, start) }.getOrNull() ?: continue
            if (c.whole && c.close.isFinite() && c.close > 0) out[r] = c.close
        }
        return out
    }

    /** [p]'s index exit now (its words), or null: the first finished close after the signal bar back through today's open. */
    private fun indexExitWhy(p: Pos, now: LocalDateTime, pass: List<Bar>?): String? {
        val hit = closesAfter(p, now, pass).entries.firstOrNull { QuietBreakout.indexExit(p.side, p.dayOpen, it.value) } ?: return null
        return "index exit: ${PassedArms.Session.time(hit.key + 1)}'s close ${NtfyParser.num(hit.value)} back through today's open ${NtfyParser.num(p.dayOpen)}"
    }

    private suspend fun exitOne(start: Pos, now: LocalDateTime, idxMinutes: List<Bar>?): Pos {
        var p = start
        val c = Paper.contractOf(p.symbol) ?: return p
        // Its resting stop filled in the paper book: that is the exit.
        p.stopOrderId?.let { id ->
            val o = Paper.state.orders.firstOrNull { it.orderId == id }
            if (o != null && o.status == "complete") return closed(p, o.averagePrice?.toDouble() ?: p.stop, o.updateTimestamp, "premium stop", chargesOf(id))
        }
        // Gone from the paper book without this arm selling it (the paper square-off, the loss limit, or Boss's own close or reset).
        if (Paper.state.positions.filter { it.symbol == p.symbol }.sumOf { it.quantity } <= 0) {
            p.stopOrderId?.let { runCatching { Paper.cancel(it, "position_closed") } }
            // Its own product's sale no other trade booked, else its expiry settlement or last price ([Paper.soldElsewhere]).
            val t = Paper.soldElsewhere("Qbo|${p.symbol}|${p.entryTime}", p.symbol, p.entryTime, "MIS", qty = p.qty)
            return closed(p, t?.price?.toDouble() ?: p.entry, t?.timestamp ?: now, "closed_elsewhere", t?.charges?.toDouble() ?: 0.0)
        }
        if (!now.isBefore(p.day.atTime(SQ)) || p.day.isBefore(now.toLocalDate())) return sellRest(p, c, "square-off 15:15")
        p.exitDue?.let { return sellRest(p, c, it) }
        // The index exit: a finished 1-minute close back through today's open (sold right after that bar).
        indexExitWhy(p, now, idxMinutes)?.let { return sellRest(p.copy(exitDue = it), c, it) }
        // No stop resting in the paper book: the arm checks the premium stop itself and puts the SL-M back while above it.
        if (!stopResting(p.stopOrderId)) {
            // A stream price at most 5 s old (traded since the entry, or a sane book's bid), else a fresh read, else the old one.
            val ltp = Paper.exitPriceNow(c, p.entryTime)
            if (ltp != null && ltp <= p.stop) return sellRest(p.copy(exitDue = "premium stop"), c, "premium stop")
            val again = if (closingWorks(p.symbol)) null else runCatching { Paper.place(c, "SELL", p.lots, "SL-M", "MIS", null, p.stop) }
                .getOrNull()?.takeIf { it.ok }?.orderId?.also { runCatching { Strategies.tagOwner("paper:$it", "${QuietBreakout.OWNER} · stop") } }
            if (again != null) p = p.copy(stopOrderId = again)
        }
        return p
    }

    private fun closingWorks(symbol: String): Boolean =
        Paper.state.orders.any { it.symbol == symbol && it.action == "SELL" && (it.status == "open" || it.status == "trigger pending") }

    private fun stopResting(id: String?): Boolean {
        val o = id?.let { x -> Paper.state.orders.firstOrNull { it.orderId == x } } ?: return false
        return o.status != "cancelled" && o.status != "rejected" && o.status != "complete"
    }

    /** Sell [p] at market (its resting stop taken out first; if it filled meanwhile, that is the exit). Reduce-only. */
    private suspend fun sellRest(p: Pos, c: Paper.Contract, why: String): Pos {
        p.stopOrderId?.let { id ->
            runCatching { Paper.cancel(id, "exit:$why") }
            val o = Paper.state.orders.firstOrNull { it.orderId == id }
            if (o != null && o.status == "complete") return closed(p, o.averagePrice?.toDouble() ?: p.stop, o.updateTimestamp, "premium stop", chargesOf(id))
        }
        val r = Paper.place(c, "SELL", p.lots, "MARKET", "MIS", null, null, known = optionQuote(c) ?: optionQuote(c, anyAge = true), exit = true)
        val f = r.events.filterIsInstance<SandboxEvent.Fill>().firstOrNull() ?: run {
            if (!r.ok && Paper.state.positions.filter { it.symbol == p.symbol }.sumOf { it.quantity } <= 0) {
                val t = Paper.soldElsewhere("Qbo|${p.symbol}|${p.entryTime}", p.symbol, p.entryTime, "MIS", qty = p.qty)
                // The arm's own exit ([why]) decided this sale and lost the race to another paper close: its live copy is still sold by that
                // exit ([ArmLive.ruleExit]), never only detached as a plain "closed elsewhere" is.
                runCatching { ArmLive.ruleExit(p.key, why) }
                return closed(p.copy(stopOrderId = null), t?.price?.toDouble() ?: p.entry, t?.timestamp ?: now(), "closed_elsewhere", t?.charges?.toDouble() ?: 0.0)
            }
            // Not filled (no fresh price): the stop goes back into the paper book at once, and the exit is tried again at the next look.
            r.orderId?.takeIf { r.ok }?.let { id -> runCatching { Paper.cancel(id, "unfilled_market") } }
            val again = if (closingWorks(p.symbol)) null else runCatching { Paper.place(c, "SELL", p.lots, "SL-M", "MIS", null, p.stop) }.getOrNull()?.takeIf { it.ok }?.orderId
            return p.copy(stopOrderId = again, exitDue = p.exitDue ?: why)
        }
        r.orderId?.let { runCatching { Strategies.tagOwner("paper:$it", "${QuietBreakout.OWNER} · exit") } }
        return closed(p.copy(stopOrderId = null), f.price, now(), why, chargesOf(r.orderId))
    }

    private fun closed(p: Pos, price: Double, at: LocalDateTime, why: String, charges: Double): Pos {
        // Its live trade (if any) is sold on the live watch's next look (memory only).
        runCatching { ArmLive.closed(p.key, why, ArmLive.pct(p.entry, price)) }
        return p.copy(exit = price, exitTime = at, why = why, charges = p.charges + charges, stopOrderId = null, exitDue = null)
    }

    // ---- tests and the erase ---------------------------------------------------------------------------------------------

    /** For tests: the book forgotten (its file stays: a test reads it again, as after a restart). */
    internal fun wipe() {
        synchronized(written) {
            wipes++
            cache = null; _view.value = View(); testBars = null; testHist = null; testListed = null
            lastPassMs = 0L; placing.clear(); snapNow = null; tokens.clear(); waiting.clear(); waitingDay = null
            written.forget()
        }
        runCatching { com.optionslab.ira.ArmExits.set(EXITS_KEY, emptyList()) }
        runCatching { KiteStream.want(STREAM_OWNER, emptySet()) }
    }

    /** "Erase everything" ([PersonalStores]): [wipe], and its file deleted. Memory and files only. */
    internal fun wipeForErase() {
        synchronized(written) {
            for (f in filesForErase()) runCatching { f.delete() }
            wipe()
        }
    }

    /** Anything of the book held in memory (the erase's check; memory only). */
    internal fun holdsForErase(): Boolean = runCatching {
        val v = _view.value
        v.armed || v.open.isNotEmpty() || v.closed.isNotEmpty() || v.looks.isNotEmpty() || v.log.isNotEmpty() ||
            cache?.let { b -> b.positions.isNotEmpty() || b.log.isNotEmpty() || b.looks.isNotEmpty() } == true
    }.getOrDefault(true)

    /** Its book, and any copy set aside as unreadable. */
    internal fun filesForErase(): List<File> = listOfNotNull(file).flatMap { f ->
        listOf(f) + f.parentFile?.listFiles { x -> x.name.startsWith(f.name + ".unreadable.") }.orEmpty()
    }
}
