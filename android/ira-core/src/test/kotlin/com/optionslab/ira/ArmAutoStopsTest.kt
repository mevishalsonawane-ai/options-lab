package com.optionslab.ira

import com.optionslab.engine.orb.BreadthDonchianArm
import com.optionslab.engine.orb.DonchianArm
import com.optionslab.engine.orb.LiquidityRules
import com.optionslab.ira.ArmAutoStops.Rule
import java.time.LocalDate
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertSame
import kotlin.test.assertTrue

/**
 * 19 Nov 2026 (Boss: "i want it to run until i stop them"): the four automatic stops' switches on R51, R72 and Liquidity 15+5 - on (as
 * before) by default, off by his one-time choice, off only with the PIN and never by voice, every other arm untouched, and nothing switched
 * back on (a stop already reached when it went off is kept).
 */
class ArmAutoStopsTest {
    private val on = ArmAutoStops.State()
    private val allOff = ArmAutoStops.migrate(on, 1_000L, null)!!

    @Test fun theThreeArmsAreCoveredAndNoOther() {
        for (who in listOf(DonchianArm.SOURCE, BreadthDonchianArm.SOURCE, LiquidityRules.ARM.source, ArmAutoStops.REVIEW_KEY) +
                LiquidityRules.BOOKS.map { it.source })
            assertTrue(ArmAutoStops.covers(who), who)
        for (who in listOf("orb", "R52 Open outside value", "oov", "solo2", "Hero", "hero", "", "liquidity ", "s5trail", "FT3"))
            assertFalse(ArmAutoStops.covers(who), who)
        // 11 Dec 2026: the R250 AI selector's arm is not one of the three - every automatic stop still acts on it.
        for (who in listOf(com.optionslab.engine.orb.AiSelArm.SOURCE, com.optionslab.engine.orb.AiSelArm.LABEL)) assertFalse(ArmAutoStops.covers(who), who)
        assertFalse(com.optionslab.engine.orb.AiSelArm.SOURCE in ArmAutoStops.SOURCES)
        // Review (19 Nov): by source only - a strategy of Boss's named like one of the arms is never taken for it.
        for (name in listOf(DonchianArm.LABEL, BreadthDonchianArm.LABEL, LiquidityRules.ARM.label) + LiquidityRules.BOOKS.map { it.label })
            assertFalse(ArmAutoStops.covers(name), name)
    }

    @Test fun onByDefaultEveryRuleActsAsBefore() {
        for (r in Rule.entries) {
            assertTrue(on.isOn(r))
            assertTrue(ArmAutoStops.acts(on, r, DonchianArm.SOURCE))
            assertTrue(ArmAutoStops.acts(on, r, "orb"))
        }
        assertTrue(on.off.isEmpty())
        assertNull(ArmAutoStops.rowLine(on, DonchianArm.SOURCE))
        assertTrue(ArmAutoStops.reviewMayStop(on, ArmAutoStops.REVIEW_KEY))
        assertEquals("Automatic stops on R51, R72 and Liquidity: all on (as before 19 Nov).", ArmAutoStops.line(on, loaded = true))
        assertEquals("Automatic stops on R51, R72 and Liquidity: not read yet (all on).", ArmAutoStops.line(allOff, loaded = false))
    }

    @Test fun offStopsActingOnTheThreeOnlyAndEveryOtherArmKeepsIt() {
        for (r in Rule.entries) {
            assertFalse(ArmAutoStops.acts(allOff, r, DonchianArm.SOURCE))
            assertFalse(ArmAutoStops.acts(allOff, r, LiquidityRules.ARM5.source))
            assertTrue(ArmAutoStops.acts(allOff, r, "R52 Open outside value"), "another arm keeps ${r.name}")
            assertTrue(ArmAutoStops.acts(allOff, r, "Hero ₹1,000"))
        }
        // Only one switch off: only that rule stops acting.
        val one = ArmAutoStops.set(on, Rule.FORWARD_BAR, false, 5L, pinConfirmed = true).state
        assertFalse(ArmAutoStops.acts(one, Rule.FORWARD_BAR, DonchianArm.SOURCE))
        assertTrue(ArmAutoStops.acts(one, Rule.PAPER_ACCOUNT, DonchianArm.SOURCE))
        // The self-review on Boss's own yes still may (his choice), Autopilot's own not.
        assertFalse(ArmAutoStops.reviewMayStop(allOff, ArmAutoStops.REVIEW_KEY))
        assertTrue(ArmAutoStops.reviewMayStop(allOff, ArmAutoStops.REVIEW_KEY, byBoss = true))
        assertTrue(ArmAutoStops.reviewMayStop(allOff, "hero"))
    }

    @Test fun offTakesThePinNeverAVoiceAndOnIsOneTap() {
        val noPin = ArmAutoStops.set(on, Rule.LIVE_STOP, false, 5L, pinConfirmed = false)
        assertFalse(noPin.changed); assertSame(on, noPin.state)
        assertTrue(noPin.said.contains("takes your PIN"), noPin.said)
        // Jarvis or a voice command: never off, not even with a PIN claimed.
        val voice = ArmAutoStops.set(on, Rule.LIVE_STOP, false, 5L, pinConfirmed = true, byVoice = true)
        assertFalse(voice.changed); assertEquals(ArmAutoStops.VOICE_OFF, voice.said)
        val off = ArmAutoStops.set(on, Rule.LIVE_STOP, false, 5L, pinConfirmed = true)
        assertTrue(off.changed); assertFalse(off.state.isOn(Rule.LIVE_STOP)); assertEquals(5L, off.state.offAtMs[Rule.LIVE_STOP])
        // On: no PIN, voice too.
        val back = ArmAutoStops.set(off.state, Rule.LIVE_STOP, true, 9L, pinConfirmed = false, byVoice = true)
        assertTrue(back.changed); assertTrue(back.state.isOn(Rule.LIVE_STOP)); assertNull(back.state.offAtMs[Rule.LIVE_STOP])
        assertTrue(back.said.startsWith("On:"), back.said)
        // Already so: nothing changes.
        val again = ArmAutoStops.set(back.state, Rule.LIVE_STOP, true, 10L, pinConfirmed = false)
        assertFalse(again.changed); assertTrue(again.said.contains("already on"), again.said)
        assertTrue(again.said.contains("Nothing changed"), "the timeline's Undo never marks it done")
        assertFalse(ArmAutoStops.set(off.state, Rule.LIVE_STOP, false, 10L, pinConfirmed = true).changed)
    }

    @Test fun theOneTimeChoiceRunsOnceAndKeepsTheHeldAccountStop() {
        val m = ArmAutoStops.migrate(on, 7L, "2026-10-25|2026-11-10|drawdown")!!
        assertTrue(m.migrated); assertEquals(Rule.entries, m.off)
        assertTrue(Rule.entries.all { m.offAtMs[it] == 7L })
        assertEquals("2026-10-25|2026-11-10|drawdown", m.heldAccount)
        assertNull(ArmAutoStops.migrate(m, 8L, null), "never twice")
        // A switch Boss turned back on stays on: the choice does not run again.
        val back = ArmAutoStops.set(m, Rule.SELF_REVIEW, true, 9L, pinConfirmed = false).state
        assertNull(ArmAutoStops.migrate(back, 10L, null))
        assertTrue(back.isOn(Rule.SELF_REVIEW))
    }

    private val day = LocalDate.of(2026, 11, 19)
    private fun t(ms: Long, net: Double) = LiquidityStopRule.Trade(ms, day, net)

    @Test fun theLiveStopRuleOffKeepsOnlyAStopReachedBeforeItWentOff() {
        val trades = listOf(t(100, -8_000.0), t(200, -6_000.0))   // the month reaches -13,000 on the second
        val raw = LiquidityStopRule.check(trades, day)
        assertTrue(raw.stopped)
        // On: as before.
        assertSame(raw, ArmAutoStops.liveStatus(on, raw, trades, day, 0L))
        // Off before the trade that reached it: not a stop (figures kept for the row).
        val offEarly = ArmAutoStops.set(on, Rule.LIVE_STOP, false, 150L, pinConfirmed = true).state
        val s = ArmAutoStops.liveStatus(offEarly, raw, trades, day, 0L)
        assertFalse(s.stopped); assertNull(s.why); assertNull(s.day); assertEquals(raw.drawdown, s.drawdown); assertEquals("", s.key)
        // Off after it was reached: kept, until Boss re-enables it with his PIN (the count from then: nothing reached).
        val offLate = ArmAutoStops.set(on, Rule.LIVE_STOP, false, 300L, pinConfirmed = true).state
        assertTrue(ArmAutoStops.liveStatus(offLate, raw, trades, day, 0L).stopped)
        val afterReenable = LiquidityStopRule.check(trades + t(400, -50_000.0), day, 350L)
        assertTrue(afterReenable.stopped, "a new loss after the re-enable reaches it again on its own")
        assertFalse(ArmAutoStops.liveStatus(offLate, afterReenable, trades + t(400, -50_000.0), day, 350L).stopped)
        // Not reached: nothing to change.
        val calm = LiquidityStopRule.check(listOf(t(100, 500.0)), day)
        assertSame(calm, ArmAutoStops.liveStatus(allOff, calm, listOf(t(100, 500.0)), day, 0L))
        // Review (19 Nov): when it went off is not known (an unreadable save): the stop is kept, never lifted on a guess.
        val noTime = allOff.copy(offAtMs = emptyMap())
        assertTrue(ArmAutoStops.liveStatus(noTime, raw, trades, day, 0L).stopped)
        // Empty record.
        val none = LiquidityStopRule.check(emptyList(), day)
        assertFalse(ArmAutoStops.liveStatus(allOff, none, emptyList(), day, 0L).stopped)
    }

    @Test fun thePaperAccountStopOffKeepsOnlyTheStopAlreadyReached() {
        val key = ArmAutoStops.accountKey(LocalDate.of(2026, 10, 25), "2026-11-10|drawdown -Rs 41,000")
        assertEquals("2026-10-25|2026-11-10|drawdown -Rs 41,000", key)
        assertNull(ArmAutoStops.accountKey(LocalDate.of(2026, 10, 25), null))
        // On: as before, for everyone.
        assertTrue(ArmAutoStops.paperAccountActs(on, DonchianArm.SOURCE, key))
        // Off with nothing reached then: a stop reached later does not stop the three; another arm still stops.
        val off = ArmAutoStops.set(on, Rule.PAPER_ACCOUNT, false, 5L, pinConfirmed = true, heldAccount = null).state
        assertFalse(ArmAutoStops.paperAccountActs(off, DonchianArm.SOURCE, key))
        assertFalse(ArmAutoStops.paperAccountActs(off, LiquidityRules.ARM15.source, key))
        assertTrue(ArmAutoStops.paperAccountActs(off, "oov", key))
        // Review (19 Nov): an entry that is not one of the arms' own (no source: a strategy named like an arm) is refused as before.
        assertTrue(ArmAutoStops.paperAccountActs(off, null, key))
        assertFalse(ArmAutoStops.paperAccountActs(off, DonchianArm.SOURCE, null))
        // Off while it was reached: still stops them, until Boss restarts its count (a new count: a new key, or none).
        val held = ArmAutoStops.set(on, Rule.PAPER_ACCOUNT, false, 5L, pinConfirmed = true, heldAccount = key).state
        assertTrue(ArmAutoStops.paperAccountActs(held, BreadthDonchianArm.SOURCE, key))
        assertFalse(ArmAutoStops.paperAccountActs(held, BreadthDonchianArm.SOURCE, null))
        assertFalse(ArmAutoStops.paperAccountActs(held, BreadthDonchianArm.SOURCE, ArmAutoStops.accountKey(LocalDate.of(2026, 11, 20), "2026-12-01|month")))
        // On again clears the hold; another rule never touches it.
        assertNull(ArmAutoStops.set(held, Rule.PAPER_ACCOUNT, true, 6L, pinConfirmed = false).state.heldAccount)
        assertEquals(key, ArmAutoStops.set(held, Rule.LIVE_STOP, false, 6L, pinConfirmed = true).state.heldAccount)
    }

    @Test fun rowsSayWhichStopsNoLongerApply() {
        // 22 Nov 2026 (B6 review): since 20 Nov the live stop rule's switch lifts R51 / R72's arms' live-copies account stop - their rows say so.
        val r51 = ArmAutoStops.rowLine(allOff, DonchianArm.SOURCE)!!
        assertTrue(r51.startsWith("Auto-stop off by Boss's choice (19 Nov): the forward-test switch-off, the arms' live-copies account stop, " +
            "the paper account stop no longer stop it"), r51)
        assertFalse(r51.contains("live stop rule"), r51)
        val liq = ArmAutoStops.rowLine(allOff, LiquidityRules.ARM.source)!!
        assertTrue(liq.contains("the live stop rule, the self-review park and pause, the paper account stop, Jarvis's losing-arm cutoff"), liq)
        assertFalse(liq.contains("forward-test"), liq)
        assertFalse(liq.contains("live-copies"), liq)
        assertNull(ArmAutoStops.rowLine(allOff, "orb"))
        // Only the live stop off: R51 and R72's rows name their live-copies account stop alone; Liquidity's names its rule alone.
        val one = ArmAutoStops.set(on, Rule.LIVE_STOP, false, 5L, pinConfirmed = true).state
        assertEquals("Auto-stop off by Boss's choice (19 Nov): the arms' live-copies account stop no longer stops it; it runs until you stop it " +
            "(Bot settings to switch them back on)", ArmAutoStops.rowLine(one, BreadthDonchianArm.SOURCE))
        assertEquals(ArmAutoStops.rowLine(one, BreadthDonchianArm.SOURCE), ArmAutoStops.rowLine(one, DonchianArm.SOURCE))
        // The switch's own words say what it covers on R51 and R72.
        assertTrue(Rule.LIVE_STOP.words.contains("for R51 and R72 the arms' live-copies account stop"), Rule.LIVE_STOP.words)
        assertTrue(ArmAutoStops.set(on, Rule.LIVE_STOP, false, 5L, pinConfirmed = true).said.contains("live-copies account stop"))
        assertTrue(ArmAutoStops.rowLine(one, LiquidityRules.ARM5.source)!!.contains("the live stop rule no longer stops it"))
        assertTrue(ArmAutoStops.rowLine(one, LiquidityRules.ARM.source)!!.contains("the live stop rule no longer stops it"))
        // The live stop rule never covered FINNIFTY or MIDCPNIFTY: their rows never claim it.
        assertNull(ArmAutoStops.rowLine(one, LiquidityRules.MID5.source))
        assertNull(ArmAutoStops.rowLine(one, LiquidityRules.FIN30.source))
        assertFalse(ArmAutoStops.rowLine(allOff, LiquidityRules.FIN5.source)!!.contains("live stop rule"))
        assertTrue(ArmAutoStops.line(one, true).contains("off by Boss's choice (19 Nov): the live stop rule; on: the forward-test switch-off"))
    }

    @Test fun theTimelineWordsListWhatIsStillStopped() {
        val r = ArmAutoStops.offReason(Rule.FORWARD_BAR, listOf("R51 Donchian 20 (net −₹3,000 after 40 paper trades)"))
        assertTrue(r.startsWith(ArmAutoStops.CHOICE), r)
        assertTrue(r.contains("still stopped by it until you switch them on yourself - R51 Donchian 20 (net"), r)
        assertTrue(ArmAutoStops.offReason(Rule.LIVE_STOP, emptyList()).contains("it had stopped none of them"))
        assertTrue(ArmAutoStops.offReason(Rule.SELF_REVIEW, null).contains("could not be read just now"))
        assertTrue(ArmAutoStops.onReason(Rule.PAPER_ACCOUNT).contains("applies to R51, R72 and Liquidity again"))
        // The change: live scope, on lowers risk, off raises it (so its Undo of an on takes the PIN); never refused by the safety filter.
        for (rule in Rule.entries) {
            val off = AutoChange.armAutoStop(rule, false, "x")
            val onC = AutoChange.armAutoStop(rule, true, "y")
            assertTrue(AutoChange.isAutoStopTarget(off.target))
            assertFalse(AutoChange.never(off)); assertFalse(AutoChange.never(onC))
            assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(off)); assertEquals(AutoChange.Risk.LOWER, AutoChange.riskOf(onC))
            assertEquals(AutoChange.Scope.LIVE, off.scope)
            assertFalse(AutoChange.undoNeedsPin(off), "the Undo of Boss's off (back on) takes no PIN")
            assertTrue(AutoChange.undoNeedsPin(onC), "the Undo of an on (off again) takes the PIN")
            assertFalse(off.target.contains("liquidity"), "the paper-test freeze never holds its Undo")
            assertEquals(rule, Rule.ofTarget(off.target))
            assertEquals(rule.switch, off.what)
        }
        assertFalse(AutoChange.isAutoStopTarget("autostop:else"))
    }

    /** Review (19 Nov): a phone whose first choice ran with four switches gets Jarvis's cutoff off too, once, while the choice stands. */
    @Test fun theFifthSwitchsOwnStepRunsOnceOnAPhoneThatRanTheFirstChoice() {
        val four = ArmAutoStops.State(on = (Rule.entries - Rule.JARVIS_CUTOFF).associateWith { false },
            offAtMs = (Rule.entries - Rule.JARVIS_CUTOFF).associateWith { 1L }, migrated = true, cutoffMigrated = false)
        assertFalse(four.ready)
        val m = ArmAutoStops.migrateCutoff(four, 9L)!!
        assertFalse(m.isOn(Rule.JARVIS_CUTOFF)); assertEquals(9L, m.offAtMs[Rule.JARVIS_CUTOFF]); assertTrue(m.ready)
        assertNull(ArmAutoStops.migrateCutoff(m, 10L), "never twice")
        // Boss had switched the other four back on himself: the cutoff stays on (marked done).
        val allBack = ArmAutoStops.State(migrated = true, cutoffMigrated = false)
        val k = ArmAutoStops.migrateCutoff(allBack, 9L)!!
        assertTrue(k.isOn(Rule.JARVIS_CUTOFF)); assertTrue(k.ready)
        // A phone where the choice never applied (the no-trades path) and Boss switched one stop off himself: the cutoff stays on.
        val own = ArmAutoStops.State(on = mapOf(Rule.PAPER_ACCOUNT to false), offAtMs = mapOf(Rule.PAPER_ACCOUNT to 5L), migrated = true,
            cutoffMigrated = false)
        assertTrue(ArmAutoStops.migrateCutoff(own, 9L)!!.isOn(Rule.JARVIS_CUTOFF))
        // The first choice not run yet: nothing here (the first choice switches all five).
        assertNull(ArmAutoStops.migrateCutoff(ArmAutoStops.State(), 9L))
        assertTrue(allOff.ready); assertFalse(allOff.isOn(Rule.JARVIS_CUTOFF))
        // Read back: the step's own key, missing on such a phone, reads as not run.
        val back = ArmAutoStops.decode({ r -> four.on[r] }, { r -> four.offAtMs[r]?.toString() }, null, migrated = true, cutoffMigrated = false)
        assertFalse(back.ready)
        assertEquals(true, ArmAutoStops.encode(m)[ArmAutoStops.CUTOFF_MIGRATION_KEY])
    }

    @Test fun aSwitchsChangeWritesOnlyItsOwnKeys() {
        val off = ArmAutoStops.set(ArmAutoStops.State(), Rule.LIVE_STOP, false, 9L, pinConfirmed = true).state
        assertEquals(mapOf(Rule.LIVE_STOP.prefKey to false, Rule.LIVE_STOP.offAtKey to "9"), ArmAutoStops.encodeRule(off, Rule.LIVE_STOP))
        val acct = ArmAutoStops.set(ArmAutoStops.State(), Rule.PAPER_ACCOUNT, false, 9L, pinConfirmed = true, heldAccount = "k").state
        assertEquals(mapOf(Rule.PAPER_ACCOUNT.prefKey to false, Rule.PAPER_ACCOUNT.offAtKey to "9", ArmAutoStops.HELD_KEY to "k"),
            ArmAutoStops.encodeRule(acct, Rule.PAPER_ACCOUNT))
        assertFalse(ArmAutoStops.MIGRATION_KEY in ArmAutoStops.encodeRule(acct, Rule.PAPER_ACCOUNT), "never the one-time choice's key")
    }

    @Test fun theSwitchesRoundTripThroughTheVault() {
        val s = ArmAutoStops.set(ArmAutoStops.migrate(on, 42L, "k")!!, Rule.SELF_REVIEW, true, 50L, pinConfirmed = false).state
        val m = ArmAutoStops.encode(s)
        val back = ArmAutoStops.decode({ r -> m[r.prefKey] as Boolean? }, { r -> m[r.offAtKey] as String? }, m[ArmAutoStops.HELD_KEY] as String?,
            m[ArmAutoStops.MIGRATION_KEY] as Boolean)
        assertEquals(s, back)
        assertTrue(back.isOn(Rule.SELF_REVIEW)); assertFalse(back.isOn(Rule.LIVE_STOP)); assertEquals(42L, back.offAtMs[Rule.LIVE_STOP])
        // Nothing saved (a fresh phone): all on, not migrated; an unreadable time is dropped.
        val fresh = ArmAutoStops.decode({ null }, { "x" }, "", false)
        assertTrue(Rule.entries.all { fresh.isOn(it) }); assertTrue(fresh.offAtMs.isEmpty()); assertNull(fresh.heldAccount); assertFalse(fresh.migrated)
        assertNotNull(Rule.ofTarget("autostop:forward_bar"))
    }

    /** 20 Nov 2026 (minor fixes, item 3): the card's notice when Boss's choice was not applied - why, and how to switch one off (PIN). */
    @Test fun theNotAppliedNoticeSaysWhyAndHowToSwitchOneOff() {
        for (w in ArmAutoStops.NotApplied.entries - ArmAutoStops.NotApplied.CUT_SHORT) {
            val n = ArmAutoStops.notAppliedNote(w, on)!!
            assertTrue(n.contains("not applied on this phone") && n.contains(w.why), n)
            assertTrue(n.contains("enter your PIN"), n)
        }
        assertTrue(ArmAutoStops.notAppliedNote(ArmAutoStops.NotApplied.RESTORE, on)!!.contains("a backup was restored"))
        assertTrue(ArmAutoStops.notAppliedNote(ArmAutoStops.NotApplied.UNREAD, on, switchesShown = false)!!.contains("Once they are read"))
        assertNull(ArmAutoStops.notAppliedNote(null, on), "applied (or nothing known): no notice")
        assertNull(ArmAutoStops.notAppliedNote(ArmAutoStops.NotApplied.NEW_PHONE, allOff), "all off already: nothing to tell")
        val oneOff = ArmAutoStops.set(on, Rule.LIVE_STOP, false, 5L, pinConfirmed = true).state
        assertNotNull(ArmAutoStops.notAppliedNote(ArmAutoStops.NotApplied.NEW_PHONE, oneOff), "some still on: still told")
        // 22 Nov 2026 (B6 review): the first choice ran (four off) and a restore cut its cutoff step short - said exactly, never "not applied".
        val fourOff = allOff.copy(on = allOff.on + (Rule.JARVIS_CUTOFF to true))
        val part = ArmAutoStops.notAppliedNote(ArmAutoStops.NotApplied.CUT_SHORT, fourOff)!!
        assertEquals("Your 19 Nov choice (all of these off) was applied on this phone only in part: a backup was restored before its last step " +
            "(Jarvis's losing-arm cutoff) ran, and a restore never switches an automatic stop off. Jarvis's losing-arm cutoff stays on. " +
            "To switch one off, tap its switch below and enter your PIN.", part)
        assertFalse(part.contains("not applied"), part)
        // The choice never ran, and Boss had switched some off himself: not applied, and exactly which are still on.
        val bossOwn = ArmAutoStops.set(ArmAutoStops.set(on, Rule.FORWARD_BAR, false, 5L, pinConfirmed = true).state, Rule.SELF_REVIEW, false, 6L,
            pinConfirmed = true).state
        val notRun = ArmAutoStops.notAppliedNote(ArmAutoStops.NotApplied.RESTORE, bossOwn)!!
        assertTrue(notRun.startsWith("Your 19 Nov choice (all of these off) was not applied on this phone: a backup was restored"), notRun)
        assertTrue(notRun.contains("The live stop rule, the paper account stop, Jarvis's losing-arm cutoff stay on."), notRun)
        assertFalse(notRun.contains("only in part"), notRun)
        // None off: the whole choice was not applied, as before.
        assertTrue(ArmAutoStops.notAppliedNote(ArmAutoStops.NotApplied.RESTORE, on)!!.contains("a backup was restored, and a restore never " +
            "switches an automatic stop off. The stops stay on."))
        // The vault keeps the new phone's and the restore's reasons; never an unread one.
        assertEquals(ArmAutoStops.NotApplied.NEW_PHONE, ArmAutoStops.NotApplied.ofKey("new"))
        assertEquals(ArmAutoStops.NotApplied.RESTORE, ArmAutoStops.NotApplied.ofKey("restore"))
        assertEquals(ArmAutoStops.NotApplied.CUT_SHORT, ArmAutoStops.NotApplied.ofKey("restoreCutoff"))
        assertNull(ArmAutoStops.NotApplied.ofKey("unread")); assertNull(ArmAutoStops.NotApplied.ofKey("")); assertNull(ArmAutoStops.NotApplied.ofKey(null))
    }
}
