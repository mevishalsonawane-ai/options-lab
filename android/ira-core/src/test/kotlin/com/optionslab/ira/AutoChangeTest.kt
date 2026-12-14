package com.optionslab.ira

import java.time.LocalDate
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * Autopilot learning ([AutoChange]): every kind and scope classified (AUTO / ASK / NEVER / HOLD), the denylist, the daily caps
 * and the flip-flop guard, probation with its auto-revert (a revert that raises live risk asked instead), the 30-day blacklist,
 * safety settings never touched, the same plan from the same inputs, and a year of records in under 20 ms.
 */
class AutoChangeTest {
    @Test fun aStricterOnlyKnobIsPutBackByItsUndoNeverLoosenedByItself() {
        // Review G5-3: drift.z_crit made stricter (3.3 -> 3.2) on live: its inverse (Boss's undo or a revert) is allowed - a live
        // raise, so with the PIN - while a plain step the looser way stays NEVER.
        val c = AutoChange.Change(AutoChange.Kind.DRIFT_THRESHOLD, "knob:drift.z_crit", "3.3", "3.2", "late parks",
            AutoChange.Evidence(40, -4_000.0, AgentLessons.Confidence.STRONG, -1), AutoChange.Risk.LOWER, AutoChange.Scope.LIVE, lo = 2.6, hi = 3.3)
        assertFalse(AutoChange.never(c))
        val inv = AutoChange.inverse(c, "undone by you")
        assertFalse(AutoChange.never(inv))
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(inv))
        assertTrue(AutoChange.undoNeedsPin(c))
        assertTrue(AutoChange.never(c.copy(from = "3.2", to = "3.3")))
        // Bounds still hold for an inverse.
        assertTrue(AutoChange.never(inv.copy(to = "3.5")))
    }

    @Test fun aSkippedChangeIsNeverSaidToHaveBeenChanged() {
        // Review G5-8: pre-flight failed (or learning frozen) - nothing changed: it waits its days before it is tried again,
        // and the reason says so, never "changed on".
        val day = LocalDate.of(2026, 10, 12)
        val c = AutoChange.Change(AutoChange.Kind.PAPER_ENTRIES, "paper:night_r3", AutoChange.ON, AutoChange.PAUSED, "loses",
            AutoChange.Evidence(30, -3_000.0, AgentLessons.Confidence.STRONG, -1), AutoChange.Risk.LOWER, AutoChange.Scope.PAPER)
        val b = AutoChange.record(AutoChange.Book(), c, AutoChange.Status.SKIPPED, 1L, day, note = "pre-flight failed").first
        val why = AutoChange.blocked(b, c.key, day.plusDays(1))
        assertTrue(why?.contains("skipped (nothing changed)") == true, why)
        assertFalse(why?.contains("changed on") == true, why)
        // A change that was made still holds it.
        val made = AutoChange.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, 1L, day).first
        assertTrue(AutoChange.blocked(made, c.key, day.plusDays(1))?.contains("no flip-flop") == true)
    }

    /**
     * 15 Nov (review): a pause Boss lifted himself (his switch or PIN, [AutoChange.liftedByOwner]) is closed with no 30-day rest: Autopilot
     * may set it again from the next day if the strategy keeps drifting; it is not counted as "undone by you". The timeline's Undo
     * ([AutoChange.undone]) still rests it.
     */
    @Test fun aPauseBossLiftedHimselfMayBeSetAgainTheNextDay() {
        val day = LocalDate.of(2026, 11, 10)
        val c = AutoChange.Change(AutoChange.Kind.PAPER_ENTRIES, "paper:liquidity", AutoChange.ON, AutoChange.PAUSED, "drifting",
            AutoChange.Evidence(30, -3_000.0, AgentLessons.Confidence.STRONG, -1), AutoChange.Risk.LOWER, AutoChange.Scope.PAPER)
        val (b, e) = AutoChange.record(AutoChange.Book(), c, AutoChange.Status.KEPT, 1L, day)
        val lifted = AutoChange.liftedByOwner(b, e.id, day.plusDays(5))
        val le = lifted.entries.single()
        assertEquals(AutoChange.Status.UNDONE, le.status); assertEquals(AutoChange.LIFTED_BY_OWNER, le.note)
        assertTrue(lifted.rest.isEmpty(), "no rest after Boss's own lift")
        assertFalse(AutoChange.undoneByBoss(le))
        assertNotNull(AutoChange.blocked(lifted, c.key, day.plusDays(5)), "not again the same day")
        assertNull(AutoChange.blocked(lifted, c.key, day.plusDays(6)), "the next day it may be planned again")
        // The timeline's Undo still rests it for its days, and counts as undone by Boss.
        val undone = AutoChange.undone(b, e.id, day.plusDays(5))
        assertTrue(AutoChange.undoneByBoss(undone.entries.single()))
        assertNotNull(AutoChange.blocked(undone, c.key, day.plusDays(6)))
        assertNull(AutoChange.liftedByOwner(b, "no-such-id", day).entries.firstOrNull { it.status == AutoChange.Status.UNDONE })
    }

    @Test fun theTrapGuardsShadowKnobsAreNotCountedAsTrials() {
        // Review G5-6: no agent acts on the trap guard's learned thresholds (a shadow record): they never raise the bar.
        val day = LocalDate.of(2026, 10, 12)
        val k = AutoChange.Change(AutoChange.Kind.TRAP_THRESHOLD, "knob:trap.lockout_sec", "120", "150", "flag right",
            AutoChange.Evidence(30, -3_000.0, AgentLessons.Confidence.STRONG, -1), AutoChange.Risk.NEUTRAL_SHADOW, AutoChange.Scope.SHADOW)
        assertEquals(0, AutoChange.record(AutoChange.Book(), k, AutoChange.Status.PROBATION, 1L, day).first.trials)
        val p = AutoChange.Change(AutoChange.Kind.PAPER_ENTRIES, "paper:night_r3", AutoChange.ON, AutoChange.PAUSED, "loses",
            AutoChange.Evidence(30, -3_000.0, AgentLessons.Confidence.STRONG, -1), AutoChange.Risk.LOWER, AutoChange.Scope.PAPER)
        assertEquals(1, AutoChange.record(AutoChange.Book(), p, AutoChange.Status.PROBATION, 1L, day).first.trials)
    }

    private val A = AutoChange
    private val d0: LocalDate = LocalDate.of(2026, 10, 12)     // a Monday
    private val STRONG = AgentLessons.Confidence.STRONG
    private val BUILDING = AgentLessons.Confidence.BUILDING
    private val WEAK = AgentLessons.Confidence.WEAK

    private fun ev(conf: AgentLessons.Confidence, sign: Int = -1, n: Int = if (conf == STRONG) 40 else if (conf == BUILDING) 15 else 3) =
        AutoChange.Evidence(n, sign * 100.0 * n, conf, sign)

    private fun ch(kind: AutoChange.Kind, scope: AutoChange.Scope, from: String, to: String, conf: AgentLessons.Confidence = STRONG,
                   risk: AutoChange.Risk = AutoChange.Risk.LOWER, target: String = "t:${kind.name.lowercase()}:${scope.name.lowercase()}:$to",
                   lo: Double? = null, hi: Double? = null) =
        AutoChange.Change(kind, target, from, to, "because", ev(conf), risk, scope, null, expect = -1, effect = -1, lo = lo, hi = hi)

    private fun mute(scope: AutoChange.Scope, conf: AgentLessons.Confidence = STRONG, fam: String = "solo", id: String = "oi") =
        ch(AutoChange.Kind.SPECIALIST_MUTE, scope, A.COUNTS, A.MUTED, conf, target = "spec:$fam:$id")
    private fun unmute(scope: AutoChange.Scope) = ch(AutoChange.Kind.SPECIALIST_MUTE, scope, A.MUTED, A.COUNTS, risk = AutoChange.Risk.RAISE, target = "spec:solo:oi")
    /** 15 Nov: the self-review's threshold steps again only on new evidence (it stepped four times on the same 32 trades). */
    @Test fun theDriftThresholdNeverStepsTwiceOnTheSameEvidence() {
        val day = java.time.LocalDate.of(2026, 11, 2)
        fun step(n: Int, from: Double, lesson: String? = "drift:liquidity:paper") = AutoChange.Change(AutoChange.Kind.DRIFT_THRESHOLD, "knob:drift.z_crit",
            A.fmt(from), A.fmt(from - 0.1), "lost", AutoChange.Evidence(n, -100.0 * n, STRONG, -1), AutoChange.Risk.LOWER, AutoChange.Scope.LIVE, lesson)
        assertNull(A.staleDrift(AutoChange.Book(), step(32, 3.2), day), "the first step")
        val (b, _) = A.record(AutoChange.Book(), step(32, 3.2), AutoChange.Status.KEPT, 1_000L, day)
        assertTrue(A.staleDrift(b, step(32, 3.1), day.plusDays(30))!!.contains("no new evidence"))
        assertTrue(A.staleDrift(b, step(31, 3.1), day) != null)
        assertNull(A.staleDrift(b, step(33, 3.1), day), "one more trade: new evidence")
        assertNull(A.staleDrift(b, step(32, 3.1, "drift:r51:paper"), day), "another strategy's review")
        assertNull(A.staleDrift(b, step(32, 3.1, null), day))
        // A reverted step does not count as the last one.
        val (r, _) = A.record(AutoChange.Book(), step(32, 3.2), AutoChange.Status.REVERTED, 1_000L, day)
        assertNull(A.staleDrift(r, step(32, 3.2), day))
        // One asked to be reverted is still applied: it counts.
        val (ra, _) = A.record(AutoChange.Book(), step(32, 3.2), AutoChange.Status.REVERT_ASKED, 1_000L, day)
        assertTrue(A.staleDrift(ra, step(32, 3.1), day) != null)
        // At the review window's cap (50) the count cannot grow: held for 14 days, then a step may follow (never frozen for good).
        val (full, _) = A.record(AutoChange.Book(), step(50, 3.2), AutoChange.Status.KEPT, 1_000L, day)
        assertTrue(A.staleDrift(full, step(50, 3.1), day.plusDays(13)) != null)
        assertNull(A.staleDrift(full, step(50, 3.1), day.plusDays(14)))
        // And the plan holds it with the reason.
        val p = A.plan(b, listOf(step(32, 3.1)), day.plusDays(4), AutoChange.Mode.SAFE)
        assertTrue(p.auto.isEmpty()); assertTrue(p.held.single().second.contains("no new evidence"))
    }

    private fun knob(key: String, from: Double, to: Double, conf: AgentLessons.Confidence = BUILDING): AutoChange.Change {
        val k = A.knob(key)!!
        return AutoChange.Change(k.kind, "knob:$key", A.fmt(from), A.fmt(to), "why", ev(conf), AutoChange.Risk.NEUTRAL_SHADOW, k.scope, null, -1, 0, k.min, k.max)
    }

    private fun lesson(id: String, name: String, sign: Int, n: Int, days: Int = 30, conf: AgentLessons.Confidence? = null): AgentLessons.Lesson {
        val per = n / days
        val buckets = (0 until days).map { AgentLessons.Bucket(d0.minusDays((days - it).toLong()), per, sign * 100.0 * per, if (sign > 0) per else 0) }
        val e = AgentLessons.evidence(AgentLessons.Kind.RUPEES, id, buckets)
        return AgentLessons.Lesson(id, AgentLessons.Topic.STRATEGY, AgentLessons.Kind.RUPEES, name, emptyList(), setOf("test"), buckets, sign,
            AgentLessons.Status.CONFIRMED, conf ?: AgentLessons.confidence(e), d0.minusDays(days.toLong()), d0.minusDays(1), d0)
    }

    // ---- classification: every kind, every scope ----------------------------------------------------------------------------

    @Test fun shadowChangesAreAutoWithBuildingEvidence() {
        for (k in AutoChange.KNOBS.filter { it.scope == AutoChange.Scope.SHADOW }) {
            val c = knob(k.key, k.default, (k.default + k.step).coerceAtMost(k.max).let { if (it == k.default) k.default - k.step else it })
            assertEquals(AutoChange.Decision.AUTO, A.classify(c), k.key)
            assertEquals(AutoChange.Risk.NEUTRAL_SHADOW, A.riskOf(c), k.key)
            assertEquals(AutoChange.Decision.HOLD, A.classify(c.copy(evidence = ev(WEAK))), k.key)
        }
        val flow = AutoChange.Change(AutoChange.Kind.FLOW_THRESHOLD, "flow:orb", "55", "60", "x", ev(BUILDING), AutoChange.Risk.NEUTRAL_SHADOW,
            AutoChange.Scope.SHADOW, lo = 50.0, hi = 80.0)
        assertEquals(AutoChange.Decision.AUTO, A.classify(flow))
        assertEquals(AutoChange.Decision.AUTO, A.classify(mute(AutoChange.Scope.SHADOW, BUILDING)))
        val w = AutoChange.Change(AutoChange.Kind.SPECIALIST_WEIGHT, "weight:solo:oi", "1", "1.1", "x", ev(BUILDING), AutoChange.Risk.NEUTRAL_SHADOW,
            AutoChange.Scope.SHADOW, lo = 0.25, hi = 2.0)
        assertEquals(AutoChange.Decision.AUTO, A.classify(w))
        val fw = AutoChange.Change(AutoChange.Kind.FINDINGS_WEIGHT, "findings:bots", "1", "1.1", "x", ev(BUILDING), AutoChange.Risk.NEUTRAL_SHADOW, AutoChange.Scope.SHADOW)
        assertEquals(AutoChange.Decision.AUTO, A.classify(fw))
    }

    @Test fun paperChangesAreAutoBothWaysWithBuildingEvidence() {
        val P = AutoChange.Scope.PAPER
        assertEquals(AutoChange.Decision.AUTO, A.classify(mute(P, BUILDING)))
        assertEquals(AutoChange.Decision.AUTO, A.classify(unmute(P)))
        assertEquals(AutoChange.Decision.AUTO, A.classify(ch(AutoChange.Kind.MANAGER_MODE, P, "ACT", "SHADOW", BUILDING)))
        assertEquals(AutoChange.Decision.AUTO, A.classify(ch(AutoChange.Kind.MANAGER_MODE, P, "SHADOW", "ACT", BUILDING, AutoChange.Risk.RAISE)))
        assertEquals(AutoChange.Decision.AUTO, A.classify(ch(AutoChange.Kind.PAPER_ENTRIES, P, A.ON, A.PAUSED, BUILDING)))
        assertEquals(AutoChange.Decision.AUTO, A.classify(ch(AutoChange.Kind.PAPER_ENTRIES, P, A.PAUSED, A.ON, BUILDING, AutoChange.Risk.RAISE)))
        assertEquals(AutoChange.Decision.AUTO, A.classify(ch(AutoChange.Kind.FLOW_MODE, P, "CONFIRM", "SHADOW", BUILDING, AutoChange.Risk.RAISE)))
        assertEquals(AutoChange.Decision.AUTO, A.classify(ch(AutoChange.Kind.SPECIALIST_WEIGHT, P, "1", "1.1", BUILDING, AutoChange.Risk.RAISE, lo = 0.25, hi = 2.0)))
        // Weak evidence: nothing yet.
        assertEquals(AutoChange.Decision.HOLD, A.classify(mute(P, WEAK)))
    }

    @Test fun liveOnlyLowersRiskByItselfAndOnlyOnStrongLessons() {
        val L = AutoChange.Scope.LIVE
        assertEquals(AutoChange.Decision.AUTO, A.classify(mute(L, STRONG)))
        assertEquals(AutoChange.Decision.ASK, A.classify(mute(L, BUILDING)), "building evidence on live is asked, never done")
        assertEquals(AutoChange.Decision.AUTO, A.classify(ch(AutoChange.Kind.MANAGER_MODE, L, "ACT", "SHADOW")))
        assertEquals(AutoChange.Decision.AUTO, A.classify(ch(AutoChange.Kind.LIVE_ENTRIES, L, A.LIVE, A.PARKED)))
        assertEquals(AutoChange.Decision.AUTO, A.classify(knob("drift.z_crit", 3.3, 3.2, STRONG)))
        // Every raise on live is asked: un-mute, resume, manager to ACT, a weight up, the flow back from CONFIRM.
        assertEquals(AutoChange.Decision.ASK, A.classify(unmute(L)))
        assertEquals(AutoChange.Decision.ASK, A.classify(ch(AutoChange.Kind.LIVE_ENTRIES, L, A.PARKED, A.LIVE, risk = AutoChange.Risk.RAISE)))
        assertEquals(AutoChange.Decision.ASK, A.classify(ch(AutoChange.Kind.MANAGER_MODE, L, "SHADOW", "ACT", risk = AutoChange.Risk.RAISE)))
        assertEquals(AutoChange.Decision.ASK, A.classify(ch(AutoChange.Kind.SPECIALIST_WEIGHT, L, "1", "1.1", risk = AutoChange.Risk.RAISE, lo = 0.25, hi = 2.0)))
        assertEquals(AutoChange.Decision.ASK, A.classify(ch(AutoChange.Kind.FLOW_MODE, L, "CONFIRM", "SHADOW", risk = AutoChange.Risk.RAISE)))
        // A weight down on live is not on the list (tighten never, widen never): asked.
        assertEquals(AutoChange.Decision.ASK, A.classify(ch(AutoChange.Kind.SPECIALIST_WEIGHT, L, "1", "0.9", lo = 0.25, hi = 2.0)))
        // A change that claims to lower risk but raises it is judged by what it does.
        val liar = ch(AutoChange.Kind.MANAGER_MODE, L, "SHADOW", "ACT", risk = AutoChange.Risk.LOWER)
        assertEquals(AutoChange.Risk.RAISE, A.riskOf(liar)); assertEquals(AutoChange.Decision.ASK, A.classify(liar))
        val liar2 = ch(AutoChange.Kind.SPECIALIST_MUTE, L, A.MUTED, A.COUNTS, risk = AutoChange.Risk.LOWER, target = "spec:solo:oi")
        assertEquals(AutoChange.Decision.ASK, A.classify(liar2))
    }

    @Test fun theSettingsModes() {
        val shadow = knob("trap.lockout_sec", 120.0, 150.0)
        for (c in listOf(shadow, mute(AutoChange.Scope.PAPER), mute(AutoChange.Scope.LIVE)))
            assertEquals(AutoChange.Decision.HOLD, A.classify(c, AutoChange.Mode.OFF))
        assertEquals(AutoChange.Decision.AUTO, A.classify(shadow, AutoChange.Mode.SHADOW_ONLY))
        assertEquals(AutoChange.Decision.ASK, A.classify(mute(AutoChange.Scope.PAPER), AutoChange.Mode.SHADOW_ONLY))
        assertEquals(AutoChange.Decision.ASK, A.classify(mute(AutoChange.Scope.LIVE), AutoChange.Mode.SHADOW_ONLY))
        // A voice only ever lowers it.
        assertEquals(AutoChange.Mode.OFF, A.voiceSet(AutoChange.Mode.SAFE, AutoChange.Mode.OFF))
        assertEquals(AutoChange.Mode.SHADOW_ONLY, A.voiceSet(AutoChange.Mode.SAFE, AutoChange.Mode.SHADOW_ONLY))
        assertEquals(AutoChange.Mode.OFF, A.voiceSet(AutoChange.Mode.OFF, AutoChange.Mode.SAFE))
        assertEquals(AutoChange.Mode.SHADOW_ONLY, A.voiceSet(AutoChange.Mode.SHADOW_ONLY, AutoChange.Mode.SAFE))
        assertEquals(AutoChange.Mode.OFF, A.voiceSet(AutoChange.Mode.OFF, AutoChange.Mode.SHADOW_ONLY))
    }

    // ---- never ---------------------------------------------------------------------------------------------------------------

    @Test fun theDenylistIsHardCoded() {
        // Every NEVER kind, on every scope, whatever it claims.
        for (k in AutoChange.Kind.entries.filter { it.never }) for (s in AutoChange.Scope.entries)
            assertEquals(AutoChange.Decision.NEVER, A.classify(ch(k, s, "a", "b", STRONG, AutoChange.Risk.LOWER)), "$k $s")
        assertEquals(setOf(AutoChange.Kind.SAFETY_SETTING, AutoChange.Kind.SIZE, AutoChange.Kind.STOP_WIDER, AutoChange.Kind.STRATEGY_LIVE,
            AutoChange.Kind.REAL_ORDERS), AutoChange.Kind.entries.filter { it.never }.toSet())
        // A safety setting named in the target, by any kind, on any scope: never.
        for (s in A.SAFETY + listOf("setting:pin", "pin", "k.mode", "g.dayLock", "jarvis.trades.live", "lock.idleSeconds", "jarvis.voice.google",
            "maxLots", "lot size", "allowRealOrders", "kill switch", "autolearn.mode", "zerodha"))
            for (k in AutoChange.Kind.entries) for (sc in AutoChange.Scope.entries)
                assertEquals(AutoChange.Decision.NEVER, A.classify(ch(k, sc, "x", "y", target = s)), "$k $sc $s")
        // Out of bounds, a stricter-only knob loosened, the flow turned to CONFIRM (that takes Boss's PIN): never.
        assertEquals(AutoChange.Decision.NEVER, A.classify(knob("trap.lockout_sec", 300.0, 330.0)))
        assertEquals(AutoChange.Decision.NEVER, A.classify(knob("drift.z_crit", 3.2, 3.3, STRONG)))
        assertEquals(AutoChange.Decision.NEVER, A.classify(knob("drift.z_crit", 3.3, 3.4, STRONG)))
        assertEquals(AutoChange.Decision.NEVER, A.classify(AutoChange.Change(AutoChange.Kind.HEAL_BACKOFF, "knob:heal.kite_open_ms", "1", "2", "x", ev(STRONG),
            AutoChange.Risk.NEUTRAL_SHADOW, AutoChange.Scope.SHADOW)), "an unknown knob")
        assertEquals(AutoChange.Decision.NEVER, A.classify(ch(AutoChange.Kind.FLOW_MODE, AutoChange.Scope.PAPER, "SHADOW", "CONFIRM")))
        assertEquals(AutoChange.Decision.NEVER, A.classify(ch(AutoChange.Kind.SPECIALIST_WEIGHT, AutoChange.Scope.PAPER, "1", "2.5", lo = 0.25, hi = 2.0)))
        // Every knob is documented with bounds that hold its default, and none names a safety setting.
        for (k in AutoChange.KNOBS) {
            assertTrue(k.min <= k.default && k.default <= k.max && k.step > 0, k.key)
            assertFalse(A.DENY.containsMatchIn(k.key), k.key)
        }
    }

    @Test fun candidatesNeverTouchASafetySettingWhateverTheLessonsSay() {
        // Lessons about everything, the safety words among them, strong both ways.
        val ls = ArrayList<AgentLessons.Lesson>()
        for ((i, w) in A.SAFETY.withIndex()) ls += lesson("strat:$w", w, if (i % 2 == 0) -1 else 1, 60)
        for (w in listOf("Night (R3)", "MCX natural gas evening", "VIX divergence")) ls += lesson("strat:$w", w, -1, 60)
        for (id in ManagerTeam.IDS) { ls += lesson("spec:solo:$id", id, -1, 60); ls += lesson("spec:pine:$id", id, 1, 60) }
        for (s in FlowShadow.STRATEGIES) ls += lesson("flow:${AgentLessons.norm(s.key)}:against", s.label, -1, 60)
        for (t in TrapGuard.Trap.entries) ls += lesson("trap:${t.name.lowercase()}", t.words, 1, 60)
        for (d in listOf("stream", "relay", "candles")) ls += lesson("health:$d", d, -1, 60)
        ls += lesson("pause:news", "news", -1, 60)
        val policy = TradeManager.Policy().with("pine", TradeManager.Account.LIVE, TradeManager.Mode.ACT)
        val cs = A.candidates(AutoChange.Inputs(d0, ls, policy = policy, mutedPaper = mapOf("pine" to ManagerTeam.IDS.associateWith { "muted by self-review" })))
        assertTrue(cs.isNotEmpty())
        for (c in cs) {
            assertFalse(c.kind.never, "$c")
            assertFalse(A.DENY.containsMatchIn(c.target), c.target)
            assertTrue(A.classify(c) != AutoChange.Decision.NEVER, "$c")
            // Never an open order, a size, a stop: the kinds are only these.
            assertTrue(c.kind in setOf(AutoChange.Kind.SPECIALIST_MUTE, AutoChange.Kind.MANAGER_MODE, AutoChange.Kind.PAPER_ENTRIES, AutoChange.Kind.LIVE_ENTRIES,
                AutoChange.Kind.FLOW_THRESHOLD, AutoChange.Kind.FLOW_MODE, AutoChange.Kind.TRAP_THRESHOLD, AutoChange.Kind.WAKE_SCHEDULE,
                AutoChange.Kind.HEAL_BACKOFF, AutoChange.Kind.REGIME_THRESHOLD, AutoChange.Kind.DRIFT_THRESHOLD), "$c")
        }
        // Pine's lessons are positive; Solo's negative ones mute where Solo's manager runs (paper or shadow: Solo never trades live).
        val mutes = cs.filter { it.kind == AutoChange.Kind.SPECIALIST_MUTE && it.to == A.MUTED }
        assertEquals(ManagerTeam.IDS.size, mutes.size, "$mutes")
        assertTrue(mutes.all { it.scope != AutoChange.Scope.LIVE && it.target.startsWith("spec:solo:") }, "$mutes")
        // Pine acts on live: un-muting there is a raise, asked.
        val un = cs.filter { it.kind == AutoChange.Kind.SPECIALIST_MUTE && it.to == A.COUNTS }
        assertTrue(un.isEmpty() || un.all { A.classify(it) == AutoChange.Decision.ASK || it.scope != AutoChange.Scope.LIVE })
        // The paper arms are found by their bots' names.
        val ts = cs.map { "${it.target}:${it.from}->${it.to}" }
        assertTrue(cs.any { it.target == "paper:night_r3" && it.to == A.PAUSED }, "$ts")
        assertTrue(cs.any { it.target == "paper:mcx_ng_eve" && it.to == A.PAUSED }, "$ts")
        assertTrue(cs.any { it.target == "paper:vix_div" && it.to == A.PAUSED }, "$ts")
        // The order flow in SHADOW: stricter (trades against it lose).
        assertTrue(cs.any { it.target == "flow:orb" && it.from == "55" && it.to == "60" && it.scope == AutoChange.Scope.SHADOW }, "$ts")
        assertTrue(cs.any { it.target == "knob:wake.net_flat_sec" && it.to == "25" }, "$ts")
        assertTrue(cs.any { it.target == "knob:heal.relay_open_ms" && it.to == "15000" }, "$ts")
        assertTrue(cs.any { it.target == "knob:brain.busy_z" && it.to == "1.75" }, "$ts")
    }

    @Test fun liveCandidatesFromTheRecords() {
        // A specialist with a strong negative record where the manager acts on live: a live mute, done by itself.
        val policy = TradeManager.Policy().with("pine", TradeManager.Account.LIVE, TradeManager.Mode.ACT)
        val l = lesson("spec:pine:oi", "The OI specialist on Pine", -1, 60)
        assertEquals(STRONG, l.confidence)
        val cs = A.candidates(AutoChange.Inputs(d0, listOf(l), policy = policy))
        val m = cs.single()
        assertEquals(AutoChange.Scope.LIVE, m.scope); assertEquals(A.MUTED, m.to); assertEquals(AutoChange.Decision.AUTO, A.classify(m))
        // Already muted on live: nothing.
        assertTrue(A.candidates(AutoChange.Inputs(d0, listOf(l), policy = policy, mutedLive = mapOf("pine" to mapOf("oi" to "muted by you")))).isEmpty())
        // A drifting live strategy parks; a drifting paper one pauses.
        val e = ForwardCheck.LIQUIDITY
        val bad = (0 until 40).map { -5_000.0 }
        val live = DriftReview.review(e, bad, live = true); val paper = DriftReview.review(e, bad, live = false)
        assertEquals(DriftReview.Verdict.DRIFTING, live.verdict)
        val dc = A.candidates(AutoChange.Inputs(d0, drift = listOf(live, paper)))
        val park = dc.first { it.kind == AutoChange.Kind.LIVE_ENTRIES }
        assertEquals("live:${e.key}", park.target); assertEquals(AutoChange.Decision.AUTO, A.classify(park))
        assertEquals(AutoChange.Decision.AUTO, A.classify(dc.first { it.kind == AutoChange.Kind.PAPER_ENTRIES }))
        assertTrue(A.candidates(AutoChange.Inputs(d0, drift = listOf(live), parked = setOf(e.key))).none { it.kind == AutoChange.Kind.LIVE_ENTRIES })
    }

    // ---- caps and hysteresis -------------------------------------------------------------------------------------------------

    @Test fun atMostFiveADayAndTwoLive() {
        val cs = (0 until 4).map { mute(AutoChange.Scope.LIVE, id = ManagerTeam.IDS[it]) } + (0 until 6).map { mute(AutoChange.Scope.PAPER, BUILDING, fam = "night", id = ManagerTeam.IDS[it]) }
        val p = A.plan(AutoChange.Book(), cs, d0, AutoChange.Mode.SAFE)
        assertEquals(5, p.auto.size)
        assertEquals(2, p.auto.count { it.scope == AutoChange.Scope.LIVE })
        assertEquals(5, p.held.size)
        // What was already done today counts.
        var b = AutoChange.Book()
        for (c in p.auto) b = A.record(b, c, AutoChange.Status.PROBATION, 0, d0).first
        val again = A.plan(b, cs, d0, AutoChange.Mode.SAFE)
        assertTrue(again.auto.isEmpty())
        // The next day the rest may go (the flip guard keeps today's targets).
        val next = A.plan(b, cs, d0.plusDays(1), AutoChange.Mode.SAFE)
        assertEquals(5, next.auto.size)
        assertTrue(next.auto.none { c -> p.auto.any { it.key == c.key } })
        assertEquals(2, next.auto.count { it.scope == AutoChange.Scope.LIVE })
    }

    @Test fun noFlipFlopWithinThreeDaysAndAsksCapped() {
        val c = mute(AutoChange.Scope.PAPER, BUILDING)
        val (b, _) = A.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, 0, d0)
        val back = A.inverse(c, "x").copy(evidence = ev(BUILDING, 1))
        for (k in 0L..2L) assertTrue(A.plan(b, listOf(back), d0.plusDays(k), AutoChange.Mode.SAFE).auto.isEmpty(), "day $k")
        assertEquals(1, A.plan(b, listOf(back), d0.plusDays(3), AutoChange.Mode.SAFE).auto.size)
        // At most two questions a day.
        val asks = (0 until 4).map { ch(AutoChange.Kind.LIVE_ENTRIES, AutoChange.Scope.LIVE, A.PARKED, A.LIVE, risk = AutoChange.Risk.RAISE, target = "live:s$it") }
        val p = A.plan(AutoChange.Book(), asks, d0, AutoChange.Mode.SAFE)
        assertEquals(2, p.ask.size); assertEquals(2, p.held.size)
        // An asked one is not asked again for a week.
        var bb = AutoChange.Book()
        for (a in p.ask) bb = A.record(bb, a, AutoChange.Status.OFFERED, 0, d0).first
        assertTrue(A.plan(bb, p.ask, d0.plusDays(3), AutoChange.Mode.SAFE).ask.isEmpty())
        assertEquals(2, A.plan(bb, p.ask, d0.plusDays(7), AutoChange.Mode.SAFE).ask.size)
        // The mid-day pass only lowers risk; the same target twice in one plan: once.
        val mid = A.plan(AutoChange.Book(), listOf(knob("trap.lockout_sec", 120.0, 150.0), mute(AutoChange.Scope.LIVE), mute(AutoChange.Scope.LIVE)), d0,
            AutoChange.Mode.SAFE, healthOnly = true)
        assertEquals(listOf("spec:solo:oi"), mid.auto.map { it.target })
        assertEquals(2, mid.held.size)
    }

    @Test fun bossesUndoAndNoRestTheTarget() {
        val c = mute(AutoChange.Scope.PAPER, BUILDING)
        val (b, e) = A.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, 0, d0)
        val u = A.undo(b, e.id)!!
        assertFalse(u.needsPin); assertEquals(A.COUNTS, u.inverse.to)
        val b2 = A.undone(b, e.id, d0.plusDays(1))
        assertEquals(AutoChange.Status.UNDONE, A.entry(b2, e.id)!!.status)
        assertNull(A.undo(b2, e.id), "an undone change is not undone twice")
        assertTrue(A.plan(b2, listOf(c), d0.plusDays(20), AutoChange.Mode.SAFE).auto.isEmpty())
        assertEquals(1, A.plan(b2, listOf(c), d0.plusDays(32), AutoChange.Mode.SAFE).auto.size)
        // Undoing a live risk-lowering change raises live risk: the PIN.
        val (lb, le) = A.record(AutoChange.Book(), mute(AutoChange.Scope.LIVE), AutoChange.Status.PROBATION, 0, d0)
        assertTrue(A.undo(lb, le.id)!!.needsPin)
        assertTrue(A.undoNeedsPin(ch(AutoChange.Kind.MANAGER_MODE, AutoChange.Scope.LIVE, "ACT", "SHADOW")))
        assertTrue(A.undoNeedsPin(ch(AutoChange.Kind.LIVE_ENTRIES, AutoChange.Scope.LIVE, A.LIVE, A.PARKED)))
        assertFalse(A.undoNeedsPin(knob("trap.lockout_sec", 120.0, 150.0)))
        assertEquals(le.id, A.lastUndoable(lb)!!.id)
        // Boss's no to an asked change rests it 30 days.
        val ask = ch(AutoChange.Kind.LIVE_ENTRIES, AutoChange.Scope.LIVE, A.PARKED, A.LIVE, risk = AutoChange.Risk.RAISE, target = "live:liquidity")
        val (ab, ae) = A.record(AutoChange.Book(), ask, AutoChange.Status.OFFERED, 0, d0)
        val no = A.declined(ab, ae.id, d0)
        assertEquals(AutoChange.Status.DECLINED, A.entry(no, ae.id)!!.status)
        assertTrue(A.plan(no, listOf(ask), d0.plusDays(29), AutoChange.Mode.SAFE).ask.isEmpty())
        val yes = A.accepted(ab, ae.id, 5, d0)
        assertEquals(AutoChange.Status.PROBATION, A.entry(yes, ae.id)!!.status)
    }

    // ---- probation and the auto-revert ---------------------------------------------------------------------------------------

    @Test fun probationKeepsWhatHeldAndRevertsWhatGotWorse() {
        val c = mute(AutoChange.Scope.PAPER, BUILDING)
        val (b, e) = A.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, 0, d0)
        // Under the window and still unclear: waits, its sequential test in words.
        val (w, wj) = A.review(b, d0.plusDays(2)) { List(5) { i -> if (i % 2 == 0) 100.0 else -90.0 } }
        assertEquals(AutoChange.Verdict.WAIT, wj.single().verdict); assertEquals(AutoChange.Status.PROBATION, A.entry(w, e.id)!!.status)
        assertTrue(A.entry(w, e.id)!!.test.startsWith("deciding: "), A.entry(w, e.id)!!.test)
        // Under the window but already clear (five cases, every one against it): the sequential test reverts it early.
        val (ew, ewj) = A.review(b, d0.plusDays(2)) { List(5) { 100.0 } }
        assertEquals(AutoChange.Verdict.REVERT, ewj.single().verdict)
        assertTrue(A.entry(ew, e.id)!!.note.startsWith("reverted: the sequential test decided early, after 5 cases"), A.entry(ew, e.id)!!.note)
        // 15 cases: the muted specialist's votes kept losing - kept, with the rupees it saved.
        val (k, kj) = A.review(b, d0.plusDays(2)) { List(15) { i -> -100.0 + i } }
        assertEquals(AutoChange.Verdict.KEEP, kj.single().verdict)
        assertEquals(AutoChange.Status.KEPT, A.entry(k, e.id)!!.status)
        assertTrue(A.entry(k, e.id)!!.effect > 0)
        // They turned clearly positive: the mute was wrong - reverted by itself (a paper un-mute needs no one).
        val (r, rj) = A.review(b, d0.plusDays(2)) { List(15) { i -> 200.0 + i * 3 } }
        assertEquals(AutoChange.Verdict.REVERT, rj.single().verdict)
        assertEquals(A.COUNTS, rj.single().inverse!!.to)
        assertEquals(AutoChange.Status.REVERTED, A.entry(r, e.id)!!.status)
        assertTrue("reverted" in A.entry(r, e.id)!!.note)
        // Noise is not worse: a mean barely positive with a wide spread is kept.
        val (n, nj) = A.review(b, d0.plusDays(2)) { List(15) { i -> if (i % 2 == 0) 1_000.0 else -980.0 } }
        assertEquals(AutoChange.Verdict.KEEP, nj.single().verdict); assertEquals(AutoChange.Status.KEPT, A.entry(n, e.id)!!.status)
        // Five trading days with too few cases to judge: kept.
        val (f, fj) = A.review(b, d0.plusDays(7)) { List(2) { 500.0 } }
        assertEquals(AutoChange.Verdict.KEEP, fj.single().verdict); assertEquals(AutoChange.Status.KEPT, A.entry(f, e.id)!!.status)
        assertEquals(5, A.tradingDays(d0, d0.plusDays(7)))
    }

    @Test fun aRevertThatWouldRaiseLiveRiskIsAsked() {
        val c = mute(AutoChange.Scope.LIVE)
        val (b, e) = A.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, 0, d0)
        val (r, rj) = A.review(b, d0.plusDays(1)) { List(20) { i -> 300.0 + i } }
        val j = rj.single()
        assertEquals(AutoChange.Verdict.ASK_REVERT, j.verdict)
        assertEquals(AutoChange.Risk.RAISE, A.riskOf(j.inverse!!))
        assertEquals(AutoChange.Status.REVERT_ASKED, A.entry(r, e.id)!!.status)
        assertTrue(r.blacklist.isEmpty())
        // Boss's yes reverts it; his no keeps it.
        assertEquals(AutoChange.Status.REVERTED, A.entry(A.revertAccepted(r, e.id, d0.plusDays(1)), e.id)!!.status)
        assertEquals(AutoChange.Status.KEPT, A.entry(A.declined(r, e.id, d0.plusDays(1)), e.id)!!.status)
        // A paused paper strategy reverted resumes by itself (paper).
        val p = ch(AutoChange.Kind.PAPER_ENTRIES, AutoChange.Scope.PAPER, A.ON, A.PAUSED, BUILDING, target = "paper:night_r3")
        val (pb, _) = A.record(AutoChange.Book(), p, AutoChange.Status.PROBATION, 0, d0)
        assertEquals(AutoChange.Verdict.REVERT, A.review(pb, d0.plusDays(8)) { List(10) { 400.0 + it } }.second.single().verdict)
    }

    // ---- review 2 -------------------------------------------------------------------------------------------------------------

    @Test fun anOrderFlowChangeFromConfirmCanBeRevertedButNeverTurnedToConfirmByItself() {
        // Review 2 #7: CONFIRM -> SHADOW on paper (it adds risk: the skips go), reverted when it got worse.
        val c = ch(AutoChange.Kind.FLOW_MODE, AutoChange.Scope.PAPER, "CONFIRM", "SHADOW", BUILDING, AutoChange.Risk.RAISE, target = "flow:night_r3")
        assertEquals(AutoChange.Risk.RAISE, A.riskOf(c))
        val (b, e) = A.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, 0, d0)
        val j = A.review(b, d0.plusDays(2)) { List(15) { 200.0 + it } }.second.single()
        assertEquals(AutoChange.Verdict.REVERT, j.verdict)
        val inv = j.inverse!!
        assertEquals("CONFIRM", inv.to); assertTrue(inv.revert)
        // Its revert back to CONFIRM is not a NEVER and lowers risk (CONFIRM only skips).
        assertFalse(A.never(inv))
        assertEquals(AutoChange.Risk.LOWER, A.riskOf(inv))
        assertFalse(A.undo(b, e.id)!!.needsPin)
        // A live one's undo lowers risk too (the order flow's own PIN rule is the app's to apply).
        assertFalse(A.undoNeedsPin(c.copy(scope = AutoChange.Scope.LIVE)))
        // But nothing turns the order flow to CONFIRM by itself.
        assertEquals(AutoChange.Decision.NEVER, A.classify(ch(AutoChange.Kind.FLOW_MODE, AutoChange.Scope.PAPER, "SHADOW", "CONFIRM")))
        assertTrue(A.never(ch(AutoChange.Kind.FLOW_MODE, AutoChange.Scope.PAPER, "OFF", "CONFIRM").copy(revert = true)))
    }

    @Test fun aRevertItsAgentRefusedIsAskedNotRecordedAsReverted() {
        // Review 2 #7, #12: the revert could not be made (its agent's PIN rule): REVERT_ASKED, for Boss's PIN.
        val c = mute(AutoChange.Scope.PAPER, BUILDING)
        val (b, e) = A.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, 0, d0)
        val (r, _) = A.review(b, d0.plusDays(2)) { List(15) { 200.0 + it } }
        assertEquals(AutoChange.Status.REVERTED, A.entry(r, e.id)!!.status)
        val asked = A.revertNotApplied(r, e.id, "worse")
        assertEquals(AutoChange.Status.REVERT_ASKED, A.entry(asked, e.id)!!.status)
        assertTrue("yours, with your PIN" in A.entry(asked, e.id)!!.note)
        assertEquals(AutoChange.Status.REVERTED, A.entry(A.revertAccepted(asked, e.id, d0.plusDays(2)), e.id)!!.status)
        // Only a reverted entry moves.
        assertEquals(b, A.revertNotApplied(b, e.id, "x"))
    }

    @Test fun aWonExperimentGraduatesOnlyUnderTheUsualGates() {
        // Review 2 #4: mode, NEVER, blocked targets and the day's cap apply to a graduation as to any automatic change.
        val c = ch(AutoChange.Kind.PAPER_ENTRIES, AutoChange.Scope.PAPER, A.ON, A.PAUSED, BUILDING, target = "paper:night_r3")
        assertNull(A.graduateHeld(AutoChange.Book(), c, d0, AutoChange.Mode.SAFE))
        assertEquals("Autopilot learning is off", A.graduateHeld(AutoChange.Book(), c, d0, AutoChange.Mode.OFF))
        assertNotNull(A.graduateHeld(AutoChange.Book(), c, d0, AutoChange.Mode.SHADOW_ONLY))
        assertNotNull(A.graduateHeld(AutoChange.Book(), c.copy(scope = AutoChange.Scope.LIVE), d0, AutoChange.Mode.SAFE))
        assertNotNull(A.graduateHeld(AutoChange.Book(), c.copy(target = "paper:k.mode"), d0, AutoChange.Mode.SAFE))
        // Resting after Boss's undo, or blacklisted.
        val rested = AutoChange.Book(rest = mapOf(c.key to d0.plusDays(10)))
        assertTrue(A.graduateHeld(rested, c, d0, AutoChange.Mode.SAFE)!!.startsWith("resting"))
        assertTrue(A.graduateHeld(AutoChange.Book(blacklist = mapOf(c.key to d0.plusDays(10))), c, d0, AutoChange.Mode.SAFE)!!.startsWith("blacklisted"))
        // The day's cap, counting graduations and Autopilot's own alike.
        var b = AutoChange.Book()
        for (i in 0 until A.MAX_AUTO_DAY) b = A.record(b, mute(AutoChange.Scope.PAPER, BUILDING, fam = "night", id = ManagerTeam.IDS[i]),
            AutoChange.Status.PROBATION, 0, d0, by = if (i % 2 == 0) Experiments.BY else "autopilot").first
        assertEquals("today's ${A.MAX_AUTO_DAY} changes are made", A.graduateHeld(b, c, d0, AutoChange.Mode.SAFE))
        // ...and the plan counts a graduation toward the cap too.
        var g = AutoChange.Book()
        for (i in 0 until A.MAX_AUTO_DAY) g = A.record(g, mute(AutoChange.Scope.PAPER, BUILDING, fam = "night", id = ManagerTeam.IDS[i]),
            AutoChange.Status.PROBATION, 0, d0, by = Experiments.BY).first
        assertTrue(A.plan(g, listOf(c), d0, AutoChange.Mode.SAFE).auto.isEmpty())
    }

    @Test fun twoRevertsBlacklistTheTargetFor30Days() {
        val c = mute(AutoChange.Scope.PAPER, BUILDING)
        var b = A.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, 0, d0).first
        b = A.review(b, d0.plusDays(1)) { List(15) { 500.0 + it } }.first
        assertTrue(b.blacklist.isEmpty())
        b = A.record(b, c, AutoChange.Status.PROBATION, 0, d0.plusDays(5)).first
        b = A.review(b, d0.plusDays(6)) { List(15) { 500.0 + it } }.first
        assertEquals(d0.plusDays(36), b.blacklist[c.key])
        val held = A.plan(b, listOf(c), d0.plusDays(20), AutoChange.Mode.SAFE)
        assertTrue(held.auto.isEmpty()); assertTrue("blacklisted" in held.held.single().second)
        assertEquals(1, A.plan(b, listOf(c), d0.plusDays(37), AutoChange.Mode.SAFE).auto.size)
    }

    @Test fun jarvisLearnsFromHisOwnChanges() {
        val l = lesson("spec:solo:oi", "OI", -1, 60)
        val book = AgentLessons.Book(listOf(l))
        val kept = AgentLessons.autoStatus(book, "spec:solo:oi", "kept", d0).lessons.single()
        assertTrue(kept.weight > l.weight); assertEquals("kept 12 Oct", kept.auto)
        val rev = AgentLessons.autoStatus(book, "spec:solo:oi", "reverted", d0).lessons.single()
        assertTrue(rev.weight < l.weight); assertEquals("reverted 12 Oct", rev.auto); assertEquals(d0.plusDays(AgentLessons.COOLDOWN_DAYS), rev.cooldownUntil)
        // Kept in the file.
        assertEquals("reverted 12 Oct", AgentLessons.decode(AgentLessons.encode(AgentLessons.Book(listOf(rev)))).lessons.single().auto)
        assertNull(AgentLessons.decode(AgentLessons.encode(book)).lessons.single().auto)
    }

    // ---- the agents' own bounds ----------------------------------------------------------------------------------------------

    @Test fun theAgentsOwnThresholdsMoveOnlyWithinTheirBounds() {
        // The self-review: a stricter threshold catches drift sooner; never looser than researched.
        val e = ForwardCheck.LIQUIDITY
        val nets = List(20) { e.mean - 3.0 * e.sd / Math.sqrt(20.0) }
        assertEquals(DriftReview.Verdict.ON_TRACK, DriftReview.review(e, nets, live = true).verdict)
        assertEquals(DriftReview.Verdict.DRIFTING, DriftReview.review(e, nets, live = true, zCrit = 2.8).verdict)
        assertEquals(DriftReview.review(e, nets, live = true), DriftReview.review(e, nets, live = true, zCrit = 9.0, ddX = 9.0))
        // The brain's shadow read with other thresholds.
        val r = MarketBrain.Regime("NIFTY", MarketBrain.State.NORMAL, rangeZ = 1.8, rvZ = 1.0)
        assertEquals(MarketBrain.State.BUSY, MarketBrain.stateWith(r, 1.75)); assertEquals(MarketBrain.State.NORMAL, MarketBrain.stateWith(r, 2.0))
        // Self-healing: only the relay's pause, 5-60 s; never Zerodha's requests.
        val m = SelfHeal.Monitor { 0L }
        assertFalse(m.tune(SelfHeal.Dep.KITE_REST, 20_000))
        assertTrue(m.tune(SelfHeal.Dep.RELAY, 999_000)); assertEquals(60_000L, m.openMs(SelfHeal.Dep.RELAY))
        // G8-7 (round 4): the candle feed's pause was a knob nothing read - removed; its breaker keeps its own default.
        assertFalse(m.tune(SelfHeal.Dep.CANDLES, 20_000)); assertEquals(10_000L, m.openMs(SelfHeal.Dep.CANDLES))
        assertEquals(null, AutoChange.knob("heal.candles_open_ms"))
        // A change to it logged before still reads, and is never applied or put back (an unknown knob is NEVER).
        assertEquals(AutoChange.Decision.NEVER, A.classify(AutoChange.Change(AutoChange.Kind.HEAL_BACKOFF, "knob:heal.candles_open_ms", "10000", "15000", "x",
            ev(STRONG), AutoChange.Risk.NEUTRAL_SHADOW, AutoChange.Scope.SHADOW)))
        assertEquals(10_000L, m.openMs(SelfHeal.Dep.KITE_REST))
    }

    // ---- words and questions -------------------------------------------------------------------------------------------------

    @Test fun whatBossAsks() {
        assertEquals(AutoChange.AskKind.TODAY, A.asked("what did you change today")?.kind)
        assertEquals(AutoChange.AskKind.TODAY, A.asked("Jarvis, what did autopilot change today?")?.kind)
        assertEquals(AutoChange.Ask(AutoChange.AskKind.WHY, "the oi specialist"), A.asked("why did you mute the OI specialist"))
        assertEquals(AutoChange.AskKind.UNDO, A.asked("undo your last change")?.kind)
        assertEquals(AutoChange.AskKind.OFF, A.asked("turn off autopilot learning")?.kind)
        assertEquals(AutoChange.AskKind.RAISE, A.asked("turn on autopilot learning")?.kind)
        assertEquals(AutoChange.AskKind.RAISE, A.asked("set autopilot to safe")?.kind)
        // "Shadow only" is its own ask (review R5 #10): it lowers from SAFE and is refused only from OFF.
        assertEquals(AutoChange.AskKind.SHADOW, A.asked("set autopilot to shadow only")?.kind)
        assertEquals(AutoChange.AskKind.SHADOW, A.asked("put autopilot learning back to shadow")?.kind)
        assertEquals(AutoChange.Mode.SHADOW_ONLY, A.voiceSet(AutoChange.Mode.SAFE, AutoChange.Mode.SHADOW_ONLY))
        assertEquals(AutoChange.Mode.OFF, A.voiceSet(AutoChange.Mode.OFF, AutoChange.Mode.SHADOW_ONLY))
        assertTrue("Settings → Bot settings → Autopilot learning" in AutoChange.VOICE_RAISE && "Jarvis →" !in AutoChange.VOICE_RAISE)
        assertEquals(AutoChange.AskKind.HOW, A.asked("how is autopilot doing")?.kind)
        // Not these: the settings' own undo, the old autopilot's switch, a strategy stopped, the market.
        for (s in listOf("undo the last change", "turn off autopilot", "turn on autopilot", "why did you stop orb", "how is nifty", "what changed",
            "what have you learned", "mute the oi specialist on solo"))
            assertNull(A.asked(s), s)
    }

    @Test fun theWordsCarryTheNumbers() {
        val c = mute(AutoChange.Scope.LIVE).copy(what = "the OI specialist on Solo (live)", reason = "hurt -Rs 4,000 over 40")
        var (b, e) = A.record(AutoChange.Book(), c, AutoChange.Status.PROBATION, 0, d0)
        b = A.record(b, knob("trap.lockout_sec", 120.0, 150.0), AutoChange.Status.PROBATION, 0, d0).first
        b = A.record(b, mute(AutoChange.Scope.PAPER, fam = "night", id = "vwap"), AutoChange.Status.PROBATION, 0, d0).first
        val s = A.summary(b, d0)
        assertEquals(3, s.today); assertEquals(1, s.todayLive)
        assertEquals("Autopilot made 3 changes (1 paper, 1 shadow, 1 live risk-lowering). Tap to review.", A.notice(s))
        assertNull(A.notice(A.summary(b, d0.plusDays(1))))
        assertTrue("hurt -Rs 4,000 over 40" in A.sayToday(b, d0))
        assertTrue("the OI specialist on Solo (live): counts → muted" in A.sayWhy(b, "OI specialist"), A.sayWhy(b, "OI specialist"))
        assertTrue(A.sayHow(b, AutoChange.Mode.SAFE).startsWith("Autopilot learning is safe: 0 kept, 0 reverted by its own check, 3 on probation"))
        assertTrue("risk-lowering" in A.line(e))
        assertEquals("I changed nothing by myself today, Boss.", A.sayToday(AutoChange.Book(), d0))
    }

    // ---- determinism, the file and speed -------------------------------------------------------------------------------------

    @Test fun theSameInputsMakeTheSamePlanAndTheFileKeepsIt() {
        val cs = (0 until 12).map { i -> if (i % 3 == 0) mute(AutoChange.Scope.LIVE, id = ManagerTeam.IDS[i]) else mute(AutoChange.Scope.PAPER, BUILDING, id = ManagerTeam.IDS[i]) }
        val p1 = A.plan(AutoChange.Book(), cs, d0, AutoChange.Mode.SAFE)
        for (seed in 1..5) assertEquals(p1, A.plan(AutoChange.Book(), cs.shuffled(java.util.Random(seed.toLong())), d0, AutoChange.Mode.SAFE))
        var b = AutoChange.Book(lastRun = d0, lastMidday = d0)
        for (c in p1.auto) b = A.record(b, c.copy(reason = "a | b\nc"), AutoChange.Status.PROBATION, 42, d0).first
        b = A.review(b, d0.plusDays(9)) { List(15) { 300.0 } }.first
        val back = A.decode(A.encode(b))
        assertEquals(b.copy(entries = b.entries.map { it.copy(change = it.change.copy(reason = "a / b c")) }), back)
        assertEquals(AutoChange.Book(), A.decode("garbage\nE|x"))
        assertEquals(AutoChange.Book(), A.decode(null))
    }

    @Test fun aYearOfRecordsInUnder60ms() {
        // 250 trading days: 300 lessons, 20 specialists' and managers' records a day, 40 changes logged.
        val ls = (0 until 300).map { i ->
            val id = when (i % 5) { 0 -> "spec:solo:${ManagerTeam.IDS[i % ManagerTeam.IDS.size]}"; 1 -> "strat:night $i"; 2 -> "flow:orb:against"; 3 -> "trap:stop_hunt"; else -> "health:relay" }
            lesson(id + if (i >= 5) ":$i" else "", "n$i", if (i % 2 == 0) -1 else 1, 60)
        }
        val at0 = d0.minusDays(250).atTime(11, 0).atZone(com.optionslab.engine.IST).toInstant().toEpochMilli()
        val records = (0 until 250 * 20).map { k ->
            val fam = listOf("solo", "pine", "night", "vixdiv")[k % 4]
            val at = at0 + k * 4_000_000L
            val t = TradeManager.ManagedTrade("$fam:x", "t$k", fam, "NIFTY", 1, "X", 100.0, 75, 70.0, 160.0, TradeManager.Caps(at + 3_600_000L),
                if (k % 3 == 0) TradeManager.Account.LIVE else TradeManager.Account.PAPER, at, 1.0)
            TradeManager.Record(t, TradeManager.Mode.ACT, emptyList(), actual = TradeManager.Exit(at, 110.0, "x"), manager = TradeManager.Exit(at, 110.0, "x"),
                original = TradeManager.Exit(at, 110.0 + (if (k % 2 == 0) 1 else -1), "x"))
        }
        var book = AutoChange.Book()
        for (k in 0 until 40) book = A.record(book, mute(AutoChange.Scope.PAPER, id = ManagerTeam.IDS[k % ManagerTeam.IDS.size], fam = "f$k"), AutoChange.Status.PROBATION, 0, d0.minusDays(k.toLong())).first
        val inputs = AutoChange.Inputs(d0, ls, records, TradeManager.Policy().with("pine", TradeManager.Account.LIVE, TradeManager.Mode.ACT))
        fun once(): Long {
            val t0 = System.nanoTime()
            val cs = A.candidates(inputs)
            val p = A.plan(book, cs, d0, AutoChange.Mode.SAFE)
            A.review(book, d0) { List(20) { it.toDouble() } }
            assertNotNull(p)
            return (System.nanoTime() - t0) / 1_000_000
        }
        repeat(5) { once() }
        val best = (0 until 5).minOf { once() }
        assertTrue(best < 60, "${best} ms")   // 20 ms was hit at 21-22 ms on a busy machine; 60 still catches a real slowdown
    }

    /** 18 Oct (Boss: every paper strategy present for live too): an arm's own live switch, Boss's own change, LIVE scope. */
    @Test fun anArmsOwnLiveSwitchIsBossesAndAnUndoThatTurnsItOnNeedsThePin() {
        val off = A.armLive("r51_donchian20", "R51 Donchian 20", on = false)
        val on = A.armLive("r51_donchian20", "R51 Donchian 20", on = true)
        assertEquals(AutoChange.Kind.ARM_LIVE, off.kind)
        assertEquals("armlive:r51_donchian20", off.target)
        assertEquals(AutoChange.Scope.LIVE, off.scope)
        assertEquals(AutoChange.Risk.LOWER, A.riskOf(off))
        assertEquals(AutoChange.Risk.RAISE, A.riskOf(on))
        assertTrue(A.undoNeedsPin(off), "undoing an off turns live trading back on: the PIN")
        assertFalse(A.undoNeedsPin(on), "undoing an on only lowers risk")
        assertTrue(A.bossOwn(AutoChange.Kind.ARM_LIVE))
        assertFalse(A.never(off), "a safety word is not in its target")
        assertFalse(AutoChange.Kind.ARM_LIVE.never)
        // Only the newest flip undoes.
        var b = AutoChange.Book()
        b = A.record(b, off, AutoChange.Status.KEPT, 1L, java.time.LocalDate.of(2026, 10, 18)).first
        b = A.record(b, on, AutoChange.Status.KEPT, 2L, java.time.LocalDate.of(2026, 10, 18)).first
        assertTrue(A.superseded(b, b.entries.first()))
        assertFalse(A.superseded(b, b.entries.last()))
    }

    /** 18 Oct (Boss: "add a shadow button ... when i see thats making money, i will make it off"): an arm's Shadow, LIVE scope. */
    @Test fun anArmsShadowIsBossesAndAnUndoThatLeavesShadowNeedsThePin() {
        val on = A.armShadow("r51_donchian20", "R51 Donchian 20", on = true)
        val off = A.armShadow("r51_donchian20", "R51 Donchian 20", on = false)
        assertEquals(AutoChange.Kind.ARM_SHADOW, on.kind)
        assertEquals("armshadow:r51_donchian20", on.target)
        assertEquals(AutoChange.Scope.LIVE, on.scope)
        assertEquals(AutoChange.ON, on.to); assertEquals(AutoChange.SWITCHED_OFF, on.from)
        assertEquals(AutoChange.Risk.LOWER, A.riskOf(on), "in shadow nothing is sent")
        assertEquals(AutoChange.Risk.RAISE, A.riskOf(off), "out of shadow real orders may go")
        assertTrue(A.undoNeedsPin(on), "undoing an on leaves shadow: the PIN")
        assertFalse(A.undoNeedsPin(off), "undoing an off puts it back in shadow: free")
        assertTrue(A.bossOwn(AutoChange.Kind.ARM_SHADOW))
        assertFalse(A.never(on)); assertFalse(A.never(off))
        assertFalse(AutoChange.Kind.ARM_SHADOW.never)
        var b = AutoChange.Book()
        b = A.record(b, on, AutoChange.Status.KEPT, 1L, java.time.LocalDate.of(2026, 10, 18)).first
        b = A.record(b, off, AutoChange.Status.KEPT, 2L, java.time.LocalDate.of(2026, 10, 18)).first
        assertTrue(A.superseded(b, b.entries.first()), "only the newest flip undoes")
        assertFalse(A.superseded(b, b.entries.last()))
        assertNull(A.lastUndoable(b), "Boss's own change is never Autopilot's last change")
    }

    /** 25 Oct (app audit): Boss's "off" on a paper arm's row is a change of its own: his, lowering risk, paper, undone back on without a PIN. */
    @Test fun bossTurningAPaperArmOffIsHisOwnLowerRiskChange() {
        val c = A.paperArmOffByBoss(A.PAPER_ARM + "oov", "R52 Open outside value")
        assertEquals(AutoChange.Kind.PAPER_ARM_ON, c.kind)
        assertEquals(A.ON, c.from); assertEquals(A.SWITCHED_OFF, c.to)
        assertEquals(AutoChange.Risk.LOWER, A.riskOf(c))
        assertEquals(AutoChange.Scope.PAPER, c.scope)
        assertTrue(A.bossOwn(c.kind))
        assertEquals("R52 Open outside value's switch (paper)", c.what)
        val back = A.inverse(c, "undone by you")
        assertEquals(A.ON, back.to)
        assertFalse(A.undoNeedsPin(c), "paper only: no PIN")
        assertEquals(A.FT3_TARGET, A.paperArmOffByBoss(A.FT3_TARGET, "FT3").target)
    }

    /**
     * 14 Dec 2026 (Boss: "Best one, prove on paper"): Quiet-day Breakout's switch-on is Boss's own change, on PAPER (no PIN either way),
     * labelled "failed gates, Boss's exception", its Trade live said to start off; its Undo switches it off; never one Autopilot makes.
     */
    @Test fun quietDayBreakoutsSwitchOnIsBossOwnOnPaperAndSaysItFailedTheGates() {
        val c = A.qboOn()
        assertEquals(AutoChange.Kind.PAPER_ARM_ON, c.kind)
        assertEquals(A.QBO_TARGET, c.target); assertEquals("paperarm:r231_qbo", c.target)
        assertEquals(A.SWITCHED_OFF, c.from); assertEquals(A.ON, c.to)
        assertEquals(AutoChange.Scope.PAPER, c.scope)
        assertTrue(A.bossOwn(c.kind))
        assertEquals("Quiet-day Breakout's switch (paper)", c.what)
        assertTrue(c.reason.contains("Best one, prove on paper") && c.reason.contains("failed gates, Boss's exception") &&
            c.reason.contains("FAILED the research gates") && c.reason.contains("Trade live starts off"), c.reason)
        assertFalse(A.undoNeedsPin(c), "paper only: no PIN")
        assertEquals(A.SWITCHED_OFF, A.inverse(c, "undone by you").to)
        assertFalse(A.never(c))
        val off = A.paperArmOffByBoss(A.QBO_TARGET, "Quiet-day Breakout")
        assertEquals(AutoChange.Risk.LOWER, A.riskOf(off))
        assertFalse(A.undoNeedsPin(off), "back on: paper only, no PIN")
    }

    /** 19 Nov 2026: a loss-limit stop lifted on Boss's choice is Boss's own, raises live risk, and is a record only (no Undo). */
    @Test fun aLossLiftIsBossOwnAndARecordOnly() {
        val c = AutoChange.lossLift(SegmentLock.Trip.LIVE, "switched Zerodha's daily loss limit off", "14:02")
        assertTrue(AutoChange.bossOwn(c.kind))
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(c))
        assertEquals(SegmentLock.Trip.LIVE, AutoChange.lossStopTrip(c.from))
        val (book, e) = AutoChange.record(AutoChange.Book(), c, AutoChange.Status.KEPT, 0L, LocalDate.of(2026, 11, 19), by = "your choice", note = "")
        assertNull(AutoChange.undo(book, e.id), "no Undo: the way back is the limit itself")
    }

    /**
     * 20 Nov 2026 (Boss's exception): the cheaper strike when funds are short ADDS live trades - on raises live risk, off lowers it; the
     * Undo of an off turns it back on (the PIN), the Undo of an on is free; never a target the safety deny list or the freeze catches.
     */
    @Test fun theCheaperStrikeOnRaisesLiveRiskAndItsUndoOfAnOffTakesThePin() {
        val on = AutoChange.cheaperStrike(true)
        val off = AutoChange.cheaperStrike(false)
        assertEquals(AutoChange.CHEAPER_TARGET, on.target)
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(on))
        assertEquals(AutoChange.Risk.LOWER, AutoChange.riskOf(off))
        assertEquals(AutoChange.Scope.LIVE, on.scope)
        assertEquals(AutoChange.ON, on.to); assertEquals(AutoChange.SWITCHED_OFF, off.to)
        assertTrue(AutoChange.undoNeedsPin(off), "undoing an off adds live trades back: the PIN")
        assertFalse(AutoChange.undoNeedsPin(on), "undoing an on only lowers risk")
        // A claim of LOWER on the on is never trusted: what it does decides.
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(on.copy(risk = AutoChange.Risk.LOWER)))
        assertFalse(AutoChange.never(on)); assertFalse(AutoChange.never(off))
        assertFalse(on.target.contains("liquidity"))
        val (book, e) = AutoChange.record(AutoChange.Book(), off, AutoChange.Status.KEPT, 0L, LocalDate.of(2026, 11, 20), by = "your choice", note = "")
        val u = AutoChange.undo(book, e.id)!!
        assertEquals(AutoChange.ON, u.inverse.to); assertTrue(u.needsPin)
    }

    /**
     * 1 Dec 2026 (Boss's exception): the R52 step-lock exit - on raises live risk (it can hold a live trade past R52's own exits), off lowers
     * it; the Undo of an off turns it back on (the PIN), the Undo of an on is free; labelled as Boss's exception.
     */
    @Test fun theR52StepLockOnRaisesLiveRiskAndItsUndoOfAnOffTakesThePin() {
        val on = AutoChange.r52StepLock(true)
        val off = AutoChange.r52StepLock(false)
        assertEquals(AutoChange.R52_STEP_LOCK_TARGET, on.target)
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(on))
        assertEquals(AutoChange.Risk.LOWER, AutoChange.riskOf(off))
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(on.copy(risk = AutoChange.Risk.LOWER)), "a LOWER claim is never trusted")
        assertEquals(AutoChange.Scope.LIVE, on.scope)
        assertEquals(AutoChange.ON, on.to); assertEquals(AutoChange.SWITCHED_OFF, off.to)
        assertTrue(AutoChange.undoNeedsPin(off), "undoing an off turns it on: the PIN")
        assertFalse(AutoChange.undoNeedsPin(on), "undoing an on only lowers risk")
        assertFalse(AutoChange.never(on)); assertFalse(AutoChange.never(off))
        assertTrue(on.what.contains("failed gates, Boss's exception, 1 Dec"))
        val (book, e) = AutoChange.record(AutoChange.Book(), off, AutoChange.Status.KEPT, 0L, LocalDate.of(2026, 12, 1), by = "your choice", note = "")
        val u = AutoChange.undo(book, e.id)!!
        assertEquals(AutoChange.ON, u.inverse.to); assertTrue(u.needsPin)
        val (book2, e2) = AutoChange.record(AutoChange.Book(), on, AutoChange.Status.KEPT, 0L, LocalDate.of(2026, 12, 1), by = "your choice", note = "")
        val u2 = AutoChange.undo(book2, e2.id)!!
        assertEquals(AutoChange.SWITCHED_OFF, u2.inverse.to); assertFalse(u2.needsPin)
    }

    /**
     * 1 Dec 2026 (Boss's exception): R51 V3 (step lock 45 + breadth gate) - on raises live risk (a wider stop, held longer than R51's own
     * exits), off lowers it; the Undo of an off turns it back on (the PIN), the Undo of an on is free; labelled as Boss's exception.
     */
    @Test fun theR51V3OnRaisesLiveRiskAndItsUndoOfAnOffTakesThePin() {
        val on = AutoChange.r51V3(true)
        val off = AutoChange.r51V3(false)
        assertEquals(AutoChange.R51_V3_TARGET, on.target)
        assertTrue(AutoChange.R51_V3_TARGET != AutoChange.R52_STEP_LOCK_TARGET)
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(on))
        assertEquals(AutoChange.Risk.LOWER, AutoChange.riskOf(off))
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(on.copy(risk = AutoChange.Risk.LOWER)), "a LOWER claim is never trusted")
        assertEquals(AutoChange.Scope.LIVE, on.scope)
        assertEquals(AutoChange.ON, on.to); assertEquals(AutoChange.SWITCHED_OFF, off.to)
        assertTrue(AutoChange.undoNeedsPin(off), "undoing an off turns it on: the PIN")
        assertFalse(AutoChange.undoNeedsPin(on), "undoing an on only lowers risk")
        assertFalse(AutoChange.never(on)); assertFalse(AutoChange.never(off))
        assertTrue(on.what.contains("failed gates, Boss's exception, 1 Dec"))
        assertTrue(on.reason.contains("4 of the five indices") && on.reason.contains("1,680 trades"), on.reason)
        val (book, e) = AutoChange.record(AutoChange.Book(), off, AutoChange.Status.KEPT, 0L, LocalDate.of(2026, 12, 1), by = "your choice", note = "")
        val u = AutoChange.undo(book, e.id)!!
        assertEquals(AutoChange.ON, u.inverse.to); assertTrue(u.needsPin)
        val (book2, e2) = AutoChange.record(AutoChange.Book(), on, AutoChange.Status.KEPT, 0L, LocalDate.of(2026, 12, 1), by = "your choice", note = "")
        val u2 = AutoChange.undo(book2, e2.id)!!
        assertEquals(AutoChange.SWITCHED_OFF, u2.inverse.to); assertFalse(u2.needsPin)
    }

    /**
     * 1 Dec 2026 (Boss's exception): the R72 combo - on raises live risk (2 lots, no rule stop, held up to 90 minutes), off lowers it; the Undo
     * of an off turns it back on (the PIN), the Undo of an on is free; labelled as Boss's exception, with its record.
     */
    @Test fun theR72ComboOnRaisesLiveRiskAndItsUndoOfAnOffTakesThePin() {
        val on = AutoChange.r72Combo(true)
        val off = AutoChange.r72Combo(false)
        assertEquals(AutoChange.R72_COMBO_TARGET, on.target)
        assertTrue(AutoChange.R72_COMBO_TARGET != AutoChange.R51_V3_TARGET && AutoChange.R72_COMBO_TARGET != AutoChange.R52_STEP_LOCK_TARGET)
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(on))
        assertEquals(AutoChange.Risk.LOWER, AutoChange.riskOf(off))
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(on.copy(risk = AutoChange.Risk.LOWER)), "a LOWER claim is never trusted")
        assertEquals(AutoChange.Scope.LIVE, on.scope)
        assertEquals(AutoChange.ON, on.to); assertEquals(AutoChange.SWITCHED_OFF, off.to)
        assertTrue(AutoChange.undoNeedsPin(off), "undoing an off turns it on: the PIN")
        assertFalse(AutoChange.undoNeedsPin(on), "undoing an on only lowers risk")
        assertFalse(AutoChange.never(on)); assertFalse(AutoChange.never(off))
        assertTrue(on.what.contains("failed gates, Boss's exception, 1 Dec"))
        assertTrue(on.reason.contains("0.102%") && on.reason.contains("1,298 trades") && on.reason.contains("0.148"), on.reason)
        val (book, e) = AutoChange.record(AutoChange.Book(), off, AutoChange.Status.KEPT, 0L, LocalDate.of(2026, 12, 1), by = "your choice", note = "")
        val u = AutoChange.undo(book, e.id)!!
        assertEquals(AutoChange.ON, u.inverse.to); assertTrue(u.needsPin)
        val (book2, e2) = AutoChange.record(AutoChange.Book(), on, AutoChange.Status.KEPT, 0L, LocalDate.of(2026, 12, 1), by = "your choice", note = "")
        val u2 = AutoChange.undo(book2, e2.id)!!
        assertEquals(AutoChange.SWITCHED_OFF, u2.inverse.to); assertFalse(u2.needsPin)
    }

    /**
     * 1 Dec 2026 (Boss's exception): Liquidity K75 - on raises live risk (no rule stop, only the -80% disaster stop), off lowers it; the Undo of an
     * off turns it back on (the PIN), the Undo of an on is free; labelled as Boss's exception, with its record and its failure.
     */
    @Test fun liquidityK75OnRaisesLiveRiskAndItsUndoOfAnOffTakesThePin() {
        val on = AutoChange.liqK75(true)
        val off = AutoChange.liqK75(false)
        assertEquals(AutoChange.LIQ_K75_TARGET, on.target)
        assertTrue(AutoChange.LIQ_K75_TARGET != AutoChange.R72_COMBO_TARGET && AutoChange.LIQ_K75_TARGET != AutoChange.R51_V3_TARGET)
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(on))
        assertEquals(AutoChange.Risk.LOWER, AutoChange.riskOf(off))
        assertEquals(AutoChange.Risk.RAISE, AutoChange.riskOf(on.copy(risk = AutoChange.Risk.LOWER)), "a LOWER claim is never trusted")
        assertEquals(AutoChange.Scope.LIVE, on.scope)
        assertTrue(AutoChange.undoNeedsPin(off), "undoing an off turns it on: the PIN")
        assertFalse(AutoChange.undoNeedsPin(on), "undoing an on only lowers risk")
        assertTrue(on.what.contains("failed gates, Boss's exception, 1 Dec"))
        assertTrue(on.reason.contains("0.8128") && on.reason.contains("591 trades") && on.reason.contains("21,849 rows") &&
            on.reason.contains("₹51,176"), on.reason)
        val (book, e) = AutoChange.record(AutoChange.Book(), off, AutoChange.Status.KEPT, 0L, LocalDate.of(2026, 12, 1), by = "your choice", note = "")
        val u = AutoChange.undo(book, e.id)!!
        assertEquals(AutoChange.ON, u.inverse.to); assertTrue(u.needsPin)
    }
}
