package com.optionslab.app.data

import com.optionslab.app.testing.AutomationSupport
import com.optionslab.app.testing.FakeKite
import com.optionslab.app.testing.NetworkGuard
import com.optionslab.app.testing.RobolectricTest
import com.optionslab.app.work.Alerts
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeFalse
import org.junit.Before
import org.junit.Test
import org.robolectric.annotation.ConscryptMode

/**
 * 7 Nov (Boss: "if any manual order is placed, then stoploss and target (profit lock) order should be placed by the application"):
 * "Stop and target on my manual positions" ([ManualCover]) against the fake Kite. A live option bought by hand that nothing in the
 * app follows gets protectLive's SL 10 points under its average and a target 10 points over it (Boss, 23 Nov 2026; 95% and 110% before),
 * after two looks 20 s apart; an arm's or Pine's
 * position, one with Boss's own stop working, one whose protection Boss removed today are never touched; off or in Paper nothing
 * happens; three refusals are said loudly and it stops trying.
 * 2 Dec 2026 (Boss's diagnostics, 1 Dec: protections' SELLs refused by Zerodha for margin - they would have opened shorts): a protection
 * never sells more than is held long less every working sale on the contract, so whenever its stop rests at Zerodha its target is the
 * app's own (watched by the app, no LIMIT order beside the stop) on every product, NRML included.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class ManualCoverTest : RobolectricTest() {
    private lateinit var kite: FakeKite
    private val sym = "NIFTY26N0925150CE"

    @Before fun up() {
        assumeFalse("IraGoldAlgo places no stop on manual positions", com.optionslab.app.BuildConfig.GOLD)
        kite = FakeKite()
        kite.instruments += FakeKite.Ins(12_345_679, sym, "NIFTY", Market.today().plusDays(2), 25_150.0, "CE", 65)
        kite.position(sym, 130, 125.35)
        // 7 Nov, review: comfortably over the stop (23 Nov 2026: 10 points, 115.35) and its room (1% of the average), under the target
        // (10 points, 135.35).
        kite.quote("NFO:$sym", 126.0, 125.95, 126.05)
        kite.login()
        AutomationSupport.liveSettings()
        Alerts.forgetPosted()
        // The banners' 20-second repeat filter is process-wide: an earlier test's identical words would hide this test's banner.
        com.optionslab.app.testing.Background.clearAlerts()
        DayOco.resetForTest()
        ManualCover.resetForTest(on = true)
    }

    @After fun down() {
        ManualCover.resetForTest(on = false)
        ManualCover.attachForTest(null)
        pineHeld(emptyMap())
        Market.testClock = null
        if (::kite.isInitialized) kite.close()
        assertEquals("no test may reach the internet", emptyList<String>(), NetworkGuard.blocked.toList())
    }

    /** One look, as the watch's pass makes it. */
    private fun look() = runBlocking { ManualCover.run(AppSettings.load()) }

    /** The market's clock [sec] seconds on (still ticking). */
    private fun later(sec: Long) {
        val at = Market.now().toInstant().plusSeconds(sec)
        Market.testClock = java.time.Clock.offset(java.time.Clock.system(com.optionslab.engine.IST), java.time.Duration.between(java.time.Instant.now(), at))
    }

    /** The market's clock at [h]:[m] IST today (still ticking). */
    private fun at(h: Int, m: Int) {
        val t = Market.today().atTime(h, m).atZone(com.optionslab.engine.IST).toInstant()
        Market.testClock = java.time.Clock.offset(java.time.Clock.system(com.optionslab.engine.IST), java.time.Duration.between(java.time.Instant.now(), t))
    }

    /** Two looks 25 s apart: what acts. */
    private fun twoLooks() { look(); later(25); look() }

    private fun writes() = kite.requests.filter { it.method != "GET" && !it.path.startsWith("/margins") && !it.path.startsWith("/charges") }
    private fun said(t: String) = Alerts.posted.any { it.text.contains(t) }

    /** Pine's live holdings as [ZerodhaSync.beliefs] reads them (memory). */
    @Suppress("UNCHECKED_CAST")
    private fun pineHeld(m: Map<Long, PineAuto.Held>) {
        val f = PineAuto::class.java.getDeclaredField("_held").apply { isAccessible = true }
        (f.get(null) as MutableStateFlow<Map<Long, PineAuto.Held>>).value = m
    }

    // ---- a manual position ---------------------------------------------------------------------------------------------------

    @Test fun aManualPositionGetsAStopAt80PercentAndATargetAt140AfterTwoLooks() {
        look()
        assertTrue("one look is never enough", writes().isEmpty())
        later(5); look()
        assertTrue("two looks under 20 s apart are not enough", writes().isEmpty())
        later(20); look()
        val placed = kite.placed
        // (2 Dec 2026: only the stop rests at Zerodha - a target LIMIT beside it would be a second sale of the same lots, a short; the
        // target is the app's own, on every product.)
        assertEquals(listOf("SL"), placed.map { it.form["order_type"] })
        assertEquals(listOf("SELL"), placed.map { it.form["transaction_type"] })
        assertEquals(listOf("130"), placed.map { it.form["quantity"] })
        assertEquals(listOf("NRML"), placed.map { it.form["product"] })
        // 23 Nov 2026 (Boss: 10 points each way on the premium): 125.35 - 10 = 115.35 and + 10 = 135.35, both on the tick.
        assertEquals(115.35, placed[0].form.getValue("trigger_price").toDouble(), 1e-9)
        val p = runBlocking { Protections.active() }.single()
        assertTrue(p.live); assertEquals(sym, p.symbol); assertEquals(130, p.qty)
        assertEquals(115.35, p.stop!!, 1e-9); assertEquals(135.35, p.target!!, 1e-9)
        assertTrue("the app watches the target", p.appTarget); assertEquals(null, p.targetOrderId)
        assertTrue(Alerts.posted.any { it.kind == Alerts.Kind.SUCCESS && it.text.contains("you bought 130 yourself") })
        assertTrue(Diag.lines().any { it.contains("[protection]") && it.contains("you bought 130 yourself") })
        assertEquals(1, ManualCover.tallyForTest().protectedN)
        assertTrue(ManualCover.line(), ManualCover.line().contains("on; today protected 1"))
        // Protected now: later looks place nothing more.
        val n = writes().size
        later(25); look(); later(25); look()
        assertEquals(n, writes().size)
    }

    @Test fun aQuantityChangedBetweenTheLooksStartsThemAgain() {
        look()
        kite.position(sym, 195, 124.0)                     // more bought by hand meanwhile
        later(25); look()
        assertTrue(writes().isEmpty())
        later(25); look()
        assertEquals(listOf("195"), kite.placed.map { it.form["quantity"] })      // (2 Dec 2026: the stop; the target is the app's)
    }

    @Test fun alreadyAtTheTargetOnlyTheStopIsPlacedAndSaid() {
        kite.quote("NFO:$sym", 180.0, 179.95, 180.05)
        twoLooks()
        assertEquals(listOf("SL"), kite.placed.map { it.form["order_type"] })
        assertTrue(said("only the stop was placed"))
    }

    @Test fun alreadyDown5PercentNothingIsPlacedAndBossIsToldOnce() {
        kite.quote("NFO:$sym", 95.0, 94.95, 95.05)
        twoLooks(); later(25); look(); later(25); look()
        assertTrue(writes().isEmpty())
        assertEquals(1, Alerts.posted.count { it.text.contains("no stop was placed") })
        assertEquals(1, ManualCover.tallyForTest().leftAlone)
    }

    // ---- never touched ----------------------------------------------------------------------------------------------------------

    @Test fun pinesOrAnArmsPositionIsNeverTouched() {
        pineHeld(mapOf(7L to PineAuto.Held(sym, "CE", 130, 65, 125.35, Market.today().toString(), live = true, kite = sym)))
        twoLooks(); later(25); look()
        assertTrue("followed by Pine: nothing placed", writes().isEmpty())
    }

    @Test fun aPositionTheAppsOwnArmOrderBoughtIsNeverTouched() {
        // Today's fill came from an arm's live order (its Zerodha tag), not yet in the arm's book.
        kite.orders["9002"] = FakeKite.Order("9002", sym, "NFO", "BUY", 130, "NRML", "LIMIT", 125.35, 0.0, "iraarm", "COMPLETE",
            filled = 130, avg = 125.35)
        twoLooks(); later(25); look()
        assertTrue(writes().isEmpty())
    }

    @Test fun aManualOrderFromTheAppsOwnScreenIsCovered() {
        // "iraalgo" is the app's hand-order tag: Boss's own buy.
        kite.orders["9003"] = FakeKite.Order("9003", sym, "NFO", "BUY", 130, "NRML", "LIMIT", 125.35, 0.0, "iraalgo", "COMPLETE",
            filled = 130, avg = 125.35)
        twoLooks()
        assertEquals(listOf("SL"), kite.placed.map { it.form["order_type"] })
    }

    @Test fun bossesOwnWorkingStopOrGttMeansHandsOff() {
        kite.orders["9001"] = FakeKite.Order("9001", sym, "NFO", "SELL", 130, "NRML", "SL", 99.0, 100.0, "", "TRIGGER PENDING")
        twoLooks(); later(25); look()
        assertTrue("Boss's stop is working: nothing placed", writes().isEmpty())
        assertEquals(1, ManualCover.tallyForTest().leftAlone)
        kite.orders.remove("9001")
        kite.gtts[5_001L] = org.json.JSONObject().put("id", 5_001L).put("type", "single").put("status", "active")
            .put("created_at", "2026-11-07 10:00:00")
            .put("condition", org.json.JSONObject().put("exchange", "NFO").put("tradingsymbol", sym)
                .put("trigger_values", org.json.JSONArray().put(100.0)).put("last_price", 120.0))
            .put("orders", org.json.JSONArray())
        later(25); look(); later(25); look()
        assertTrue("an active GTT: nothing placed", writes().isEmpty())
    }

    @Test fun shortsFuturesAndCncAreNeverTouched() {
        kite.flat()
        kite.position(sym, -65, 125.35)
        kite.position("NIFTY26NOVFUT", 75, 25_100.0)
        kite.position("RELIANCE", 10, 1_400.0, product = "CNC", exchange = "NSE")
        twoLooks(); later(25); look()
        assertTrue(writes().isEmpty())
    }

    @Test fun aProtectionBossRemovedTodayIsNotAddedAgain() {
        twoLooks()
        val p = runBlocking { Protections.active() }.single()
        assertTrue(runBlocking { Protections.remove(p.id) }.startsWith("Protection removed"))
        val n = kite.placed.size
        later(25); look(); later(25); look(); later(25); look()
        assertEquals("removed by Boss today: respected", n, kite.placed.size)
        assertTrue(ManualCover.line(), ManualCover.line().contains("left alone 1"))
    }

    // ---- off, Paper, hours ------------------------------------------------------------------------------------------------------

    @Test fun switchedOffNothingHappens() {
        ManualCover.resetForTest(on = false)
        twoLooks(); later(25); look()
        assertTrue(writes().isEmpty())
    }

    /** 7 Nov, review: the start's read not landed yet: the pass reads the switch itself, and follows what is saved. */
    @Test fun notReadYetThePassReadsTheSwitchAndFollowsIt() {
        com.optionslab.app.security.SecurePrefs.put("g.manualCover.on", false)
        com.optionslab.app.security.SecurePrefs.flush()
        ManualCover.resetForTest(on = true, loaded = false)
        twoLooks()
        assertTrue("saved off: nothing", writes().isEmpty())
        assertFalse(ManualCover.isOn())
        assertTrue(ManualCover.view.value.loaded)
        com.optionslab.app.security.SecurePrefs.put("g.manualCover.on", true)
        com.optionslab.app.security.SecurePrefs.flush()
        ManualCover.resetForTest(on = false, loaded = false)
        later(25); look(); later(25); look()
        assertEquals("saved on (the default): covered", listOf("SL"), kite.placed.map { it.form["order_type"] })
    }

    @Test fun inPaperModeNothingHappens() {
        AutomationSupport.liveSettings(live = false)
        twoLooks(); later(25); look()
        assertTrue(writes().isEmpty())
    }

    @Test fun outsideTheSessionNothingHappens() {
        at(15, 25); look(); later(25); look()
        at(9, 10); look(); later(25); look()
        assertTrue(writes().isEmpty())
        at(9, 16); look(); later(25); look()
        assertEquals("in the session", listOf("SL"), kite.placed.map { it.form["order_type"] })
    }

    @Test fun onItsExpiryDayItIsLeftToTheExpirySquareOffFrom1500() {
        kite.instruments.clear()
        kite.instruments += FakeKite.Ins(12_345_679, sym, "NIFTY", Market.today(), 25_150.0, "CE", 65)
        runBlocking { Broker.instruments() }
        at(15, 1); look(); later(25); look(); later(25); look()
        assertTrue("the square-off closes it at 15:05: no stop and target a moment before", writes().isEmpty())
        at(14, 30); look(); later(25); look()
        assertEquals("earlier that day it is covered", listOf("SL"), kite.placed.map { it.form["order_type"] })
    }

    // ---- refusals ----------------------------------------------------------------------------------------------------------------

    @Test fun threeRefusalsAreSaidLoudlyAndItStopsTrying() {
        repeat(3) { kite.nextPlace(FakeKite.Reply.INPUT_EXCEPTION) }
        twoLooks()
        assertEquals(1, kite.placed.size)
        assertFalse("not yet given up", said("is NOT protected"))
        later(25); look()
        assertEquals("a minute between attempts at least", 1, kite.placed.size)
        later(40); look()
        later(65); look()
        assertEquals(3, kite.placed.size)
        assertTrue(Alerts.posted.any { it.kind == Alerts.Kind.ERROR && it.text.contains("is NOT protected") && it.text.contains("tried 3 times") })
        assertEquals(1, ManualCover.tallyForTest().failed)
        later(65); look(); later(65); look()
        assertEquals("it stops trying for the day", 3, kite.placed.size)
        assertTrue(runBlocking { Protections.active() }.isEmpty())
    }

    @Test fun theGiveUpIsABannerAsWellAsANotificationWhenTheAppRuns() {
        ManualCover.attachForTest(context)
        repeat(3) { kite.nextPlace(FakeKite.Reply.INPUT_EXCEPTION) }
        twoLooks(); later(65); look(); later(65); look()
        assertEquals(3, kite.placed.size)
        assertEquals("one banner (the notification's own is not shown twice)", 1,
            Alerts.posted.count { it.kind == Alerts.Kind.ERROR && it.text.contains("is NOT protected") })
    }

    @Test fun aFailedPriceReadIsNoAttemptAndNoRefusal() {
        kite.down += "/quote"
        twoLooks(); later(65); look(); later(65); look(); later(65); look()
        assertTrue("no price: nothing placed", writes().isEmpty())
        assertFalse(said("is NOT protected"))
        kite.down -= "/quote"
        later(65); look()
        assertEquals(listOf("SL"), kite.placed.map { it.form["order_type"] })
    }

    @Test fun justOverTheStopIsTooCloseNothingIsPlaced() {
        kite.quote("NFO:$sym", 116.0, 115.95, 116.05)                 // 0.65 over the 115.35 stop: under 1% of the average
        twoLooks(); later(25); look()
        assertTrue(writes().isEmpty())
        assertEquals(1, Alerts.posted.count { it.text.contains("no stop was placed") })
        kite.quote("NFO:$sym", 126.0, 125.95, 126.05)                 // back up: covered then
        later(25); look()
        assertEquals(listOf("SL"), kite.placed.map { it.form["order_type"] })
    }

    // ---- 7 Nov, review: spreads, two products, a carried position, Boss's exit in between --------------------------------------

    @Test fun aWingIsLeftAloneWhileTheAccountIsShortAnOptionOnTheSameIndex() {
        kite.position("NIFTY26N1625000PE", -65, 80.0)                 // the short leg of a spread (any expiry)
        twoLooks(); later(25); look(); later(25); look()
        assertTrue("covering the wing alone could leave the short naked", writes().isEmpty())
        assertEquals("said once", 1, Alerts.posted.count { it.text.contains("left alone (part of a spread)") })
    }

    @Test fun aContractHeldAsBothMisAndNrmlIsLeftAloneAndSaidOnce() {
        kite.position(sym, 65, 125.0, product = "MIS")
        twoLooks(); later(25); look(); later(25); look()
        assertTrue(writes().isEmpty())
        assertEquals(1, Alerts.posted.count { it.text.contains("held as both MIS and NRML: set the stops yourself") })
    }

    @Test fun aCarriedPositionsProtectionRemovedYesterdayIsNotAddedAgain() {
        kite.flat()
        kite.overnight(sym, 130, 125.35)                              // NRML, held since yesterday
        val now = Market.now()
        val yesterday = now.toLocalDate().minusDays(1).atTime(12, 0).atZone(com.optionslab.engine.IST).toInstant()
        Market.testClock = java.time.Clock.offset(java.time.Clock.system(com.optionslab.engine.IST), java.time.Duration.between(java.time.Instant.now(), yesterday))
        val said = runBlocking { Protections.protectLive(sym, "NFO", "NRML", 130, 126.0, 119.0, null, 138.0) }
        assertTrue(said, said.startsWith("Protected"))
        val p = runBlocking { Protections.active() }.single()
        assertTrue(runBlocking { Protections.remove(p.id) }.startsWith("Protection removed"))   // Boss removed it yesterday
        Market.testClock = java.time.Clock.offset(java.time.Clock.system(com.optionslab.engine.IST), java.time.Duration.between(java.time.Instant.now(), now.toInstant()))
        val n = kite.placed.size
        twoLooks(); later(25); look()
        assertEquals("the same carried position: Boss's removal still holds", n, kite.placed.size)
        assertTrue("said as removed earlier, not today", Diag.lines().any { it.contains("its protection was removed earlier") })
    }

    @Test fun anIntradayBuyTodayIsCoveredAfterAnEarlierDaysRemoval() {
        kite.flat()
        kite.position(sym, 130, 125.35, product = "MIS")
        val now = Market.now()
        val yesterday = now.toLocalDate().minusDays(1).atTime(12, 0).atZone(com.optionslab.engine.IST).toInstant()
        Market.testClock = java.time.Clock.offset(java.time.Clock.system(com.optionslab.engine.IST), java.time.Duration.between(java.time.Instant.now(), yesterday))
        runBlocking { Protections.protectLive(sym, "NFO", "MIS", 130, 126.0, 119.0, null, 138.0) }
        runBlocking { Protections.remove(Protections.active().single().id) }
        Market.testClock = java.time.Clock.offset(java.time.Clock.system(com.optionslab.engine.IST), java.time.Duration.between(java.time.Instant.now(), now.toInstant()))
        val n = kite.placed.size
        twoLooks()
        // (22 Nov 2026, B6 review: intraday only the stop rests at Zerodha; the target is the app's own.)
        assertEquals("a new day's intraday buy is covered", listOf("SL"), kite.placed.drop(n).map { it.form["order_type"] })
        assertTrue(runBlocking { Protections.active() }.single { it.symbol == sym }.appTarget)
    }

    @Test fun bossesOwnExitSentJustBeforePlacingIsRespected() {
        look(); later(25)
        // Boss's own stop arrives between the look's read and the placing (here: as the price is read fresh).
        kite.afterNext("/quote") {
            kite.orders["9101"] = FakeKite.Order("9101", sym, "NFO", "SELL", 130, "NRML", "SL", 110.0, 111.0, "", "TRIGGER PENDING")
        }
        look()
        assertTrue("re-read in the exit turn: nothing placed beside Boss's stop", writes().isEmpty())
    }

    // ---- 7 Nov, second review: hedges, the check in the lock, untracked exits, endedAt ----------------------------------------

    private fun autoProtected(): Protections.Item {
        twoLooks()
        return runBlocking { Protections.active() }.single { it.symbol == sym }.also { assertTrue("set by this switch", it.auto) }
    }

    @Test fun aWingBoughtFirstLosesItsAutomaticStopWhenTheShortFills() {
        ManualCover.attachForTest(context)
        val p = autoProtected()
        // Boss now sells the spread's short leg: the bought PE was its wing.
        kite.position("NIFTY26N1625000PE", -65, 80.0)
        later(25); look()
        assertEquals("one look is never enough", 1, runBlocking { Protections.active() }.size)
        later(25); look()
        assertTrue("taken off after two looks 20 s apart", runBlocking { Protections.active() }.isEmpty())
        assertEquals(com.optionslab.ira.ManualCoverRule.UNHEDGED, runBlocking { Protections.endedSince(0) }.last().note)
        assertEquals("CANCELLED", kite.order(p.stopOrderId!!).status)
        assertEquals("its target was the app's: no order to cancel", null, p.targetOrderId)
        assertEquals("said once, loudly", 1, Alerts.posted.count { it.kind == Alerts.Kind.ERROR && it.text.contains("removed because it is now part of a spread/hedge") })
        later(25); look()
        assertEquals(1, Alerts.posted.count { it.text.contains("removed because it is now part of a spread/hedge") })
    }

    @Test fun aWorkingOptionSellMakesItASpreadAndTakesOffOnlyAutomaticProtections() {
        // Boss's own protection on another NIFTY long, set by hand: never touched.
        val own = "NIFTY26N0925200CE"
        kite.instruments += FakeKite.Ins(12_345_680, own, "NIFTY", Market.today().plusDays(2), 25_200.0, "CE", 65)
        kite.position(own, 65, 100.0); kite.quote("NFO:$own", 101.0, 100.95, 101.05)
        assertTrue(runBlocking { Protections.protectLive(own, "NFO", "NRML", 65, 101.0, 90.0, null, null) }.startsWith("Protected"))
        val p = autoProtected()
        assertTrue(p.symbol == sym)
        // The short leg's sell is still working (it would open a short).
        kite.orders["9201"] = FakeKite.Order("9201", "NIFTY26N1625000PE", "NFO", "SELL", 65, "NRML", "LIMIT", 85.0, 0.0, "", "OPEN")
        later(25); look(); later(25); look()
        assertEquals("only Boss's own is left", listOf(own), runBlocking { Protections.active() }.map { it.symbol })
    }

    // 7 Nov, third review: leftover exits are never a short; none of these may take the automatic protection off.

    private fun neverUnhedged(what: String) {
        later(25); look(); later(25); look(); later(25); look()
        assertFalse(what, Alerts.posted.any { it.text.contains("removed because it is now part of a spread/hedge") })
        assertFalse(what, runBlocking { Protections.endedSince(0) }.any { it.note == com.optionslab.ira.ManualCoverRule.UNHEDGED })
    }

    /**
     * (a) The stop filled. 2 Dec 2026: its target was the app's own (no LIMIT beside the stop - a second sale of the same lots would be a
     * short), so no other half of the app's is left working: nothing taken for a spread, and nothing more sold.
     */
    @Test fun anOcoTargetStillWorkingAfterTheStopFilledIsNoShort() {
        val p = autoProtected()
        assertTrue(p.appTarget); assertEquals(null, p.targetOrderId)
        kite.fill(p.stopOrderId!!, 119.0)                            // (a) the stop filled
        assertTrue("no other half working", kite.orders.values.none { it.symbol == sym && it.side == "SELL" && it.working })
        neverUnhedged("the stop filled")
        assertEquals("the app sells nothing more", 1, kite.placed.count { it.form["transaction_type"] == "SELL" })
    }

    @Test fun bossesLeftoverStopAfterHisTargetFilledIsNoShort() {
        autoProtected()
        // (b) Boss's own contract: held this morning, his target filled, his stop still resting in Kite.
        val b = "NIFTY26N0924900PE"
        kite.position(b, 0, 100.0); kite.dayBought["NFO:$b:NRML"] = 65; kite.daySold["NFO:$b:NRML"] = 65
        kite.orders["9401"] = FakeKite.Order("9401", b, "NFO", "SELL", 65, "NRML", "SL", 90.0, 91.0, "", "TRIGGER PENDING")
        neverUnhedged("Boss's leftover stop")
        assertEquals(1, runBlocking { Protections.active() }.size)
    }

    @Test fun aPartSoldByHandUnderTheAutomaticStopIsNoShort() {
        autoProtected()
        kite.position(sym, 65, 125.35)                               // (c) Boss sold 65 of 130; the app's stop and target are still 130
        neverUnhedged("the app's own stop over a part sold")
    }

    @Test fun switchedOffItStillTakesItsOwnOffWhenTheyBecomeASpread() {
        autoProtected()
        assertTrue(ManualCover.setOn(false).startsWith("Off:"))
        kite.position("NIFTY26N1625000PE", -65, 80.0)
        val n = kite.placed.size
        later(25); look(); later(25); look()
        assertTrue("taken off while switched off", runBlocking { Protections.active() }.isEmpty())
        assertEquals("never placed anything", n, kite.placed.size)
    }

    @Test fun switchedOffMidLookPlacesNothing() {
        look(); later(25)
        kite.afterNext("/quote") { ManualCover.setOn(false) }
        look()
        assertTrue(kite.placed.isEmpty())
        assertTrue(Diag.lines().any { it.contains("checked again before placing: switched off") })
    }

    @Test fun aHangingReadInsideTheLockNeverHoldsTheStopsLong() {
        look(); later(25)
        // The look's own orders read goes through; the next one (inside the protections' lock) never answers.
        kite.afterNext("/quote") { kite.afterNext("/orders") { kite.hang += "/orders" } }
        val t = Thread { look() }.apply { start() }
        com.optionslab.app.testing.Background.await("the hang") { "/orders" in kite.hang }
        Thread.sleep(300)
        val t0 = System.nanoTime()
        runBlocking { Protections.tick() }
        val ms = (System.nanoTime() - t0) / 1_000_000
        t.join(30_000)
        kite.hang.clear()
        assertTrue("the stops' watch waited $ms ms", ms < 3_500)
        assertTrue(kite.placed.isEmpty())
        assertTrue(Diag.lines().any { it.contains("checked again before placing: Zerodha's orders not read") })
    }

    // ---- 7 Nov, fourth review -------------------------------------------------------------------------------------------------

    @Test fun switchedOffWithNoneOfItsOwnItReadsNothingMore() {
        ManualCover.resetForTest(on = false)
        kite.requests.clear()
        twoLooks(); later(25); look()
        assertTrue("no orders read", kite.requests.none { it.path == "/orders" })
        assertTrue("no holdings read", kite.requests.none { it.path == "/portfolio/holdings" })
        assertTrue(writes().isEmpty())
    }

    @Test fun theSpreadDecisionReadsThePositionsAfresh() {
        kite.position("NIFTY26N1625000PE", -65, 80.0)
        kite.requests.clear()
        look()
        // The pass's shared read (outside a pass: one read), then a fresh read after the orders for the spread decision.
        val reads = kite.requests.map { it.path }.filter { it == "/orders" || it == "/portfolio/positions" }
        assertEquals(listOf("/portfolio/positions", "/orders", "/portfolio/positions"), reads)
        assertEquals(1, Alerts.posted.count { it.text.contains("left alone (part of a spread)") })
    }

    @Test fun aLookCancelledInsideTheLockGivesTheTurnBack() {
        look(); later(25)
        kite.afterNext("/quote") { kite.afterNext("/orders") { kite.hang += "/orders" } }
        runBlocking { kotlinx.coroutines.withTimeoutOrNull(1_500) { ManualCover.run(AppSettings.load()) } }
        kite.hang.clear()
        assertTrue("the turn was given back: ${ExitCoordinator.busyForTest()}", ExitCoordinator.busyForTest().isEmpty())
        assertTrue(kite.placed.isEmpty())
    }

    @Test fun aSpreadsWorkingShortSellLeavesANewWingAlone() {
        kite.orders["9202"] = FakeKite.Order("9202", "NIFTY26N1625000PE", "NFO", "SELL", 65, "NRML", "LIMIT", 85.0, 0.0, "", "OPEN")
        twoLooks(); later(25); look()
        assertTrue(kite.placed.isEmpty())
        assertEquals(1, Alerts.posted.count { it.text.contains("left alone (part of a spread)") })
    }

    @Test fun anIndexFutureMakesTheOptionAHedge() {
        kite.position("NIFTY26NOVFUT", -75, 25_100.0)
        twoLooks(); later(25); look()
        assertTrue(writes().isEmpty())
        assertEquals("said once", 1, Alerts.posted.count { it.text.contains("left alone (a hedge") })
    }

    @Test fun aStockOptionIsAHedgeWhileTheStockIsHeld() {
        kite.flat()
        val opt = "RELIANCE26NOV1400CE"
        kite.instruments += FakeKite.Ins(12_345_681, opt, "RELIANCE", Market.today().plusDays(20), 1_400.0, "CE", 500)
        kite.position(opt, 500, 20.0); kite.quote("NFO:$opt", 21.0, 20.95, 21.05)
        kite.holdings += FakeKite.Holding("RELIANCE", 10, 1_400.0, 1_401.0)
        twoLooks(); later(25); look()
        assertTrue(writes().isEmpty())
        assertEquals(1, Alerts.posted.count { it.text.contains("left alone (a hedge") })
        kite.holdings.clear()
        // Not a hedge any more: covered after its two looks.
        later(25); look(); later(25); look()
        assertEquals("no stock: covered", listOf("SL"), kite.placed.map { it.form["order_type"] })
    }

    @Test fun aGttBossSetJustBeforePlacingIsSeenInsideTheLock() {
        look(); later(25)
        kite.afterNext("/quote") {
            kite.gtts[5_101L] = org.json.JSONObject().put("id", 5_101L).put("type", "single").put("status", "active")
                .put("created_at", "2026-11-07 10:00:00")
                .put("condition", org.json.JSONObject().put("exchange", "NFO").put("tradingsymbol", sym)
                    .put("trigger_values", org.json.JSONArray().put(110.0)).put("last_price", 126.0))
                .put("orders", org.json.JSONArray())
        }
        look()
        assertTrue("checked again in the turn: nothing placed beside Boss's GTT", writes().isEmpty())
        assertTrue(Diag.lines().any { it.contains("checked again before placing: a GTT on it is active") })
        assertFalse("never a refusal", said("is NOT protected"))
    }

    @Test fun lessHeldWhenCheckedAgainPlacesNothingAndSaysSo() {
        look(); later(25)
        // Boss sold half by hand between the fresh read and the check in the lock.
        kite.afterNext("/quote") { kite.position(sym, 65, 125.35) }
        look()
        assertTrue(kite.placed.isEmpty())
        assertTrue(Diag.lines().any { it.contains("Zerodha holds less than seen (65 of 130") })
        // The next looks start over on 65 and cover that (2 Dec 2026: the stop; the target is the app's).
        later(25); look(); later(65); look()
        assertEquals(listOf("65"), kite.placed.map { it.form["quantity"] })
    }

    @Test fun anUntrackedAppStopIsSaidLoudlyAndNotTakenForBosss() {
        kite.orders["9301"] = FakeKite.Order("9301", sym, "NFO", "SELL", 130, "NRML", "SL", 118.0, 118.5, "iraprotect", "TRIGGER PENDING")
        twoLooks(); later(25); look()
        assertTrue(writes().isEmpty())
        assertEquals("once", 1, Alerts.posted.count { it.kind == Alerts.Kind.ERROR && it.text.contains("untracked") && it.text.contains("Check Kite's order book") })
        assertTrue(Diag.lines().any { it.contains("may be resting at Zerodha untracked") })
    }

    @Test fun theWatchKicksItInItsOwnJob() {
        assertTrue(ManualCover.kick(AppSettings.load()))
        com.optionslab.app.testing.Background.await("the first look") { !ManualCover.kickRunningForTest() }
        later(25)
        assertTrue(ManualCover.kick(AppSettings.load()))
        com.optionslab.app.testing.Background.await("the second look") { !ManualCover.kickRunningForTest() }
        assertEquals(listOf("SL"), kite.placed.map { it.form["order_type"] })
        // Switched off, it still looks while one of its own protections is active (only ever to take it off) ...
        ManualCover.resetForTest(on = false)
        assertTrue("switched off with its own protection: started", ManualCover.kick(AppSettings.load()))
        com.optionslab.app.testing.Background.await("the look") { !ManualCover.kickRunningForTest() }
        assertEquals("placed nothing more", 1, kite.placed.size)                // (2 Dec 2026: the stop; the target is the app's)
        // ... and not at all without one.
        runBlocking { Protections.remove(Protections.active().single().id) }
        assertFalse("switched off, none of its own: not started", ManualCover.kick(AppSettings.load()))
    }

    @Test fun theLoudNoticesUseTheAlwaysShownChannelWithOneBanner() {
        com.optionslab.app.testing.Background.grantNotifications(context)
        com.optionslab.app.security.SecurePrefs.put("n.other", false)
        ManualCover.attachForTest(context)
        repeat(3) { kite.nextPlace(FakeKite.Reply.INPUT_EXCEPTION) }
        twoLooks(); later(65); look(); later(65); look()
        val shown = com.optionslab.app.testing.Background.notifications(context).allNotifications
            .filter { com.optionslab.app.testing.Background.text(it)?.contains("is NOT protected") == true }
        assertEquals("shown even with other alerts off", 1, shown.size)
        assertEquals(1, Alerts.posted.count { it.text.contains("is NOT protected") })
    }

    @Test fun anEndedProtectionKeepsWhenItEndedAndItsOriginAcrossARestart() {
        val p = autoProtected()
        val t0 = Market.now().toInstant().toEpochMilli()
        runBlocking { Protections.remove(p.id) }
        Protections.forgetMemoryForTest()
        val ended = runBlocking { Protections.endedSince(t0 - 1_000) }.single()
        assertEquals("removed", ended.note)
        assertTrue("auto kept", ended.auto)
        assertTrue("endedAt stamped when it ended", ended.endedAt!! >= t0)
    }

    @Test fun aRecentRemovalIsKeptBeyondTheFiftyFinished() {
        assertTrue(runBlocking { Protections.protectLive(sym, "NFO", "NRML", 130, 126.0, 119.0, null, null) }.startsWith("Protected"))
        runBlocking { Protections.remove(Protections.active().single().id) }
        // 55 more, each replacing the last (a natural end): the removal is older than the last 50 finished.
        repeat(55) { runBlocking { Protections.protectLive(sym, "NFO", "NRML", 130, 126.0, 119.0, null, null) } }
        Protections.forgetMemoryForTest()
        assertTrue("Boss's removal of the last week is kept", runBlocking { Protections.endedSince(0) }.any { it.note == "removed" })
    }

    // ---- the switch -------------------------------------------------------------------------------------------------------------

    @Test fun theSwitchIsOnByDefaultOffNeedsNoPinOnTakesItAndIsSaved() {
        ManualCover.resetForTest(on = false, loaded = false)
        ManualCover.load()
        assertTrue("on by default", ManualCover.isOn())
        assertTrue(ManualCover.setOn(false).startsWith("Off:"))
        assertFalse(ManualCover.isOn())
        assertTrue(Diag.lines().any { it.contains("Stop and target on my manual positions: off (by you)") })
        assertTrue(ManualCover.setOn(true).contains("PIN"))
        assertFalse("never on again without the PIN", ManualCover.isOn())
        com.optionslab.app.security.SecurePrefs.flush()
        ManualCover.resetForTest(on = true, loaded = false)
        ManualCover.load()
        assertFalse("read back from the settings", ManualCover.isOn())
        assertTrue(ManualCover.setOn(true, pinConfirmed = true).startsWith("On:"))
        assertTrue(ManualCover.isOn())
    }

    @Test fun eraseReturnsTheSwitchToItsDefaultAndForgetsTheDay() {
        twoLooks()
        assertTrue(ManualCover.holdsForErase())
        ManualCover.wipe()
        assertFalse(ManualCover.holdsForErase())
        assertTrue(ManualCover.isOn())
    }

    // ---- 15 Nov: covered sooner, a failed read tried again, the exchange's cancel, the sync's words ------------------------------

    /**
     * 15 Nov (Boss's diagnostics: a new manual position was covered only 60-125 s after it appeared): after a first sighting the
     * second look comes by itself just after the 20 s settle, not a whole pass later. One sighting alone still places nothing.
     */
    @Test fun aFirstSightingIsLookedAtAgainSoonAndCoveredWithoutWaitingForThePass() {
        ManualCover.followUpsForTest(0, gated = true)                 // it looks only once released (no real-time race)
        look()
        assertTrue("one look is never enough", writes().isEmpty())
        assertTrue("a follow-up look is waiting", ManualCover.followUpPendingForTest())
        later(25)                                                     // the settle has passed by the time it looks again
        ManualCover.releaseFollowUpForTest()
        // (2 Dec 2026: the stop alone rests; the target is the app's.)
        com.optionslab.app.testing.Background.await("covered by the follow-up look") { kite.placed.size == 1 }
        assertEquals(listOf("SL"), kite.placed.map { it.form["order_type"] })
        com.optionslab.app.testing.Background.await("the follow-up done") { !ManualCover.followUpPendingForTest() }
        Thread.sleep(800)
        assertEquals("a follow-up never asks for another", 1, kite.placed.size)
        assertFalse(ManualCover.followUpPendingForTest())
    }

    /** The settle is kept: a follow-up that comes before the 20 s places nothing (the next pass covers it). */
    @Test fun aFollowUpBeforeTheSettlePlacesNothing() {
        ManualCover.followUpsForTest(0, gated = true)
        look()
        later(5)                                                      // only 5 s on: under the 20 s settle
        ManualCover.releaseFollowUpForTest()
        com.optionslab.app.testing.Background.await("the follow-up done") { !ManualCover.followUpPendingForTest() }
        assertTrue("never on a single sighting or under 20 s", writes().isEmpty())
    }

    /** A failed read (the price) is tried again once, soon - never in a loop. */
    @Test fun aFailedReadIsTriedAgainOnceSoon() {
        look(); later(25)
        ManualCover.followUpsForTest(0, gated = true)
        kite.down += "/quote"
        val quotes = { kite.requests.count { it.path.startsWith("/quote") } }
        look()
        assertTrue(writes().isEmpty())
        assertTrue("a retry is waiting", ManualCover.followUpPendingForTest())
        val before = quotes()                                         // read while the retry is held: nothing of it counted yet
        ManualCover.releaseFollowUpForTest()
        com.optionslab.app.testing.Background.await("the retry done") { !ManualCover.followUpPendingForTest() }
        assertTrue("tried again once", quotes() > before)
        val after = quotes()
        Thread.sleep(500)
        assertFalse("only once: no further follow-up", ManualCover.followUpPendingForTest())
        assertEquals("only once: no loop", after, quotes())
        assertTrue(writes().isEmpty())
        // The read works again: the retry covers it.
        kite.down -= "/quote"
        later(65)
        look()
        assertEquals(listOf("SL"), kite.placed.map { it.form["order_type"] })
    }

    @Test fun aRetryCoversItOnceTheReadWorksAgain() {
        look(); later(25)
        ManualCover.followUpsForTest(0, gated = true)
        kite.down += "/quote"
        look()
        kite.down -= "/quote"
        ManualCover.releaseFollowUpForTest()
        com.optionslab.app.testing.Background.await("covered by the retry") { kite.placed.size == 1 }   // (2 Dec 2026: the stop)
    }

    /**
     * A stop the exchange rejected is no choice of Boss's: the position is covered again (stop and target afresh). 2 Dec 2026: its target
     * is the app's own, so there is no target order to take out; only the stop rests again.
     */
    @Test fun aStopTheExchangeRejectedIsCoveredAgain() {
        val p = autoProtected()
        assertEquals(null, p.targetOrderId)
        kite.reject(p.stopOrderId!!)
        later(65)
        runBlocking { Protections.tick() }
        assertTrue(runBlocking { Protections.active() }.isEmpty())
        assertTrue(Alerts.posted.any { it.text.contains("was rejected") && it.text.contains("places its stop and target again") })
        later(65); look(); later(25); look()
        assertEquals(listOf("SL", "SL"), kite.placed.map { it.form["order_type"] })
        assertTrue("its target the app's again", runBlocking { Protections.active() }.single().appTarget)
        assertEquals(1, runBlocking { Protections.active() }.size)
    }

    /** A stop Boss cancelled himself in Kite (no reason given) is respected: never put back, and said loudly that it has no stop. */
    @Test fun aStopBossCancelledInKiteIsRespectedAndSaidLoudly() {
        val p = autoProtected()
        runBlocking { Broker.cancel(p.stopOrderId!!) }
        later(65)
        runBlocking { Protections.tick() }
        assertTrue(Alerts.posted.any { it.kind == Alerts.Kind.ERROR && it.text.contains("It was cancelled by you") })
        val n = kite.placed.size
        later(65); look(); later(25); look(); later(65); look()
        assertEquals("respected: nothing placed again", n, kite.placed.size)
    }

    /** The Zerodha sync says "stop and target pending" for a manual position seen and not yet covered. */
    @Test fun aSeenPositionIsPendingUntilItIsCovered() {
        look()
        assertEquals(setOf(sym), ManualCover.pendingSymbols())
        later(25); look()
        assertEquals(1, kite.placed.size)                                // (2 Dec 2026: the stop; the target is the app's)
        later(25); look()
        assertTrue("covered: no longer pending", ManualCover.pendingSymbols().isEmpty())
        ManualCover.resetForTest(on = false)
        assertTrue(ManualCover.pendingSymbols().isEmpty())
    }

    /** L6: never stale - not after two minutes since it was seen, not outside the hours, not once left alone today. */
    @Test fun pendingIsNeverStale() {
        look()
        assertEquals(setOf(sym), ManualCover.pendingSymbols())
        later(125)
        assertTrue("two minutes after it was seen: no longer said pending", ManualCover.pendingSymbols().isEmpty())
        ManualCover.resetForTest(on = true)
        at(15, 23); look()
        assertEquals(setOf(sym), ManualCover.pendingSymbols())
        at(15, 26)
        assertTrue("outside its hours", ManualCover.pendingSymbols().isEmpty())
    }

    /** L6: a sighting the last check before placing left alone (Boss's GTT found in the turn) is no longer said pending. */
    @Test fun aPositionLeftAloneTodayIsNotPending() {
        look(); later(25)
        assertEquals(setOf(sym), ManualCover.pendingSymbols())
        kite.afterNext("/quote") {
            kite.gtts[5_102L] = org.json.JSONObject().put("id", 5_102L).put("type", "single").put("status", "active")
                .put("created_at", "2026-11-07 10:00:00")
                .put("condition", org.json.JSONObject().put("exchange", "NFO").put("tradingsymbol", sym)
                    .put("trigger_values", org.json.JSONArray().put(110.0)).put("last_price", 126.0))
                .put("orders", org.json.JSONArray())
        }
        look()
        assertTrue(writes().isEmpty())
        assertTrue("left alone today: not pending", ManualCover.pendingSymbols().isEmpty())
    }

    @Test fun nothingIsPendingWhileSwitchedOffOrTooLow() {
        kite.quote("NFO:$sym", 95.0, 94.95, 95.05)
        twoLooks()
        assertTrue("too low: Boss is told to set one; not pending", ManualCover.pendingSymbols().isEmpty())
    }

    /**
     * B6 review, eighth round (missing test): Boss's own exit on the position whose reply was lost may be selling it - no cover placed beside
     * it (a hands-off look, not an attempt) until it is known; given up on after a good read 2 minutes on, covered.
     */
    @Test fun noCoverIsPlacedWhileBossesLostExitMayBeSellingIt() {
        Broker.lostSearchInlineForTest = true; Broker.lostLookGapMsForTest = 0L
        val key = SquareOffExit.bossLostKey("NFO", sym, "NRML")
        Broker.noteLost(key, com.optionslab.engine.Kite.Order(sym, com.optionslab.engine.Kite.Side.SELL, 130, 65, "NRML", "MARKET", null), emptyList(), "Your exit")
        twoLooks()
        later(25); look()
        assertTrue("nothing placed beside his exit", kite.placed.isEmpty())
        Broker.ageLostForTest(key, Broker.LOST_SEARCH_MS + 1_000)
        later(25); look(); later(25); look()
        assertEquals("covered once it is known not to have gone", listOf("SL"), kite.placed.map { it.form["order_type"] })
    }

    // ---- 24 Nov 2026 (B6-I round 6, final integration review: a stop placed on a position Boss had just sold) --------------------------

    /** Runs [f] just before the last check's own orders read, inside the protections' lock: the look's check outside it has read the books. */
    private fun beforeTheLastCheck(f: () -> Unit) { kite.afterNext("/quote") { kite.afterNext("/orders") { kite.beforeNext("/orders") { f() } } } }

    /** Runs [f] once the look's check outside the protections' lock has read Zerodha's orders - before the lock and its last check. */
    private fun afterTheCheckOutside(f: () -> Unit) { kite.afterNext("/quote") { kite.afterNext("/orders") { f() } } }

    /**
     * MAJOR: Boss sells all of it in Kite between the look outside the lock and the placing, and it fills at once - the last check reads what
     * is held from its own orders read: nothing is placed on the flat row, and nothing later.
     */
    @Test fun bossesKiteSaleFilledBetweenTheCheckAndThePlacingLeavesNoStop() {
        look(); later(25)
        beforeTheLastCheck { kite.soldInKite(sym, 130, 126.0, product = "NRML") }
        look()
        assertTrue("nothing placed on a flat row: ${kite.placed.map { it.form }}", kite.placed.isEmpty())
        assertTrue(runBlocking { Protections.active() }.isEmpty())
        assertTrue(Diag.lines().joinToString("\n"), Diag.lines().any { it.contains("checked again before placing: a sale on it filled a moment ago") })
        assertEquals("never left holding the row", null, SquareOffExit.exitClaimedBy("NFO", sym, "NRML"))
        later(25); look(); later(25); look()
        assertTrue(kite.placed.isEmpty())
    }

    /** MAJOR: his sale of part of it fills there - nothing is placed for what is no longer held; the next looks cover what is left. */
    @Test fun bossesPartSaleFilledBetweenTheCheckAndThePlacingIsNeverCoveredAsHeld() {
        look(); later(25)
        beforeTheLastCheck { kite.soldInKite(sym, 65, 126.0, product = "NRML") }
        look()
        assertTrue("nothing placed for 130: ${kite.placed.map { it.form }}", kite.placed.isEmpty())
        // (A minute between attempts; the new size seen twice, 20 s apart.)
        later(25); look(); later(40); look()
        assertEquals("what is left covered (2 Dec 2026: the stop)", listOf("65"), kite.placed.map { it.form["quantity"] })
    }

    /**
     * MAJOR: Boss's exit from the app takes the row (its claim, his hands-off) while the cover is being placed, and sells it - no stop is placed
     * beside it, and none after it filled.
     */
    @Test fun bossesInAppExitDuringTheCoverLeavesNoStop() {
        look(); later(25)
        var his: SquareOffExit.ExitClaim? = null
        afterTheCheckOutside { his = SquareOffExit.claimExit("NFO", sym, "NRML", "${SquareOffExit.BOSS_OWNER}#1"); ArmLive.handsOff("NFO", sym) }
        try {
            look()
            assertTrue("his claim taken", his != null)
            assertTrue("nothing placed beside his exit: ${kite.placed.map { it.form }}", kite.placed.isEmpty())
            assertTrue(Diag.lines().joinToString("\n"), Diag.lines().any { it.contains("checked again before placing: busy (your exit from the app is selling it)") })
            kite.soldInKite(sym, 130, 126.0, product = "NRML", tag = "iraalgo")
        } finally { his?.release() }
        ArmLive.handsBack("NFO", sym)
        later(25); look(); later(25); look()
        assertTrue(kite.placed.isEmpty())
        assertTrue(runBlocking { Protections.active() }.isEmpty())
    }

    /**
     * MAJOR: his hands-off begins while the cover is being placed (no claim yet) - nothing placed beside it; once his exit is over and the
     * position is still held, it is covered.
     */
    @Test fun bossesHandsOffDuringTheCoverHoldsItUntilHisExitIsOver() {
        look(); later(25)
        afterTheCheckOutside { ArmLive.handsOff("NFO", sym) }
        look()
        assertTrue(kite.placed.isEmpty())
        assertTrue(Diag.lines().joinToString("\n"), Diag.lines().any { it.contains("checked again before placing: you are exiting it yourself") })
        ArmLive.handsBack("NFO", sym)
        later(25); look(); later(40); look()
        assertEquals("covered once his exit is over", listOf("SL"), kite.placed.map { it.form["order_type"] })
    }

    /** MAJOR: the row's claim is held while the stop and target go in, and let go after - another seller never sells beside them meanwhile. */
    @Test fun theRowIsClaimedWhileTheCoverGoesIn() {
        look(); later(25)
        val seen = ArrayList<String?>()
        var readsInLock = -1
        var readsAtLast = -1
        beforeTheLastCheck { readsAtLast = kite.positionReads }
        kite.afterNext("/orders/regular") { seen += SquareOffExit.exitClaimedBy("NFO", sym, "NRML"); readsInLock = kite.positionReads - readsAtLast }
        look()
        assertEquals(listOf("SL"), kite.placed.map { it.form["order_type"] })
        assertEquals("held by the protections' stop while it went in", listOf<String?>(Protections.STOP_CLAIM_OWNER), seen)
        assertEquals("let go after", null, SquareOffExit.exitClaimedBy("NFO", sym, "NRML"))
        // (Round 7: what is held is read before the lock - inside it only a fresh order book and the GTTs, so the stops' watch waits less.
        // 2 Dec 2026, Boss's diagnostics: one more, bounded read - the protection's own cover check ([Protections.coverRoom]) reads the
        // positions fresh just before its SELL goes, so it never sells more than is held long: one read, never more.)
        assertEquals("only the cover check's positions read inside the lock", 1, readsInLock)
    }
}
