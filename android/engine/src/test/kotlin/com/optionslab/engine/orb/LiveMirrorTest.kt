package com.optionslab.engine.orb

import com.optionslab.engine.Kite
import com.optionslab.engine.mcx.McxTrendRules
import com.optionslab.engine.orb.LiveMirror.Decision
import com.optionslab.engine.orb.LiveMirror.Gate
import com.optionslab.engine.orb.LiveMirror.Look
import com.optionslab.engine.orb.LiveMirror.Scale
import com.optionslab.engine.orb.LiveMirror.Step
import java.time.LocalDate
import java.time.LocalDateTime
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/** The live path of the paper strategies (18 Oct, Boss: every paper strategy present for live too), its pure rules. */
class LiveMirrorTest {
    /** 4 Nov (Boss: "if I select 3 lots, buy 3 if the money is there, else try 2, else 1"). */
    @Test fun lotsThatFitStepDownToWhatTheFreeMarginBuys() {
        // 1 lot = Rs 6,000 of premium (Rs 6,180 with the 3% room).
        assertEquals(3, LiveMirror.lotsThatFit(3, 6_000.0, 20_000.0), "all three fit")
        assertEquals(2, LiveMirror.lotsThatFit(3, 6_000.0, 13_000.0), "two fit")
        assertEquals(1, LiveMirror.lotsThatFit(3, 6_000.0, 7_000.0), "one fits")
        assertEquals(0, LiveMirror.lotsThatFit(3, 6_000.0, 6_100.0), "not one with the room for the fill and charges")
        assertEquals(2, LiveMirror.lotsThatFit(3, 6_000.0, 12_360.0), "exactly two with the room")
        // Never above the setting, and nothing changes when a figure is unknown.
        assertEquals(3, LiveMirror.lotsThatFit(3, 6_000.0, 1_000_000.0))
        assertEquals(3, LiveMirror.lotsThatFit(3, 6_000.0, null))
        assertEquals(3, LiveMirror.lotsThatFit(3, 6_000.0, Double.NaN))
        assertEquals(3, LiveMirror.lotsThatFit(3, Double.NaN, 5_000.0))
        assertEquals(3, LiveMirror.lotsThatFit(3, 0.0, 5_000.0))
        assertEquals(0, LiveMirror.lotsThatFit(0, 6_000.0, 20_000.0))
        assertEquals(0, LiveMirror.lotsThatFit(3, 6_000.0, -500.0), "a negative free margin fits nothing")
        assertEquals(" · 2 of your 3 lots: the free cash (Rs 13,000) fits 2", LiveMirror.fitWords(3, 2, 13_000.0))
    }

    /** 2 Dec 2026: what is SENT - never the full setting when not even one lot fits or a figure is unknown (1 Dec: 3 lots on Rs 47,660). */
    @Test fun lotsToSendNeverSendsTheFullSettingOnAShortOrUnknownCash() {
        // The 1 Dec case: BANKNIFTY 3 lots of 30 at about Rs 1,777 (Rs 53.3k a lot), Rs 47,660 free: 1 lot, never 3.
        assertEquals(1, LiveMirror.lotsToSend(3, 53_310.0, 47_660.0))
        assertEquals(1, LiveMirror.lotsToSend(3, 54_000.0, 47_660.0), "MIDCPNIFTY 3 x 120")
        // Fits: as before.
        assertEquals(3, LiveMirror.lotsToSend(3, 6_000.0, 20_000.0))
        assertEquals(2, LiveMirror.lotsToSend(3, 6_000.0, 13_000.0))
        assertEquals(1, LiveMirror.lotsToSend(3, 6_000.0, 7_000.0))
        // Unknown: 1 lot, never the setting.
        assertEquals(1, LiveMirror.lotsToSend(3, 6_000.0, null))
        assertEquals(1, LiveMirror.lotsToSend(3, 6_000.0, Double.NaN))
        assertEquals(1, LiveMirror.lotsToSend(3, 6_000.0, Double.POSITIVE_INFINITY))
        assertEquals(1, LiveMirror.lotsToSend(3, Double.NaN, 1_000_000.0))
        assertEquals(1, LiveMirror.lotsToSend(3, Double.POSITIVE_INFINITY, 1_000_000.0))
        assertEquals(1, LiveMirror.lotsToSend(2, 0.0, 1_000_000.0))
        assertEquals(1, LiveMirror.lotsToSend(3, 6_000.0, -500.0), "a negative free margin: 1 lot")
        // One lot or none asked: unchanged.
        assertEquals(1, LiveMirror.lotsToSend(1, 6_000.0, null))
        assertEquals(1, LiveMirror.lotsToSend(1, 60_000.0, 100.0))
        assertEquals(0, LiveMirror.lotsToSend(0, 6_000.0, 20_000.0))
        assertEquals(0, LiveMirror.lotsToSend(-2, 6_000.0, 20_000.0))
        // The words.
        assertNull(LiveMirror.sendWords(3, 3, 6_000.0, 20_000.0))
        assertEquals(" · 2 of your 3 lots: the free cash (Rs 13,000) fits 2", LiveMirror.sendWords(3, 2, 6_000.0, 13_000.0))
        assertEquals(" · 1 of your 3 lots: the free cash or the price could not be read, so 1 lot only", LiveMirror.sendWords(3, 1, 6_000.0, null))
        assertEquals(" · 1 of your 3 lots: the free cash or the price could not be read, so 1 lot only", LiveMirror.sendWords(3, 1, Double.NaN, 5_000.0))
        assertEquals(" · 1 of your 3 lots: the free cash (Rs 47,660) does not fit even 1 (Rs 54,909 a lot)",
            LiveMirror.sendWords(3, 1, 53_310.0, 47_660.0))
    }

    /** 15 Nov: the funds check's would-skip - not even one lot fits the free cash; silent whenever a figure is unknown. */
    @Test fun shortOfOneLotOnlyWhenTheCashIsKnownAndShort() {
        // 1 lot = Rs 6,000 of premium (Rs 6,180 with the 3% room).
        assertTrue(LiveMirror.shortOfOneLot(6_000.0, 5_000.0), "under one lot")
        assertTrue(LiveMirror.shortOfOneLot(6_000.0, 6_100.0), "one lot but not its room")
        assertTrue(LiveMirror.shortOfOneLot(6_000.0, 0.0), "no cash")
        assertTrue(LiveMirror.shortOfOneLot(6_000.0, -500.0), "a debit")
        assertFalse(LiveMirror.shortOfOneLot(6_000.0, 6_181.0), "one lot with its room")
        assertFalse(LiveMirror.shortOfOneLot(6_000.0, 500_000.0))
        // Unknown: says nothing.
        assertFalse(LiveMirror.shortOfOneLot(6_000.0, null))
        assertFalse(LiveMirror.shortOfOneLot(6_000.0, Double.NaN))
        assertFalse(LiveMirror.shortOfOneLot(6_000.0, Double.POSITIVE_INFINITY))
        assertFalse(LiveMirror.shortOfOneLot(0.0, 5_000.0))
        assertFalse(LiveMirror.shortOfOneLot(-1.0, 5_000.0))
        assertFalse(LiveMirror.shortOfOneLot(Double.NaN, 5_000.0))
        assertFalse(LiveMirror.shortOfOneLot(Double.POSITIVE_INFINITY, 5_000.0))
    }

    private val day = LocalDate.of(2026, 10, 27)
    private fun at(h: Int, m: Int, d: LocalDate = day): LocalDateTime = d.atTime(h, m)

    // ---- who it is for ----------------------------------------------------------------------------------------------------------

    @Test fun everyPaperOnlyStrategyHasALivePathAndJarvisOwnIdeasHaveNone() {
        val keys = LiveMirror.ARMS.map { it.key }
        for (k in listOf(DonchianArm.SOURCE, BreadthDonchianArm.SOURCE, OovArm.SOURCE, Solo2.SOURCE, LiveMirror.SOLO_MIDDAY,
                SweepRules.ARM.source, RangeFadeRules.ARM.source, HeroRules.ARM.source, HeroTicketRules.SOURCE, Ft3Rules.SOURCE, VixDivRules.SOURCE,
                NightRules.SOURCE, LiveMirror.NTFY_ALERTS, com.optionslab.engine.signals.FlowRules.SOURCE, LiveMirror.SHADOW_PROMOTED, "mcx_ng_eve", "mcx_silverm_am", "mcx_trend12", "mcx_us_silver",
                // 30 Oct (Boss: "Make them live s5 and csid startergies live too").
                S5Trail.SOURCE, CisdNet.SOURCE,
                // 11 Dec 2026 (Boss: "Add it to paper, and whenever i click live, it should go live"): the R250 AI selector's arm.
                AiSelArm.SOURCE))
            assertTrue(k in keys, k)
        assertEquals(keys.size, keys.toSet().size, "no key twice")
        // Jarvis's own free-form ideas stay on paper (CLAUDE.md): the news trades and the forge ideas are never mirrored.
        for (k in listOf("jarvis", "news", "forge", "grammar", "jarvis_news")) assertNull(LiveMirror.spec(k))
        // The ORB family's points stay points; MCX and Night carry overnight with a GTT, never an SL beside it.
        assertEquals(Scale.POINTS, LiveMirror.spec(SweepRules.ARM.source)!!.scale)
        assertEquals(Scale.PCT, LiveMirror.spec(DonchianArm.SOURCE)!!.scale)
        assertEquals(LiveMirror.Rest.GTT, LiveMirror.spec(NightRules.SOURCE)!!.rest)
        assertEquals("MCX", LiveMirror.spec("mcx_trend12")!!.exchange)
        assertEquals(LiveMirror.Rest.SL, LiveMirror.spec(Solo2.SOURCE)!!.rest)
        assertEquals(1, LiveMirror.MCX_LOTS)
        assertEquals("iraarm", LiveMirror.TAG)
    }

    @Test fun eachSwitchStartsOnAndOnlyBossTurnsItOff() {
        assertTrue(LiveMirror.DEFAULT_ON)
        assertTrue(LiveMirror.on(DonchianArm.SOURCE, emptyMap()))
        assertFalse(LiveMirror.on(DonchianArm.SOURCE, mapOf(DonchianArm.SOURCE to false)))
        assertTrue(LiveMirror.on(DonchianArm.SOURCE, mapOf(DonchianArm.SOURCE to true)))
        assertFalse(LiveMirror.on("nope", mapOf("nope" to true)), "an unknown arm never")
        // 30 Oct (Boss: "make all arms as live"): IraThinker's flow starts ON like every other arm; Boss's own saved "off" still holds.
        // 19 Nov 2026 (audit batch 2: ntfy's live gate): ntfy alerts alone starts OFF (anyone who learns its topic can post); Boss's
        // saved "on" holds (the app keeps it on only with an access token or his own server).
        assertFalse(LiveMirror.on(LiveMirror.NTFY_ALERTS, emptyMap()))
        assertFalse(LiveMirror.on(LiveMirror.NTFY_ALERTS, mapOf(LiveMirror.NTFY_ALERTS to false)))
        assertTrue(LiveMirror.on(LiveMirror.NTFY_ALERTS, mapOf(LiveMirror.NTFY_ALERTS to true)))
        assertTrue(LiveMirror.on(com.optionslab.engine.signals.FlowRules.SOURCE, emptyMap()))
        assertEquals(LiveMirror.FLOW, LiveMirror.spec(com.optionslab.engine.signals.FlowRules.SOURCE)!!.family)
        // 11 Dec 2026 (research R250's arm, [AiSelArm]): a new arm's Trade live starts OFF too - only Boss's PIN switches it on.
        assertEquals(setOf(LiveMirror.NTFY_ALERTS, AiSelArm.SOURCE), LiveMirror.ARMS.filter { !it.defaultOn }.map { it.key }.toSet(),
            "only ntfy alerts and the R250 AI arm start with Trade live off")
        for (a in LiveMirror.ARMS.filter { it.key != LiveMirror.NTFY_ALERTS && it.key != AiSelArm.SOURCE }) assertTrue(LiveMirror.on(a.key, emptyMap()), a.key)
    }

    /**
     * 11 Dec 2026 (Boss: "Add it to paper, and whenever i click live, it should go live"): the R250 AI selector's arm has a live path
     * like every passed arm - the same family (its paper book is the passed arms'), an SL at the same share of the price paid, intraday
     * on NFO - but its own Trade live starts OFF and only Boss's saved "on" (his PIN, in the app) switches it on; it is never in shadow
     * by default, never a safety or close-judged stop (its own -15% rests), and it buys exactly one lot whatever the lots setting.
     */
    @Test fun theAiSelectorsArmStartsWithTradeLiveOffAndBuysOneLot() {
        val a = LiveMirror.spec(AiSelArm.SOURCE)!!
        assertEquals(AiSelArm.LABEL, a.label)
        assertEquals(LiveMirror.PASSED, a.family)
        assertEquals(Scale.PCT, a.scale); assertEquals(LiveMirror.Rest.SL, a.rest); assertEquals("NFO", a.exchange); assertEquals("MIS", a.product)
        assertFalse(a.defaultOn); assertFalse(a.safety); assertFalse(a.closeStop); assertFalse(a.bossLots); assertTrue(a.oneLot)
        assertFalse(LiveMirror.on(AiSelArm.SOURCE, emptyMap()), "off until Boss switches it on")
        assertFalse(LiveMirror.on(AiSelArm.SOURCE, mapOf(AiSelArm.SOURCE to false)))
        assertFalse(LiveMirror.on(AiSelArm.SOURCE, mapOf(DonchianArm.SOURCE to true)), "another arm's switch never switches it on")
        assertTrue(LiveMirror.on(AiSelArm.SOURCE, mapOf(AiSelArm.SOURCE to true)))
        assertFalse(LiveMirror.shadowOn(AiSelArm.SOURCE, emptyMap()))
        // Every live gate refuses it like any arm: with its own switch off nothing goes, whatever else is on.
        assertEquals("its \"Trade live\" switch is off", LiveMirror.refusal(LiveMirror.Gate(appLive = true, aiLive = true, armOn = LiveMirror.on(AiSelArm.SOURCE, emptyMap()))))
        assertNull(LiveMirror.refusal(LiveMirror.Gate(appLive = true, aiLive = true, armOn = LiveMirror.on(AiSelArm.SOURCE, mapOf(AiSelArm.SOURCE to true)))))
        // Its -15% stop on a paper fill of 200 rests at the same share of a live fill of 210 (178.5), on the tick.
        assertEquals(178.5, LiveMirror.level(200.0, 200.0 * (1 - AiSelArm.EXITS.stop!!), 210.0, a.scale, 1, 0.05)!!, 1e-9)
        // One lot whatever Boss's lots setting: 3 lots of 65 asked -> 65; one lot stays; under a lot or an unknown lot is left as it came.
        assertEquals(195, LiveMirror.armLiveQty(1, 65, a, 3))
        assertEquals(65, LiveMirror.oneLotQty(195, 65, a))
        assertEquals(65, LiveMirror.oneLotQty(65, 65, a))
        assertEquals(30, LiveMirror.oneLotQty(30, 65, a))
        assertEquals(195, LiveMirror.oneLotQty(195, 0, a))
        // Every other arm keeps Boss's lots.
        assertEquals(195, LiveMirror.oneLotQty(195, 65, LiveMirror.spec(DonchianArm.SOURCE)!!))
        assertEquals(listOf(AiSelArm.SOURCE), LiveMirror.ARMS.filter { it.oneLot }.map { it.key })
    }

    // ---- the gate -----------------------------------------------------------------------------------------------------------------

    @Test fun anEntryGoesOnlyInLiveWithAiLiveAndTheArmOnAndEveryGuardClear() {
        val ok = Gate(appLive = true, aiLive = true, armOn = true)
        assertNull(LiveMirror.refusal(ok))
        assertEquals("the app is in Paper", LiveMirror.refusal(ok.copy(appLive = false)))
        assertEquals("\"AI trades go live\" is off", LiveMirror.refusal(ok.copy(aiLive = false)))
        assertEquals("its \"Trade live\" switch is off", LiveMirror.refusal(ok.copy(armOn = false)))
        assertEquals("paper-only until 26 Oct", LiveMirror.refusal(ok.copy(paperOnly = "paper-only until 26 Oct")))
        assertEquals("the kill switch is on", LiveMirror.refusal(ok.copy(kill = true)))
        assertEquals("the bot is stopped for today", LiveMirror.refusal(ok.copy(stopped = true)))
        assertEquals("the daily loss limit was reached today", LiveMirror.refusal(ok.copy(lossLimit = true)))
        assertEquals("day lock", LiveMirror.refusal(ok.copy(dayLock = "day lock")))
        assertEquals("the account stop rule: drawdown", LiveMirror.refusal(ok.copy(accountStop = "drawdown")))
        assertEquals("not logged in to Zerodha today", LiveMirror.refusal(ok.copy(loggedIn = false)))
        assertEquals("this phone failed the security check", LiveMirror.refusal(ok.copy(compromised = true)))
        // Paper wins over everything: in Paper nothing is said about Zerodha at all.
        assertEquals("the app is in Paper", LiveMirror.refusal(Gate(false, false, false, "p", true, true, true, "d", "a", false, true)))
    }

    // ---- size ---------------------------------------------------------------------------------------------------------------------

    @Test fun theLiveSizeIsThePaperLotsNeverMore() {
        assertEquals(2, LiveMirror.lots(60, 30))
        assertEquals(1, LiveMirror.lots(45, 30))
        assertEquals(0, LiveMirror.lots(20, 30))
        assertEquals(0, LiveMirror.lots(30, 0))
        assertEquals(0, LiveMirror.lots(0, 30))
        assertEquals(60, LiveMirror.liveQty(2, 30))
        assertEquals(30, LiveMirror.liveQty(2, 30, maxLots = 1))
        assertEquals(60, LiveMirror.liveQty(2, 30, maxLots = 5))
        // 21 Oct: the words for an entry cut to the lot cap - only when it is smaller than the paper's lots.
        assertEquals(" · 2 of the paper's 9 lots (1 lot per arm entry live)", LiveMirror.cutWords(9, 60, 30))
        assertEquals("", LiveMirror.cutWords(2, 60, 30)); assertEquals("", LiveMirror.cutWords(9, 270, 30))
        assertEquals("", LiveMirror.cutWords(9, 0, 30)); assertEquals("", LiveMirror.cutWords(9, 60, 0))
        assertEquals(0, LiveMirror.liveQty(0, 30))
        assertEquals(0, LiveMirror.liveQty(1, 0))
    }

    // ---- levels -------------------------------------------------------------------------------------------------------------------

    @Test fun aPaperLevelIsTheSameShareOrTheSamePointsOnTheLiveFill() {
        // -15% on paper 200 -> 170; the live fill 210 -> 178.50.
        assertEquals(178.5, LiveMirror.level(200.0, 170.0, 210.0, Scale.PCT, 1, 0.05)!!, 1e-9)
        // The ORB family's -40 points: 200 -> 160 on paper, 210 -> 170 live.
        assertEquals(170.0, LiveMirror.level(200.0, 160.0, 210.0, Scale.POINTS, 1, 0.05)!!, 1e-9)
        // A long's stop rounds down to the tick, a short's up.
        assertEquals(10.15, LiveMirror.level(100.0, 85.0, 11.99, Scale.PCT, 1, 0.05)!!, 1e-9)
        assertEquals(10.2, LiveMirror.level(100.0, 85.0, 11.99, Scale.PCT, -1, 0.05)!!, 1e-9)
        // Unusable prices, or a level that is no price.
        assertNull(LiveMirror.level(0.0, 1.0, 1.0, Scale.PCT, 1, 0.05))
        assertNull(LiveMirror.level(1.0, Double.NaN, 1.0, Scale.PCT, 1, 0.05))
        assertNull(LiveMirror.level(1.0, 1.0, -1.0, Scale.PCT, 1, 0.05))
        assertNull(LiveMirror.level(1.0, 1.0, 1.0, Scale.PCT, 1, 0.0))
        assertNull(LiveMirror.level(1.0, -1.0, 1.0, Scale.PCT, 1, 0.05))
        assertNull(LiveMirror.level(Double.POSITIVE_INFINITY, 1.0, 1.0, Scale.PCT, 1, 0.05))
        assertNull(LiveMirror.level(1.0, 1.0, Double.NaN, Scale.PCT, 1, 0.05))
        assertNull(LiveMirror.level(1.0, 1.0, 1.0, Scale.PCT, 1, Double.NaN))
        assertNull(LiveMirror.level(200.0, 160.0, 30.0, Scale.POINTS, 1, 0.05), "40 points under a 30 fill is no price")
    }

    @Test fun theStopsLimitIsBeyondItsTriggerAsTheOrbArms() {
        assertEquals(152.0, LiveMirror.stopLimit(160.0, 0.05, 1), 1e-9)       // 5% under
        assertEquals(8.0, LiveMirror.stopLimit(10.0, 0.05, 1), 1e-9)          // at least 2 points
        assertEquals(0.05, LiveMirror.stopLimit(1.0, 0.05, 1), 1e-9)          // never under a tick
        assertEquals(168.0, LiveMirror.stopLimit(160.0, 0.05, -1), 1e-9)      // a short's buy: above
    }

    @Test fun aStopRestsOnlyOnTheRightSideOfThePriceAndOnlyEverTightens() {
        assertTrue(LiveMirror.mayRest(160.0, 200.0, 0.05, 1))
        assertTrue(LiveMirror.mayRest(199.95, 200.0, 0.05, 1))
        assertFalse(LiveMirror.mayRest(200.0, 200.0, 0.05, 1))
        assertTrue(LiveMirror.mayRest(240.0, 200.0, 0.05, -1))
        assertFalse(LiveMirror.mayRest(200.0, 200.0, 0.05, -1))
        assertFalse(LiveMirror.mayRest(Double.NaN, 200.0, 0.05, 1))
        assertFalse(LiveMirror.mayRest(160.0, Double.NaN, 0.05, 1))
        assertFalse(LiveMirror.mayRest(-1.0, 200.0, 0.05, 1))
        assertFalse(LiveMirror.mayRest(1.0, 0.0, 0.05, 1))
        assertEquals(180.0, LiveMirror.move(160.0, 180.0, 200.0, 0.05, 1))
        assertNull(LiveMirror.move(180.0, 160.0, 200.0, 0.05, 1), "never down")
        assertNull(LiveMirror.move(160.0, 200.0, 200.0, 0.05, 1), "not at the price")
        assertEquals(160.0, LiveMirror.move(null, 160.0, 200.0, 0.05, 1))
        assertNull(LiveMirror.move(160.0, null, 200.0, 0.05, 1))
        assertNull(LiveMirror.move(160.0, 180.0, null, 0.05, 1))
        assertEquals(220.0, LiveMirror.move(240.0, 220.0, 200.0, 0.05, -1))
        assertNull(LiveMirror.move(220.0, 240.0, 200.0, 0.05, -1), "a short's never up")
    }

    @Test fun atTheStopAndThroughItsLimit() {
        assertTrue(LiveMirror.atStop(160.0, 160.0, 1)); assertFalse(LiveMirror.atStop(160.05, 160.0, 1))
        assertTrue(LiveMirror.atStop(240.0, 240.0, -1)); assertFalse(LiveMirror.atStop(239.0, 240.0, -1))
        assertFalse(LiveMirror.atStop(null, 160.0, 1)); assertFalse(LiveMirror.atStop(150.0, null, 1))
        assertFalse(LiveMirror.atStop(0.0, 160.0, 1)); assertFalse(LiveMirror.atStop(150.0, 0.0, 1))
        assertTrue(LiveMirror.runThrough(151.9, 160.0, 0.05, 1)); assertFalse(LiveMirror.runThrough(152.0, 160.0, 0.05, 1))
        assertTrue(LiveMirror.runThrough(168.1, 160.0, 0.05, -1)); assertFalse(LiveMirror.runThrough(168.0, 160.0, 0.05, -1))
        assertFalse(LiveMirror.runThrough(null, 160.0, 0.05, 1)); assertFalse(LiveMirror.runThrough(100.0, null, 0.05, 1))
        assertFalse(LiveMirror.runThrough(0.0, 160.0, 0.05, 1)); assertFalse(LiveMirror.runThrough(100.0, -1.0, 0.05, 1))
    }

    // ---- square-off -----------------------------------------------------------------------------------------------------------

    @Test fun theMirrorSquaresAnIntradayNsePositionOffAt1515AndOnExpiryDayAt1505() {
        assertFalse(LiveMirror.squareOffDue(at(15, 14), "NFO", "MIS", null, day))
        assertTrue(LiveMirror.squareOffDue(at(15, 15), "NFO", "MIS", null, day))
        assertFalse(LiveMirror.squareOffDue(at(15, 4), "NFO", "MIS", day, day))
        assertTrue(LiveMirror.squareOffDue(at(15, 5), "NFO", "MIS", day, day))
        assertFalse(LiveMirror.squareOffDue(at(15, 5), "NFO", "MIS", day.plusDays(2), day), "another expiry")
        assertTrue(LiveMirror.squareOffDue(at(9, 20), "NFO", "MIS", null, day.minusDays(1)), "held over from yesterday")
        assertFalse(LiveMirror.squareOffDue(at(15, 20), "NFO", "NRML", null, day), "carried")
        assertFalse(LiveMirror.squareOffDue(at(15, 20), "MCX", "MIS", null, day), "MCX")
        assertTrue(LiveMirror.squareOffDue(at(15, 15), "BFO", "MIS", null, day), "SENSEX on BFO")
    }

    // ---- partial exits ----------------------------------------------------------------------------------------------------------

    @Test fun aPartialPaperSaleSellsTheSameShareLiveRoundedTowardLessRisk() {
        assertEquals(60, LiveMirror.toSell(60, 60, 60, null, 30))         // paper closed: all
        assertEquals(60, LiveMirror.toSell(60, 60, 60, 0, 30))
        assertEquals(0, LiveMirror.toSell(60, 60, 60, 60, 30))            // paper holds all: nothing
        assertEquals(30, LiveMirror.toSell(60, 60, 60, 30, 30))           // half
        assertEquals(60, LiveMirror.toSell(60, 60, 90, 30, 30))           // a third of 2 lots rounds down to none kept
        assertEquals(0, LiveMirror.toSell(30, 60, 60, 30, 30))            // already sold its share
        assertEquals(0, LiveMirror.toSell(0, 60, 60, null, 30))
        assertEquals(0, LiveMirror.toSell(60, 60, 0, 30, 30))
        assertEquals(0, LiveMirror.toSell(60, 60, 60, 90, 30))
        assertEquals(1, LiveMirror.toSell(2, 2, 2, 1, 0))                 // an unknown lot counts as 1
    }

    /** 20 Nov 2026 (audit, B5 item 7): 1 lot live beside 4 on paper is sold whole at the ladder's first step; the shadow names it. */
    @Test fun aOneLotLiveCopyIsSoldWholeAtAPaperPartExitAndTheShadowSaysWhatNearestWouldKeep() {
        // Live 1 lot (30), paper 4 lots (120): the ladder sells 1 of 4 on paper.
        assertEquals(30, LiveMirror.toSell(30, 30, 120, 90, 30), "live: sold whole (rounded toward less risk)")
        assertEquals(0, LiveMirror.toSellNearest(30, 30, 120, 90, 30), "nearest: 3/4 of a lot keeps the lot")
        assertTrue(LiveMirror.partSellsWhole(30, 30, 120, 90, 30))
        // Half on paper (the L25 ladder's step): live sells whole; nearest keeps the lot (a half keeps) - the case the shadow names.
        assertEquals(30, LiveMirror.toSell(30, 30, 60, 30, 30))
        assertEquals(0, LiveMirror.toSellNearest(30, 30, 60, 30, 30))
        assertTrue(LiveMirror.partSellsWhole(30, 30, 60, 30, 30))
        // A quarter left on paper: nearest sells too.
        assertEquals(30, LiveMirror.toSellNearest(30, 30, 120, 30, 30))
        assertFalse(LiveMirror.partSellsWhole(30, 30, 120, 30, 30))
        // 2 lots live beside 5 on paper, 2 of 5 left (0.8 of a live lot): down keeps none, nearest keeps one.
        assertEquals(60, LiveMirror.toSell(60, 60, 150, 60, 30))
        assertEquals(30, LiveMirror.toSellNearest(60, 60, 150, 60, 30))
        assertTrue(LiveMirror.partSellsWhole(60, 60, 150, 60, 30))
        // 2 lots live, two thirds left on paper: both keep one lot - no shadow line.
        assertEquals(30, LiveMirror.toSell(60, 60, 90, 60, 30))
        assertFalse(LiveMirror.partSellsWhole(60, 60, 90, 60, 30))
        // Closed, untouched, nothing held, a bad entry: as [toSell].
        assertEquals(30, LiveMirror.toSellNearest(30, 30, 60, null, 30))
        assertEquals(30, LiveMirror.toSellNearest(30, 30, 60, 0, 30))
        assertEquals(0, LiveMirror.toSellNearest(30, 30, 60, 60, 30))
        assertEquals(0, LiveMirror.toSellNearest(0, 30, 60, 30, 30))
        assertEquals(0, LiveMirror.toSellNearest(30, 30, 0, 30, 30))
        assertEquals(0, LiveMirror.toSellNearest(2, 2, 4, 3, 0))          // an unknown lot counts as 1 (1.5 of 2 keeps 2)
        assertEquals(1, LiveMirror.toSellNearest(2, 2, 4, 1, 0))          // (0.5 of 2 keeps 1)
        assertFalse(LiveMirror.partSellsWhole(30, 30, 60, null, 30), "a close is no part-exit")
        assertFalse(LiveMirror.partSellsWhole(30, 30, 60, 0, 30))
        assertFalse(LiveMirror.partSellsWhole(0, 30, 120, 90, 30))
        assertFalse(LiveMirror.partSellsWhole(30, 30, 120, 120, 30), "paper holds it all: nothing sold")
    }

    // ---- the watch ------------------------------------------------------------------------------------------------------------

    private val held = Look(side = 1, qty = 30, held = 30, ltp = 200.0, tick = 0.05, stopTrigger = 170.0, stopResting = true)

    @Test fun theWatchBooksAFilledStopAndAPositionClosedAtZerodha() {
        assertEquals(Step.STOP_FILLED, LiveMirror.decide(held.copy(stopFilled = true)).step)
        assertEquals(Decision(Step.HOLD), LiveMirror.decide(held.copy(held = null)))
        assertEquals(Step.CLOSED_OUTSIDE, LiveMirror.decide(held.copy(held = 0)).step)
        assertEquals(Step.CLOSED_OUTSIDE, LiveMirror.decide(held.copy(held = -30)).step)
        assertEquals(Step.CLOSED_OUTSIDE, LiveMirror.decide(held.copy(side = -1, held = 30)).step)
    }

    @Test fun bossesStopTheSquareOffAndThePaperExitSellAtOnceNeverMoreThanHeld() {
        assertEquals(Decision(Step.SELL, "operator_stop", 30), LiveMirror.decide(held.copy(operatorStop = true)))
        assertEquals(Decision(Step.SELL, "square_off", 30), LiveMirror.decide(held.copy(squareOff = true)))
        assertEquals(Decision(Step.SELL, "target", 30), LiveMirror.decide(held.copy(paperSell = 30, paperReason = "target")))
        assertEquals(Decision(Step.SELL, "paper_exit", 30), LiveMirror.decide(held.copy(paperSell = 60)))
        assertEquals(Decision(Step.SELL, "square_off", 15), LiveMirror.decide(held.copy(held = 15, squareOff = true)), "never more than Zerodha holds")
        assertEquals(Decision(Step.SELL, "square_off", 30), LiveMirror.decide(held.copy(side = -1, held = -30, squareOff = true)))
    }

    @Test fun theStopReachedWithNothingRestingOrThroughTheLimitSellsAtMarket() {
        assertEquals(Decision(Step.SELL, "stop", 30), LiveMirror.decide(held.copy(stopResting = false, ltp = 169.0)))
        assertEquals(Decision(Step.HOLD), LiveMirror.decide(held.copy(ltp = 169.0)))                      // Zerodha's stop sells it
        assertEquals(Decision(Step.SELL, "stop_run_through", 30), LiveMirror.decide(held.copy(ltp = 150.0)))
    }

    @Test fun theStopIsPlacedWhenNoneRestsAndMovedUpToThePaperLevel() {
        assertEquals(Decision(Step.PLACE_STOP, to = 170.0), LiveMirror.decide(held.copy(stopResting = false)))
        assertEquals(Decision(Step.PLACE_STOP, to = 185.0), LiveMirror.decide(held.copy(stopResting = false, wanted = 185.0)))
        assertEquals(Decision(Step.PLACE_STOP, to = 185.0), LiveMirror.decide(held.copy(stopResting = false, stopTrigger = null, wanted = 185.0)))
        assertEquals(Decision(Step.HOLD), LiveMirror.decide(held.copy(stopResting = false, stopTrigger = null)))
        assertEquals(Decision(Step.HOLD), LiveMirror.decide(held.copy(stopResting = false, stopTrigger = null, wanted = 200.0)), "not at the price")
        assertEquals(Decision(Step.HOLD), LiveMirror.decide(held.copy(stopResting = false, ltp = null)))
        assertEquals(Decision(Step.MOVE_STOP, to = 190.0), LiveMirror.decide(held.copy(wanted = 190.0)))
        assertEquals(Decision(Step.HOLD), LiveMirror.decide(held.copy(wanted = 160.0)))                   // never down
        assertEquals(Decision(Step.HOLD), LiveMirror.decide(held.copy(ltp = null)))
        // A short: its buy stop above, moved down.
        val short = Look(side = -1, qty = 30, held = -30, ltp = 200.0, tick = 0.05, stopTrigger = 230.0, stopResting = false, wanted = 220.0)
        assertEquals(Decision(Step.PLACE_STOP, to = 220.0), LiveMirror.decide(short))
        assertEquals(Decision(Step.MOVE_STOP, to = 220.0), LiveMirror.decide(short.copy(stopResting = true)))
    }

    @Test fun aLivePositionIsSoldForItsPaperTradeOnlyOnceThatWasSeenOpen() {
        assertTrue(LiveMirror.paperGone(seen = true, paperOpen = false))
        assertFalse(LiveMirror.paperGone(seen = false, paperOpen = false), "the paper view has not caught up yet")
        assertFalse(LiveMirror.paperGone(seen = true, paperOpen = null), "the book unread")
        assertFalse(LiveMirror.paperGone(seen = true, paperOpen = true))
    }

    /** 19 Nov 2026 (audit batch 2): only an end that is no decision of the arm's own rules leaves the live copy alone. */
    @Test fun aPaperTradeClosedElsewhereOrOutsideKeepsItsLiveCopy() {
        assertTrue(LiveMirror.paperEndKeepsLive("closed_elsewhere"))
        assertTrue(LiveMirror.paperEndKeepsLive("closed_outside"))
        for (w in listOf("stop", "target", "lock", "paper_exit", "time_exit", "square-off 15:15", "exit", "", null))
            assertFalse(LiveMirror.paperEndKeepsLive(w), "the arm's own exit ($w) is still mirrored")
    }

    /** 19 Nov 2026 (audit batch 2, B2-B): only an NSE intraday copy has a square-off of its own (and may be detached). */
    @Test fun onlyAnNseIntradayCopyHasItsOwnSquareOff() {
        assertTrue(LiveMirror.ownSquareOff("NFO", "MIS"))
        assertTrue(LiveMirror.ownSquareOff("BFO", "MIS"))
        assertFalse(LiveMirror.ownSquareOff("NFO", "NRML"), "Night's carried option")
        assertFalse(LiveMirror.ownSquareOff("MCX", "NRML"))
        assertFalse(LiveMirror.ownSquareOff("MCX", "MIS"))
    }

    /** 19 Nov 2026 (audit batch 2): a refused stop is tried again after 5 s, doubling to 60 s at most. */
    @Test fun aRefusedStopIsTriedAgainAfter5sDoublingTo60s() {
        assertEquals(listOf(5_000L, 5_000L, 10_000L, 20_000L, 40_000L, 60_000L, 60_000L, 60_000L),
            listOf(0, 1, 2, 3, 4, 5, 6, 40).map { LiveMirror.restBackoffMs(it) })
    }

    @Test fun rupees() {
        assertEquals("Rs 1,234", LiveMirror.rs(1234.4))
        assertEquals("-Rs 40,000", LiveMirror.rs(-40_000.0))
        assertNotNull(LiveMirror.spec(LiveMirror.NTFY_ALERTS)?.signal?.takeIf { it.contains("not researched") })
        // 25 Oct: a live trade the removed Telegram calls arm held is kept by ntfy alerts' switch and book.
        assertEquals(LiveMirror.NTFY_ALERTS, LiveMirror.migratedKey("telegram_calls"))
        assertEquals(DonchianArm.SOURCE, LiveMirror.migratedKey(DonchianArm.SOURCE))
    }

    // ---- shadow and the safety stop (18 Oct) ----------------------------------------------------------------------------------

    @Test fun shadowStartsOffForEveryArmAndBossesSavedChoiceStays() {
        // 30 Oct (Boss: "make all live if i move to live market"): live shadow starts OFF; an arm Boss put in shadow keeps it.
        assertFalse(LiveMirror.SHADOW_DEFAULT)
        for (a in LiveMirror.ARMS) assertEquals(a.key == LiveMirror.SOLO_MIDDAY, LiveMirror.shadowOn(a.key, emptyMap()), a.key)
        assertFalse(LiveMirror.shadowOn(DonchianArm.SOURCE, mapOf(DonchianArm.SOURCE to false)))
        assertTrue(LiveMirror.shadowOn(DonchianArm.SOURCE, mapOf(DonchianArm.SOURCE to true)))
        assertTrue(LiveMirror.shadowOn("unknown", mapOf("unknown" to false)), "an unknown arm is never live")
    }

    @Test fun s5TrailAndCisdMirrorWithTheirOwnStops() {
        val s5 = LiveMirror.spec(S5Trail.SOURCE)!!
        assertEquals(LiveMirror.S5, s5.family); assertEquals("MIS", s5.product); assertEquals(LiveMirror.Rest.SL, s5.rest)
        assertTrue(s5.safety); assertFalse(s5.closeStop); assertFalse(s5.bossLots); assertEquals(Scale.PCT, s5.scale)
        val cisd = LiveMirror.spec(CisdNet.SOURCE)!!
        // Its stop is on the index: a labelled safety stop rests at Zerodha until the lock's level comes.
        assertEquals(LiveMirror.CISD, cisd.family); assertTrue(cisd.safety); assertFalse(cisd.bossLots); assertEquals("NFO", cisd.exchange)
        assertTrue(cisd.label.contains("failed gates"), "labelled Boss's exception wherever shown")
        assertTrue(s5.signal.contains("index") && cisd.signal.contains("index"), "signal on the underlying")
    }

    @Test fun aShadowExitFillsAsTheLiveMirrorWould() {
        assertEquals(170.0, LiveMirror.shadowExit(true, 169.0, 170.0, 0.05, 1), 1e-9)      // its SL's trigger
        assertEquals(150.0, LiveMirror.shadowExit(true, 150.0, 170.0, 0.05, 1), 1e-9)      // through the limit: at market
        assertEquals(230.0, LiveMirror.shadowExit(true, 231.0, 230.0, 0.05, -1), 1e-9)
        assertEquals(205.0, LiveMirror.shadowExit(false, 205.0, 170.0, 0.05, 1), 1e-9)     // any other exit: at market
        assertEquals(205.0, LiveMirror.shadowExit(true, 205.0, null, 0.05, 1), 1e-9)
    }

    @Test fun theShadowRecord() {
        val r = LiveMirror.record(listOf(100.0, -40.0, 60.0, -20.0))
        assertEquals(4, r.trades); assertEquals(100.0, r.net, 1e-9); assertEquals(0.5, r.winRate, 1e-9)
        assertEquals("4 trades, Rs 100, 50% won", LiveMirror.recordWords(r))
        assertTrue(LiveMirror.record(emptyList()).winRate.isNaN())
        assertEquals("no shadow trade yet", LiveMirror.recordWords(LiveMirror.record(emptyList())))
        assertEquals("1 trade, -Rs 5, 0% won", LiveMirror.recordWords(LiveMirror.record(listOf(-5.0))))
    }

    @Test fun theSafetyStopIs30PercentBeyondTheFillForTheArmsWithoutAPremiumStop() {
        assertEquals(140.0, LiveMirror.safetyLevel(200.0, 1, 0.05)!!, 1e-9)
        assertEquals(260.0, LiveMirror.safetyLevel(200.0, -1, 0.05)!!, 1e-9)
        assertNull(LiveMirror.safetyLevel(0.0, 1, 0.05))
        assertEquals(setOf(NightRules.SOURCE, LiveMirror.SOLO_MIDDAY, Solo2.SOURCE, VixDivRules.SOURCE, McxTrendRules.SOURCE, LiveMirror.SHADOW_PROMOTED,
            CisdNet.SOURCE, S5Trail.SOURCE), LiveMirror.ARMS.filter { it.safety }.map { it.key }.toSet())
        assertEquals(0.30, LiveMirror.SAFETY_PCT, 1e-9)
    }

    // ---- review fixes (18 Oct) ------------------------------------------------------------------------------------------------

    @Test fun aRestingStopIsShrunkToWhatIsHeldLessTheOtherWorkingExits() {
        val l = Look(side = 1, qty = 60, held = 30, ltp = 200.0, tick = 0.05, stopTrigger = 170.0, stopResting = true, stopQty = 60, lot = 30)
        assertEquals(Decision(Step.SHRINK_STOP, "held_less", 30), LiveMirror.decide(l))           // Boss sold one of two lots by hand
        // 18 Nov 2026 (audit A1): another order covering the lot is told apart from Boss's own sale, so the app says it.
        assertEquals(Decision(Step.SHRINK_STOP, LiveMirror.SHRINK_COVERED, 0), LiveMirror.decide(l.copy(otherWorking = 30)))   // another holder covers it
        assertEquals(Decision(Step.HOLD), LiveMirror.decide(l.copy(held = 60)))
        assertEquals(Decision(Step.HOLD), LiveMirror.decide(l.copy(held = 120, otherWorking = 60)))
        assertEquals(Decision(Step.SHRINK_STOP, "held_less", 20), LiveMirror.decide(l.copy(side = -1, held = -20, stopQty = 30, lot = 0)))
        assertEquals(Step.SELL, LiveMirror.decide(l.copy(squareOff = true)).step, "a sale due goes first")
    }

    /**
     * 18 Nov 2026 (audit A1: Boss's own LIMIT sell in Kite took the arm's stop's room, unsaid): a shrink is "other_exit" only when the
     * other working exits, not what is held, take the room; a shrink for what Boss sold stays "held_less".
     */
    @Test fun aShrinkSaysWhenAnotherOrderNotWhatIsHeldTakesTheRoom() {
        val l = Look(side = 1, qty = 30, held = 30, ltp = 200.0, tick = 0.05, stopTrigger = 170.0, stopResting = true, stopQty = 30, lot = 30)
        assertEquals(Decision(Step.HOLD), LiveMirror.decide(l))
        assertEquals(Decision(Step.SHRINK_STOP, LiveMirror.SHRINK_COVERED, 0), LiveMirror.decide(l.copy(otherWorking = 30)))
        assertEquals(Decision(Step.SHRINK_STOP, LiveMirror.SHRINK_COVERED, 0), LiveMirror.decide(l.copy(otherWorking = 15)))
        // Two lots, Boss sold one and his limit covers the other: the others take room beyond what is held.
        val two = l.copy(qty = 60, stopQty = 60, held = 30)
        assertEquals(Decision(Step.SHRINK_STOP, LiveMirror.SHRINK_COVERED, 0), LiveMirror.decide(two.copy(otherWorking = 30)))
        assertEquals(Decision(Step.SHRINK_STOP, "held_less", 30), LiveMirror.decide(two))
        // Held more than the stop (Boss's own lot beside it, with his own target): room enough, nothing.
        assertEquals(Decision(Step.HOLD), LiveMirror.decide(l.copy(held = 60, otherWorking = 30)))
        // A short (MCX) the same way round.
        assertEquals(Decision(Step.SHRINK_STOP, LiveMirror.SHRINK_COVERED, 0), LiveMirror.decide(l.copy(side = -1, held = -30, otherWorking = 30)))
        // Nothing held: a sale or "closed outside" decides, never a shrink.
        assertEquals(Step.CLOSED_OUTSIDE, LiveMirror.decide(l.copy(held = 0, otherWorking = 30)).step)
    }

    /** 18 Nov 2026 (audit A1): which other exits a due exit cancels first - only Boss's plain LIMITs, the fewest, newest first. */
    @Test fun aDueExitCancelsOnlyTheFewestCancellableOrdersThatHoldItBack() {
        val boss = LiveMirror.Blocker("b1", 30, cancellable = true)
        val bossOld = LiveMirror.Blocker("b0", 30, cancellable = true)
        val app = LiveMirror.Blocker("a1", 30, cancellable = false)
        // Not held back: nothing.
        assertEquals(emptyList<String>(), LiveMirror.blockersToCancel(60, listOf(boss), 30, 30))
        assertEquals(emptyList<String>(), LiveMirror.blockersToCancel(30, emptyList(), 30, 30))
        // Boss's target covers the lot: it is cancelled.
        assertEquals(listOf("b1"), LiveMirror.blockersToCancel(30, listOf(boss), 30, 30))
        // Two of his: only as many as the exit needs, newest (first given) first.
        assertEquals(listOf("b1", "b0"), LiveMirror.blockersToCancel(60, listOf(boss, bossOld), 60, 30))
        assertEquals(listOf("b1"), LiveMirror.blockersToCancel(60, listOf(boss, bossOld), 30, 30))
        // Held back only by an order that may not be cancelled: nothing (the app says so instead).
        assertEquals(emptyList<String>(), LiveMirror.blockersToCancel(30, listOf(app), 30, 30))
        // Both: Boss's is cancelled only when that lets the exit sell more than it can now.
        assertEquals(emptyList<String>(), LiveMirror.blockersToCancel(30, listOf(boss, app), 30, 30))
        assertEquals(listOf("b1"), LiveMirror.blockersToCancel(60, listOf(boss, app), 30, 30))
        // Nothing held: nothing to sell, nothing cancelled.
        assertEquals(emptyList<String>(), LiveMirror.blockersToCancel(0, listOf(boss), 30, 30))
        assertEquals(emptyList<String>(), LiveMirror.blockersToCancel(-30, listOf(boss), 30, 30))
        // Part lots: whole lots only.
        assertEquals(listOf("b1"), LiveMirror.blockersToCancel(30, listOf(LiveMirror.Blocker("b1", 10, cancellable = true)), 30, 30))
        assertEquals(emptyList<String>(), LiveMirror.blockersToCancel(30, listOf(LiveMirror.Blocker("z", 0, cancellable = true)), 30, 30))
    }

    /** 19 Nov 2026 (second review): a net short is the arms' only when their own sales today pass their buys and what was carried in. */
    @Test fun aNetShortIsTheArmsOnlyWhenTheySoldBeyondWhatTheyBoughtAndCarried() {
        assertTrue(LiveMirror.armsSoldBeyond(60, 30, 0), "two exits of one lot")
        assertFalse(LiveMirror.armsSoldBeyond(30, 30, 0), "one exit of one lot")
        assertFalse(LiveMirror.armsSoldBeyond(0, 0, 0), "nothing sold")
        // A lot carried from yesterday sold today by the arm (Boss's own short beside it): not the arms'.
        assertFalse(LiveMirror.armsSoldBeyond(30, 0, 30))
        assertTrue(LiveMirror.armsSoldBeyond(60, 0, 30), "sold twice what was carried")
        assertTrue(LiveMirror.armsSoldBeyond(30, 0, -30), "a carried short never adds room")
    }

    /** 19 Nov 2026 (Boss: "Go"): an arm's live buy goes as a marketable LIMIT - the offer plus max(2 ticks, 0.5%), on the tick, capped. */
    @Test fun anEntryLimitIsTheOfferPlusABufferOnTheTickNeverAboveThePaperLimit() {
        assertEquals(201.10, LiveMirror.entryLimit(200.05, 200.0, 0.05, null)!!, 1e-9)        // 200.05 + 1.00 -> 201.05025 -> 201.10
        assertEquals(10.15, LiveMirror.entryLimit(10.05, 10.0, 0.05, null)!!, 1e-9)           // two ticks beat 0.5% on a cheap option
        assertEquals(201.0, LiveMirror.entryLimit(null, 200.0, 0.05, null)!!, 1e-9, "no offer: the last price")
        assertEquals(201.0, LiveMirror.entryLimit(0.0, 200.0, 0.05, null)!!, 1e-9)
        assertEquals(201.0, LiveMirror.entryLimit(Double.NaN, 200.0, 0.05, null)!!, 1e-9)
        assertEquals(200.50, LiveMirror.entryLimit(200.05, 200.0, 0.05, 200.5)!!, 1e-9, "capped by the paper limit")
        assertEquals(201.10, LiveMirror.entryLimit(200.05, 200.0, 0.05, 210.0)!!, 1e-9, "a paper limit above it changes nothing")
        assertEquals(200.50, LiveMirror.entryLimit(200.05, 200.0, 0.05, 200.51)!!, 1e-9, "the cap on its tick, never above it")
        // Never chased: a wide or stale offer is capped at the last price plus 2% (it rests there, cancelled unfilled).
        assertEquals(204.0, LiveMirror.entryLimit(260.0, 200.0, 0.05, null)!!, 1e-9, "last + 2%")
        assertEquals(3.10, LiveMirror.entryLimit(3.20, 3.0, 0.05, null)!!, 1e-9, "a cheap option: last + 2 ticks")
        assertEquals(261.30, LiveMirror.entryLimit(260.0, 0.0, 0.05, null)!!, 1e-9, "no last: the offer alone")
        assertNull(LiveMirror.entryLimit(null, 0.0, 0.05, null))
        assertNull(LiveMirror.entryLimit(null, Double.NaN, 0.05, null))
        assertNull(LiveMirror.entryLimit(0.10, 0.05, 0.05, 0.04), "a paper limit under one tick: no price, never 0.00")
        assertEquals(201.10, LiveMirror.entryLimit(200.05, 200.0, 0.0, null)!!, 1e-9, "a bad tick taken as 0.05")
        assertEquals(5025.0, LiveMirror.entryLimit(5000.0, 5000.0, 1.0, null)!!, 1e-9, "an MCX 1.0 tick: 0.5% beats two ticks")
    }

    @Test fun aTradeNeverSeenHeldIsNotClosedOnALaggingZeroRead() {
        val l = Look(side = 1, qty = 30, held = 0, ltp = 200.0, tick = 0.05, stopTrigger = 170.0, stopResting = true, heldSeen = false)
        assertEquals(Decision(Step.HOLD), LiveMirror.decide(l))
        assertEquals(Step.CLOSED_OUTSIDE, LiveMirror.decide(l.copy(heldSeen = true)).step)
        assertFalse(LiveMirror.zeroLongEnough(null, 100_000))
        assertFalse(LiveMirror.zeroLongEnough(50_000, 100_000))
        assertTrue(LiveMirror.zeroLongEnough(40_000, 100_000))
    }

    /**
     * 18 Nov 2026 (live: R51's FINNIFTY lot and a Liquidity lot booked closed on one positions read while Zerodha still held them):
     * a short read closes a trade only once confirmed - a row for the contract and a sale seen, or 30 s of short reads; a read with
     * no row (a bad or empty read) never counts, whatever else.
     */
    @Test fun aShortPositionsReadClosesATradeOnlyOnceConfirmed() {
        // One read, no sale: never closed at once.
        assertFalse(LiveMirror.shortConfirmed(rowShown = true, saleSeen = false, firstShortMs = 100_000, nowMs = 100_000, unbookedSale = true))
        assertFalse(LiveMirror.shortConfirmed(rowShown = true, saleSeen = false, firstShortMs = null, nowMs = 100_000, unbookedSale = true))
        // A sale not booked yet: still short 29.9 s later, not yet; 30 s later, confirmed.
        assertFalse(LiveMirror.shortConfirmed(rowShown = true, saleSeen = false, firstShortMs = 100_000, nowMs = 129_999, unbookedSale = true))
        assertTrue(LiveMirror.shortConfirmed(rowShown = true, saleSeen = false, firstShortMs = 100_000, nowMs = 130_000, unbookedSale = true))
        // A sale in the order book (Boss's own in Kite) confirms at once.
        assertTrue(LiveMirror.shortConfirmed(rowShown = true, saleSeen = true, firstShortMs = null, nowMs = 100_000, unbookedSale = false))
        // No row for the contract at all (an empty or failed read): never, even with a sale or minutes of such reads.
        assertFalse(LiveMirror.shortConfirmed(rowShown = false, saleSeen = true, firstShortMs = 0, nowMs = 600_000, unbookedSale = true))
        assertFalse(LiveMirror.shortConfirmed(rowShown = false, saleSeen = false, firstShortMs = 0, nowMs = 600_000, unbookedSale = true))
        assertEquals(30_000L, LiveMirror.SHORT_CONFIRM_MS)
    }

    /**
     * 18 Nov 2026 (review F3): with no sale at all in Zerodha's order book left unbooked, 30 s of short reads never drop a held trade:
     * five minutes of them, and Boss is told at 30 s.
     */
    @Test fun withNoSaleAnywhereAShortReadWaitsFiveMinutesAndBossIsTold() {
        assertFalse(LiveMirror.shortConfirmed(true, false, 100_000, 130_000, unbookedSale = false), "30 s, nothing sold: kept")
        assertFalse(LiveMirror.shortConfirmed(true, false, 100_000, 399_999, unbookedSale = false))
        assertTrue(LiveMirror.shortConfirmed(true, false, 100_000, 400_000, unbookedSale = false), "five minutes of reads")
        assertEquals(300_000L, LiveMirror.SHORT_CONFIRM_SLOW_MS)
        assertEquals(30_000L, LiveMirror.shortWaitMs(true)); assertEquals(300_000L, LiveMirror.shortWaitMs(false))
        assertFalse(LiveMirror.shortAlertDue(true, false, 100_000, 129_999, unbookedSale = false), "not before 30 s")
        assertTrue(LiveMirror.shortAlertDue(true, false, 100_000, 130_000, unbookedSale = false))
        assertFalse(LiveMirror.shortAlertDue(true, false, 100_000, 130_000, unbookedSale = true), "a sale explains it: no alarm")
        assertFalse(LiveMirror.shortAlertDue(true, true, 100_000, 130_000, unbookedSale = false))
        assertFalse(LiveMirror.shortAlertDue(false, false, 100_000, 900_000, unbookedSale = false), "no row: no reading")
        assertFalse(LiveMirror.shortAlertDue(true, false, null, 900_000, unbookedSale = false))
    }

    /**
     * 18 Nov 2026 (review F1): an outside sale proves a close only net of Boss's own buys of the contract and of the closes either book
     * already booked from outside since the entry.
     */
    @Test fun anOutsideSaleCoversAShortReadOnlyNetOfRoundTripsAndOfClosesAlreadyBooked() {
        assertTrue(LiveMirror.outsideSaleCovers(outsideSells = 30, outsideBuys = 0, bookedOutside = 0, missing = 30), "Boss sold it in Kite")
        assertFalse(LiveMirror.outsideSaleCovers(30, outsideBuys = 30, bookedOutside = 0, missing = 30), "Boss's own buy and sell: a round trip")
        assertFalse(LiveMirror.outsideSaleCovers(30, 0, bookedOutside = 30, missing = 30), "the ORB arm's lot he sold, already booked there")
        assertTrue(LiveMirror.outsideSaleCovers(60, 0, bookedOutside = 30, missing = 30), "one booked, one still to book")
        assertFalse(LiveMirror.outsideSaleCovers(30, 0, 0, missing = 60), "not enough")
        assertFalse(LiveMirror.outsideSaleCovers(30, 0, 0, missing = 0), "nothing missing")
        assertTrue(LiveMirror.outsideSaleCovers(30, outsideBuys = -5, bookedOutside = -5, missing = 30), "negatives count as none")
    }

    /** 18 Nov 2026 (review F3): an exit-side fill no book has taken, the app's own included, net of round trips. */
    @Test fun aSaleNotBookedYetIsSeenNetOfRoundTripsAndBookedCloses() {
        assertTrue(LiveMirror.unbookedSale(exitFills = 30, outsideBuys = 0, booked = 0))
        assertFalse(LiveMirror.unbookedSale(30, 0, booked = 30), "the sibling's own exit, booked")
        assertFalse(LiveMirror.unbookedSale(30, outsideBuys = 30, booked = 0), "Boss's round trip")
        assertFalse(LiveMirror.unbookedSale(0, 0, 0), "nothing sold")
        assertTrue(LiveMirror.unbookedSale(60, 0, 30))
    }

    /** 18 Nov 2026: a lost entry takes back only what no other trade explains, in whole lots, at most what it asked and what was bought today. */
    @Test fun aLostEntryTakesBackOnlyTheUnexplainedLots() {
        assertEquals(60, LiveMirror.unexplainedQty(held = 60, today = 60, others = 0, asked = 60, lot = 60))
        assertEquals(0, LiveMirror.unexplainedQty(60, 60, others = 60, asked = 60, lot = 60), "another trade explains it")
        assertEquals(30, LiveMirror.unexplainedQty(90, null, 0, asked = 30, lot = 30), "never more than asked")
        assertEquals(0, LiveMirror.unexplainedQty(60, today = 0, others = 0, asked = 60, lot = 60), "carried from an earlier day")
        assertEquals(30, LiveMirror.unexplainedQty(50, null, 0, 60, lot = 30), "whole lots only")
        assertEquals(0, LiveMirror.unexplainedQty(0, null, 30, 30, 30), "nothing held")
        assertEquals(7, LiveMirror.unexplainedQty(7, null, 0, 10, 0), "a lot of 0 counts as 1")
    }

    /** 18 Nov 2026 (review): only what was bought today by no other owner, and held beyond what was carried, can be a lost entry's. */
    @Test fun whatALostEntryCanHaveBoughtToday() {
        assertEquals(60, LiveMirror.boughtTodayCap(listOf(60), overnight = 0, held = 60, otherOwners = 0))
        assertEquals(0, LiveMirror.boughtTodayCap(listOf(60), overnight = 60, held = 60, otherOwners = 0), "carried; today's 60 was a round trip")
        assertEquals(0, LiveMirror.boughtTodayCap(listOf(60), overnight = 0, held = 60, otherOwners = 60), "Boss's own buy in Kite")
        assertEquals(60, LiveMirror.boughtTodayCap(listOf(null), overnight = 0, held = 60, otherOwners = 0), "day quantity not given")
        assertEquals(60, LiveMirror.boughtTodayCap(emptyList(), overnight = -5, held = 60, otherOwners = 0))
        assertEquals(0, LiveMirror.boughtTodayCap(listOf(30, 30), overnight = 0, held = 60, otherOwners = 90), "never below 0")
    }

    @Test fun anOrderTimeAtOrAfterTheEntryOnlyAndAnUnreadableOneNever() {
        val since = LocalDateTime.of(2026, 11, 18, 9, 38, 0)
        assertTrue(LiveMirror.placedSince("2026-11-18 09:38:00", since))
        assertTrue(LiveMirror.placedSince(" 2026-11-18 09:50:12 ", since))
        assertFalse(LiveMirror.placedSince("2026-11-18 09:37:59", since))
        assertFalse(LiveMirror.placedSince("", since))
        assertFalse(LiveMirror.placedSince("18 Nov 09:50", since))
    }

    @Test fun throughAFiredGttsOwnLimit() {
        // A GTT's leg is 5% under its trigger: 170 -> 161.5; through it below that.
        assertTrue(LiveMirror.throughLimit(161.0, 170.0, 161.5, 0.05, 1))
        assertFalse(LiveMirror.throughLimit(162.0, 170.0, 161.5, 0.05, 1))
        assertTrue(LiveMirror.throughLimit(180.0, 170.0, 178.5, 0.05, -1))
        assertFalse(LiveMirror.throughLimit(null, 170.0, 161.5, 0.05, 1))
        assertFalse(LiveMirror.throughLimit(150.0, 170.0, -1.0, 0.05, 1))
        assertTrue(LiveMirror.throughLimit(151.0, 160.0, null, 0.05, 1), "no own limit: the SL's")
        val l = Look(side = 1, qty = 30, held = 30, ltp = 161.0, tick = 0.05, stopTrigger = 170.0, stopResting = true, stopLimit = 161.5)
        assertEquals(Decision(Step.SELL, "stop_run_through", 30), LiveMirror.decide(l))
    }

    @Test fun lateEntriesAndEntriesAgainstTheNetAreRefused() {
        assertNull(LiveMirror.tooLate(at(15, 14), "NFO", "MIS", null))
        assertNotNull(LiveMirror.tooLate(at(15, 15), "NFO", "MIS", null))
        assertNotNull(LiveMirror.tooLate(at(15, 5), "NFO", "MIS", day))
        assertNull(LiveMirror.tooLate(at(15, 20), "NFO", "NRML", null))
        assertNotNull(LiveMirror.tooLate(at(15, 6), "NFO", "NRML", day))
        assertNull(LiveMirror.tooLate(at(23, 0), "MCX", "NRML", day))
        assertNull(LiveMirror.againstNet(1, 0)); assertNull(LiveMirror.againstNet(1, 30)); assertNull(LiveMirror.againstNet(-1, -1))
        assertNotNull(LiveMirror.againstNet(-1, 1)); assertNotNull(LiveMirror.againstNet(1, -2))
    }

    @Test fun aCarriedNseOptionIsSquaredOffAt1505OnItsExpiryDay() {
        assertTrue(LiveMirror.squareOffDue(at(15, 5), "NFO", "NRML", day, day.minusDays(1)))
        assertFalse(LiveMirror.squareOffDue(at(15, 4), "NFO", "NRML", day, day.minusDays(1)))
        assertFalse(LiveMirror.squareOffDue(at(9, 16), "NFO", "NRML", day.plusDays(1), day.minusDays(1)))
        assertFalse(LiveMirror.squareOffDue(at(15, 5), "MCX", "NRML", day, day))
    }

    @Test fun closeJudgedArmsRestOnlyADisasterStop() {
        assertEquals(setOf(HeroRules.ARM.source, HeroTicketRules.SOURCE, Ft3Rules.SOURCE), LiveMirror.ARMS.filter { it.closeStop }.map { it.key }.toSet())
        // 30 Oct (Boss: "1 lot per arm entry, never more unless Boss sets it"): every arm goes live at 1 lot, except ntfy alerts,
        // whose size is Boss's own setting on its page.
        assertEquals(setOf(LiveMirror.NTFY_ALERTS), LiveMirror.ARMS.filter { it.bossLots }.map { it.key }.toSet())
        for (a in LiveMirror.ARMS) assertEquals(if (a.bossLots) 0 else 1, LiveMirror.liveLotCap(a), a.key)
        // 3 Nov (Boss): the indices selected in Bot settings go live; the rest stay in shadow; MCX is not decided here.
        assertEquals(setOf("BANKNIFTY", "SENSEX"), LiveMirror.markets("banknifty, SENSEX,GOLD,"))
        assertEquals(emptySet(), LiveMirror.markets(""))
        assertEquals("-", LiveMirror.marketsKept(emptySet()), "none ticked is kept as a value of its own")
        assertEquals(emptySet(), LiveMirror.markets(LiveMirror.marketsKept(emptySet())))
        assertEquals("BANKNIFTY,NIFTY", LiveMirror.marketsKept(setOf("NIFTY", "BANKNIFTY", "GOLD")))
        assertEquals("BANKNIFTY", LiveMirror.indexOf("BANKNIFTY26NOV55200CE")); assertEquals("NIFTY", LiveMirror.indexOf("NIFTY26N0323300PE"))
        assertEquals("SENSEX", LiveMirror.indexOf("SENSEX26N0576100CE")); assertEquals(null, LiveMirror.indexOf("NIFTYNXT5026NOV70000CE"))
        assertEquals(null, LiveMirror.indexOf("SILVERMIC26NOVFUT"))
        assertTrue(LiveMirror.marketOn("BANKNIFTY", setOf("BANKNIFTY")))
        assertFalse(LiveMirror.marketOn("NIFTY", setOf("BANKNIFTY")))
        assertFalse(LiveMirror.marketOn("MIDCPNIFTY", emptySet()))
        assertTrue(LiveMirror.marketOn("SILVERMIC", emptySet()), "MCX keeps its own switch")
        // 3 Nov: a MARKET order Zerodha blocks (low OI) goes once as a LIMIT at the offer, never over 1% through the last price.
        assertTrue(LiveMirror.marketBlocked("MIS MARKET orders are blocked for this FINNIFTY contract due to its open interest (OI) being less than 100 lots."))
        assertFalse(LiveMirror.marketBlocked("Insufficient funds. Margin required: 64076.00."))
        assertFalse(LiveMirror.marketBlocked(null))
        assertEquals(431.40, LiveMirror.blockedMarketLimit(true, 428.0, 431.40, 415.75)!!, 1e-9)
        assertEquals(431.27, LiveMirror.blockedMarketLimit(true, 427.0, 442.10, 426.70)!!, 1e-9, "a wide offer: capped at 1% over the last")
        assertEquals(429.135, LiveMirror.blockedMarketLimit(true, 427.0, null, null)!!, 1e-9)
        assertEquals(418.0, LiveMirror.blockedMarketLimit(false, 420.0, 431.4, 418.0)!!, 1e-9)
        assertEquals(415.8, LiveMirror.blockedMarketLimit(false, 420.0, null, 400.0)!!, 1e-9)
        assertNull(LiveMirror.blockedMarketLimit(true, 0.0, 431.4, 415.75))
        // 3 Nov: Boss's "live lots per arm trade" (default 1): exactly that many lots live, the paper keeping its own size.
        val ft3Spec = LiveMirror.spec(Ft3Rules.SOURCE)!!
        assertEquals(65, LiveMirror.armLiveQty(1, 65, ft3Spec, 1))
        assertEquals(195, LiveMirror.armLiveQty(1, 65, ft3Spec, 3))
        assertEquals(0, LiveMirror.armLiveQty(0, 65, ft3Spec, 3), "never past the paper being under a lot")
        assertEquals(130, LiveMirror.armLiveQty(9, 65, ft3Spec, 2), "a 9-lot paper ticket at 2 live lots")
        assertEquals(65, LiveMirror.armLiveQty(1, 65, ft3Spec, 0), "within 1..10")
        assertEquals(650, LiveMirror.armLiveQty(1, 65, ft3Spec, 99))
        assertEquals(0, LiveMirror.armLiveQty(1, 0, ft3Spec, 2), "no lot: nothing")
        assertEquals(130, LiveMirror.armLiveQty(2, 65, LiveMirror.spec(LiveMirror.NTFY_ALERTS)!!, 5), "ntfy keeps Boss's own lots")
        assertEquals(" · 3 lots live, the paper trades 1 (3 lots per arm entry live, your Bot settings)", LiveMirror.cutWords(1, 195, 65, 3))
        assertEquals(" · 2 of the paper's 9 lots (2 lots per arm entry live)", LiveMirror.cutWords(9, 130, 65, 2))
        assertEquals(65, LiveMirror.liveQty(9, 65, LiveMirror.liveLotCap(LiveMirror.spec(Ft3Rules.SOURCE)!!)), "FT3: 1 lot of NIFTY")
        assertEquals(20, LiveMirror.liveQty(12, 20, LiveMirror.liveLotCap(LiveMirror.spec(HeroRules.ARM.source)!!)), "Hero: 1 lot of SENSEX")
        assertEquals(130, LiveMirror.liveQty(2, 65, LiveMirror.liveLotCap(LiveMirror.spec(LiveMirror.NTFY_ALERTS)!!)), "ntfy: Boss's own lots")
        // 21 Oct: FT3 is mirrored like every paper arm - "Trade live" on (Boss asked for it live). 30 Oct: its Shadow starts off.
        val ft3 = LiveMirror.spec(Ft3Rules.SOURCE)!!
        assertEquals(LiveMirror.FT3, ft3.family); assertEquals(Ft3Rules.LABEL, ft3.label)
        assertTrue(ft3.defaultOn && LiveMirror.on(Ft3Rules.SOURCE, emptyMap()))
        assertFalse(LiveMirror.shadowOn(Ft3Rules.SOURCE, emptyMap()))
        assertEquals("MIS", ft3.product); assertEquals(LiveMirror.Rest.SL, ft3.rest); assertFalse(ft3.safety)
        assertTrue("option chain" in ft3.signal)
        assertEquals(4.0, LiveMirror.disasterLevel(20.0, 1, 0.05)!!, 1e-9)
        assertEquals(36.0, LiveMirror.disasterLevel(20.0, -1, 0.05)!!, 1e-9)
        assertNull(LiveMirror.disasterLevel(0.1, 1, 0.05))
        assertTrue(LiveMirror.spec(LiveMirror.SHADOW_PROMOTED)!!.safety)
    }

    // ---- final review F4: shadow P&L no better than live -------------------------------------------------------------------

    @Test fun aShadowMarketFillPaysTheAskOrGetsTheBidNeverBetterThanTheMeasuredSlippage() {
        // A real book: a buy at the ask, a sale at the bid.
        assertEquals(200.05, LiveMirror.shadowFill(true, 200.0, 199.95, 200.05, 0.05, 0.0016, 0.0), 1e-9)
        assertEquals(199.95, LiveMirror.shadowFill(false, 200.0, 199.95, 200.05, 0.05, 0.0016, 0.0), 1e-9)
        // No book (or a junk one): the last moved by the default half-spread, rounded against the order.
        assertEquals(200.35, LiveMirror.shadowFill(true, 200.0, null, null, 0.05, 0.0016, 0.0), 1e-9)
        assertEquals(199.65, LiveMirror.shadowFill(false, 200.0, null, 200.05, 0.05, 0.0016, 0.0), 1e-9)
        assertEquals(200.35, LiveMirror.shadowFill(true, 200.0, 100.0, 300.0, 0.05, 0.0016, 0.0), 1e-9)
        // The measured live slippage when it is worse than the touch (not added to it: it already holds the spread).
        assertEquals(201.0, LiveMirror.shadowFill(true, 200.0, 199.95, 200.05, 0.05, 0.0016, 0.005), 1e-9)
        assertEquals(199.0, LiveMirror.shadowFill(false, 200.0, 199.95, 200.05, 0.05, 0.0016, 0.005), 1e-9)
        assertEquals(200.05, LiveMirror.shadowFill(true, 200.0, 199.95, 200.05, 0.05, 0.0016, -0.01), 1e-9, "a better measured fill never helps")
        // Junk: a NaN slippage is none; no last price uses the book's mid; never under one tick.
        assertEquals(200.05, LiveMirror.shadowFill(true, 200.0, 199.95, 200.05, 0.05, Double.NaN, Double.NaN), 1e-9)
        assertEquals(200.05, LiveMirror.shadowFill(true, 0.0, 199.95, 200.05, 0.05, 0.0016, 0.0), 1e-9)
        assertTrue(LiveMirror.shadowFill(true, 0.0, null, null, 0.05, 0.0016, 0.0) <= 0.0)
        assertEquals(0.05, LiveMirror.shadowFill(false, 0.05, null, null, 0.05, 0.5, 0.0), 1e-9)
    }

    @Test fun aShadowStopIsReachedByAWickInsideTheMinuteAndFillsAtItsTriggerLessTheSlipNeverPastItsLimit() {
        // The price back above the stop now, but the minute's low went through it: the resting SL would have filled.
        assertTrue(LiveMirror.shadowStopReached(175.0, 168.0, 170.0, 1))
        assertFalse(LiveMirror.shadowStopReached(175.0, 171.0, 170.0, 1))
        assertFalse(LiveMirror.shadowStopReached(175.0, null, 170.0, 1))
        assertTrue(LiveMirror.shadowStopReached(169.0, null, 170.0, 1))
        assertFalse(LiveMirror.shadowStopReached(null, null, 170.0, 1))
        assertFalse(LiveMirror.shadowStopReached(160.0, 150.0, null, 1))
        // A short's stop above: its high.
        assertTrue(LiveMirror.shadowStopReached(95.0, 101.0, 100.0, -1))
        assertFalse(LiveMirror.shadowStopReached(95.0, 99.0, 100.0, -1))
        // Its fill: the trigger less the slip, on the tick against the order, never past the SL's limit (161.50 for 170).
        assertEquals(169.7, LiveMirror.shadowStopFill(170.0, 0.05, 1, 0.0016), 1e-9)
        assertEquals(170.0, LiveMirror.shadowStopFill(170.0, 0.05, 1, 0.0), 1e-9)
        assertEquals(161.5, LiveMirror.shadowStopFill(170.0, 0.05, 1, 0.2), 1e-9)
        assertEquals(170.0, LiveMirror.shadowStopFill(170.0, 0.05, 1, Double.NaN), 1e-9)
        // A short buys back above its trigger, never past its limit (105 for 100).
        assertEquals(100.2, LiveMirror.shadowStopFill(100.0, 0.05, -1, 0.0016), 1e-9)
        assertEquals(105.0, LiveMirror.shadowStopFill(100.0, 0.05, -1, 0.3), 1e-9)
        assertTrue(LiveMirror.SHADOW_BASIS.contains("ask") && LiveMirror.SHADOW_BASIS.contains("bid") && LiveMirror.SHADOW_BASIS.contains("charges"))
    }

    @Test fun blockedMarketExitGoesAsALimitOnTheTick() {
        val sell = Kite.Order("FINNIFTY26NOV26500PE", Kite.Side.SELL, 60, 60, "MIS", "MARKET", null, 0.05, "NFO", LiveMirror.TAG)
        val l = LiveMirror.blockedMarketExit(sell, 391.30, ask = 392.0, bid = 389.85)!!
        assertEquals("LIMIT", l.orderType); assertEquals(389.85, l.price!!, 1e-9)
        assertEquals(sell.copy(orderType = "LIMIT", price = l.price), l, "only the type and the price change")
        // No book side: the last less 0.5%, on the tick, down for a sale (391.30 x 0.995 = 389.3435 -> 389.30).
        assertEquals(389.30, LiveMirror.blockedMarketExit(sell, 391.30)!!.price!!, 1e-9)
        // A bid far below: never more than 1% under the last (387.387 -> 387.35).
        assertEquals(387.35, LiveMirror.blockedMarketExit(sell, 391.30, bid = 300.0)!!.price!!, 1e-9)
        // A buy back (a short's exit): at the offer, on the tick, up.
        val buy = sell.copy(side = Kite.Side.BUY)
        assertEquals(392.0, LiveMirror.blockedMarketExit(buy, 391.30, ask = 392.0, bid = 389.85)!!.price!!, 1e-9)
        // Nothing to price, or not a MARKET order: none.
        assertNull(LiveMirror.blockedMarketExit(sell, null))
        assertNull(LiveMirror.blockedMarketExit(sell, 0.0))
        assertNull(LiveMirror.blockedMarketExit(sell.copy(orderType = "LIMIT", price = 390.0), 391.30))
        assertNull(LiveMirror.blockedMarketExit(sell.copy(tickSize = 0.05), 0.04), "a price that rounds to zero")
    }

    @Test fun sameContractIsLoggedOnlyWhenAnotherArmHoldsIt() {
        val w = LiveMirror.sameContractWords("R72 Breadth Donchian", "NIFTY26N0923900CE", listOf("R51 Donchian 20", "R51 Donchian 20"))!!
        assertTrue(w.startsWith("NIFTY26N0923900CE is already held live by R51 Donchian 20 (the same contract"))
        assertTrue(w.endsWith("Shadow only: logged, nothing changed."), "never says it skipped")
        assertNull(LiveMirror.sameContractWords("R72 Breadth Donchian", "X", emptyList()))
        assertNull(LiveMirror.sameContractWords("R72 Breadth Donchian", "X", listOf("R72 Breadth Donchian", " ")), "its own or a blank label is not another arm")
        assertTrue(LiveMirror.sameContractWords("A", "X", listOf("B", "C"))!!.contains("held live by B, C"))
    }

}
