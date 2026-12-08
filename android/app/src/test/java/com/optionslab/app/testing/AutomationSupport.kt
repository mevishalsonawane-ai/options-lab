package com.optionslab.app.testing

import android.content.Context
import com.optionslab.app.data.ExpirySquareOff
import com.optionslab.app.data.FlatBySquareOff
import com.optionslab.app.data.Market
import com.optionslab.app.data.OrbArms
import com.optionslab.app.data.PineAuto
import com.optionslab.app.data.PineScripts
import com.optionslab.app.security.Integrity
import com.optionslab.app.security.SecurePrefs
import com.optionslab.app.security.Vault
import com.optionslab.app.work.Alerts
import com.optionslab.engine.IST
import com.optionslab.engine.Upstox
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZonedDateTime

/**
 * TEST ONLY helpers for the strategies and automation tests (Strategies, ORB arms, Pine auto-trade,
 * expiry square-off, loss breaker). Nothing here reaches the network or an APK.
 *
 * Reflection is used only on test state the app keeps in memory for a whole process (a cache, a
 * "told once" set, the security report cache), so each test starts on a fresh phone without a seam.
 */
object AutomationSupport {
    /**
     * 22 Nov 2026 (B6 review): the app's start logs two entries in the change timeline in the background - Liquidity's no-twin rule, once
     * per phone ([TestApp] starts LiquidityTest; its one-time mark: [com.optionslab.app.data.TimelineOnce]), and the commodities' own limits
     * (Autopilot's own init, while they are on). A test that counts the timeline's entries waits for both (at most [waitMs]) after
     * Autopilot's init, then starts from an empty timeline (memory and file); neither comes back. Since B6-F it also waits for the start's
     * last step, the dead order limits' decision (no entry on a fresh phone). Not all in [waitMs]: the test fails here, saying so (never a
     * later count off by one).
     */
    fun settleStartTimeline(context: Context, waitMs: Long = 5_000L) {
        val end = System.currentTimeMillis() + waitMs
        val split = com.optionslab.ira.AutoChange.segmentSplit().target
        val mcxOwn = runCatching { com.optionslab.app.data.AppSettings.load().mcxOwnLimits }.getOrDefault(false)
        fun noTwin() = com.optionslab.app.data.TimelineOnce.done(com.optionslab.app.data.TimelineOnce.LIQ_NO_TWIN) == true
        fun splitLogged() = !mcxOwn || com.optionslab.app.ira.Autopilot.book.value.entries.any { it.change.target == split }
        // (And B6-F's dead order limits' decision, the start's last step: nothing set on a fresh phone, so decided with no entry.)
        fun deadLimits() = com.optionslab.app.security.SecurePrefs.getBoolean(com.optionslab.app.ira.Autopilot.K_DEAD_LIMITS, false)
        while (!(noTwin() && splitLogged() && deadLimits()) && System.currentTimeMillis() < end) Thread.sleep(20)
        check(noTwin() && splitLogged() && deadLimits()) {
            "the start's timeline entries did not land in ${waitMs} ms (no-twin marked: ${noTwin()}, commodities' split logged: ${splitLogged()}, " +
                "dead limits decided: ${deadLimits()})"
        }
        com.optionslab.app.ira.Autopilot.resetForTest()
        File(context.noBackupFilesDir, "autopilot").deleteRecursively()
    }

    /** Today (IST, as the app sees it) at [h]:[m]. */
    fun todayAt(h: Int, m: Int = 0): ZonedDateTime = Market.today().atTime(LocalTime.of(h, m)).atZone(IST)

    /** The first NSE trading day on or after today, at [h]:[m] (Pine only decides while the market is open). */
    fun tradingDayAt(h: Int, m: Int = 0): ZonedDateTime {
        var d = Market.today()
        while (!Market.isTradingDay(d)) d = d.plusDays(1)
        return d.atTime(LocalTime.of(h, m)).atZone(IST)
    }

    /**
     * Now by the MARKET's clock ([Market.now]: the test rule's noon on a trading day, or the test's own clock), five seconds back
     * and never past 15:00. 25 Oct (the Sunday CI run): it read the wall clock before, so at a weekend the arms' "now" was two
     * days after [Market.today] and their day counts came out empty; the fake Zerodha stamps its orders from the same clock
     * ([FakeKite]), so the two can never drift apart again.
     */
    fun earlierToday(): ZonedDateTime {
        val now = Market.now().minusSeconds(5)
        return if (now.hour * 60 + now.minute >= 15 * 60) now.with(LocalTime.of(15, 0)) else now
    }

    /** 30 Oct: the names of the shadow-only passes the watch handed over ([com.optionslab.app.data.OffShadow.runLate]) in this test. */
    val lateShadow = java.util.concurrent.CopyOnWriteArrayList<String>()

    /** Live mode with real orders on, no entry cut-off (tests run at any hour). */
    fun liveSettings(live: Boolean = true) {
        // 22 Oct: the typed-"yes" gate off here (its own tests turn it on): these tests drive the paths behind it.
        // 30 Oct: Live also turns "AI trades go live" on, as going Live with the PIN does in the app (the entry door now asks it of the
        // ORB family's and Pine's live entries too); Paper turns it off. A test about it sets it itself after this.
        SecurePrefs.putAll(mapOf("k.mode" to if (live) "live" else "sandbox", "k.allow" to live, "g.cutoff" to -1, com.optionslab.app.data.AppSettings.TYPED_YES_KEY to false,
            com.optionslab.app.ira.IraNewsTrades.PAPER_KEY to !live))
    }

    /** The security check as the app last saw it: clean, or a device that failed it. */
    fun security(compromised: Boolean) {
        val f = if (compromised) listOf(Integrity.Finding("Root", Integrity.Severity.DANGER, "su binaries, Magisk or test-keys present"))
        else listOf(Integrity.Finding("Root", Integrity.Severity.OK, "no root indicators found"))
        static(Integrity::class.java, "cached", f)
        static(Integrity::class.java, "cachedAt", android.os.SystemClock.elapsedRealtime())
    }

    /** Forget the expiry square-off's "already told today" set (it lives for the whole process). */
    fun resetExpiryTold() {
        @Suppress("UNCHECKED_CAST")
        (field(ExpirySquareOff::class.java, "told").get(ExpirySquareOff) as MutableSet<String>).let { synchronized(it) { it.clear() } }
    }

    /** Drop a store's in-memory copy so the next read comes from its encrypted file, as after a restart. */
    fun reloadFromDisk(store: Any) = static(store.javaClass, "cache", null)

    /** Every test clock back to the real one. */
    fun realClocks() {
        OrbArms.testNow = null; OrbArms.testIndexBars = null; OrbArms.testHistoryBars = null; OrbArms.testOtherIndexBars = null; OrbArms.testHeroBars = null; OrbArms.testHeroReadMs = null; OrbArms.testWallMs = null; OrbArms.testWarmDownload = null; OrbArms.testLostSearch = null; OrbArms.testOptionBars = null; OrbArms.testTwinHolders = null; OrbArms.testK75Bars = null; OrbArms.testK75Verdict = null; ExpirySquareOff.testNow = null; FlatBySquareOff.testNow = null; FlatBySquareOff.resetForTest(); PineAuto.testNow = null; PineAuto.testBars = null
    }

    fun clearAlerts() = Alerts.queue.value.forEach { Alerts.dismiss(it.id) }
    fun alerts(): List<String> = Alerts.queue.value.map { (it.title?.let { t -> "$t: " } ?: "") + it.text }

    /** PineScripts is not started by TestApp (it has a loader thread): start it on this test's empty directory. */
    fun freshPine(context: Context) {
        PineScripts.init(context)
        PineScripts.wipe()
    }

    /** The day's Upstox option list the paper account and the auto-traders pick contracts from (no download). */
    fun contracts(context: Context, list: List<Upstox.Contract>) {
        val arr = JSONArray()
        list.forEach { arr.put(JSONArray().put(it.underlying).put(it.expiry.toString()).put(it.strike).put(it.right.name).put(it.lotSize).put(it.instrumentKey).put(it.tradingSymbol)) }
        File(context.filesDir, "contracts.json").writeText(JSONObject().put("day", Market.today().toString()).put("c", arr).toString())
    }

    /**
     * Write the ORB arms' encrypted state as the app would have saved it, and make the arms read it. Without a "migrated"
     * list it is a book saved after every one-time change (06 Oct's switch-off and retirement, 07 Oct's un-retirement and the MIDCPNIFTY
     * books joining Liquidity's switch, 9 Oct's parking of FINNIFTY and ORB Sweep), so loading it changes
     * nothing; a test of a change passes its own list (an empty one: saved before all of them).
     */
    fun orbState(context: Context, o: JSONObject) {
        if (!o.has("migrated")) o.put("migrated", JSONArray().put(OrbArms.OFF_LOSERS).put(com.optionslab.engine.orb.RetiredArms.MIGRATION).put(com.optionslab.engine.orb.RetiredArms.UNRETIRE)
            .put(com.optionslab.engine.orb.LiquidityRules.MIDCP_JOIN).put(com.optionslab.engine.orb.ParkedArms.MIGRATION)
            .put(com.optionslab.engine.orb.FamilyPark.MIGRATION).put(OrbArms.LIQ_SWITCH_CLEAR).put(OrbArms.ORB_REREST))
        OrbArms.wipe()
        Vault.writeFile(File(context.filesDir, "orb.vault"), o.toString().toByteArray(Charsets.UTF_8))
    }

    /** One 5-minute candle starting at [start]. */
    fun bar(start: ZonedDateTime, close: Double) = Upstox.Bar(start.toEpochSecond(), close, close + 5, close - 5, close, 1000, 0)

    /** [n] completed 5-minute candles ending with the one that closed just before [now], the last one at [lastClose]. */
    fun bars(now: ZonedDateTime, closes: List<Double>): List<Upstox.Bar> {
        val lastStart = now.withSecond(0).withNano(0).let { it.minusMinutes((it.minute % 5).toLong()) }.minusMinutes(5)
        return closes.mapIndexed { i, c -> bar(lastStart.minusMinutes(5L * (closes.size - 1 - i)), c) }
    }

    fun expiryAfter(days: Long): LocalDate = Market.today().plusDays(days)

    /** NIFTY 24500 CE, [days] out, as Zerodha lists it (lot 75), and the leg that names it by strike. */
    const val NIFTY_CE = "NIFTY26OCT24500CE"
    const val NIFTY_PE = "NIFTY26OCT24500PE"
    fun niftyOptions(kite: FakeKite, expiry: LocalDate = expiryAfter(9)) {
        kite.instruments += FakeKite.Ins(12_345_678, NIFTY_CE, "NIFTY", expiry, 24_500.0, "CE", 75)
        kite.instruments += FakeKite.Ins(12_345_679, NIFTY_PE, "NIFTY", expiry, 24_500.0, "PE", 75)
    }

    /** A saved-strategy definition: one leg per (position, CE/PE) at the 24500 strike, weekly expiry, a 30-point stop. */
    fun strategy(name: String = "Test basket", vararg legs: Pair<com.optionslab.engine.strategy.Position, com.optionslab.engine.strategy.OptionType>,
                 lots: Int = 1, sl: Double? = 30.0, product: com.optionslab.engine.strategy.Product = com.optionslab.engine.strategy.Product.NRML) =
        com.optionslab.engine.strategy.StrategyDef(
        name = name, underlying = "NIFTY", underlyingExchange = "NSE_INDEX", product = product,
        entryTime = LocalTime.of(9, 20), exitTime = LocalTime.of(15, 15),
        legs = legs.mapIndexed { i, (pos, t) ->
            com.optionslab.engine.strategy.LegDef(i + 1, com.optionslab.engine.strategy.Segment.OPTIONS, pos, lots, t,
                com.optionslab.engine.strategy.StrikeMode.STRIKE, strike = 24_500.0, expiry = "weekly", slPts = sl)
        },
    )

    private fun field(c: Class<*>, name: String) = c.getDeclaredField(name).apply { isAccessible = true }
    private fun static(c: Class<*>, name: String, v: Any?) { field(c, name).set(null, v) }

}

/**
 * A test of this area still running after [seconds] prints its stack and is interrupted, so a stuck wait fails with
 * its place instead of holding the whole CI job (Robolectric runs every test on one thread).
 */
class AutomationWatchdog(private val seconds: Long = 240) : org.junit.rules.TestRule {
    override fun apply(base: org.junit.runners.model.Statement, description: org.junit.runner.Description) =
        object : org.junit.runners.model.Statement() {
            override fun evaluate() {
                val thread = Thread.currentThread()
                val timer = java.util.Timer("automation-watchdog ${description.methodName}", true)
                var dumped = false
                timer.schedule(object : java.util.TimerTask() {
                    override fun run() {
                        if (!dumped) {
                            dumped = true
                            System.err.println("WATCHDOG ${description.displayName} still running after $seconds s; test thread:")
                            thread.stackTrace.forEach { System.err.println("    at $it") }
                        }
                        thread.interrupt()
                    }
                }, seconds * 1000, 5_000)
                try { base.evaluate() } finally { timer.cancel(); Thread.interrupted() }
            }
        }
}
