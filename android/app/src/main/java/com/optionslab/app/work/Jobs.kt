package com.optionslab.app.work

import android.app.AlarmManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.ForegroundInfo
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.OutOfQuotaPolicy
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import com.optionslab.app.data.Alarms
import com.optionslab.app.data.AppSettings
import com.optionslab.app.data.Harvester
import com.optionslab.app.data.Holidays
import com.optionslab.app.data.Ledger
import com.optionslab.app.data.Market
import com.optionslab.app.data.Store
import com.optionslab.app.security.SecurePrefs
import com.optionslab.engine.IST
import com.optionslab.engine.Monitor
import com.optionslab.engine.fmtG
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.job
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import java.time.LocalTime
import java.time.ZonedDateTime

/**
 * The PC ran one scheduled task (harvest_nightly.ps1 after the close). The
 * phone runs the strategy's whole day on its own clock:
 *
 *   09:14  live watch starts   (market days; ongoing notification, risk alerts, price alarms)
 *   10:55  entry reminder      (expiry days)
 *   11:01  paper ticket        (expiry days, if auto-ticket is on)
 *   15:35  settlement          (expiry days, if a ticket is open)
 *   15:45  harvest             (market days), then the health check
 *
 * Exact alarms, because since Android 12 only an exact alarm (or the user)
 * may start the foreground service a six-hour watch or a long harvest needs:
 * the scheduled harvest runs in that service too. Without that permission the
 * one-shot jobs fall back to WorkManager, which is reliable but may run late
 * (a harvest there may be cut at ten minutes and resumes on its retry) and
 * cannot keep a watch alive all session. "Harvest now" from the app runs in
 * WorkManager, which may take the foreground while the app is open.
 */
object Jobs {
    enum class Kind(val at: LocalTime, val expiryOnly: Boolean) {
        LIVE(LocalTime.of(9, 14), false),
        REMIND(LocalTime.of(10, 55), true),
        TICKET(LocalTime.of(11, 1), true),
        SETTLE(LocalTime.of(15, 35), true),
        HARVEST(LocalTime.of(15, 45), false),
    }

    const val EXTRA_KIND = "kind"
    /** The session a harvest collects (ISO date), fixed when it is requested: a retry after midnight keeps it. */
    const val EXTRA_SESSION = "session"

    /**
     * The market watch runs on every market day (paper bots need no Zerodha account); the other
     * jobs need a linked Zerodha account.
     */
    // Jarvis keeps the day's data (Upstox's public candles, no login) whether or not Zerodha is linked.
    fun enabled(k: Kind, s: AppSettings) = (k == Kind.LIVE || com.optionslab.app.data.Broker.linked ||
        k == Kind.HARVEST && com.optionslab.app.BuildConfig.JARVIS) && when (k) {
        Kind.LIVE -> true   // the market watch always runs on market days; it has no off switch
        Kind.REMIND -> s.entryReminder
        Kind.TICKET -> s.autoTicket || (s.prepareRealOrder && com.optionslab.app.data.Broker.configured)
        Kind.SETTLE -> s.autoSettle
        Kind.HARVEST -> s.nightlyHarvest
    }

    /**
     * The next weekday instant for this job, in IST. 26 Oct (Boss: "ntfy messages are getting read late"): [early] - ntfy alerts
     * on with a topic set ([com.optionslab.app.data.NtfyReader.earlyWatch]) - starts the market watch at 09:00, the ntfy
     * reader's hours' open, instead of 09:14 (the phone is kept awake for the reader from then).
     */
    fun nextRun(k: Kind, from: ZonedDateTime = Market.now(), early: Boolean = false): ZonedDateTime {
        val at = atOf(k, early)
        var d = from.toLocalDate()
        if (!from.toLocalTime().isBefore(at)) d = d.plusDays(1)
        while (!Market.isTradingDay(d)) d = d.plusDays(1)
        return d.atTime(at).atZone(IST)
    }

    /** [k]'s time of day: the market watch at 09:00 when [early] (ntfy alerts armed), else its own. */
    internal fun atOf(k: Kind, early: Boolean): LocalTime =
        if (k == Kind.LIVE && early) LocalTime.of(NSE_WATCH_FROM / 60, NSE_WATCH_FROM % 60) else k.at

    fun canExact(context: Context): Boolean {
        val am = context.getSystemService(AlarmManager::class.java)
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.S || am.canScheduleExactAlarms()
    }

    private fun alarmIntent(context: Context, k: Kind): PendingIntent = PendingIntent.getBroadcast(
        context, 100 + k.ordinal,
        Intent(context, AlarmReceiver::class.java).setAction("ol.job.${k.name}").putExtra(EXTRA_KIND, k.name),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )

    /**
     * Every alarm and periodic job armed. 22 Oct (the overnight kills, "excessive binder traffic during cached"): [onlyChanged] -
     * the app's own start, which an hourly night job may cause - leaves an alarm whose time is unchanged as it is ([AlarmMarks]);
     * each one cost four calls into Android at every start. The 09:14 market watch's alarm and the dead-man check ([Heartbeat]) -
     * they watch the open positions - are armed at every start as before; a boot, an app update, a settings change and the
     * screen's first start arm everything.
     */
    fun scheduleAll(context: Context, onlyChanged: Boolean = false) {
        // IraGoldAlgo has one clock of its own and none of IraAlgo's NSE jobs.
        if (com.optionslab.app.BuildConfig.GOLD) { GoldAlarm.schedule(context); return }
        val s = AppSettings.load()
        Kind.entries.forEach { schedule(context, it, s, onlyChanged) }
        Heartbeat.schedule(context)
        // 18 Nov 2026 (audit): the clock alarm (15:04 on an expiry day, 15:19 and 15:24), armed at every start as the dead-man check is.
        runCatching { ClockAlarm.schedule(context) }
        DailyReports.scheduleAll(context, onlyChanged)
        // The market recorder's off-hours alarm: GIFT Nifty before the open and at night, NSE's participant files after 18:30.
        runCatching { com.optionslab.app.data.MarketRecorder.scheduleOffHours(context, onlyChanged) }
        // 22 Oct: the periodic jobs below are kept by WorkManager itself (KEEP: enqueuing again changes nothing); a start in the
        // background enqueues them once a day only.
        val day = runCatching { Market.today().toString() }.getOrNull()
        if (onlyChanged && day != null && NightMarks.get(context, PERIODIC_DAY) == day) return
        com.optionslab.app.ira.StudyWorker.schedule(context)
        // GitHub sync (13 Oct, TODO G1/G2): the evening upload (Wi-Fi and charging, after the MCX evening close, 15:45 without
        // MCX; G4) and its twice-daily check.
        runCatching { GitHubSyncWorker.schedule(context) }
        if (day != null) NightMarks.put(context, PERIODIC_DAY, day)
    }

    /** The day the periodic jobs were last enqueued ([NightMarks]). */
    private const val PERIODIC_DAY = "periodic.day"

    fun schedule(context: Context, k: Kind, s: AppSettings = AppSettings.load(), onlyChanged: Boolean = false) {
        val early = k == Kind.LIVE && !com.optionslab.app.BuildConfig.GOLD && runCatching { com.optionslab.app.data.NtfyReader.earlyWatch(context) }.getOrDefault(false)
        val at = if (enabled(k, s)) nextRun(k, early = early).toInstant().toEpochMilli() else com.optionslab.ira.NightStart.OFF
        val mark = "job.${k.name}"
        // 22 Oct: a start in the background leaves an alarm armed for the same time as it is (while Android still holds it) -
        // never the 09:14 market watch's: it is armed at every start, as before (the open positions' watch; one alarm).
        if (onlyChanged && k != Kind.LIVE && !AlarmMarks.needsArm(context, mark, at) { alarmIntentIfAny(context, k) != null }) return
        val am = context.getSystemService(AlarmManager::class.java)
        val pi = alarmIntent(context, k)
        am.cancel(pi)
        if (at == com.optionslab.ira.NightStart.OFF) { AlarmMarks.armed(context, mark, at); return }
        try {
            if (canExact(context)) am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi)
            else am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi)
        } catch (_: SecurityException) {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi)
        }
        AlarmMarks.armed(context, mark, at)
    }

    /** [alarmIntent] only when Android still holds it (null: never made, or dropped by a force stop or a reboot). */
    private fun alarmIntentIfAny(context: Context, k: Kind): PendingIntent? = PendingIntent.getBroadcast(
        context, 100 + k.ordinal,
        Intent(context, AlarmReceiver::class.java).setAction("ol.job.${k.name}").putExtra(EXTRA_KIND, k.name),
        PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE,
    )

    /** The harvest in WorkManager: a silent low-importance notice while it runs, no "complete" notice. */
    fun enqueueHarvest(context: Context, session: java.time.LocalDate, manual: Boolean) {
        val req = OneTimeWorkRequestBuilder<FallbackWorker>()
            .setInputData(workDataOf(EXTRA_KIND to Kind.HARVEST.name, "manual" to manual, EXTRA_SESSION to session.toString()))
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .build()
        WorkManager.getInstance(context).enqueueUniqueWork("job.${Kind.HARVEST.name}", ExistingWorkPolicy.KEEP, req)
    }

    /** Start work in the foreground service; from the UI this is always allowed. */
    fun start(context: Context, k: Kind, manual: Boolean = true) {
        if (k != Kind.LIVE && !com.optionslab.app.data.Broker.linked) return
        val session = Market.today()
        // "Harvest now" runs in WorkManager (the app is open, so it may take the foreground). The scheduled
        // one runs in the service below: an exact alarm may start it, where WorkManager's foreground is refused.
        if (k == Kind.HARVEST && manual) { enqueueHarvest(context, session, manual); return }
        val i = Intent(context, WatchService::class.java).putExtra(EXTRA_KIND, k.name).putExtra("manual", manual)
            .putExtra(EXTRA_SESSION, session.toString())
        try {
            ContextCompat.startForegroundService(context, i)
            // 22 Oct: the market watch runs - the start-up's waiting heavy work may run too ([com.optionslab.app.data.StartGate]).
            if (k == Kind.LIVE) com.optionslab.app.data.StartGate.open("the market watch")
        } catch (_: Exception) {
            // Not permitted from here (Android 12+ background start). Hand
            // the one-shot jobs to WorkManager; the watch cannot run that way.
            if (k == Kind.LIVE) {
                Notifier.post(context, 2010, Notifier.APPROVAL, "Order watch is off", "Tap to start watching your orders and strategies.", "almanac", setting = "schedule.permissions")
            } else if (k == Kind.HARVEST) {
                enqueueHarvest(context, session, manual)
            } else {
                val req = OneTimeWorkRequestBuilder<FallbackWorker>()
                    .setInputData(workDataOf(EXTRA_KIND to k.name, "manual" to manual))
                    .setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST)
                    .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                    .build()
                WorkManager.getInstance(context).enqueueUniqueWork("job.${k.name}", ExistingWorkPolicy.KEEP, req)
            }
        }
    }

    /**
     * Market hours today (from 09:14 to the close): the watch should be running now. Also while MCX trades (to 23:30, or
     * 23:55 in US winter; NSE holidays with an MCX evening session too) with an MCX position or order open (9 Oct).
     */
    fun watchDue(): Boolean = nseWatchDue() || runCatching { com.optionslab.app.data.McxMarket.watchDue() }.getOrDefault(false)

    /**
     * NSE's part of [watchDue]: the clock and NSE's calendar only (no vault, no lock), safe on the main thread. To F&O's
     * close (15:40 from 3 Aug 2026; 15:30 before): orders, positions and option prices run to then.
     */
    private fun nseWatchDue(): Boolean = nseWatchDueAt(Market.today(), Market.minuteNow(),
        early = !com.optionslab.app.BuildConfig.GOLD && com.optionslab.app.data.NtfyReader.armedHint)

    /**
     * [nseWatchDue] on [day] at [minute] (the clock given; NSE's calendar only). 26 Oct: from 09:00 when [early] (ntfy alerts armed,
     * memory only), else from 09:14.
     */
    internal fun nseWatchDueAt(day: java.time.LocalDate, minute: Int, early: Boolean = false): Boolean =
        Market.isTradingDay(day) && minute in (if (early) NSE_WATCH_FROM else Market.OPEN - 1)..Market.foClose(day)

    /**
     * NSE's hours as the running watch judges them at [minute] ([foClose]: F&O's close; [running]: a strategy run still open, asked
     * only in the quarter-hour after the close). 22 Oct (the overnight kills): from 09:00, never from midnight - with no lower bound
     * a watch still running at 00:00 of a trading day (an MCX evening look past midnight) counted NSE as open and stayed all night
     * in its before-the-open loop. 09:00 is before the 09:14 start ([Kind.LIVE]) and its pre-open minutes.
     */
    internal inline fun nseHoursAt(minute: Int, foClose: Int, running: () -> Boolean): Boolean =
        minute >= NSE_WATCH_FROM && (minute <= foClose || (minute <= foClose + 15 && running()))

    internal const val NSE_WATCH_FROM = 9 * 60

    /**
     * [watchDue] for the main thread (ANR fix, 9 Oct): NSE's hours, else MCX's from memory only
     * ([com.optionslab.app.data.McxMarket.watchDueQuick]); null when MCX's part cannot be told without a vault read.
     */
    internal fun watchDueQuick(): Boolean? =
        if (nseWatchDue()) true else runCatching { com.optionslab.app.data.McxMarket.watchDueQuick() }.getOrNull()

    private fun onMainThread(): Boolean = android.os.Looper.myLooper() == android.os.Looper.getMainLooper()

    /** Where [ensureWatch] finishes a decision that needs a vault read when it was called on the main thread. */
    private val offMain = CoroutineScope(SupervisorJob() + Dispatchers.IO + com.optionslab.app.data.ScopeGuard.handler("Jobs.offMain"))

    /**
     * Start the watch now if it should be running; it is a no-op when it already is. On the main thread (the app's start,
     * a switch, an order) nothing here reads a vault or waits on the paper book's lock (ANR fix, 9 Oct: MCX's part of the
     * decision read the paper book, the MCX arms' book and the settings): NSE's hours decide at once, MCX's from memory,
     * and only when memory cannot tell is the decision finished off the main thread.
     */
    fun ensureWatch(context: Context) {
        // IraGoldAlgo has no NSE watch: its own always-on service instead.
        if (com.optionslab.app.BuildConfig.GOLD) { GoldService.ensure(context); return }
        if (!onMainThread()) { if (watchDue()) start(context, Kind.LIVE, manual = false); return }
        when (watchDueQuick()) {
            true -> start(context, Kind.LIVE, manual = false)
            false -> Unit
            null -> {
                val app = context.applicationContext ?: context
                // NSE's part was already false here: only MCX's part is left to tell (the clock may have moved on meanwhile).
                offMain.launch { runCatching { if (com.optionslab.app.data.McxMarket.watchDue()) start(app, Kind.LIVE, manual = false) } }
            }
        }
    }

    fun stopLive(context: Context) {
        context.startService(Intent(context, WatchService::class.java).setAction(WatchService.STOP))
    }
}

/** Fires at each scheduled instant: re-arm tomorrow's, then run today's. */
class AlarmReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        // Off the main thread: settings are a Keystore decrypt and the expiry check parses the instrument list.
        // The service is still started inside the alarm's window, which is what lets it start from the background.
        // 15 Nov (audit: ANRs in AlarmReceiver in Boss's diagnostics): the broadcast is let go after [FINISH_MS] at most, whatever
        // the work is doing (a command set for later, a slow Keystore or disk); the work itself goes on, in the same order, and is
        // never cut short. Before, a slow job held the broadcast open until Android called it an ANR. These alarms are background
        // broadcasts (Android allows 60 s), so [FINISH_MS] is well inside that.
        // Letting the broadcast go also lets go AlarmManager's hold on the processor, and a job's own steps run before its start
        // (re-arming, the settings, the trading-day and expiry checks, then the watch or the square-off job's start): so when the
        // bound is reached first the app takes its own hold on the processor ([LATE_HOLD_MS] at most, let go when the work ends),
        // and the job still starts with the phone asleep.
        val pending = goAsync()
        val app = context.applicationContext ?: context
        var wake: android.os.PowerManager.WakeLock? = null
        finishWithin(FINISH_MS, CoroutineScope(SupervisorJob() + Dispatchers.IO + com.optionslab.app.data.ScopeGuard.handler("alarm")), finish = { runCatching { pending?.finish() } },
            late = {
                wake = runCatching {
                    app.getSystemService(android.os.PowerManager::class.java)?.newWakeLock(android.os.PowerManager.PARTIAL_WAKE_LOCK, WAKE_TAG)
                        ?.apply { setReferenceCounted(false); acquire(LATE_HOLD_MS) }
                }.getOrNull()
                runCatching { com.optionslab.app.data.Diag.record("speed", "alarm ${intent.action}: still working after ${FINISH_MS / 1000} s; " +
                    "the alarm was let go, the processor held until the work ends (${LATE_HOLD_MS / 1000} s at most)") }
            },
            settle = { runCatching { wake?.let { if (it.isHeld) it.release() } } }) { handle(context, intent) }
    }

    companion object {
        /** 15 Nov: how long an alarm's broadcast is held open at most (well under Android's 60 s for a background broadcast). */
        internal const val FINISH_MS = 45_000L
        /** 15 Nov: how long the processor is held at most once the broadcast is let go with the work still running. */
        internal const val LATE_HOLD_MS = 60_000L
        private const val WAKE_TAG = "IraAlgo:alarm"

        /**
         * 15 Nov: [work] on [scope], and [finish] (the broadcast's end) called exactly once - when [work] ends (or throws), or after
         * [boundMs] if it is still running then. In that case [late] runs first (the processor's hold), and [settle] (its release)
         * runs once the work ends. [work] is never cancelled by the bound. [late], [finish] and [settle] never throw out of here.
         * The work's job. 22 Nov 2026 (B6 review: a vault write that failed in the dead-man's check left this job by the scope, which had
         * no handler, to the crash handler - in a release build the end of the whole process): nor does [work]: its failure is noted in
         * the diary ([com.optionslab.app.data.ScopeGuard]) and the job ends normally; a cancellation still goes up.
         */
        internal fun finishWithin(boundMs: Long, scope: CoroutineScope, finish: () -> Unit, late: () -> Unit = {}, settle: () -> Unit = {},
                                  work: () -> Unit): Job {
            val state = Any()
            var finished = false
            var wentLate = false
            val timer = scope.launch {
                delay(boundMs)
                // Under [state]: the hold is taken before the work's end can look for it, so it is always let go.
                val go = synchronized(state) {
                    if (finished) false else { finished = true; wentLate = true; runCatching { late() }; true }
                }
                if (go) runCatching { finish() }
            }
            return scope.launch {
                try { work() } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Throwable) {
                    // (22 Nov 2026, B6 second review: a fatal error - out of memory, a class that cannot load - still ends the process,
                    // through the scope.)
                    if (com.optionslab.app.data.ScopeGuard.fatal(e)) throw e
                    runCatching { com.optionslab.app.data.ScopeGuard.caught("alarm", e) }
                } finally {
                    timer.cancel()
                    val finishNow = synchronized(state) {
                        if (!finished) { finished = true; true } else { if (wentLate) runCatching { settle() }; false }
                    }
                    if (finishNow) runCatching { finish() }
                }
            }
        }
    }

    private fun handle(context: Context, intent: Intent) {
        // 19 Nov 2026 (audit batch 2, the quiet start): only the recorder's off-hours read and the dead-man check stay light; every
        // other alarm (a command Boss set, a report, a job) may need the books and the warm-ups, so the start's waiting work runs.
        if (intent.action != Heartbeat.ACTION && intent.action != com.optionslab.app.data.MarketRecorder.ACTION)
            com.optionslab.app.data.StartGate.open("an alarm (${intent.action ?: "job"})")
        if (intent.action == Heartbeat.ACTION) { Heartbeat.check(context); return }
        // 18 Nov 2026 (audit: nothing woke the watch for 15:05, 15:20 or 15:25): the clock alarm - the watch first, then a round now.
        if (intent.action == ClockAlarm.ACTION) { ClockAlarm.fired(context); return }
        // A command Boss set for this time (any day: it was confirmed when set).
        if (intent.action == com.optionslab.app.ira.IraLater.ACTION) { kotlinx.coroutines.runBlocking { com.optionslab.app.ira.IraLater.fire(context) }; return }
        DailyReports.of(intent.action)?.let { DailyReports.fired(context, it); return }
        if (intent.action == com.optionslab.app.data.MarketRecorder.ACTION) { com.optionslab.app.data.MarketRecorder.fired(context); return }
        val k = runCatching { Jobs.Kind.valueOf(intent.getStringExtra(Jobs.EXTRA_KIND) ?: return) }.getOrNull() ?: return
        Jobs.schedule(context, k)
        val s = AppSettings.load()
        if (!Market.isTradingDay()) return   // an NSE holiday: nothing trades, nothing to do
        if (k.expiryOnly && !Market.isExpiryDay(s.ticketUnderlying)) return
        if (k == Jobs.Kind.REMIND) {
            Tasks.remind(context, s)
            return
        }
        Jobs.start(context, k, manual = false)
    }
}

/**
 * Alarms do not survive a reboot or an app update; re-arm them.
 *
 * 20 Nov 2026 (audit: "after a reboot nothing starts until you unlock the phone"): Android keeps the app's encrypted storage (the
 * Zerodha session, the books, the settings) locked until the phone is first unlocked after a reboot, and only then sends
 * [Intent.ACTION_BOOT_COMPLETED]; no app can trade or read its positions before that. From that moment the positions watch is
 * started FIRST - before the alarms are re-armed - so the held positions are watched as soon as the phone is unlocked
 * (review, 20 Nov 2026: the makers' "quick boot" words are not listened for - any app may send those to this exported receiver,
 * while only Android itself sends the boot and update words).
 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val booted = intent.action == Intent.ACTION_BOOT_COMPLETED
        // Rebooted or updated during market hours: pick the watch straight back up - first, before anything else here.
        // (Review: a refused start is put in the diary - off this main thread - never lost without a word.)
        if (booted || intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) runCatching { Jobs.ensureWatch(context) }.onFailure { e ->
            runCatching { Thread { runCatching { com.optionslab.app.data.Diag.record("watch", "the watch did not start after the ${if (booted) "boot" else "update"}: ${e.javaClass.simpleName}") } }.start() }
        }
        if (booted || intent.action == Intent.ACTION_MY_PACKAGE_REPLACED || intent.action == "android.app.action.SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED") {
            Jobs.scheduleAll(context)
            // Commands Boss set for a time (Jarvis): their alarm too.
            if (com.optionslab.app.BuildConfig.JARVIS) runCatching { com.optionslab.app.ira.IraLater.schedule(context) }
        }
        if (booted || intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) {
            // The "Open" widget filled from what the phone holds (no network), off this thread.
            val pending = runCatching { goAsync() }.getOrNull()
            runCatching { com.optionslab.app.widget.OpenWidget.fillSoon(context) { runCatching { pending?.finish() } } }
                .onFailure { runCatching { pending?.finish() } }
        }
    }
}

class NotificationActionReceiver : BroadcastReceiver() {
    companion object { const val STOP_LIVE = "com.optionslab.app.STOP_LIVE" }

    override fun onReceive(context: Context, intent: Intent) {
        // 19 Nov 2026 (audit batch 2, the quiet start): Boss acted on a notice - the start's waiting work runs now (memory only).
        com.optionslab.app.data.StartGate.open("a notification's button")
        if (intent.action == STOP_LIVE) Jobs.stopLive(context)
        // "Close position" on a paper position's card: close it now (paper only; a Zerodha card opens the app instead).
        if (intent.action == PositionCards.ACTION_CLOSE_PAPER) {
            val symbol = intent.getStringExtra(PositionCards.EXTRA_SYMBOL) ?: return
            val done = goAsync()
            CoroutineScope(SupervisorJob() + Dispatchers.IO + com.optionslab.app.data.ScopeGuard.handler("close from a notice")).launch {
                try { closePaper(context, symbol) } finally { done.finish() }
            }
        }
    }

    /**
     * "Close position" on a paper position's card. 19 Nov 2026 (audit batch 2): the paper book can be unreadable for a few seconds
     * (a Keystore hiccup: its read throws rather than handing back an empty account) - then Boss is told to try again and nothing
     * else happens; it never crashes the app. [readState] and [contractOf] are the tests' seams. Never throws (a cancellation goes up).
     */
    internal suspend fun closePaper(context: Context, symbol: String,
                                    readState: () -> com.optionslab.engine.sandbox.SandboxState = { com.optionslab.app.data.Paper.state },
                                    contractOf: (String) -> com.optionslab.app.data.Paper.Contract? = { com.optionslab.app.data.Paper.contractOf(it) }) {
        try {
            // An MCX position by MCX's own hours (9 Oct); NSE's exactly as before.
            val mcx = contractOf(symbol)?.isMcx == true
            val accepts = if (mcx) com.optionslab.app.data.McxMarket.acceptsOrders() else com.optionslab.app.data.Market.acceptsExits()   // 20 Nov 2026: a close in the Muhurat hour too
            val open = if (!accepts) {
                Alerts.post(if (mcx) com.optionslab.app.data.McxMarket.CLOSED_FOR_ORDERS else com.optionslab.app.data.Market.CLOSED_FOR_ORDERS, Alerts.Kind.ERROR); emptyList()
            } else readState().positions.filter { it.symbol == symbol && it.quantity != 0 }
            if (open.isEmpty() && accepts) Alerts.post("No open paper position in $symbol.", Alerts.Kind.ERROR)
            for (p in open) {
                // 22 Nov 2026 (B6 review): a plain paper close, never [com.optionslab.app.data.PaperHandClose]: the app is usually closed when
                // the shade is used and its words would reach no screen, so an arm's live copy of the row is sold with it, as before.
                val r = com.optionslab.app.data.Paper.close(p.symbol, p.product)
                r.orderId?.let { runCatching { com.optionslab.app.data.Strategies.tagOwner("paper:$it", com.optionslab.app.data.Origins.manual("Notification close")) } }
                Alerts.post(r.message, if (r.ok) Alerts.Kind.SUCCESS else Alerts.Kind.ERROR, if (r.ok) "Paper position closed" else "Could not close")
            }
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Throwable) {
            // The class name only (never a message: it can carry a path or a value).
            runCatching { com.optionslab.app.data.Diag.record("paper", "close from the notification: the paper book could not be read (${e.javaClass.simpleName})") }
            Alerts.post(PAPER_UNREADABLE, Alerts.Kind.ERROR, "Could not close")
            return
        }
        // An ORB position closed this way is booked and its resting stop taken out now, not on the next pass.
        runCatching { com.optionslab.app.data.OrbArms.priceCheckOnly() }
        runCatching { com.optionslab.app.data.Paper.tick() }
        runCatching { PositionCards.refresh(context) }
        PositionCards.closedFromShade.value++
    }
}

/** 19 Nov 2026 (audit batch 2): what Boss is told when the paper book cannot be read for a moment. */
internal const val PAPER_UNREADABLE = "Paper book not readable right now, try again in a few seconds."

/** What each job actually does; shared by the service and the fallback worker. */
object Tasks {
    data class LiveState(
        val running: Boolean = false,
        val stage: String = "",
        val progress: Float = -1f,
        val lastUpdate: Long = 0L,
    )

    // The harvest's progress (the Harvest card reads it) and the watch's, apart: one never shows the other's stage.
    private val _state = MutableStateFlow(LiveState())
    val state: StateFlow<LiveState> = _state
    private val _watchState = MutableStateFlow(LiveState())
    val watchState: StateFlow<LiveState> = _watchState

    fun publish(s: LiveState) { _state.value = s }
    fun publishWatch(s: LiveState) { _watchState.value = s }

    /**
     * What a failure notice or the harvest line may say about [e]: never its message, which can carry
     * a response body or an instrument; the app's own network failures are generic sentences already.
     */
    fun reason(e: Throwable): String = when (e) {
        is com.optionslab.app.data.Net.HttpFailure, is com.optionslab.app.data.Net.Offline -> e.message ?: e.javaClass.simpleName
        else -> e.javaClass.simpleName
    }

    /** Real harvest failures for [session] (system stops are not counted), persisted: the retry budget. */
    fun harvestFailed(session: java.time.LocalDate): Int {
        val prior = SecurePrefs.getString("harvest.failures")?.split(":")?.takeIf { it.size == 2 && it[0] == session.toString() }
            ?.get(1)?.toIntOrNull() ?: 0
        SecurePrefs.put("harvest.failures", "$session:${prior + 1}")
        return prior + 1
    }

    /** Tries a harvest gets for one session before it gives up: its first run and two retries. */
    const val HARVEST_TRIES = 3

    fun remind(context: Context, s: AppSettings) = Notifier.post(context, 2001, Notifier.SCHEDULE,
        "Expiry day - entry at ${s.entry}",
        "Today is a ${s.ticketUnderlying} expiry. The strategy sells its put at ${s.entry} IST, ${"%.2f".format(100 * s.otmPct)}% below the parity forward. Hold to settlement; never buy it back.",
        "ticket")

    /**
     * The expiry-day paper ticket: drafted at the entry bar, recorded in the paper ledger, and noticed; with a prepared real
     * order, Boss is asked to review it (nothing is sent). 13 Oct: when the entry bar is late ([com.optionslab.engine.Live.TooEarly]
     * after the entry time) it is drafted again every 30 s until six minutes past the entry ([com.optionslab.ira.TicketRetry]),
     * each try at the entry bar only; every other error goes on as before. [draft] and [pause] are the tests' seams.
     */
    suspend fun ticket(
        context: Context, s: AppSettings,
        draft: suspend () -> Market.TicketDraft = { Market.draftTicket(s) },
        pause: suspend (Long) -> Unit = { delay(it) },
    ) {
        val entry = LocalTime.of(s.entryMinute / 60, s.entryMinute % 60)
        var attempt = 0
        var drafted: Market.TicketDraft? = null
        while (drafted == null) {
            if (Ledger.all().any { it.row.ticket.session == Market.today() }) return
            attempt++
            try {
                drafted = draft()
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                val now = Market.now().toLocalTime()
                when (val next = com.optionslab.ira.TicketRetry.next(e, now, entry)) {
                    is com.optionslab.ira.TicketRetry.Next.Wait -> {
                        Heartbeat.diary(com.optionslab.ira.TicketRetry.retryLine(attempt, now, entry, next.seconds))
                        pause(next.seconds * 1000L)
                    }
                    com.optionslab.ira.TicketRetry.Next.GiveUp -> {
                        val why = com.optionslab.ira.TicketRetry.gaveUpText(entry, attempt)
                        Heartbeat.diary(com.optionslab.ira.TicketRetry.gaveUpLine(now, why))
                        // The job's own failure notice (same id), with the reason in words.
                        Notifier.post(context, 2900 + Jobs.Kind.TICKET.ordinal, Notifier.SCHEDULE, "Ticket did not complete", why, "almanac")
                        return
                    }
                    com.optionslab.ira.TicketRetry.Next.PassOn -> {
                        if (attempt > 1) Heartbeat.diary(com.optionslab.ira.TicketRetry.stoppedLine(attempt, now, reason(e)))
                        throw e
                    }
                }
            }
        }
        val d = checkNotNull(drafted)
        Ledger.record(d.ticket, d.shortKey, d.wingKey)
        if (attempt > 1) Heartbeat.diary(com.optionslab.ira.TicketRetry.recordedLine(attempt, Market.now().toLocalTime()))
        val t = d.ticket
        Notifier.post(context, 2002, Notifier.SCHEDULE, "Paper ticket: SELL ${t.underlying} ${fmtG(t.strike)} PE",
            "Credit Rs %.2f/unit (Rs %,.0f), breakeven %,.1f. Recorded as paper - nothing was sent."
                .format(t.credit, t.credit * t.qty, t.breakeven), "ticket")
        // The real order is PREPARED, never sent: it waits for your review.
        if (s.prepareRealOrder && com.optionslab.app.data.Broker.loggedIn) Notifier.post(context, 2004, Notifier.APPROVAL,
            "Review today's Zerodha order", "SELL ${t.underlying} ${fmtG(t.strike)} PE x${t.lots} is ready. Open Options → Expiry Put, review it and swipe to send - nothing goes until you do.", "ticket")
    }

    suspend fun settle(context: Context, s: AppSettings) {
        val open = Ledger.openTicket() ?: return
        val tk = open.row.ticket
        if (tk.session != Market.today()) return
        val settlement = Market.settlement(tk.underlying)
        val tr = Ledger.settle(tk.session, settlement, s.regime).row.trade!!
        Notifier.post(context, 2003, Notifier.SCHEDULE,
            "Settled ${if (tr.won) "WIN" else "LOSS"}: Rs %+,.0f".format(tr.netPnl),
            "${tk.underlying} settled at %,.1f against the ${fmtG(tk.strike)} strike.".format(settlement), "ticket")
    }

    suspend fun harvest(context: Context, s: AppSettings, session: java.time.LocalDate, onProgress: (String, Float) -> Unit) {
        // Waited for here (the harvest is off every order path), but bounded, and a cancelled harvest stops waiting at once.
        if (Holidays.stale(Market.today())) Holidays.refreshInBackground().join()
        // Jarvis: FINNIFTY's chain too, and the FINNIFTY and SENSEX index candles (1-minute OHLC, volume and OI for every contract).
        val r = if (com.optionslab.app.BuildConfig.JARVIS) Harvester.run(underlyings = listOf("NIFTY", "BANKNIFTY", "FINNIFTY"), session = session,
            extraIndices = linkedMapOf("FINNIFTY" to "NSE_INDEX|Nifty Fin Service", "SENSEX" to "BSE_INDEX|SENSEX"),
            onProgress = { p -> onProgress(p.stage, if (p.total > 0) p.done.toFloat() / p.total else -1f) })
        else Harvester.run(session = session, onProgress = { p -> onProgress(p.stage, if (p.total > 0) p.done.toFloat() / p.total else -1f) })
        // No notification: the result is shown in More → Data and harvest.
        SecurePrefs.put("harvest.last", "$session: ${r.summary()}")
        if (s.healthAlerts) healthCheck(context, s)
        // The ORB evening replay (TODO A8): the day's bars, beside what the paper arms did. No orders.
        runCatching { com.optionslab.app.data.OrbArms.replayIfDue() }
        // Jarvis: Ira reads the day's candles, learns them and reviews how its patterns did. No orders.
        runCatching { com.optionslab.app.ira.IraHub.evening() }
        // Jarvis: then tomorrow's plan in the chat, once a day (the words lane's own check, should the watch run this late).
        runCatching { com.optionslab.app.ira.IraTomorrow.watch() }
    }

    fun healthCheck(context: Context, s: AppSettings) {
        val report = Store.backtest(s)
        val rows = Monitor.rows(report.all)
        if (rows.isEmpty()) return
        val (_, checks) = Monitor.healthOf(rows, s.healthLast, s.otmPct, if (s.datedLot) null else s.pinnedLot)
        val verdict = Monitor.verdict(checks).name
        val prev = SecurePrefs.getString("health.verdict")
        SecurePrefs.put("health.verdict", verdict)
        if (prev != null && prev != verdict) {
            val worst = checks.filter { it.status.name == verdict }.joinToString { it.name }
            Notifier.post(context, 5001, Notifier.HEALTH, "Strategy health: $prev → $verdict", "Now $verdict on: $worst.", "health")
        }
    }

    /** [dest]: where a tap on the card opens - the page that shows what the card is about. */
    data class Tick(val title: String, val lines: List<String>, val progress: Int, val dest: String = "almanac")

    /** The ongoing watch notice: no index levels or other market data, only the owner's orders and positions. */
    const val WATCH_TITLE = "Order watch"
    const val WATCH_IDLE = "Watching your orders and strategies"

    /**
     * One named step of the watch: what it is doing is shown to [Heartbeat] (so a stuck watch can say what it waits on),
     * and a failure is kept, never thrown (one bad step must not end a pass). Names are the app's own words, never data.
     * A cancellation is passed on only when the pass itself was cancelled; one from inside the step (a timeout that
     * escaped it) is kept like any failure, so the steps after it still run.
     */
    private suspend inline fun step(name: String, block: () -> Unit) {
        Heartbeat.stepBegin(name)
        // Measured (10 Oct): every step's time today, for the diagnostics' and the Order speed card's slowest steps.
        val t0 = System.currentTimeMillis()
        try {
            block()
        } catch (e: kotlinx.coroutines.CancellationException) {
            if (!passActive()) throw e
            stepFailed(name, e)
        } catch (e: Throwable) {
            stepFailed(name, e)
        } finally {
            WatchWorkers.timed(name, System.currentTimeMillis() - t0)
            Heartbeat.stepEnd()
        }
    }

    /**
     * [block] as safety work (10 Oct): its Zerodha requests go first in the shared budget ([com.optionslab.app.data.Broker.Lane]),
     * and Jarvis's model gives way while it runs ([TradingBusy]).
     */
    internal suspend fun <T> safely(block: suspend () -> T): T = TradingBusy.during {
        kotlinx.coroutines.withContext(com.optionslab.app.data.Broker.Lane(com.optionslab.ira.RateGate.Priority.SAFETY)) { block() }
    }

    /** When a group last said some of its steps were still running (one diary line a minute at most). */
    @Volatile private var lateToldAt = 0L

    /**
     * [steps] side by side as one group of the watch's workers ([WatchWorkers], [com.optionslab.ira.Supervisor.group]): each in
     * its own try, with this pass's context; a step still running after [waitMs] is left to finish by itself (never cut: it
     * may be placing an order) and the pass goes on. [inOrder] (a test's pass), or no watch running: one after another in
     * the given order, exactly as before.
     */
    // 22 Oct: [named] false - the stop lane ([StopLane]) runs beside the watch loop, so it never names (or clears) the loop's step.
    internal suspend fun together(group: String, steps: List<com.optionslab.ira.Supervisor.Step>, waitMs: Long, inOrder: Boolean,
                                  named: Boolean = true) {
        val sup = WatchWorkers.supervisor
        if (inOrder || sup == null) {
            for (st in steps) step(st.name) { st.body() }
            return
        }
        if (named) Heartbeat.stepBegin("$group, side by side: " + steps.joinToString(", ") { it.name })
        val t0 = System.currentTimeMillis()
        try {
            val late = sup.group(group, steps, waitMs)
            val now = System.currentTimeMillis()
            if (late.isNotEmpty() && now - lateToldAt >= 60_000L) {
                lateToldAt = now
                Heartbeat.diary("Still running after ${waitMs / 1000} s, left to finish: ${late.joinToString(", ")} (the pass goes on)")
            }
        } finally {
            WatchWorkers.timed("$group (together)", System.currentTimeMillis() - t0)
            if (named) Heartbeat.stepEnd()
        }
    }

    /**
     * 18 Nov 2026 (audit: the 15:05 expiry square-off waited minutes behind a stuck pass): one of the clock lane's steps ([ClockLane])
     * at its old place in a pass. In the service, as the same supervisor step the lane runs (never two runs of one at once): this
     * pass's own run, or the lane's already under way, waited on [ClockLane.PASS_WAIT_MS] at most (so what it closed is booked
     * before the arms after it, as before); still running then, it finishes by itself and the pass goes on. [inOrder] (a test's
     * pass) or no workers: run here, in order, exactly as before.
     */
    internal suspend fun clockStep(context: Context, s: AppSettings, name: String, inOrder: Boolean, mode: StopLane.Mode = StopLane.Mode.NSE) {
        val sup = WatchWorkers.supervisor
        if (inOrder || sup == null) { step(name) { ClockLane.step(context, name, s, mode).body() }; return }
        Heartbeat.stepBegin(name)
        val t0 = android.os.SystemClock.elapsedRealtime()
        fun left() = ClockLane.PASS_WAIT_MS - (android.os.SystemClock.elapsedRealtime() - t0)
        // 19 Nov 2026 (second review: a square-off ran twice back to back, the lane's run and then this pass's a second later): a run
        // that completed (by its start) within [ClockLane.RECENT_MS] stands for this pass's own.
        fun recent() = (ClockLane.clock() - ClockLane.lastDone(name)).let { it >= 0 && it < ClockLane.RECENT_MS }
        try {
            // The lane's run under way waited for (within the bound); then this pass's own run, unless a run completed just now.
            // A run of its own that failed is the next pass's (and the lane's next round's) to try again, as before.
            for (attempt in 1..2) {
                if (left() <= 0) break
                if (!sup.busy(name) && recent()) break
                val laneRun = sup.busy(name)
                sup.group(ClockLane.PASS_GROUP, listOf(ClockLane.step(context, name, s, mode)), left().coerceAtLeast(1L))
                while (sup.busy(name) && left() > 0) kotlinx.coroutines.delay(200)
                if (!laneRun || sup.busy(name)) break
            }
        } finally {
            Heartbeat.stepEnd()
        }
    }

    /**
     * 19 Nov 2026 (second review: arms could enter while this pass's loss limit was still running, after the pass moved on from it at
     * [ClockLane.PASS_WAIT_MS]): before an arms group, a loss-limit run under way (this pass's or the clock lane's) is waited for,
     * until it is [maxMs] old at most (and [maxMs] of waits here), as the old one-after-another pass waited for it; past that the pass
     * goes on and the diary says so. True when none was running at the end. No new skip: the arms' own gates read the stop as before.
     */
    internal suspend fun awaitLossLimit(maxMs: Long = LOSS_BEFORE_ARMS_MS): Boolean {
        val sup = WatchWorkers.supervisor ?: return true
        // 19 Nov 2026 (third review): already tripped today, nothing to wait for - the arms' gates read the stop (memory), and the
        // groups also run the exits of positions still open, which must never wait on the limit's sales.
        if (runCatching { com.optionslab.app.data.LossBreaker.trippedToday() }.getOrDefault(false)) return true
        var waited = 0L
        while (sup.busy(ClockLane.LOSS)) {
            // Bounded by the run's own age too (review): a hung run holds the arms [maxMs] in all, never [maxMs] before each group
            // of every pass.
            val started = ClockLane.lossStartedAt
            val age = if (started > 0L) ClockLane.clock() - started else 0L
            if (waited >= maxMs || age >= maxMs) {
                if (started != lossToldFor) {
                    lossToldFor = started
                    runCatching { Heartbeat.diary("the arms went on after waiting ${maxMs / 1000} s for the daily loss limit's run to end") }
                }
                return false
            }
            kotlinx.coroutines.delay(100); waited += 100
        }
        return true
    }

    /**
     * 19 Nov 2026 (second review: the stop rescue now runs on its own, beside the square-offs): [body] once no square-off holds the
     * turn ([ClockLane.squareOffRunning]), waited for [maxMs] at most (counted in waits); still held then, skipped - the next pass
     * looks again. True when [body] ran. 19 Nov 2026 (third review): a look, then the run - not a lock: a square-off that starts just
     * after the look can run beside the rescue (the square-off cancels a stop resting on what it sells, and the rescue's next read sees
     * the position gone).
     */
    internal suspend fun afterSquareOffs(maxMs: Long = RESCUE_WAIT_MS, body: suspend () -> Unit): Boolean {
        var waited = 0L
        while (ClockLane.squareOffRunning()) {
            if (waited >= maxMs) return false
            kotlinx.coroutines.delay(100); waited += 100
        }
        body()
        return true
    }

    /** 19 Nov 2026: the longest the stop rescue waits for a square-off holding the turn ([afterSquareOffs]). */
    private const val RESCUE_WAIT_MS = 20_000L

    /** The loss-limit run the arms last told the diary they went on without (its start; one line per hung run). */
    @Volatile private var lossToldFor = 0L

    /** 19 Nov 2026: the longest the arms wait for a loss-limit run under way ([awaitLossLimit]), counted from its start. */
    private const val LOSS_BEFORE_ARMS_MS = 30_000L

    /**
     * 18 Nov 2026 (audit): a step that may wait long and places nothing the pass's later steps need (the stop rescue, the trailing
     * stops, the shadow arms): in the service started in a job of its own that the pass never waits on, one at a time
     * ([com.optionslab.ira.Supervisor.kick], as [com.optionslab.app.data.ManualCover.kick]); outside it (a test's pass) here, in order.
     */
    private suspend fun detached(lanes: CoroutineScope?, name: String, body: suspend () -> Unit) {
        val sup = WatchWorkers.supervisor
        if (lanes == null || sup == null) { step(name) { body() }; return }
        try {
            sup.kick(AFTER_MONEY, listOf(com.optionslab.ira.Supervisor.Step(name, body)))
        } catch (e: kotlinx.coroutines.CancellationException) {
            if (!passActive()) throw e
        } catch (e: Throwable) {
            stepFailed(name, e)
        }
    }

    /**
     * 18 Nov 2026 (review): when (elapsedRealtime) this pass started waiting on an arms group, 0: none. Memory only. The clock lane
     * reads it ([armsBusy]) and leaves its square-offs to the pass meanwhile, so they never run beside the arms' own exits that the
     * pass runs just before them (as in the pass, one after the other).
     */
    @Volatile private var armsPhaseAt = 0L

    private suspend inline fun armsPhase(service: Boolean, block: () -> Unit) {
        if (!service) { block(); return }
        awaitLossLimit()
        armsPhaseAt = android.os.SystemClock.elapsedRealtime().coerceAtLeast(1L)
        try { block() } finally { armsPhaseAt = 0L }
    }

    /** The pass is waiting on an arms group, for less than [ClockLane.ARMS_YIELD_MS] (a stuck arm never holds the lane back longer). */
    internal fun armsBusy(nowEl: Long = android.os.SystemClock.elapsedRealtime()): Boolean =
        armsPhaseAt.let { it != 0L && nowEl - it in 0 until ClockLane.ARMS_YIELD_MS }

    /** The supervisor group of the steps after the money steps that the pass never waits on. */
    private const val AFTER_MONEY = "after the money steps"
    /** 18 Nov 2026 (audit): the longest the pass waits for the position cards (they only read and post notices). */
    private const val CARDS_BOUND_MS = 20_000L

    /**
     * Smart scheduling (10 Oct): in the service ([smart]), the arms the scheduler finds due ([com.optionslab.app.data.SmartWorkers.dueSteps]:
     * every one while anything is held; else each on its own wake rules, counted); outside it (a test's pass) all of them, as before.
     */
    private fun armsDue(smart: Boolean, steps: List<com.optionslab.ira.Supervisor.Step>): List<com.optionslab.ira.Supervisor.Step> =
        if (!smart) steps else runCatching { com.optionslab.app.data.SmartWorkers.dueSteps(steps) }.getOrDefault(steps)

    /**
     * The safety-net round with nothing held (10 Oct, smart scheduling): paper fills, then only the arms the scheduler finds due
     * (a candle closed for them, an order update, a position change, a news window) - usually none, then nothing runs at all.
     * Stops and exits are not here: nothing is held (anything held runs the 15-second stop check instead).
     */
    internal suspend fun dueRound(context: Context) {
        armBooksRead()
        val late = ArrayList<com.optionslab.ira.Supervisor.Step>()
        val all = listOfNotNull(
            com.optionslab.ira.Supervisor.Step("ORB arms") { com.optionslab.app.data.OrbArms.tick() },
            // 30 Oct: the ORB family's switched-off shadow in the late job, after the stops ([OffShadow.runLate]).
            split(false, late, com.optionslab.ira.Supervisor.Step("ORB arms (switched off: shadow)") { com.optionslab.app.data.OrbArms.shadowTick() }),
            split(com.optionslab.app.data.NightArm.realDue(), late, if (com.optionslab.app.data.NightArm.realDue() || com.optionslab.app.data.NightArm.wantsPass()) com.optionslab.ira.Supervisor.Step("Night (R3)") { com.optionslab.app.data.NightArm.tick() } else null),
            split(com.optionslab.app.data.VixDivArm.realDue(), late, if (com.optionslab.app.data.VixDivArm.realDue() || com.optionslab.app.data.VixDivArm.wantsPass()) com.optionslab.ira.Supervisor.Step("VIX divergence") { com.optionslab.app.data.VixDivArm.tick() } else null),
            // 15 Oct: the Hero ₹1,000 ticket only when it needs a pass (a ticket held, or 12:25-12:33 switched on): never a round by itself.
            split(com.optionslab.app.data.HeroTicketArm.realDue(), late, if (com.optionslab.app.data.HeroTicketArm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.HERO_TICKET) { com.optionslab.app.data.HeroTicketArm.tick() } else null),
            // 21 Oct: FT3 (paper, Boss's choice; R98e failed): its exit, and its 5-minute marks 11:00-12:55 on expiry days (only when it needs a pass).
            split(com.optionslab.app.data.Ft3Arm.realDue(), late, if (com.optionslab.app.data.Ft3Arm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.FT3) { com.optionslab.app.data.Ft3Arm.tick() } else null),
            split(com.optionslab.app.data.PassedArmsHost.realDue(), late, if (com.optionslab.app.data.PassedArmsHost.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.PASSED_ARMS) { com.optionslab.app.data.PassedArmsHost.tick() } else null),
            // 25 Oct: ntfy alerts (paper by default): only when it needs a pass (a trade held, or a message waiting to be decided).
            if (com.optionslab.app.data.NtfyArm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.NTFY) { com.optionslab.app.data.NtfyArm.tick() } else null,
            // 28 Oct: IraThinker's flow (paper, index options only): only when it needs a pass (a trade held, or on in its hours).
            split(com.optionslab.app.data.FlowArm.realDue(), late, if (com.optionslab.app.data.FlowArm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.FLOW) { com.optionslab.app.data.FlowArm.tick() } else null),
            split(com.optionslab.app.data.S5Arm.realDue(), late, if (com.optionslab.app.data.S5Arm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.S5) { com.optionslab.app.data.S5Arm.tick() } else null),
            split(com.optionslab.app.data.CisdArm.realDue(), late, if (com.optionslab.app.data.CisdArm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.CISD) { com.optionslab.app.data.CisdArm.tick() } else null),
            // 14 Dec 2026: Quiet-day Breakout (paper, Boss's exception): its exits, and its 1-minute looks 09:20-14:33 (only when it needs a pass).
            split(com.optionslab.app.data.QuietBreakoutArm.realDue(), late, if (com.optionslab.app.data.QuietBreakoutArm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.QBO) { com.optionslab.app.data.QuietBreakoutArm.tick() } else null),
            // 30 Oct: the switched-off shadow's would-be trades (only when one is open): priced, never an order.
            split(false, late, if (com.optionslab.app.data.OffShadow.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.OFF_SHADOW) { com.optionslab.app.data.OffShadow.watch() } else null),
            com.optionslab.ira.Supervisor.Step("Pine scripts") { com.optionslab.app.data.PineAuto.tick() },
            com.optionslab.ira.Supervisor.Step("MCX paper arms") { com.optionslab.app.data.McxPaperArms.tick() },
            split(false, late, com.optionslab.ira.Supervisor.Step("MCX paper arms (switched off: shadow)") { com.optionslab.app.data.McxPaperArms.tick(shadow = true) }),
            // 21 Oct, review: started in its own job ([com.optionslab.app.data.McxNr7Record.kick]); this group never waits for its reads.
            com.optionslab.ira.Supervisor.Step("NR7 crude (record only)") { com.optionslab.app.data.McxNr7Record.kick() },
            com.optionslab.ira.Supervisor.Step("Forge ideas") { com.optionslab.app.data.GrammarArm.tick() },
        )
        // 30 Oct: the switched-off arms' shadow passes in their own job, never in this round ([split]); on their own wake rules.
        com.optionslab.app.data.OffShadow.runLate(armsDue(true, late))
        val due = armsDue(true, all)
        if (due.isEmpty()) return
        step("safety net: paper orders") { paperEvents(context, com.optionslab.app.data.Paper.tick()) }
        together("safety-net round", due, WatchWorkers.ARMS_WAIT_MS, inOrder = false)
    }

    /** 30 Oct: each arm's book read once (a restart) before [split] asks what it holds and whether it is on (memory after that). */
    internal suspend fun armBooksRead() {
        for (read in listOf<suspend () -> Unit>(
            { com.optionslab.app.data.NightArm.ensureRead() }, { com.optionslab.app.data.VixDivArm.ensureRead() },
            { com.optionslab.app.data.HeroTicketArm.ensureRead() }, { com.optionslab.app.data.Ft3Arm.ensureRead() },
            { com.optionslab.app.data.PassedArmsHost.ensureRead() }, { com.optionslab.app.data.FlowArm.ensureRead() },
            { com.optionslab.app.data.S5Arm.ensureRead() }, { com.optionslab.app.data.CisdArm.ensureRead() },
            { com.optionslab.app.data.QuietBreakoutArm.ensureRead() },
        )) try { read() } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Throwable) { stepFailed("arm books", e) }
    }

    /**
     * 30 Oct (CI review; CLAUDE.md "open positions come first"): an arm's [step] stays in the pass when it has real work ([real]:
     * switched on, or holding); switched off and flat it only decides for the switched-off shadow, so it is added to [late] instead
     * ([com.optionslab.app.data.OffShadow.runLate], after the stops, never waited on). Memory only.
     */
    internal fun split(real: Boolean, late: MutableList<com.optionslab.ira.Supervisor.Step>, step: com.optionslab.ira.Supervisor.Step?): com.optionslab.ira.Supervisor.Step? =
        when { step == null -> null; real -> step; else -> { late += step; null } }

    /** Is the coroutine running this pass still active (false: it was cancelled, and a cancellation must go up)? */
    private suspend fun passActive(): Boolean = kotlinx.coroutines.currentCoroutineContext()[Job]?.isActive ?: true

    /** When each step last failed: the diary gets one line a minute per step at most. */
    private val failedAt = java.util.concurrent.ConcurrentHashMap<String, Long>()

    /** A step that threw: the diary gets where and the exception's class only, never its message (it can carry a URL or a token). */
    fun stepFailed(name: String?, e: Throwable) {
        val now = System.currentTimeMillis()
        val key = name ?: "pass"
        val prev = failedAt[key]
        if (prev != null && now - prev < 60_000) return
        failedAt[key] = now
        Heartbeat.diary(com.optionslab.ira.WatchHealth.failure(name, e.javaClass.name))
    }

    // ---- network warm-ups, off the watch's path ----------------------------------------------------------------------

    /**
     * The relay's SSH connect (15 s when the server does not answer, as on 5 Oct: every connect timing out at port 22)
     * and the order route's warm-up ran INSIDE every pass, before the stops, in Paper mode too: with the relay down each
     * pass waited on them. They run here instead, one at a time, never awaited by the watch, and a relay that fails is
     * tried again after 2, 4, 8, then every 10 minutes (not every minute). An order still connects the relay itself.
     */
    private val warmScope = CoroutineScope(SupervisorJob() + Dispatchers.IO + com.optionslab.app.data.ScopeGuard.handler("Jobs.warmScope"))
    @Volatile private var warmJob: Job? = null
    @Volatile private var relayFails = 0
    @Volatile private var relayTriedAt = 0L

    /**
     * The relay's part of [warmRoutes] (market hours, a background thread). Switched off ([enabled] false): self-healing is
     * told there is no relay, so a "relay down" from before never keeps refusing live entries that now go direct (review
     * G8-3). On: a ping when its gap has passed and its breaker lets one through (review G8-7: the breaker's pause, which
     * Autopilot may tune, now acts), the result its health (two failed pings in a row: new live entries wait at the door).
     */
    internal fun relayLook(enabled: Boolean, now: Long = System.currentTimeMillis(), warm: () -> Boolean = { com.optionslab.app.data.Relay.warm() }) {
        val sw = com.optionslab.app.data.SmartWorkers
        if (!enabled) { relayFails = 0; sw.relaySample(true, enabled = false); return }
        if (now - relayTriedAt < com.optionslab.ira.WatchHealth.warmGapMs(relayFails)) return
        if (!runCatching { sw.health.allow(com.optionslab.ira.SelfHeal.Dep.RELAY, now) }.getOrDefault(true)) return
        relayTriedAt = now
        val ok = runCatching { warm() }.getOrDefault(false)
        relayFails = if (ok) 0 else relayFails + 1
        sw.relaySample(ok, enabled = true)
    }

    /** TEST ONLY. */
    internal fun resetRelayForTest() { relayFails = 0; relayTriedAt = 0L }

    private fun warmRoutes(s: AppSettings) {
        if (warmJob?.isActive == true) return
        warmJob = warmScope.launch {
            val m = com.optionslab.app.data.Market
            if (m.isOpen()) relayLook(com.optionslab.app.data.Relay.enabled)
            // A bot's entry or exit then finds a pooled connection through the relay and a fresh static-IP reading, not handshakes.
            if (s.live && m.isOpen() && com.optionslab.app.data.Broker.loggedIn) runCatching { com.optionslab.app.data.Broker.warmOrderRoute() }
            // Order speed (9 Oct): the relay's round trip (the warm-up above times it; in Paper mode a read through the relay
            // times it too) and the same read straight to Zerodha, each at most once a minute in market hours, in the background.
            if (m.isOpen() && com.optionslab.app.data.Broker.loggedIn) {
                if (!s.live && com.optionslab.app.data.Relay.enabled) runCatching { com.optionslab.app.data.Broker.warmOrderRoute(entry = false) }
                runCatching { com.optionslab.app.data.Broker.pingDirect() }
            }
        }
    }

    // ---- the words-only lane -----------------------------------------------------------------------------------------

    /**
     * Jarvis's words-only checks (news, patterns, coaching, reviews: they say things or ask first; none places, changes
     * or closes an order by itself) read the news, candles and Zerodha over the network. They ran inside the pass, in
     * front of the stops; now they run in a lane of their own, one round at a time, never awaited by the watch: a slow
     * feed delays a remark, never a stop or the dead-man's beat.
     */
    @Volatile private var wordsJob: Job? = null
    @Volatile private var wordsSince = 0L
    @Volatile private var wordsStuckTold = 0L
    @Volatile private var wordsStep: String? = null
    /** The words step that ran last (kept after the round ends, unlike [wordsStep]): named when the round fails as a whole. */
    @Volatile internal var wordsLastStep: String? = null
        private set
    /** When the slow group of words last ran ([com.optionslab.ira.WordsPace]). */
    @Volatile private var wordsSlowAt = 0L
    /** The words lane's pace at its last round (true = quiet) and when that was - for the diagnostics' "Battery:" line. */
    @Volatile private var wordsQuietLast = false
    @Volatile private var wordsPaceAt = 0L

    /** The words lane's pace now: true quiet, false every round, null when it has not run in the last 5 minutes. */
    fun wordsQuietNow(): Boolean? =
        if (wordsPaceAt > 0L && System.currentTimeMillis() - wordsPaceAt in 0L..5 * 60_000L) wordsQuietLast else null

    /**
     * Battery (round 2): the screen off and nothing held or armed - the words lane's slow group and the news go slower
     * ([com.optionslab.ira.WordsPace]). Anything unknown counts as not quiet: the pace stays as before.
     */
    private suspend fun wordsQuiet(): Boolean {
        val ctx = com.optionslab.app.ira.IraHub.appContext() ?: return false
        val screen = Battery.screenOn(ctx)
        if (screen) return false
        val held = PositionCards.anyOpen || com.optionslab.app.data.OrbArms.holdingHint || com.optionslab.app.data.Strategies.runningHint ||
            runCatching { Ledger.openTicket() != null }.getOrDefault(true) ||
            runCatching { com.optionslab.app.data.Paper.state.positions.any { it.quantity != 0 } }.getOrDefault(true)
        if (held) return false
        val pine = runCatching { com.optionslab.app.data.PineScripts.items.value.any { it.auto.on } }.getOrDefault(true)
        // The arms' lock may be held by their tick across a network read: a short wait, else "unknown" (not quiet).
        val orb = if (pine) true else kotlinx.coroutines.withTimeoutOrNull(2_000) {
            runCatching { com.optionslab.app.data.OrbArms.anyArmed() }.getOrNull()
        }
        return com.optionslab.ira.WordsPace.quiet(screenOn = false, held = false, armed = orb)
    }

    private fun wordsLane(scope: CoroutineScope) {
        if (wordsJob?.isActive == true) {
            // One round stuck for 5 minutes is worth a line in the diary (once per round), not a stop.
            if (System.currentTimeMillis() - wordsSince > 5 * 60_000 && wordsStuckTold != wordsSince) {
                wordsStuckTold = wordsSince
                Heartbeat.diary("Jarvis's words-only checks have waited over 5 min on ${wordsStep ?: "a network call"} (stops are not affected)")
            }
            return
        }
        wordsSince = System.currentTimeMillis()
        wordsJob = scope.launch(Dispatchers.IO) {
            com.optionslab.app.data.Broker.passBegin()
            try { wordsSteps() } finally { com.optionslab.app.data.Broker.passEnd(); wordsStep = null }
        }
    }

    private suspend inline fun word(name: String, block: () -> Unit) {
        wordsStep = name
        wordsLastStep = name
        val t0 = System.currentTimeMillis()
        try {
            block()
        } catch (e: kotlinx.coroutines.CancellationException) {
            // Passed on only when the lane itself was cancelled; one from inside the check is kept, the round goes on.
            if (!passActive()) throw e
            stepFailed("Jarvis $name", e)
        } catch (e: Throwable) {
            stepFailed("Jarvis $name", e)
        } finally {
            WatchWorkers.timed("Jarvis $name", System.currentTimeMillis() - t0)
        }
    }

    @Volatile internal var wordsRoundAt = 0L

    /**
     * 21 Oct: the most the words round's two slowest steps (the pattern check, the candle expert) may take each, so the round
     * (5 minutes in all) never times out on them. Words only: the position watch never waits on the words worker.
     */
    internal const val WORD_SLOW_STEP_MS = 90_000L

    /**
     * The words worker's pace (10 Oct): a round a minute in NSE's session (two with the battery saver on), as the pass gave
     * it; null (asleep) outside it.
     */
    internal fun wordsDelay(context: Context?): Long? {
        // 16 Oct (R63's note: "Jarvis's background round sleeps after 15:40, so MCX evening positions are not watched"): the
        // words round also runs in MCX's hours while something is held or working there. Words only; the exits themselves
        // are the MCX pass's, at its full 15 s.
        val mcxHeld = { runCatching { com.optionslab.app.data.McxMarket.isOpen() && com.optionslab.app.data.McxMarket.heldQuick() }.getOrDefault(false) }
        if (!wordsDue(Market.isTradingDay() && Market.minuteNow() in Market.OPEN..Market.foClose(), mcxHeld)) return null
        val normal = if (WatchWorkers.saver(context)) 120_000L else 60_000L
        // Battery audit (27 Oct): with nothing held, the words round goes every 2 minutes with the screen off and every 5 on a
        // low battery or under the saver ([com.optionslab.ira.AnalysisRest]); words only, so no stop or exit waits on it. With
        // anything held (paper or live, NSE or MCX) it keeps its minute, as before.
        val held = runCatching { com.optionslab.app.data.HeldNow.any(mcxLive = true) }.getOrDefault(true)
        val every = com.optionslab.ira.AnalysisRest.wordsMs(Battery.analysisPace(context, held), normal)
        return (every - (System.currentTimeMillis() - wordsRoundAt)).coerceIn(0L, every)
    }

    /** The words round is due: NSE's session, or (asked only outside it) MCX open with something held or working there. */
    internal fun wordsDue(nseSession: Boolean, mcxHeld: () -> Boolean): Boolean = nseSession || mcxHeld()

    /** One round of Jarvis's words-only checks as the lowest-priority worker: its Zerodha reads go last in the budget. */
    internal suspend fun wordsRound() {
        wordsRoundAt = System.currentTimeMillis()
        runCatching { BatteryMeter.meter.count(com.optionslab.ira.LoopMeter.WORDS_ROUNDS) }
        wordsSince = wordsRoundAt
        kotlinx.coroutines.withContext(com.optionslab.app.data.Broker.Lane(com.optionslab.ira.RateGate.Priority.ANALYSIS)) {
            com.optionslab.app.data.Broker.passBegin()
            try { wordsSteps() } finally { com.optionslab.app.data.Broker.passEnd(); wordsStep = null }
        }
    }

    private suspend fun wordsSteps() {
        // The safety words first in each round (a position eating the loss limit, MIS before 15:10, the 14:45 health
        // check, the expiry heads-up, the feed or the relay stopped, overtrading, a bot misbehaving): never behind a slow
        // pattern, news or candle read.
        // Jarvis: one position losing a big share of Boss's daily loss limit, or a sold option mostly decayed (words only).
        word("heads-up") { com.optionslab.app.ira.IraCoach.headsUpWatch() }
        // Jarvis: open Zerodha MIS positions named at 15:10, before Zerodha's own square-off (words only).
        word("MIS word") { com.optionslab.app.ira.IraCoach.misWatch() }
        // Jarvis: 14:45 on a day a position expires, the position health check in the chat and a few words (counts only).
        word("position health") { com.optionslab.app.ira.IraCoach.healthWatch() }
        // Jarvis: the 14:55 expiry heads-up; live prices that stopped.
        word("expiry preview") { com.optionslab.app.ira.IraHub.expiryPreview() }
        word("feed watch") { com.optionslab.app.ira.IraHub.feedWatch() }
        // Jarvis: the static-IP relay server not answering is told before a login or an order fails on it.
        word("relay watch") { com.optionslab.app.ira.IraCoach.relayWatch() }
        // Jarvis: too many trades too fast.
        word("overtrading") { com.optionslab.app.ira.IraCoach.overtradeWatch() }
        // Round 4: the app's books against Zerodha's (this round's own positions read; report only, never an order).
        word("zerodha sync") { com.optionslab.app.data.ZerodhaSync.check() }
        // The Trend watch (16 Oct, research R63): every open position's and pending order's underlying judged on its completed
        // bars - notes for all; the Hero ticket's paper legs sold on a T3 turn through the arm's own exit (a request in memory).
        // Early in the round, with the safety words: never on the order or tick path, never slowing a stop or exit.
        word("Trend watch") { com.optionslab.app.data.TrendWatchHost.watch() }
        // Battery (round 2): with the screen off and nothing held or armed, the slow group below runs every 3 minutes and
        // the news every 10 (every 20 until Boss asks about the news that day, round 6); the safety words above and the time-bound checks run every round as before.
        val quiet = wordsQuiet()
        val nowMs = System.currentTimeMillis()
        wordsQuietLast = quiet; wordsPaceAt = nowMs
        val slow = com.optionslab.ira.WordsPace.slowDue(quiet, nowMs, wordsSlowAt)
        if (slow) wordsSlowAt = nowMs
        // Battery (round 6): quiet and no news question today, every 20 minutes (anything held: every round, as before).
        val newsDue = com.optionslab.ira.WordsPace.newsDueUnasked(quiet, com.optionslab.app.ira.IraHub.newsAskedToday(), nowMs,
            com.optionslab.app.ira.IraHub.state.value.newsAt?.toEpochMilli())
        // Jarvis: a strategy of Boss's behaving unusually against its tested record - told once a day without amounts,
        // stopping it asked first (reads the app's own books, every five minutes at most).
        word("bot review") { com.optionslab.app.ira.IraBots.watch() }
        // Jarvis: an arm with 15+ closed paper trades and a net below zero after charges - switching it off is asked
        // (Boss's 06 Oct rule; by itself only with automatic stops chosen in chat). Never arms anything.
        word("arm cutoff") { com.optionslab.app.ira.IraBots.cutoffLosers() }
        // Jarvis: a shadow at 60 closed trades, net above zero and PF 1.2 or more - re-arming its arm with it on
        // paper is asked, once (never done by itself).
        word("shadow promotion") { com.optionslab.app.ira.IraBots.shadowPromotions() }
        // Jarvis: every 15 minutes in market hours, Jarvis looks for a pattern worth a strategy and notifies it.
        // 21 Oct (Boss's diagnostics: max 6 min 44 s, the worker timed out): bounded here, and its two-year lab is now its own job.
        word("pattern check") { kotlinx.coroutines.withTimeoutOrNull(WORD_SLOW_STEP_MS) { com.optionslab.app.ira.IraHub.backgroundCheck() } }
        // Jarvis: the news every 5 minutes, judged for your arms and positions.
        if (newsDue) word("news") { com.optionslab.app.ira.IraHub.newsWatch() }
        // Jarvis: the candle-pattern expert at each 5- and 15-minute close; a qualifying pattern becomes a trade to approve.
        word("candle expert") { kotlinx.coroutines.withTimeoutOrNull(WORD_SLOW_STEP_MS) { com.optionslab.app.ira.IraHub.expertWatch() } }
        word("ORB coach") { com.optionslab.app.ira.IraCoach.orbWatch() }
        word("moments") { com.optionslab.app.ira.IraCoach.momentsWatch() }
        // Jarvis: the price nearing a Liquidity 15+5 entry level with room (09:20-14:00, the arm armed): one line a level a day.
        word("liquidity heads-up") { com.optionslab.app.ira.IraLiquidity.watch() }
        // Jarvis: each closed Liquidity 15+5 trade against its research - one chat line a trade, never spoken (words only).
        word("trade lessons") { com.optionslab.app.ira.IraTradeLessons.watch() }
        // Jarvis: a paper arm's live-vs-backtest verdict changed (or reached 20 trades; 40 and 60 for Solo) - one chat note
        // an arm, the round after its trade closed (words only; nothing is switched, sized or changed).
        word("forward-test watch") { com.optionslab.app.ira.IraForwardWatch.watch() }
        // Jarvis: Saturday morning, once a week, Liquidity 15+5's patterns when 10+ paper trades closed since the last look
        // (words only; nothing is switched, sized or changed). The lane rarely runs on a Saturday: the closed day's morning
        // and the hourly study worker call it too.
        word("what's working") { com.optionslab.app.ira.IraLiquidityInsight.watch() }
        // Jarvis: from 15:45 on a trading day, tomorrow's plan in the chat - once a day (words only; nothing is armed or changed).
        word("tomorrow's plan") { com.optionslab.app.ira.IraTomorrow.watch() }
        // Jarvis: 09:20-09:25 on a trading day, the opening read in the chat - once a day (words only; nothing is armed or changed).
        word("opening read") { com.optionslab.app.ira.IraOpening.watch() }
        // Jarvis: on an index's expiry day, the straddle's decay, spot against max pain and the last hour, at set times.
        word("expiry watch") { com.optionslab.app.ira.IraCoach.expiryWatch() }
        // Jarvis (14 Oct, Boss approved): 10:00-10:15 on a trading day, the morning gamma line once - R28's dealer GEX from the
        // chain already in memory; information only, never a trade signal (nothing is armed, sized or changed).
        word("gamma line") { com.optionslab.app.data.GammaMorningHost.watch() }
        // The OI-wall check in SHADOW (14 Oct, Boss approved; R26 rule P): expiry days only, 11:59-15:21, from memory; a record
        // and one evening line, never an order or an alert. Any other day: one look at the calendar.
        word("OI-wall shadow") { com.optionslab.app.data.OiWallShadowHost.watch() }
        // The Watchlist in SHADOW (15 Oct, Boss: "Both"): research's near misses followed from 09:20, priced with the paper costs; a
        // record and one evening line, never an order or an alert.
        word("Watchlist (shadow)") { com.optionslab.app.data.WatchlistHost.watch() }
        // 25 Oct: ntfy alerts' reader started (on, a topic set, in hours) or stopped - its own background coroutine; never here.
        // 26 Oct: its own supervisor ([com.optionslab.app.data.NtfyReader.supervise]) does this every few seconds; this is a spare.
        if (!com.optionslab.app.BuildConfig.GOLD) word("ntfy reader") { com.optionslab.app.data.NtfyReader.ensure() }
        word("VIX") { com.optionslab.app.ira.IraCoach.vixWatch() }
        // Jarvis: a sharp move within minutes - what coincided with it (headlines, VIX, the other indices), timing only.
        word("sharp move") { com.optionslab.app.ira.IraCoach.sharpMoveWatch() }
        // Jarvis: the opening gap plan.
        word("gap") { com.optionslab.app.ira.IraCoach.gapWatch() }
        // Jarvis: not logged in to Zerodha a few minutes before the open while something needs it - said once.
        word("login watch") { com.optionslab.app.ira.IraCoach.loginWatch() }
        // Jarvis: Boss's usual market question at its usual hour, answered unasked (once a day each).
        word("usual question") { com.optionslab.app.ira.IraCoach.usualWatch() }
        // Jarvis: the morning plan - the paper arms fitted to the market's regime.
        word("day plan") { com.optionslab.app.ira.IraCoach.dayPlanWatch() }
        // Jarvis: his own plan for the day - made each morning, worked through at each item's time (words, study, paper only).
        word("agenda") { com.optionslab.app.ira.IraAgenda.watch() }
        // Jarvis: Boss's goals over days - close, broken or met is told once a day.
        if (slow) word("goals") { com.optionslab.app.ira.IraGoals.watch() }
        // Jarvis: Boss's own words (a rule he asked me to remember, his trade goal) against today's trades - pointed out
        // once each, gently, on an unlocked phone only (words only).
        if (slow) word("Boss's rules") { com.optionslab.app.ira.IraCoach.wordsWatch() }
        // Jarvis: the paper tests against each arm's own backtest - a pass, or a record outside its range, is told once (nothing switched).
        if (slow) word("paper tests") { com.optionslab.app.ira.IraExpert.watch() }
        // Jarvis: the day's target reached; a trade of yours going nowhere is offered a close (asked first).
        if (slow) word("day target") { com.optionslab.app.ira.IraJournal.targetWatch() }
        if (slow) word("stale trades") { com.optionslab.app.ira.IraJournal.staleWatch() }
        // Jarvis: each bot's switch and whether it ended the day down or up (names and signs only) - a record only.
        if (slow) word("bot switches") { com.optionslab.app.ira.IraBots.noteSwitches() }
        // Jarvis: the market alerts found in this round said as one line - one per move, a few an hour (last, so it
        // carries this round's alerts).
        word("airtime") { com.optionslab.app.ira.IraAirtime.flush() }
    }

    /**
     * The steps that protect money: fills, the daily loss limit, bot exits, stops and targets,
     * the expiry square-off and strategy risk. Run first in every pass, so a slow quote or
     * chart fetch never holds them up - and since 5 Oct nothing here waits on the relay or on Jarvis's words.
     */
    private suspend fun riskSteps(context: Context, s: AppSettings, lanes: CoroutineScope?) {
        // Zerodha's live price stream (Live mode, logged in, market hours): starts its own loop, never waits on it.
        step("live price stream") { com.optionslab.app.data.KiteStream.ensure() }
        // The static-IP relay and the order route: connected ahead of the first order, in the background ([warmRoutes]).
        warmRoutes(s)
        // Paper account (also used by paper strategy runs in LIVE mode): resting orders fill, MIS squares off, expiries settle.
        // The safety steps first, in order (10 Oct: their Zerodha requests go first, and Jarvis's model gives way meanwhile).
        safely {
            step("paper orders") { paperEvents(context, com.optionslab.app.data.Paper.tick()) }
            // 16 Oct: an arm's paper position with no record in its arm's book is taken back (or protected) before the arms run.
            step("unwatched positions") { com.optionslab.app.data.OrphanWatch.run(context) }
            // One daily loss limit over every bot: past it, all of them sell and stop for the day.
            // 18 Nov 2026 (audit): also the clock lane's every 15 s ([ClockLane]); here as the same step, waited on at most
            // [ClockLane.PASS_WAIT_MS], so a slow read in it never holds this pass for minutes.
            clockStep(context, s, ClockLane.LOSS, inOrder = lanes == null)
            // The guards as they stand now, in the shared state (memory: the settings and the breaker's record).
            runCatching { com.optionslab.app.data.AppState.refreshGuards() }
        }
        // 18 Oct, review: while anything is held each arms group is waited on 10 s, not 45 (a slow arm finishes by itself), so
        // the stops and targets below and the 15-second stop check after the pass are never held up long behind it.
        val armsWait = WatchWorkers.armsWaitMs(WatchWorkers.heldQuick())
        // 30 Oct (CI review): the arms switched off and flat only decide for their shadow: handed over here ([split]) and started
        // after the stops and targets below, in their own job the pass never waits on ([com.optionslab.app.data.OffShadow.runLate]).
        val late = ArrayList<com.optionslab.ira.Supervisor.Step>()
        armBooksRead()
        // The arms side by side (10 Oct), each under its own lock as before; every new position still goes through the one
        // entry door and the one-index claims. Outside the service (a test's pass) one after another, in this order.
        // 18 Nov 2026 (review): while this pass waits on an arms group, the clock lane leaves its square-offs to this pass for up to
        // [ClockLane.ARMS_YIELD_MS] ([armsPhase]): they still come after the arms' own exits, as they did in the pass.
        armsPhase(lanes != null) { together("arms", armsDue(lanes != null, listOfNotNull(
            // The ORB paper arms: manage open positions, then decide on the last completed 5-minute bar.
            com.optionslab.ira.Supervisor.Step("ORB arms") { com.optionslab.app.data.OrbArms.tick() },
            // 30 Oct: the ORB family's switched-off shadow in the late job, after the stops ([OffShadow.runLate]).
            split(false, late, com.optionslab.ira.Supervisor.Step("ORB arms (switched off: shadow)") { com.optionslab.app.data.OrbArms.shadowTick() }),
            // Night (R3), paper only (08 Oct): its 09:16 sales, and its 15:20 decisions when armed.
            split(com.optionslab.app.data.NightArm.realDue(), late, if (com.optionslab.app.data.NightArm.realDue() || com.optionslab.app.data.NightArm.wantsPass()) com.optionslab.ira.Supervisor.Step("Night (R3)") { com.optionslab.app.data.NightArm.tick() } else null),
            // VIX divergence, paper only (9 Oct, research R1 N13): its exits, and its 10:30-13:30 checks when armed.
            split(com.optionslab.app.data.VixDivArm.realDue(), late, if (com.optionslab.app.data.VixDivArm.realDue() || com.optionslab.app.data.VixDivArm.wantsPass()) com.optionslab.ira.Supervisor.Step("VIX divergence") { com.optionslab.app.data.VixDivArm.tick() } else null),
            // The Hero ₹1,000 ticket, paper only (15 Oct, Boss's choice; R50 failed): its exits, and its 12:30 tickets on expiry days
            // (only when it needs a pass: a ticket held, or 12:25-12:33 switched on).
            split(com.optionslab.app.data.HeroTicketArm.realDue(), late, if (com.optionslab.app.data.HeroTicketArm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.HERO_TICKET) { com.optionslab.app.data.HeroTicketArm.tick() } else null),
            // 21 Oct: FT3 (paper, Boss's choice; R98e failed): its exit, and its 5-minute marks 11:00-12:55 on expiry days (only when it needs a pass).
            split(com.optionslab.app.data.Ft3Arm.realDue(), late, if (com.optionslab.app.data.Ft3Arm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.FT3) { com.optionslab.app.data.Ft3Arm.tick() } else null),
            split(com.optionslab.app.data.PassedArmsHost.realDue(), late, if (com.optionslab.app.data.PassedArmsHost.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.PASSED_ARMS) { com.optionslab.app.data.PassedArmsHost.tick() } else null),
            // 25 Oct: ntfy alerts (paper by default): only when it needs a pass (a trade held, or a message waiting to be decided).
            if (com.optionslab.app.data.NtfyArm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.NTFY) { com.optionslab.app.data.NtfyArm.tick() } else null,
            // 28 Oct: IraThinker's flow (paper, index options only): only when it needs a pass (a trade held, or on in its hours).
            split(com.optionslab.app.data.FlowArm.realDue(), late, if (com.optionslab.app.data.FlowArm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.FLOW) { com.optionslab.app.data.FlowArm.tick() } else null),
            split(com.optionslab.app.data.S5Arm.realDue(), late, if (com.optionslab.app.data.S5Arm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.S5) { com.optionslab.app.data.S5Arm.tick() } else null),
            split(com.optionslab.app.data.CisdArm.realDue(), late, if (com.optionslab.app.data.CisdArm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.CISD) { com.optionslab.app.data.CisdArm.tick() } else null),
            // 14 Dec 2026: Quiet-day Breakout (paper, Boss's exception): its exits, and its 1-minute looks 09:20-14:33 (only when it needs a pass).
            split(com.optionslab.app.data.QuietBreakoutArm.realDue(), late, if (com.optionslab.app.data.QuietBreakoutArm.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.QBO) { com.optionslab.app.data.QuietBreakoutArm.tick() } else null),
            // 30 Oct: the switched-off shadow's would-be trades (only when one is open): priced, never an order.
            split(false, late, if (com.optionslab.app.data.OffShadow.wantsPass()) com.optionslab.ira.Supervisor.Step(com.optionslab.app.data.FastPath.OFF_SHADOW) { com.optionslab.app.data.OffShadow.watch() } else null),
            // Pine scripts set to auto-trade: decide on each completed candle, sell at 15:15.
            com.optionslab.ira.Supervisor.Step("Pine scripts") { com.optionslab.app.data.PineAuto.tick() },
        )), armsWait, inOrder = lanes == null) }
        safely {
            // Stops, trailing stops and targets: one exit filled cancels the other; trails move up.
            step("stops and targets") { com.optionslab.app.data.Protections.tick() }
            // 18 Nov 2026 (audit: the 15:05 square-off ran at 15:12 or later behind a stuck pass): these three run on the clock lane
            // every 15 s by the clock ([ClockLane]), in their one turn; here too, in this order, as the same steps (never two runs of
            // one at once), each waited on at most [ClockLane.PASS_WAIT_MS] (never cut: one still running finishes by itself).
            // Expiry day, 15:05: close every option position expiring today (paper and live, all products).
            // MCX (9 Oct): options closed by 23:00 the day before expiry, delivery futures 5 trading days before (paper and live).
            // 22 Oct: the hard flat-by per segment (NSE index 15:25, stock 15:20, MCX ten minutes before its close): every intraday
            // arm position still open after the arms' own exits, paper and live; the kill switch never stops it.
            // 19 Nov 2026 (second review): the three as one step, in this order ([ClockLane.SQUARE_OFFS]).
            clockStep(context, s, ClockLane.SQUARE_OFFS, inOrder = lanes == null)
        }
        // After the square-off (so what it closed is booked as closed), side by side as above: the MCX paper arms (9 Oct,
        // research M3/M4/M2; paper only, off by default), the Strategy Module (schedules, prices, per-leg and basket risk,
        // exits), and - in Jarvis - his approved news trades and Solo (paper only, Boss's switch); they never go first.
        armsPhase(lanes != null) { together("arms after the square-off", armsDue(lanes != null, listOfNotNull(
            com.optionslab.ira.Supervisor.Step("MCX paper arms") { com.optionslab.app.data.McxPaperArms.tick() },
            split(false, late, com.optionslab.ira.Supervisor.Step("MCX paper arms (switched off: shadow)") { com.optionslab.app.data.McxPaperArms.tick(shadow = true) }),
            // 21 Oct, review: started in its own job ([com.optionslab.app.data.McxNr7Record.kick]); this group never waits for its reads.
            com.optionslab.ira.Supervisor.Step("NR7 crude (record only)") { com.optionslab.app.data.McxNr7Record.kick() },
            com.optionslab.ira.Supervisor.Step("strategies") {
                // 22 Nov 2026 (B6 review): the device check from memory (kept fresh in the background), no scan of its own each pass;
                // with none kept yet (the first pass after a start) it is scanned here once, as before. Asked for only for a live run.
                val liveRun = com.optionslab.app.data.Strategies.runningHint &&
                    try { com.optionslab.app.data.Strategies.anyLiveRunning() } catch (e: kotlinx.coroutines.CancellationException) { throw e }
                    catch (e: Throwable) { true }
                com.optionslab.app.data.Strategies.tickAll(com.optionslab.app.security.Integrity.entryRefusedPass(context, liveRun, s.live && s.allowRealOrders))
            },
            if (com.optionslab.app.BuildConfig.JARVIS) com.optionslab.ira.Supervisor.Step("Jarvis's trades") { com.optionslab.app.ira.IraNewsTrades.tick() } else null,
            if (com.optionslab.app.BuildConfig.JARVIS) com.optionslab.ira.Supervisor.Step("Solo") { com.optionslab.app.ira.IraSolo.tick() } else null,
        )), armsWait, inOrder = lanes == null) }
        com.optionslab.app.data.OffShadow.runLate(armsDue(lanes != null, late))
        // 7 Nov (Boss: "if any manual order is placed, then stoploss and target ... should be placed by the application"): a live
        // option bought by hand that nothing in the app follows gets a stop 5% under its average and a target 10% over it (Boss's
        // switch, on by default). Second review: started in its own job, which the pass never waits on (one at a time), so its reads
        // never hold up the stops, square-offs or arms; what it places goes through the protections' own lock and is watched by the
        // next pass's stops and targets like any protection.
        step("manual positions' stop and target") { com.optionslab.app.data.ManualCover.kick(s) }
        // 18 Nov 2026 (audit: "stop rescue max 8 min 45 s" held the whole pass): the stop rescue and the trailing stops each run in
        // a job of their own that the pass never waits on, one at a time ([detached]); outside the service (a test's pass) here,
        // in order, as before. What they place goes through the protections' own lock, as before.
        // Jarvis: a position with no stop is offered one (or given one, when Boss switched that on).
        // 19 Nov 2026 (second review): not started while a square-off holds the turn (it may be closing the very contract); waited for,
        // bounded ([afterSquareOffs]), then left to the next pass.
        detached(lanes, "stop rescue") { afterSquareOffs { com.optionslab.app.ira.IraHub.rescueWatch() } }
        // Jarvis: your own stops trailed up automatically (Boss's switch).
        detached(lanes, "trailing stops") { com.optionslab.app.ira.IraCoach.trailWatch() }
        // Every open position's notification, with its live P&L and a Close button. 18 Nov 2026 (audit): in the pass as before, but
        // given [CARDS_BOUND_MS] at most (it only reads and posts notices: a read cut short leaves the cards as they were).
        step("position cards") { if (lanes == null) PositionCards.refresh(context) else kotlinx.coroutines.withTimeoutOrNull(CARDS_BOUND_MS) { PositionCards.refresh(context) } }
        // The money steps are done: that is a check, whatever the quotes and Jarvis's words below wait on.
        runCatching { Heartbeat.beat(context) }
        // The research shadows of ORB, ORB Fresh, ORB Sweep, Range Fade and the new candidate: what each rule WOULD have done, at live
        // prices - no order, paper or live (until Boss re-arms one on paper). After the money steps; reads only on a decision.
        // 18 Nov 2026 (audit): in a job of its own, never waited on (no order: research shadows only).
        detached(lanes, "shadow arms") { com.optionslab.app.data.ShadowArms.tick() }
        // The market recorder (Boss's 06 Oct approval): what the app already reads, kept for a later study. It starts its pass
        // in its own scope and returns at once - never awaited, never thrown (only in the service: tests' passes skip it).
        if (lanes != null) runCatching { com.optionslab.app.data.MarketRecorder.kick() }
        // Jarvis's words-only checks in their own lane (outside the service - tests - they run here, in order); since 10 Oct
        // a worker of their own when the watch started one ([wordsRound]).
        if (lanes != null) { if (!WatchWorkers.wordsByWorker) wordsLane(lanes) } else wordsSteps()
    }


    /**
     * One pass of the live watch: index levels, the open ticket's live mark and
     * cushion to breakeven, and every price alarm. Risk alerts fire once each.
     */
    suspend fun watchTick(context: Context, s: AppSettings, fired: MutableSet<String>, lanes: CoroutineScope? = null): Tick {
        // One pass: the words-only checks and the notice's P&L line share one Zerodha positions read (dropped on any
        // order, change or cancel); everything that orders still reads fresh.
        com.optionslab.app.data.Broker.passBegin()
        val t0 = System.currentTimeMillis()
        try {
            return watchTickOnce(context, s, fired, lanes)
        } finally {
            com.optionslab.app.data.Broker.passEnd()
            Heartbeat.stepEnd()
            WatchWorkers.timed(PASS_TOTAL, System.currentTimeMillis() - t0)
        }
    }

    /** The whole pass's time, beside its steps' (the Order speed card says it). */
    const val PASS_TOTAL = "watch pass (total)"

    /**
     * The open paper ticket's risk notices already said (20 Oct; [com.optionslab.ira.TicketRisk]): read from the settings vault
     * once a process (the watch's worker thread), written in the background ([SecurePrefs.putAllSoon]) - never the order path.
     */
    internal object TicketNotices {
        private const val KEY = "ticket.risk.said"
        @Volatile private var said: Set<String>? = null

        fun said(): Set<String> = said ?: com.optionslab.ira.TicketRisk.decode(
            runCatching { com.optionslab.app.security.SecurePrefs.getString(KEY) }.getOrNull()).also { said = it }

        @Synchronized fun add(key: String) {
            val next = said() + key
            said = next
            runCatching { com.optionslab.app.security.SecurePrefs.putAllSoon(mapOf(KEY to com.optionslab.ira.TicketRisk.encode(next))) }
        }

        /** TEST ONLY: forget the memory (the vault's copy stays). */
        fun resetForTest() { said = null }

        /**
         * 26 Oct: "Erase everything" ([com.optionslab.app.data.PersonalStores]): the notices said are forgotten (their settings
         * key goes with [SecurePrefs.wipe]). Memory only, never the vault: the next [said] reads the wiped settings again.
         */
        @Synchronized fun wipe() { said = null }

        /** 26 Oct: whether notices said are still in memory (the erase's tests). Memory only. */
        internal fun holdsForErase(): Boolean = said?.isNotEmpty() == true
    }

    private suspend fun watchTickOnce(context: Context, s: AppSettings, fired: MutableSet<String>, lanes: CoroutineScope?): Tick {
        riskSteps(context, s, lanes)
        Heartbeat.stepBegin("index quotes")
        val open = Ledger.openTicket()
        // The three index quotes at once, each given at most 20 s: a hung feed cannot stall the watch. The
        // Upstox read uses short timeouts and is cancellable mid-read, so the deadline really ends it.
        // Battery (round 2): only the ones something reads this pass - the open ticket's underlying, an enabled alarm
        // on the index, a widget on the home screen. None of them: no read at all (stops and targets never used these).
        val wanted = indexQuotesWanted(context, open?.row?.ticket?.underlying)
        // Battery (round 16): every reader here takes the last price and the change from the open, never the day's
        // high, low or spark - so in Live mode the quote alone, not the day's candles too ([com.optionslab.ira.IndexSpark]).
        val q = kotlinx.coroutines.coroutineScope {
            wanted.map { sym ->
                async(kotlinx.coroutines.Dispatchers.IO) { runCatching { kotlinx.coroutines.withTimeoutOrNull(20_000) { Market.quote(sym, quick = true, spark = false) } }.getOrNull() }
            }.mapNotNull { it.await() }.associateBy { it.symbol }
        }
        // The index quotes feed the alarms, the ticket's risk checks and the widget; the ongoing notice itself
        // carries no market data, only the owner's positions and orders.
        val lines = ArrayList<String>()
        var title = WATCH_TITLE
        var progress = -1
        if (open != null) {
            val tk = open.row.ticket
            val spot = q[tk.underlying]?.last
            val mark = runCatching { Market.markOpenTicket(open) }.getOrNull()
            title = "Paper ${tk.underlying} ${fmtG(tk.strike)} PE" + (mark?.let { " · Rs %+,.0f".format(it) } ?: "")
            if (spot != null) {
                val cushion = (spot - tk.breakeven) / spot
                lines.add(0, "Cushion to breakeven %,.1f pts (%.2f%%)".format(spot - tk.breakeven, 100 * cushion))
                // 0 at the breakeven, 100 at the forward the ticket was priced off.
                progress = (100 * ((spot - tk.breakeven) / (tk.forward - tk.breakeven))).toInt().coerceIn(0, 100)
                // 20 Oct ([com.optionslab.ira.TicketRisk]): each notice once per ticket, kept across a restart (the 13:33
                // restart on 19 Oct said both again); "below" the breakeven, never "-0.12% above"; nothing past its expiry.
                val said = TicketNotices.said()
                for (n in com.optionslab.ira.TicketRisk.due(tk.underlying, tk.side, tk.right, tk.strike, tk.breakeven, tk.expiry, tk.session,
                        Market.today(), spot, s.riskAlertPct, said)) {
                    TicketNotices.add(n.key)
                    Notifier.post(context, n.id, Notifier.RISK, n.title, n.text, "ticket")
                }
            }
        }
        // Alarms on any instrument ("NSE:INFY", "NFO:NIFTY26SEP24500PE") are priced from Zerodha.
        val prices = HashMap(q.mapValues { it.value.last })
        val b = com.optionslab.app.data.Broker
        var accountPnl: Double? = null
        if (s.live && b.loggedIn) {
            Heartbeat.stepBegin("Zerodha quotes and positions")
            val keys = Alarms.all().filter { it.enabled && ':' in it.symbol }.map { it.symbol }.distinct()
            if (keys.isNotEmpty()) runCatching { b.within(20_000) { b.quotes(keys) } }.getOrNull()?.forEach { (k, v) -> prices[k] = v.last }
            // The account's P&L: recorded for the day's curve, and alerted on the owner's levels.
            runCatching { b.within(20_000) { b.passPositionBook() } }.getOrNull()?.also { book ->
                // An open MCX position keeps the watch up through MCX's evening session (9 Oct).
                runCatching { com.optionslab.app.data.McxMarket.noteLive(book.net) }
            }?.takeIf { it.net.isNotEmpty() }?.let { book ->
                com.optionslab.app.data.PnlTracker.record(book.pnl)
                runCatching { com.optionslab.app.data.AppState.publishPnl(book.pnl, null) }
                runCatching { com.optionslab.app.data.DailyPnl.record(true, book.m2m, -1) }
                accountPnl = book.pnl
                // Zerodha's P&L is before charges (as Zerodha shows it); the day's charges, estimated from the trades the
                // app kept today (a vault read: this is the watch's worker thread), follow it. Always the estimate here:
                // this pass reads no order book, so an order placed outside the app (Kite web) since the contract-note
                // ask cannot be seen, and a kept exact figure is never called exact from here (review: the app screen and
                // the 15:45 report, which read the orders, still say the exact one).
                val liveCharges = com.optionslab.app.data.TradeBook.liveChargesOn(Market.today())
                val chargesSaid = com.optionslab.ira.PnlCharges.said(liveCharges, estimate = true)?.let { " ($it)" } ?: ""
                liveCharges?.let { c -> runCatching { com.optionslab.app.widget.IraWidget.charges(context, c, exact = false) } }
                // ... and the calendar's day: a kept exact figure gives way to the estimate - never an unverified one called exact.
                if (liveCharges != null) runCatching { com.optionslab.app.data.DailyPnl.recordCharges(true, liveCharges, exact = false, onlyOverExact = true) }
                lines.add(0, "Positions %s".format(if (s.hideAmountsOnLockScreen) "open: ${book.net.count { it.open }}" else "Rs %+,.0f".format(book.pnl) + chargesSaid))
                pnlAlerts(context, s, book.pnl)
            }
        }
        runCatching { com.optionslab.app.data.Paper.state.positions.count { it.quantity != 0 } }.getOrDefault(0).takeIf { it > 0 }?.let { n ->
            // Battery (round 18): the line and the calendar's kept figure are display only, so they share the price this
            // pass's paper tick, loss limit and cards just read (under 20 s), not a fresh download of each held contract's
            // day of candles ([com.optionslab.ira.NoticePrice]). The stops and limits above read their own, as before.
            runCatching { com.optionslab.app.data.Paper.snapshot(com.optionslab.ira.NoticePrice.REUSE_MS) }.getOrNull()?.let { snap ->
                val pnl = snap.dayPnl
                runCatching { com.optionslab.app.data.AppState.publishPnl(null, pnl) }
                runCatching { com.optionslab.app.data.DailyPnl.record(false, pnl, snap.trades.size, snap.dayCharges) }
                // Orders on the same contract net into one position (two arms buying it = one position of 2 lots),
                // so the line says positions and the quantity they hold, not orders.
                val qty = snap.positions.positions.sumOf { kotlin.math.abs(it.quantity) }
                val held = "$n position${if (n == 1) "" else "s"} · qty $qty"
                // Shown before charges (as Zerodha shows its P&L), the day's charges beside it; the kept figure and the
                // loss limits stay after charges.
                val paperCharges = com.optionslab.ira.PnlCharges.said(snap.dayCharges, estimate = false)?.let { " ($it)" } ?: ""
                lines.add(0, "Paper %s".format(if (s.hideAmountsOnLockScreen) "open: $held" else "P&L Rs %+,.0f".format(snap.dayGross) + "$paperCharges · $held"))
            }
        }
        // Alarms set from the chart, priced from the chart's own feed (the last 1-minute close): all at once,
        // each given at most 20 s, on the watch's own quick path (never queued behind a chart or backtest load).
        Heartbeat.stepBegin("chart alarms")
        val chartKeys = Alarms.all().filter { it.enabled && it.symbol.startsWith(com.optionslab.app.data.PriceAlarm.CHART) }.map { it.symbol }.distinct()
        kotlinx.coroutines.coroutineScope {
            chartKeys.map { key ->
                async(kotlinx.coroutines.Dispatchers.IO) {
                    val sym = key.removePrefix(com.optionslab.app.data.PriceAlarm.CHART)
                    val now = System.currentTimeMillis() / 1000
                    key to runCatching {
                        kotlinx.coroutines.withTimeoutOrNull(20_000) { com.optionslab.app.data.ChartFeed.bars(sym, "1m", now - 3 * 3600, now, quick = true).lastOrNull()?.close }
                    }.getOrNull()
                }
            }.map { it.await() }
        }.forEach { (key, price) -> if (price != null) prices[key] = price }
        checkAlarms(context, prices, fired)
        runCatching {
            com.optionslab.app.widget.IraWidget.publish(context, q["NIFTY"]?.let { it.last to it.changePct },
                q["BANKNIFTY"]?.let { it.last to it.changePct }, accountPnl)
        }
        // A tap opens what the card is about: the expiry ticket, else the positions it lists, else Home.
        val dest = when {
            open != null -> "ticket"
            accountPnl != null || lines.any { it.startsWith("Paper ") } -> "trade"
            else -> "almanac"
        }
        return Tick(title, lines, progress, dest)
    }

    /**
     * The MCX pass (9 Oct): outside NSE's hours, while MCX trades and something is held or working there (or an MCX paper
     * arm is on inside its minutes). Only the steps that protect money, each in its own try: Zerodha's stream, paper fills
     * and MCX square-off, the daily loss limit, stops and targets, the MCX expiry exit, the MCX paper arms (paper only), the
     * missed-lock sweep with the no-price failsafe, the position cards. Nothing NSE's (no NSE arm, no strategy, no Jarvis
     * check) runs here, so NSE's behaviour is unchanged.
     */
    suspend fun mcxTick(context: Context, s: AppSettings): Tick {
        com.optionslab.app.data.Broker.passBegin()
        try { safely {
            step("live price stream") { com.optionslab.app.data.KiteStream.ensure() }
            step("paper orders") { paperEvents(context, com.optionslab.app.data.Paper.tick()) }
            // 18 Nov 2026 (audit): the loss limit, the MCX expiry exit and the flat-by run on the clock lane every 15 s too
            // ([ClockLane]); here as the same steps (never two runs of one at once), waited on [ClockLane.PASS_WAIT_MS] at most.
            clockStep(context, s, ClockLane.LOSS, inOrder = false)
            step("stops and targets") { com.optionslab.app.data.Protections.tick() }
            // 22 Oct: MCX's flat-by, ten minutes before its close (the arms' NRML futures are held by design; MIS only).
            // 19 Nov 2026 (second review): the MCX expiry exit, then the flat-by, as one step ([ClockLane.SQUARE_OFFS]).
            clockStep(context, s, ClockLane.SQUARE_OFFS, inOrder = false, mode = StopLane.Mode.MCX)
            // The MCX paper arms (paper only): after the expiry exit, so a position it closed is booked as closed there.
            step("MCX paper arms") { com.optionslab.app.data.McxPaperArms.tick() }
            // 30 Oct (deep review): the arms' live trades on MCX in the evening ([com.optionslab.app.data.ArmLive]) - their GTT moved to
            // the paper lock or trail, the paper exit followed, a damaged book recovered - looked at here too: after 15:30 only the
            // stream's lanes ran it, so a quiet or broken stream left a paper exit unfollowed until the next tick.
            if (com.optionslab.app.data.ArmLive.lookDue) step("arms live") { com.optionslab.app.data.ArmLive.watch() }
            // 30 Oct (review): the switched-off shadow's MCX would-be trades are judged in the evening too (their stop, time exit,
            // 23:20) - priced, never an order; only while one is open.
            step("missed-lock sweep") { com.optionslab.app.data.Sweeper.run(context) }
            if (com.optionslab.app.data.Broker.loggedIn) step("Zerodha positions") {
                com.optionslab.app.data.Broker.within(20_000) { com.optionslab.app.data.Broker.passPositionBook() }
                    ?.let { com.optionslab.app.data.McxMarket.noteLive(it.net) }
            }
            step("position cards") { PositionCards.refresh(context) }
            runCatching { Heartbeat.beat(context) }
            // 30 Oct: after every step that guards a position, the switched-off MCX arms' shadow decisions and the shadow's would-be
            // trades (stop, time exit, 23:20; priced, never an order) - in their own job, never waited on here.
            com.optionslab.app.data.OffShadow.runLate(listOfNotNull(
                com.optionslab.ira.Supervisor.Step("MCX paper arms (switched off: shadow)") { com.optionslab.app.data.McxPaperArms.tick(shadow = true) },
                if (com.optionslab.app.data.OffShadow.wantsPass()) com.optionslab.ira.Supervisor.Step("switched-off shadow") { com.optionslab.app.data.OffShadow.watch() } else null))
        } } finally {
            com.optionslab.app.data.Broker.passEnd()
            Heartbeat.stepEnd()
        }
        // 21 Oct: NR7 crude, record only (no orders): after every step that guards a position and the heartbeat. 21 Oct,
        // review: started in its own job and never waited for - its reads (up to 20 s when Upstox is slow) held this pass,
        // so the next stop check of real MCX positions came ~35 s apart instead of 15 s.
        runCatching { com.optionslab.app.data.McxNr7Record.kick() }
        val until = com.optionslab.app.data.McxMarket.todayWindow()?.close
        return Tick("MCX watch", listOf("Watching your MCX positions and orders" + (until?.let { " until %02d:%02d".format(it.hour, it.minute) } ?: "")), -1, "trade")
    }

    /** The index quotes this watch pass has a reader for (an empty list = none fetched). */
    internal fun indexQuotesWanted(context: Context, ticketUnderlying: String?): List<String> {
        val all = listOf("NIFTY", "BANKNIFTY", "INDIAVIX")
        val alarmed = runCatching { Alarms.all().filter { it.enabled }.map { it.symbol }.toSet() }.getOrDefault(all.toSet())
        val widget = runCatching { com.optionslab.app.widget.IraWidget.placed(context) }.getOrDefault(true)
        return all.filter { sym -> sym == ticketUnderlying || sym in alarmed || (widget && sym != "INDIAVIX") }
    }

    fun paperEventsPublic(context: Context, events: List<com.optionslab.engine.sandbox.SandboxEvent>) = paperEvents(context, events)

    private fun paperEvents(context: Context, events: List<com.optionslab.engine.sandbox.SandboxEvent>) {
        // Smart scheduling (10 Oct): a paper fill is a position change - the workers waiting on one are woken.
        if (events.any { it is com.optionslab.engine.sandbox.SandboxEvent.Fill }) runCatching {
            com.optionslab.app.data.SmartWorkers.event(com.optionslab.ira.WorkerWake.Cause.POSITION_CHANGE)
        }
        for (e in events) when (e) {
            is com.optionslab.engine.sandbox.SandboxEvent.Fill -> Notifier.orderFilled(context, e.action, e.quantity, e.symbol, e.price, "Paper",
                kotlinx.coroutines.runBlocking { runCatching { com.optionslab.app.data.Strategies.owners()["paper:${e.orderId}"] }.getOrNull() }, e.orderId)
            is com.optionslab.engine.sandbox.SandboxEvent.ExpirySettled -> Notifier.post(context, 7000 + (e.symbol.hashCode() and 0x3ff), Notifier.LIVE,
                "Paper contract settled", "${e.symbol} at %.2f · P&L Rs %+,.0f".format(e.price.toDouble(), e.pnl.toDouble()), "trade")
            is com.optionslab.engine.sandbox.SandboxEvent.SquareOff -> Notifier.post(context, 7000 + (e.symbol.hashCode() and 0x3ff), Notifier.LIVE,
                "Paper MIS squared off", e.symbol, "trade")
            else -> Unit
        }
    }

    /** Once a day per kind: the account's P&L crossed the owner's loss or profit level. */
    private fun pnlAlerts(context: Context, s: AppSettings, pnl: Double) {
        val day = Market.today().toString()
        fun once(kind: String, title: String, text: String) {
            if (SecurePrefs.getString("pnl.alerted.$kind") == day) return
            SecurePrefs.put("pnl.alerted.$kind", day)
            Notifier.post(context, if (kind == "loss") 3101 else 3102, Notifier.RISK, title, text, "trade")
        }
        if (s.pnlLossAlert > 0 && pnl <= -s.pnlLossAlert) once("loss", "Account loss beyond your level", "Today's P&L is Rs %,.0f (your alert: -Rs %,.0f).".format(pnl, s.pnlLossAlert))
        if (s.pnlProfitAlert > 0 && pnl >= s.pnlProfitAlert) once("profit", "Account profit reached your level", "Today's P&L is Rs %+,.0f (your alert: Rs %,.0f).".format(pnl, s.pnlProfitAlert))
    }

    fun checkAlarms(context: Context, prices: Map<String, Double>, fired: MutableSet<String>) {
        for (a in Alarms.all().filter { it.enabled }) {
            val price = prices[a.symbol] ?: continue
            val tag = "alarm.${a.id}"
            if (a.hit(price) && tag !in fired && System.currentTimeMillis() - a.firedAtMillis > 30 * 60_000) {
                fired += tag
                Alarms.markFired(a.id, System.currentTimeMillis())
                Notifier.post(context, 4000 + (a.id % 1000).toInt(), Notifier.RISK, "Alarm: ${a.describe()}",
                    "%s is at %,.2f.%s".format(a.symbol, price, if (a.note.isNotBlank()) " ${a.note}" else ""), "alarms")  // a typed note may hold a "%" (14 Oct)
            }
        }
    }
}

/**
 * The foreground service behind the live watch and the long jobs. It shows one
 * ongoing notification that rewrites itself each minute - the live update -
 * and stops itself when nothing is left to do.
 *
 * While the watch runs (2026-10-05): it is START_STICKY, so if Android ends the app's process Android starts the
 * service again and the watch picks up (in market hours) without waiting for the five-minute dead-man check; its own
 * pulse ([Heartbeat.pulse]) tells a watch that is alive but waiting from one that is gone; and every end - the close,
 * Boss's stop, Android's time limit, a refused foreground, a destroyed service, a throw, a process that died under
 * it - goes to the diagnostics diary (class names and the app's own words only).
 */
class WatchService : Service() {
    companion object {
        const val STOP = "com.optionslab.app.WATCH_STOP"
        /** The day a watch was last started and has not been seen to end: still set at the next start = the process died. */
        private const val RUN_DAY = "watch.run.day"
        /**
         * Held while [RUN_DAY] is set at a watch's start and cleared at its end, so the two never interleave: an old run's
         * end landing after a new run's start would clear the new run's day (and its process death would go untold).
         * Process-wide (not per service): an old service's run can still be ending when Android starts a new one.
         */
        private val runDayLock = Any()
        /** The watch run that set [RUN_DAY] last (written under [runDayLock]); only that run's end clears it. */
        @Volatile private var watchRun = 0L
        /**
         * The last run seen to end (Boss's stop, Android's time limit, a destroyed service) before its own end has cleared
         * [RUN_DAY]: a start meanwhile does not take that day for a process that died.
         */
        @Volatile private var endSeenRun = 0L
        /**
         * TEST ONLY: thrown at the top of each pass (19 Nov 2026, audit batch 2: the beat's vault write, which the tests failed to make a
         * pass fail, now goes to the background writer).
         */
        @Volatile internal var passFailureForTest: Throwable? = null
            set(v) { check(com.optionslab.app.BuildConfig.DEBUG) { "test only" }; field = v }   // (20 Nov 2026: debug builds only)
        /** 19 Nov 2026 (audit batch 2): the last run whose own end cleared [RUN_DAY] (written under [runDayLock]). */
        @Volatile private var endedRun = 0L
        /** Tests run many services in one process: the run count starts again as a new process would. */
        internal fun resetRunsForTest() { synchronized(runDayLock) { watchRun = 0L; endSeenRun = 0L; endedRun = 0L } }
        /** The watch's check pace now in seconds (30 before the open, 15 with a position open, 60 otherwise; 0 = not running), for the battery line. */
        @Volatile var stepSec: Int = 0

        /**
         * The wait after an MCX pass (Battery, 14 Oct; [com.optionslab.ira.McxRest]): 15 s when [cadence] says so, else up to
         * 60 s in 15 s steps, ended as soon as [cadence] turns to 15 s (a position or order opened, an arm's entry minutes
         * began) or [due] turns false - so nothing opened meanwhile waits longer for its first pass than before. [cadence] and
         * [due] read memory (and the settings vault's cached values), never the network. Returns the first cadence.
         */
        // 22 Oct: timed from the pass's START ([startedAt]; it ran from the pass's end, so a 5 s pass came every 20 s and MCX's
        // stops were looked at 20 s apart), at least a second after its end. Called without it: from now, as before.
        internal suspend fun mcxWait(cadence: () -> Long = { com.optionslab.app.data.McxMarket.watchCadenceMs() }, due: () -> Boolean,
                                     now: () -> Long = System::currentTimeMillis, startedAt: Long = now()): Long {
            val held = com.optionslab.ira.McxRest.HELD_MS
            val first = cadence()
            stepSec = (first / 1000).toInt()
            runCatching { BatteryMeter.meter.count(if (first <= held) com.optionslab.ira.LoopMeter.MCX_FAST else com.optionslab.ira.LoopMeter.MCX_SLOW) }
            val end = startedAt + first
            delay((startedAt + held - now()).coerceIn(com.optionslab.ira.StopCadence.LANE_REST_MS, held))
            while (now() < end && due() && cadence() > held) delay(minOf(held, end - now()).coerceAtLeast(1L))
            return first
        }
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO + com.optionslab.app.data.ScopeGuard.handler("watch service"))
    private val running = java.util.concurrent.ConcurrentHashMap<Jobs.Kind, Job>()
    /** 19 Nov 2026 (audit batch 2): the newest watch run's start note, run beside the watch ([noteStart]); its passes wait for it. */
    @Volatile private var startNote: Job? = null
    @Volatile private var watching = false
    /** Why the watch is being ended from outside its loop (Boss's stop, Android's time limit, a refused foreground). */
    @Volatile private var endWhy: Pair<com.optionslab.ira.WatchHealth.End, String?>? = null

    override fun onBind(intent: Intent?): IBinder? = null

    /** What the ongoing notice shows now (as last posted), so a pass that changes nothing does not post it again. */
    private data class Shown(val title: String, val text: String, val progress: Int, val dest: String, val type: Int)
    @Volatile private var shown: Shown? = null

    /**
     * False when Android refused the foreground (the service is then stopping: start nothing).
     *
     * ANR fix (9 Oct): the notice is posted (startForeground: a binder call into Android's activity manager, which also
     * re-posts the notification through the system) only when what it shows changed, or [force] - every start command
     * must call startForeground, whatever it shows. The watch re-showed the same words every pass (every 15 s on MCX's
     * evening, each minute in NSE's hours), each a round of work in system_server that the app's own main-thread calls
     * to Android then waited behind.
     */
    private fun show(title: String, text: String, progress: Int = -1, dest: String = "almanac", force: Boolean = false): Boolean {
        // The watch runs longer than Android 15 allows a dataSync service (6h a day); it is
        // declared specialUse, which has no daily cap. One-shot jobs stay dataSync.
        val type = when {
            Build.VERSION.SDK_INT >= 34 && watching -> ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q -> ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC
            else -> 0
        }
        val now = Shown(title, text, progress, dest, type)
        if (!force && now == shown) return true
        val n = Notifier.builder(this, Notifier.LIVE, title, text, dest)
            .setOngoing(true).setOnlyAlertOnce(true).setAutoCancel(false).setSilent(true)
            .apply { if (progress >= 0) setProgress(100, progress, false) }
            .build()
        try {
            ServiceCompat.startForeground(this, Notifier.ID_LIVE, n, type)
            shown = now
            return true
        } catch (e: Exception) {
            shown = null
            // Not allowed now (e.g. the dataSync budget is spent, or a start from the background while Android
            // battery-optimizes the app): say so and stop cleanly - a service started in the foreground that never
            // calls startForeground is killed by the system.
            val battery = Heartbeat.batteryRestricted(this) == true
            Notifier.post(this, 2011, Notifier.APPROVAL, "IraAlgo could not run in the background",
                "Open the app to continue: $title" + if (battery) ". " + com.optionslab.ira.WatchHealth.BATTERY_ASK else "", "almanac", setting = "schedule.permissions")
            if (watching) {
                endWhy = com.optionslab.ira.WatchHealth.End.FOREGROUND_REFUSED to null
                Heartbeat.diary("Android refused the foreground (${com.optionslab.ira.WatchHealth.cleanClass(e.javaClass.name)})" +
                    if (battery) " · battery OPTIMIZED" else "")
            }
            running.values.forEach { it.cancel() }
            running.clear()
            watching = false
            stopSelf()
            return false
        }
    }

    /** Android 15: a time-limited foreground service must stop when told, or the app is killed. */
    override fun onTimeout(startId: Int, fgsType: Int) {
        val type = when (fgsType) {
            ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC -> "dataSync"
            ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE -> "specialUse"
            else -> "type $fgsType"
        }
        Heartbeat.diary("Android's time limit reached for the $type foreground service")
        if (endWhy == null) endWhy = com.optionslab.ira.WatchHealth.End.ANDROID_TIME_LIMIT to type
        Notifier.post(this, 2012, Notifier.APPROVAL, "Background watch stopped by Android",
            "The system's time limit for background work was reached. Open IraAlgo to keep strategies and alerts checked.", "almanac",
            setting = "schedule.permissions")
        stopEverything()
    }

    /** Sticky while the watch runs: Android brings the service back if it ends the app's process. */
    private fun stickiness(): Int = if (watching) START_STICKY else START_NOT_STICKY

    @OptIn(kotlinx.coroutines.ExperimentalCoroutinesApi::class)   // CoroutineStart.ATOMIC
    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        // Foreground first, always: the system requires it within seconds.
        // No intent: Android restarted this sticky service after ending the app's process. In market hours that is the
        // watch coming back; otherwise there is nothing to resume (one-shot jobs are not sticky).
        val byAndroid = intent == null
        // On the main thread: from memory and the plain MCX hint only (ANR fix, 9 Oct; [Jobs.watchDueQuick]), never a vault
        // decryption before the foreground. Unknown is not resumed here: the dead-man alarm (off the main thread) brings it back.
        // 16 Oct: an armed MCX arm's hint now answers yes here ([com.optionslab.app.data.McxMarket.watchDueQuick]), so Android's
        // restart in MCX's evening resumes the watch for the armed arms; "unknown" is still left to the dead-man alarm.
        val k = if (byAndroid && !com.optionslab.app.BuildConfig.GOLD && Jobs.watchDueQuick() == true) Jobs.Kind.LIVE
            else runCatching { Jobs.Kind.valueOf(intent?.getStringExtra(Jobs.EXTRA_KIND) ?: "") }.getOrNull()
        if (byAndroid && k == null && running.isEmpty()) {
            // Past the watch's hours: nothing to resume. Not a foreground start (it would be refused from the background
            // and post a needless notice): simply end.
            Heartbeat.diary("Android restarted the watch service after the market hours: nothing to resume")
            stopSelf(); return START_NOT_STICKY
        }
        if (k == Jobs.Kind.LIVE) watching = true   // show() then declares the specialUse type
        // Refused: show() stopped the service, so no job is launched to run on after stopSelf. Always posted here (Android
        // requires it after every foreground-service start); a job already running keeps its own words, not "Starting…".
        val again = shown?.takeIf { running.values.any { it.isActive } }
        val ok = if (again != null) show(again.title, again.text, again.progress, again.dest, force = true) else show("IraAlgo", "Starting…", force = true)
        if (!ok) return START_NOT_STICKY
        if (intent?.action == STOP) {
            if (endWhy == null) endWhy = com.optionslab.ira.WatchHealth.End.STOPPED_BY_BOSS to null
            stopEverything(); return START_NOT_STICKY
        }
        // Paper trading needs no Zerodha account: only the Zerodha-only jobs stop when none is linked.
        if (!com.optionslab.app.data.Broker.linked && k != null && k != Jobs.Kind.LIVE) { stopEverything(); return START_NOT_STICKY }
        if (k == null) { maybeStop(); return stickiness() }
        if (running[k]?.isActive == true) return stickiness()
        val session = intent?.getStringExtra(Jobs.EXTRA_SESSION)?.let { runCatching { java.time.LocalDate.parse(it) }.getOrNull() } ?: Market.today()
        // On the main thread only the run's number (memory); its vault and diary work runs first thing in the job (below).
        val run = if (k == Jobs.Kind.LIVE) beginRun() else 0L
        // Registered before its work runs (it waits for [registered]): a maybeStop() in between never sees the service idle
        // and stops it. ATOMIC: the body always starts, so a stop that lands before the coroutine is first dispatched
        // still goes through the finally below (the end in the diary, the run's day cleared), never skipped.
        val registered = kotlinx.coroutines.CompletableDeferred<Unit>()
        val job = scope.launch(start = kotlinx.coroutines.CoroutineStart.ATOMIC) {
            var end: Pair<com.optionslab.ira.WatchHealth.End, String?>? = null
            try {
                registered.await()
                // ANR fix (9 Oct): the watch's start note - a settings read and a vault WRITE (a Keystore encryption and two
                // disk syncs, queued behind any other vault work), the battery question to Android - off the main thread.
                // 19 Nov 2026 (audit batch 2: "positions +18-29 s" - the start note's vault write and the first beat's ran before the
                // stop lane knew its market): the start note and the dead-man's re-arm (whenever the watch starts, MCX's evening too)
                // run in a side job; the watch, its stop lane first, starts at once.
                // The full passes wait for the note (the stop and clock lanes do not), so a watch stopped meanwhile starts nothing more.
                if (k == Jobs.Kind.LIVE) startNote = scope.launch {
                    noteStart(run, byAndroid)
                    runCatching { Heartbeat.schedule(this@WatchService) }
                }
                // 18 Oct: stopped or destroyed meanwhile: no further start-up.
                ensureActive()
                val s = AppSettings.load()
                when (k) {
                    Jobs.Kind.LIVE -> { watch(s, run); end = com.optionslab.ira.WatchHealth.End.MARKET_CLOSED to null }
                    Jobs.Kind.TICKET -> Tasks.ticket(this@WatchService, s)
                    Jobs.Kind.SETTLE -> Tasks.settle(this@WatchService, s)
                    Jobs.Kind.HARVEST -> Tasks.harvest(this@WatchService, s, session) { stage, p ->
                        Tasks.publish(Tasks.LiveState(true, stage, p, System.currentTimeMillis()))
                        show("Harvesting · $stage", if (p >= 0) "${(100 * p).toInt()}%" else "", if (p >= 0) (100 * p).toInt() else -1)
                    }
                    Jobs.Kind.REMIND -> Tasks.remind(this@WatchService, s)
                }
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Throwable) {
                // Throwable, not only Exception: an Error left here would reach the app's crash handler, which ends the
                // whole process - and the watch with it - with no word of why.
                if (k == Jobs.Kind.LIVE) end = com.optionslab.ira.WatchHealth.End.CRASHED to e.javaClass.name
                if (k == Jobs.Kind.HARVEST) {
                    // No notice, as before: the harvest line says so, and WorkManager retries it (it resumes
                    // where this stopped) until the session's retry budget is spent.
                    // 22 Nov 2026 (B6 review): a vault write that fails here (the disk, the Keystore) is not thrown out of this catch
                    // either: it reached the crash handler, which ends the process.
                    runCatching { SecurePrefs.put("harvest.last", "$session: did not complete (${Tasks.reason(e)})") }
                    runCatching { if (Tasks.harvestFailed(session) < Tasks.HARVEST_TRIES) Jobs.enqueueHarvest(this@WatchService, session, manual = false) }
                } else runCatching {
                    Notifier.post(this@WatchService, 2900 + k.ordinal, Notifier.SCHEDULE,
                        "${k.name.lowercase().replaceFirstChar { it.uppercase() }} did not complete",
                        "It stopped with ${Tasks.reason(e)}. Open IraAlgo to check.", "almanac")
                }
            } finally {
                if (k == Jobs.Kind.LIVE) {
                    // Cancelled with no reason given: Android destroyed the service under the watch.
                    val why = end ?: endWhy ?: (com.optionslab.ira.WatchHealth.End.SERVICE_DESTROYED to null)
                    // Seen to end: not a process death. Cleared - on disk, synchronously - BEFORE the "ended" line, so
                    // whoever sees the end in the diary (the owner, the next start) also sees the day cleared; and only
                    // by the run that set it, never over a newer run's day.
                    endRun(run)
                    // The day's P&L figures kept in memory between writes go to disk with the watch's end (background).
                    runCatching { SecurePrefs.saveSoon() }
                    Heartbeat.diary(com.optionslab.ira.WatchHealth.ended(why.first, why.second))
                    // A newer watch started meanwhile: its pulse and its "running" state are left alone. Checked and done
                    // under the one lock (both only set fields in memory), so a new run cannot start between the two.
                    synchronized(runDayLock) {
                        if (run == watchRun) {
                            Heartbeat.pulseStopped()
                            Tasks.publishWatch(Tasks.LiveState(false))
                        }
                    }
                } else if (k == Jobs.Kind.HARVEST) Tasks.publish(Tasks.LiveState(false))
                // Only this run's own entry: a new start after a stop may already have put its job here.
                running.remove(k, coroutineContext.job)
                // By the run number: an old run ending after a new one started never clears the new run's "watching".
                if (k == Jobs.Kind.LIVE) synchronized(runDayLock) { if (run == watchRun) watching = false }
                maybeStop()
            }
        }
        running[k] = job
        registered.complete(Unit)
        return stickiness()
    }

    /** A watch run starts: its number (memory only, safe on the main thread), which [noteStart] and its end ([endRun]) take. */
    private fun beginRun(): Long {
        endWhy = null
        return synchronized(runDayLock) { ++watchRun }
    }

    /**
     * The watch run [run] starts: a start after a watch that was never seen to end means the app's process ended under it.
     * Off the main thread (the job's first step): it reads and writes the settings vault.
     */
    private fun noteStart(run: Long, byAndroid: Boolean) {
        runCatching {
            val today = Market.today().toString()
            val crash = java.io.File(filesDir, com.optionslab.app.IraAlgoApp.CRASH_FILE).exists()
            synchronized(runDayLock) {
                // The run before this one was seen to end (its own end may not have cleared the day yet): not a process death.
                val runDay = if (run > 1 && endSeenRun == run - 1) null else SecurePrefs.getString(RUN_DAY)
                com.optionslab.ira.WatchHealth.restart(runDay, today, crash, byAndroid)?.let { Heartbeat.diary(it) }
                // 19 Nov 2026 (audit batch 2): this note runs beside the watch now - a run already seen to end (its end cleared the
                // day first) never has its day set again here.
                if (run == watchRun && endedRun != run) SecurePrefs.put(RUN_DAY, today)
            }
            val battery = Heartbeat.batteryRestricted(this) == true
            Heartbeat.diary("started" + if (battery) " · battery OPTIMIZED: Android may stop the watch (set IraAlgo's battery to Unrestricted)" else "")
        }
    }

    /** The newest watch run is ending, seen here (its own end clears [RUN_DAY] a moment later). */
    private fun markEndSeen() { endSeenRun = watchRun }

    /**
     * The watch run [run] was seen to end: [RUN_DAY] is cleared at once (every read sees it) and written to the vault
     * before this returns. A later run's day is left alone. Should the vault write fail, the cleared map stays in memory
     * and goes to disk with the next write.
     */
    private fun endRun(run: Long) {
        synchronized(runDayLock) {
            endedRun = run
            if (run == watchRun) runCatching { SecurePrefs.put(RUN_DAY, null) }
        }
    }

    private suspend fun watch(s: AppSettings, run: Long) = kotlinx.coroutines.coroutineScope {
        // The service's own pulse: no network, no lock, every 30 s - "alive", whatever a check is waiting on.
        // 17 Oct: each pulse also keeps the processor awake for the watch ([WatchWake]; a foreground service alone does not, and
        // the evening's passes slept with the screen off) and closes a coverage gap told while the watch was away.
        val me = this@WatchService
        val runStartEl = android.os.SystemClock.elapsedRealtime()
        // 19 Nov 2026 (second review): MCX's calendar read here, on IO, once (its first read is a file): the pulse and the lanes on
        // the small pool below then read it from memory.
        runCatching { com.optionslab.app.data.McxMarket.isOpen() }
        // 19 Nov 2026 (audit batch 2): on the watch's own small pool ([WatchLanes]), never queued behind blocking work on IO.
        val pulse = launch(WatchLanes.dispatcher) {
            var hungTold = false
            while (true) {
                Heartbeat.pulse()
                // Not under the run lock (the screen's thread takes it at a start; this is a binder call): the newest run only.
                // 18 Oct, review (battery): renewed only while the watch loop makes progress (a pass or a step in the last 5
                // minutes): a pass hung on one call with nothing open no longer keeps the processor awake for ever - the hold
                // lapses by itself, and the dead-man alarm finds the watch stuck. A slow pass moves step by step and keeps it.
                // With a position or order open it is renewed whatever the loop is doing: open positions come first.
                val held = holdingAny()
                val progressing = Heartbeat.keepsAwake(runStartEl) || held
                // 26 Oct: the hold is also renewed while the ntfy reader is reading in its hours (memory only) - but a hung loop is
                // still told below as before.
                val reader = !com.optionslab.app.BuildConfig.GOLD && runCatching {
                    com.optionslab.app.data.NtfyReader.armedNow() && com.optionslab.app.data.NtfyReader.status.value.running }.getOrDefault(false)
                // 19 Nov 2026 (audit batch 2: the hold lapsed between the steps of a slow pass): renewed whatever the loop is doing
                // during NSE's hours (a hung loop is still told below, and the dead-man still finds it).
                val nseHours = runCatching { Market.isTradingDay() && Jobs.nseHoursAt(Market.minuteNow(), Market.foClose()) { false } }.getOrDefault(true)
                if (run == watchRun && com.optionslab.ira.WatchHealth.holdAwake(progressing, reader, nseHours, held)) WatchWake.hold(me)
                if (run == watchRun && progressing) hungTold = false
                else if (run == watchRun && !hungTold) {
                    hungTold = true
                    val line = "watch: no pass or step finished in ${com.optionslab.ira.WatchHealth.AWAKE_PROGRESS_MS / 60_000} min (waiting on ${Heartbeat.busy ?: "nothing named"}): " +
                        if (nseHours) "the processor is still held (NSE's hours)" else if (reader) "the processor is held only for the ntfy reader" else "the processor's hold is not renewed"
                    // 19 Nov 2026 (second review): the diary and the problems list from IO, never on the small pool's thread.
                    WatchLanes.offload { Heartbeat.diary(line) }
                }
                WatchLanes.offload { Heartbeat.watchRunning() }
                delay(com.optionslab.ira.WatchHealth.PULSE_MS)
            }
        }
        // The watch's workers (10 Oct): the arms' groups run under this run's supervisor, and Jarvis's words-only checks as
        // the lowest-priority worker of their own. They end with this run.
        // 20 Oct, review (open positions first): the event-driven stops' consumer runs before any analysis worker starts (the
        // watch loop's own start below only adds an owner; each start has its stop).
        com.optionslab.app.data.FastPath.start(this@WatchService)
        // 20 Oct, second review: a worker's start that throws gives the fast path's owner back (it outlived the watch before).
        val workers = try {
            val w = WatchWorkers.begin(this)
            if (com.optionslab.app.BuildConfig.JARVIS) {
                val app = this@WatchService
                w.supervisor.start(com.optionslab.ira.Supervisor.Spec(WatchWorkers.WORDS, "analysis", timeoutMs = 5 * 60_000L,
                    cancelOnTimeout = true, nextDelayMs = { Tasks.wordsDelay(app) }, restart = com.optionslab.ira.SelfHeal.Restart())) { Tasks.wordsRound() }
            }
            // The shared market brain (10 Oct): its own worker every 10 s in market hours (regime, event windows, trap flags, the
            // data's health and incidents, the findings log, the daily self-review); words and readings only - it never orders.
            // A read-only worker: cut at its time limit, restarted fresh after repeated failures.
            if (!com.optionslab.app.BuildConfig.GOLD) {
                val app = this@WatchService
                var brainAt = 0L
                w.supervisor.start(com.optionslab.ira.Supervisor.Spec(WatchWorkers.BRAIN, "analysis", timeoutMs = 30_000L,
                    cancelOnTimeout = true, nextDelayMs = { com.optionslab.app.data.SmartWorkers.refreshDelay(brainAt) },
                    restart = com.optionslab.ira.SelfHeal.Restart())) {
                    // 20 Oct, review: after a restart the open positions are restored and watched first (at most PositionsFirst's wait).
                    com.optionslab.app.data.PositionsFirst.awaitPositions()
                    brainAt = System.currentTimeMillis()
                    // The Live check's 09:20 run (its switch off by default): starts on its own thread when due, returns at once.
                    runCatching { com.optionslab.app.data.LiveSelfTest.autoMaybe() }
                    com.optionslab.app.data.SmartWorkers.refresh(app)
                }
            }
            // The Candle agent (20 Oct): its own worker in the analysis group, a batch every 5 minutes in session (never per tick),
            // cut at its time limit, restarted fresh after repeated failures. Knowledge only: it reads and explains, never orders.
            if (com.optionslab.app.data.CandleAgentHost.enabled()) {
                val app = this@WatchService
                w.supervisor.start(com.optionslab.ira.Supervisor.Spec(WatchWorkers.CANDLES, "analysis", timeoutMs = 2 * 60_000L,
                    cancelOnTimeout = true, nextDelayMs = { com.optionslab.app.data.CandleAgentHost.delayMs(app) },
                    restart = com.optionslab.ira.SelfHeal.Restart())) {
                    kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.Default) { com.optionslab.app.data.CandleAgentHost.batch(app) }
                }
            }
            w
        } catch (e: Throwable) {
            com.optionslab.app.data.FastPath.stop()
            throw e
        }
        try {
            watchLoop(s, workers)
        } finally {
            com.optionslab.app.data.FastPath.stop()
            WatchWorkers.end(workers)
            // Joined (review, 17 Oct): a pulse already past its check can never take the processor's hold again after the
            // release below.
            kotlinx.coroutines.withContext(kotlinx.coroutines.NonCancellable) { pulse.cancelAndJoin() }
            // Only the newest run's end stops the pulse (an old run ending after a new start leaves the new one's).
            // Checked and done under the one lock (fields in memory only), so a new run cannot start between the two.
            val newest = synchronized(runDayLock) {
                if (run == watchRun) {
                    Heartbeat.pulseStopped()
                    stepSec = 0
                }
                run == watchRun
            }
            // The processor may sleep again: a binder call, outside the run lock; an old run's end leaves a new run's hold.
            if (newest && run == watchRun) WatchWake.release()
        }
    }

    private suspend fun watchLoop(s: AppSettings, workers: WatchWorkers.Run) {
        val fired = HashSet<String>()
        // 18 Oct: a watch already stopped or destroyed (its job cancelled meanwhile) goes no further, and starts no holiday refresh.
        kotlinx.coroutines.currentCoroutineContext().ensureActive()
        // 19 Nov 2026 (audit batch 2, item 5): the day this run started on, when it was a trading day: a calendar that turns today
        // into a holiday mid-session never ends the watch while something is held ([closedDayHeld]).
        tradingDayAtStart = runCatching { Market.today().takeIf { Market.isTradingDay(it) } }.getOrNull()
        // Market hours, and a quarter-hour past the close while a strategy run is still open,
        // so its exit-time square-off and any retried exits are seen through.
        // And while MCX trades with an MCX position or order open (9 Oct): the MCX pass ([Tasks.mcxTick]) outside NSE's hours.
        // Order speed (9 Oct): the event-driven checks run beside the watch - a stream price or a candle close wakes the
        // stops, exits and bar-close entries at once ([com.optionslab.app.data.FastPath]); these passes stay as the safety net.
        com.optionslab.app.data.FastPath.start(this)
        try {
            // 22 Oct: the stop lane ([StopLane]) looks at the open positions' stops every 15 s on its own coroutine, beside the
            // passes below and never after them (the full pass or a bar-close entry check held it back on 21 Oct). The passes
            // say which market's look is due ([StopLane.Control.mode]); the day's normal end lets a look under way finish (a
            // minute at most). This run's own switches: an old run ending late never stops a newer run's lane.
            // 19 Nov 2026 (audit batch 2: "positions +18-29 s" - the lane learnt its market only from the first pass, after the start
            // note's and the first beat's vault writes): its market from the clock at once ([StopLane.modeNow]); the passes then say.
            val lane = StopLane.Control().apply { mode = StopLane.modeNow() }
            kotlinx.coroutines.coroutineScope {
                val me = this@WatchService
                // 19 Nov 2026 (audit batch 2): the lanes' clocks on the watch's own small pool ([WatchLanes]); each look and round
                // runs its book steps on Dispatchers.IO as before (the steps take the caller's context).
                val laneJob = launch(WatchLanes.dispatcher) {
                    StopLane.run(stop = { lane.ended }, mode = { lane.mode }, held = { m -> StopLane.heldFor(m, nseHeldSeen) },
                        look = { m, t -> kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { StopLane.look(me, m, t) } },
                        mcxPassAt = { lane.mcxPassAt }, quiet = { m -> StopLane.quietFor(m) })
                }
                // 18 Nov 2026 (audit: the 15:05 expiry square-off ran at 15:12 or later behind a stuck pass): the clock lane ([ClockLane])
                // runs the loss limit, the expiry square-off, the MCX expiry exit and the flat-by every 15 s by the clock, beside the
                // passes, in the market the passes say ([StopLane.Control.mode]: none before the open or on a closed day, as before).
                val clockJob = launch(WatchLanes.dispatcher) {
                    ClockLane.runLane(me, stop = { lane.ended }, mode = { lane.mode }, held = { holdingAny() },
                        supervisor = { WatchWorkers.supervisor }, roundContext = kotlinx.coroutines.Dispatchers.IO)
                }
                // 19 Nov 2026 (audit batch 2): the side lane - the reconciler (Zerodha against every book, report only), the late
                // completed-check RISK and the plain "anything held" mark ([StopLane.sideLane]).
                val sideJob = launch(kotlinx.coroutines.Dispatchers.IO) {
                    StopLane.sideLane(me, stop = { lane.ended }, mode = { lane.mode }, heldAny = { holdingAny() })
                }
                try {
                    // 19 Nov 2026 (audit batch 2): the full passes wait for the start note (run beside the lanes); a watch stopped
                    // meanwhile goes no further and starts no holiday refresh.
                    kotlinx.coroutines.withTimeoutOrNull(START_NOTE_WAIT_MS) { startNote?.join() }
                    kotlinx.coroutines.currentCoroutineContext().ensureActive()
                    // 18 Oct (open positions first): a stale calendar is refreshed in the background, never waited for. The first pass
                    // and every stop, target and square-off check run at once on the cached list (or the built-in one) until it lands.
                    if (Holidays.stale(Market.today())) Holidays.refreshInBackground()
                    val b = com.optionslab.app.data.Broker
                    if (b.configured && !b.loggedIn) Notifier.post(this@WatchService, 2005, Notifier.SCHEDULE, "Log in to Zerodha for today",
                        "Yesterday's session ended at 06:00. Open ${com.optionslab.app.ui.Tab.CABINET.label} → Zerodha and log in before the 11:00 entry.", "broker",
                        setting = "broker.login")
                    passes(fired, lane)
                } finally {
                    lane.mode = StopLane.Mode.OFF
                    lane.ended = true
                }
                if (kotlinx.coroutines.withTimeoutOrNull(60_000L) { laneJob.join() } == null) laneJob.cancel()
                // Its round only starts steps (they run on the workers, which end with the watch): it ends within a round.
                if (kotlinx.coroutines.withTimeoutOrNull(30_000L) { clockJob.join() } == null) clockJob.cancel()
                // Its wait is a 15 s delay and its reconcile a job of its own: ended now.
                sideJob.cancel()
            }
            // The day's end (not a stop): an arm still finishing an entry or an exit gets a minute before its worker ends.
            WatchWorkers.drain(workers)
        } finally {
            com.optionslab.app.data.FastPath.stop()
        }
        // The watch is over for the day: the live price stream closes with it.
        runCatching { com.optionslab.app.data.KiteStream.stop() }
    }

    /**
     * The watch's passes, one after another, while the watch should run (17 Oct: the same rule Session coverage judges gaps by).
     * Each pass tells [lane] which market's stop look is due.
     */
    private suspend fun passes(fired: HashSet<String>, lane: StopLane.Control) {
        // 19 Nov 2026 (audit batch 2, item 5): never ended by "not a trading day" while something is held ([closedDayHeld]).
        while (com.optionslab.ira.SessionCoverage.watchShouldRun(nseWindow()) { listOf(mcxCoverage()) } || closedDayHeld()) {
            try {
                watchPass(fired, lane)
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Throwable) {
                // One bad pass (a Keystore or disk hiccup, even an Error) must not end the watch: note it and go on.
                // Its own id: 2014 is Heartbeat's "Market watch stopped", which every beat cancels.
                // 22 Oct: the stop lane keeps its looks meanwhile (the last pass's market).
                Tasks.stepFailed(Heartbeat.busy, e)
                Heartbeat.stepEnd()
                runCatching { Notifier.post(this, 2018, Notifier.SCHEDULE, "Order watch hiccup", "One pass failed (${e.javaClass.simpleName}); the watch goes on.") }
                delay(15_000)
            }
        }
    }

    /**
     * NSE's part of the watch: F&O's hours (to 15:40 from 3 Aug 2026), and a quarter-hour past that close while a strategy
     * run is still open.
     */
    private suspend fun nseWindow(): Boolean = Market.isTradingDay() && Jobs.nseHoursAt(Market.minuteNow(), Market.foClose()) {
        com.optionslab.app.data.Strategies.anyRunning() } || eveningLookDue() || mcxEveningLookDue()

    // 19 Nov 2026 (audit batch 2): how long the full passes wait for the start note at most (the stop and clock lanes never wait).
    private val START_NOTE_WAIT_MS = 30_000L

    /** 19 Nov 2026 (audit batch 2, item 5): the day this run started on, when the calendar said it was a trading day (memory). */
    @Volatile private var tradingDayAtStart: java.time.LocalDate? = null

    /**
     * 19 Nov 2026 (audit batch 2, item 5): the calendar now says today is not a trading day, but this run started on it as one, it is
     * within NSE's clock hours and something is held (any book's hint, or Zerodha's own positions at the reconciler's last read): the
     * watch stays, with NSE's stop looks ([watchPass]), so a holiday list that turned wrong never leaves a held position unwatched.
     * Memory and the calendar only.
     */
    private fun closedDayHeld(): Boolean = runCatching {
        val today = Market.today()
        tradingDayAtStart == today && !Market.isTradingDay(today) &&
            com.optionslab.ira.WatchHealth.keepOnClosedDay(Jobs.nseHoursAt(Market.minuteNow(), Market.foClose(today)) { false },
                holdingAny() || com.optionslab.app.data.Reconciler.heldHint())
    }.getOrDefault(false)

    /**
     * 20 Oct, enhancement round 2 (idea 3): up to half an hour past MCX's close (23:30, or 23:55 in US winter time; past midnight
     * too) while a carried live MCX protection still waits for its overnight GTT (memory only): the watch stays for that look.
     */
    private fun mcxEveningLookDue(): Boolean = runCatching {
        com.optionslab.app.data.McxMarket.eveningLookDue(com.optionslab.app.data.Protections.mcxOvernightHint)
    }.getOrDefault(false)

    /**
     * 20 Oct, enhancement round 1 (idea 2): up to half an hour past F&O's close while a carried live protection still waits for
     * its overnight GTT ([com.optionslab.app.data.Protections.overnightHint], memory only): the watch stays for that one look.
     */
    private fun eveningLookDue(): Boolean = runCatching {
        com.optionslab.ira.EveningLook.due(Market.minuteNow(), Market.foClose(), Market.isTradingDay(), com.optionslab.app.data.Protections.overnightHint)
    }.getOrDefault(false)

    private fun mcxDue(): Boolean = runCatching { com.optionslab.app.data.McxMarket.watchDue() }.getOrDefault(false)

    /** MCX now as Session coverage reads it; a read that fails counts as nothing to watch there (as [mcxDue]). */
    private fun mcxCoverage(): com.optionslab.ira.SessionCoverage.Market = runCatching { com.optionslab.app.data.McxMarket.coverage() }
        .getOrDefault(com.optionslab.ira.SessionCoverage.Market(com.optionslab.app.data.McxMarket.NAME, false))

    /**
     * The MCX pass and its wait. Every 15 s while something is held or working on MCX (paper or live) or an armed MCX arm is
     * inside its entry minutes; else every 60 s (Battery, 14 Oct: it was every 15 s to 23:30 with an arm merely switched on).
     * The 60 s wait is looked at every 15 s from what is already in memory, so a position or order opened meanwhile gets the
     * next full pass within 15 s, as before ([mcxWait]).
     */
    private suspend fun mcxPass(lane: StopLane.Control) {
        val started = System.currentTimeMillis()
        // 22 Oct: this pass looks at MCX's stops itself (paper fills, stops and targets, the sweep): its start is a look, and the
        // stop lane looks only when the next pass is late (a slow Zerodha read in it, or a slow wait), 15 s after this start.
        runCatching { com.optionslab.app.data.WatchClock.looked(held = StopLane.heldFor(StopLane.Mode.MCX, false), now = started) }
        lane.mcxPassAt = started
        lane.mode = StopLane.Mode.MCX
        Heartbeat.beat(this)
        val t = Tasks.mcxTick(this, AppSettings.load())
        // 18 Oct, review: a live MCX position kept as held with no Zerodha login to confirm it: Boss told once a day.
        runCatching { com.optionslab.app.data.McxMarket.loginNoticeIfDue(this) }
        Tasks.publishWatch(Tasks.LiveState(true, t.title, -1f, System.currentTimeMillis()))
        show(t.title, t.lines.joinToString("\n"), t.progress, t.dest)
        // The wait also ends at NSE's open, so the first NSE pass is not held back by a 60 s MCX wait.
        mcxWait(due = { mcxDue() && !(Market.isTradingDay() && Market.minuteNow() in Market.OPEN until Market.foClose()) }, startedAt = started)
        if (Market.minuteNow() >= Market.foClose())
            runCatching { BatteryMeter.meter.add(com.optionslab.ira.LoopMeter.WATCH_EVENING, System.currentTimeMillis() - started) }
    }

    /** Something the NSE pass sells by itself is open (the books as the loop reads them): its stops, targets and exits are checked every 15 s. */
    // 20 Oct, enhancement round 1 (idea 7): the one shared answer ([com.optionslab.app.data.HeldNow], memory only) plus the two
    // books only the loop reads (ORB's under its lock, Solo's in the vault). It keeps every source this list had and adds an
    // active stop or target and MCX's positions while MCX trades: more often checked, never less.
    private suspend fun holdingNse(): Boolean =
        com.optionslab.app.data.HeldNow.any() || runCatching { com.optionslab.app.data.OrbArms.holding() }.getOrDefault(false) ||
            (com.optionslab.app.BuildConfig.JARVIS && com.optionslab.app.ira.IraSolo.holding())

    /**
     * 18 Oct, review: an open position or order anywhere (NSE or MCX, paper or live; memory only, unknown counts as held).
     * The pulse keeps the processor awake for it even when a pass is slow to finish (open positions come first).
     */
    private fun holdingAny(): Boolean = runCatching {
        // Never a lock or a vault read here (a hung pass may hold one): memory copies only. 20 Oct, enhancement round 1 (idea 7):
        // the one shared answer ([com.optionslab.app.data.HeldNow]: the arms' own hints, the paper book as loaded, MCX only while
        // it trades) and the NSE pass's last answer (Solo's book is in the vault: read by the loop, never by the pulse).
        nseHeldSeen || com.optionslab.app.data.HeldNow.any(mcxLive = true)
    }.getOrDefault(true)

    /** The NSE pass's last [holdingNse] (memory; for the pulse, which never reads the books itself). */
    @Volatile private var nseHeldSeen = false

    /** One pass of the watch loop and the wait until the next one. */
    // 22 Oct: each branch tells the stop lane ([lane]) which market's look is due: NSE's while its session's passes run, MCX's
    // while MCX's pass runs (mcxPass), none before the open, in the evening look or on a closed day (as before: no stop check there).
    private suspend fun watchPass(fired: HashSet<String>, lane: StopLane.Control) {
        run {
            passFailureForTest?.let { throw it }
            Heartbeat.beat(this)
            // Outside NSE's session (before its open, after its close, an NSE holiday): MCX's pass when it is due (9 Oct).
            // 20 Oct, enhancement round 1 (idea 2): past the close, only the stops-and-targets look while a carried protection waits
            // for its overnight GTT (a strategy still open past the close keeps its full pass, which looks at them too).
            // 20 Oct, enhancement round 2 (idea 3): the same look after MCX's close for a carried MCX protection (MCX's pass, while it is
            // due, looks at them itself).
            // Review: never while NSE trades (a short MCX session ending in NSE's hours leaves NSE's full pass alone), and MCX's own pass
            // goes first whenever MCX is due (its stops are checked by it, every 15 s while held).
            val nseTrading = Market.isTradingDay() && Market.minuteNow() in Market.OPEN..Market.foClose()
            if ((Market.minuteNow() > Market.foClose() && eveningLookDue() && !runCatching { com.optionslab.app.data.Strategies.anyRunning() }.getOrDefault(false)) ||
                (mcxEveningLookDue() && !mcxDue() && !nseTrading)) {
                if (mcxDue()) { mcxPass(lane); return }
                lane.mode = StopLane.Mode.OFF
                Heartbeat.stepBegin("evening stops and targets")
                try { com.optionslab.app.data.Protections.tick() } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Throwable) {
                    Tasks.stepFailed("evening stops and targets", e)
                } finally { Heartbeat.stepEnd() }
                delay(com.optionslab.ira.EveningLook.EVERY_MS)
                return
            }
            val nseOpen = nseWindow() && Market.minuteNow() >= Market.OPEN
            if (!nseOpen) {
                if (mcxDue()) { mcxPass(lane); return }
                // 19 Nov 2026 (audit batch 2, item 5): a day the calendar closed mid-session with something held - NSE's stop looks
                // (exits only: no full pass, so no entry) until the close.
                if (closedDayHeld() && Market.minuteNow() in Market.OPEN until Market.foClose()) {
                    lane.mode = StopLane.Mode.NSE
                    delay(15_000)
                    return
                }
                // Past NSE's session (or an NSE holiday) with nothing due on MCX either: no NSE step runs; the loop ends next look.
                if (!Market.isTradingDay() || Market.minuteNow() >= Market.OPEN) { lane.mode = StopLane.Mode.OFF; delay(15_000); return }
            }
            if (Market.minuteNow() < Market.OPEN) {
                lane.mode = StopLane.Mode.OFF
                stepSec = 30
                show(Tasks.WATCH_TITLE, Tasks.WATCH_IDLE)
                // Before the open: the recorder keeps the morning's news (its own scope, never awaited).
                runCatching { com.optionslab.app.data.MarketRecorder.kick() }
                delay(30_000)
                return
            }
            // Settings read fresh every pass: the kill switch, Paper / Live and limits changed mid-session take effect at once.
            // Jarvis's words-only checks run beside it in the service's scope, never awaited ([Tasks.watchTick]).
            // 22 Oct: NSE's stop looks are the stop lane's from here, beside this pass (it was looked at only after the pass ended,
            // so a 20 s pass was a 20 s gap). The pass's start is no longer counted as a look by the drift guard: its stops come
            // after its arms, so the guard now measures the lane's own looks.
            lane.mode = StopLane.Mode.NSE
            val t = Tasks.watchTick(this, AppSettings.load(), fired, scope)
            Tasks.publishWatch(Tasks.LiveState(true, t.title, t.progress / 100f, System.currentTimeMillis()))
            show(t.title, t.lines.joinToString("\n").ifEmpty { Tasks.WATCH_IDLE }, t.progress, t.dest)
            // While an ORB position is open its stop, target and 15:10 exit are checked every 15 s, not once a minute.
            // 18 Nov 2026 (audit): the minute is timed on the monotonic clock (elapsedRealtime), so a wall clock set back can never
            // stall the next pass; [next] is that same end on the wall clock, worked out afresh each look (the bar-close times are
            // wall-clock).
            val nextEl = android.os.SystemClock.elapsedRealtime() + 60_000
            while (android.os.SystemClock.elapsedRealtime() < nextEl) {
                val next = System.currentTimeMillis() + (nextEl - android.os.SystemClock.elapsedRealtime())
                // 16 Oct: the paper arms that sell from the app (the passed-research arms, the Hero ticket, ntfy alerts) count
                // too, so their stops, targets and time exits are looked at every 15 s even without the stream's minute lane.
                val holding = holdingNse()
                nseHeldSeen = holding
                stepSec = if (holding) 15 else 60
                // 08 Oct (research X1 change 2): with an arm armed, the arms decide a few seconds after each bar close, not on
                // the next full pass a minute or more later. The same pass as the full one (paper fills, then the arms), so
                // every guard applies; each bar is still decided once (the arms' own record of the bars decided).
                // 30 Oct: Night and VIX divergence also in their own decision windows while switched off (shadow; [wantsPass]).
                val wake = if (com.optionslab.app.data.OrbArms.armedHint || com.optionslab.app.data.NightArm.view.value.armed ||
                    com.optionslab.app.data.NightArm.wantsPass() || com.optionslab.app.data.VixDivArm.wantsPass() ||
                    com.optionslab.app.data.VixDivArm.view.value.armed || com.optionslab.app.data.HeroTicketArm.wantsPass() ||
                    com.optionslab.app.data.PassedArmsHost.wantsPass() || com.optionslab.app.data.NtfyArm.wantsPass() ||
                    com.optionslab.app.data.FlowArm.wantsPass() || com.optionslab.app.data.S5Arm.wantsPass() ||
                    com.optionslab.app.data.CisdArm.wantsPass() || com.optionslab.app.data.QuietBreakoutArm.wantsPass())
                    com.optionslab.engine.orb.BarClose.nextWake(System.currentTimeMillis()) else Long.MAX_VALUE
                // While holding, this loop's own wait (the cards' refresh) follows the stop lane's looks ([WatchClock.windowEnd]:
                // 15 s after the last look started). 22 Oct: the stops themselves are the lane's; nothing here holds them up.
                // 18 Nov 2026 (audit): never more than a stop window past the minute's end (a wall clock set back moved the lane's
                // window an hour ahead and this wait with it); as before otherwise.
                val waitEnd = if (holding) minOf(com.optionslab.app.data.WatchClock.windowEnd(), next + 15_000L) else next
                if (wake <= waitEnd && wake < next) {
                    delay((wake - System.currentTimeMillis()).coerceAtLeast(0))
                    Heartbeat.stepBegin("bar-close entry check")
                    // Order speed: an order this check leads to is timed from this check (16 Oct: it was timed from the bar's
                    // close, so every bar-close entry started 3 s "late" - the wait for the bar to finish at the feed, which is
                    // by design - against a 1 s warning line). The exchange's own price age is still measured from its stamp.
                    val closedAt = wake
                    try { kotlinx.coroutines.withContext(com.optionslab.app.data.OrderTiming.Trigger(closedAt, null)) {
                        try {
                            com.optionslab.app.data.Paper.tick().let { Tasks.paperEventsPublic(this@WatchService, it) }
                        } catch (e: kotlinx.coroutines.CancellationException) {
                            throw e
                        } catch (e: Throwable) {
                            Tasks.stepFailed("bar-close entry check: paper orders", e)
                        }
                        // The three arms side by side (10 Oct), each in its own try, with this check's timing trigger.
                        // 30 Oct: an arm switched off and flat decides for its shadow in its own job ([Tasks.split]), not here.
                        val late = ArrayList<com.optionslab.ira.Supervisor.Step>()
                        Tasks.armBooksRead()
                        Tasks.together("bar-close entry check", listOfNotNull(
                            com.optionslab.ira.Supervisor.Step("bar-close entry check: ORB arms") { com.optionslab.app.data.OrbArms.tick() },
                            Tasks.split(false, late, com.optionslab.ira.Supervisor.Step("ORB arms (switched off: shadow)") { com.optionslab.app.data.OrbArms.shadowTick() }),
                            Tasks.split(com.optionslab.app.data.NightArm.realDue(), late, com.optionslab.ira.Supervisor.Step("bar-close entry check: Night (R3)") { com.optionslab.app.data.NightArm.tick() }),
                            Tasks.split(com.optionslab.app.data.VixDivArm.realDue(), late, com.optionslab.ira.Supervisor.Step("bar-close entry check: VIX divergence") { com.optionslab.app.data.VixDivArm.tick() }),
                            Tasks.split(com.optionslab.app.data.HeroTicketArm.realDue(), late, if (com.optionslab.app.data.HeroTicketArm.wantsPass()) com.optionslab.ira.Supervisor.Step("bar-close entry check: Hero 1000 ticket") { com.optionslab.app.data.HeroTicketArm.tick() } else null),
                            Tasks.split(com.optionslab.app.data.PassedArmsHost.realDue(), late, if (com.optionslab.app.data.PassedArmsHost.wantsPass()) com.optionslab.ira.Supervisor.Step("bar-close entry check: Passed-research arms") { com.optionslab.app.data.PassedArmsHost.tick() } else null),
                            if (com.optionslab.app.data.NtfyArm.wantsPass()) com.optionslab.ira.Supervisor.Step("bar-close entry check: ntfy alerts (paper)") { com.optionslab.app.data.NtfyArm.tick() } else null,
                            Tasks.split(com.optionslab.app.data.FlowArm.realDue(), late, if (com.optionslab.app.data.FlowArm.wantsPass()) com.optionslab.ira.Supervisor.Step("bar-close entry check: ${com.optionslab.app.data.FastPath.FLOW}") { com.optionslab.app.data.FlowArm.tick() } else null),
                            Tasks.split(com.optionslab.app.data.S5Arm.realDue(), late, if (com.optionslab.app.data.S5Arm.decisionDue()) com.optionslab.ira.Supervisor.Step("bar-close entry check: ${com.optionslab.app.data.FastPath.S5}") { com.optionslab.app.data.S5Arm.tick() } else null),
                            Tasks.split(com.optionslab.app.data.CisdArm.realDue(), late, if (com.optionslab.app.data.CisdArm.decisionDue()) com.optionslab.ira.Supervisor.Step("bar-close entry check: ${com.optionslab.app.data.FastPath.CISD}") { com.optionslab.app.data.CisdArm.tick() } else null),
                            Tasks.split(com.optionslab.app.data.QuietBreakoutArm.realDue(), late, if (com.optionslab.app.data.QuietBreakoutArm.decisionDue() && com.optionslab.app.data.QuietBreakoutArm.wantsPass()) com.optionslab.ira.Supervisor.Step("bar-close entry check: ${com.optionslab.app.data.FastPath.QBO}") { com.optionslab.app.data.QuietBreakoutArm.tick() } else null),
                        ), WatchWorkers.ARMS_WAIT_MS, inOrder = false)
                        com.optionslab.app.data.OffShadow.runLate(late)
                        // Smart scheduling: the minute arms just looked at this minute; the next pass need not look again for it.
                        // (Not the ORB arms: a bar the feed has not finished yet is looked at again on the next minute, as before.)
                        runCatching { com.optionslab.app.data.SmartWorkers.ranByLane(listOf("Night (R3)", "VIX divergence")) }
                    } } finally { Heartbeat.stepEnd() }
                    Heartbeat.beat(this)
                    // 22 Oct: back to the top whether holding or not (the stop lane looked at the stops meanwhile, on its own clock).
                    continue
                }
                // With the live stream up, Zerodha cards move every 3 s from ticks alone (no network).
                val streaming = com.optionslab.app.data.KiteStream.status.value == com.optionslab.app.data.KiteStream.Status.LIVE
                if (holding && streaming) {
                    // 18 Nov 2026 (review): timed on the monotonic clock too (a wall clock set back mid-wait never stretches it).
                    val untilEl = android.os.SystemClock.elapsedRealtime() + (waitEnd - System.currentTimeMillis())
                    // The cards are for the eye: on a low battery (not charging) they move less often (stops are not affected).
                    // 20 Oct, review: never waited past the 15 s window (a 6 s or 12 s step waited 18 s or 24 s before the stops).
                    val step = Battery.gap(this, 3_000)
                    while (android.os.SystemClock.elapsedRealtime() < untilEl) {
                        delay(com.optionslab.ira.BatterySaver.nextWait(untilEl - android.os.SystemClock.elapsedRealtime(), step))
                        runCatching { PositionCards.tickLive(this) }
                    }
                } else if (holding) delay((waitEnd - System.currentTimeMillis()).coerceAtLeast(0)) else {
                    // Smart scheduling (10 Oct): nothing held - the wait to the next full pass is cut into the safety-net interval
                    // (Boss's 15-60 s, 30 by default), ended early by an event a worker waits for (an order update, a position
                    // change, a news window); then only the arms the scheduler finds due run (usually none: nothing runs).
                    val gap = com.optionslab.app.data.SmartWorkers.safetyNetMs(false)
                    com.optionslab.app.data.SmartWorkers.awaitWake(minOf(next - System.currentTimeMillis(), gap))
                    if (System.currentTimeMillis() < next - 1_000L) {
                        val roundAt = System.currentTimeMillis()
                        try { Tasks.dueRound(this@WatchService) } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Throwable) {
                            Tasks.stepFailed("safety-net round", e)
                        } finally { WatchWorkers.timed("safety-net round (total)", System.currentTimeMillis() - roundAt) }
                    }
                }
                // 22 Oct: the 15-second stop check that ran here is the stop lane's now ([StopLane], beside this loop); the
                // position cards are still refreshed here at the same pace.
                if (holding) runCatching { PositionCards.refresh(this) }
                Heartbeat.beat(this)
            }
        }
    }

    @Synchronized
    private fun maybeStop() {
        // A job registered but not at its work yet (waiting for its registration, a moment) counts as running: only
        // finished or cancelled ones do not.
        if (running.values.all { it.isCompleted || it.isCancelled }) {
            ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
            stopSelf()
        }
    }

    /** Runs on the main thread (a STOP intent, Android's timeout): nothing here may block. */
    private fun stopEverything() {
        // Seen to end (no lock, no disk: this is the main thread): a start before the run's own end clears the day
        // does not report a process death.
        markEndSeen()
        val harvesting = running.containsKey(Jobs.Kind.HARVEST)
        running.values.forEach { it.cancel() }
        running.clear()
        watching = false
        if (harvesting) Tasks.publish(Tasks.LiveState(false))   // a WorkManager harvest may still be running: its card stays
        Tasks.publishWatch(Tasks.LiveState(false))
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf()
        // The non-blocking hints, never the locks: a strategy pass may hold its lock across network calls.
        // 19 Nov 2026 (audit batch 2, item 5): every book's hint (the arms' live trades, the protections, Pine, the paper book with its
        // MCX positions, the MCX arms, and Zerodha's own positions at the reconciler's last read), not only the strategies' and ORB's.
        // Memory only (the main thread): Zerodha's MCX book is left out here (its calendar may be a file read).
        if (runCatching { com.optionslab.ira.Held.any(com.optionslab.app.data.HeldNow.sources(mcx = false)) }.getOrDefault(true))
            Notifier.post(this, 2013, Notifier.APPROVAL, "Open positions are no longer being watched",
                "A position, order or strategy run is open. Its stops and targets are only checked while the watch is running " +
                    "(live stops resting at Zerodha still stand).", "strategy")
    }

    override fun onDestroy() {
        // The watch's job is cancelled below; its own finally writes the diary line (SERVICE_DESTROYED unless a reason was set).
        if (running[Jobs.Kind.LIVE]?.isActive == true) {
            if (endWhy == null) endWhy = com.optionslab.ira.WatchHealth.End.SERVICE_DESTROYED to null
            markEndSeen()
        }
        scope.cancel()
        super.onDestroy()
    }
}

/**
 * The harvest, always; the other one-shot jobs only when the service may not be started (no
 * exact-alarm permission).
 */
class FallbackWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
    private fun kind() = runCatching { Jobs.Kind.valueOf(inputData.getString(Jobs.EXTRA_KIND) ?: "") }.getOrNull()

    /**
     * The notice shown while this runs in the foreground: the harvest asks for it (a plain worker is
     * stopped at ten minutes), and expedited work shows it on Android 11 and below.
     */
    override suspend fun getForegroundInfo(): ForegroundInfo {
        val harvest = kind() == Jobs.Kind.HARVEST
        val n = Notifier.builder(applicationContext, Notifier.LIVE,
            if (harvest) "Harvesting market data" else "IraAlgo", if (harvest) "Collecting today's option chains" else "Running a scheduled job", "almanac")
            .setOngoing(true).setOnlyAlertOnce(true).setAutoCancel(false).setSilent(true)
            .build()
        val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC else 0
        return ForegroundInfo(if (harvest) Notifier.ID_HARVEST else Notifier.ID_HARVEST + 1, n, type)
    }

    override suspend fun doWork(): Result {
        val k = kind() ?: return Result.failure()
        // 19 Nov 2026 (audit batch 2, the quiet start): a scheduled job (the ticket, the settle, the harvest) may need the books.
        com.optionslab.app.data.StartGate.open("a scheduled job (${k.name.lowercase()})")
        val s = AppSettings.load()
        val session = inputData.getString(Jobs.EXTRA_SESSION)?.let { runCatching { java.time.LocalDate.parse(it) }.getOrNull() } ?: Market.today()
        if (k == Jobs.Kind.HARVEST) {
            // A fresh master and ~1500 contracts outlast the ten minutes a plain worker gets. If the
            // foreground is refused (background start not allowed on Android 12+, dataSync budget spent),
            // run anyway: the harvest stores as it goes, so a stopped attempt's rerun resumes where it was.
            try {
                setForeground(getForegroundInfo())
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (_: Exception) {
            }
        }
        return try {
            when (k) {
                Jobs.Kind.TICKET -> Tasks.ticket(applicationContext, s)
                Jobs.Kind.SETTLE -> Tasks.settle(applicationContext, s)
                Jobs.Kind.HARVEST -> try {
                    Tasks.harvest(applicationContext, s, session) { stage, p -> Tasks.publish(Tasks.LiveState(true, stage, p, System.currentTimeMillis())) }
                } catch (e: kotlinx.coroutines.CancellationException) {
                    throw e      // stopped by the system: WorkManager reschedules it, and nothing failed
                } catch (e: Exception) {
                    if (isStopped) throw kotlinx.coroutines.CancellationException("stopped")   // a read cut by the stop: not a failure
                    SecurePrefs.put("harvest.last", "$session: did not complete (${Tasks.reason(e)})")
                    // System stops count toward runAttemptCount; the budget is the session's own count of real failures.
                    return if (Tasks.harvestFailed(session) < Tasks.HARVEST_TRIES) Result.retry() else Result.failure()
                } finally { Tasks.publish(Tasks.LiveState(false)) }
                Jobs.Kind.REMIND -> Tasks.remind(applicationContext, s)
                Jobs.Kind.LIVE -> Unit
            }
            Result.success()
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Exception) {
            if (runAttemptCount < 2) Result.retry() else Result.failure()
        }
    }
}

/**
 * 20 Oct, review: the books the NSE pass's 15-second check also serves that [WatchService]'s "holding" left out - the paper
 * book's own open positions and resting orders (a manual paper trade, or one held only by Night, VIX divergence or an MCX
 * paper arm) and those arms' open trades. Without them, a resting paper stop waited for the ~60 s full pass with no stream.
 * Memory only (never a lock or a vault read); a paper book not loaded yet counts as held (open positions come first).
 */
internal object HeldBooks {
    // 20 Oct, enhancement round 1 (idea 7): read from the one shared gathering ([com.optionslab.app.data.HeldNow]).
    fun paperOrMinuteArms(): Boolean = runCatching {
        val s = com.optionslab.app.data.HeldNow.sources()
        s.paperBook != false || s.night || s.vixDiv || s.mcxArms
    }.getOrDefault(true)
}
