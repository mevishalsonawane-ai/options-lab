package com.optionslab.ira

import com.optionslab.engine.orb.BreadthDonchianArm
import com.optionslab.engine.orb.DonchianArm
import com.optionslab.engine.orb.OovArm
import com.optionslab.engine.orb.PassedArms
import com.optionslab.engine.orb.Solo2
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * Jarvis on the passed-research paper arms and the shadow Watchlist ([PassedArmsTalk], 15 Oct): which questions are his, that
 * a sentence with something to do never is, and that every answer carries its label ("Passed research ... paper only";
 * "shadow, not traded; information only, not a trade signal"; C4 NON-DEFAULT), the index reported apart and the bar. The
 * change log's entries for them ([AutoChange.passedArmOn] / [AutoChange.passedArmOff]): paper, Boss's, no PIN.
 */
class PassedArmsTalkTest {
    @Test fun whichQuestionsAreHis() {
        assertEquals(PassedArmsTalk.Topic.DONCHIAN, PassedArmsTalk.asked("how is the donchian arm doing"))
        assertEquals(PassedArmsTalk.Topic.DONCHIAN, PassedArmsTalk.asked("R51 donchian kaisa chal raha hai"))
        assertEquals(PassedArmsTalk.Topic.OOV, PassedArmsTalk.asked("what did open outside value do today"))
        assertEquals(PassedArmsTalk.Topic.OOV, PassedArmsTalk.asked("how is the R52 arm doing"))
        assertEquals(PassedArmsTalk.Topic.SOLO2, PassedArmsTalk.asked("how is Solo 2.0 doing"))
        assertEquals(PassedArmsTalk.Topic.SOLO2, PassedArmsTalk.asked("solo two ne aaj kya kiya"))
        assertEquals(PassedArmsTalk.Topic.WATCHLIST, PassedArmsTalk.asked("what's on the watchlist"))
        assertEquals(PassedArmsTalk.Topic.WATCHLIST, PassedArmsTalk.asked("how are the near misses doing"))
        assertEquals(PassedArmsTalk.Topic.ALL, PassedArmsTalk.asked("how are the passed arms doing"))
        // 16 Oct (R72): the breadth arm is its own topic, never plain Donchian's.
        assertEquals(PassedArmsTalk.Topic.BREADTH, PassedArmsTalk.asked("how is breadth donchian doing"))
        assertEquals(PassedArmsTalk.Topic.BREADTH, PassedArmsTalk.asked("how is the breadth donchian arm doing today"))
        assertEquals(PassedArmsTalk.Topic.BREADTH, PassedArmsTalk.asked("R72 breadth kaisa chal raha hai"))
        assertEquals(PassedArmsTalk.Topic.BREADTH, PassedArmsTalk.asked("how is the r72 arm doing"))
        assertNull(PassedArmsTalk.asked("switch off breadth donchian"))
        assertNull(PassedArmsTalk.asked("what is market breadth"))
        // Not his: plain Solo, the Donchian channel itself, anything with something to do.
        for (q in listOf("what did solo do today", "how is solo doing", "what is a donchian channel", "explain the donchian indicator",
            "switch off the donchian arm", "turn off solo 2.0", "add nifty to my watchlist", "remove the watchlist", "stop open outside value",
            "how is nifty doing", "donchian", "what is in my watchlist"))
            assertNull(PassedArmsTalk.asked(q), q)
    }

    private val arm = PassedArmsTalk.Arm(DonchianArm.SOURCE, true, listOf("NIFTY26OCT25150CE 1 lot @ 120.00 → 150.00 (target), +₹1,800"),
        3, 2_500.0, 2, 1, 1_200.0, "Forward test: 3 of 40 paper trades, net ₹2,500 after charges, at twice the spread ₹2,100")

    @Test fun donchiansSupertrendFilterIsSaidWhenOnAndNotWhenOff() {
        // 16 Oct (R73 review): Jarvis says R51's rules with the Supertrend filter and its record when it is on; the plain rules when off.
        val on = PassedArmsTalk.answer(PassedArmsTalk.Topic.DONCHIAN, PassedArmsTalk.Facts(listOf(arm.copy(stOn = true)), emptyList(), true))
        assertTrue(DonchianArm.ST_RULE in on && DonchianArm.ST_UNJUDGED_RULE in on && DonchianArm.ST_RECORD in on, on)
        val off = PassedArmsTalk.answer(PassedArmsTalk.Topic.DONCHIAN, PassedArmsTalk.Facts(listOf(arm), emptyList(), true))
        assertFalse("Supertrend" in off, off)
        assertTrue(DonchianArm.RULES in off, off)
        // The short answer (all arms) still names it; the breaks it could not judge today are said (one, then several).
        val all = PassedArmsTalk.answer(PassedArmsTalk.Topic.ALL, PassedArmsTalk.Facts(listOf(arm.copy(stOn = true, stUnjudged = 1)), emptyList(), true))
        assertTrue("Its Supertrend (10, 3) filter is on for new breaks (paper only)." in all, all)
        assertTrue("Today Supertrend could not judge 1 break (no earlier session in), so it was not taken." in all, all)
        val two = PassedArmsTalk.armWords(arm.copy(stOn = true, stUnjudged = 2))
        assertTrue("could not judge 2 breaks (no earlier session in), so they were not taken." in two, two)
        // Never on another arm, nor with the filter off.
        assertFalse("Supertrend" in PassedArmsTalk.armWords(arm.copy(source = BreadthDonchianArm.SOURCE, stOn = true, stUnjudged = 3)))
        assertFalse("Supertrend" in PassedArmsTalk.armWords(arm.copy(stUnjudged = 3), full = false))
    }

    @Test fun eachArmIsSaidWithItsLabelRulesRecordAndBar() {
        val w = PassedArmsTalk.answer(PassedArmsTalk.Topic.DONCHIAN, PassedArmsTalk.Facts(listOf(arm), emptyList(), true))
        assertTrue(w.startsWith("R51 Donchian 20: on (paper book; live through your live gates). Passed research (R51/R52/R57/R72) — paper book; its live copy follows its own Trade live and Shadow switches. "), w)
        for (x in listOf(DonchianArm.RULES, "Signal: the index's own bars", "Today: NIFTY26OCT25150CE", "3 trades, 2 won, +₹2,500 after charges",
            "FINNIFTY apart: 1 trade, +₹1,200", "Forward test: 3 of 40", "40 paper trades", DonchianArm.RECORD)) assertTrue(x in w, x)
        val oov = arm.copy(source = OovArm.SOURCE, on = false, todayLines = emptyList(), closed = 0, pausedWhy = "net −₹500 at 40 trades")
        val o = PassedArmsTalk.answer(PassedArmsTalk.Topic.OOV, PassedArmsTalk.Facts(listOf(oov), emptyList(), true))
        assertTrue(o.startsWith("R52 Open outside value: off - runs in shadow (would-be trades, nothing bought) (it switched itself off: net −₹500 at 40 trades)."), o)
        for (x in listOf(OovArm.STOP_ADDED, "No trade today.", "no closed trade yet", "MIDCPNIFTY apart")) assertTrue(x in o, x)
        val s = arm.copy(source = Solo2.SOURCE, on = null, scores = listOf("S3 MIDCPNIFTY call 0.5123: bought"))
        val so = PassedArmsTalk.answer(PassedArmsTalk.Topic.SOLO2, PassedArmsTalk.Facts(listOf(s), emptyList(), true, modelLoaded = false))
        for (x in listOf("Solo 2.0: its switch could not be read just now", "Today's candidates: S3 MIDCPNIFTY call 0.5123: bought", "60 trades",
            Solo2.RETRAIN_TODO, "Its model is not loaded yet")) assertTrue(x in so, x)
        // A book that could not be read is said so.
        assertTrue(PassedArmsTalk.answer(PassedArmsTalk.Topic.SOLO2, PassedArmsTalk.Facts(emptyList(), emptyList(), null)).startsWith("I could not read Solo 2.0"))
        assertTrue(PassedArmsTalk.answer(PassedArmsTalk.Topic.OOV, PassedArmsTalk.Facts(emptyList(), emptyList(), null)).contains("could not read"))
        assertTrue(PassedArmsTalk.answer(PassedArmsTalk.Topic.DONCHIAN, PassedArmsTalk.Facts(emptyList(), emptyList(), null)).contains("could not read"))
    }

    /** 16 Oct (R72, Boss: "Okay add it"): its label, rules, risk line, record and the comparison with Donchian on the same days. */
    @Test fun breadthDonchianIsSaidWithItsRiskAndTheComparison() {
        val b = arm.copy(source = BreadthDonchianArm.SOURCE, todayLines = emptyList(), closed = 0)
        val cmp = BreadthDonchianArm.comparison(java.time.LocalDate.of(2026, 10, 16), listOf(900.0), listOf(-300.0, 500.0), listOf(-300.0))
        val w = PassedArmsTalk.answer(PassedArmsTalk.Topic.BREADTH, PassedArmsTalk.Facts(listOf(arm, b), emptyList(), true, comparison = cmp))
        assertTrue(w.startsWith("R72 Breadth Donchian: on (paper book; live through your live gates). Passed research (R51/R52/R57/R72) — paper book; its live copy follows its own Trade live and Shadow switches. "), w)
        for (x in listOf(BreadthDonchianArm.RULES, BreadthDonchianArm.RISK, BreadthDonchianArm.RECORD, "Signal: the index's own bars", "FINNIFTY apart",
            "Forward test", "since 16 Oct: R72 Breadth Donchian 1 trade, +₹900; R51 Donchian 20 2 trades, +₹200",
            "Donchian's trades breadth did not confirm: 1 trade, −₹300")) assertTrue(x in w, x)
        assertTrue(w.endsWith("$cmp."), w)
        assertTrue(PassedArmsTalk.answer(PassedArmsTalk.Topic.BREADTH, PassedArmsTalk.Facts(listOf(arm), emptyList(), true)).contains("could not read"))
        // The round-up carries the comparison once; plain Donchian's answer never.
        val all = PassedArmsTalk.answer(PassedArmsTalk.Topic.ALL, PassedArmsTalk.Facts(listOf(arm, b), emptyList(), true, comparison = cmp))
        assertTrue("R72 Breadth Donchian: on (paper book; live through your live gates)" in all && cmp in all, all)
        assertFalse(cmp in PassedArmsTalk.answer(PassedArmsTalk.Topic.DONCHIAN, PassedArmsTalk.Facts(listOf(arm, b), emptyList(), true, comparison = cmp)))
        // Its change-log entry says Boss's words, paper only, no PIN.
        val on = AutoChange.passedArmOn(BreadthDonchianArm.SOURCE, BreadthDonchianArm.LABEL, BreadthDonchianArm.RESEARCH_ID, "your \"Okay add it\" (16 Oct, after R72)")
        assertEquals("paperarm:r72_breadth_donchian", on.target)
        assertTrue(on.reason.startsWith("your \"Okay add it\" (16 Oct, after R72): R72 Breadth Donchian passed every research gate"), on.reason)
        assertEquals(AutoChange.Scope.PAPER, on.scope); assertFalse(AutoChange.undoNeedsPin(on)); assertTrue(AutoChange.bossOwn(on.kind))
    }

    /** 16 Oct (R72 review): Boss switching R72 back on from its row says his "Okay add it", never the 15 Oct "Both". */
    @Test fun eachArmsSwitchOnNamesItsOwnChoice() {
        val r72 = AutoChange.passedArmOn(BreadthDonchianArm.SOURCE, BreadthDonchianArm.LABEL, BreadthDonchianArm.RESEARCH_ID)
        assertTrue(r72.reason.startsWith("your \"Okay add it\" (16 Oct, after R72): "), r72.reason)
        assertFalse("Both" in r72.reason, r72.reason)
        assertEquals(AutoChange.CHOICE_BREADTH, AutoChange.passedArmChoice(BreadthDonchianArm.SOURCE))
        for (s in listOf(DonchianArm.SOURCE, OovArm.SOURCE, Solo2.SOURCE)) {
            assertEquals(AutoChange.CHOICE_BOTH, AutoChange.passedArmChoice(s))
            assertTrue(AutoChange.passedArmOn(s, "x", "R").reason.startsWith("your \"Both\" (15 Oct): "))
        }
    }

    @Test fun theWatchlistIsSaidAsShadowWithC4MarkedNonDefault() {
        val w = PassedArmsTalk.answer(PassedArmsTalk.Topic.WATCHLIST, PassedArmsTalk.Facts(emptyList(), listOf("R52 R4-8 Gann swing break: 2 shadow trades"), false))
        assertTrue(w.startsWith("The Watchlist (shadow, not traded; information only, not a trade signal), switched off: "), w)
        for (x in listOf("R47 C4 BANKNIFTY high PCR (R47 (C4), NON-DEFAULT (option-chain signal))", "R52 R4-8 Gann swing break: 2 shadow trades",
            "net > 0", "M4", "MA2")) assertTrue(x in w, x)
        assertTrue(PassedArmsTalk.answer(PassedArmsTalk.Topic.WATCHLIST, PassedArmsTalk.Facts(emptyList(), emptyList(), true)).contains("No shadow trade yet."))
        val all = PassedArmsTalk.answer(PassedArmsTalk.Topic.ALL, PassedArmsTalk.Facts(listOf(arm), emptyList(), true))
        assertTrue(all.contains("R51 Donchian 20: on (paper book; live through your live gates)") && all.contains("The Watchlist (") && !all.contains(DonchianArm.RULES))
        assertEquals("Unlock the phone for that, Boss.", PassedArmsTalk.LOCKED)
    }

    @Test fun theExitsNewTradesEnterWithAreSaid() {
        // 16 Oct (R66 L25, Boss's choice): the lock with the +5% step; the lock alone; neither.
        val both = PassedArmsTalk.exitsWords(lockOn = true, l25On = true)
        for (x in listOf("+5% locked once +25%", "breakeven once +30% (never below the +5%)", "+30% once +60%", "+60% once +100%", "no fixed target",
            "your choice", "not proven", "paper only", "S1 keeps its index exits", "Open trades keep the exits they entered with")) assertTrue(x in both, x)
        val a4 = PassedArmsTalk.exitsWords(lockOn = true, l25On = false)
        assertTrue("breakeven locked once +30%" in a4 && "+25%" !in a4, a4)
        assertTrue("research's own stop, target and time exit" in PassedArmsTalk.exitsWords(false, false))
        assertTrue("acts only with the 30-60-100 lock" in PassedArmsTalk.exitsWords(false, true))
        assertEquals("breakeven locked once +30%, +30% once +60%, +60% once +100%", PassedArmsTalk.ladderWords(false))
        // Jarvis says them after the arm's own words, and once in the round-up.
        val w = PassedArmsTalk.answer(PassedArmsTalk.Topic.DONCHIAN, PassedArmsTalk.Facts(listOf(arm), emptyList(), true, exits = both))
        assertTrue(w.endsWith(" $both."), w)
        val all = PassedArmsTalk.answer(PassedArmsTalk.Topic.ALL, PassedArmsTalk.Facts(listOf(arm), emptyList(), true, exits = both))
        assertEquals(1, Regex(Regex.escape("+5% locked once +25%")).findAll(all).count())
        assertFalse("New trades' exits" in PassedArmsTalk.answer(PassedArmsTalk.Topic.DONCHIAN, PassedArmsTalk.Facts(listOf(arm), emptyList(), true)))
    }

    @Test fun theChangeLogEntriesArePaperBossOwnAndNeedNoPin() {
        val on = AutoChange.passedArmOn(DonchianArm.SOURCE, DonchianArm.LABEL, DonchianArm.RESEARCH_ID)
        assertEquals(AutoChange.Kind.PAPER_ARM_ON, on.kind)
        assertEquals("paperarm:r51_donchian20", on.target)
        assertEquals(AutoChange.SWITCHED_OFF to AutoChange.ON, on.from to on.to)
        assertEquals(AutoChange.Scope.PAPER, on.scope)
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(on))
        assertTrue(AutoChange.bossOwn(on.kind))
        assertFalse(AutoChange.undoNeedsPin(on))
        assertTrue(on.reason.contains("passed every research gate (R51 (R44-donchian20-RT))") && on.reason.contains("never live"))
        val off = AutoChange.passedArmOff(Solo2.SOURCE, Solo2.LABEL, "a drawdown of −₹26,000")
        assertEquals(AutoChange.ON to AutoChange.SWITCHED_OFF, off.from to off.to)
        assertEquals(AutoChange.Risk.LOWER, AutoChange.riskOf(off))
        assertFalse(AutoChange.undoNeedsPin(off))
        assertTrue(off.reason.contains("switched itself off") && off.reason.contains("your choice"))
        assertEquals("Solo 2.0's switch (paper)", off.what)
        // Its undo is the arm back on: a paper raise, Boss's tap, no PIN.
        assertEquals(AutoChange.ON, AutoChange.inverse(off, "").to)
        // 15 Nov: the timeline says who switched it off - its forward-test bar, not Boss; Boss's own flips stay "You".
        assertTrue(AutoChange.byForwardBar(off)); assertFalse(AutoChange.byForwardBar(on))
        val day = java.time.LocalDate.of(2026, 11, 2)
        val (b1, e1) = AutoChange.record(AutoChange.Book(), off, AutoChange.Status.KEPT, 1_000L, day)
        val (b2, e2) = AutoChange.record(b1, on, AutoChange.Status.KEPT, 2_000L, day, by = "your choice")
        val items = ChangeTimeline.fromAutopilot(b2, day)
        assertEquals(ChangeTimeline.FORWARD_BAR_AGENT, items.single { it.key == e1.id }.agent)
        assertEquals("You (logged by Autopilot)", items.single { it.key == e2.id }.agent)
        assertTrue(items.single { it.key == e1.id }.own, "its undo rules stay Boss's")
    }

    /** 19 Oct (Boss: "Yes, keep only breadth donchain"): record only is said by Jarvis, and its change-log entry is paper, Boss's, no PIN. */
    @Test fun recordOnlyIsSaidAndItsChangeLogEntryLowersRiskAndUndoesBackOn() {
        val rec = arm.copy(on = false, recordOnly = true, wouldBe = 2, wouldBeNet = -1_500.0)
        val w = PassedArmsTalk.answer(PassedArmsTalk.Topic.DONCHIAN, PassedArmsTalk.Facts(listOf(rec), emptyList(), true))
        assertTrue(w.startsWith("R51 Donchian 20: off - runs in shadow (would-be trades, nothing bought). "), w)
        assertTrue("(of them 2 would-be, never bought: −₹1,500)" in w, w)
        assertTrue(PassedArmsTalk.armWords(rec, full = false).startsWith("R51 Donchian 20: off - runs in shadow (would-be trades, nothing bought)."))
        // 30 Oct: off is always shadow now (record only and off are one); no would-be count words without would-be trades.
        assertTrue(PassedArmsTalk.armWords(arm.copy(on = false)).startsWith("R51 Donchian 20: off - runs in shadow (would-be trades, nothing bought)."))
        assertFalse("would-be" in PassedArmsTalk.armWords(arm))
        val c = AutoChange.passedArmRecordOnly(DonchianArm.SOURCE, DonchianArm.LABEL, AutoChange.ON, AutoChange.CHOICE_KEEP_BREADTH)
        assertEquals(AutoChange.Kind.PAPER_ARM_ON, c.kind)
        assertEquals("paperarm:r51_donchian20", c.target)
        assertEquals(AutoChange.ON to AutoChange.RECORD_ONLY, c.from to c.to)
        assertEquals(AutoChange.Scope.PAPER, c.scope)
        assertEquals(AutoChange.Risk.LOWER, AutoChange.riskOf(c))
        assertTrue(AutoChange.bossOwn(c.kind))
        assertFalse(AutoChange.undoNeedsPin(c))
        assertTrue(c.reason.startsWith("your \"Yes, keep only breadth donchain\" (19 Oct): R51 Donchian 20 set to record only"), c.reason)
        assertTrue("nothing is bought" in c.reason && "never live" in c.reason, c.reason)
        // Its undo puts it back on (a paper raise, no PIN); from off, back off.
        assertEquals(AutoChange.ON, AutoChange.inverse(c, "").to)
        assertEquals(AutoChange.SWITCHED_OFF, AutoChange.inverse(AutoChange.passedArmRecordOnly(OovArm.SOURCE, OovArm.LABEL, AutoChange.SWITCHED_OFF, "your choice"), "").to)
    }

    /** 1 Dec 2026 (Boss's exception): R52's step-lock exit is said, labelled, while it is on - never for another arm, never when off. */
    @Test fun r52sStepLockExitIsSaidLabelledWhileOn() {
        val oov = arm.copy(source = OovArm.SOURCE)
        val on = PassedArmsTalk.armWords(oov.copy(r52StepLock = true))
        assertTrue("failed gates, Boss's exception" in on && com.optionslab.engine.orb.R52StepLock.RULE in on && com.optionslab.engine.orb.R52StepLock.RECORD in on, on)
        assertTrue(com.optionslab.engine.orb.R52StepLock.LABEL in PassedArmsTalk.armWords(oov.copy(r52StepLock = true), full = false))
        assertFalse("step-lock exit" in PassedArmsTalk.armWords(oov))
        assertFalse("step-lock exit" in PassedArmsTalk.armWords(arm.copy(r52StepLock = true)))
    }

    /** 1 Dec 2026 (Boss's exception): R51 V3 is said, labelled, while it is on - never for another arm, never when off. */
    @Test fun r51V3IsSaidLabelledWhileOn() {
        val on = PassedArmsTalk.armWords(arm.copy(r51V3 = true))
        assertTrue("failed gates, Boss's exception" in on && com.optionslab.engine.orb.R51V3.RULE in on && com.optionslab.engine.orb.R51V3.RECORD in on, on)
        val short = PassedArmsTalk.armWords(arm.copy(r51V3 = true), full = false)
        assertTrue(com.optionslab.engine.orb.R51V3.LABEL in short && com.optionslab.engine.orb.R51V3.RECORD !in short, short)
        assertFalse("R51 V3" in PassedArmsTalk.armWords(arm))
        assertFalse("R51 V3" in PassedArmsTalk.armWords(arm.copy(source = OovArm.SOURCE, r51V3 = true)))
    }

    /** 1 Dec 2026 (Boss's exception): the R72 combo is said, labelled, while it is on - R72 only, never when off. Jarvis only says it. */
    @Test fun theR72ComboIsSaidLabelledWhileOn() {
        val r72 = arm.copy(source = com.optionslab.engine.orb.BreadthDonchianArm.SOURCE)
        val on = PassedArmsTalk.armWords(r72.copy(r72Combo = true))
        assertTrue("failed gates, Boss's exception" in on && com.optionslab.engine.orb.R72Combo.RULE in on && com.optionslab.engine.orb.R72Combo.RECORD in on &&
            com.optionslab.engine.orb.R72Combo.STOP_RECORD in on, on)
        val short = PassedArmsTalk.armWords(r72.copy(r72Combo = true), full = false)
        assertTrue(com.optionslab.engine.orb.R72Combo.LABEL in short && com.optionslab.engine.orb.R72Combo.RECORD !in short, short)
        assertFalse("R72 combo" in PassedArmsTalk.armWords(r72))
        assertFalse("R72 combo" in PassedArmsTalk.armWords(arm.copy(r72Combo = true)), "never on another arm")
    }

    // ---- 11 Dec 2026: "AI picks, small target (R250)" ([com.optionslab.engine.orb.AiSelArm]) ---------------------------------

    private val ai = PassedArmsTalk.Arm(com.optionslab.engine.orb.AiSelArm.SOURCE, true, listOf("NIFTY26DEC25050CE 65 @ 100.00 → 110.00 (target) · +₹610"),
        4, 1_250.0, 3, 0, 0.0, "Forward test: 4 of 40 paper trades, net ₹1,250 after charges, at twice the spread ₹900",
        inputs = listOf("model read", "20 earlier sessions in", "NSE's participant file of 2026-12-10 read"))

    @Test fun theAiArmIsAskedAboutByItsOwnNamesAndNeverByAnAction() {
        for (q in listOf("how is the ai arm doing", "what did the AI picks arm do today", "how is r250 doing", "ai selector kaisa chal raha hai",
            "how is the small target arm doing"))
            assertEquals(PassedArmsTalk.Topic.AISEL, PassedArmsTalk.asked(q), q)
        // A sentence with something to do is never read here (nothing is switched by a question), and his other topics stay theirs.
        for (q in listOf("switch on the ai arm", "turn off r250", "start the ai picks arm", "buy what the ai arm picks", "enable ai selector"))
            assertNull(PassedArmsTalk.asked(q), q)
        assertNull(PassedArmsTalk.asked("are ai trades live"), "the AI-trades-go-live setting is not this arm")
        assertEquals(PassedArmsTalk.Topic.DONCHIAN, PassedArmsTalk.asked("how is the donchian arm doing"))
        assertEquals(PassedArmsTalk.Topic.SOLO2, PassedArmsTalk.asked("how is Solo 2.0 doing"))
        assertEquals(PassedArmsTalk.Topic.ALL, PassedArmsTalk.asked("how are the passed arms doing"))
    }

    @Test fun theAiArmSaysWhatItIsItsRecordThatItIsAForwardTestAndHowItGoesLive() {
        val a = com.optionslab.engine.orb.AiSelArm
        val w = PassedArmsTalk.answer(PassedArmsTalk.Topic.AISEL, PassedArmsTalk.Facts(listOf(arm, ai), emptyList(), true,
            exits = PassedArmsTalk.exitsWords(true, true)))
        assertTrue(w.startsWith("${a.LABEL}: on (paper book; live through your live gates). ${a.PASSED}. ${a.WHAT}. "), w)
        for (x in listOf(a.RULES, a.RECORD, a.LIVE_WORDS, PassedArms.SIGNAL_INDEX, PassedArms.ForwardBar.BAR, "paper / forward test",
            "Today: NIFTY26DEC25050CE", "Forward test: 4 of 40",
            // 11 Dec 2026 (the safety review): its record is its own-book trades - count, net after charges, how many won - and where they are kept.
            "Its own record: 4 trades, 3 won, +₹1,250 after charges (75%), kept in its own paper book - not in the paper account's P&L. ",
            "Its inputs today: model read; 20 earlier sessions in; NSE's participant file of 2026-12-10 read."))
            assertTrue(x in w, "$x\n$w")
        // Its own exits, never the 30-60-100 ladder's words; its own label, never the four's; no index reported apart; never Solo 2.0's words.
        assertFalse("breakeven locked once" in w || "+5% locked once +25%" in w, w)
        assertFalse(PassedArms.PASSED in w, w)
        assertFalse(" apart: " in w, w)
        assertFalse(Solo2.LABEL in w || Solo2.RECORD in w || Solo2.RETRAIN_TODO in w, w)
        assertEquals(a.PASSED, PassedArmsTalk.passed(a.SOURCE))
        for (s in listOf(DonchianArm.SOURCE, BreadthDonchianArm.SOURCE, OovArm.SOURCE, Solo2.SOURCE)) assertEquals(PassedArms.PASSED, PassedArmsTalk.passed(s))
        // Off: it runs in shadow, said so; its switch unread: said so; its book unread: said so.
        val off = PassedArmsTalk.armWords(ai.copy(on = false, todayLines = emptyList(), closed = 0, inputs = listOf("its model could not be read (the phone cannot compute atm_iv)")))
        assertTrue(off.startsWith("${a.LABEL}: ${PassedArmsTalk.RECORD_ONLY_WORDS}. ${a.PASSED}. "), off)
        assertTrue("No trade today." in off && "no closed trade yet, kept in ${a.OWN_BOOK}. " in off && "its model could not be read" in off, off)
        // Its would-be trades (switched off, an expiry day) are said apart from that record, never "of them".
        val wb = PassedArmsTalk.armWords(ai.copy(wouldBe = 2, wouldBeNet = -300.0))
        assertTrue("(75%), kept in ${a.OWN_BOOK}; apart from them 2 would-be, never bought: −₹300. " in wb && "(of them" !in wb, wb)
        // Another arm's would-be trades are said as before, and it never says the AI arm's book.
        val dw = PassedArmsTalk.armWords(arm.copy(wouldBe = 1, wouldBeNet = 50.0))
        assertTrue("(of them 1 would-be, never bought: +₹50)" in dw && a.OWN_BOOK !in dw, dw)
        assertTrue(PassedArmsTalk.answer(PassedArmsTalk.Topic.AISEL, PassedArmsTalk.Facts(listOf(arm), emptyList(), true)).startsWith("I could not read ${a.LABEL}"))
        // In "how are the passed arms doing" it is one of them, short: no rules, no record, still labelled and with today's inputs.
        val all = PassedArmsTalk.answer(PassedArmsTalk.Topic.ALL, PassedArmsTalk.Facts(listOf(arm, ai), emptyList(), true))
        assertTrue("${a.LABEL}: on" in all && a.PASSED in all && "Its inputs today: model read" in all, all)
        assertFalse(a.RULES in all || a.RECORD in all || a.LIVE_WORDS in all, all)
        // The other arms' words are as they were.
        val d = PassedArmsTalk.armWords(arm)
        assertTrue(PassedArms.PASSED in d && "; FINNIFTY apart: 1 trade, +₹1,200. " in d && "Its inputs today" !in d && a.LIVE_WORDS !in d, d)
        assertFalse("Its inputs today" in PassedArmsTalk.armWords(arm.copy(inputs = listOf("x"))), "another arm never says the AI arm's inputs")
    }

    @Test fun theAiArmsSwitchOnInTheChangeLogSaysBossesAskAndThatLiveHasItsOwnSwitch() {
        val a = com.optionslab.engine.orb.AiSelArm
        assertEquals(AutoChange.CHOICE_AISEL, AutoChange.passedArmChoice(a.SOURCE))
        val on = AutoChange.passedArmOn(a.SOURCE, a.LABEL, a.RESEARCH_ID)
        assertEquals("paperarm:r250_ai_small", on.target)
        assertEquals(AutoChange.Kind.PAPER_ARM_ON, on.kind); assertEquals(AutoChange.SWITCHED_OFF, on.from); assertEquals(AutoChange.ON, on.to)
        assertTrue(on.reason.startsWith("your \"Add it to paper, and whenever i click live, it should go live\" (11 Dec): ${a.LABEL} passed its " +
            "pre-registered research bar (${a.RESEARCH_ID})"), on.reason)
        for (x in listOf("PAPER rule", "1 lot", "paper / forward test", "never carries over to live by itself", "its own Trade live switch", "starts off", "PIN"))
            assertTrue(x in on.reason, x)
        assertFalse("every research gate" in on.reason || "never live;" in on.reason, on.reason)
        // Paper scope, Boss's own, undone in one tap with no PIN (its Undo switches the paper arm off: that only lowers risk).
        assertEquals(AutoChange.Scope.PAPER, on.scope); assertTrue(AutoChange.bossOwn(on.kind)); assertFalse(AutoChange.undoNeedsPin(on))
        val undo = AutoChange.inverse(on, "undone by you")
        assertEquals(on.target, undo.target); assertEquals(AutoChange.SWITCHED_OFF, undo.to)
        // The four's words are as they were.
        assertTrue(AutoChange.passedArmOn(DonchianArm.SOURCE, "x", "R").reason.endsWith("1 lot, its own record, never live; it never carries over to live by itself"))
    }
}
