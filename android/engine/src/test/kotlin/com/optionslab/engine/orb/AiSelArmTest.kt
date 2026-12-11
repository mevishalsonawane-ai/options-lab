package com.optionslab.engine.orb

import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.time.DayOfWeek
import java.time.LocalDate
import java.time.LocalTime
import java.util.zip.GZIPInputStream
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * "AI picks, small target (R250)" ([AiSelArm], 11 Dec 2026): the arm's own rules, apart from the three pieces already held to the
 * research ([AiSelModel], [AiSelLib], [AiSelInputs]):
 *  - which bar decides when, and the 60 seconds a pick may be bought in (a late pick is never taken);
 *  - the picks: the proposals of the deciding bar the model takes, never a Donchian one, best score first; on the research's own
 *    fixture sessions the whole decision ([AiSelArm.decide]) is the frame's picks;
 *  - at most 3 entries a day and one open trade per index;
 *  - its exits: -15%, +10%, 30 minutes, 15:15, walked by the research engine's own walk;
 *  - the checks that keep a feed gap from being read as a known value: the 20 earlier sessions (short, a day missing, a session not
 *    whole, a special session, a holiday), today's minutes (unread, a gap, a late minute) and India VIX;
 *  - NSE's participant file, on a real file (10 Dec 2026) against the research's own numbers, and every way it can be odd;
 *  - and that no rule made for another arm (R51 / R72's exits and exemptions) covers this arm's source.
 */
class AiSelArmTest {
    private val nan = Double.NaN
    private val day = LocalDate.of(2026, 12, 11)          // a Friday

    // ---- a small model: p from a split on one input, ev from a split on another ---------------------------------------------

    /**
     * A blend of one classifier and one regressor, each one tree with one split (no sigmoid: p is the leaf itself): p = [pLeft] when
     * input [pOn] <= [pSplit], else [pRight]; ev likewise from [evOn]. Both score tables are 0, 1, 2, 3, so a leaf of 3 is at the top
     * (1.0), 1 in the middle (0.5), -1 under all (0).
     */
    private fun model(features: List<String>, threshold: Double, pOn: String, pSplit: Double, pLeft: Double, pRight: Double,
                      evOn: String, evSplit: Double, evLeft: Double, evRight: Double): AiSelModel.Model {
        val table = doubleArrayOf(0.0, 1.0, 2.0, 3.0)
        // root[2] feature[2] left[2] right[2] (int32), flags[2] (u8), then on a multiple of 8: split[2] leaf[4] pa[4] ea[4] (float64)
        val bytes = ByteBuffer.allocate(34 + 6 + 14 * 8).order(ByteOrder.LITTLE_ENDIAN)
        for (v in intArrayOf(0, 1, features.indexOf(pOn), features.indexOf(evOn), 0.inv(), 2.inv(), 1.inv(), 3.inv())) bytes.putInt(v)
        bytes.put(0).put(0)
        bytes.position(40)
        for (v in doubleArrayOf(pSplit, evSplit, pLeft, pRight, evLeft, evRight) + table + table) bytes.putDouble(v)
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

    /** NIFTY (und_id 0) scores p at the top, the others in the middle; a call (side_f 1) scores ev at the top, a put in the middle. */
    private fun niftyAndCalls(features: List<String> = listOf("und_id", "side_f"), threshold: Double = 0.75) =
        model(features, threshold, "und_id", 0.5, 3.0, 1.0, "side_f", 0.0, 1.0, 3.0)

    private fun prop(strat: String, und: String, b: Int, side: Int) =
        AiSelInputs.Proposal(strat, und, b, 5 * b + 4, side, doubleArrayOf(AiSelInputs.UNDS.indexOf(und).toDouble(), side.toDouble()))

    // ---- what it is ------------------------------------------------------------------------------------------------------------

    @Test fun itIsItsOwnArmAndNoOtherArmsRuleCoversIt() {
        assertEquals("r250_ai_small", AiSelArm.SOURCE)
        assertEquals("AI picks, small target (R250)", AiSelArm.LABEL)
        assertEquals(listOf("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX"), AiSelArm.UNDERLYINGS)
        assertEquals(1, AiSelArm.MONEY); assertEquals(1, AiSelArm.LOTS); assertEquals(3, AiSelArm.MAX_DAY); assertEquals(60L, AiSelArm.FILL_SECONDS)
        assertEquals(setOf("DON20", "BREADTH"), AiSelArm.NEVER)
        // The rules that tell arms apart by source (Boss's exit rule V4 / V5, R51 V3, the R72 combo, R52's step lock) never name it.
        assertFalse(StepTrail.covers(AiSelArm.SOURCE)); assertFalse(AiSelArm.SOURCE in StepTrail.SOURCES)
        assertFalse(R51V3.covers(AiSelArm.SOURCE)); assertFalse(R72Combo.covers(AiSelArm.SOURCE)); assertFalse(R52StepLock.covers(AiSelArm.SOURCE))
        for (other in listOf(DonchianArm.SOURCE, BreadthDonchianArm.SOURCE, OovArm.SOURCE, Solo2.SOURCE)) assertTrue(other != AiSelArm.SOURCE)
        // Its words say what it is, its record, that it is a paper / forward test, and how it goes live.
        assertTrue("14 simple setups" in AiSelArm.WHAT && "+10%" in AiSelArm.WHAT && "at most 3 a day" in AiSelArm.WHAT)
        assertTrue("732 trades" in AiSelArm.RECORD && "64.2% won" in AiSelArm.RECORD && "one minute late" in AiSelArm.RECORD && "2025-26" in AiSelArm.RECORD)
        // 11 Dec 2026 (second review): the record says its two open points too.
        assertTrue(AiSelArm.RECORD.endsWith("; with the participant file missing every day 2021 turns negative; no forward test has run yet"))
        assertTrue("ordered within 60 seconds of the bar's close" in AiSelArm.RULES && "ordered within 60 seconds of the bar's close (never sent in the last 5 of them)" in AiSelArm.LIVE_WORDS)
        assertEquals(5L, AiSelArm.LIVE_SEND_MARGIN_SECONDS)
        assertTrue("paper / forward test" in AiSelArm.PASSED && "its own Trade live switch" in AiSelArm.PASSED)
        assertTrue("starts off" in AiSelArm.LIVE_WORDS && "PIN" in AiSelArm.LIVE_WORDS)
        assertTrue("never bought" in AiSelArm.RULES && "60 seconds" in AiSelArm.RULES)
        // 11 Dec 2026 (the safety review): its paper trades are in its own book, and an index's own expiry day has no entry - both said.
        assertEquals("its own paper book - not in the paper account's P&L", AiSelArm.OWN_BOOK)
        assertTrue(AiSelArm.RULES.endsWith(AiSelArm.OWN_BOOK) && "no entry on an index's own expiry day" in AiSelArm.RULES && "15:05" !in AiSelArm.RULES)
        assertEquals("expiry day, never researched on the app's contract", AiSelArm.EXPIRY_DAY)
        assertTrue("5-minute bars" in AiSelArm.SIGNAL)
        assertEquals(mapOf("ev_budget" to 0.0, "ev_rbi" to 0.0, "ev_fomc_overnight" to 0.0), AiSelArm.EVENTS)
    }

    // ---- the bar and its 60 seconds -------------------------------------------------------------------------------------------

    @Test fun eachFiveMinuteBarFrom0920To1445DecidesAtItsClose() {
        assertNull(AiSelArm.dmAt(LocalTime.of(9, 0)), "before the open")
        assertNull(AiSelArm.dmAt(LocalTime.of(9, 19, 59)), "the first bar has not closed")
        assertEquals(4, AiSelArm.dmAt(LocalTime.of(9, 20)))
        assertEquals(4, AiSelArm.dmAt(LocalTime.of(9, 24, 59)))
        assertEquals(9, AiSelArm.dmAt(LocalTime.of(9, 25)))
        assertEquals(329, AiSelArm.dmAt(LocalTime.of(14, 45)))
        assertEquals(329, AiSelArm.dmAt(LocalTime.of(14, 49, 59)))
        assertNull(AiSelArm.dmAt(LocalTime.of(14, 50)), "the 14:45 bar never decides")
        assertNull(AiSelArm.dmAt(LocalTime.of(15, 20)))
        assertEquals(AiSelArm.FIRST_DM, AiSelArm.dmAt(LocalTime.of(9, 20))); assertEquals(AiSelArm.LAST_DM, AiSelArm.dmAt(LocalTime.of(14, 45)))
        // Every deciding minute is a bar's last (dm = 5b + 4), as the frame's proposals.
        var t = LocalTime.of(9, 20)
        while (t.isBefore(LocalTime.of(14, 50))) { val dm = AiSelArm.dmAt(t)!!; assertEquals(4, dm % 5); assertTrue(dm in 4..329); t = t.plusMinutes(1) }
        assertEquals(day.atTime(9, 20), AiSelArm.closeOf(day, 4))
        assertEquals(day.atTime(14, 45), AiSelArm.closeOf(day, 329))
        assertEquals(day.atTime(9, 21), AiSelArm.windowEnd(day, 4))
    }

    @Test fun aPickIsBoughtOnlyWithinSixtySecondsOfItsBarsClose() {
        assertFalse(AiSelArm.mayFill(day, 4, day.atTime(9, 19, 59)), "not before the bar has closed")
        assertTrue(AiSelArm.mayFill(day, 4, day.atTime(9, 20, 0)))
        assertTrue(AiSelArm.mayFill(day, 4, day.atTime(9, 20, 59)))
        assertFalse(AiSelArm.mayFill(day, 4, day.atTime(9, 21, 0)), "a minute late: let go")
        assertFalse(AiSelArm.mayFill(day, 4, day.plusDays(1).atTime(9, 20, 30)), "never another day")
        assertTrue(AiSelArm.mayFill(day, 329, day.atTime(14, 45, 30)))
    }

    // ---- the picks -------------------------------------------------------------------------------------------------------------

    @Test fun thePicksAreTheDecidingBarsTakenProposalsBestFirstAndNeverADonchianOne() {
        val m = niftyAndCalls()
        val frame = listOf(
            prop("DON20", "NIFTY", 3, 1),          // the model would take it (1.0), but a Donchian proposal is never bought
            prop("BREADTH", "NIFTY", 3, 1),
            prop("EMA", "BANKNIFTY", 3, 1),        // 0.75: taken
            prop("RSI", "BANKNIFTY", 3, -1),       // 0.50: under the threshold
            prop("BB", "NIFTY", 3, -1),            // 0.75: taken
            prop("PDHL", "NIFTY", 3, 1),           // 1.00: the best
            prop("ST", "NIFTY", 2, 1),             // an earlier bar: not this decision's
            prop("ORB15", "SENSEX", 4, 1))         // a later bar
        val picks = AiSelArm.picks(m, frame, 19)
        assertEquals(listOf("PDHL NIFTY 1", "EMA BANKNIFTY 1", "BB NIFTY -1"), picks.map { "${it.strat} ${it.und} ${it.side}" },
            "best first; equal scores in the frame's order")
        assertEquals(listOf(1.0, 0.75, 0.75), picks.map { it.score })
        assertTrue(picks.all { it.dm == 19 && it.b == 3 })
        assertEquals(listOf("CE", "CE", "PE"), picks.map { it.right })
        // Each pick is exactly what the model takes.
        for (p in frame.filter { it.dm == 19 && it.strat !in AiSelArm.NEVER })
            assertEquals(m.takes(p.x), picks.any { it.strat == p.strat && it.und == p.und && it.side == p.side }, p.strat)
        // No proposal of the bar, or none taken: no pick.
        assertEquals(emptyList(), AiSelArm.picks(m, frame, 44))
        assertEquals(emptyList(), AiSelArm.picks(niftyAndCalls(threshold = 1.5), frame, 19))
        assertEquals(emptyList(), AiSelArm.picks(m, emptyList(), 19))
    }

    @Test fun aScoreThatIsNoNumberIsNeverAPick() {
        // An input that is no number goes left at a split of 0.5 (read as 0), so it still scores; only a NaN score is never taken.
        val m = niftyAndCalls()
        val blank = AiSelInputs.Proposal("EMA", "NIFTY", 3, 19, 1, doubleArrayOf(nan, nan))
        assertEquals(listOf(m.score(blank.x)), AiSelArm.picks(m, listOf(blank), 19).map { it.score })
        assertTrue(m.scoreOf(nan, 1.0).isNaN()); assertFalse(m.scoreOf(nan, 1.0) >= m.threshold)
    }

    @Test fun theStrikeIsOneInTheMoneyOfTheBarsCloseAndTheExpiryTheNearest() {
        // NIFTY 25,180 -> ATM 25,200: the call a step below, the put a step above (as R51 Donchian 20's choice).
        assertEquals(25_150, AiSelArm.strike("NIFTY", 1, 25_180.0))
        assertEquals(25_250, AiSelArm.strike("NIFTY", -1, 25_180.0))
        assertEquals(PassedArms.itmStrike("SENSEX", 1, 82_040.0, 1), AiSelArm.strike("SENSEX", 1, 82_040.0))
        assertEquals(12_975, AiSelArm.strike("MIDCPNIFTY", 1, 13_004.0))
        // The nearest expiry after today, R51 Donchian 20's own choice: never the contract expiring today. (On the index's own expiry
        // day the arm takes no entry at all - the host keeps the pick as a would-be trade: [AiSelArm.EXPIRY_DAY].)
        val listed = listOf(day.plusDays(7), day, day.minusDays(7), day.plusDays(14))
        assertEquals(day.plusDays(7), AiSelArm.expiry(day, listed))
        assertEquals(OrbRules.expiryAfter(day, listed), AiSelArm.expiry(day, listed))
        assertEquals(day.plusDays(7), AiSelArm.expiry(day.plusDays(1), listed))
        assertEquals(day.plusDays(14), AiSelArm.expiry(day.plusDays(7), listed))
        assertNull(AiSelArm.expiry(day.plusDays(14), listed))
        assertNull(AiSelArm.expiry(day, emptyList()))
        assertTrue(AiSelArm.expiryDay(day, listed)); assertTrue(AiSelArm.expiryDay(day.plusDays(7), listed))
        assertFalse(AiSelArm.expiryDay(day.plusDays(1), listed)); assertFalse(AiSelArm.expiryDay(day, emptyList()))
    }

    @Test fun atMostThreeEntriesADayAndOneOpenTradePerIndex() {
        assertNull(AiSelArm.mayTake("NIFTY", emptySet(), 0))
        assertNull(AiSelArm.mayTake("NIFTY", setOf("BANKNIFTY", "SENSEX"), 2))
        assertEquals("its earlier trade on NIFTY is still open (one open trade per index)", AiSelArm.mayTake("NIFTY", setOf("NIFTY"), 1))
        assertEquals("3 entries today already", AiSelArm.mayTake("NIFTY", emptySet(), 3))
        assertEquals("3 entries today already", AiSelArm.mayTake("NIFTY", setOf("NIFTY"), 4))
    }

    // ---- the whole decision on the research's own sessions --------------------------------------------------------------------

    @Suppress("UNCHECKED_CAST")
    private class Fx(day: String) {
        val f = MiniJson.parse(GZIPInputStream(AiSelArmTest::class.java.getResourceAsStream("/aisel/frame_$day.json.gz")!!).bufferedReader().readText()) as Map<String, Any?>
        val date: LocalDate = LocalDate.parse(day)
        val cols = f["cols"] as List<String>
        private fun arr(x: Any?) = (x as List<*>).map { (it as Double?) ?: Double.NaN }.toDoubleArray()
        val bars: Map<String, List<PassedArms.DayBars>> = (f["unds"] as List<String>).associateWith { u ->
            val b = (f["bars"] as Map<String, Any?>)[u] as Map<String, Any?>
            val days = b["days"] as List<String>
            days.indices.map { i -> PassedArms.DayBars(LocalDate.parse(days[i]), arr((b["o"] as List<*>)[i]), arr((b["h"] as List<*>)[i]),
                arr((b["l"] as List<*>)[i]), arr((b["c"] as List<*>)[i])) }
        }
        private fun doubles(k: String) = (f[k] as Map<String, Any?>).mapValues { (it.value as Double?) ?: Double.NaN }
        fun dayIn(upto: Int) = AiSelInputs.DayIn(date, bars, arr(f["vix"]), (f["vixPrev"] as Double?) ?: Double.NaN, doubles("part"), doubles("dte"),
            doubles("events"), upto)
    }

    @Test fun onARealSessionTheDecisionIsTheFramesPicksOfThatBarAndReadsNothingLater() {
        val fx = Fx("2026-11-03")
        val m = niftyAndCalls(fx.cols)
        var picked = 0; var bars = 0; var donchian = 0
        for (dm in listOf(4, 9, 19, 44, 104, 199, 329)) {
            val d = fx.dayIn(dm)
            val frame = AiSelInputs.frame(d, m.features) { _, o, h, l, c -> AiSelLib.library(o, h, l, c) }
            val picks = AiSelArm.decide(d, m)
            val want = frame.filter { it.dm == dm && it.strat !in AiSelArm.NEVER && m.takes(it.x) }
            assertEquals(want.map { "${it.strat} ${it.und} ${it.side}" }.toSet(), picks.map { "${it.strat} ${it.und} ${it.side}" }.toSet(), "upto $dm")
            assertEquals(picks.map { it.score }.sortedDescending(), picks.map { it.score }, "best first")
            assertTrue(picks.all { it.dm == dm && it.strat !in AiSelArm.NEVER && it.score >= m.threshold })
            // NIFTY's calls score 1.0, its puts and the others' calls 0.75, the others' puts 0.5 (never picked).
            assertTrue(picks.all { it.und == "NIFTY" || it.side > 0 })
            donchian += frame.count { it.dm == dm && it.strat in AiSelArm.NEVER }
            picked += picks.size; bars++
        }
        assertTrue(picked > 0, "$picked picks over $bars bars")
        assertTrue(donchian > 0, "the fixture has Donchian proposals at these bars, none of them picked")
        // The bar's decision never reads a later minute: the whole day's frame gives the same picks for that bar.
        val whole = AiSelInputs.frame(fx.dayIn(374), m.features) { _, o, h, l, c -> AiSelLib.library(o, h, l, c) }
        for (dm in listOf(19, 104)) assertEquals(AiSelArm.picks(m, whole, dm), AiSelArm.decide(fx.dayIn(dm), m), "upto $dm")
    }

    @Test fun aModelAskingForAnOptionChainInputCannotRunOnThePhone() {
        val fx = Fx("2026-11-03")
        assertEquals(emptyList(), AiSelArm.cannotCompute(fx.cols), "the 172 phone inputs")
        assertEquals(listOf("atm_iv", "nope"), AiSelArm.cannotCompute(listOf("r5", "atm_iv", "und_id", "nope", "s_tl", "ma_hull14", "s_os_lrsi")))
        assertTrue(AiSelInputs.computes("confluence")); assertFalse(AiSelInputs.computes("vix_pct1y")); assertFalse(AiSelInputs.computes("s_os_kurt20"))
        // The frame itself refuses such a column: the decision throws, it never guesses a blank.
        val m = niftyAndCalls(listOf("und_id", "side_f", "atm_iv"))
        assertEquals(listOf("atm_iv"), AiSelArm.cannotCompute(m.features))
        assertFailsWith<IllegalArgumentException> { AiSelArm.decide(fx.dayIn(19), m) }
        // The model the app ships (11 Dec 2026: R250's frozen phone row, 172 inputs): the phone computes every one of them, in the
        // research's own order - so the shipped arm can decide. (A model asking for a chain input would name it here.)
        val shipped = java.io.File(System.getProperty("olx.assets"), AiSelModel.ASSET_META).readText()
        @Suppress("UNCHECKED_CAST") val features = (MiniJson.parse(shipped) as Map<String, Any?>)["features"] as List<String>
        assertEquals(emptyList(), AiSelArm.cannotCompute(features), "the shipped model asks only for inputs the phone computes")
        assertEquals(fx.cols, features, "the shipped model's inputs are the research's 172, in its order")
    }

    // ---- the exits (the research engine's own walk) -----------------------------------------------------------------------------

    private fun bar(t: LocalTime, o: Double, h: Double, l: Double, c: Double) = Bar(day.atTime(t), o, h, l, c)
    private fun flat(from: LocalTime, n: Int, px: Double) = (0 until n).map { bar(from.plusMinutes(it.toLong()), px, px + 0.5, px - 0.5, px) }

    @Test fun theExitsAreMinusFifteenPlusTenThirtyMinutesAndTheSquareOff() {
        val x = AiSelArm.EXITS
        assertEquals(0.15, x.stop); assertEquals(0.10, x.target); assertEquals(30, x.tmaxMinutes); assertEquals(LocalTime.of(15, 15), x.squareOff)
        assertTrue(x.steps.isEmpty()); assertNull(x.noProgress); assertNull(x.stepTrail); assertNull(x.rsLock)
        assertEquals(85.0, PassedArms.stopLevel(100.0, x)!!, 1e-9); assertEquals(110.0, PassedArms.targetLevel(100.0, x)!!, 1e-9)
        val entry = day.atTime(10, 0)
        // The stop: a minute's low at -15% sells at the stop's level.
        val stopped = PassedArms.exitOnBars(100.0, entry, flat(LocalTime.of(10, 0), 3, 100.0) + bar(LocalTime.of(10, 3), 99.0, 99.0, 84.0, 86.0), null, day.atTime(10, 5), x)
        assertEquals(PassedArms.ExitKind.STOP, stopped.exit!!.kind); assertEquals(85.0, stopped.exit!!.price, 1e-9)
        // The target: a minute's high at +10% sells at the target.
        val won = PassedArms.exitOnBars(100.0, entry, flat(LocalTime.of(10, 0), 3, 100.0) + bar(LocalTime.of(10, 3), 101.0, 111.0, 100.0, 109.0), null, day.atTime(10, 5), x)
        assertEquals(PassedArms.ExitKind.TARGET, won.exit!!.kind); assertEquals(110.0, won.exit!!.price, 1e-9)
        // Neither: out at the close of its 30th minute, never held to a lock (it has none).
        val timed = PassedArms.exitOnBars(100.0, entry, flat(LocalTime.of(10, 0), 40, 104.0), null, day.atTime(10, 45), x)
        assertEquals(PassedArms.ExitKind.TIME, timed.exit!!.kind); assertEquals(day.atTime(10, 30), timed.exit!!.at); assertNull(timed.lock)
        // Still inside its 30 minutes, the price now alone: held between the levels, sold at either.
        assertNull(PassedArms.exitOnBars(100.0, entry, emptyList(), 104.0, day.atTime(10, 10), x).exit)
        assertEquals(PassedArms.ExitKind.TARGET, PassedArms.exitOnBars(100.0, entry, emptyList(), 110.0, day.atTime(10, 10), x).exit!!.kind)
        assertEquals(PassedArms.ExitKind.STOP, PassedArms.exitOnBars(100.0, entry, emptyList(), 85.0, day.atTime(10, 10), x).exit!!.kind)
        // The last entry (14:46 at the latest) is out by the square-off, 15:15.
        val late = day.atTime(14, 50)
        assertEquals(PassedArms.ExitKind.SQUARE_OFF, PassedArms.exitOnBars(100.0, late, emptyList(), 104.0, day.atTime(15, 15), x).exit!!.kind)
        assertNull(PassedArms.exitOnBars(100.0, late, emptyList(), 104.0, day.atTime(15, 6), x).exit)
    }

    @Test fun theEntryMinutesCandleNeverJudgesAStopOrATargetOnlyPricesAfterTheFillDo() {
        val x = AiSelArm.EXITS
        val fill = day.atTime(10, 0, 20)
        val entry = day.atTime(10, 0)
        // The entry minute's candle printed +11% (or -16%) - before the fill, for all the walk knows: neither is this trade's.
        val spike = bar(LocalTime.of(10, 0), 100.0, 111.0, 99.0, 100.0)
        val dip = bar(LocalTime.of(10, 0), 100.0, 101.0, 84.0, 100.0)
        val calm = bar(LocalTime.of(10, 1), 100.0, 101.0, 99.0, 100.0)
        assertEquals(PassedArms.ExitKind.TARGET, PassedArms.exitOnBars(100.0, entry, listOf(spike, calm), 100.0, day.atTime(10, 2, 5), x).exit!!.kind,
            "the walk on the raw candles would have booked it: that is the false exit")
        assertEquals(PassedArms.ExitKind.STOP, PassedArms.exitOnBars(100.0, entry, listOf(dip, calm), 100.0, day.atTime(10, 2, 5), x).exit!!.kind)
        assertEquals(listOf(calm), AiSelArm.walkBars(listOf(spike, calm), fill))
        assertNull(PassedArms.exitOnBars(100.0, entry, AiSelArm.walkBars(listOf(spike, calm), fill), 100.0, day.atTime(10, 2, 5), x).exit)
        assertNull(PassedArms.exitOnBars(100.0, entry, AiSelArm.walkBars(listOf(dip, calm), fill), 100.0, day.atTime(10, 2, 5), x).exit)
        // Inside the entry minute a price seen after the fill does judge: +10% sells at the target, -15% at the stop.
        assertEquals(PassedArms.ExitKind.TARGET, PassedArms.exitOnBars(100.0, entry, AiSelArm.walkBars(emptyList(), fill), 110.0, day.atTime(10, 0, 40), x).exit!!.kind)
        assertEquals(PassedArms.ExitKind.STOP, PassedArms.exitOnBars(100.0, entry, AiSelArm.walkBars(emptyList(), fill), 85.0, day.atTime(10, 0, 40), x).exit!!.kind)
        assertNull(PassedArms.exitOnBars(100.0, entry, AiSelArm.walkBars(emptyList(), fill), 104.0, day.atTime(10, 0, 40), x).exit)
        // From the next minute on, the candles as ever: a high at +10% there sells at the target.
        val next = bar(LocalTime.of(10, 1), 100.0, 111.0, 99.0, 105.0)
        val won = PassedArms.exitOnBars(100.0, entry, AiSelArm.walkBars(listOf(spike, next), fill), 105.0, day.atTime(10, 2, 5), x).exit!!
        assertEquals(PassedArms.ExitKind.TARGET, won.kind); assertEquals(day.atTime(10, 1), won.at)
        // A fill in the minute's first second: that minute's candle is all after the fill, so it judges.
        assertEquals(listOf(spike, calm), AiSelArm.walkBars(listOf(spike, calm), entry))
        // The 30 minutes still count from the fill's minute, whatever was left out.
        val timed = PassedArms.exitOnBars(100.0, entry, AiSelArm.walkBars(listOf(spike) + flat(LocalTime.of(10, 1), 40, 104.0), fill), null, day.atTime(10, 45), x).exit!!
        assertEquals(PassedArms.ExitKind.TIME, timed.kind); assertEquals(day.atTime(10, 30), timed.at)
    }

    // ---- the 20 earlier sessions --------------------------------------------------------------------------------------------------

    private val holiday = LocalDate.of(2026, 11, 24)
    private val trading: (LocalDate) -> Boolean = { it.dayOfWeek != DayOfWeek.SATURDAY && it.dayOfWeek != DayOfWeek.SUNDAY && it != holiday }

    private fun session(d: LocalDate, px: Double = 100.0, minutes: (Int) -> Boolean = { true }): PassedArms.DayBars {
        fun a(v: Double) = DoubleArray(PassedArms.Session.N) { if (minutes(it)) v else nan }
        return PassedArms.DayBars(d, a(px), a(px + 1), a(px - 1), a(px))
    }

    /** The [n] trading sessions before [today], oldest first. */
    private fun before(today: LocalDate, n: Int): List<LocalDate> {
        val out = ArrayList<LocalDate>()
        var d = today.minusDays(1)
        while (out.size < n) { if (trading(d)) out += d; d = d.minusDays(1) }
        return out.reversed()
    }

    @Test fun theTwentySessionsImmediatelyBeforeTodayMustBeInAndWhole() {
        val days = before(day, 22)
        assertTrue(holiday !in days && days.none { it.dayOfWeek == DayOfWeek.SATURDAY })
        val all = days.map { session(it) }
        assertNull(AiSelArm.historyWhy("NIFTY", all, day, trading), "22 whole sessions, a weekend and a holiday between them")
        assertNull(AiSelArm.historyWhy("NIFTY", all.takeLast(20).shuffled(java.util.Random(1)), day, trading), "exactly 20, in any order")
        assertEquals(days.takeLast(20), AiSelArm.earlier(all.shuffled(java.util.Random(2)), day).map { it.date }, "the last 20, oldest first")
        // Too few: a short history, an empty one, sessions with no bar, today's own never counted.
        assertEquals("NIFTY: only 19 of the 20 earlier sessions are in", AiSelArm.historyWhy("NIFTY", all.takeLast(19), day, trading))
        assertEquals("NIFTY: only 0 of the 20 earlier sessions are in", AiSelArm.historyWhy("NIFTY", emptyList(), day, trading))
        assertEquals("SENSEX: only 19 of the 20 earlier sessions are in",
            AiSelArm.historyWhy("SENSEX", all.takeLast(19) + session(day) + session(days[0]) { false }, day, trading))
        // Stale: yesterday not in yet (the 20 before it are): never read as the 20 before today.
        assertEquals("NIFTY: the session of ${days.last()} is missing", AiSelArm.historyWhy("NIFTY", all.dropLast(1), day, trading))
        // A day missing in the middle.
        val gap = days[days.size - 7]
        assertEquals("NIFTY: the session of $gap is missing", AiSelArm.historyWhy("NIFTY", all.filter { it.date != gap }, day, trading))
        // A session read in part: one 5-minute bar with no minute at all; a bar with only some of its minutes still is one.
        val part = all.map { if (it.date == days[days.size - 3]) session(it.date) { r -> r !in 100..104 } else it }
        assertEquals("NIFTY: the session of ${days[days.size - 3]} lacks 1 of its 75 five-minute bars", AiSelArm.historyWhy("NIFTY", part, day, trading))
        val thin = all.map { if (it.date == days[days.size - 3]) session(it.date) { r -> r % 5 == 2 } else it }
        assertNull(AiSelArm.historyWhy("NIFTY", thin, day, trading))
        val cut = all.map { if (it.date == days.last()) session(it.date) { r -> r < 300 } else it }
        assertEquals("NIFTY: the session of ${days.last()} lacks 15 of its 75 five-minute bars", AiSelArm.historyWhy("NIFTY", cut, day, trading))
    }

    @Test fun aSpecialSessionOnAHolidayIsTakenAsItIsAndAHolidayIsNeverMissed() {
        val days = before(day, 20)
        val all = days.map { session(it) }
        // The holiday has no session: nothing is missing (the calendar says so).
        assertTrue(days.first().isBefore(holiday) && days.last().isAfter(holiday))
        assertNull(AiSelArm.historyWhy("NIFTY", all, day, trading))
        // A one-hour special session on the holiday (Diwali's): it is one of the 20, as the research's series has it, and its length is not judged.
        val special = (all + session(holiday) { it in 255..314 }).sortedBy { it.date }
        assertNull(AiSelArm.historyWhy("NIFTY", special, day, trading))
        assertTrue(holiday in AiSelArm.earlier(special, day).map { it.date })
        assertEquals(20, AiSelArm.earlier(special, day).size)
        // The same short session on a trading day is a session read in part.
        val short = all.map { if (it.date == days[10]) session(it.date) { r -> r in 255..314 } else it }
        assertEquals("NIFTY: the session of ${days[10]} lacks 63 of its 75 five-minute bars", AiSelArm.historyWhy("NIFTY", short, day, trading))
    }

    // ---- today's minutes and India VIX -------------------------------------------------------------------------------------------

    @Test fun aBarIsDecidedOnlyWhenEveryIndexHasAllOfItAndNoBarBeforeItIsMissing() {
        fun today(upTo: Int, skip: Set<Int> = emptySet()) = session(day) { it <= upTo && it !in skip }
        val whole = AiSelArm.UNDERLYINGS.associateWith { today(19) }
        assertNull(AiSelArm.todayWhy(whole, 19))
        assertNull(AiSelArm.todayWhy(AiSelArm.UNDERLYINGS.associateWith { today(4) }, 4), "the day's first bar")
        // One index's read failed, or its bar's last minute has not landed: wait inside the window.
        assertEquals(AiSelArm.Wait("FINNIFTY's minutes could not be read", late = true), AiSelArm.todayWhy(whole - "FINNIFTY", 19))
        assertEquals(AiSelArm.Wait("FINNIFTY's minutes could not be read", late = true), AiSelArm.todayWhy(whole + ("FINNIFTY" to null), 19))
        assertEquals(AiSelArm.Wait("SENSEX's 09:34 minute has not reached the phone", late = true), AiSelArm.todayWhy(whole + ("SENSEX" to today(18)), 19))
        assertEquals(AiSelArm.Wait("NIFTY's 09:31 minute has not reached the phone", late = true), AiSelArm.todayWhy(whole + ("NIFTY" to today(19, setOf(16))), 19))
        // A whole earlier bar missing today is a feed gap, never a known value (it will not land in this window).
        assertEquals(AiSelArm.Wait("BANKNIFTY has no bar at 09:20 today (a feed gap)", late = false),
            AiSelArm.todayWhy(whole + ("BANKNIFTY" to today(19, (5..9).toSet())), 19))
        // An earlier bar with some of its minutes is a bar; minutes after the deciding one are not looked at.
        assertNull(AiSelArm.todayWhy(whole + ("BANKNIFTY" to today(19, setOf(5, 6, 7))), 19))
        assertNull(AiSelArm.todayWhy(AiSelArm.UNDERLYINGS.associateWith { today(40, setOf(22)) }, 19))
    }

    @Test fun indiaVixMustHavePrintedInTheDecidingBarAndItsLastCloseIsTheLastThirtyMinutesMean() {
        fun vix(minutes: (Int) -> Boolean) = session(day, 14.0, minutes)
        assertNull(AiSelArm.vixWhy(vix { it <= 19 }, 19))
        assertNull(AiSelArm.vixWhy(vix { it == 15 }, 19), "one print in the bar is enough")
        assertEquals(AiSelArm.Wait("India VIX's minutes could not be read", late = true), AiSelArm.vixWhy(null, 19))
        assertEquals(AiSelArm.Wait("India VIX has no minute since 09:30", late = true), AiSelArm.vixWhy(vix { it <= 14 }, 19))
        assertEquals(AiSelArm.Wait("India VIX has no minute since 09:30", late = true), AiSelArm.vixWhy(vix { it >= 20 }, 19))
        // The research's last VIX: the mean of the minutes 15:00 .. 15:29 that printed.
        val c = DoubleArray(375) { if (it < 345) 99.0 else if (it % 2 == 0) nan else 10.0 + (it - 345) }
        val prev = PassedArms.DayBars(day.minusDays(1), c, c, c, c)
        val printed = (345 until 375).filter { it % 2 != 0 }.map { 10.0 + (it - 345) }
        assertEquals(printed.sum() / printed.size, AiSelArm.vixPrev(prev), 1e-12)
        assertTrue(AiSelArm.vixPrev(null).isNaN())
        assertTrue(AiSelArm.vixPrev(session(day.minusDays(1), 14.0) { it < 345 }).isNaN(), "no print in the last 30 minutes")
        assertEquals(14.0, AiSelArm.vixPrev(session(day.minusDays(1), 14.0) { it == 374 }), 1e-12)
    }

    @Test fun daysToExpiryCountTradingSessionsAndAreZeroOnExpiryDay() {
        val tuesday = LocalDate.of(2026, 12, 15)
        assertEquals(0.0, AiSelArm.dte(tuesday, listOf(tuesday, tuesday.plusDays(7)), trading))
        assertEquals(2.0, AiSelArm.dte(day, listOf(tuesday), trading), "Friday -> Monday, Tuesday")
        assertEquals(1.0, AiSelArm.dte(LocalDate.of(2026, 11, 23), listOf(LocalDate.of(2026, 11, 25)), trading), "the holiday between is not a session")
        assertTrue(AiSelArm.dte(day, emptyList(), trading).isNaN())
        assertTrue(AiSelArm.dte(day, listOf(day.minusDays(1)), trading).isNaN(), "only a past expiry listed: unknown")
    }

    // ---- NSE's participant file -----------------------------------------------------------------------------------------------

    private val real = javaClass.getResourceAsStream("/aisel/fao_participant_oi_10122026.csv")!!.readBytes().toString(Charsets.UTF_8)

    @Test fun theRealFileGivesTheResearchsSixInputs() {
        // r230data.participants() on the same file (pandas 3.0.5): (long - short) / (long + short).
        val want = mapOf("fut_net_fii" to -0.47633320774028104, "call_net_fii" to -0.1277469497645233, "put_net_fii" to 0.21693619496941105,
            "fut_net_client" to 0.3293633985299614, "call_net_client" to 0.033850580329026866, "put_net_client" to -0.08323270285309531)
        val got = assertNotNull(AiSelArm.Participants.parse(real))
        assertEquals(AiSelInputs.PART.toSet(), got.keys)
        for ((k, v) in want) assertEquals(v, got.getValue(k), k)
        assertEquals(LocalDate.of(2026, 12, 10), AiSelArm.Participants.dateOf(real))
        assertEquals(AiSelInputs.PART.toSet(), AiSelArm.Participants.UNKNOWN.keys)
        assertTrue(AiSelArm.Participants.UNKNOWN.values.all { it.isNaN() })
    }

    @Test fun theFileIsReadAsTheResearchReadsItHoweverOddItIs() {
        val head = "Client Type, Future Index Long ,Future Index Short,Option Index Call Long,Option Index Put Long,Option Index Call Short,Option Index Put Short"
        fun file(vararg rows: String) = "﻿\"title, as on Dec 10, 2026\",,,\r\n$head\r\n" + rows.joinToString("\r\n") + "\r\n"
        // Figures written with commas (quoted), spaces around names and figures, a second row of the same participant ignored.
        val odd = AiSelArm.Participants.parse(file(" FII ,\"1,500\", 500 ,300,100,100,300", "Client,10,30,1,1,3,3", "FII,9,9,9,9,9,9", "TOTAL,1,1,1,1,1,1"))!!
        assertEquals(0.5, odd.getValue("fut_net_fii")); assertEquals(0.5, odd.getValue("call_net_fii")); assertEquals(-0.5, odd.getValue("put_net_fii"))
        assertEquals(-0.5, odd.getValue("fut_net_client")); assertEquals(-0.5, odd.getValue("call_net_client")); assertEquals(-0.5, odd.getValue("put_net_client"))
        // One participant's row missing: its three unknown, the other's still read.
        val one = AiSelArm.Participants.parse(file("Client,10,30,1,1,3,3", "Pro,1,2,3,4,5,6"))!!
        assertTrue(one.getValue("fut_net_fii").isNaN() && one.getValue("call_net_fii").isNaN() && one.getValue("put_net_fii").isNaN())
        assertEquals(-0.5, one.getValue("fut_net_client"))
        // A figure that is no number (or a short row) makes only its own net unknown; long + short of nothing is no number either.
        val bad = AiSelArm.Participants.parse(file("FII,n/a,500,300,100,100", "Client,0,0,1,1,3,3"))!!
        assertTrue(bad.getValue("fut_net_fii").isNaN()); assertEquals(0.5, bad.getValue("call_net_fii")); assertTrue(bad.getValue("put_net_fii").isNaN())
        assertTrue(bad.getValue("fut_net_client").isNaN()); assertEquals(-0.5, bad.getValue("call_net_client"))
        // A column missing from the header: that file has no row for the participants (the research's KeyError) - not that file.
        assertNull(AiSelArm.Participants.parse("Client Type,Future Index Long,Future Index Short\nFII,1,2\nClient,3,4\n"))
        // Not the file at all: an error page, an empty answer, a header with no participant under it.
        assertNull(AiSelArm.Participants.parse("<html><body>Not Found</body></html>"))
        assertNull(AiSelArm.Participants.parse(""))
        assertNull(AiSelArm.Participants.parse("$head\nDII,1,2,3,4,5,6\n"))
        assertNull(AiSelArm.Participants.parse("$head\n"))
        // The title's date, however it is written; none, or one that is no date: unknown.
        assertEquals(LocalDate.of(2026, 10, 5), AiSelArm.Participants.dateOf("Participant wise Open Interest as on October 5 2026,,"))
        assertEquals(LocalDate.of(2026, 9, 30), AiSelArm.Participants.dateOf("x AS ON Sep. 30, 2026"))
        assertNull(AiSelArm.Participants.dateOf(head))
        assertNull(AiSelArm.Participants.dateOf("as on Foo 10, 2026"))
        assertNull(AiSelArm.Participants.dateOf("as on Feb 31, 2026"))
        // A quoted field keeps its commas and a doubled quote; an unquoted line splits at each comma.
        assertEquals(listOf("a", "b,c", "say \"hi\"", "", "d"), AiSelArm.Participants.fields("a,\"b,c\",\"say \"\"hi\"\"\",,d"))
        assertEquals(listOf(""), AiSelArm.Participants.fields(""))
    }
}
