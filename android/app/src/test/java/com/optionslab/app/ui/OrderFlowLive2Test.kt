package com.optionslab.app.ui

import android.app.Application
import android.os.Looper
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsNodeInteraction
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextInput
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.optionslab.app.data.Broker
import com.optionslab.app.data.Protections
import com.optionslab.app.security.PinLock
import com.optionslab.app.security.SecurePrefs
import com.optionslab.app.testing.BrokerArea
import com.optionslab.app.testing.FakeKite
import com.optionslab.app.testing.NetworkGuard
import com.optionslab.app.testing.RobolectricTest
import com.optionslab.app.ui.screens.OrderReviewDialog
import com.optionslab.app.ui.theme.IraAlgoTheme
import com.optionslab.engine.Kite
import com.optionslab.engine.Right
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.ConscryptMode

/**
 * The live money path beyond the first send (see [OrderFlowLiveTest]), through the real [AppModel] and
 * [Broker] against the fake Kite: a leg left working (stuck) and what each of the owner's choices sends,
 * the last check before an exit goes (exits already working are subtracted, freeze-size slices summed),
 * square-offs in freeze-size slices, and a closed position taking its protections and GTTs with it.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class OrderFlowLive2Test : RobolectricTest() {
    @get:org.junit.Rule val watchdog = com.optionslab.app.testing.Watchdog()
    private lateinit var kite: FakeKite
    private val store = androidx.lifecycle.ViewModelStore()
    private val expiry = com.optionslab.app.data.Market.today().plusDays(9)
    private val ce = BrokerArea.symbol("NIFTY", expiry, 24_500.0, "CE")
    private val pe = BrokerArea.symbol("NIFTY", expiry, 24_500.0, "PE")
    private val wing = BrokerArea.symbol("NIFTY", expiry, 24_400.0, "PE")

    @Before fun up() {
        kite = FakeKite()
        kite.login()
        BrokerArea.clearAlerts()
        SecurePrefs.put("g.cutoff", -1)
        BrokerArea.listNifty(kite, listOf(expiry))
        for (s in listOf(ce, pe, wing)) kite.quote("NFO:$s", 100.0, 99.95, 100.05)
    }

    @After fun down() {
        store.clear()
        // Account reads already under way when the model is cleared still finish (they swallow the cancellation):
        // let them end against this fake before it closes, so none reaches the real host or the next test's fake.
        BrokerArea.settle(1_500)
        kite.close()
        assertFalse("Kite REST calls must all go to the fake", "api.kite.trade" in NetworkGuard.blocked)
    }

    private fun model(): AppModel {
        val m = BrokerArea.model(context as Application, store)
        m.loadAccount(quiet = true)
        BrokerArea.await("the account") { m.account.value as? Load.Done }
        return m
    }

    private fun leg(sym: String, side: Kite.Side, qty: Int = 75, price: Double = 100.05) =
        Kite.Order(sym, side, qty, 75, "NRML", "LIMIT", price, 0.05, "NFO")

    /** A reviewed plan as the review dialog holds it (the gates are run again at send). */
    private fun review(m: AppModel, title: String, vararg legs: Kite.Order, exit: Boolean = false): OrderPlan {
        val p = OrderPlan(title, null, legs.toList(), legs.associate { "NFO:${it.tradingSymbol}" to Broker.Quote(100.0, 99.95, 100.05, 100.0) },
            legs.map { emptyList<String>() }, false, exit = exit)
        m.plan.value = Load.Done(p)
        return p
    }

    private fun sent(m: AppModel): List<Broker.Fill> = BrokerArea.await("the send", 40_000) {
        (m.sending.value as? Load.Done)?.value ?: (m.sending.value as? Load.Failed)?.let { throw AssertionError(it.why) }
    }

    private fun refused(m: AppModel): String = BrokerArea.await("the refusal", 40_000) {
        (m.sending.value as? Load.Failed)?.why ?: (m.sending.value as? Load.Done)?.let { throw AssertionError("sent: $it") }
    }

    /** An order resting at the fake Kite (placed as an exit so the static-IP check does not apply). */
    private fun resting(o: Kite.Order): String = runBlocking {
        kite.nextPlace(outcome = FakeKite.Outcome.OPEN)
        Broker.placeOrder(o, exit = true)
    }

    private fun position(sym: String) = runBlocking { Broker.positions() }.first { it.symbol == sym }

    // ---- a leg left working ----------------------------------------------------------------

    @Test fun aLegLeftWorkingHoldsTheRestAndClosingTheReviewCancelsIt() {
        val m = model()
        val plan = review(m, "Strangle", leg(ce, Kite.Side.BUY), leg(pe, Kite.Side.BUY))
        kite.nextPlace(outcome = FakeKite.Outcome.OPEN)                   // leg 1 rests at the exchange
        m.sendPlan()
        val why = refused(m)
        assertTrue(why, why.startsWith("Leg 1 open"))
        assertTrue(why, why.endsWith("It is still working at Zerodha; the remaining legs are held until you decide below."))
        assertEquals("leg 2 was held back", 1, kite.placed.size)
        val st = m.stuck.value!!
        assertEquals(0, st.index); assertEquals(plan, st.plan); assertEquals("OPEN", st.status)
        assertEquals(kite.placed.single().form["tradingsymbol"], ce)

        m.dismissPlan()
        assertEquals(Load.Idle, m.plan.value); assertNull(m.stuck.value)
        BrokerArea.await("the cancel") { kite.requests.firstOrNull { it.method == "DELETE" } }
        assertEquals("DELETE /orders/regular/${st.orderId}", kite.writes.last().let { "${it.method} ${it.path}" })
        BrokerArea.await("the message") {
            BrokerArea.alerted("Leg 1 was still working at Zerodha: cancelled. The remaining legs were not sent.").takeIf { it }
        }
        assertEquals("CANCELLED", kite.order(st.orderId).status)
        assertEquals("nothing more was sent", 1, kite.placed.size)
    }

    @Test fun anOpenLegsReasonNamesNoNullStatusMessage() {
        // Kite sends "status_message": null for an order that is simply open; the reason must not print it.
        val m = model()
        review(m, "One leg", leg(ce, Kite.Side.BUY))
        kite.nextPlace(outcome = FakeKite.Outcome.OPEN)
        m.sendPlan()
        val why = refused(m)
        assertEquals("Leg 1 open. It is still working at Zerodha; decide below.", why)
    }

    private fun stuckAt(m: AppModel, plan: OrderPlan, index: Int = 0): AppModel.StuckLeg {
        val id = resting(plan.legs[index])
        val st = AppModel.StuckLeg(plan, index, id, listOf(Broker.Fill(id, "OPEN", 0.0, 0, "")), "OPEN")
        m.stuck.value = st
        m.sending.value = Load.Failed("Leg ${index + 1} open.")
        kite.requests.clear()
        return st
    }

    @Test fun cancelTheStuckLegSendsOnlyItsCancel() {
        val m = model()
        val st = stuckAt(m, review(m, "Strangle", leg(ce, Kite.Side.BUY), leg(pe, Kite.Side.BUY)))
        m.cancelStuck()
        BrokerArea.await("the message") { BrokerArea.alerted("Leg 1 cancelled. The remaining legs were not sent.").takeIf { it } }
        assertEquals(listOf("DELETE /orders/regular/${st.orderId}"), kite.writes.map { "${it.method} ${it.path}" })
        assertNull(m.stuck.value)
        assertEquals("only the stuck leg was ever placed", 1, kite.orders.size)
    }

    @Test fun continueSendsTheRestOnlyOnceTheStuckLegHasFilled() {
        val m = model()
        val st = stuckAt(m, review(m, "Strangle", leg(ce, Kite.Side.BUY), leg(pe, Kite.Side.BUY)))
        m.continueAfterStuck()
        BrokerArea.await("the refusal") {
            BrokerArea.alerted("Leg 1 is open (0 of 75): the rest are sent only after it has completely filled.").takeIf { it }
        }
        assertTrue("nothing sent while leg 1 is open: ${kite.writes}", kite.writes.isEmpty())
        assertTrue(m.stuck.value != null)

        kite.fill(st.orderId, 100.05)
        m.sending.value = Load.Idle                                        // the earlier "Leg 1 open" verdict, cleared to see the new one
        m.continueAfterStuck()
        val fills = BrokerArea.await("the rest sent", 40_000) { (m.sending.value as? Load.Done)?.value }
        assertEquals(listOf(st.orderId, kite.orders.keys.last()), fills.map { it.orderId })
        val second = kite.placed.single()
        assertEquals(pe, second.form["tradingsymbol"]); assertEquals("BUY", second.form["transaction_type"]); assertEquals("75", second.form["quantity"])
        assertNull(m.stuck.value)
    }

    @Test fun moveToTheBestPriceModifiesTheStuckLeg() {
        val m = model()
        kite.quote("NFO:$ce", 101.0, 100.9, 101.2)
        val st = stuckAt(m, review(m, "One leg", leg(ce, Kite.Side.BUY, price = 100.05)))
        kite.order(st.orderId).pollsLeft = 1                              // the new price fills on the next look
        m.repriceStuck()
        BrokerArea.await("the fill") { BrokerArea.alerted("Leg 1 filled at 100.05. Continue to send the rest.").takeIf { it } }
        val put = kite.writes.single()
        assertEquals("PUT /orders/regular/${st.orderId}", "${put.method} ${put.path}")
        assertEquals("a buy moves to the offer", "101.20", put.form["price"])
        assertEquals("75", put.form["quantity"]); assertEquals("LIMIT", put.form["order_type"])
        assertEquals("COMPLETE", m.stuck.value!!.status)
        assertEquals(1, kite.orders.size)
    }

    @Test fun aStuckLegThatFilledMeanwhileIsNotCancelledOnClose() {
        val m = model()
        val st = stuckAt(m, review(m, "One leg", leg(ce, Kite.Side.BUY)))
        kite.fill(st.orderId, 100.05)
        m.dismissPlan()
        BrokerArea.settle(600)
        assertTrue("a filled order is not cancelled: ${kite.writes}", kite.writes.isEmpty())
    }

    // ---- the last check before an exit ----------------------------------------------------

    /**
     * 2 Nov (Boss, live: "if I want to settle the order immediately, it should allow me"): exits resting on the contract that cover
     * the whole square-off (an arm's live stop, a protection's target) are turned into the exit itself: modified into a LIMIT priced
     * 5% through the fresh bid, so it fills now. No second sell goes beside it.
     */
    @Test fun aSquareOffTurnsTheExitsRestingOnTheContractIntoTheExit() {
        kite.position(ce, 75, 90.0)
        val target = resting(leg(ce, Kite.Side.SELL, price = 130.0))     // e.g. a protection's target, resting
        val m = model()
        m.planSquareOff(position(ce))
        val plan = BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        assertTrue(plan.exit)
        assertEquals(listOf(Kite.Side.SELL to 75), plan.legs.map { it.side to it.quantity })
        assertTrue("the review sends nothing", kite.placed.size == 1)
        m.sendPlan()
        val put = BrokerArea.await("the resting exit modified") { kite.writes.firstOrNull { it.method == "PUT" } }
        assertEquals("PUT /orders/regular/$target", "${put.method} ${put.path}")
        assertEquals("LIMIT", put.form["order_type"]); assertEquals("75", put.form["quantity"])
        assertEquals("5% under the fresh bid (99.95), on the tick", "94.95", put.form["price"])
        kite.fill(target, 99.95)                                          // the exchange fills it at the bid
        val f = sent(m).single()
        assertEquals("COMPLETE", f.status); assertEquals(75, f.filled); assertEquals(target, f.orderId)
        assertEquals("only the resting target was ever placed: no second sell", listOf(target), kite.orders.keys.toList())
    }

    /**
     * 15 Nov (Boss's diagnostics, 6 Nov: a stop cancelled for his exit and none at Zerodha for minutes): a protection's stop and
     * target cancelled by the exit takeover, the sale then refused by Zerodha, are placed again once the exit is done - the position
     * is never left with no stop. The arms and protections get the contract back on every path ([AppModel.sendPlan]'s finally).
     */
    @Test fun aProtectionsStopCancelledForAnExitThatWasRefusedIsPlacedAgain() {
        kite.position(ce, 75, 90.0)
        val said = runBlocking { Protections.protectLive(ce, "NFO", "NRML", 75, 100.0, 85.0, null, 130.0) }
        assertTrue(said, said.startsWith("Protected"))
        val p = runBlocking { Protections.active() }.single()
        // (2 Dec 2026, the protections' cover rule: with its stop resting, its target is the app's on NRML too - only the stop rests.)
        assertTrue("only the stop rests: $p", p.targetOrderId == null && p.appTarget)
        val m = model()
        m.planSquareOff(position(ce))
        BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        // (2 Dec 2026: Zerodha refuses to turn that stop into the sale, so the takeover cancels it and places the exit - refused too.)
        kite.modifyRefusals = 1
        kite.nextPlace(outcome = FakeKite.Outcome.REJECT, message = "Price exceeds the circuit limit")
        m.sendPlan()
        refused(m).let { assertTrue(it, it.contains("rejected")) }
        assertEquals("taken over for the exit", "CANCELLED", kite.order(p.stopOrderId!!).status)
        assertEquals("the position is still held", 75, kite.positions.getValue("NFO:$ce:NRML").first)
        BrokerArea.await("the contract handed back") { (!com.optionslab.app.data.ArmLive.handsOffNow("NFO", ce)).takeIf { it } }
        com.optionslab.app.data.Market.testClock = com.optionslab.app.testing.MarketClockRule.clockAt(12, 5)
        runBlocking { Protections.tick() }
        val back = runBlocking { Protections.active() }.single()
        val stop = back.stopOrderId!!
        assertTrue("a new stop", stop != p.stopOrderId)
        assertEquals("TRIGGER PENDING", kite.order(stop).status)
        assertEquals(75, kite.order(stop).qty); assertEquals(85.0, kite.order(stop).trigger, 1e-9)
        // (2 Dec 2026: and its target the app's again - never a second sale of the same 75 beside the stop.)
        assertTrue("the target watched by the app: $back", back.targetOrderId == null && back.appTarget)
        assertEquals("one sale resting on the 75", 1, kite.orders.values.count { it.symbol == ce && it.side == "SELL" && it.working })
    }

    /**
     * 15 Nov, review: the square-off filled in full while Zerodha's positions still trail it: the stop taken over for it is not put
     * back on that stale read (the lag guard counts the fill as sold; a stop on a flat account would be a naked short if it triggered).
     */
    @Test fun aSquareOffThatFilledGetsNoStopOnAStalePositionsRead() {
        kite.position(ce, 75, 90.0)
        runBlocking { Protections.protectLive(ce, "NFO", "NRML", 75, 100.0, 85.0, null, 130.0) }
        val p = runBlocking { Protections.active() }.single()
        val m = model()
        m.planSquareOff(position(ce))
        BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        kite.positionsTrailReads = 100_000                                   // the positions never catch up in this test
        // (2 Dec 2026, the protections' cover rule: only the stop rests (its target is the app's); Zerodha refuses to turn it into the sale
        // here, so the takeover cancels it and the square-off goes as its own order.)
        kite.modifyRefusals = 1
        m.sendPlan()
        assertEquals("COMPLETE", sent(m).single().status)
        assertEquals("sold at Zerodha", 0, kite.positions.getValue("NFO:$ce:NRML").first)
        assertEquals("taken over for the exit", "CANCELLED", kite.order(p.stopOrderId!!).status)
        assertTrue("AppModel said the exit filled in full", Protections.exitDoneForTest(p.stopOrderId!!))
        assertTrue("still marked: put back only if the position is really still held", Protections.takenOverForTest(p.stopOrderId!!))
        BrokerArea.await("the contract handed back") { (!com.optionslab.app.data.ArmLive.handsOffNow("NFO", ce)).takeIf { it } }
        // Past the protection's first minute; the positions still trail the fill.
        val at = com.optionslab.app.testing.MarketClockRule.pinnedDay().atTime(12, 1, 40).atZone(com.optionslab.engine.IST).toInstant()
        com.optionslab.app.data.Market.testClock = java.time.Clock.offset(java.time.Clock.system(com.optionslab.engine.IST),
            java.time.Duration.between(java.time.Instant.now(), at))
        val before = kite.placed.size
        runBlocking { Protections.tick() }
        assertEquals("no stop on the stale read (the order book's fill counted as sold)", before, kite.placed.size)
    }

    /** A protection resting as one GTT is deleted first, then the square-off goes as reviewed. */
    @Test fun aProtectionsDayGttIsDeletedAndTheSquareOffGoes() {
        kite.position(ce, 75, 90.0)
        com.optionslab.app.data.DayOco.resetForTest(on = true)
        try {
            val said = runBlocking { com.optionslab.app.data.Protections.protectLive(ce, "NFO", "NRML", 75, 100.0, 90.0, null, 130.0) }
            assertTrue(said, said.contains("as one GTT"))
            assertTrue("no orders, one GTT", kite.placed.isEmpty() && kite.gtts.size == 1)
            val m = model()
            m.planSquareOff(position(ce))
            BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
            m.sendPlan()
            assertEquals("COMPLETE", sent(m).single().status)
            assertTrue("the GTT is gone, so it can never fire into a short", kite.gtts.isEmpty())
            assertEquals(0, kite.positions.getValue("NFO:$ce:NRML").first)
        } finally { com.optionslab.app.data.DayOco.resetForTest() }
    }

    /** A position closed elsewhere since the review: its resting exit is never turned into a sell (it would open a short). */
    @Test fun aRestingExitIsNeverTakenOverForAPositionAlreadyClosed() {
        kite.position(ce, 75, 90.0)
        val target = resting(leg(ce, Kite.Side.SELL, price = 130.0))
        val m = model()
        m.planSquareOff(position(ce))
        BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        kite.position(ce, 0, 0.0)                                           // closed from Kite meanwhile
        m.sendPlan()
        // (22 Nov 2026, B6 review, third round: sized under the row's claim before anything resting is taken over.)
        assertTrue(refused(m).let { it.startsWith("Not sent: Zerodha shows $ce closed") && it.contains("so nothing of it is left to sell") })
        assertTrue("nothing modified or sent", kite.writes.none { it.method == "PUT" } && kite.placed.size == 1)
        assertEquals("the resting order is left as it was", "LIMIT", kite.order(target).type); assertEquals(130.0, kite.order(target).price, 1e-9)
    }

    @Test fun marketableLimitIsFivePercentThroughOnTheTick() {
        assertEquals(95.0, marketableLimit(Kite.Side.SELL, 100.0, 0.05), 1e-9)
        assertEquals(105.0, marketableLimit(Kite.Side.BUY, 100.0, 0.05), 1e-9)
        assertEquals("a sell rounds down", 274.3, marketableLimit(Kite.Side.SELL, 288.75, 0.05), 1e-9)
        assertEquals("a buy rounds up", 303.2, marketableLimit(Kite.Side.BUY, 288.75, 0.05), 1e-9)
        assertEquals("never under one tick", 0.05, marketableLimit(Kite.Side.SELL, 0.05, 0.05), 1e-9)
        assertEquals("MCX's rupee tick", 174_365.0, marketableLimit(Kite.Side.SELL, 183_543.0, 1.0), 1e-9)
    }

    /** 6 Nov: a manual exit is priced to fill at once; a delivery sale, another order type or no price is left as it was. */
    @Test fun settleNowPricesAnExitFivePercentThroughTheTouch() {
        val sell = Kite.Order(ce, Kite.Side.SELL, 75, 75, "MIS", "LIMIT", 99.95, 0.05, "NFO")
        assertEquals(94.95, settleNow(sell, 99.95, 100.05, 100.0).price!!, 1e-9)
        assertEquals("a buy: over the offer", 105.10, settleNow(sell.copy(side = Kite.Side.BUY), 99.95, 100.05, 100.0).price!!, 1e-9)
        assertEquals("no bid: the last price", 95.0, settleNow(sell, null, null, 100.0).price!!, 1e-9)
        assertEquals("a zero bid: the last price", 95.0, settleNow(sell, 0.0, 100.05, 100.0).price!!, 1e-9)
        assertEquals("no price at all: as it was", sell, settleNow(sell, null, null, null))
        assertEquals("a delivery sale: as it was", sell.copy(product = "CNC"), settleNow(sell.copy(product = "CNC"), 99.95, 100.05, 100.0))
        val market = sell.copy(orderType = "MARKET", price = null)
        assertEquals("not a limit: as it was", market, settleNow(market, 99.95, 100.05, 100.0))
        assertTrue(exitRefusedForMargin("Insufficient funds. Margin required: 57675.75. Margin available: 52312.70."))
        assertTrue(exitRefusedForMargin("RMS:Margin Exceeds, Required:1,20,000.00"))
        assertFalse(exitRefusedForMargin("Price exceeds the circuit limit"))
        assertFalse(exitRefusedForMargin(null))
    }

    /**
     * 6 Nov (Boss's SELLs at 10:08 and 11:55 were REJECTED "Insufficient funds" and went 11 and 8 minutes later): an exit Zerodha
     * refuses for margin goes again once, at once, and the arms keep their hands off the contract until it is done.
     */
    @Test fun anExitRefusedForMarginIsSentAgainOnceAtOnce() {
        kite.position(ce, 75, 90.0)
        val m = model()
        m.planSquareOff(position(ce))
        BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        kite.nextPlace(outcome = FakeKite.Outcome.REJECT, message = "Insufficient funds. Margin required: 57675.75. Margin available: 52312.70.")
        m.sendPlan()
        val f = sent(m).single()
        assertEquals("COMPLETE", f.status); assertEquals(75, f.filled)
        assertEquals("the refused sale and the one that went", 2, kite.placed.count { it.form["transaction_type"] == "SELL" })
        assertEquals("flat", 0, kite.positions.getValue("NFO:$ce:NRML").first)
        // Given back once the exit's last steps are done (just after "filled" is shown).
        BrokerArea.await("the arms may rest stops on it again") { (!com.optionslab.app.data.ArmLive.handsOffNow("NFO", ce)).takeIf { it } }
    }

    @Test fun anExitRefusedForAnotherReasonIsNotSentAgain() {
        kite.position(ce, 75, 90.0)
        val m = model()
        m.planSquareOff(position(ce))
        BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        kite.nextPlace(outcome = FakeKite.Outcome.REJECT, message = "Price exceeds the circuit limit")
        m.sendPlan()
        assertTrue(refused(m), refused(m).contains("rejected"))
        assertEquals("sent once", 1, kite.placed.size)
    }

    /** 6 Nov: from the confirmation until the exit is done, no arm or protection rests a stop on the contract. */
    @Test fun theArmsKeepTheirHandsOffWhileTheExitGoes() {
        kite.position(ce, 75, 90.0)
        val m = model()
        m.planSquareOff(position(ce))
        BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        kite.nextPlace(FakeKite.Scenario(outcome = FakeKite.Outcome.FILL_AFTER_POLLS, polls = 6))
        m.sendPlan()
        BrokerArea.await("the exit at Zerodha") { kite.placed.firstOrNull() }
        assertTrue("hands off while it works", com.optionslab.app.data.ArmLive.handsOffNow("NFO", ce))
        assertEquals("COMPLETE", sent(m).single().status)
        BrokerArea.await("hands back once it filled") { (!com.optionslab.app.data.ArmLive.handsOffNow("NFO", ce)).takeIf { it } }
    }

    /** 6 Nov review: a stuck exit leg keeps only its own contract hands-off; a leg never sent is watched again; Cancel gives it back. */
    @Test fun aStuckExitKeepsOnlyItsOwnContractHandsOffUntilItIsCancelled() {
        kite.position(ce, 75, 90.0); kite.position(pe, 75, 90.0)
        val m = model()
        review(m, "Exit both", leg(ce, Kite.Side.SELL, price = 99.95), leg(pe, Kite.Side.SELL, price = 99.95), exit = true)
        kite.nextPlace(outcome = FakeKite.Outcome.OPEN)                   // leg 1 rests at the exchange
        m.sendPlan()
        assertTrue(refused(m).startsWith("Leg 1 open"))
        BrokerArea.await("the unsent leg's contract given back") { (!com.optionslab.app.data.ArmLive.handsOffNow("NFO", pe)).takeIf { it } }
        assertTrue("the stuck leg's own contract stays hands-off", com.optionslab.app.data.ArmLive.handsOffNow("NFO", ce))
        m.cancelStuck()
        BrokerArea.await("the cancel said") { BrokerArea.alerted("Leg 1 cancelled. The remaining legs were not sent.").takeIf { it } }
        assertFalse("cancelled: given back", com.optionslab.app.data.ArmLive.handsOffNow("NFO", ce))
    }

    /** 6 Nov review: a later freeze slice Zerodha refuses for margin is sent again too (it is taken as the contract's first). */
    @Test fun aLaterSliceRefusedForMarginIsSentAgain() {
        kite.position(pe, -2700, 110.0)
        val m = model()
        m.planSquareOff(position(pe))
        BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        kite.nextPlace()                                                    // slice 1 fills
        kite.nextPlace(outcome = FakeKite.Outcome.REJECT, message = "Insufficient funds. Margin required: 57675.75. Margin available: 52312.70.")
        m.sendPlan()
        assertEquals(listOf("COMPLETE", "COMPLETE"), sent(m).map { it.status })
        assertEquals("slice 1, the refused slice 2 and slice 2 again", listOf("1800", "900", "900"), kite.placed.map { it.form["quantity"] })
        assertEquals("flat, never long", 0, kite.positions.getValue("NFO:$pe:NRML").first)
    }

    @Test fun anOrderOnTheOtherSideDoesNotBlockTheExit() {
        kite.position(ce, 75, 90.0)
        resting(leg(ce, Kite.Side.BUY, price = 50.0))                      // a buy far below: adds, never closes
        val m = model()
        m.planSquareOff(position(ce))
        BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        m.sendPlan()
        assertEquals("COMPLETE", sent(m).single().status)
        assertEquals(0, kite.positions.getValue("NFO:$ce:NRML").first)
    }

    @Test fun aPositionClosedElsewhereSinceTheReviewIsNotSent() {
        kite.position(ce, 75, 90.0)
        val m = model()
        m.planSquareOff(position(ce))
        BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        kite.position(ce, 0, 0.0)                                           // closed from Kite web meanwhile
        m.sendPlan()
        // (23 Nov 2026, B6 review, fifth round, #5: with the Kite advice.)
        assertEquals("Not sent: $ce changed since the review (open now 0); review the exit again. If it must go now, close it in Kite.", refused(m))
        assertTrue("a closed position must not be re-opened the other way", kite.placed.isEmpty())
    }

    /** A resting exit covering only a part of a sliced square-off is cancelled first; the slices then go as reviewed. */
    @Test fun freezeSizeSlicesCancelAPartRestingExitFirst() {
        kite.position(pe, -2700, 110.0)
        val part = resting(leg(pe, Kite.Side.BUY, price = 50.0))          // 75 already on their way out
        val m = model()
        m.planSquareOff(position(pe))
        val plan = BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        assertEquals(listOf(1800, 900), plan.legs.map { it.quantity })
        m.sendPlan()
        assertEquals(listOf("COMPLETE", "COMPLETE"), sent(m).map { it.status })
        assertEquals("CANCELLED", kite.orders.getValue(part).status)
        assertEquals("flat, never long", 0, kite.positions.getValue("NFO:$pe:NRML").first)
    }

    // ---- square-off ------------------------------------------------------------------------------

    @Test fun aSquareOffAboveTheFreezeQuantityGoesInSlices() {
        kite.position(pe, -2700, 110.0)
        val m = model()
        m.planSquareOff(position(pe))
        val plan = BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        assertEquals("Square off $pe", plan.title)
        assertEquals(listOf(Kite.Side.BUY to 1800, Kite.Side.BUY to 900), plan.legs.map { it.side to it.quantity })
        assertTrue(plan.refusals.all { it.isEmpty() })
        assertTrue("the review sends nothing", kite.writes.isEmpty())
        m.sendPlan()
        val fills = sent(m)
        assertEquals(listOf("COMPLETE", "COMPLETE"), fills.map { it.status })
        assertEquals(listOf("1800", "900"), kite.placed.map { it.form["quantity"] })
        // 6 Nov: priced to fill at once, 5% over the offer (100.05), on the tick.
        assertTrue(kite.placed.all { it.form["transaction_type"] == "BUY" && it.form["price"] == "105.10" && it.form["product"] == "NRML" })
        assertEquals("flat", 0, kite.positions.getValue("NFO:$pe:NRML").first)
    }

    @Test fun squareOffAllBuysBackShortsFirst() {
        kite.position(wing, 75, 20.0)
        kite.position(pe, -75, 110.0)
        val m = model()
        m.planSquareOffAll()
        val plan = BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        assertEquals("Square off all (2)", plan.title)
        assertEquals(listOf(pe to Kite.Side.BUY, wing to Kite.Side.SELL), plan.legs.map { it.tradingSymbol to it.side })
        m.sendPlan()
        sent(m)
        assertEquals(listOf(pe, wing), kite.placed.map { it.form["tradingsymbol"] })
    }

    @Test fun squareOffAllWithNothingOpenSaysSo() {
        val m = model()
        m.planSquareOffAll()
        assertTrue(BrokerArea.alerted("No open positions."))
        assertEquals(Load.Idle, m.plan.value)
    }

    @Test fun closingAPositionRemovesItsProtectionsAndDeletesItsGtts() {
        kite.position(ce, 75, 90.0)
        val msg = runBlocking { Protections.protectLive(ce, "NFO", "NRML", 75, 100.0, 90.0, null, 130.0) }
        assertTrue(msg, msg.startsWith("Protected $ce"))
        val item = runBlocking { Protections.active() }.single()
        // Its exits were taken off at Zerodha meanwhile (e.g. from Kite web), so the square-off may go. (2 Dec 2026, the protections' cover
        // rule: only its stop rests there - its target is the app's, never a second sale at Zerodha.)
        assertTrue("only the stop rests: $item", item.targetOrderId == null && item.appTarget)
        kite.order(item.stopOrderId!!).status = "CANCELLED"
        val (own, other) = runBlocking {
            Broker.placeGtt(Kite.Gtt("single", "NFO", ce, 100.0, listOf(80.0), listOf(leg(ce, Kite.Side.SELL, price = 76.0)))) to
                Broker.placeGtt(Kite.Gtt("single", "NFO", pe, 100.0, listOf(80.0), listOf(leg(pe, Kite.Side.SELL, price = 76.0))))
        }
        val m = model()
        m.planSquareOff(position(ce))
        BrokerArea.await("the exit plan") { (m.plan.value as? Load.Done)?.value }
        m.sendPlan()
        sent(m)
        BrokerArea.await("the GTT deleted") { kite.requests.firstOrNull { it.method == "DELETE" && it.path == "/gtt/triggers/$own" } }
        assertEquals("the other symbol's GTT stays", setOf(other), kite.gtts.keys)
        BrokerArea.await("the protection finished") { runBlocking { Protections.active() }.isEmpty().takeIf { it } }
        BrokerArea.await("the message") { BrokerArea.alerted("Closed positions keep no GTT behind them: deleted GTT #$own.").takeIf { it } }
    }

    @Test fun aPartialExitKeepsTheGtt() {
        kite.position(ce, 150, 90.0)
        val own = runBlocking { Broker.placeGtt(Kite.Gtt("single", "NFO", ce, 100.0, listOf(80.0), listOf(leg(ce, Kite.Side.SELL, 150, 76.0)))) }
        val m = model()
        review(m, "Sell half", leg(ce, Kite.Side.SELL, price = 99.95), exit = true)
        m.sendPlan()
        sent(m)
        BrokerArea.settle(600)
        assertEquals(75, kite.positions.getValue("NFO:$ce:NRML").first)
        assertEquals("a position still open keeps its GTT", setOf(own), kite.gtts.keys)
        assertTrue(kite.requests.none { it.path.startsWith("/gtt/triggers/") })
    }

    // ---- 18 Oct (review): the paper-only period and changes to working orders ----------------------------------------------

    private fun paperOnly() {
        val today = com.optionslab.app.data.Market.today()
        com.optionslab.app.data.PaperOnly.resetForTest(com.optionslab.ira.PaperOnlyPeriod.Period(today.plusDays(8), "10 days on paper", today.minusDays(1)))
    }

    @After fun noPeriod() { com.optionslab.app.data.PaperOnly.resetForTest(null) }

    @Test fun inThePaperOnlyPeriodAChangeToAWorkingEntryIsRefusedButAStopsChangeGoes() {
        val m = model()
        val entryId = resting(leg(ce, Kite.Side.BUY, qty = 150, price = 90.0))
        paperOnly()
        kite.requests.clear()
        val row = runBlocking { Broker.orders() }.single { it.id == entryId }
        m.modifyOrder(row, 225, "LIMIT", 101.2, null)                      // a bigger size at a price that fills
        val why = BrokerArea.await("the refusal") { m.message.value?.takeIf { it.startsWith("Not modified:") } }
        assertTrue(why, why.contains("paper-only period") && why.contains("Exits, stops and square-offs still go"))
        assertTrue("nothing changed at Zerodha: ${kite.writes}", kite.writes.none { it.method == "PUT" })
        // The same price only made smaller: it lowers risk, so it goes.
        m.message.value = null
        m.modifyOrder(row, 75, "LIMIT", 90.0, null)
        val smaller = BrokerArea.await("the smaller order") { m.message.value?.takeIf { it.startsWith("Modify sent") || it.startsWith("Not modified") } }
        assertTrue(smaller, smaller.startsWith("Modify sent"))
        assertEquals("75", kite.writes.single { it.method == "PUT" }.form["quantity"])
        kite.requests.clear()
        // A stop resting for a held position: its change still goes.
        kite.position(ce, 75, 100.0)
        val stopId = resting(Kite.Order(ce, Kite.Side.SELL, 75, 75, "NRML", "SL", 80.0, 0.05, "NFO", triggerPrice = 81.0))
        val stop = runBlocking { Broker.orders() }.single { it.id == stopId }
        m.message.value = null
        m.modifyOrder(stop, 75, "SL", 85.0, 86.0)
        val said = BrokerArea.await("the change") { m.message.value?.takeIf { it.startsWith("Modify sent") || it.startsWith("Not modified") } }
        assertTrue(said, said.startsWith("Modify sent"))
        val put = kite.writes.single { it.method == "PUT" }
        assertEquals("PUT /orders/regular/$stopId", "${put.method} ${put.path}")
        assertEquals("86.00", put.form["trigger_price"])
    }

    @Test fun inThePaperOnlyPeriodAStuckEntryIsNotMovedButAStuckExitIs() {
        val m = model()
        kite.quote("NFO:$ce", 101.0, 100.9, 101.2)
        stuckAt(m, review(m, "One leg", leg(ce, Kite.Side.BUY, price = 100.05)))
        paperOnly()
        m.repriceStuck()
        val why = BrokerArea.await("the refusal") { m.message.value?.takeIf { it.startsWith("Not moved:") } }
        assertTrue(why, why.contains("paper-only period"))
        assertTrue("nothing changed at Zerodha: ${kite.writes}", kite.writes.isEmpty())
        // Cancel still works on it.
        m.cancelStuck()
        BrokerArea.await("the cancel") { kite.requests.firstOrNull { it.method == "DELETE" } }
        BrokerArea.await("cancelled") { (m.stuck.value == null).takeIf { it } }
        // A stuck exit (selling what is held) is moved to the bid.
        kite.position(ce, 75, 100.0)
        val ex = stuckAt(m, review(m, "Close", leg(ce, Kite.Side.SELL, price = 101.5), exit = true))
        kite.order(ex.orderId).pollsLeft = 1
        m.message.value = null
        m.repriceStuck()
        val said = BrokerArea.await("the move") { m.message.value?.takeIf { it.startsWith("Leg 1 filled") || it.startsWith("Moved") || it.startsWith("Not moved") } }
        assertTrue(said, !said.startsWith("Not moved"))
        val put = kite.writes.single { it.method == "PUT" }
        assertEquals("PUT /orders/regular/${ex.orderId}", "${put.method} ${put.path}")
        assertEquals("a sell moves to the bid", "100.90", put.form["price"])
    }
}

/**
 * The review dialog as the owner meets it ([OrderReviewDialog] over a real [AppModel] and the fake
 * Kite): nothing goes to Zerodha until the hold AND the PIN; a tap, a wrong PIN, a cancelled PIN or a
 * lockout sends nothing; a double tap sends one order; the stuck-leg card's cancel needs the PIN too.
 */
@RunWith(AndroidJUnit4::class)
@ConscryptMode(ConscryptMode.Mode.OFF)
class OrderReviewLiveGateTest {
    // 21 Oct, enhancement round 4: the market clock at noon IST on a trading day unless the test sets its own.
    @get:org.junit.Rule val marketClock = com.optionslab.app.testing.MarketClockRule()
    @get:Rule val watchdog = com.optionslab.app.testing.Watchdog()
    @get:Rule val compose = createComposeRule()
    private lateinit var kite: FakeKite
    private val store = androidx.lifecycle.ViewModelStore()
    private val expiry = com.optionslab.app.data.Market.today().plusDays(9)
    private val ce = BrokerArea.symbol("NIFTY", expiry, 24_500.0, "CE")
    private val send = "Swipe to send to Zerodha  ›››"

    @Before fun up() {
        kite = FakeKite()
        PinLock.setPin(BrokerArea.PIN.toCharArray())
        kite.login()
        BrokerArea.clearAlerts()
        SecurePrefs.put("g.cutoff", -1)
        BrokerArea.listNifty(kite, listOf(expiry))
        kite.quote("NFO:$ce", 100.0, 99.95, 100.05)
    }

    @After fun down() {
        store.clear()
        // Account reads already under way when the model is cleared still finish (they swallow the cancellation):
        // let them end against this fake before it closes, so none reaches the real host or the next test's fake.
        BrokerArea.settle(1_500)
        kite.close()
        assertFalse("api.kite.trade" in NetworkGuard.blocked)
    }

    private fun until(what: String, timeoutMs: Long = 20_000, cond: () -> Boolean) = try {
        compose.waitUntil(timeoutMs) {
            shadowOf(Looper.getMainLooper()).idle()
            if (!compose.mainClock.autoAdvance) compose.mainClock.advanceTimeByFrame()
            cond()
        }
    } catch (e: Throwable) { throw AssertionError("timed out waiting for $what", e) }

    private fun frames(n: Int = 12) = repeat(n) { compose.mainClock.advanceTimeByFrame() }

    private fun shown(text: String) = compose.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty()

    /** The manual order reviewed and the dialog open on it, as after "Review the order". */
    private fun reviewed(): AppModel {
        val m = BrokerArea.model(ApplicationProviderApp.get(), store)
        m.loadAccount(quiet = true)
        BrokerArea.await("the account") { m.account.value as? Load.Done }
        m.planManual("NIFTY", expiry, 24_500.0, Right.CE, Kite.Side.BUY, 1, "NRML", null)
        BrokerArea.await("the plan") { (m.plan.value as? Load.Done)?.value ?: (m.plan.value as? Load.Failed)?.let { throw AssertionError(it.why) } }
        compose.setContent { IraAlgoTheme("light") { OrderReviewDialog(m) } }
        until("the review") { shown(send) }
        assertTrue("the review sends nothing: ${kite.writes}", kite.writes.isEmpty())
        return m
    }

    private fun hold(): SemanticsNodeInteraction =
        compose.onNodeWithText(send).performScrollTo().assertIsEnabled().performSemanticsAction(SemanticsActions.OnClick).also { frames() }

    private fun pin(): SemanticsNodeInteraction = compose.onNode(hasSetTextAction() and hasText("PIN"))

    private fun enterPin(p: String) {
        pin().performTextInput(p)
        compose.onNodeWithText("Confirm").performClick()
    }

    @Test fun aTapIsNotAHoldAndSendsNothing() {
        reviewed()
        compose.onNodeWithText(send).performScrollTo().performClick()
        frames(120)
        assertFalse("a tap must not open the PIN", shown("Confirm it is you"))
        assertTrue(kite.writes.isEmpty())
    }

    @Test fun holdThenTheRightPinSendsExactlyTheReviewedOrder() {
        val m = reviewed()
        hold()
        until("the PIN prompt") { shown("Confirm it is you") }
        assertTrue("the hold alone sends nothing", kite.writes.isEmpty())
        enterPin(BrokerArea.PIN)
        until("the order") { kite.placed.isNotEmpty() && m.sending.value is Load.Done }
        val sent = kite.placed.single()
        assertEquals(mapOf("tradingsymbol" to ce, "exchange" to "NFO", "transaction_type" to "BUY", "order_type" to "LIMIT",
            "quantity" to "75", "product" to "NRML", "price" to "100.05", "validity" to "DAY", "tag" to "iraalgo"), sent.form)
        // (19 Nov 2026: the test broker fills a BUY LIMIT at or above the last price at the last price, as its MARKET buy - 100.00.)
        until("the fill shown") { shown("COMPLETE 75 @ 100.00") }
        assertFalse("the send control is gone once sent", shown(send))
        assertEquals(1, kite.placed.size)
    }

    @Test fun aWrongPinSendsNothingAndCancellingClosesThePrompt() {
        reviewed()
        hold()
        until("the PIN prompt") { shown("Confirm it is you") }
        enterPin(BrokerArea.WRONG_PIN)
        until("the refusal") { shown("Not the right PIN.") }
        assertTrue(kite.writes.isEmpty())
        assertEquals("the box is emptied", 0, pinLength())
        compose.onNodeWithText("Cancel").performClick()
        until("the prompt closed") { !shown("Confirm it is you") }
        assertTrue(kite.writes.isEmpty())
        assertTrue("the review stays open to try again", shown(send))
    }

    /** The box is a password field: its semantics carry the masked text, so only its length is read. */
    private fun pinLength() = pin().fetchSemanticsNode().config[SemanticsProperties.EditableText].text.length

    @Test fun thePinBoxTakesAtMostTwelveDigits() {
        reviewed()
        hold()
        until("the PIN prompt") { shown("Confirm it is you") }
        pin().performTextInput("12ab34-5678901234")
        frames()
        assertEquals(12, pinLength())
        assertTrue(kite.writes.isEmpty())
    }

    @Test fun lettersTypedIntoThePinBoxAreDropped() {
        val m = reviewed()
        hold()
        until("the PIN prompt") { shown("Confirm it is you") }
        enterPin("24ab68-13")                                              // the digits alone are the right PIN
        until("the order") { m.sending.value is Load.Done }
        assertEquals(1, kite.placed.size)
    }

    @Test fun aLockedOutPinSendsNothingEvenWhenRightAfterwards() {
        reviewed()
        repeat(4) { PinLock.verify(BrokerArea.WRONG_PIN.toCharArray(), false) }
        hold()
        until("the PIN prompt") { shown("Confirm it is you") }
        enterPin(BrokerArea.WRONG_PIN)
        until("the lockout") { shown("Locked for 30 s.") }
        enterPin(BrokerArea.PIN)
        until("the check done") { shown("Confirm") }
        BrokerArea.settle(500)
        assertTrue("still locked", PinLock.lockoutSecondsLeft() > 0)
        assertTrue(shown("Confirm it is you"))
        assertTrue("nothing is sent while locked out: ${kite.writes}", kite.writes.isEmpty())
    }

    @Test fun aDoubleTapOnHoldAndConfirmSendsOneOrder() {
        val m = reviewed()
        hold()
        compose.onNodeWithText(send).performSemanticsAction(SemanticsActions.OnClick)
        frames()
        until("the PIN prompt") { shown("Confirm it is you") }
        assertEquals("one prompt", 1, compose.onAllNodesWithText("Confirm it is you").fetchSemanticsNodes().size)
        pin().performTextInput(BrokerArea.PIN)
        compose.onNodeWithText("Confirm").performClick()
        // A second tap while the PIN is being checked (or once it has been) must not send again.
        compose.onAllNodes(hasText("Confirm") or hasText("Checking…")).fetchSemanticsNodes().forEach { n ->
            n.config.getOrNull(SemanticsActions.OnClick)?.action?.let { a -> if (n.config.getOrNull(SemanticsProperties.Disabled) == null) compose.runOnUiThread { a() } }
        }
        until("the order") { m.sending.value is Load.Done }
        BrokerArea.settle(1_000)
        assertEquals(1, kite.placed.size)
    }

    @Test fun theStuckLegsCancelNeedsThePinToo() {
        val m = reviewed()
        val plan = (m.plan.value as Load.Done).value
        val id = runBlocking { kite.nextPlace(outcome = FakeKite.Outcome.OPEN); Broker.placeOrder(plan.legs.single(), exit = true) }
        m.stuck.value = AppModel.StuckLeg(plan, 0, id, listOf(Broker.Fill(id, "OPEN", 0.0, 0, "")), "OPEN")
        kite.requests.clear()
        until("the stuck card") { shown("Leg 1 is still working") }
        assertTrue(shown("This was the last leg."))
        assertFalse("no legs to continue with", shown("It filled: send the remaining legs"))
        compose.onNodeWithText("Cancel this leg (send nothing more)").performScrollTo().performClick()
        until("the PIN prompt") { shown("Confirm it is you") }
        compose.onNodeWithText("Cancel").performClick()
        until("the prompt closed") { !shown("Confirm it is you") }
        assertTrue(kite.writes.isEmpty())
        compose.onNodeWithText("Cancel this leg (send nothing more)").performScrollTo().performClick()
        until("the PIN prompt") { shown("Confirm it is you") }
        enterPin(BrokerArea.PIN)
        until("the cancel") { kite.writes.isNotEmpty() }
        assertEquals(listOf("DELETE /orders/regular/$id"), kite.writes.map { "${it.method} ${it.path}" })
        until("the stuck card gone") { m.stuck.value == null }
    }

    @Test fun closingTheReviewWithALegStillWorkingCancelsIt() {
        val m = reviewed()
        val plan = (m.plan.value as Load.Done).value
        val id = runBlocking { kite.nextPlace(outcome = FakeKite.Outcome.OPEN); Broker.placeOrder(plan.legs.single(), exit = true) }
        m.stuck.value = AppModel.StuckLeg(plan, 0, id, listOf(Broker.Fill(id, "OPEN", 0.0, 0, "")), "OPEN")
        kite.requests.clear()
        until("the stuck card") { shown("Leg 1 is still working") }
        compose.onNodeWithText("Close").performScrollTo().performClick()
        until("the cancel") { kite.writes.isNotEmpty() }
        assertEquals(listOf("DELETE /orders/regular/$id"), kite.writes.map { "${it.method} ${it.path}" })
        assertEquals(Load.Idle, m.plan.value)
    }
}

/** The Robolectric application, for classes that do not extend [RobolectricTest]. */
private object ApplicationProviderApp {
    fun get(): Application = androidx.test.core.app.ApplicationProvider.getApplicationContext()
}
