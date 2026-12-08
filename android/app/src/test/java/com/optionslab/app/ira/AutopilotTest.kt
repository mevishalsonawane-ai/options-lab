package com.optionslab.app.ira

import com.optionslab.app.data.ManagerSpecialists
import com.optionslab.app.data.Market
import com.optionslab.app.data.SmartWorkers
import com.optionslab.app.data.TradeManagerHost
import com.optionslab.app.testing.AutomationSupport
import com.optionslab.app.testing.RobolectricTest
import com.optionslab.engine.IST
import com.optionslab.ira.AgentLessons
import com.optionslab.ira.AutoChange
import com.optionslab.ira.TradeManager
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.time.Clock
import java.time.LocalDate
import java.time.LocalTime

/**
 * Autopilot learning in the app ([Autopilot]): a paper change applied through its agent's setter and logged in
 * noBackupFilesDir; a live raise only ever offered (and not done on a plain yes); a live risk-lowering change done by itself,
 * whose Undo asks for the PIN; the setting (SAFE takes the PIN while live; OFF and SHADOW-ONLY never); "turn off autopilot
 * learning" by voice, and a voice raise refused; a paper probation that got worse reverting itself; Jarvis's answers.
 */
class AutopilotTest : RobolectricTest() {

    /** Asks Jarvis [q] and waits for his answer: these are answered off the main thread (review R5 #12). */
    private fun askAndWait(q: String) {
        val start = IraHub.state.value.messages.maxOfOrNull { it.id } ?: 0L
        IraHub.ask(q)
        val end = System.currentTimeMillis() + 10_000
        while (System.currentTimeMillis() < end && IraHub.state.value.messages.none { it.fromIra && it.id > start }) Thread.sleep(10)
    }
    private lateinit var day: LocalDate

    private fun at(t: LocalTime) { Market.testClock = Clock.fixed(day.atTime(t).atZone(IST).toInstant(), IST) }
    private fun ms(d: LocalDate, h: Int = 11) = d.atTime(h, 0).atZone(IST).toInstant().toEpochMilli()

    /** A lesson with [n] cases over 30 days before [day], all of sign [sign]. */
    private fun lesson(id: String, name: String, sign: Int, n: Int = 60): AgentLessons.Lesson {
        val days = 30; val per = n / days
        val bs = (0 until days).map { AgentLessons.Bucket(day.minusDays((days - it).toLong()), per, sign * 100.0 * per, if (sign > 0) per else 0) }
        val e = AgentLessons.evidence(AgentLessons.Kind.RUPEES, id, bs)
        return AgentLessons.Lesson(id, AgentLessons.Topic.STRATEGY, AgentLessons.Kind.RUPEES, name, emptyList(), setOf("test"), bs, sign,
            AgentLessons.Status.CONFIRMED, AgentLessons.confidence(e), day.minusDays(30), day.minusDays(1), day)
    }

    /** A settled managed Pine trade at [atMs] on [account]: the OI specialist led an early exit worth [vs] against the original rules. */
    private fun settled(i: Int, atMs: Long, vs: Double, account: TradeManager.Account = TradeManager.Account.PAPER): TradeManager.Record {
        val trade = TradeManager.ManagedTrade("pine:x", "t$i", "Pine", "NIFTY", 1, "NIFTY25OCT25000CE", 100.0, 75, 70.0, 160.0,
            TradeManager.Caps(atMs + 3_600_000L), account, atMs, 1.0)
        val note = TradeManager.Note(atMs, TradeManager.EXIT_EARLY, "team", "out", 110.0, true, lead = "oi", voters = listOf("oi"))
        return TradeManager.Record(trade, TradeManager.Mode.ACT, listOf(note), actual = TradeManager.Exit(atMs, 110.0, "trade manager"),
            manager = TradeManager.Exit(atMs, 110.0, "trade manager"), original = TradeManager.Exit(atMs + 1, 110.0 - vs / 75, "STOP"), actedAtMs = atMs)
    }

    @Before fun up() {
        assumeTrue("Autopilot learning is in IraAlgo with Jarvis only", Autopilot.enabled())
        day = AutomationSupport.tradingDayAt(16, 0).toLocalDate()
        at(LocalTime.of(16, 0))
        Autopilot.resetForTest(); JarvisLearning.resetForTest(); SmartWorkers.resetForTest(); TradeManagerHost.resetForTest()
        Autopilot.init(context)
        // 22 Nov 2026 (B6 review): the start's own background timeline entry (logged once per phone) lands first, then the timeline is empty.
        AutomationSupport.settleStartTimeline(context)
        Autopilot.testLive = false
        runBlocking { IraHub.forgetAll() }
    }

    @After fun down() {
        Autopilot.resetForTest(); JarvisLearning.resetForTest(); SmartWorkers.resetForTest(); TradeManagerHost.resetForTest()
        runBlocking { IraHub.forgetAll() }
        IraHub.clearRequests()
        Market.testClock = null
    }

    @Test fun aPaperChangeIsAppliedThroughItsAgentAndLogged() = runBlocking<Unit> {
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(lesson("strat:night (r3)", "Night (R3)", -1, 30))) }
        assertTrue(Autopilot.runIfDue(context))
        // Done through the strategies' own pause (exits always go), and logged on probation.
        assertTrue("night_r3" in SmartWorkers.settings.value.paused)
        val e = Autopilot.book.value.entries.single()
        assertEquals("paper:night_r3", e.change.target); assertEquals(AutoChange.Status.PROBATION, e.status)
        assertEquals(AutoChange.Scope.PAPER, e.change.scope)
        // Once a day.
        assertFalse(Autopilot.runIfDue(context))
        // Kept in noBackupFilesDir (encrypted, 22 Nov 2026) and read back the same.
        val f = File(context.noBackupFilesDir, "autopilot/log.vault")
        assertTrue(f.isFile)
        assertEquals(Autopilot.book.value.entries.map { it.id }, AutoChange.decode(logText(f)).entries.map { it.id })
        // Jarvis's answers come from the log.
        assertTrue(Autopilot.answer(AutoChange.Ask(AutoChange.AskKind.TODAY)).contains("Night (R3)'s new paper entries: on → paused"))
        assertTrue(Autopilot.answer(AutoChange.Ask(AutoChange.AskKind.HOW)).contains("1 on probation"))
        // A paper undo needs nothing.
        assertFalse(Autopilot.undoNeedsPin(e.id))
        assertTrue(Autopilot.undo(e.id).startsWith("Undone"))
        assertFalse("night_r3" in SmartWorkers.settings.value.paused)
        assertEquals(AutoChange.Status.UNDONE, Autopilot.book.value.entries.single().status)
    }

    @Test fun offWithNothingDoneAndTheMiddayPassOnlyLowersRisk() = runBlocking<Unit> {
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(lesson("strat:night (r3)", "Night (R3)", -1, 30))) }
        Autopilot.setMode(AutoChange.Mode.OFF)
        Autopilot.run(day, healthOnly = false)
        assertTrue(Autopilot.book.value.entries.isEmpty())
        assertFalse("night_r3" in SmartWorkers.settings.value.paused)
        Autopilot.setMode(AutoChange.Mode.SAFE)
        // 12:30: a shadow knob (not risk-lowering) waits for the evening.
        Autopilot.resetForTest(); Autopilot.testLive = false
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(lesson("trap:stop_hunt", "Trades taken with the trap guard's \"possible stop hunt\" flag up", -1, 30))) }
        at(LocalTime.of(12, 35))
        assertTrue(Autopilot.runIfDue(context))
        assertTrue(Autopilot.book.value.entries.isEmpty())
        assertTrue(Autopilot.knobs.value.isEmpty())
    }

    @Test fun aLiveRaiseIsOnlyOffered() = runBlocking<Unit> {
        IraHub.init(context); IraHub.awaitLoadedBlocking()
        // Pine's manager would have beaten its original rules on live, 40 times: acting on live adds risk - asked, never done.
        TradeManagerHost.recordsForTest((0 until 40).map { settled(it, ms(day.minusDays(40L - it)), 300.0, TradeManager.Account.LIVE) })
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, records = TradeManagerHost.records.value, policy = TradeManagerHost.policy.value) }
        Autopilot.run(day, healthOnly = false)
        assertEquals(TradeManager.Mode.SHADOW, TradeManagerHost.policy.value.mode("pine", TradeManager.Account.LIVE))
        val e = Autopilot.book.value.entries.single()
        assertEquals(AutoChange.Status.OFFERED, e.status); assertEquals(AutoChange.Scope.LIVE, e.change.scope)
        val pending = IraHub.state.value.pending
        assertEquals(1, pending.size)
        // A plain yes does not do it: it adds live risk, so it takes the PIN in the change log.
        IraHub.confirm(pending.first())
        assertEquals(TradeManager.Mode.SHADOW, TradeManagerHost.policy.value.mode("pine", TradeManager.Account.LIVE))
        assertTrue(Autopilot.acceptAsked(e.id, pinConfirmed = false).contains("PIN"))
        assertEquals(TradeManager.Mode.SHADOW, TradeManagerHost.policy.value.mode("pine", TradeManager.Account.LIVE))
        // With the PIN (the change log's Apply): done, and on probation.
        Autopilot.acceptAsked(e.id, pinConfirmed = true)
        assertEquals(TradeManager.Mode.ACT, TradeManagerHost.policy.value.mode("pine", TradeManager.Account.LIVE))
        assertEquals(AutoChange.Status.PROBATION, Autopilot.book.value.entries.single().status)
    }

    @Test fun aLiveRiskLoweringChangeIsMadeAndItsUndoAsksForThePin() = runBlocking<Unit> {
        TradeManagerHost.setMode("pine", TradeManager.Account.LIVE, TradeManager.Mode.ACT, pinConfirmed = true)
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(lesson("spec:pine:oi", "The OI specialist on Pine", -1)), policy = TradeManagerHost.policy.value) }
        Autopilot.run(day, healthOnly = false)
        assertTrue(ManagerSpecialists.book.value.frozen["pine"]?.muted?.containsKey("oi") == true)
        val e = Autopilot.book.value.entries.single()
        assertEquals(AutoChange.Scope.LIVE, e.change.scope); assertEquals(AutoChange.Status.PROBATION, e.status)
        // Undoing it raises live risk: the PIN, and nothing changes without it.
        assertTrue(Autopilot.undoNeedsPin(e.id))
        assertEquals(Autopilot.PIN_UNDO, Autopilot.undo(e.id))
        assertTrue(ManagerSpecialists.book.value.frozen["pine"]?.muted?.containsKey("oi") == true)
        assertTrue(Autopilot.undo(e.id, pinConfirmed = true).startsWith("Undone"))
        assertFalse(ManagerSpecialists.book.value.frozen["pine"]?.muted?.containsKey("oi") == true)
        assertEquals(AutoChange.Status.UNDONE, Autopilot.book.value.entries.single().status)
        // The live trade manager itself was never touched, and nothing was asked.
        assertEquals(TradeManager.Mode.ACT, TradeManagerHost.policy.value.mode("pine", TradeManager.Account.LIVE))
    }

    @Test fun aPaperProbationThatGotWorseRevertsItself() = runBlocking<Unit> {
        // Muted on paper 8 days ago; since then the OI specialist's votes would have helped every time.
        ManagerSpecialists.mute("pine", "oi", by = "Autopilot")
        val then = ms(day.minusDays(8))
        val c = AutoChange.Change(AutoChange.Kind.SPECIALIST_MUTE, "spec:pine:oi", AutoChange.COUNTS, AutoChange.MUTED, "hurt",
            AutoChange.Evidence(40, -4_000.0, AgentLessons.Confidence.STRONG, -1), AutoChange.Risk.LOWER, AutoChange.Scope.PAPER, "spec:pine:oi", -1, -1,
            what = "the OI specialist on Pine (paper)")
        Autopilot.setForTest(AutoChange.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, then, day.minusDays(8)).first)
        TradeManagerHost.recordsForTest((0 until 20).map { settled(it, then + (it + 1) * 3_600_000L, 400.0 + it) })
        Autopilot.testInputs = { d -> AutoChange.Inputs(d) }
        Autopilot.run(day, healthOnly = false)
        val e = Autopilot.book.value.entries.single()
        assertEquals(AutoChange.Status.REVERTED, e.status)
        assertTrue(e.note, e.note.startsWith("reverted:"))
        assertFalse(ManagerSpecialists.book.value.tuned["pine"]?.muted?.containsKey("oi") == true)
    }

    // ---- smarter learning (11 Oct) ----

    private fun nightWinners() = (0 until 10).map { k ->
        val d = day.minusDays(12L - k)
        com.optionslab.ira.Insights.Trip("X", d.atTime(21, 0), d.atTime(21, 30), 800.0, "Night (R3)")
    }

    @Test fun aChangeWhosePreflightIsWorseIsSkippedAndLogged() = runBlocking<Unit> {
        // A strong lesson says pause Night, but replayed on its stored paper trades the pause would have given up winners.
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(lesson("strat:night (r3)", "Night (R3)", -1, 30))) }
        Autopilot.testReplay = { com.optionslab.ira.Preflight.Data(paperTrips = nightWinners()) }
        Autopilot.run(day, healthOnly = false)
        assertFalse("night_r3" in SmartWorkers.settings.value.paused)
        val e = Autopilot.book.value.entries.single()
        assertEquals(AutoChange.Status.SKIPPED, e.status)
        assertTrue(e.note, e.note.startsWith("pre-flight failed: 10 cases replayed"))
        assertFalse(e.applied); assertEquals(0, Autopilot.book.value.trials)
        // Kept in the log file with its note.
        val f = File(context.noBackupFilesDir, "autopilot/log.vault")
        assertEquals(AutoChange.Status.SKIPPED, AutoChange.decode(logText(f)).entries.single().status)
    }

    @Test fun aPassedPreflightIsKeptBesideTheChangeAndCountsATrial() = runBlocking<Unit> {
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(lesson("strat:night (r3)", "Night (R3)", -1, 30))) }
        Autopilot.testReplay = { com.optionslab.ira.Preflight.Data(paperTrips = nightWinners().map { it.copy(net = -800.0) }) }
        Autopilot.run(day, healthOnly = false)
        assertTrue("night_r3" in SmartWorkers.settings.value.paused)
        val e = Autopilot.book.value.entries.single()
        assertEquals(AutoChange.Status.PROBATION, e.status)
        assertTrue(e.preflight, e.preflight.startsWith("pre-flight passed: 10 cases replayed"))
        assertNotNull(e.q)
        assertEquals(1, Autopilot.book.value.trials)
    }

    @Test fun aBuildingLessonStartsAPaperExperimentNotAChange() = runBlocking<Unit> {
        val building = lesson("strat:night (r3)", "Night (R3)", -1, 30).copy(confidence = AgentLessons.Confidence.BUILDING)
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(building)) }
        Autopilot.run(day, healthOnly = false)
        // Nothing changed for real: an experiment on alternate paper trades instead, counted as a trial.
        assertFalse("night_r3" in SmartWorkers.settings.value.paused)
        assertTrue(Autopilot.book.value.entries.isEmpty())
        val x = com.optionslab.ira.Experiments.running(Autopilot.book.value).single()
        assertEquals("paper:night_r3", x.change.target); assertEquals(AutoChange.Scope.PAPER, x.change.scope)
        assertEquals(1, Autopilot.book.value.trials)
        assertTrue(Autopilot.answer(AutoChange.Ask(AutoChange.AskKind.EXPERIMENTS)).startsWith("1 paper experiment is running, Boss"))
    }

    @Test fun jarvisSaysHowSureHeIsAndWhatExperimentsRun() = runBlocking<Unit> {
        IraHub.init(context); IraHub.awaitLoadedBlocking()
        JarvisLearning.setForTest(AgentLessons.Book(listOf(lesson("spec:pine:oi", "The OI specialist on Pine", -1).copy(q = 0.002))))
        val c = AutoChange.Change(AutoChange.Kind.SPECIALIST_MUTE, "spec:pine:oi", AutoChange.COUNTS, AutoChange.MUTED, "hurt",
            AutoChange.Evidence(60, -6_000.0, AgentLessons.Confidence.STRONG, -1), AutoChange.Risk.LOWER, AutoChange.Scope.PAPER, "spec:pine:oi", -1, -1,
            what = "the OI specialist on Pine (paper)")
        var b = AutoChange.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, ms(day), day, q = 0.002).first
        b = AutoChange.review(b, day) { List(6) { i -> if (i % 2 == 0) -300.0 else 250.0 } }.first
        val pause = AutoChange.Change(AutoChange.Kind.PAPER_ENTRIES, "paper:night_r3", AutoChange.ON, AutoChange.PAUSED, "loses",
            AutoChange.Evidence(20, -2_000.0, AgentLessons.Confidence.BUILDING, -1), AutoChange.Risk.LOWER, AutoChange.Scope.PAPER, null, -1, -1,
            what = "Night (R3)'s new paper entries")
        Autopilot.setForTest(com.optionslab.ira.Experiments.start(b, pause, day, ms(day)))
        askAndWait("how sure are you about the oi specialist")
        val sure = IraHub.state.value.messages.last()
        assertTrue(sure.fromIra)
        assertTrue(sure.text, sure.text.startsWith("How sure I am about the oi specialist, Boss: "))
        assertTrue(sure.text, "q 0.002" in sure.text && "strong" in sure.text && "its test: deciding: " in sure.text)
        askAndWait("what experiments are running")
        val exps = IraHub.state.value.messages.last().text
        assertTrue(exps, exps.startsWith("1 paper experiment is running, Boss"))
        assertTrue(exps, "Night (R3)'s new paper entries: on → paused on each paper trade, both ways" in exps && "Trials so far: 2" in exps)
        // Questions only: nothing waits for a yes, nothing changed.
        assertTrue(IraHub.state.value.pending.isEmpty())
        assertFalse("night_r3" in SmartWorkers.settings.value.paused)
    }

    @Test fun theSettingTakesThePinOnlyForSafeWhileLive() {
        assertEquals(AutoChange.Mode.SAFE, Autopilot.mode.value)
        Autopilot.setMode(AutoChange.Mode.OFF)
        assertEquals(AutoChange.Mode.OFF, Autopilot.mode.value)
        Autopilot.testLive = true
        assertFalse(Autopilot.needsPin(AutoChange.Mode.SHADOW_ONLY))
        assertTrue(Autopilot.needsPin(AutoChange.Mode.SAFE))
        assertEquals(Autopilot.PIN_NEEDED, Autopilot.setMode(AutoChange.Mode.SAFE))
        assertEquals(AutoChange.Mode.OFF, Autopilot.mode.value)
        Autopilot.setMode(AutoChange.Mode.SHADOW_ONLY)
        assertEquals(AutoChange.Mode.SHADOW_ONLY, Autopilot.mode.value)
        Autopilot.setMode(AutoChange.Mode.SAFE, pinConfirmed = true)
        assertEquals(AutoChange.Mode.SAFE, Autopilot.mode.value)
        // Paper only: SAFE needs nothing.
        Autopilot.testLive = false
        Autopilot.setMode(AutoChange.Mode.OFF)
        assertFalse(Autopilot.needsPin(AutoChange.Mode.SAFE))
        Autopilot.setMode(AutoChange.Mode.SAFE)
        assertEquals(AutoChange.Mode.SAFE, Autopilot.mode.value)
        // Never carried by a backup.
        assertFalse(com.optionslab.ira.Upkeep.carried(Autopilot.K_MODE))
    }

    @Test fun byVoiceOffWorksAndARaiseIsRefused() {
        IraHub.init(context); IraHub.awaitLoadedBlocking()
        IraHub.ask("turn off autopilot learning")
        assertEquals(AutoChange.Mode.OFF, Autopilot.mode.value)
        assertTrue(IraHub.state.value.messages.last().text.startsWith("Autopilot learning is off"))
        IraHub.ask("turn on autopilot learning")
        assertEquals(AutoChange.Mode.OFF, Autopilot.mode.value)
        assertEquals(AutoChange.VOICE_RAISE, IraHub.state.value.messages.last().text)
        IraHub.ask("set autopilot to safe")
        assertEquals(AutoChange.Mode.OFF, Autopilot.mode.value)
        // Nothing waits for a yes: neither is a command.
        assertTrue(IraHub.state.value.pending.isEmpty())
        // Only ever lower by voice: SHADOW-ONLY to OFF yes, OFF to SHADOW-ONLY no.
        assertEquals(AutoChange.VOICE_RAISE, Autopilot.voiceSet(AutoChange.Mode.SHADOW_ONLY))
        Autopilot.setMode(AutoChange.Mode.SHADOW_ONLY)
        Autopilot.voiceSet(AutoChange.Mode.OFF)
        assertEquals(AutoChange.Mode.OFF, Autopilot.mode.value)
        assertNotEquals(AutoChange.Mode.SAFE, Autopilot.mode.value)
    }

    // ---- review 2 ----

    private fun paperMute(fam: String = "pine") = AutoChange.Change(AutoChange.Kind.SPECIALIST_MUTE, "spec:$fam:oi", AutoChange.COUNTS, AutoChange.MUTED, "hurt",
        AutoChange.Evidence(40, -4_000.0, AgentLessons.Confidence.STRONG, -1), AutoChange.Risk.LOWER, AutoChange.Scope.PAPER, "spec:$fam:oi", -1, -1,
        what = "the OI specialist on Pine (paper)")

    @Test fun aFrozenLearningStillLowersRisk() = runBlocking<Unit> {
        // Review 2 #9: the freeze holds every change that does not lower risk; a risk-lowering one still goes.
        LearningFreeze.setForTest(com.optionslab.ira.FreezeRule.State(frozen = true, why = "test"))
        try {
            Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(lesson("strat:night (r3)", "Night (R3)", -1, 30),
                lesson("trap:stop_hunt", "Trades taken with the trap guard's \"possible stop hunt\" flag up", -1, 30))) }
            Autopilot.run(day, healthOnly = false)
            assertTrue("night_r3" in SmartWorkers.settings.value.paused)
            val es = Autopilot.book.value.entries
            assertEquals(AutoChange.Status.PROBATION, es.single { it.change.target == "paper:night_r3" }.status)
            val knob = es.single { it.change.target == "knob:trap.lockout_sec" }
            assertEquals(AutoChange.Status.SKIPPED, knob.status)
            assertEquals(LearningFreeze.NOTE, knob.note)
            assertTrue(Autopilot.knobs.value.isEmpty())
        } finally {
            LearningFreeze.resetForTest()
        }
    }

    @Test fun thePassDayIsKeptOnDiskBeforeAnythingElse() = runBlocking<Unit> {
        // Review 2 #11: a pass that dies half-way never runs again the same day after a restart.
        val f = File(context.noBackupFilesDir, "autopilot/log.vault")
        f.delete()
        Autopilot.testInputs = { _ -> error("the agents' stores could not be read") }
        assertNull(Autopilot.run(day, healthOnly = false))
        assertTrue(f.isFile)
        assertEquals(day, AutoChange.decode(logText(f)).lastRun)
    }

    /** The change timeline's text as the app reads it (22 Nov 2026: encrypted). */
    private fun logText(f: File): String = String(com.optionslab.app.security.Vault.readFile(f)!!, Charsets.UTF_8)

    /**
     * 22 Nov 2026 (B6 review, item 5): the change timeline holds rupee figures, so it is kept encrypted (as the diagnostics' diary): a write
     * leaves no plain text, and a phone's plain log of before is read once, written again encrypted and deleted - nothing of it lost.
     */
    @Test fun theTimelineIsKeptEncryptedAndAPlainOneOfBeforeIsMovedOnce() {
        val reason = "its record says it loses -Rs 12,345 over 30 trades"
        val (b, e) = AutoChange.record(AutoChange.Book(), AutoChange.armAutoStop(com.optionslab.ira.ArmAutoStops.Rule.FORWARD_BAR, false, reason),
            AutoChange.Status.KEPT, ms(day), day, by = "your choice")
        // A phone of before: the plain file only.
        val dir = File(context.noBackupFilesDir, "autopilot").apply { mkdirs() }
        val plain = File(dir, "log.txt")
        val enc = File(dir, "log.vault")
        enc.delete()
        plain.writeText(AutoChange.encode(b))
        Autopilot.unloadForTest()
        Autopilot.ensureLoaded()
        assertEquals(listOf(e.id), Autopilot.book.value.entries.map { it.id })
        assertEquals(reason, Autopilot.book.value.entries.single().change.reason)
        assertFalse("the plain file is gone", plain.exists())
        assertTrue(enc.isFile)
        assertFalse("no figure in the clear", String(enc.readBytes(), Charsets.ISO_8859_1).contains("12,345"))
        assertEquals(listOf(e.id), AutoChange.decode(logText(enc)).entries.map { it.id })
        // Read back after a restart: the same book, from the encrypted file.
        Autopilot.unloadForTest()
        Autopilot.ensureLoaded()
        assertEquals(listOf(e.id), Autopilot.book.value.entries.map { it.id })
        // A save writes no plain text either.
        Autopilot.saveNow()
        assertFalse(plain.exists())
        assertFalse(String(enc.readBytes(), Charsets.ISO_8859_1).contains("Rs 12,345"))
    }

    /** 22 Nov 2026 (B6 review, item 5): an encrypted timeline that cannot be read is set aside, never written over, and starts afresh. */
    @Test fun anUnreadableTimelineIsSetAsideNeverWrittenOver() {
        val dir = File(context.noBackupFilesDir, "autopilot").apply { mkdirs() }
        val enc = File(dir, "log.vault")
        enc.writeBytes(ByteArray(48) { 3 })
        Autopilot.unloadForTest()
        Autopilot.ensureLoaded()
        assertTrue(Autopilot.book.value.entries.isEmpty())
        assertTrue("kept aside", dir.listFiles()!!.any { it.name.startsWith("log.vault.unreadable.") })
    }

    /**
     * 22 Nov 2026 (B6 review, second look): a timeline that could not be read just now (a Keystore hiccup, not a tampered file) is never set
     * aside nor written over, and no pass runs on it; a later read loads it, with what memory recorded meanwhile on top.
     */
    @Test fun aTimelineThatCannotBeReadJustNowIsKeptAndReadLater() = runBlocking<Unit> {
        val (b, e) = AutoChange.record(AutoChange.Book(lastRun = day.minusDays(1)), paperMute(), AutoChange.Status.PROBATION, ms(day.minusDays(1)),
            day.minusDays(1))
        Autopilot.setForTest(b)
        Autopilot.saveNow()
        val dir = File(context.noBackupFilesDir, "autopilot")
        val enc = File(dir, "log.vault")
        val before = enc.readBytes()
        Autopilot.testReadLog = { throw java.security.KeyStoreException("the key was not returned; try again") }
        Autopilot.unloadForTest()
        Autopilot.ensureLoaded()
        assertTrue(Autopilot.book.value.entries.isEmpty())
        assertFalse("nothing set aside", dir.listFiles()!!.any { it.name.contains(".unreadable.") })
        assertTrue(Autopilot.diagLine(), Autopilot.diagLine().startsWith("Autopilot learning: the change timeline could not be read yet"))
        Autopilot.saveNow()
        assertTrue("never written over", before.contentEquals(enc.readBytes()))
        // (A shadow change: its notice's words are no other test's, so the banners' 20 s throttle never hides one of theirs.)
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(lesson("trap:stop_hunt", "Trades taken with the trap guard's \"possible stop hunt\" flag up", -1, 30))) }
        assertFalse("no pass on a timeline not read", Autopilot.runIfDue(context))
        assertTrue(Autopilot.book.value.entries.isEmpty())
        // Readable again (the next look after the wait): the file's timeline; then the pass runs and saves on top of it.
        Autopilot.testReadLog = null
        Autopilot.ensureLoaded()
        assertTrue("not before the wait", Autopilot.book.value.entries.isEmpty())
        Autopilot.readAgainNowForTest()
        Autopilot.ensureLoaded()
        assertEquals(listOf(e.id), Autopilot.book.value.entries.map { it.id })
        assertTrue(Autopilot.runIfDue(context))
        assertEquals(2, AutoChange.decode(logText(enc)).entries.size)
        // A tampered file is still set aside (its check failed), as before.
        Autopilot.testReadLog = { throw com.optionslab.app.security.Vault.Tampered() }
        Autopilot.unloadForTest()
        Autopilot.ensureLoaded()
        assertTrue(dir.listFiles()!!.any { it.name.startsWith("log.vault.unreadable.") })
    }

    /**
     * 22 Nov 2026 (B6-E with B6-F merged): the dead order limits' note waits for a timeline that could not be read just now - not decided,
     * not saved over the file - and is logged once it is read; its mark never travels in a backup.
     */
    @Test fun theDeadLimitsNoteWaitsForTheTimelineToBeRead() {
        assertFalse("never in a backup", com.optionslab.ira.Upkeep.carried(Autopilot.K_DEAD_LIMITS))
        // (The start's own decision landed in up(): nothing set on a fresh phone. Now this phone has the limits set.)
        com.optionslab.app.security.SecurePrefs.putAll(mapOf(Autopilot.K_DEAD_LIMITS to null))
        com.optionslab.app.data.AppSettings.save(com.optionslab.app.data.AppSettings.load().copy(maxLotsPerOrder = 1, guardMaxLots = 5))
        Autopilot.setForTest(AutoChange.record(AutoChange.Book(), paperMute(), AutoChange.Status.KEPT, ms(day), day).first)
        Autopilot.saveNow()
        val enc = File(File(context.noBackupFilesDir, "autopilot"), "log.vault")
        val before = enc.readBytes()
        Autopilot.testReadLog = { throw java.security.KeyStoreException("the key was not returned; try again") }
        Autopilot.unloadForTest()
        assertFalse(Autopilot.logDeadOrderLimitsOnce())
        assertFalse("not decided", com.optionslab.app.security.SecurePrefs.getBoolean(Autopilot.K_DEAD_LIMITS, false))
        assertTrue("never written over", before.contentEquals(enc.readBytes()))
        Autopilot.testReadLog = null
        Autopilot.readAgainNowForTest()
        assertTrue(Autopilot.logDeadOrderLimitsOnce())
        assertTrue(com.optionslab.app.security.SecurePrefs.getBoolean(Autopilot.K_DEAD_LIMITS, false))
        assertEquals(listOf(AutoChange.Kind.SPECIALIST_MUTE, AutoChange.Kind.SETTING_NOTE), AutoChange.decode(logText(enc)).entries.map { it.change.kind })
        // A timeline set aside (its file failed its check) forgets the mark: the note is said again in the fresh one.
        com.optionslab.app.data.TimelineOnce.forgetAll()
        assertFalse(com.optionslab.app.security.SecurePrefs.getBoolean(Autopilot.K_DEAD_LIMITS, false))
    }

    /** A saved timeline on disk (one entry), then as at a cold start: nothing read yet. */
    private fun savedThenUnloaded(): File {
        Autopilot.setForTest(AutoChange.record(AutoChange.Book(), paperMute(), AutoChange.Status.KEPT, ms(day), day).first)
        Autopilot.saveNow()
        return File(File(context.noBackupFilesDir, "autopilot"), "log.vault")
    }

    private fun waitUntil(what: String, ms: Long = 10_000, ok: () -> Boolean) {
        val end = System.currentTimeMillis() + ms
        while (!ok()) { if (System.currentTimeMillis() > end) throw AssertionError("timed out waiting for $what"); Thread.sleep(20) }
    }

    /**
     * 22 Nov 2026 (B6-E, round 3): a change made while the timeline cannot be read waits for the read however long it takes - here 15
     * failed looks, past the old cap of 11 (about five minutes in the app) - and is logged then, never dropped.
     */
    @Test fun aChangeIsLoggedWhenTheTimelineIsReadEvenPastFiveMinutes() {
        savedThenUnloaded()
        val fails = java.util.concurrent.atomic.AtomicInteger(15)
        Autopilot.waitAgainMs = 20
        Autopilot.testReadLog = { f -> if (fails.getAndDecrement() > 0) throw java.security.KeyStoreException("not returned") else com.optionslab.app.security.Vault.readFile(f) }
        Autopilot.unloadForTest()
        Autopilot.logDayStop(com.optionslab.ira.DayStop.Side.INDEX, stopped = true, by = "by you", at = "10:00")
        waitUntil("the day stop's entry") { Autopilot.book.value.entries.any { it.change.kind == AutoChange.Kind.DAY_STOP } }
        assertTrue("more than the old cap's looks failed first", fails.get() < 0)
        assertTrue(Autopilot.timelineRead)
        assertEquals("the file's entry kept, the stop on top", listOf(AutoChange.Kind.SPECIALIST_MUTE, AutoChange.Kind.DAY_STOP),
            Autopilot.book.value.entries.map { it.change.kind })
    }

    /**
     * 22 Nov 2026 (B6-E, round 3): the writers keep their order across a long wait - a "start again" asked after a "stop" (the read coming
     * good in between) never lands first, so the newest entry is the one that undoes.
     */
    @Test fun theWritersKeepTheirOrderAcrossALongWait() {
        savedThenUnloaded()
        Autopilot.waitAgainMs = 500
        Autopilot.testReadLog = { throw java.security.KeyStoreException("not returned") }
        Autopilot.unloadForTest()
        Autopilot.logDayStop(com.optionslab.ira.DayStop.Side.INDEX, stopped = true, by = "by you", at = "10:00")
        // (The stop has looked once and waits; the read comes good; the start is asked at once - it waits its turn.)
        waitUntil("the first look") { Autopilot.timelineUnread.value }
        Autopilot.testReadLog = null
        Autopilot.readAgainNowForTest()
        Autopilot.logDayStop(com.optionslab.ira.DayStop.Side.INDEX, stopped = false, by = "by you", at = "10:05")
        waitUntil("both entries") { Autopilot.book.value.entries.count { it.change.kind == AutoChange.Kind.DAY_STOP } == 2 }
        val stops = Autopilot.book.value.entries.filter { it.change.kind == AutoChange.Kind.DAY_STOP }
        val index = com.optionslab.ira.DayStop.Side.INDEX
        assertEquals(listOf(AutoChange.dayStop(index, true, "by you", "10:00").to, AutoChange.dayStop(index, false, "by you", "10:05").to),
            stops.map { it.change.to })
        assertEquals("the stop closed by the start", AutoChange.Status.KEPT, stops[1].status)
        assertTrue(stops[0].status != AutoChange.Status.KEPT)
    }

    /**
     * 1 Dec 2026 (Boss's exception): each flip of the R52 step-lock exit is in the timeline; the Undo of an on is one tap (it lowers risk), the
     * Undo of an off turns it back on only with the PIN.
     */
    @Test fun theR52StepLockFlipsAreLoggedAndItsUndoOfAnOffTakesThePin() {
        val sl = com.optionslab.app.data.R52StepLockExit
        sl.resetForTest(on = false)
        assertTrue(sl.set(true, pinConfirmed = true).startsWith("On:"))
        waitUntil("the on in the timeline") { Autopilot.book.value.entries.any { it.change.target == AutoChange.R52_STEP_LOCK_TARGET && it.change.to == AutoChange.ON } }
        val on = Autopilot.book.value.entries.last { it.change.target == AutoChange.R52_STEP_LOCK_TARGET }
        assertTrue(on.change.what.contains("failed gates, Boss's exception"))
        assertFalse("undoing an on lowers risk: no PIN", Autopilot.undoNeedsPin(on.id))
        assertTrue(Autopilot.undo(on.id).startsWith("Undone"))
        assertFalse(sl.isOn())
        // Boss's own off, then its Undo: the PIN.
        sl.set(true, pinConfirmed = true)
        sl.set(false)
        waitUntil("the off in the timeline") { Autopilot.book.value.entries.any { it.change.target == AutoChange.R52_STEP_LOCK_TARGET && it.change.to == AutoChange.SWITCHED_OFF } }
        val off = Autopilot.book.value.entries.last { it.change.target == AutoChange.R52_STEP_LOCK_TARGET && it.change.to == AutoChange.SWITCHED_OFF }
        assertTrue(Autopilot.undoNeedsPin(off.id))
        assertEquals(Autopilot.PIN_UNDO, Autopilot.undo(off.id))
        assertFalse("never on without the PIN", sl.isOn())
        assertTrue(Autopilot.undo(off.id, pinConfirmed = true).startsWith("Undone"))
        assertTrue(sl.isOn())
        sl.resetForTest(on = false)
    }

    /**
     * 1 Dec 2026 (Boss's exception): each flip of R51 V3 is in the timeline; the Undo of an on is one tap (it lowers risk), the Undo of an
     * off turns it back on only with the PIN.
     */
    @Test fun theR51V3FlipsAreLoggedAndItsUndoOfAnOffTakesThePin() {
        val v3 = com.optionslab.app.data.R51V3Exit
        v3.resetForTest(on = false)
        assertTrue(v3.set(true, pinConfirmed = true).startsWith("On:"))
        waitUntil("the on in the timeline") { Autopilot.book.value.entries.any { it.change.target == AutoChange.R51_V3_TARGET && it.change.to == AutoChange.ON } }
        val on = Autopilot.book.value.entries.last { it.change.target == AutoChange.R51_V3_TARGET }
        assertTrue(on.change.what.contains("failed gates, Boss's exception"))
        assertFalse("undoing an on lowers risk: no PIN", Autopilot.undoNeedsPin(on.id))
        assertTrue(Autopilot.undo(on.id).startsWith("Undone"))
        assertFalse(v3.isOn())
        v3.set(true, pinConfirmed = true)
        v3.set(false)
        waitUntil("the off in the timeline") { Autopilot.book.value.entries.any { it.change.target == AutoChange.R51_V3_TARGET && it.change.to == AutoChange.SWITCHED_OFF } }
        val off = Autopilot.book.value.entries.last { it.change.target == AutoChange.R51_V3_TARGET && it.change.to == AutoChange.SWITCHED_OFF }
        assertTrue(Autopilot.undoNeedsPin(off.id))
        assertEquals(Autopilot.PIN_UNDO, Autopilot.undo(off.id))
        assertFalse("never on without the PIN", v3.isOn())
        assertTrue(Autopilot.undo(off.id, pinConfirmed = true).startsWith("Undone"))
        assertTrue(v3.isOn())
        v3.resetForTest(on = false)
    }

    /**
     * 1 Dec 2026 (Boss's exception): each flip of the R72 combo is in the timeline; the Undo of an on is one tap (it lowers risk), the Undo of
     * an off turns it back on only with the PIN.
     */
    @Test fun theR72ComboFlipsAreLoggedAndItsUndoOfAnOffTakesThePin() {
        val cb = com.optionslab.app.data.R72ComboExit
        cb.resetForTest(on = false)
        assertTrue(cb.set(true, pinConfirmed = true).startsWith("On:"))
        waitUntil("the on in the timeline") { Autopilot.book.value.entries.any { it.change.target == AutoChange.R72_COMBO_TARGET && it.change.to == AutoChange.ON } }
        val on = Autopilot.book.value.entries.last { it.change.target == AutoChange.R72_COMBO_TARGET }
        assertTrue(on.change.what.contains("failed gates, Boss's exception"))
        assertFalse("undoing an on lowers risk: no PIN", Autopilot.undoNeedsPin(on.id))
        assertTrue(Autopilot.undo(on.id).startsWith("Undone"))
        assertFalse(cb.isOn())
        cb.set(true, pinConfirmed = true)
        cb.set(false)
        waitUntil("the off in the timeline") { Autopilot.book.value.entries.any { it.change.target == AutoChange.R72_COMBO_TARGET && it.change.to == AutoChange.SWITCHED_OFF } }
        val off = Autopilot.book.value.entries.last { it.change.target == AutoChange.R72_COMBO_TARGET && it.change.to == AutoChange.SWITCHED_OFF }
        assertTrue(Autopilot.undoNeedsPin(off.id))
        assertEquals(Autopilot.PIN_UNDO, Autopilot.undo(off.id))
        assertFalse("never on without the PIN", cb.isOn())
        assertTrue(Autopilot.undo(off.id, pinConfirmed = true).startsWith("Undone"))
        assertTrue(cb.isOn())
        cb.resetForTest(on = false)
    }

    /**
     * 1 Dec 2026 (Boss's exception): each flip of Liquidity K75 is in the timeline; the Undo of an on is one tap (it lowers risk), the Undo of
     * an off turns it back on only with the PIN.
     */
    @Test fun liquidityK75FlipsAreLoggedAndItsUndoOfAnOffTakesThePin() {
        val k = com.optionslab.app.data.LiqK75Exit
        k.resetForTest(on = false)
        assertTrue(k.set(true, pinConfirmed = true).startsWith("On:"))
        waitUntil("the on in the timeline") { Autopilot.book.value.entries.any { it.change.target == AutoChange.LIQ_K75_TARGET && it.change.to == AutoChange.ON } }
        val on = Autopilot.book.value.entries.last { it.change.target == AutoChange.LIQ_K75_TARGET }
        assertTrue(on.change.what.contains("failed gates, Boss's exception"))
        assertFalse("undoing an on lowers risk: no PIN", Autopilot.undoNeedsPin(on.id))
        assertTrue(Autopilot.undo(on.id).startsWith("Undone"))
        assertFalse(k.isOn())
        k.set(true, pinConfirmed = true)
        k.set(false)
        waitUntil("the off in the timeline") { Autopilot.book.value.entries.any { it.change.target == AutoChange.LIQ_K75_TARGET && it.change.to == AutoChange.SWITCHED_OFF } }
        val off = Autopilot.book.value.entries.last { it.change.target == AutoChange.LIQ_K75_TARGET && it.change.to == AutoChange.SWITCHED_OFF }
        assertTrue(Autopilot.undoNeedsPin(off.id))
        assertEquals(Autopilot.PIN_UNDO, Autopilot.undo(off.id))
        assertFalse("never on without the PIN", k.isOn())
        assertTrue(Autopilot.undo(off.id, pinConfirmed = true).startsWith("Undone"))
        assertTrue(k.isOn())
        k.resetForTest(on = false)
    }

    /** 22 Nov 2026 (B6-E, round 3): the cheaper strike's one-time mark is written only once its entry is in the saved timeline. */
    @Test fun theCheaperStrikesOnceMarkWaitsForItsEntrysSave() {
        val enc = savedThenUnloaded()
        com.optionslab.app.security.SecurePrefs.putAll(mapOf(com.optionslab.app.data.CheaperStrike.K_ONCE to null))
        Autopilot.waitAgainMs = 50
        Autopilot.testReadLog = { throw java.security.KeyStoreException("not returned") }
        Autopilot.unloadForTest()
        Autopilot.logCheaperStrikeOnOnce()
        waitUntil("a failed look") { Autopilot.timelineUnread.value }
        Thread.sleep(200)
        assertFalse("not marked before its entry is saved", com.optionslab.app.security.SecurePrefs.getBoolean(com.optionslab.app.data.CheaperStrike.K_ONCE, false))
        Autopilot.testReadLog = null
        waitUntil("the mark") { com.optionslab.app.security.SecurePrefs.getBoolean(com.optionslab.app.data.CheaperStrike.K_ONCE, false) }
        assertTrue("its entry in the saved timeline", AutoChange.decode(logText(enc)).entries.any { it.change.target == AutoChange.cheaperStrike(true).target })
    }

    /**
     * 22 Nov 2026 (B6-E, round 3): while the timeline is unread the specialists' nightly tuning and the learning freeze's refresh wait - a
     * freeze already on stays on.
     */
    @Test fun anUnreadTimelinePausesTheTuningAndTheFreezesRefresh() {
        savedThenUnloaded()
        val frozen = com.optionslab.ira.FreezeRule.State(frozen = true, why = "a test's freeze")
        LearningFreeze.setForTest(frozen)
        Autopilot.testReadLog = { throw java.security.KeyStoreException("not returned") }
        Autopilot.unloadForTest()
        Autopilot.ensureLoaded()
        assertFalse(Autopilot.timelineRead)
        LearningFreeze.refresh(day)
        assertTrue("nothing worked out", LearningFreeze.verdicts.value.isEmpty())
        assertEquals("a freeze on stays on", frozen, LearningFreeze.state.value)
        assertTrue(LearningFreeze.holds())
        // No freeze recorded: still held as frozen while the timeline is unread (no verdict can be worked out).
        LearningFreeze.resetForTest()
        assertTrue(LearningFreeze.holds())
        // The specialists' tuning: not tonight while unread - not even marked reviewed.
        ManagerSpecialists.reviewIfDue()
        assertTrue("not reviewed tonight", ManagerSpecialists.book.value.reviewedOn != day.toString())
        // Read: both run.
        Autopilot.testReadLog = null
        Autopilot.readAgainNowForTest()
        ManagerSpecialists.reviewIfDue()
        assertEquals(day.toString(), ManagerSpecialists.book.value.reviewedOn)
        assertFalse("read: the freeze's own state again", LearningFreeze.holds())
        LearningFreeze.resetForTest()
        LearningFreeze.refresh(day)
        assertEquals(2, LearningFreeze.verdicts.value.size)
        LearningFreeze.resetForTest()
    }

    /** 22 Nov 2026 (B6 review, second look): what memory recorded before the read goes on top of the file's timeline - nothing lost. */
    @Test fun theMemorysEntriesGoOnTopOfTheFilesTimeline() {
        val d = day.minusDays(1)
        val (disk, e1) = AutoChange.record(AutoChange.Book(lastRun = d.minusDays(1), trials = 3, blacklist = mapOf("x" to d)), paperMute(),
            AutoChange.Status.KEPT, ms(d), d)
        val (mem, e2) = AutoChange.record(AutoChange.Book(lastRun = d, trials = 1, blacklist = mapOf("x" to d.minusDays(9), "y" to d)),
            paperMute("orb"), AutoChange.Status.PROBATION, ms(d, 12), d)
        assertEquals("the same first id", e1.id, e2.id)
        val m = Autopilot.withEarlier(disk, mem)
        assertEquals(2, m.entries.size)
        assertEquals(e1, m.entries[0])
        assertEquals(e2.copy(id = m.entries[1].id), m.entries[1])
        assertTrue(m.entries[1].id != e1.id)
        assertEquals(d, m.lastRun)
        assertEquals(disk.trials + mem.trials, m.trials)
        assertEquals(mapOf("x" to d, "y" to d), m.blacklist)
        // An entry already in the file is not added twice.
        assertEquals(1, Autopilot.withEarlier(disk, disk).entries.size)
    }

    @Test fun undoingAPaperMuteWhereTheManagerActsLiveTakesThePin() {
        // Review 2 #12: a paper mute also mutes the live book; with the manager acting on live, its undo raises live risk.
        ManagerSpecialists.mute("pine", "oi", by = "Autopilot")
        val (b, e) = AutoChange.record(AutoChange.Book(), paperMute(), AutoChange.Status.PROBATION, ms(day), day)
        Autopilot.setForTest(b)
        assertFalse(Autopilot.undoNeedsPin(e.id))
        TradeManagerHost.setMode("pine", TradeManager.Account.LIVE, TradeManager.Mode.ACT, pinConfirmed = true)
        assertTrue(Autopilot.undoNeedsPin(e.id))
        assertEquals(Autopilot.PIN_UNDO, Autopilot.undo(e.id))
        assertFalse(ManagerSpecialists.configFor("pine", frozen = true).counts("oi"))
        assertEquals(AutoChange.Status.PROBATION, Autopilot.book.value.entries.single().status)
        assertTrue(Autopilot.undo(e.id, pinConfirmed = true).startsWith("Undone"))
        assertTrue(ManagerSpecialists.configFor("pine", frozen = true).counts("oi"))
    }

    @Test fun aRevertItsAgentRefusesIsAskedNotRecordedAsReverted() = runBlocking<Unit> {
        // Review 2 #12: the paper mute's probation says revert, but un-muting where the manager acts on live takes the PIN.
        ManagerSpecialists.mute("pine", "oi", by = "Autopilot")
        TradeManagerHost.setMode("pine", TradeManager.Account.LIVE, TradeManager.Mode.ACT, pinConfirmed = true)
        val then = ms(day.minusDays(8))
        Autopilot.setForTest(AutoChange.record(AutoChange.Book(), paperMute(), AutoChange.Status.PROBATION, then, day.minusDays(8)).first)
        TradeManagerHost.recordsForTest((0 until 20).map { settled(it, then + (it + 1) * 3_600_000L, 400.0 + it) })
        Autopilot.testInputs = { d -> AutoChange.Inputs(d) }
        Autopilot.run(day, healthOnly = false)
        val e = Autopilot.book.value.entries.single()
        assertEquals(AutoChange.Status.REVERT_ASKED, e.status)
        assertFalse(ManagerSpecialists.configFor("pine", frozen = true).counts("oi"))
        // Review G5-1: never without the PIN - its scope is paper, but un-muting where the manager acts on live raises live risk.
        assertEquals(Autopilot.PIN_REVERT, Autopilot.revertWithPin(e.id, pinConfirmed = false))
        assertEquals(AutoChange.Status.REVERT_ASKED, Autopilot.book.value.entries.single().status)
        assertFalse(ManagerSpecialists.configFor("pine", frozen = true).counts("oi"))
        // Boss's revert with his PIN.
        assertTrue(Autopilot.revertWithPin(e.id, pinConfirmed = true).startsWith("Reverted"))
        assertEquals(AutoChange.Status.REVERTED, Autopilot.book.value.entries.single().status)
        assertTrue(ManagerSpecialists.configFor("pine", frozen = true).counts("oi"))
    }

    @Test fun aStricterSelfReviewThresholdIsUndoneWithThePin() {
        // Review G5-3: the drift threshold made stricter on live (3.3 -> 3.2) can be put back - a live raise, so with the PIN only.
        val c = AutoChange.Change(AutoChange.Kind.DRIFT_THRESHOLD, "knob:drift.z_crit", "3.3", "3.2", "drift parks came late",
            AutoChange.Evidence(40, -4_000.0, AgentLessons.Confidence.STRONG, -1), AutoChange.Risk.LOWER, AutoChange.Scope.LIVE, null, -1, 0,
            lo = 2.6, hi = 3.3, what = "the self-review's drift threshold (z)")
        assertNotNull(Autopilot.apply(c, pinConfirmed = false))
        assertEquals(3.2, Autopilot.knob("drift.z_crit"), 1e-9)
        val (b, e) = AutoChange.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, ms(day), day)
        Autopilot.setForTest(b)
        assertTrue(Autopilot.undoNeedsPin(e.id))
        assertEquals(Autopilot.PIN_UNDO, Autopilot.undo(e.id))
        assertEquals(3.2, Autopilot.knob("drift.z_crit"), 1e-9)
        val said = Autopilot.undo(e.id, pinConfirmed = true)
        assertTrue(said, said.startsWith("Undone"))
        assertEquals(3.3, Autopilot.knob("drift.z_crit"), 1e-9)
        // Never loosened by itself: a plain step the looser way is still refused.
        assertNull(Autopilot.apply(c.copy(from = "3.2", to = "3.3"), pinConfirmed = true))
    }

    @Test fun anUnreadableSettingLeavesAutopilotOffAndIsReadAgain() = runBlocking<Unit> {
        // Review G5-4: the vault could not be read at start - Autopilot is OFF (not SAFE), no pass runs, and Boss's setting is
        // read again once the vault can be read.
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(lesson("strat:night (r3)", "Night (R3)", -1, 30))) }
        Autopilot.unloadForTest()
        Autopilot.testModeRead = { error("the settings vault could not be read") }
        Autopilot.ensureLoaded()
        assertEquals(AutoChange.Mode.OFF, Autopilot.mode.value)
        assertFalse(Autopilot.runIfDue(context))
        assertTrue(Autopilot.book.value.entries.isEmpty())
        assertFalse("night_r3" in SmartWorkers.settings.value.paused)
        // Readable again: Boss's own setting.
        Autopilot.testModeRead = { AutoChange.Mode.SHADOW_ONLY.name }
        Autopilot.ensureLoaded()
        assertEquals(AutoChange.Mode.SHADOW_ONLY, Autopilot.mode.value)
    }

    @Test fun theEveningsChangesAreToldAfterAMiddayNotice() = runBlocking<Unit> {
        // Review G5-7: the 12:30 pass made one change and told it; the evening's change is told too (the notice replaced).
        com.optionslab.app.work.Alerts.forgetPosted()
        // (22 Nov 2026: the banners' 20 s repeat filter emptied too - an earlier test's same words would hide the midday notice.)
        com.optionslab.app.testing.Background.clearAlerts()
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(lesson("strat:night (r3)", "Night (R3)", -1, 30))) }
        Autopilot.run(day, healthOnly = true)
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(lesson("trap:stop_hunt", "Trades taken with the trap guard's \"possible stop hunt\" flag up", -1, 30))) }
        Autopilot.run(day, healthOnly = false)
        val said = com.optionslab.app.work.Alerts.posted.map { it.text }.filter { it.startsWith("Autopilot made") }
        assertEquals(said.toString(), listOf("Autopilot made 1 change (1 paper). Tap to review.", "Autopilot made 2 changes (1 paper, 1 shadow). Tap to review."), said)
    }

    @Test fun todaysChangesListAnUndoTheAgentHoldsForThePin() {
        // Review G5-2: a paper mute today, the manager acting on Pine's live trades: "needs your PIN", not "can be undone".
        ManagerSpecialists.mute("pine", "oi", by = "Autopilot")
        TradeManagerHost.setMode("pine", TradeManager.Account.LIVE, TradeManager.Mode.ACT, pinConfirmed = true)
        Autopilot.setForTest(AutoChange.record(AutoChange.Book(), paperMute(), AutoChange.Status.PROBATION, ms(day), day).first)
        val item = ChangeTimelineHost.items(day).single { it.source == com.optionslab.ira.ChangeTimeline.Source.AUTOPILOT }
        assertEquals(com.optionslab.ira.ChangeTimeline.UndoState.NEEDS_PIN, item.undo)
        val plan = ChangeTimelineHost.plan()
        assertTrue(plan.now.none { it.id == item.id })
    }

    @Test fun aMuteBossSaidYesToIsHisHand() {
        // Review 2 #6: an asked mute applied on Boss's yes is "muted by you": Autopilot never un-mutes it by itself.
        val c = paperMute().copy(scope = AutoChange.Scope.LIVE, evidence = AutoChange.Evidence(20, -2_000.0, AgentLessons.Confidence.BUILDING, -1))
        val (b, e) = AutoChange.record(AutoChange.Book(), c, AutoChange.Status.OFFERED, ms(day), day)
        Autopilot.setForTest(b)
        Autopilot.acceptAsked(e.id, pinConfirmed = false)
        val why = checkNotNull(ManagerSpecialists.book.value.frozen["pine"]?.muted?.get("oi"))
        assertTrue(why, why.startsWith("muted by you"))
        val sb = ManagerSpecialists.book.value
        TradeManagerHost.setMode("pine", TradeManager.Account.LIVE, TradeManager.Mode.ACT, pinConfirmed = true)
        val cs = AutoChange.candidates(AutoChange.Inputs(day, listOf(lesson("spec:pine:oi", "The OI specialist on Pine", 1)), policy = TradeManagerHost.policy.value,
            mutedPaper = sb.tuned.mapValues { it.value.muted }, mutedLive = sb.frozen.mapValues { it.value.muted }))
        assertTrue(cs.none { it.kind == AutoChange.Kind.SPECIALIST_MUTE && it.to == AutoChange.COUNTS })
    }

    @Test fun anOrderFlowChangeFromConfirmIsUndoneBackToConfirm() {
        // Review 2 #7: Night's order flow taken from CONFIRM to SHADOW (paper); its undo puts CONFIRM back.
        com.optionslab.app.data.FlowGate.set("night_r3", com.optionslab.ira.OrderFlow.Mode.CONFIRM)
        val c = AutoChange.Change(AutoChange.Kind.FLOW_MODE, "flow:night_r3", "CONFIRM", "SHADOW", "the skipped entries make money",
            AutoChange.Evidence(20, 2_000.0, AgentLessons.Confidence.BUILDING, 1), AutoChange.Risk.RAISE, AutoChange.Scope.PAPER, null, 1, 1,
            what = "Night (R3)'s order flow")
        assertNotNull(Autopilot.apply(c, pinConfirmed = false))
        assertEquals(com.optionslab.ira.OrderFlow.Mode.SHADOW, com.optionslab.app.data.FlowGate.setting("night_r3").mode)
        val (b, e) = AutoChange.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, ms(day), day)
        Autopilot.setForTest(b)
        assertFalse(Autopilot.undoNeedsPin(e.id))
        val said = Autopilot.undo(e.id)
        assertTrue(said, said.startsWith("Undone"))
        assertEquals(com.optionslab.ira.OrderFlow.Mode.CONFIRM, com.optionslab.app.data.FlowGate.setting("night_r3").mode)
        assertEquals(AutoChange.Status.UNDONE, Autopilot.book.value.entries.single().status)
        // Nothing turns it to CONFIRM by itself otherwise.
        assertNull(Autopilot.apply(c.copy(from = "SHADOW", to = "CONFIRM"), pinConfirmed = false))
    }

    @Test fun aWonExperimentDoesNotGraduateWhileAutopilotIsOff() = runBlocking<Unit> {
        // Review 2 #4: Autopilot learning off - a won paper experiment is recorded, not applied.
        val pause = AutoChange.Change(AutoChange.Kind.PAPER_ENTRIES, "paper:night_r3", AutoChange.ON, AutoChange.PAUSED, "loses",
            AutoChange.Evidence(20, -2_000.0, AgentLessons.Confidence.BUILDING, -1), AutoChange.Risk.LOWER, AutoChange.Scope.PAPER, null, -1, -1,
            what = "Night (R3)'s new paper entries")
        val start = ms(day.minusDays(10))
        Autopilot.setForTest(com.optionslab.ira.Experiments.start(AutoChange.Book(), pause, day.minusDays(10), start))
        // Night's paper trades since: every one lost, so the variant (paused: not taken) leads every pair.
        val trips = (0 until 30).map { k ->
            val d = day.minusDays(9L).atTime(9, 0).plusMinutes(k * 20L)
            com.optionslab.ira.Insights.Trip("X", d, d.plusMinutes(10), -800.0, "Night (R3)")
        }
        Autopilot.testReplay = { com.optionslab.ira.Preflight.Data(paperTrips = trips) }
        Autopilot.testInputs = { d -> AutoChange.Inputs(d) }
        Autopilot.setMode(AutoChange.Mode.OFF)
        Autopilot.run(day, healthOnly = false)
        val x = Autopilot.book.value.experiments.single()
        assertEquals(com.optionslab.ira.Experiments.Status.WON, x.status)
        assertFalse("night_r3" in SmartWorkers.settings.value.paused)
        val e = Autopilot.book.value.entries.single()
        assertEquals(AutoChange.Status.SKIPPED, e.status)
        assertTrue(e.note, e.note.startsWith("won, not applied: Autopilot learning is off"))
    }

    @Test fun jarvisAnswersWhatChangedAndUndoIsAsked() = runBlocking<Unit> {
        IraHub.init(context); IraHub.awaitLoadedBlocking()
        Autopilot.testInputs = { d -> AutoChange.Inputs(d, listOf(lesson("strat:night (r3)", "Night (R3)", -1, 30))) }
        Autopilot.run(day, healthOnly = false)
        askAndWait("what did you change today")
        assertTrue(IraHub.state.value.messages.last().text.startsWith("Today, Boss:"))
        askAndWait("why did you pause night")
        assertTrue(IraHub.state.value.messages.last().text.contains("because Night (R3) loses money on paper"))
        askAndWait("how is autopilot doing")
        assertTrue(IraHub.state.value.messages.last().text.startsWith("Autopilot learning is safe:"))
        // "Undo your last change": a request, not done until Boss says yes.
        askAndWait("undo your last change")
        assertEquals(1, IraHub.state.value.pending.size)
        assertTrue("night_r3" in SmartWorkers.settings.value.paused)
        IraHub.confirm(IraHub.state.value.pending.first())
        assertFalse("night_r3" in SmartWorkers.settings.value.paused)
    }
}
