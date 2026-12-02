package com.optionslab.app.data

import com.optionslab.app.testing.FakeKite
import com.optionslab.app.testing.FakeKite.Reply
import com.optionslab.app.testing.NetworkGuard
import com.optionslab.app.testing.RobolectricTest
import com.optionslab.engine.Kite
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test
import org.robolectric.annotation.ConscryptMode

/**
 * 2 Dec 2026 (Boss's diagnostics, 1 Dec: "Protection (live)" SELLs of options he did not hold - SELL 650 NIFTY 25900 PE, 65 and 390 of
 * 25950 PE, 520 of 26050 CE - each refused by Zerodha for margin; 85 such refusals in 7 days): no protection ever sells more than is held
 * long and not already covered. Against the fake Kite.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class ProtectionsOversellTest : RobolectricTest() {
    private lateinit var kite: FakeKite
    private val sym = "NIFTY26D0125950PE"
    private val lot = 65

    @Before fun up() {
        kite = FakeKite()
        kite.instruments += FakeKite.Ins(12_345_001, sym, "NIFTY", Market.today().plusDays(20), 25_950.0, "PE", lot)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        kite.login()
        ProtectionDoor.resetForTest()
    }

    @After fun down() { Market.testClock = null; ProtectionDoor.resetForTest(); kite.close(); assertEquals(emptyList<String>(), NetworkGuard.blocked.toList()) }

    private fun protect(qty: Int, stop: Double? = 90.0, target: Double? = null, product: String = "NRML") = runBlocking {
        Protections.protectLive(sym, "NFO", product, qty, 100.0, stop, null, target)
    }

    private fun sells() = kite.placed.filter { it.form["transaction_type"] == "SELL" }

    /** Boss sold it all himself in Kite before the protection: nothing is sold (a sale would be a naked short). */
    @Test fun bossSoldItHimselfNothingIsSold() {
        kite.position(sym, 650, 100.0)
        kite.soldInKite(sym, 650, 101.0, product = "NRML")
        kite.requests.clear()
        val msg = protect(650)
        assertTrue(msg, msg.startsWith("Not protected"))
        assertTrue("no SELL sent", sells().isEmpty())
    }

    /** A position already flat (Zerodha lists it at 0): nothing. */
    @Test fun aFlatPositionGetsNoStop() {
        kite.position(sym, 0, 0.0)
        val msg = protect(650)
        assertTrue(msg, msg.startsWith("Not protected"))
        assertTrue(sells().isEmpty())
    }

    /** No row at all (a refused buy: REJECTED in the book, nothing filled): nothing. */
    @Test fun aRefusedBuyGetsNoStop() {
        kite.rejectedInBook(sym, "BUY", 650, "", Market.now().toLocalDateTime(), product = "NRML", message = "Insufficient funds")
        val msg = protect(650)
        assertTrue(msg, msg.startsWith("Not protected"))
        assertTrue(sells().isEmpty())
    }

    /** The positions cannot be read: never a sale. */
    @Test fun aPositionsReadFailureMeansNoSell() {
        kite.position(sym, 650, 100.0)
        kite.down += "/portfolio/positions"
        val msg = protect(650)
        assertTrue(msg, msg.startsWith("Not protected"))
        assertTrue(sells().isEmpty())
    }

    /** Boss's own SL rests for 455 of the 650: the app's stop covers the other 195 only (whole lots). */
    @Test fun bossesOwnStopIsSubtracted() {
        kite.position(sym, 650, 100.0)
        kite.restsInKite(sym, "SELL", 455, 85.0, type = "SL", product = "NRML")
        val msg = protect(650)
        assertTrue(msg, msg.startsWith("Protected"))
        assertEquals("195", sells().single().form["quantity"])
    }

    /** Boss's own SL covers all of it: nothing placed beside it. */
    @Test fun bossesOwnStopCoveringAllMeansNothing() {
        kite.position(sym, 650, 100.0)
        kite.restsInKite(sym, "SELL", 650, 85.0, type = "SL", product = "NRML")
        val msg = protect(650)
        assertTrue(msg, msg.startsWith("Not protected"))
        assertTrue(sells().isEmpty())
    }

    /** An active GTT of his sells all 650: nothing placed beside it. */
    @Test fun anActiveGttCoveringAllMeansNothing() {
        kite.position(sym, 650, 100.0)
        kite.gtts[99L] = JSONObject().put("id", 99L).put("type", "single").put("status", "active").put("created_at", "2026-12-01 09:15:00")
            .put("condition", JSONObject().put("exchange", "NFO").put("tradingsymbol", sym).put("trigger_values", JSONArray().put(80.0)).put("last_price", 100.0))
            .put("orders", JSONArray().put(JSONObject().put("exchange", "NFO").put("tradingsymbol", sym).put("transaction_type", "SELL")
                .put("quantity", 650).put("order_type", "LIMIT").put("product", "NRML").put("price", 79.0)))
        val msg = protect(650)
        assertTrue(msg, msg.startsWith("Not protected"))
        assertTrue(sells().isEmpty())
    }

    /** Partly filled: asked for 650, 390 held: the stop covers 390. */
    @Test fun aPartFillIsProtectedForWhatIsHeld() {
        kite.position(sym, 390, 100.0)
        val msg = protect(650)
        assertTrue(msg, msg.startsWith("Protected"))
        assertEquals("390", sells().single().form["quantity"])
    }

    /** Two buys, the positions showing only the first yet (the orders show both filled): both covered, never more. */
    @Test fun twoBuysThePositionsTrailingTheSecond() {
        kite.boughtInKite(sym, 65, 100.0, product = "NRML")
        kite.boughtInKite(sym, 65, 100.0, product = "NRML")
        kite.position(sym, 65, 100.0)
        kite.dayBought["NFO:$sym:NRML"] = 65
        val msg = protect(130)
        assertTrue(msg, msg.startsWith("Protected"))
        assertEquals("130", sells().single().form["quantity"])
    }

    /** A stale positions read: Boss's sale shows filled in the orders but the positions still show 650: counted as sold, nothing sent. */
    @Test fun aStalePositionsReadTrailingBossesSale() {
        kite.position(sym, 650, 100.0)
        kite.dayBought["NFO:$sym:NRML"] = 650
        kite.soldInKite(sym, 650, 101.0, product = "NRML")
        kite.position(sym, 650, 100.0)
        kite.daySold.remove("NFO:$sym:NRML")
        val msg = protect(650)
        assertTrue(msg, msg.startsWith("Not protected"))
        assertTrue(sells().isEmpty())
    }

    /** Any product: the stop rests and its target is the app's - never a second full sale beside the stop (Zerodha refuses it for margin). */
    @Test fun aCarriedPositionsTargetIsTheAppsBesideItsStop() {
        kite.position(sym, 650, 100.0)
        val msg = protect(650, stop = 90.0, target = 130.0)
        assertTrue(msg, msg.startsWith("Protected"))
        val s = sells().single()
        assertEquals("SL", s.form["order_type"]); assertEquals("650", s.form["quantity"])
        assertTrue(runBlocking { Protections.active() }.single().appTarget)
    }

    /** Zerodha refuses the stop for margin: said loudly once, and never sent again on the same position (not 85 times). */
    @Test fun aMarginRefusalIsSaidAndNotRetried() {
        kite.position(sym, 650, 100.0)
        kite.nextPlace(Reply.INPUT_EXCEPTION, message = "Insufficient funds. Required margin is 2158000.00 but available margin is 47660.00.")
        val first = protect(650)
        assertTrue(first, first.startsWith("Not protected"))
        assertEquals(1, sells().size)
        assertTrue(com.optionslab.app.work.Alerts.posted.any { "about to open a SHORT" in it.text })
        val again = protect(650)
        assertTrue(again, again.contains("not tried again"))
        assertEquals("never sent a second time", 1, sells().size)
        // Boss bought more: the position changed - a new look.
        kite.position(sym, 715, 100.0)
        assertTrue(protect(715).startsWith("Protected"))
        assertEquals(2, sells().size)
    }

    /** Protected, then Boss sells it all himself: the watch takes the resting stop out (it must never fire on a flat account). */
    @Test fun bossSellsHimselfTheStopIsTakenOut() {
        kite.position(sym, 650, 100.0)
        assertTrue(protect(650).startsWith("Protected"))
        val stopId = runBlocking { Protections.active() }.single().stopOrderId!!
        kite.soldInKite(sym, 650, 101.0, product = "NRML")
        // (Closed counts on a second agreeing read a few seconds on, as for any flat position; a protection's first minute is its own.)
        com.optionslab.app.testing.SecondRead.clockOn(65); runBlocking { Protections.tick() }
        com.optionslab.app.testing.SecondRead.clockOn(); runBlocking { Protections.tick() }
        com.optionslab.app.testing.SecondRead.clockOn(); runBlocking { Protections.tick() }
        assertFalse("the stop is no longer working", kite.order(stopId).status in setOf("OPEN", "TRIGGER PENDING"))
        assertTrue(runBlocking { Protections.active() }.isEmpty())
    }

    /** The order door: a protection's SELL with no fresh check, or more than its room, is refused before Zerodha. */
    @Test fun theOrderDoorRefusesAProtectionSellWithoutRoom() {
        kite.position(sym, 650, 100.0)
        val o = Kite.Order(sym, Kite.Side.SELL, 650, lot, "NRML", "SL", 89.0, 0.05, "NFO", ProtectionDoor.TAG, triggerPrice = 90.0)
        try { runBlocking { Broker.placeOrder(o, exit = true) }; fail("sent with no fresh check") }
        catch (e: Broker.KiteError) { assertEquals(Broker.PROTECTION_COVER, e.type) }
        ProtectionDoor.grant("NFO", sym, "NRML", 390)
        try { runBlocking { Broker.placeOrder(o, exit = true) }; fail("sent beyond its room") }
        catch (e: Broker.KiteError) { assertEquals(Broker.PROTECTION_COVER, e.type) }
        assertTrue("nothing reached Zerodha", kite.placed.isEmpty())
        // Within the room: it goes, and that room is spent.
        runBlocking { Broker.placeOrder(o.copy(quantity = 390), exit = true) }
        assertEquals(1, kite.placed.size)
        try { runBlocking { Broker.placeOrder(o.copy(quantity = 65), exit = true) }; fail("the room was spent") }
        catch (e: Broker.KiteError) { assertEquals(Broker.PROTECTION_COVER, e.type) }
        // Another tag's sale (an arm's exit) is not this door's.
        runBlocking { Broker.placeOrder(o.copy(quantity = 65, tag = "iraorb", orderType = "MARKET", price = null, triggerPrice = null), exit = true) }
        assertEquals(2, kite.placed.size)
    }
}
