package com.optionslab.app.data

import com.optionslab.app.ira.Autopilot
import com.optionslab.app.security.SecurePrefs
import com.optionslab.app.testing.AutomationSupport
import com.optionslab.app.testing.FakeKite
import com.optionslab.app.testing.FakeUpstox
import com.optionslab.app.testing.NetworkGuard
import com.optionslab.app.testing.RobolectricTest
import com.optionslab.engine.IST
import com.optionslab.engine.Right
import com.optionslab.engine.Upstox
import com.optionslab.engine.orb.AiSelArm
import com.optionslab.engine.orb.AiSelInputs
import com.optionslab.engine.orb.AiSelModel
import com.optionslab.engine.orb.Bar
import com.optionslab.engine.orb.DonchianArm
import com.optionslab.engine.orb.LiveMirror
import com.optionslab.engine.orb.PassedArms
import com.optionslab.ira.AutoChange
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.robolectric.annotation.ConscryptMode
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.time.Clock
import java.time.LocalDate
import java.time.LocalTime

/**
 * 11 Dec 2026 (Boss: "Add it to paper, and whenever i click live, it should go live"): "AI picks, small target (R250)" in the app - the
 * fifth arm of the passed arms' book ([PassedArmsHost], [AiSelArm]):
 *  - switched ON once by the update, on paper, logged in the change timeline as Boss's choice; its Undo switches it off; never again;
 *  - a pick the model takes is entered in the arm's OWN paper book (11 Dec 2026, the safety review: never on the shared paper account):
 *    the 1-ITM option, 1 lot, its own exits (-15%, +10%, 30 minutes) and none of R51's extras; at most 3 a day; one open trade per
 *    index; a Donchian proposal is never bought; a late pick is not taken; no entry on its index's own expiry day;
 *  - THE INVARIANT: with it on, another arm's paper and live entries and exits are exactly what they are with it off - an option it
 *    holds never blocks R51, its trades take no place under the same-direction cap, a losing day of its own never trips the paper
 *    daily loss limit; and it yields the other way (an option another arm holds, a full cap, a stopped day);
 *  - short or stale history, a missing bar, India VIX not in, an unreadable model: no entry and a clear status; the participant file
 *    missing: it still trades, and says so;
 *  - a restart in the middle of an entry never buys the pick twice; switched off it runs in shadow (would-be trades);
 *  - its Trade live starts OFF, is never switched on without the PIN nor by a backup, and with it off no live order is asked; with it
 *    on its copy goes through ArmLive like R51's: one lot whatever the lots setting, its -15% stop resting at Zerodha; never sent
 *    past its 60 seconds, at the entry door either; an open own-book trade is watched first after a restart, with or without a copy.
 *
 * The market here: the five indices flat at their bases for the 20 sessions before today and today until 09:18; NIFTY at 25,100 from
 * 09:19, so at the 09:20 bar close seven proposers propose a NIFTY call (BB, BIGBAR, DON20, EMA, PDHL, PIVOT, RSI). The small models
 * below take a proposal by its index, side or proposer, so each test knows what is picked. NIFTY's lot is 65.
 */
@ConscryptMode(ConscryptMode.Mode.OFF)
class AiSelArmAppTest : RobolectricTest() {
    @get:org.junit.Rule val watchdog = com.optionslab.app.testing.AutomationWatchdog()
    private lateinit var upstox: FakeUpstox
    private lateinit var kite: FakeKite
    private lateinit var day: LocalDate
    private val src = AiSelArm.SOURCE
    private val ce = "NSE_FO|AI25050CE"
    private val pe = "NSE_FO|AI25150PE"
    private val ce2 = "NSE_FO|AI25150CE"
    private val sym = "NIFTY26OCT25050CE"
    private val vixKey = Upstox.INDEX_KEYS.getValue("INDIAVIX")
    private val bookFile get() = File(context.filesDir, "passed_arms.vault")
    private val bfoFile get() = File(context.filesDir, "contracts_bfo.json")

    private val indexKeys = mapOf("NIFTY" to Upstox.INDEX_KEYS.getValue("NIFTY"), "BANKNIFTY" to "NSE_INDEX|Nifty Bank", "FINNIFTY" to "NSE_INDEX|Nifty Fin Service",
        "MIDCPNIFTY" to "NSE_INDEX|NIFTY MID SELECT", "SENSEX" to "BSE_INDEX|SENSEX")
    private val bases = mapOf("NIFTY" to 25_000.0, "BANKNIFTY" to 56_000.0, "FINNIFTY" to 26_500.0, "MIDCPNIFTY" to 13_000.0, "SENSEX" to 82_000.0)

    private fun at(t: LocalTime, seconds: Long = 20) {
        Market.testClock = Clock.fixed(day.atTime(t).plusSeconds(seconds).atZone(IST).toInstant(), IST)
    }

    private fun tick(t: LocalTime, seconds: Long = 20) { at(t, seconds); runBlocking { PassedArmsHost.tick() } }
    private fun manage(t: LocalTime) { at(t); runBlocking { PassedArmsHost.manageOnly() } }
    private fun view() = runBlocking { PassedArmsHost.refresh() }

    private fun minutes(key: String, until: LocalTime, px: (LocalTime) -> Double) {
        val out = ArrayList<FakeUpstox.Candle>()
        var t = LocalTime.of(9, 15)
        while (t.isBefore(until)) { val c = px(t); out += FakeUpstox.Candle(t, c, c + 1, c - 1, c); t = t.plusMinutes(1) }
        upstox.minutes[key] = out
    }

    /**
     * Today until [until]: the five indices at their bases, NIFTY at 25,100 from 09:19 and 25,200 from 09:24 (a second big bar at the
     * 09:25 close); India VIX at 14; the 25,050 CE at [call] by minute. [off]: indices with no bar today (their feed down); [noVix]:
     * India VIX has no minute today.
     */
    private fun market(until: LocalTime, call: ((LocalTime) -> Double)? = { 100.0 }, off: Set<String> = emptySet(), noVix: Boolean = false) {
        for ((u, key) in indexKeys) {
            if (u in off) { upstox.minutes.remove(key); continue }
            val b = bases.getValue(u)
            minutes(key, until) { t -> if (u != "NIFTY" || t.isBefore(LocalTime.of(9, 19))) b else if (t.isBefore(LocalTime.of(9, 24))) 25_100.0 else 25_200.0 }
        }
        if (noVix) upstox.minutes.remove(vixKey) else minutes(vixKey, until) { 14.0 }
        if (call != null) minutes(ce, until, call) else upstox.minutes.remove(ce)
        minutes(pe, until) { 90.0 }
        minutes(ce2, until) { 60.0 }
    }

    /** The [n] trading sessions before today by the market calendar, oldest first. */
    private fun sessionsBefore(n: Int): List<LocalDate> {
        val out = ArrayList<LocalDate>()
        var d = day.minusDays(1)
        while (out.size < n) { if (Market.isTradingDay(d)) out += d; d = d.minusDays(1) }
        return out.reversed()
    }

    /** Each index (and India VIX, at 14) flat at its base on each of [days], every minute of the session unless [minutes] leaves it out. */
    private fun history(days: List<LocalDate>, minutes: (LocalDate, Int) -> Boolean = { _, _ -> true }): (String) -> List<Bar> = { u ->
        val b = bases[u] ?: 14.0
        days.flatMap { d -> (0 until 375).filter { minutes(d, it) }.map { Bar(d.atTime(9, 15).plusMinutes(it.toLong()), b, b + 1, b - 1, b) } }
    }

    /** The histories read afresh from [feed]: the host's own (India VIX's last session) and the AI arm's 20 sessions. */
    private fun read(feed: (String) -> List<Bar>) {
        assertTrue(PassedArmsHost.awaitWrites(20_000L))
        PassedArmsHost.wipe()
        PassedArmsHost.testHistory = feed
        runBlocking { PassedArmsHost.prefetchNow(day); PassedArmsHost.prefetchAiNow(day) }
    }

    /**
     * A blend of one classifier and one regressor, each one tree with one split (no sigmoid: p is the leaf itself): p = [pLeft] when
     * input [pOn] <= [pSplit], else [pRight]; ev = 1 for a put (side_f <= 0), 3 for a call. Both score tables are 0, 1, 2, 3: a leaf of
     * 3 scores 1.0, 1 scores 0.5, -1 scores 0. The layout is [AiSelModel.parseModel]'s (as android/tools/ai_sel_model_fixture.py packs it).
     */
    private fun model(pOn: String, pSplit: Double, pLeft: Double, pRight: Double, threshold: Double = 1.0,
                      features: List<String> = listOf("und_id", "side_f", "strat_id")): AiSelModel.Model {
        val table = doubleArrayOf(0.0, 1.0, 2.0, 3.0)
        val bytes = ByteBuffer.allocate(152).order(ByteOrder.LITTLE_ENDIAN)
        for (v in intArrayOf(0, 1, features.indexOf(pOn), features.indexOf("side_f"), 0.inv(), 2.inv(), 1.inv(), 3.inv())) bytes.putInt(v)
        bytes.put(0).put(0)
        bytes.position(40)
        for (v in doubleArrayOf(pSplit, 0.0, pLeft, pRight, 1.0, 3.0) + table + table) bytes.putDouble(v)
        val bin = bytes.array()
        val sha = java.security.MessageDigest.getInstance("SHA-256").digest(bin).joinToString("") { "%02x".format(it) }
        fun sec(name: String, type: String, n: Int, offset: Int) = """{"name":"$name","type":"$type","n":$n,"offset":$offset}"""
        val meta = """{"format":"aisel-1","features":[${features.joinToString(",") { "\"$it\"" }}],"threshold":$threshold,"top":0.95,"rows":4,
            "boosters":[{"name":"clf_0","kind":"clf","sigmoid":false,"trees":1},{"name":"reg_0","kind":"reg","sigmoid":false,"trees":1}],
            "trees":2,"nodes":2,"leaves":4,"layout":[${sec("root", "i4", 2, 0)},${sec("feature", "i4", 2, 8)},${sec("left", "i4", 2, 16)},
            ${sec("right", "i4", 2, 24)},${sec("flags", "u1", 2, 32)},${sec("split", "f8", 2, 40)},${sec("leaf", "f8", 4, 56)},
            ${sec("pa", "f8", 4, 88)},${sec("ea", "f8", 4, 120)}],"bytes":${bin.size},"sha256":"$sha"}"""
        return AiSelModel.parseModel(meta, bin)
    }

    /** Takes NIFTY's calls only (und_id 0, a call): score 1.0; everything else at most 0.75. */
    private fun niftyCalls() = model("und_id", 0.5, 3.0, 1.0)
    /** Takes only the Donchian proposals' calls (strat_id 0 and 1): the two the arm never buys. */
    private fun onlyDonchian() = model("strat_id", 1.5, 3.0, -1.0)

    private fun useModel(m: () -> AiSelModel.Model) {
        PassedArmsHost.testAiModel = m
        PassedArmsHost.forgetModel()
        PassedArmsHost.ensureAiModelNow()
    }

    /** NSE's participant file for [d], as NSE writes it. */
    private fun participants(d: LocalDate): String {
        val mon = listOf("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")[d.monthValue - 1]
        return "\"Participant wise Open Interest (no. of contracts) in Equity Derivatives as on $mon %02d, ${d.year}\",,,,,,\n".format(d.dayOfMonth) +
            "Client Type,Future Index Long,Future Index Short,Option Index Call Long,Option Index Put Long,Option Index Call Short,Option Index Put Short\n" +
            "Client,300,100,10,10,30,30\nFII,100,300,30,30,10,10\nTOTAL,400,400,40,40,40,40\n"
    }

    @Before fun up() {
        upstox = FakeUpstox()
        kite = FakeKite()
        kite.login(live = true)
        AutomationSupport.liveSettings()
        AutomationSupport.security(compromised = false)
        SecurePrefs.put("jarvis.trades.paper.v3", false)
        if (Autopilot.enabled()) { Autopilot.resetForTest(); Autopilot.init(context); Autopilot.testLive = false }
        day = AutomationSupport.tradingDayAt(9, 20).toLocalDate()
        at(LocalTime.of(9, 0))
        // Every index's options list is on the phone (the arm reads its days to expiry from them); only NIFTY's two are priced here.
        val exp = day.plusDays(7)
        AutomationSupport.contracts(context, listOf(
            Upstox.Contract("NIFTY", exp, 25_050.0, Right.CE, 65, ce, "NIFTY-AI-25050CE"),
            Upstox.Contract("NIFTY", exp, 25_150.0, Right.PE, 65, pe, "NIFTY-AI-25150PE"),
            Upstox.Contract("NIFTY", exp, 25_150.0, Right.CE, 65, ce2, "NIFTY-AI-25150CE"),
            Upstox.Contract("BANKNIFTY", exp, 55_900.0, Right.CE, 30, "NSE_FO|AIBN", "BANKNIFTY-AI-55900CE"),
            Upstox.Contract("FINNIFTY", exp, 26_450.0, Right.CE, 60, "NSE_FO|AIFN", "FINNIFTY-AI-26450CE"),
            Upstox.Contract("MIDCPNIFTY", exp, 12_975.0, Right.CE, 120, "NSE_FO|AIMC", "MIDCPNIFTY-AI-12975CE")))
        bfoFile.writeText(JSONObject().put("day", Market.today().toString()).put("c", JSONArray().put(JSONArray().put("SENSEX").put(exp.toString())
            .put(81_900.0).put("CE").put(20).put("BSE_FO|AISX").put("SENSEX-AI-81900CE"))).toString())
        PassedArmsHost.testDaily = { emptyList() }
        // The AI arm on in these tests (TestApp keeps it out of every other test's passes); its turn runs inside the pass here (in the
        // app it is a job of its own that the pass never waits for).
        PassedArmsHost.testNoAiSel = false
        PassedArmsHost.testAiInline = true
        PassedArmsHost.testParticipants = { d -> participants(d) }
        read(history(sessionsBefore(20)))
        useModel { niftyCalls() }
        OrphanWatch.wipe()
        kite.requests.clear()
        for (s in PassedArmsHost.SOURCES) runBlocking { PassedArmsHost.setArmed(s, s == src, log = false) }
    }

    @After fun down() {
        com.optionslab.ira.ArmExits.clear()
        Market.testClock = null
        PassedArmsHost.testNoAutoOn = true
        PassedArmsHost.testNoAiSel = true
        PassedArmsHost.testAiInline = false
        PassedArmsHost.testAiScore = null; PassedArmsHost.testAiScoreMs = null; PassedArmsHost.testBeforeAiEntry = null
        PassedArmsHost.testAiModel = null
        PassedArmsHost.testParticipants = null
        PassedArmsHost.forgetModel()
        Broker.testAtDoor = null
        ArmLive.testNow = null; ArmLive.testHeard = null
        LossBreaker.testPaperDay = null
        bfoFile.delete()
        ArmLive.testSync = false
        if (Autopilot.enabled()) Autopilot.resetForTest()
        kite.close(); upstox.close()
        assertEquals("no test may reach the internet", emptyList<String>(), NetworkGuard.blocked.toList())
    }

    private fun mine() = PassedArmsHost.view.value.open.filter { it.arm == src }
    /** Its real trades: in its own paper book ([PassedArmsHost.Pos.own]) - never on the shared paper account. */
    private fun real() = mine().filter { it.own }
    private fun onAccount(symbol: String) = Paper.state.positions.filter { it.symbol == symbol }.sumOf { it.quantity }
    private fun closed() = PassedArmsHost.view.value.closed.filter { it.arm == src }
    private fun status(key: String) = PassedArmsHost.view.value.status["$src|$key"].orEmpty()
    private fun log() = PassedArmsHost.view.value.log.joinToString("\n")
    private val t920 = LocalTime.of(9, 20)
    private val t925 = LocalTime.of(9, 25)

    // ---- switched on once by the update; logged; one tap off ------------------------------------------------------------------

    @Test fun theUpdateSwitchesItOnOnceOnPaperLoggedAndItsUndoSwitchesItOff() {
        PassedArmsHost.testNoAutoOn = false
        PassedArmsHost.wipe(); bookFile.delete()
        val v = view()
        // Never in IraGoldAlgo (its passes never run there either); in IraAlgo on at once, on paper.
        assertEquals(!com.optionslab.app.BuildConfig.GOLD, v.on(src))
        org.junit.Assume.assumeFalse(com.optionslab.app.BuildConfig.GOLD)
        val line = v.log.single { "switched ON by the 11 Dec update" in it }
        for (w in listOf(AiSelArm.LABEL, AiSelArm.PASSED, AiSelArm.RESEARCH_ID, "Add it to paper, and whenever i click live, it should go live",
            AiSelArm.WHAT, AiSelArm.LIVE_WORDS)) assertTrue(w, w in line)
        assertTrue(PassedArmsHost.diagLine().contains("${AiSelArm.LABEL}: on (paper, ${AiSelArm.OWN_BOOK}; live through the live gates)"))
        // Its own Trade live switch is not touched: off.
        assertFalse("Trade live stays off", runBlocking { ArmLive.refresh() }.on(src))
        // Once only: a restart does not log it again; the key is in the book.
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertTrue(view().on(src))
        assertEquals(1, view().log.count { "switched ON by the 11 Dec update" in it })
        assertTrue(PassedArmsHost.AISEL_ON in String(com.optionslab.app.security.Vault.readFileSteady(bookFile)!!, Charsets.UTF_8))
        // The change log's Undo through Autopilot's own setter: off (paper only, no PIN); a restart never switches it back on.
        val on = AutoChange.passedArmOn(src, AiSelArm.LABEL, AiSelArm.RESEARCH_ID)
        assertFalse("no PIN: paper only", AutoChange.undoNeedsPin(on))
        assertEquals("${AiSelArm.LABEL} off: it runs in shadow (would-be trades, nothing bought).", Autopilot.apply(AutoChange.inverse(on, "undone by you"), false))
        assertFalse(view().on(src))
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse("its Undo stays undone after a restart", view().on(src))
        assertEquals("${AiSelArm.LABEL} on: paper, and live through your live gates. ${AiSelArm.PASSED}.", Autopilot.apply(on, false))
        assertTrue(view().on(src))
        // A book where the update ran without switching it on (the tests' own seam) never switches it later; nor an unreadable one.
        PassedArmsHost.wipe(); bookFile.delete(); PassedArmsHost.testNoAutoOn = true; view()
        PassedArmsHost.testNoAutoOn = false; PassedArmsHost.wipe()
        assertFalse("marked done once", view().on(src))
        PassedArmsHost.wipe(); bookFile.writeText("not a vault"); AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertFalse(view().on(src))
    }

    @Test fun itsSwitchOnIsInTheChangeTimelineAsBossesChoiceWithAOneTapUndo() {
        org.junit.Assume.assumeTrue("the change log is in IraAlgo with Jarvis only", Autopilot.enabled())
        PassedArmsHost.testNoAutoOn = false
        PassedArmsHost.wipe(); bookFile.delete(); view()
        fun entries() = Autopilot.book.value.entries.filter { it.change.kind == AutoChange.Kind.PAPER_ARM_ON && it.change.target == "paperarm:$src" }
        val deadline = System.currentTimeMillis() + 10_000
        while (entries().isEmpty() && System.currentTimeMillis() < deadline) Thread.sleep(20)
        val e = entries().single()
        assertEquals(AutoChange.Status.KEPT, e.status)
        assertEquals("your choice", e.by)
        assertTrue(e.change.reason, e.change.reason.contains("Add it to paper, and whenever i click live, it should go live"))
        assertTrue(e.change.reason, e.change.reason.contains("its own Trade live switch"))
        assertTrue(e.note, e.note.contains(AiSelArm.WHAT) && e.note.contains(AiSelArm.LIVE_WORDS))
        assertFalse("no PIN: paper only", Autopilot.undoNeedsPin(e.id))
    }

    // ---- a taken pick ---------------------------------------------------------------------------------------------------------

    @Test fun aTakenPickIsEnteredInItsOwnPaperBookTheOneInTheMoneyOptionOneLotWithItsOwnExits() {
        // The book's ladders and Boss's exit rule on (as Boss has them): this arm's trades never take them.
        runBlocking { PassedArmsHost.setLock(true); PassedArmsHost.setL25(true) }
        StepTrailExits.resetForTest(on = true, lock = true)
        try {
            market(t920)
            tick(t920)
            val p = real().single()
            assertEquals(1, mine().size)
            assertEquals("NIFTY", p.index); assertEquals("CE", p.right)
            assertEquals("the 1-ITM call of 25,100: 25,050", 25_050.0, Paper.contractOf(p.symbol)!!.strike, 0.0)
            assertEquals(Right.CE, Paper.contractOf(p.symbol)!!.right)
            assertEquals("the nearest expiry", day.plusDays(7), Paper.contractOf(p.symbol)!!.expiry)
            assertEquals("one lot", 65, p.qty)
            // 11 Dec 2026 (the safety review): a real trade of the arm, in its own paper book - nothing is placed on the paper account.
            assertTrue("its real trade", p.own && p.real)
            assertEquals(PassedArmsHost.SHADOW_OWN, p.shadow)
            assertNull("no order on the paper account", p.orderId)
            assertNotNull("its own id (its live copy's reference)", p.wb)
            assertEquals("nothing on the paper account", 0, Paper.state.positions.size)
            assertTrue("no paper order at all", Paper.state.orders.isEmpty() && Paper.state.trades.isEmpty())
            assertTrue("never the safety net's: not on the account", p.symbol !in PassedArmsHost.claims())
            assertEquals("priced at the price a buyer pays", 100.0, p.entry, 1.0)
            assertFalse("none of the other arms' rules", p.lock || p.l25 || p.fx || p.sl || p.st || p.s51 || p.s52 || p.c72 || p.np5)
            assertFalse("Trade live is off: no live copy asked", p.copied)
            assertNull(p.pick); assertNull(p.breadth); assertNull(p.setup)
            val x = PassedArmsHost.exitsOf(p, null)
            assertEquals("stop −15% of the fill", p.entry * 0.85, x.stop!!, 1e-9)
            assertEquals("target +10% of the fill", p.entry * 1.10, x.target!!, 1e-9)
            assertEquals("out 30 minutes after the fill", LocalTime.of(9, 50), x.at)
            assertNull("no ladder, no rule words", x.note)
            // Said: the pick with its proposer and score, the buy; the status; the inputs.
            assertTrue(log(), PassedArmsHost.view.value.log.any { "${AiSelArm.LABEL} bought ${p.symbol} 65 @" in it && it.endsWith("· paper, ${AiSelArm.OWN_BOOK}") })
            assertTrue(status("NIFTY"), status("NIFTY").startsWith("bought ${p.symbol} @") && "in ${AiSelArm.OWN_BOOK}" in status("NIFTY") &&
                "09:20 NIFTY call pick (BB, score 1.000)" in status("NIFTY"))
            assertEquals("ready: model read (3 inputs), the 20 earlier sessions in; NSE's participant file of ${sessionsBefore(1).single()} read", status("inputs"))
            assertEquals(listOf("model read (3 inputs)", "the 20 earlier sessions of all five indices are in",
                "NSE's participant file of ${sessionsBefore(1).single()} read"), PassedArmsHost.view.value.aiInputs)
            assertNull(PassedArmsHost.view.value.aiBlocked)
            // The bar's other picks on NIFTY (six more proposers proposed the same call) are not tried: one decision an index a bar.
            tick(t920, seconds = 40)
            assertEquals(1, mine().size)
            // Nothing at Zerodha: its Trade live is off.
            assertTrue("nothing at Zerodha", kite.placed.isEmpty())
            assertFalse(ArmLive.view.value.on(src))
            assertTrue(PassedArmsHost.tradeLine(p, emptyMap()).endsWith(" · ${AiSelArm.OWN_BOOK}"))
            // It is a real open position: the minute lane and the watch's first step look at it (open positions come first).
            assertTrue(PassedArmsHost.holding()); assertTrue(PassedArmsHost.realDue())
        } finally { StepTrailExits.resetForTest(on = false) }
    }

    @Test fun aRiseToPlusTenPercentSellsItAtItsTarget() {
        market(t920); tick(t920)
        val p = real().single()
        market(LocalTime.of(9, 27), call = { t -> if (t.isBefore(LocalTime.of(9, 25))) 100.0 else p.entry * 1.12 })
        manage(LocalTime.of(9, 27))
        val won = closed().single()
        assertEquals("target", won.why)
        assertTrue("booked at the target at most", won.exit!! <= p.entry * 1.10 + 1e-9)
        assertTrue(real().isEmpty())
        // Its record: a real trade's - its net after the sandbox's charges, counted by its forward bar, said as a sale in its own book.
        assertTrue(won.own && won.real)
        assertTrue("the sandbox's charges of a round trip are booked", won.charges > 0)
        assertEquals((won.exit!! - won.entry) * 65 - won.charges, won.net!!, 1e-9)
        assertTrue(view().forwardLine(src), view().forwardLine(src).startsWith("Forward test: 1 of 40"))
        assertTrue(log(), PassedArmsHost.view.value.log.any { "${AiSelArm.LABEL}: ${p.symbol} sold (target) @" in it && it.endsWith("· paper, ${AiSelArm.OWN_BOOK}") })
        val numbers = com.optionslab.app.ui.screens.passedNumbersLine(src, view())
        assertTrue(numbers, numbers.startsWith("1 closed, ") && numbers.endsWith(" after charges, 100% won · ${AiSelArm.OWN_BOOK} · forward test 1/40"))
        assertEquals("nothing was ever on the paper account", 0, Paper.state.positions.size)
        assertTrue(Paper.state.trades.isEmpty())
    }

    @Test fun aFallToMinusFifteenPercentStopsIt() {
        market(t920); tick(t920)
        val p = real().single()
        // Held at -10%: its own stop is -15%.
        market(LocalTime.of(9, 24), call = { t -> if (t.isBefore(LocalTime.of(9, 22))) 100.0 else p.entry * 0.90 })
        manage(LocalTime.of(9, 24))
        assertEquals(1, real().size)
        market(LocalTime.of(9, 27), call = { t -> if (t.isBefore(LocalTime.of(9, 22))) 100.0 else if (t.isBefore(LocalTime.of(9, 25))) p.entry * 0.90 else p.entry * 0.80 })
        manage(LocalTime.of(9, 27))
        assertEquals("stop", closed().single().why)
        assertTrue(real().isEmpty())
    }

    @Test fun afterThirtyMinutesItIsOut() {
        market(t920); tick(t920)
        assertEquals(1, real().size)
        // Flat for half an hour: neither the stop nor the target - still held in its 30th minute, out after it.
        market(LocalTime.of(9, 51))
        manage(LocalTime.of(9, 49))
        assertEquals("still inside its 30 minutes", 1, real().size)
        manage(LocalTime.of(9, 51))
        assertEquals("time", closed().single().why)
        assertTrue(real().isEmpty())
    }

    // ---- the day's caps ---------------------------------------------------------------------------------------------------------

    @Test fun oneOpenTradePerIndex() {
        market(t920); tick(t920)
        val first = real().single()
        // The 09:25 bar closes with another NIFTY call proposed (a second big bar): not taken while the first is open.
        market(t925); tick(t925)
        assertEquals(listOf(first.symbol), mine().map { it.symbol })
        assertTrue(log(), PassedArmsHost.view.value.log.any { "09:25 NIFTY call pick (BIGBAR, score 1.000) not taken: its earlier trade on NIFTY is still open " +
            "(one open trade per index)" in it })
        assertTrue(kite.placed.isEmpty())
    }

    @Test fun atMostThreeEntriesADay() {
        fun done(i: Int, u: String) = PassedArmsHost.Pos(src, u, "$u-AI-DONE$i", "CE", 65, 100.0, day.atTime(9, 21 + i), "p$i",
            exit = 101.0, exitTime = day.atTime(9, 30 + i), why = "time")
        // Two entries already today (closed): the third is taken.
        runBlocking { PassedArmsHost.addClosedForTest(listOf(done(0, "BANKNIFTY"), done(1, "SENSEX"))) }
        market(t920); tick(t920)
        assertEquals("the third entry of the day", 1, real().size)
        // Three entries today: the 09:25 pick is not taken, and nothing more is bought - said on the status line, not one log line a pick.
        runBlocking { PassedArmsHost.addClosedForTest(listOf(done(2, "FINNIFTY"))) }
        market(t925); tick(t925)
        assertEquals(1, mine().size)
        assertTrue(status("bar"), status("bar").startsWith("09:25 NIFTY call pick (BIGBAR, score 1.000)") && status("bar").endsWith("not taken: 3 entries today already"))
        assertFalse("no log line for a pick past the day's 3", PassedArmsHost.view.value.log.any { "09:25 NIFTY call pick" in it })
    }

    @Test fun aDonchianProposalIsNeverBought() {
        // A model that takes only the Donchian proposals (DON20 proposes this very call at 09:20): nothing is picked, nothing bought.
        useModel { onlyDonchian() }
        market(t920); tick(t920)
        assertTrue(mine().isEmpty())
        assertEquals("09:20: no pick", status("bar"))
        assertFalse(log(), PassedArmsHost.view.value.log.any { AiSelArm.LABEL in it && (" bought " in it || " would-be " in it) })
    }

    // ---- late ---------------------------------------------------------------------------------------------------------------------

    @Test fun aBarFirstLookedAtAMinuteLateIsLetGo() {
        market(LocalTime.of(9, 21))
        tick(LocalTime.of(9, 21), seconds = 5)
        assertTrue(mine().isEmpty())
        assertEquals("09:20: late, not taken (no look within 60 seconds of the bar's close)", status("bar"))
        // Never bought on a later look either: the bar is decided.
        tick(LocalTime.of(9, 22))
        assertTrue(mine().isEmpty())
    }

    @Test fun aPickWithNoPriceIsLetGoAtOnceAndNeverBoughtLater() {
        // No price for the option at 09:20:20: the pick is let go at once (the research lets a pick with no fill go), said and logged;
        // it holds nothing and does not count; the bar's other picks on that very option go with it, with no second read.
        market(t920, call = null)
        tick(t920)
        assertTrue(mine().isEmpty())
        assertEquals("09:20 NIFTY call pick (BB, score 1.000): no price, not taken", status("bar"))
        assertEquals("one line, not one a proposer", 1, PassedArmsHost.view.value.log.count { "no price, not taken" in it })
        assertNull("nothing waits: no second look is planned for a price", PassedArmsHost.aiPlannedRetry)
        // The price lands seconds later, still inside the 60 seconds: the bar is decided - never bought late.
        market(t920)
        tick(t920, seconds = 45)
        assertTrue(mine().isEmpty())
    }

    // ---- inputs that are not whole: no entry, and why ------------------------------------------------------------------------

    @Test fun aShortHistoryTakesNoEntryAndSaysWhy() {
        read(history(sessionsBefore(19)))
        market(t920); tick(t920)
        assertTrue(mine().isEmpty())
        assertEquals("no entry: NIFTY: only 19 of the 20 earlier sessions are in", status("inputs"))
        assertEquals("NIFTY: only 19 of the 20 earlier sessions are in", view().aiBlocked)
        assertTrue(com.optionslab.app.ui.screens.passedStatusLine(src, view()).endsWith(" · no entry: NIFTY: only 19 of the 20 earlier sessions are in"))
        assertEquals("", status("bar"))
    }

    @Test fun aStaleHistoryOrASessionReadInPartTakesNoEntry() {
        // Yesterday not in yet (the 20 sessions before it are): never read as the 20 before today.
        val days = sessionsBefore(21)
        read(history(days.dropLast(1)))
        market(t920); tick(t920)
        assertTrue(mine().isEmpty())
        assertEquals("no entry: NIFTY: the session of ${days.last()} is missing", status("inputs"))
        // A session read in part (one 5-minute bar of it missing).
        val gap = days[days.size - 4]
        read(history(days.takeLast(20)) { d, r -> d != gap || r !in 100..104 })
        runBlocking { PassedArmsHost.setArmed(src, true, log = false) }
        tick(t920, seconds = 30)
        assertTrue(mine().isEmpty())
        assertEquals("no entry: NIFTY: the session of $gap lacks 1 of its 75 five-minute bars", status("inputs"))
        // The whole history read: the same bar is taken (still inside its 60 seconds).
        read(history(days.takeLast(20)))
        runBlocking { PassedArmsHost.setArmed(src, true, log = false) }
        tick(t920, seconds = 50)
        assertEquals(1, real().size)
    }

    @Test fun aMissingBarOrIndiaVixWaitsInsideTheWindowThenTheBarIsLetGo() {
        // SENSEX's feed is down: its 09:15 bar is not in - the bar waits, nothing is bought.
        market(t920, off = setOf("SENSEX"))
        tick(t920)
        assertTrue(mine().isEmpty())
        assertTrue(status("bar"), status("bar").startsWith("09:20: waiting - SENSEX's"))
        assertNotNull("looked at again inside the window", PassedArmsHost.aiPlannedRetry)
        // Still missing when the 60 seconds end: let go, said.
        market(LocalTime.of(9, 21), off = setOf("SENSEX"))
        tick(LocalTime.of(9, 21), seconds = 5)
        assertTrue(mine().isEmpty())
        assertTrue(status("bar"), status("bar").startsWith("09:20: late, not taken (SENSEX's"))
        // India VIX with no minute: the 09:25 bar waits the same way.
        market(t925, noVix = true)
        tick(t925)
        assertTrue(mine().isEmpty())
        assertTrue(status("bar"), status("bar").startsWith("09:25: waiting - India VIX"))
    }

    @Test fun aLateMinuteThatLandsInsideTheWindowIsDecidedThen() {
        // NIFTY's 09:19 minute has not reached the phone at 09:20:05.
        market(LocalTime.of(9, 19))
        tick(t920, seconds = 5)
        assertTrue(mine().isEmpty())
        assertEquals("09:20: waiting - NIFTY's 09:19 minute has not reached the phone (decided if it is in on a look within 60 seconds of the bar's close)", status("bar"))
        // Its own look ([PassedArmsHost.aiLook], what its planned retry runs): only this arm's turn, with its own reads.
        market(t920)
        at(t920, 25)
        runBlocking { PassedArmsHost.aiLook() }
        assertEquals(1, real().size)
    }

    @Test fun anUnreadableModelTakesNoEntryAndItsRowSaysSo() {
        // The assets do not parse.
        useModel { throw IllegalArgumentException("aisel.bin does not match its checksum") }
        market(t920); tick(t920)
        assertTrue(mine().isEmpty())
        assertEquals("its model could not be read (aisel.bin does not match its checksum): no entry", status("inputs"))
        assertEquals("its model could not be read (aisel.bin does not match its checksum)", view().aiBlocked)
        val row = com.optionslab.app.ui.screens.passedStatusLine(src, view())
        assertTrue(row, row.startsWith("On · paper (its own book) · Trade live ") && row.endsWith(" · no entry: its model could not be read (aisel.bin does not match its checksum)"))
        assertTrue(PassedArmsHost.diagLine().contains("its model could not be read (aisel.bin does not match its checksum): no entry"))
        // A model that asks for an option-chain input (the 217-input R249 model): it cannot run on the phone - no entry, said.
        useModel { model("und_id", 0.5, 3.0, 1.0, features = listOf("und_id", "side_f", "atm_iv", "pcr_oi")) }
        tick(t920, seconds = 40)
        assertTrue(mine().isEmpty())
        assertEquals("its model could not be read (it asks for 2 inputs the phone cannot compute (atm_iv, pcr_oi)): no entry", status("inputs"))
        // The model read: the next bar's pick is bought.
        useModel { niftyCalls() }
        market(t925); tick(t925)
        assertEquals(1, real().size)
    }

    @Test fun theParticipantFileMissingStillTradesAndSaysSo() {
        // NSE gives no file for any of the last 7 days (not published, or it refuses us): the six inputs are blank, said; the arm still
        // trades (the research measured that case). It is asked again a few times, never taken as settled.
        PassedArmsHost.testParticipants = { null }
        read(history(sessionsBefore(20)))
        runBlocking { PassedArmsHost.setArmed(src, true, log = false) }
        assertFalse(PassedArmsHost.aiParticipants(day)!!.final)
        assertTrue(PassedArmsHost.aiParticipants(day)!!.values.values.all { it.isNaN() })
        market(t920); tick(t920)
        assertEquals(1, real().size)
        assertEquals("ready: model read (3 inputs), the 20 earlier sessions in; NSE's participant file is unknown (NSE gives none for the 7 days " +
            "before today; asked again): its six inputs are blank", status("inputs"))
    }

    @Test fun theParticipantFileIsTheLatestSessionsAndAFailedReadIsTriedAFewTimes() {
        val days = sessionsBefore(2)
        // Yesterday's not published yet: the session before it is read (within 7 days), as the research takes the latest file before today.
        PassedArmsHost.testParticipants = { d -> if (d == days[1]) null else participants(d) }
        read(history(sessionsBefore(20)))
        val p = PassedArmsHost.aiParticipants(day)!!
        assertEquals(days[0], p.date)
        assertFalse("an older session's file never settles the day: the latest is asked again", p.final)
        assertTrue(p.words, p.words.startsWith("NSE's participant file of ${days[0]} read (the latest it gives; ${days[1]}'s is not out"))
        assertEquals(AiSelInputs.PART.toSet(), p.values.keys)
        assertEquals(0.5, p.values.getValue("fut_net_client"), 1e-12); assertEquals(-0.5, p.values.getValue("fut_net_fii"), 1e-12)
        assertEquals(-0.5, p.values.getValue("call_net_client"), 1e-12); assertEquals(0.5, p.values.getValue("put_net_fii"), 1e-12)
        // The latest session's file published meanwhile: read on the next try, and the day is settled.
        PassedArmsHost.testParticipants = { d -> participants(d) }
        runBlocking { PassedArmsHost.prefetchAiNow(day) }
        assertEquals(days[1], PassedArmsHost.aiParticipants(day)!!.date)
        assertTrue(PassedArmsHost.aiParticipants(day)!!.final)
        // A read that fails (not "not published"), an answer that is not the file, or another day's file: unknown, tried again, a few times.
        var asked = 0
        PassedArmsHost.testParticipants = { asked++; throw java.io.IOException("down") }
        read(history(sessionsBefore(20)))
        assertFalse(PassedArmsHost.aiParticipants(day)!!.final)
        assertTrue(PassedArmsHost.aiParticipants(day)!!.words, "could not be read just now" in PassedArmsHost.aiParticipants(day)!!.words)
        repeat(PassedArmsHost.AI_PART_TRIES + 3) { runBlocking { PassedArmsHost.prefetchAiNow(day) } }
        assertEquals("tried a few times a day, then left unknown", PassedArmsHost.AI_PART_TRIES, asked)
        PassedArmsHost.testParticipants = { "<html>Not Found</html>" }
        read(history(sessionsBefore(20)))
        assertTrue(PassedArmsHost.aiParticipants(day)!!.values.values.all { it.isNaN() })
        PassedArmsHost.testParticipants = { participants(day.minusDays(30)) }
        read(history(sessionsBefore(20)))
        assertTrue("a file dated another day is not that day's", PassedArmsHost.aiParticipants(day)!!.values.values.all { it.isNaN() })
        assertNull(PassedArmsHost.aiParticipants(day)!!.date)
    }

    // ---- a restart in the middle of an entry; switched off -------------------------------------------------------------------

    @Test fun aRestartRightAfterTheEntryNeverTakesThePickTwiceAndItsOpenTradeIsWatchedFirst() {
        market(t920); tick(t920)
        val p = real().single()
        assertTrue(PassedArmsHost.awaitWrites(20_000L))
        // The app is killed and starts again inside the same 60 seconds: the book has the trade and its decision; the day's memory is gone.
        PassedArmsHost.wipe()
        // Before anything else is read: the open own-book trade is restored from the book and counts as held - the watch runs this
        // arm's exits in front (CLAUDE.md: open positions first), whether or not it has a live copy, and even with the arm off.
        val back = view().open.single { it.arm == src }
        assertEquals(p.symbol, back.symbol); assertEquals(p.wb, back.wb); assertTrue(back.own); assertFalse("no live copy", back.copied)
        assertEquals(p.entry, back.entry, 1e-9); assertEquals(p.entryTime, back.entryTime)
        assertTrue(PassedArmsHost.holding()); assertTrue(PassedArmsHost.realDue())
        for (s in PassedArmsHost.SOURCES) runBlocking { PassedArmsHost.setArmed(s, false, log = false) }
        assertTrue("every arm off, it still holds a real open trade: first", PassedArmsHost.holding() && PassedArmsHost.realDue())
        read(history(sessionsBefore(20)))
        runBlocking { PassedArmsHost.setArmed(src, true, log = false) }
        assertEquals(p.symbol, view().open.single { it.arm == src }.symbol)
        tick(t920, seconds = 45)
        assertEquals("still one", 1, mine().size)
        // Its exits run from the book alone after the restart.
        market(LocalTime.of(9, 27), call = { t -> if (t.isBefore(LocalTime.of(9, 25))) 100.0 else p.entry * 1.12 })
        manage(LocalTime.of(9, 27))
        assertEquals("target", closed().single().why)
        assertTrue(kite.placed.isEmpty())
    }

    @Test fun switchedOffItRunsInShadowAndBuysNothing() {
        runBlocking { PassedArmsHost.setArmed(src, false, log = false) }
        market(t920); tick(t920)
        val wb = mine().single()
        assertEquals(PassedArmsHost.SHADOW_OFF, wb.shadow)
        assertNull(wb.orderId)
        // Off stays apart from on: a would-be trade - not its record ([PassedArmsHost.Pos.real]), never asked live.
        assertFalse(wb.own || wb.real || wb.copied)
        assertTrue(real().isEmpty())
        assertTrue(log(), PassedArmsHost.view.value.log.any { "${AiSelArm.LABEL} would-be ${wb.symbol} 65 @" in it && "switched off, it runs in shadow" in it })
        assertTrue(status("NIFTY"), status("NIFTY").startsWith("would-be ${wb.symbol} @"))
        assertEquals("nothing on the paper account", 0, Paper.state.positions.size)
        assertEquals("its own exits on the would-be trade too", wb.entry * 0.85, PassedArmsHost.exitsOf(wb, null).stop!!, 1e-9)
        assertFalse(wb.lock || wb.l25 || wb.fx)
        // The shadow holds its index as the trade would have: the 09:25 pick is not taken.
        market(t925); tick(t925)
        assertEquals(1, mine().size)
        assertTrue(kite.placed.isEmpty())
        // Closed, it is counted apart from the arm's own record - the forward bar judges real trades only.
        market(LocalTime.of(9, 27), call = { t -> if (t.isBefore(LocalTime.of(9, 25))) 100.0 else wb.entry * 1.12 })
        manage(LocalTime.of(9, 27))
        assertEquals(PassedArmsHost.SHADOW_OFF, closed().single().shadow)
        assertEquals(1, view().wouldBeOf(src).size)
        assertTrue(view().forwardLine(src), view().forwardLine(src).startsWith("Forward test: 0 of 40"))
        assertTrue(com.optionslab.app.ui.screens.passedNumbersLine(src, view()).startsWith("0 closed, +₹0 after charges · ${AiSelArm.OWN_BOOK} · 1 would-be apart, "))
    }

    // ---- live -------------------------------------------------------------------------------------------------------------------

    /** Live with AI trades on, Boss's lots at [lots], the contract listed at Zerodha at 100. */
    private fun zerodha(lots: Int = 3) {
        AppSettings.save(AppSettings.load().copy(armLiveLots = lots, maxLotsPerOrder = 5, guardMaxLots = 10))
        ArmLive.testDefaultOff = false
        ArmLive.testSync = true
        // A fresh live book: every arm's switches at their defaults.
        ArmLive.wipe(); File(context.noBackupFilesDir, "arm_live.vault").delete()
        SecurePrefs.put(ArmLive.K_SHADOW, null); SecurePrefs.put(ArmLive.K_SWITCHES, null)
        kite.instruments += FakeKite.Ins(26_000_001, sym, "NIFTY", day.plusDays(7), 25_050.0, "CE", 65)
        kite.quote("NFO:$sym", 100.0, 99.95, 100.05)
        File(context.filesDir, "kite_instruments.json").delete()
        runBlocking { Broker.instruments(); ArmLive.refresh() }
        kite.requests.clear()
    }

    @Test fun tradeLiveStartsOffAndWithItOffNoLiveOrderIsAsked() {
        zerodha()
        assertFalse("off on a fresh book", ArmLive.view.value.on(src))
        assertFalse(LiveMirror.spec(src)!!.defaultOn)
        assertFalse("not in shadow either: with its switch on it would trade", ArmLive.view.value.shadowOn(src))
        val heard = java.util.Collections.synchronizedList(ArrayList<String>())
        ArmLive.testHeard = heard
        market(t920); tick(t920)
        val p = real().single()
        assertFalse(p.copied)
        assertTrue("nothing at Zerodha", kite.placed.isEmpty())
        assertTrue(ArmLive.view.value.open.none { it.key == src })
        // With its Trade live off the arm has NO effect on the live side: ArmLive is not even told of its entry, its levels or its exit.
        market(LocalTime.of(9, 27), call = { t -> if (t.isBefore(LocalTime.of(9, 25))) 100.0 else p.entry * 1.12 })
        manage(LocalTime.of(9, 27))
        assertEquals("target", closed().single().why)
        assertTrue("$heard", heard.none { src in it })
        assertTrue(kite.placed.isEmpty())
        // The same market with R51 Donchian 20 (Trade live on by default) does go live: the difference is this arm's own switch.
        assertTrue(ArmLive.view.value.on(DonchianArm.SOURCE))
    }

    @Test fun tradeLiveGoesOnOnlyWithThePinAndNoBackupCarriesIt() {
        zerodha()
        val refused = runBlocking { ArmLive.setLive(src, true, pinConfirmed = false) }
        assertTrue(refused, refused.endsWith(ArmLive.UNCHANGED) && "needs your PIN" in refused)
        assertFalse(ArmLive.view.value.on(src))
        // The change timeline's own setter with no PIN (Jarvis, voice and Autopilot pass none): nothing changes.
        assertNull(Autopilot.apply(AutoChange.armLive(src, AiSelArm.LABEL, true), pinConfirmed = false))
        assertFalse(runBlocking { ArmLive.refresh() }.on(src))
        // With the PIN: on; off again is one tap.
        assertTrue(ArmLive.done(runBlocking { ArmLive.setLive(src, true, pinConfirmed = true, log = false) }))
        assertTrue(ArmLive.view.value.on(src))
        assertTrue(ArmLive.done(runBlocking { ArmLive.setLive(src, false, pinConfirmed = false, log = false) }))
        assertFalse(ArmLive.view.value.on(src))
        // No backup carries an arm's live switch at all (the phone's own second copy is never in one), so no restore turns it on.
        assertFalse(com.optionslab.ira.Upkeep.carried(ArmLive.K_SWITCHES))
        assertFalse(com.optionslab.ira.Upkeep.carried(ArmLive.K_SHADOW))
        // A fresh book (a new phone, an erase) starts with it off, whatever the other arms' defaults are.
        ArmLive.wipe(); File(context.noBackupFilesDir, "arm_live.vault").delete()
        SecurePrefs.put(ArmLive.K_SHADOW, null); SecurePrefs.put(ArmLive.K_SWITCHES, null)
        assertFalse(runBlocking { ArmLive.refresh() }.on(src))
        assertTrue(ArmLive.view.value.on(DonchianArm.SOURCE))
    }

    @Test fun withTradeLiveOnItsCopyBuysOneLotAndRestsTheStopAtZerodha() {
        zerodha(lots = 3)
        assertTrue(ArmLive.done(runBlocking { ArmLive.setLive(src, true, pinConfirmed = true, log = false) }))
        kite.requests.clear()
        market(t920); tick(t920)
        val p = real().single()
        assertTrue("its live copy was asked", p.copied && p.own)
        assertEquals("still nothing on the paper account", 0, Paper.state.positions.size)
        val (buy, stop) = kite.placed
        assertEquals("BUY", buy.form["transaction_type"]); assertEquals(sym, buy.form["tradingsymbol"]); assertEquals("iraarm", buy.form["tag"])
        assertEquals("one lot, whatever the lots setting (3)", "65", buy.form["quantity"])
        assertEquals("MIS", buy.form["product"])
        assertEquals("SL", stop.form["order_type"]); assertEquals("SELL", stop.form["transaction_type"]); assertEquals("65", stop.form["quantity"])
        val live = ArmLive.view.value.open.single()
        assertEquals(src, live.key)
        assertEquals("it follows its own-book trade", PassedArmsHost.mirrorRef(p), live.ref)
        assertTrue("never detached: sold with its paper trade", ArmLive.neverDetached(live))
        assertFalse("none of the other arms' rules on its copy", live.fixed || live.lock || live.r51V3 || live.r72Combo || live.r52Lock)
        assertEquals("−15% of its own live fill (on the tick)", com.optionslab.engine.Kite.onTick(live.entry * 0.85, 0.05, com.optionslab.engine.Kite.Side.SELL),
            stop.form["trigger_price"]!!.toDouble(), 0.05 + 1e-9)
        // Its paper target sells the live copy too (the target and the 30-minute exit are the app's).
        market(LocalTime.of(9, 27), call = { t -> if (t.isBefore(LocalTime.of(9, 25))) 100.0 else p.entry * 1.12 })
        manage(LocalTime.of(9, 27))
        assertEquals("target", closed().single().why)
        runBlocking { ArmLive.watch() }
        assertTrue("the live copy is sold with its paper trade", kite.placed.any { it.form["transaction_type"] == "SELL" && it.form["order_type"] != "SL" } ||
            ArmLive.view.value.open.none { it.key == src })
    }

    @Test fun itsLiveCopyIsNeverSentAfterItsSixtySeconds() {
        zerodha()
        assertTrue(ArmLive.done(runBlocking { ArmLive.setLive(src, true, pinConfirmed = true, log = false) }))
        kite.requests.clear()
        // The pick is entered at 09:20:20, inside its window; by the time the live order would go the 60 seconds are over (the live
        // path's own clock): refused, said, never sent late. The paper trade stays.
        ArmLive.testNow = day.atTime(9, 21, 5).atZone(IST)
        try {
            market(t920); tick(t920)
            assertEquals(1, real().size)
            assertTrue("nothing at Zerodha", kite.placed.isEmpty())
            assertTrue(ArmLive.view.value.open.none { it.key == src })
            assertTrue("${ArmLive.view.value.refused[src]}", ArmLive.view.value.refused[src].orEmpty().endsWith(ArmLive.LATE_COPY))
        } finally { ArmLive.testNow = null }
    }

    // ---- shown ------------------------------------------------------------------------------------------------------------------

    @Test fun itsRowDialogJarvisAndTheSharedSettingsSayWhatItIs() {
        market(t920); tick(t920)
        val v = view()
        assertEquals(AiSelArm.LABEL, PassedArmsHost.label(src)); assertEquals(AiSelArm.RESEARCH_ID, PassedArmsHost.research(src))
        assertEquals(AiSelArm.UNDERLYINGS, PassedArmsHost.underlyings(src)); assertEquals("", PassedArmsHost.apart(src))
        assertEquals(AiSelArm.PASSED, PassedArmsHost.passed(src)); assertEquals(PassedArms.PASSED, PassedArmsHost.passed(DonchianArm.SOURCE))
        assertEquals(AiSelArm.SOURCE, PassedArmsHost.armOf(AiSelArm.LABEL))
        // The row: one status line and its numbers (no index apart).
        runBlocking { ArmLive.refresh() }
        assertEquals("On · paper (its own book) · Trade live off · holding 1", com.optionslab.app.ui.screens.passedStatusLine(src, v))
        assertEquals("0 closed, +₹0 after charges · ${AiSelArm.OWN_BOOK} · forward test 0/40", com.optionslab.app.ui.screens.passedNumbersLine(src, v))
        // The dialog: what it is, its record, a paper / forward test, live only with its own switch; its own exits; never Solo 2.0's words.
        val d = com.optionslab.app.ui.screens.passedExplanation(src, v).joinToString("\n")
        for (w in listOf(AiSelArm.PASSED, AiSelArm.WHAT, AiSelArm.RULES, AiSelArm.RECORD, AiSelArm.RESEARCH_ID, AiSelArm.LIVE_WORDS, "paper / forward test",
            "Its exits are its own alone: stop −15%, target +10%", "Its inputs today: model read (3 inputs)", "its own Trade live switch, which is off now (it starts off; on takes your PIN).",
            "On: it trades on paper, in ${AiSelArm.OWN_BOOK}.", "it takes no entry on that index (${AiSelArm.EXPIRY_DAY})", "it yields to the other arms, never the other way round",
            PassedArms.ForwardBar.BAR)) assertTrue("$w\n$d", w in d)
        assertFalse("never '15:05' nor 'off until you switch it on' any more", "15:05" in d || "off until you switch it on" in d)
        assertFalse(d, PassedArms.PASSED in d || com.optionslab.engine.orb.Solo2.RULES in d || "breakeven locked once +30%" in d)
        assertEquals(AiSelArm.WHAT + ". " + AiSelArm.RULES, com.optionslab.app.ui.screens.passedRules(src))
        assertEquals(AiSelArm.RECORD, com.optionslab.app.ui.screens.passedRecord(src))
        // Jarvis.
        val said = runBlocking { PassedArmsHost.talk(com.optionslab.ira.PassedArmsTalk.Topic.AISEL) }
        assertTrue(said, said.startsWith("${AiSelArm.LABEL}: on (paper book; live through your live gates). ${AiSelArm.PASSED}. ${AiSelArm.WHAT}. "))
        assertTrue(said, AiSelArm.RECORD in said && AiSelArm.LIVE_WORDS in said && "Its inputs today: model read (3 inputs)" in said && "Today: " in said)
        assertTrue(said, "Its own record: no closed trade yet, kept in ${AiSelArm.OWN_BOOK}. " in said)
        // The diagnostics: its own line, its own label, its exits and inputs; the four's label still closes the last line.
        val diag = PassedArmsHost.diagLine().lines()
        val mineLine = diag.single { it.startsWith("${AiSelArm.LABEL}: ") }
        assertTrue(mineLine, mineLine.startsWith("${AiSelArm.LABEL}: on (paper, ${AiSelArm.OWN_BOOK}; live through the live gates) · open 1 · 0 closed"))
        assertTrue(mineLine, "its own exits only" in mineLine && "model read (3 inputs)" in mineLine && AiSelArm.PASSED in mineLine && "30-60-100 lock" !in mineLine)
        assertTrue(diag.first().startsWith(com.optionslab.engine.orb.BreadthDonchianArm.LABEL + ": "))
        assertTrue(diag.last().endsWith(PassedArms.PASSED))
        // Its notices have numbers of their own (a fifth place would run into the next kind's).
        val ids = PassedArmsHost.SOURCES.flatMap { s -> listOf(0, 20, 40, 60).flatMap { k -> AiSelArm.UNDERLYINGS.map { u -> Triple(s, k, u) } } }
            .filter { (_, k, u) -> k != 20 || u == "NIFTY" }.map { (s, k, u) -> PassedArmsHost.notice(k, s, if (k == 20) null else u) }
        assertEquals("no two notices share a number", ids.size, ids.toSet().size)
        assertTrue(ids.all { it in 8100..8199 })
        assertEquals(8100, PassedArmsHost.notice(0, DonchianArm.SOURCE, "NIFTY")); assertEquals(8123, PassedArmsHost.notice(20, com.optionslab.engine.orb.BreadthDonchianArm.SOURCE))
    }

    @Test fun itsDialogAndRowSayItsTradeLiveSwitchAsItIs() {
        zerodha()
        market(t920); tick(t920)
        fun dialog() = com.optionslab.app.ui.screens.passedExplanation(src, view()).joinToString("\n")
        assertTrue(dialog(), "its own Trade live switch, which is off now (it starts off; on takes your PIN)." in dialog())
        assertTrue(com.optionslab.app.ui.screens.passedStatusLine(src, view()).startsWith("On · paper (its own book) · Trade live off · "))
        // Boss switches it on with his PIN: said as on, never "off until you switch it on".
        assertTrue(ArmLive.done(runBlocking { ArmLive.setLive(src, true, pinConfirmed = true, log = false) }))
        assertTrue(dialog(), "its own Trade live switch, which is ON now (you switched it on with your PIN; off is one tap)." in dialog())
        assertFalse(dialog(), "which is off" in dialog())
        assertTrue(com.optionslab.app.ui.screens.passedStatusLine(src, view()).startsWith("On · paper (its own book) · Trade live on · "))
        assertEquals("on", com.optionslab.app.ui.screens.aiLiveState().short)
        // Its book not read yet (the first moments after a start): said so, never guessed.
        ArmLive.wipe()
        assertEquals("not read yet", com.optionslab.app.ui.screens.aiLiveState().short)
    }

    // ---- its index's own expiry day: no entry (11 Dec 2026, the safety review) ---------------------------------------------------

    @Test fun onItsIndexsOwnExpiryDayItTakesNoEntryAndThePickIsKeptAsAWouldBeTradeThatCounts() {
        // Today is NIFTY's expiry day. The research bought the option expiring today; the app's contract would be the next expiry while
        // the model is fed 0 days to expiry - never researched. So: no entry on NIFTY today, paper or live; the pick is kept as a
        // would-be trade on the app's contract, which holds its index and counts in the day's 3 as the trade would have.
        AutomationSupport.contracts(context, listOf(
            Upstox.Contract("NIFTY", day, 25_050.0, Right.CE, 65, "NSE_FO|AITODAY", "NIFTY-AI-TODAY"),
            Upstox.Contract("NIFTY", day.plusDays(7), 25_050.0, Right.CE, 65, ce, "NIFTY-AI-25050CE"),
            Upstox.Contract("NIFTY", day.plusDays(7), 25_150.0, Right.CE, 65, ce2, "NIFTY-AI-25150CE"),
            Upstox.Contract("BANKNIFTY", day.plusDays(7), 55_900.0, Right.CE, 30, "NSE_FO|AIBN", "BANKNIFTY-AI-55900CE"),
            Upstox.Contract("FINNIFTY", day.plusDays(7), 26_450.0, Right.CE, 60, "NSE_FO|AIFN", "FINNIFTY-AI-26450CE"),
            Upstox.Contract("MIDCPNIFTY", day.plusDays(7), 12_975.0, Right.CE, 120, "NSE_FO|AIMC", "MIDCPNIFTY-AI-12975CE")))
        // Its Trade live on, with the PIN: even so nothing is sent.
        zerodha()
        assertTrue(ArmLive.done(runBlocking { ArmLive.setLive(src, true, pinConfirmed = true, log = false) }))
        kite.requests.clear()
        market(t920); tick(t920)
        val wb = mine().single()
        assertEquals(PassedArmsHost.SHADOW_EXPIRY, wb.shadow)
        assertFalse("not its record, never asked live", wb.own || wb.real || wb.copied)
        assertTrue(real().isEmpty())
        assertEquals("priced on the app's contract, the next expiry", day.plusDays(7), Paper.contractOf(wb.symbol)!!.expiry)
        assertTrue("nothing at Zerodha", kite.placed.isEmpty())
        assertTrue(ArmLive.view.value.open.none { it.key == src })
        assertEquals(0, Paper.state.positions.size)
        assertTrue(log(), PassedArmsHost.view.value.log.any { "${AiSelArm.LABEL} would-be ${wb.symbol} 65 @" in it &&
            "not bought: NIFTY's ${AiSelArm.EXPIRY_DAY}; it holds its index and counts in the day's 3" in it })
        assertTrue(status("NIFTY"), status("NIFTY").startsWith("would-be ${wb.symbol} @") && AiSelArm.EXPIRY_DAY in status("NIFTY"))
        assertEquals("would-be: its index's ${AiSelArm.EXPIRY_DAY}", PassedArmsHost.shadowWords(wb))
        // Its own exits run on it (labelled apart): -15% / +10% / 30 minutes, the 15:15 square-off.
        assertEquals(wb.entry * 0.85, PassedArmsHost.exitsOf(wb, null).stop!!, 1e-9)
        assertEquals(LocalTime.of(15, 15), PassedArmsHost.exitsOf(wb.copy(entryTime = day.atTime(14, 50)), null).at)
        // It holds its index: the 09:25 NIFTY pick is not tried while it is open.
        market(t925); tick(t925)
        assertEquals(1, mine().size)
        // And it counts in the day's 3: with two real entries beside it the day is full.
        fun done(i: Int, u: String) = PassedArmsHost.Pos(src, u, "$u-AI-DONE$i", "CE", 65, 100.0, day.atTime(9, 21 + i), null,
            exit = 101.0, exitTime = day.atTime(9, 23 + i), why = "time", shadow = PassedArmsHost.SHADOW_OWN, wb = "done$i")
        runBlocking { PassedArmsHost.addClosedForTest(listOf(done(0, "BANKNIFTY"), done(1, "SENSEX"))) }
        market(LocalTime.of(9, 30)); tick(LocalTime.of(9, 30))
        assertEquals(1, mine().size)
        assertTrue(kite.placed.isEmpty())
        // A restart keeps it a would-be trade.
        assertTrue(PassedArmsHost.awaitWrites(20_000L))
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        assertEquals(PassedArmsHost.SHADOW_EXPIRY, view().open.single { it.arm == src }.shadow)
    }

    // ---- THE INVARIANT (11 Dec 2026, the safety review): another arm's paper and live trades are the same with this arm on or off ----

    private val r51 = DonchianArm.SOURCE
    private fun r51Open() = PassedArmsHost.view.value.open.filter { it.arm == r51 }

    /** R51 Donchian 20 on, on its plain rules (its picker and Supertrend filter off, as a fresh book has them). */
    private fun r51On() = runBlocking {
        PassedArmsHost.setPicker(false); PassedArmsHost.setSupertrend(false)
        PassedArmsHost.setArmed(r51, true, log = false)
    }

    /** An open own-book trade of the AI arm on [u]'s [strike] CE, entered at [entry] (planted: as if it took that pick a few minutes ago). */
    private fun aiHolds(u: String = "NIFTY", strike: Double = 25_050.0, entry: Double = 100.0, id: String = "ai-own-1"): PassedArmsHost.Pos {
        val c = Paper.ticketContract(u, day.plusDays(7), strike, Right.CE)!!
        Paper.rememberContract(c)
        val p = PassedArmsHost.Pos(src, u, c.symbol, "CE", c.lotSize, entry, day.atTime(9, 16), null, entryRef = entry,
            shadow = PassedArmsHost.SHADOW_OWN, lot = c.lotSize, wb = id)
        runBlocking { PassedArmsHost.addOpenForTest(p) }
        return p
    }

    /**
     * R51's 09:20 break as it always goes in Live with its Trade live on: a REAL paper trade (one lot on the paper account) and its
     * live copy (one lot bought at Zerodha, its stop resting there). The same assertions with the AI arm inert, on and holding the
     * very option, and on with a losing day of its own - so "exactly as without it" is one check, made three times.
     */
    private fun assertR51TookItsBreakOnPaperAndLive(): PassedArmsHost.Pos {
        val p = r51Open().single()
        assertNull("a real paper trade - never a would-be one (held, twin, cap, rule)", p.shadow)
        assertNotNull("its own paper order", p.orderId)
        assertTrue(p.symbol, p.symbol.contains("25050")); assertEquals("CE", p.right); assertEquals(65, p.qty)
        assertEquals("its own lot, and only it, on the paper account", 65, onAccount(p.symbol))
        assertEquals("one paper buy", 1, Paper.state.trades.count { it.symbol == p.symbol && it.action == "BUY" })
        assertEquals("no paper-only refusal was logged for it", 0, PassedArmsHost.view.value.refusalShadowToday)
        assertEquals("its live buy and its stop, nothing else", 2, kite.placed.size)
        val (buy, stop) = kite.placed
        assertEquals("BUY", buy.form["transaction_type"]); assertEquals(sym, buy.form["tradingsymbol"]); assertEquals("65", buy.form["quantity"])
        assertEquals("iraarm", buy.form["tag"]); assertEquals("MIS", buy.form["product"])
        assertEquals("SL", stop.form["order_type"]); assertEquals("SELL", stop.form["transaction_type"]); assertEquals("65", stop.form["quantity"])
        val live = ArmLive.view.value.open.single()
        assertEquals(r51, live.key); assertEquals(PassedArmsHost.mirrorRef(p), live.ref); assertEquals(65, live.qty)
        return p
    }

    @Test fun theBaselineWithTheAiArmInertR51sBreakGoesOnPaperAndLive() {
        zerodha(lots = 1)
        PassedArmsHost.testNoAiSel = true
        runBlocking { PassedArmsHost.setArmed(src, false, log = false) }
        r51On()
        market(t920); tick(t920)
        assertR51TookItsBreakOnPaperAndLive()
        assertTrue(mine().isEmpty())
    }

    @Test fun anOptionTheAiArmHoldsNeverBlocksR51ItsPaperTradeAndLiveCopyGoExactlyAsWithoutIt() {
        zerodha(lots = 1)
        r51On()
        // The AI arm is ON (its Trade live off) and already holds, in its own book, the very option R51's 09:20 break buys.
        val ai = aiHolds()
        assertTrue(view().on(src))
        val heard = java.util.Collections.synchronizedList(ArrayList<String>())
        ArmLive.testHeard = heard
        market(t920); tick(t920)
        val p = assertR51TookItsBreakOnPaperAndLive()
        assertEquals("the very option the AI arm holds", ai.symbol, p.symbol)
        // Each keeps its own position: the AI arm's in its own book, R51's lot alone on the paper account.
        assertEquals(listOf("ai-own-1"), real().map { it.wb })
        assertTrue("R51 has no would-be trade today", PassedArmsHost.view.value.open.none { it.arm == r51 && it.shadow != null })
        assertTrue("the AI arm told the live side nothing (its Trade live is off)", heard.none { src in it })
        // Its own 09:20 pick (the same NIFTY call) was not taken: it already holds NIFTY.
        assertEquals(1, mine().size)
        // Each keeps its own exits: the option falls 16% - R51's stop sells ITS lot on the paper account and its live copy; the AI
        // arm's stop closes its own-book trade. Neither takes the other's sale.
        kite.requests.clear()
        market(LocalTime.of(9, 25), call = { t -> if (t.isBefore(LocalTime.of(9, 23))) 100.0 else 84.0 })
        manage(LocalTime.of(9, 25))
        val r = PassedArmsHost.view.value.closed.single { it.arm == r51 }
        assertEquals("stop", r.why); assertNull(r.shadow); assertNotNull(r.soldBy)
        assertEquals("R51's lot is sold, nothing is left or short on the account", 0, onAccount(p.symbol))
        assertEquals("one paper sale: R51's", 1, Paper.state.trades.count { it.symbol == p.symbol && it.action == "SELL" })
        val a = closed().single()
        assertEquals("stop", a.why); assertTrue(a.own); assertNull(a.soldBy)
        runBlocking { ArmLive.watch() }
        assertTrue("R51's live copy is sold with its paper trade, as always",
            kite.placed.any { it.form["transaction_type"] == "SELL" && it.form["order_type"] != "SL" } || ArmLive.view.value.open.none { it.key == r51 })
        assertTrue("$heard", heard.none { src in it })
    }

    @Test fun itsOwnBookTradesTakeNoPlaceUnderTheSameDirectionCapAndItYieldsToAnotherArmsHoldingAndToAFullCap() {
        // Paper only (no arm's Trade live here), so the same-direction cap applies in full: at most 1 call.
        ExposureCapHost.resetForTest(paperOn = true); ExposureCapHost.setMax(1)
        try {
            r51On()
            // The AI arm already holds a call in its own book (BANKNIFTY's).
            aiHolds("BANKNIFTY", 55_900.0, id = "ai-own-bn")
            market(t920); tick(t920)
            // R51's NIFTY call is still bought: the AI arm's call took no place under the cap (it is not on the paper account).
            val p = r51Open().single()
            assertNull("bought, not a cap's would-be trade", p.shadow)
            assertEquals(65, onAccount(p.symbol))
            assertEquals("the cap counts R51's entry alone", 1, Paper.capOpenNow().size)
            // The AI arm's own 09:20 pick is the option R51 now holds: it yields (not taken, logged; nothing held, nothing counted).
            assertEquals(listOf("ai-own-bn"), mine().map { it.wb })
            assertTrue(log(), PassedArmsHost.view.value.log.any { "${AiSelArm.LABEL} 09:20 NIFTY call pick (BB, score 1.000) not taken: refused: " +
                "${DonchianArm.LABEL} holds ${p.symbol} on the paper account (this arm yields)" in it })
            // 09:25: its next pick is another option (the 25,150 CE), but the cap is full - R51's call on the account and its own: it yields.
            market(t925); tick(t925)
            assertEquals(listOf("ai-own-bn"), mine().map { it.wb })
            assertTrue(log(), PassedArmsHost.view.value.log.any { "${AiSelArm.LABEL} 09:25 NIFTY call pick (BIGBAR, score 1.000) not taken: refused: " +
                "same-direction cap: 2 calls already open" in it && it.endsWith("(this arm yields)") })
            assertEquals("still R51's lot alone on the account", 65, Paper.state.positions.sumOf { it.quantity })
        } finally { ExposureCapHost.resetForTest(paperOn = false) }
    }

    @Test fun aLosingDayOfItsOwnNeverTripsThePaperDailyLossLimitNorStopsAnotherArmsPaperOrLiveEntries() {
        zerodha(lots = 1)
        AppSettings.save(AppSettings.load().copy(guardPaperDailyLoss = 1_000.0))
        r51On()
        // The AI arm's day in its own book: two closed losses of Rs 3,250 each - far past the paper bots' Rs 1,000 daily loss limit.
        fun lost(i: Int, u: String) = PassedArmsHost.Pos(src, u, "$u-AI-LOST$i", "CE", 65, 100.0, day.atTime(9, 16 + i), null,
            exit = 50.0, exitTime = day.atTime(9, 18 + i), why = "stop", shadow = PassedArmsHost.SHADOW_OWN, wb = "lost$i")
        runBlocking { PassedArmsHost.addClosedForTest(listOf(lost(0, "BANKNIFTY"), lost(1, "SENSEX"))) }
        assertEquals(-6_500.0, view().todayPnl(src), 1e-6)
        try {
            // The limit's own look reads the paper account - and nothing of this arm is in it: no stop, no lock, the live door open.
            assertEquals(0.0, runBlocking { Paper.snapshot() }.dayPnl, 1e-9)
            runBlocking { LossBreaker.check(context) }
            assertFalse(LossBreaker.trippedToday()); assertFalse(LossBreaker.liveDoorTripped())
            assertFalse(runBlocking { Strategies.stoppedToday() })
            assertNull(DayLockGuard.refusal(false)); assertNull(DayLockGuard.refusal(true))
            // R51's break goes on paper and live exactly as without the AI arm.
            market(t920); tick(t920)
            assertR51TookItsBreakOnPaperAndLive()
            // The premise, shown: the same loss ON the paper account does stop the day - the limit works; it never sees this arm's book.
            LossBreaker.testPaperDay = { LossBreaker.PaperDay(-6_500.0, listOf("NFO" to -6_500.0), emptyList(), emptyList()) }
            runBlocking { LossBreaker.check(context) }
            assertTrue(LossBreaker.trippedToday())
        } finally { LossBreaker.testPaperDay = null }
    }

    @Test fun itYieldsToTheDaysStopsWithTheKillSwitchOnNoPickIsTaken() {
        AppSettings.save(AppSettings.load().copy(guardKill = true))
        market(t920); tick(t920)
        assertTrue(mine().isEmpty())
        assertTrue(log(), PassedArmsHost.view.value.log.any { "${AiSelArm.LABEL} 09:20 NIFTY call pick (BB, score 1.000) not taken: refused: the kill switch is on" in it })
    }

    // ---- the 60 seconds, to the last step; the scoring's own time (11 Dec 2026, the safety review) ------------------------------

    @Test fun aPickWhosePriceReadEndsAfterItsSixtySecondsIsNotEntered() {
        market(t920)
        // The look starts at 09:20:55, inside the window; its price read ends at 09:21:00: the clock is read again right before the
        // entry is written - late, not taken.
        PassedArmsHost.testBeforeAiEntry = { at(LocalTime.of(9, 21), 0) }
        tick(t920, seconds = 55)
        assertTrue(mine().isEmpty())
        assertTrue(log(), PassedArmsHost.view.value.log.any { "${AiSelArm.LABEL} 09:20 NIFTY call pick (BB, score 1.000): late, not taken " +
            "(the 60 seconds after its bar's close had passed)" in it })
        PassedArmsHost.testBeforeAiEntry = null
        tick(LocalTime.of(9, 21))
        assertTrue("never entered late", mine().isEmpty())
    }

    @Test fun itsLiveCopyIsRefusedInsideTheEntryDoorWhenItsSixtySecondsEndWhileItWaitsThere() {
        zerodha()
        assertTrue(ArmLive.done(runBlocking { ArmLive.setLive(src, true, pinConfirmed = true, log = false) }))
        kite.requests.clear()
        // The live order is written down inside the window (09:20:30 on the live path's clock); while it waits its turn at the entry
        // door the 60 seconds end. The door's own look, at the last moment, refuses it: nothing is sent late. The paper trade stays.
        ArmLive.testNow = day.atTime(9, 20, 30).atZone(IST)
        Broker.testAtDoor = { ArmLive.testNow = day.atTime(9, 21, 0).atZone(IST) }
        try {
            market(t920); tick(t920)
            assertEquals(1, real().size)
            assertTrue("nothing at Zerodha", kite.placed.isEmpty())
            assertTrue(ArmLive.view.value.open.none { it.key == src })
            assertTrue("${ArmLive.view.value.refused[src]}", ArmLive.view.value.refused[src].orEmpty().endsWith(ArmLive.LATE_COPY))
        } finally { ArmLive.testNow = null; Broker.testAtDoor = null }
    }

    @Test fun aPickWithNoPriceIsLetGoAndTheNextBestPickIsTakenOnTheSameLook() {
        // The bar's best pick is a NIFTY call whose option has no price; its second is a NIFTY put that is priced: the call is let go
        // (no price, not taken) and the put is taken on this same look - best score first among the picks that can be bought.
        PassedArmsHost.testAiScore = { listOf(AiSelArm.Pick("BB", "NIFTY", 0, 4, 1, 0.91), AiSelArm.Pick("RSI", "NIFTY", 0, 4, -1, 0.82)) }
        market(t920, call = null)
        tick(t920)
        assertEquals("PE", real().single().right)
        assertTrue(log(), PassedArmsHost.view.value.log.any { "09:20 NIFTY call pick (BB, score 0.910): no price, not taken" in it })
        // The call's price landing later changes nothing: that pick was let go.
        market(t920); tick(t920, seconds = 40)
        assertEquals(1, mine().size)
    }

    @Test fun aPickWhoseStrikeIsNotListedIsNotTakenAndTheNextPickGoes() {
        // BANKNIFTY's 1-ITM put is not on the list (a permanent miss, not a late price): said, final - it never holds the next pick back.
        PassedArmsHost.testAiScore = { listOf(AiSelArm.Pick("BB", "BANKNIFTY", 0, 4, -1, 0.95), AiSelArm.Pick("BB", "NIFTY", 0, 4, 1, 0.90)) }
        market(t920); tick(t920)
        assertEquals("NIFTY", real().single().index)
        assertTrue(log(), PassedArmsHost.view.value.log.any { "09:20 BANKNIFTY put pick (BB, score 0.950) not taken: refused: BANKNIFTY " in it && it.endsWith(" PE is not listed") })
    }

    @Test fun aScoringThatIsTooSlowOrFailsLetsTheBarGoAndNeverGuesses() {
        market(t920)
        // The scoring takes far longer than it is waited for: the bar is let go, said and logged; nothing is entered, then or later.
        PassedArmsHost.testAiScoreMs = 1_000L
        PassedArmsHost.testAiScore = { kotlinx.coroutines.delay(60_000L); emptyList() }
        tick(t920)
        assertTrue(mine().isEmpty())
        assertEquals("09:20: let go - its scoring took over 1 seconds: no entry", status("bar"))
        assertTrue(log(), PassedArmsHost.view.value.log.any { "bar: 09:20: let go - its scoring took over 1 seconds: no entry" in it })
        PassedArmsHost.testAiScore = null; PassedArmsHost.testAiScoreMs = null
        tick(t920, seconds = 40)
        assertTrue("the bar is decided", mine().isEmpty())
        // A scoring that fails outright: no entry on that bar, said - never a guess.
        PassedArmsHost.testAiScore = { throw IllegalStateException("boom") }
        market(t925); tick(t925)
        assertTrue(mine().isEmpty())
        assertEquals("09:25: could not be decided (IllegalStateException): no entry", status("bar"))
        // The next bar is scored as always.
        PassedArmsHost.testAiScore = null
        market(LocalTime.of(9, 30)); tick(LocalTime.of(9, 30))
        assertTrue(status("bar"), status("bar") == "09:30: no pick" || mine().isNotEmpty())
    }

    // ---- restart recovery with a live copy -----------------------------------------------------------------------------------------

    @Test fun afterARestartAnOpenOwnBookTradeWithALiveCopyIsRestoredAndItsExitStillSellsTheCopy() {
        zerodha()
        assertTrue(ArmLive.done(runBlocking { ArmLive.setLive(src, true, pinConfirmed = true, log = false) }))
        kite.requests.clear()
        market(t920); tick(t920)
        val p = real().single()
        assertTrue(p.copied)
        val ref = PassedArmsHost.mirrorRef(p)
        val live = ArmLive.view.value.open.single()
        assertEquals(ref, live.ref)
        // Never detached: Boss's paper reset or hand close sells it with its paper trade, and the confirm words say so.
        assertTrue(ArmLive.neverDetached(live))
        assertTrue(ArmLive.liveCopyWords(listOf(live)).orEmpty(), "sold at Zerodha with the paper trade" in ArmLive.liveCopyWords(listOf(live)).orEmpty())
        assertTrue(PassedArmsHost.awaitWrites(20_000L))
        // The app is killed and starts again: the own-book trade is read back from the arms' book with its live copy's reference, and
        // it is a held position at once (the watch runs this arm's exits first).
        AutomationSupport.reloadFromDisk(PassedArmsHost)
        val back = view().open.single { it.arm == src }
        assertTrue(back.own && back.copied)
        assertEquals("the same reference: its live copy still follows it", ref, PassedArmsHost.mirrorRef(back))
        assertTrue(PassedArmsHost.holding() && PassedArmsHost.realDue())
        // The live side's next look finds its paper trade open: the copy is kept (not sold, not detached).
        runBlocking { ArmLive.watch() }
        assertEquals(1, ArmLive.view.value.open.count { it.key == src && it.ref == ref })
        // Its paper target then sells the copy too.
        market(LocalTime.of(9, 27), call = { t -> if (t.isBefore(LocalTime.of(9, 25))) 100.0 else p.entry * 1.12 })
        manage(LocalTime.of(9, 27))
        assertEquals("target", closed().single().why)
        runBlocking { ArmLive.watch() }
        assertTrue("the live copy is sold with its own-book trade", kite.placed.any { it.form["transaction_type"] == "SELL" && it.form["order_type"] != "SL" } ||
            ArmLive.view.value.open.none { it.key == src })
    }

    @Test fun aPaperResetEndsItsOwnBookTradeAndSellsItsLiveCopyWithItAndAHandClosedRowNeverTouchesIt() {
        zerodha()
        assertTrue(ArmLive.done(runBlocking { ArmLive.setLive(src, true, pinConfirmed = true, log = false) }))
        kite.requests.clear()
        market(t920); tick(t920)
        val p = real().single()
        val live = ArmLive.view.value.open.single()
        // A paper row of that very option closed by hand (another arm's, or Boss's own) is not this arm's trade: its copy is not
        // among the copies that hand close speaks of, and nothing detaches it.
        assertEquals("its copy follows the own-book trade's contract", p.symbol, live.paperSymbol)
        assertTrue(ArmLive.liveCopiesOpen(p.symbol, live.product).none { it.key == src })
        assertTrue(ArmLive.detachPaperSymbol(p.symbol, "paper row closed by hand", live.product).none { it.key == src })
        // A paper reset speaks of it (its exit is its paper trade's: sold with it) ...
        assertTrue(ArmLive.liveCopiesOpen().any { it.key == src })
        assertTrue(ArmLive.detachAll("paper reset").none { it.key == src })
        // ... and ends it: the own-book trade is closed "paper_reset" at the last price seen, with the sandbox's charges, and its live
        // copy is sold with it - never left on its stop alone.
        kite.requests.clear()
        assertEquals(1, runBlocking { PassedArmsHost.paperReset() })
        val done = closed().single()
        assertEquals(PassedArmsHost.PAPER_RESET, done.why); assertTrue(done.own); assertTrue(done.charges > 0)
        assertTrue(real().isEmpty())
        runBlocking { ArmLive.watch() }
        assertTrue("the live copy is sold with its own-book trade", kite.placed.any { it.form["transaction_type"] == "SELL" && it.form["order_type"] != "SL" } ||
            ArmLive.view.value.open.none { it.key == src })
        // Nothing open: a second reset closes nothing. Another arm's trades are never touched by it.
        assertEquals(0, runBlocking { PassedArmsHost.paperReset() })
    }

    // ---- the second review's fixes (11 Dec 2026) -----------------------------------------------------------------------------------

    @Test fun switchedOffWhileAPickIsBeingDecidedItIsAWouldBeTradeOnlyAndNothingIsSentLive() {
        zerodha()
        assertTrue(ArmLive.done(runBlocking { ArmLive.setLive(src, true, pinConfirmed = true, log = false) }))
        kite.requests.clear()
        val heard = java.util.Collections.synchronizedList(ArrayList<String>())
        ArmLive.testHeard = heard
        // The turn began with the arm on; while its pick is scored and priced Boss (or its forward bar) switches it off: the switch is
        // read again in the book itself right before the entry is written - a would-be trade only, and the live side is never asked.
        PassedArmsHost.testBeforeAiEntry = { runBlocking { PassedArmsHost.setArmed(src, false, log = false) } }
        market(t920); tick(t920)
        val wb = mine().single()
        assertEquals(PassedArmsHost.SHADOW_OFF, wb.shadow)
        assertFalse(wb.own || wb.real || wb.copied)
        assertTrue("nothing at Zerodha", kite.placed.isEmpty())
        assertTrue("$heard", heard.none { src in it })
        assertTrue(log(), PassedArmsHost.view.value.log.any { "${AiSelArm.LABEL} would-be ${wb.symbol} 65 @" in it && "switched off meanwhile" in it })
        assertFalse(log(), PassedArmsHost.view.value.log.any { "${AiSelArm.LABEL} bought " in it })
    }

    @Test fun theEntryMinutesCandleNeverStopsOrTargetsItTheNextMinutesDoes() {
        fun candles(until: LocalTime, spike: LocalTime, high: Double, low: Double) {
            val out = ArrayList<FakeUpstox.Candle>()
            var t = LocalTime.of(9, 15)
            while (t.isBefore(until)) { out += if (t == spike) FakeUpstox.Candle(t, 100.0, high, low, 100.0) else FakeUpstox.Candle(t, 100.0, 101.0, 99.0, 100.0); t = t.plusMinutes(1) }
            upstox.minutes[ce] = out
        }
        market(t920); tick(t920)
        val p = real().single()
        assertEquals("filled 20 seconds into its entry minute", 20, p.entryTime.second)
        // The 09:20 candle printed +12% and -16% - before the fill, for all anyone knows: neither is this trade's. The price now is 100.
        market(LocalTime.of(9, 23)); candles(LocalTime.of(9, 23), LocalTime.of(9, 20), 112.0, 84.0)
        manage(LocalTime.of(9, 23))
        assertEquals("the entry minute's candle sells nothing", 1, real().size)
        assertTrue(closed().isEmpty())
        // The next minute's candle counts as ever: a high at +12% in 09:21 sells it at its target.
        market(LocalTime.of(9, 24)); candles(LocalTime.of(9, 24), LocalTime.of(9, 21), p.entry * 1.12, 99.0)
        manage(LocalTime.of(9, 24))
        assertEquals("target", closed().single().why)
    }

    @Test fun rightAfterAStartWithTheLiveBookNotReadItsTradeHasNoLiveCopyAndSaysSo() {
        zerodha()
        assertTrue(ArmLive.done(runBlocking { ArmLive.setLive(src, true, pinConfirmed = true, log = false) }))
        // A start: the live book is not read yet (its switch is unknown).
        ArmLive.wipe()
        kite.requests.clear()
        market(t920); tick(t920)
        val p = real().single()
        assertFalse("no live copy for this trade", p.copied)
        assertTrue(log(), PassedArmsHost.view.value.log.any { "${AiSelArm.LABEL} ${p.symbol}: live copy not asked: live book not read yet" in it })
        assertTrue(kite.placed.isEmpty())
        // The live book read afterwards: nothing is asked later for that trade.
        runBlocking { ArmLive.refresh(); ArmLive.watch() }
        manage(LocalTime.of(9, 21))
        assertTrue(kite.placed.isEmpty())
        assertTrue(ArmLive.view.value.open.none { it.key == src })
    }

    @Test fun aPaperResetThatCannotCloseItsTradeSaysSoAndTheNextExitsLookClosesItAndSellsTheCopy() {
        zerodha()
        assertTrue(ArmLive.done(runBlocking { ArmLive.setLive(src, true, pinConfirmed = true, log = false) }))
        kite.requests.clear()
        market(t920); tick(t920)
        assertTrue(real().single().copied)
        PassedArmsHost.testResetFail = true
        try {
            assertEquals("could not be done just now: said to the caller", -1, runBlocking { PassedArmsHost.paperReset() })
        } finally { PassedArmsHost.testResetFail = false }
        assertEquals("still open", 1, real().size)
        // The next exits look (the minute lane) finishes it: closed "paper_reset", said, and its live copy sold with it.
        kite.requests.clear()
        market(LocalTime.of(9, 21)); manage(LocalTime.of(9, 21))
        assertEquals(PassedArmsHost.PAPER_RESET, closed().single().why)
        assertTrue(log(), PassedArmsHost.view.value.log.any { "closed after the paper reset, on this look" in it })
        runBlocking { ArmLive.watch() }
        assertTrue("the live copy is sold with it", kite.placed.any { it.form["transaction_type"] == "SELL" && it.form["order_type"] != "SL" } ||
            ArmLive.view.value.open.none { it.key == src })
        // Paid once: a later look closes nothing more.
        manage(LocalTime.of(9, 22))
        assertEquals(1, closed().count { it.why == PassedArmsHost.PAPER_RESET })
    }

    @Test fun itsTurnNeverWritesBackAnotherArmsStatusLine() {
        // R51 has a status line when the AI arm's turn begins; another pass ends that line while the turn is in flight.
        val key = "${DonchianArm.SOURCE}|a-line"
        runBlocking { PassedArmsHost.statusForTest(key, "a line of R51's") }
        assertEquals("a line of R51's", view().status[key])
        PassedArmsHost.testBeforeAiEntry = { runBlocking { PassedArmsHost.statusForTest(key, null) } }
        market(t920); tick(t920)
        assertEquals("its own turn went on", 1, real().size)
        assertTrue("its own lines are written", status("NIFTY").startsWith("bought ") && status("inputs").startsWith("ready: "))
        assertNull("the line another pass ended is not written back from the turn's copy", view().status[key])
    }
}
