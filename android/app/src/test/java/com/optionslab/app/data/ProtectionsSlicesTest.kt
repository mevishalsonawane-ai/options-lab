package com.optionslab.app.data

import com.optionslab.app.testing.FakeKite
import com.optionslab.app.testing.FakeKite.Reply
import com.optionslab.app.testing.MarketClockRule
import com.optionslab.app.testing.NetworkGuard
import com.optionslab.app.testing.RobolectricTest
import com.optionslab.app.work.Alerts
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.robolectric.annotation.ConscryptMode

/**
 * 15 Nov (Boss's diagnostics: a large manual position got no stop - its one stop order was above the exchange's freeze quantity,
 * which the exchange refuses): above the freeze quantity (1,800 NIFTY) a protection's stop and target rest in slices, one protection
 * per slice. The slices never cover more than is held together (a part sold shrinks or ends them), one slice's orders never count
 * as "another exit" for the next, a refused slice keeps the slices already resting and says the rest loudly, and a lost reply never
 * adopts an earlier slice's order. At or under the freeze quantity: one order, as before.
 *
 * 2 Dec 2026 (Boss's diagnostics, 1 Dec: protection SELLs refused by Zerodha for margin - a target LIMIT beside a full stop is a second
 * sale of the same lots, a short): whenever a slice's stop rests, its target is the app's ([Protections.Item.appTarget]) on every product,
 * so each slice rests ONE order, and every protection SELL is sized by a fresh read of what is held long less every working sale.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class ProtectionsSlicesTest : RobolectricTest() {
    private lateinit var kite: FakeKite
    private val sym = "NIFTY26OCT24500CE"

    @Before fun up() {
        kite = FakeKite()
        kite.instruments += FakeKite.Ins(12_345_678, sym, "NIFTY", Market.today().plusDays(20), 24_500.0, "CE", 75)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        Alerts.forgetPosted()
        com.optionslab.app.testing.Background.clearAlerts()
        DayOco.resetForTest()
        ProtectionDoor.resetForTest()                                       // (2 Dec 2026: no earlier test's fresh check stands)
    }

    @After fun down() { Market.testClock = null; ProtectionDoor.resetForTest(); kite.close(); assertEquals(emptyList<String>(), NetworkGuard.blocked.toList()) }

    private fun protect(qty: Int, stop: Double? = 90.0, target: Double? = 130.0): String = runBlocking {
        Protections.protectLive(sym, "NFO", "NRML", qty, 100.0, stop, null, target)
    }

    private fun active() = runBlocking { Protections.active() }
    private fun tick() = runBlocking { Protections.tick() }

    /** Past every slice's first minute (the positions read trails a fresh fill then), the same day. */
    private fun minutesLater() { Market.testClock = MarketClockRule.clockAt(12, 5) }

    /** The clock at [h]:[m] IST on the next trading day (still ticking). */
    private fun nextSession(h: Int, m: Int) {
        var d = MarketClockRule.pinnedDay().plusDays(1)
        while (!Market.isTradingDay(d)) d = d.plusDays(1)
        val at = d.atTime(h, m).atZone(com.optionslab.engine.IST).toInstant()
        Market.testClock = java.time.Clock.offset(java.time.Clock.system(com.optionslab.engine.IST), java.time.Duration.between(java.time.Instant.now(), at))
    }

    /** 2 Dec 2026: one stop at Zerodha; the target is the app's (never a second sale beside the stop). */
    @Test fun exactlyAtTheFreezeQuantityItIsOneStopAndTheAppWatchesTheTarget() {
        kite.position(sym, 1800, 100.0)
        kite.login()
        val msg = protect(1800)
        assertTrue(msg, msg.startsWith("Protected $sym at Zerodha: "))
        assertEquals(listOf("SL"), kite.placed.map { it.form["order_type"] })
        assertEquals(listOf("1800"), kite.placed.map { it.form["quantity"] })
        val p = active().single()
        assertEquals(1800, p.qty)
        assertTrue("the app watches the target", p.appTarget); assertNull(p.targetOrderId); assertEquals(130.0, p.target!!, 0.0)
    }

    @Test fun aQuantityAboveTheFreezeRestsInSlicesEachItsOwnProtection() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        val msg = protect(2250)
        assertTrue(msg, msg.startsWith("Protected $sym at Zerodha in 2 slices of at most 1800"))
        // (2 Dec 2026: one stop a slice; each slice's target is the app's - never a second sale of the same lots.)
        assertEquals(listOf("SL", "SL"), kite.placed.map { it.form["order_type"] })
        assertEquals(listOf("1800", "450"), kite.placed.map { it.form["quantity"] })
        assertTrue(kite.placed.all { it.form["transaction_type"] == "SELL" && it.form["tag"] == "iraprotect" })
        val items = active()
        assertEquals(listOf(1800, 450), items.map { it.qty })
        assertEquals("each slice its own id", 2, items.map { it.id }.distinct().size)
        assertEquals("two distinct stops", 2, items.mapNotNull { it.stopOrderId }.distinct().size)
        assertTrue("no target order", items.all { it.targetOrderId == null && it.appTarget })
        assertTrue(items.all { it.stop == 90.0 && it.target == 130.0 })
    }

    @Test fun justOverTheFreezeQuantityTheLastSliceIsOneLot() {
        kite.position(sym, 1875, 100.0)
        kite.login()
        protect(1875, target = null)
        assertEquals(listOf("1800", "75"), kite.placed.map { it.form["quantity"] })
        assertEquals(listOf(1800, 75), active().map { it.qty })
    }

    @Test fun aShortAboveTheFreezeIsCoveredInBuySlices() {
        kite.position(sym, -2250, 100.0)
        kite.login()
        protect(-2250, stop = 110.0, target = 80.0)
        assertTrue(kite.placed.all { it.form["transaction_type"] == "BUY" })
        assertEquals(listOf(-1800, -450), active().map { it.qty })
    }

    /** A refused slice: the slices already resting stay, and the part left with no stop is said loudly. */
    @Test fun aRejectedSliceKeepsTheSlicesAlreadyRestingAndSaysTheRestLoudly() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        kite.nextPlace()                                                     // the first slice's stop (2 Dec 2026: its target the app's)
        kite.nextPlace(reply = Reply.INPUT_EXCEPTION, message = "RMS: blocked")
        val msg = protect(2250)
        assertTrue(msg, msg.startsWith("Partly protected $sym"))
        assertTrue(msg, msg.contains("for 1800 of 2250 only") && msg.contains("the other 450 is NOT protected"))
        val item = active().single()
        assertEquals(1800, item.qty)
        assertEquals("TRIGGER PENDING", kite.order(item.stopOrderId!!).status)
        assertTrue(Alerts.posted.any { it.kind == Alerts.Kind.ERROR && it.text.contains("only 1800 of 2250 is protected") && it.text.contains("NO stop") })
    }

    @Test fun theFirstSliceRefusedIsNotProtectedAtAllAsBefore() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        kite.nextPlace(reply = Reply.INPUT_EXCEPTION, message = "RMS: blocked")
        val msg = protect(2250)
        assertTrue(msg, msg.startsWith("Not protected:") && msg.contains("RMS: blocked"))
        assertTrue(active().isEmpty())
    }

    /**
     * 2 Dec 2026 (was: a target refused on a slice keeps that slice's stop): with the stops resting, no slice sends a target order at all
     * (the app watches every slice's target), so no target can be refused; every slice keeps its stop and its target level.
     */
    @Test fun noSliceSendsATargetBesideItsStop() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        val msg = protect(2250)
        assertTrue(msg, msg.startsWith("Protected") && !msg.contains("The target was not placed"))
        assertTrue("no target LIMIT beside a stop", kite.placed.none { it.form["order_type"] == "LIMIT" })
        val items = active()
        assertEquals(listOf(1800, 450), items.map { it.qty })
        assertTrue(items.all { it.stopOrderId != null && it.targetOrderId == null && it.appTarget && it.target == 130.0 })
    }

    /** Two slices of the same size: a lost reply on the second is found in the book, never taken for the first's order. */
    @Test fun aLostReplyOnALaterSliceNeverAdoptsAnEarlierSlicesOrder() {
        kite.position(sym, 3600, 100.0)
        kite.login()
        kite.nextPlace()                                                     // the first slice's stop (2 Dec 2026: targets the app's)
        kite.nextPlace(reply = Reply.DROP_AFTER_ACCEPT)
        val msg = protect(3600)
        assertTrue(msg, msg.startsWith("Protected"))
        assertEquals("two stops, none twice", 2, kite.orders.size)
        val ids = active().flatMap { listOfNotNull(it.stopOrderId, it.targetOrderId) }
        assertEquals(2, ids.distinct().size)
        assertEquals(kite.orders.keys.toSet(), ids.toSet())
    }

    /**
     * One slice's stop filled: that slice ends, the other slice keeps watching, and no false alarm is raised. (2 Dec 2026: its target was
     * the app's, never resting beside the stop, so nothing is left to cancel and nothing else is sold.)
     */
    @Test fun oneSlicesStopFilledEndsOnlyThatSlice() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        protect(2250)
        val (a, b) = active()
        kite.fill(a.stopOrderId!!, 89.0)
        kite.requests.clear()
        tick()
        assertTrue("nothing else sold", kite.placed.none { it.form["transaction_type"] == "SELL" })
        assertEquals("TRIGGER PENDING", kite.order(b.stopOrderId!!).status)
        assertEquals(listOf(b.id), active().map { it.id })
        assertFalse("the other slice still covers what is left", Alerts.posted.any { it.text.contains("no longer protected") })
    }

    /** Part sold by hand: the slices come down to what is held together (never two stops for the same units). */
    @Test fun aPartSoldByHandShrinksTheSlicesToWhatIsHeld() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        protect(2250)
        val (a, b) = active()
        kite.position(sym, 1050, 100.0)
        minutesLater()
        tick()
        assertEquals(600, kite.order(a.stopOrderId!!).qty)                  // (2 Dec 2026: the targets are the app's: no orders)
        assertEquals(450, kite.order(b.stopOrderId!!).qty)
        assertEquals(listOf(600, 450), active().map { it.qty })
        // Less again: the first slice has nothing left to cover and ends (its orders cancelled); the other covers all that is held.
        kite.position(sym, 300, 100.0)
        tick()
        assertEquals("CANCELLED", kite.order(a.stopOrderId!!).status)
        assertEquals(300, kite.order(b.stopOrderId!!).qty)
        assertEquals(listOf(b.id), active().map { it.id })
        val ended = runBlocking { Protections.endedSince(0L) }.single { it.id == a.id }
        assertEquals(com.optionslab.ira.ManualCoverRule.SLICE_DONE, ended.note)
        // Closed: the last slice ends too, its orders cancelled. (20 Nov 2026: Zerodha lists a contract traded today at 0 once closed - a
        // read with no row is not known - and closed counts on a second agreeing read.)
        kite.position(sym, 0, 0.0)
        tick()
        com.optionslab.app.testing.SecondRead.clockOn(); tick()
        assertTrue(active().isEmpty())
        assertEquals("CANCELLED", kite.order(b.stopOrderId!!).status)
    }

    /** A carried sliced position: placed again at the open in slices; one slice's new orders never count as "another exit". */
    @Test fun aCarriedSlicedPositionIsPlacedAgainInSlicesAtTheOpen() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        protect(2250)
        kite.orders.clear()                                                 // yesterday's DAY orders are gone
        nextSession(9, 20)
        kite.requests.clear()
        tick()
        assertEquals(listOf("SL", "SL"), kite.placed.map { it.form["order_type"] })      // (2 Dec 2026: the targets are the app's)
        assertEquals(listOf("1800", "450"), kite.placed.map { it.form["quantity"] })
        assertEquals(listOf(1800, 450), active().map { it.qty })
        // The next look finds them working: nothing more sent.
        kite.requests.clear()
        tick()
        assertTrue(kite.placed.isEmpty())
    }

    /** Held less overnight: placed again at the open for what is held in total, never more. */
    @Test fun aCarriedSlicedPositionPartSoldIsPlacedAgainForWhatIsHeldOnly() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        protect(2250)
        kite.orders.clear()
        kite.position(sym, 1200, 100.0)
        nextSession(9, 20)
        kite.requests.clear()
        tick()
        assertEquals("never more than is held", 1200, kite.placed.filter { it.form["order_type"] == "SL" }.sumOf { it.form.getValue("quantity").toInt() })
        assertEquals(1200, active().sumOf { it.qty })
    }

    /** A rejected slice's stop at the exchange later: said loudly for that slice's units; the other slice still rests. */
    @Test fun aSlicesStopRejectedAtTheExchangeIsSaidForItsUnits() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        protect(2250)
        val (a, b) = active()
        kite.reject(b.stopOrderId!!)
        minutesLater()
        tick()
        assertTrue(Alerts.posted.any { it.text.contains("450 of the position (one slice of its stops) is not protected by a stop") &&
            it.text.contains("set a stop for these 450 yourself") })
        // 2 Dec 2026: that slice's target was the app's (no order beside its stop), so with its stop gone it ends - said ("not watched any
        // more") - and the other slice's stop still rests. (Before, its target LIMIT kept it.)
        assertTrue(Alerts.posted.any { it.text.contains("which the app watched, is not watched any more") })
        assertEquals(listOf(a.id), active().map { it.id })
        assertEquals("TRIGGER PENDING", kite.order(a.stopOrderId!!).status)
    }

    // ---- 15 Nov, review: a sibling counts only for what it really has resting -----------------------------------------------------

    /** H1: the second slice's stop fills first: the first slice keeps its whole stop, and nothing is said bare. */
    @Test fun aSiblingsStopFilledFirstNeverMakesTheOtherGiveUpItsStop() {
        kite.position(sym, 3600, 100.0)
        kite.login()
        protect(3600)
        val (a, b) = active()
        kite.fill(b.stopOrderId!!, 89.0)                                    // 1,800 held now, covered by A alone
        minutesLater()
        tick()
        assertEquals("TRIGGER PENDING", kite.order(a.stopOrderId!!).status)
        assertEquals(1800, kite.order(a.stopOrderId!!).qty)                 // (2 Dec 2026: the targets are the app's: no orders)
        assertEquals(listOf(a.id), active().map { it.id })
        assertEquals(1800, active().single().qty)
        assertFalse(Alerts.posted.any { it.text.contains("no longer protected") })
        // And it stays so on later looks.
        tick()
        assertEquals("TRIGGER PENDING", kite.order(a.stopOrderId!!).status)
        assertEquals(1800, kite.order(a.stopOrderId!!).qty)
    }

    /** H1, part filled: a sibling's stop half filled counts nothing; the slices come to what is held together, never less. */
    @Test fun aSiblingsStopPartFilledNeverShrinksTheOther() {
        kite.position(sym, 3600, 100.0)
        kite.login()
        protect(3600)
        val (a, b) = active()
        kite.fillPart(b.stopOrderId!!, 900, 89.0)                           // 2,700 held
        minutesLater()
        tick()
        assertEquals(1800, kite.order(a.stopOrderId!!).qty)
        assertEquals("TRIGGER PENDING", kite.order(a.stopOrderId!!).status)
        // (2 Dec 2026: B's target is the app's - no order; what is left of B's stop still covers its 900.)
        assertTrue("B's stop still works for its 900", kite.order(b.stopOrderId!!).working)
        assertEquals("never more resting than is held", 2700,
            kite.orders.values.filter { it.working && it.side == "SELL" }.sumOf { it.qty - it.filled })
        assertEquals(2, active().size)
    }

    /**
     * H1, 2,250: the small slice's exit fills: the big slice keeps all 1,800 (nothing left bare). (2 Dec 2026: was its target LIMIT
     * filling; the targets are the app's now, so the small slice's stop fills instead.)
     */
    @Test fun aSmallSiblingsExitFilledNeverShrinksTheOther() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        protect(2250)
        val (a, b) = active()
        kite.fill(b.stopOrderId!!, 89.0)                                    // 1,800 held
        minutesLater()
        tick()
        assertEquals(1800, kite.order(a.stopOrderId!!).qty)
        assertEquals("TRIGGER PENDING", kite.order(a.stopOrderId!!).status)
        assertEquals(listOf(a.id), active().map { it.id })
        tick()
        assertEquals(1800, kite.order(a.stopOrderId!!).qty)
    }

    /** M2: a sibling left with a target only covers nothing: the slice with the stop keeps it, and the target-only one ends. */
    @Test fun aSiblingWithOnlyATargetNeverTakesTheStopsPlace() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        protect(2250)
        val (a, b) = active()
        kite.reject(b.stopOrderId!!)
        minutesLater()
        tick()                                                               // B: its stop gone, its target kept
        kite.position(sym, 1800, 100.0)
        tick()
        assertEquals("A keeps its whole stop", 1800, kite.order(a.stopOrderId!!).qty)
        kite.position(sym, 450, 100.0)
        tick()
        assertEquals("A comes down to what is held", 450, kite.order(a.stopOrderId!!).qty)
        assertEquals("TRIGGER PENDING", kite.order(a.stopOrderId!!).status)
        assertTrue(a.id in active().map { it.id })
        // B (a target only) has nothing left to cover beside A's stop: taken out, never A.
        tick()
        assertEquals(listOf(a.id), active().map { it.id })
        // (2 Dec 2026: B's target was the app's - no order to cancel; A's stop is the only sale resting.)
        assertEquals(listOf(a.stopOrderId), kite.orders.values.filter { it.working && it.side == "SELL" }.map { it.id })
    }

    /** L3: a reduce Zerodha refuses leaves the protection with the quantity its orders really have; it is tried again. */
    @Test fun aRefusedReduceKeepsTheQuantityTheOrdersHave() {
        kite.position(sym, 150, 100.0)
        kite.login()
        protect(150)
        val p = active().single()
        kite.position(sym, 75, 100.0)
        kite.down += "/orders/regular/${p.stopOrderId}"                    // (2 Dec 2026: its target is the app's: no order)
        minutesLater()
        tick()
        assertEquals(150, active().single().qty)
        assertEquals(150, kite.order(p.stopOrderId!!).qty)
        kite.down.clear()
        tick()
        assertEquals(75, kite.order(p.stopOrderId!!).qty)
        assertEquals(75, active().single().qty)
    }

    /** L4: an automatic protection in slices whose one stop the exchange refused: no promise that the app puts it back. */
    @Test fun anAutomaticSlicesRefusedStopIsSaidForBossToSet() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        runBlocking { Protections.protectLive(sym, "NFO", "NRML", 2250, 100.0, 90.0, null, 130.0, auto = true) }
        val (a, b) = active()
        kite.reject(b.stopOrderId!!)
        minutesLater()
        tick()
        assertFalse(Alerts.posted.any { it.text.contains("places its stop and target again") })
        assertTrue(Alerts.posted.any { it.kind == Alerts.Kind.ERROR && it.text.contains("set a stop for these 450 yourself") })
        // (2 Dec 2026: was "its target kept" - its target LIMIT rested beside the stop. Now its target is the app's, so that slice ends with
        // its stop, said; the other slice keeps its stop.)
        assertTrue(Alerts.posted.any { it.text.contains("which the app watched, is not watched any more") })
        assertEquals(listOf(a.id), active().map { it.id })
        assertTrue(b.id !in active().map { it.id })
    }

    /** Removing the position's protection from Trade (Boss's square-off) removes every slice. */
    @Test fun removingTheSymbolRemovesEverySlice() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        protect(2250)
        runBlocking { Protections.removeSymbol(true, "NFO", sym) }
        assertTrue(active().isEmpty())
        assertTrue(kite.orders.values.none { it.working })
    }

    /** A new protection replaces every slice of the old one (their orders confirmed gone first). */
    @Test fun aNewProtectionReplacesEverySlice() {
        kite.position(sym, 2250, 100.0)
        kite.login()
        protect(2250)
        val old = active()
        protect(2250, stop = 95.0, target = 125.0)
        old.flatMap { listOfNotNull(it.stopOrderId, it.targetOrderId) }.forEach { assertEquals("CANCELLED", kite.order(it).status) }
        assertEquals(listOf(95.0, 95.0), active().map { it.stop })
    }

    /**
     * N3: at the open the first slice rests its stop again, and the order book read for the second does not show it yet: the new
     * stop is counted whole (it was set seconds ago), so the second never covers the same units again.
     */
    @Test fun aSiblingsStopJustPlacedButNotYetInTheBookIsCounted() {
        kite.position(sym, 3600, 100.0)
        kite.login()
        protect(3600, target = null)
        kite.orders.clear()                                                 // yesterday's DAY orders are gone
        kite.position(sym, 1800, 100.0)                                     // half sold overnight
        nextSession(9, 20)
        kite.requests.clear()
        kite.trailReads = 10                                                // the next order placed trails the order book's reads
        tick()
        assertEquals("never more than is held", 1800, kite.placed.filter { it.form["order_type"] == "SL" }.sumOf { it.form.getValue("quantity").toInt() })
        // Later looks, the book catching up: still never more than is held, and the second slice ends as not needed.
        repeat(8) { tick() }
        assertEquals("never more than is held", 1800, kite.placed.filter { it.form["order_type"] == "SL" }.sumOf { it.form.getValue("quantity").toInt() })
        assertEquals(1800, active().sumOf { it.qty })
        assertEquals(1, active().size)
    }

    /**
     * R3: the first slice's new stop is refused within a second, while the order book does not show it yet: the second slice never
     * ends on its account, and covers the position once the book shows the refusal.
     */
    @Test fun aSiblingRefusedBeforeTheBookShowsItNeverEndsTheOther() {
        kite.position(sym, 3600, 100.0)
        kite.login()
        protect(3600, target = null)
        kite.orders.clear()
        kite.position(sym, 1800, 100.0)
        nextSession(9, 20)
        kite.requests.clear()
        kite.trailReads = 4
        tick()
        val first = kite.placed.single()
        assertEquals("1800", first.form["quantity"])
        assertEquals("the second waits a look; never ended", 2, active().size)
        val aStop = kite.orders.keys.last()
        kite.reject(aStop)                                                  // refused at the exchange a moment later
        repeat(8) { tick() }
        val sls = kite.placed.filter { it.form["order_type"] == "SL" }
        assertEquals("the second slice covers it once the refusal shows", 2, sls.size)
        assertEquals("1800", sls.last().form["quantity"])
        assertTrue(kite.orders.values.any { it.working && it.qty == 1800 && it.type == "SL" })
    }

    /**
     * N4: the slice put back after Boss's exit gets what is left to cover, not nothing. (2 Dec 2026: was a sibling's target LIMIT part
     * filled; the targets are the app's now, so 600 is sold by hand instead: B's stop of 1,800 still works, and A comes back for the other
     * 1,200 only, one stop - never more than is held long less every working sale.)
     */
    @Test fun aSlicePutBackCoversWhatIsLeftBesideItsSibling() {
        kite.position(sym, 3600, 100.0)
        kite.login()
        protect(3600)
        val (a, b) = active()
        kite.position(sym, 3000, 100.0)                                     // 600 sold by hand: 3,000 held; B's stop of 1,800 still works
        val ids = listOfNotNull(a.stopOrderId, a.targetOrderId)
        Protections.noteTakenOver(ids)
        runBlocking { ids.forEach { Broker.cancel(it) } }                   // A's taken over for an exit that did not go
        minutesLater()
        kite.requests.clear()
        tick()
        assertEquals("1,800 of B's stop plus 1,200 again: all 3,000 held", listOf("1200"), kite.placed.map { it.form["quantity"] })
        val now = active().first { it.id != b.id }
        assertEquals(1200, now.qty)
        assertEquals("TRIGGER PENDING", kite.order(now.stopOrderId!!).status)
    }

    /** R2: an id from a clock once ahead is neither carried on to new protections nor "its first minute" for ever. */
    @Test fun aFutureIdIsNotCarriedOnAndNeverBlocksTheWatch() {
        kite.position(sym, 75, 100.0)
        kite.login()
        val ahead = MarketClockRule.pinnedDay().plusDays(1).atTime(12, 0).atZone(com.optionslab.engine.IST).toInstant()
        Market.testClock = java.time.Clock.offset(java.time.Clock.system(com.optionslab.engine.IST), java.time.Duration.between(java.time.Instant.now(), ahead))
        protect(75)                                                          // set while the phone's clock was a day ahead
        val future = active().single().id
        Market.testClock = MarketClockRule.clockAt(12, 5)                   // the clock right again; the app restarted
        Protections.forgetMemoryForTest()
        // Its position closed: the watch reads it at once (never "its first minute" for a day) and ends it (20 Nov 2026: Zerodha's row at
        // 0, on a second agreeing read).
        kite.position(sym, 0, 0.0)
        tick()
        com.optionslab.app.testing.SecondRead.clockOn(); tick()
        assertTrue(active().isEmpty())
        // A new protection's id is today's, not a day ahead.
        kite.position(sym, 75, 100.0)
        protect(75)
        val id = active().single().id
        assertTrue("not carried on from the future id", id < future)
        assertTrue(id <= Market.now().toInstant().toEpochMilli() + 5_000)
    }

    /**
     * CI (15 Nov): an id given while the clock was ahead (here: a look on the next day, then the clock back) is never carried on to
     * new protections, so a carried position's stops are placed again at the next open.
     */
    @Test fun aClockMovedBackNeverGivesFutureIdsAndTheOpenStillRestsTheStops() {
        kite.position(sym, 75, 100.0)
        kite.login()
        val ahead = MarketClockRule.pinnedDay().plusDays(3).atTime(12, 0).atZone(com.optionslab.engine.IST).toInstant()
        Market.testClock = java.time.Clock.offset(java.time.Clock.system(com.optionslab.engine.IST), java.time.Duration.between(java.time.Instant.now(), ahead))
        protect(75)                                                          // an id three days ahead (no restart since)
        Market.testClock = null                                              // the clock back: noon on the pinned day
        protect(75)                                                          // replaces it
        val id = active().single().id
        assertTrue("today's id, not one after the future one", id <= Market.now().toInstant().toEpochMilli() + 5_000)
        kite.orders.clear()                                                  // the DAY orders end with the day
        nextSession(9, 20)
        kite.requests.clear()
        tick()
        assertEquals(listOf("SL"), kite.placed.map { it.form["order_type"] })      // (2 Dec 2026: the target is the app's)
    }
}
