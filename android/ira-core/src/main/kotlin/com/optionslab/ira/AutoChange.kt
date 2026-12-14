package com.optionslab.ira

import java.time.DayOfWeek
import java.time.LocalDate
import java.util.Locale
import kotlin.math.abs
import kotlin.math.sqrt

/**
 * Autopilot learning (Boss, 11 Oct: "I want Jarvis and the agents we created to learn and auto-heal: learn by themselves
 * and make changes accordingly"). From what Jarvis learned ([AgentLessons]) and the agents' own records (the trade manager
 * and its specialists, the self-review, the order flow's shadow log), [candidates] finds the changes the evidence points to;
 * [classify] sorts each into:
 *
 *  - AUTO (done without asking, logged, undoable with one tap):
 *    (a) anything confined to SHADOW - the order flow's CONFIRM threshold while that strategy is in SHADOW, the trap guard's
 *        shadow thresholds, the market brain's regime thresholds (shadow), the specialists' weights in shadow, the workers'
 *        safety-net schedule, self-healing's backoff, the findings' consensus weights;
 *    (b) on PAPER, any of: a specialist's weight within its bounds, a mute, the trade manager ACT <-> SHADOW, pausing or
 *        resuming a paper strategy's new entries;
 *    (c) on LIVE, only what strictly lowers risk: mute a specialist with a clearly negative record, the trade manager ACT ->
 *        SHADOW when its live record is negative (the original exits are always safe), park a strategy whose self-review
 *        says it is broken (no new live entries), and the self-review's thresholds made stricter. Never an open order.
 *  - ASK (put to Boss through the app's requests; on LIVE with his PIN): anything that RAISES live risk - un-mute, resume
 *    live entries, the manager to ACT on live, a weight up on a strategy the manager acts on live.
 *  - NEVER: a safety setting (PIN, lock, Live, AI-live, the guard, Google speech, the day lock, this very setting), size or
 *    lots, a wider stop, a new strategy going live, real-order permissions ([never], [DENY]).
 *
 * Guards ([plan]): live AUTO only on a STRONG lesson, paper and shadow AUTO on BUILDING or above; at most [MAX_AUTO_DAY] auto
 * changes a day of which [MAX_LIVE_DAY] live; nothing on the same target within [FLIP_DAYS] days of its last change; a target
 * Boss undid or said no to rests [REST_DAYS] days; a blacklisted target ([BLACKLIST_DAYS]) is left alone.
 *
 * Every auto change is on probation ([review]), judged by a sequential test (11 Oct, "smarter learning"): each night the
 * outcomes since it was made (a muted specialist's would-be votes, the manager against the original rules, the stream that
 * moved a threshold), each signed by what the change expected, go through Wald's SPRT ([LearnStats.Sprt]: "it hurts" at
 * -0.2 sd a case against "it helps" at +0.2 sd; alpha 0.05 bounds keeping a change that hurts, beta 0.20 reverting one that
 * helps). It keeps or reverts as soon as the evidence is clear (never before [MIN_JUDGE] cases); the old limit -
 * [PROBATION_N] settled cases or [PROBATION_DAYS] trading days - is the cap, where an undecided test falls back to the old
 * rule (reverted only if worse beyond noise, [Z_NOISE] standard errors). A revert that would itself raise live risk is asked
 * instead. Two reverts on one target within [REVERT_WINDOW_DAYS] days blacklist it for [BLACKLIST_DAYS] days. Each entry
 * keeps the test's state in words ([Entry.test]: "deciding: 62% of the way"), the lesson's q ([Entry.q]) and its pre-flight
 * replay ([Entry.preflight], [Preflight]); a change skipped by its pre-flight or held by a regime condition is logged as
 * [Status.SKIPPED]. [Book.trials] counts every configuration Autopilot has tried (it raises the evidence bar, [AutoGate]);
 * paper experiments live in [Book.experiments] ([Experiments]).
 *
 * Pure: no clock, no storage. The app ([com.optionslab.app]'s Autopilot) applies each change through the agents' own setters.
 */
object AutoChange {
    enum class Risk(val words: String) { LOWER("risk-lowering"), NEUTRAL_SHADOW("shadow only"), RAISE("adds risk") }
    enum class Scope(val words: String) { SHADOW("shadow"), PAPER("paper"), LIVE("live") }
    enum class Decision { AUTO, ASK, NEVER, HOLD }

    /** Boss's setting: OFF (nothing by itself), SAFE (the default: the rules above), SHADOW_ONLY (only shadow changes by itself). */
    enum class Mode(val words: String) {
        OFF("off"), SAFE("safe"), SHADOW_ONLY("shadow only");
        /** How much it may do by itself (OFF < SHADOW_ONLY < SAFE): a voice may only ever lower it. */
        val level: Int get() = when (this) { OFF -> 0; SHADOW_ONLY -> 1; SAFE -> 2 }
    }

    enum class Status(val words: String) {
        PROBATION("on probation"), KEPT("kept"), REVERTED("reverted"), REVERT_ASKED("revert asked"), UNDONE("undone"),
        OFFERED("asked"), DECLINED("declined"),
        /** Not applied: its pre-flight replay was worse (or over its time budget), or its lesson holds under one regime only. */
        SKIPPED("skipped"),
    }

    /** What changes, by which agent family. NEVER kinds are listed so the denylist is a test, not a hope. */
    enum class Kind(val agent: String, val words: String, val never: Boolean = false) {
        SPECIALIST_WEIGHT("trade manager specialists", "a specialist's weight"),
        SPECIALIST_MUTE("trade manager specialists", "a specialist's mute"),
        MANAGER_MODE("trade manager", "the trade manager's mode"),
        PAPER_ENTRIES("strategies", "new paper entries"),
        LIVE_ENTRIES("self-review", "new live entries"),
        FLOW_THRESHOLD("order flow", "the order flow's CONFIRM threshold (shadow)"),
        FLOW_MODE("order flow", "the order flow's mode"),
        TRAP_THRESHOLD("trap guard", "a trap guard threshold (shadow)"),
        WAKE_SCHEDULE("worker wake", "the safety-net schedule"),
        HEAL_BACKOFF("self-healing", "a retry backoff"),
        REGIME_THRESHOLD("market brain", "a regime threshold (shadow)"),
        DRIFT_THRESHOLD("self-review", "a park threshold"),
        FINDINGS_WEIGHT("findings", "a consensus weight (shadow)"),
        /**
         * An arm Boss parked by their own choice (13 Oct: ORB, ORB Fresh, ORB Sweep and Range Fade, [armPark]): logged so the
         * change timeline shows it and its Undo switches the arm back on, on paper. Never proposed or applied by Autopilot.
         */
        ARM_PARK("strategies", "an arm parked on your choice"),
        /**
         * Boss's own Rs 500 give-back trail on the Liquidity PAPER books switched on or off from the Strategy lab card (13 Oct,
         * [liqTrail]; research R19b / R19c failed, so it is their choice): logged so the change timeline shows it and its Undo
         * flips the switch back. Never proposed or applied by Autopilot.
         */
        LIQ_TRAIL("strategies", "your ₹500 trail on Liquidity paper"),
        /**
         * A PAPER arm Boss switched on by their own choice although it did not pass research (15 Oct: the Hero ₹1,000 ticket,
         * R50, [heroTicketOn]): logged so the change timeline shows it and its Undo switches the arm off. Never proposed or
         * applied by Autopilot; paper only, so neither way needs the PIN.
         * Also (15 Oct, Boss's "Both") the paper arms that PASSED research - R51 Donchian 20, R52 Open outside value, Solo 2.0
         * ([passedArmOn]) - switched on by the update under CLAUDE.md's PAPER rule, and their forward-test bar switching one
         * off by itself ([passedArmOff], lowering risk). Paper only: no PIN either way.
         */
        PAPER_ARM_ON("strategies", "a paper arm switched on by your choice"),
        /**
         * Boss's 15 Oct cleanup ([com.optionslab.engine.orb.ArmsCleanup], [armHidden]): an arm or automatic trader switched off
         * and hidden (only once it holds nothing), and each restore from the Hidden arms list ([armRestored]). Logged so the
         * change timeline shows both and one tap undoes either (a restore: back on PAPER only; its undo: hidden again). Never
         * proposed or applied by Autopilot.
         */
        ARM_HIDE("strategies", "an arm hidden on your choice"),
        /**
         * 15 Oct (Boss's choice): Liquidity 15+5's FINNIFTY or MIDCPNIFTY books back on with its switch, ON PAPER ([liqIndexOn]),
         * logged so the timeline shows it and one tap undoes it (the index parked again). BANKNIFTY is never one of them.
         */
        LIQ_INDEX_ON("strategies", "a Liquidity index switched on by your choice"),
        /**
         * 16 Oct (Boss: "if the trend changes, sell the orders"; research R63): the Trend watch's paper exit where a rule PASSED -
         * today only the Hero ₹1,000 ticket's legs, with T3 ([trendExitOn], [trendExitSold]). Logged as Boss's (his ask, the PAPER
         * rule), shown in the timeline; one tap undoes it - the Hero trend exit switched off (a sold leg is not bought back).
         * Paper only, so no PIN either way; never live.
         */
        TREND_EXIT("trend watch", "a trend-turn exit on paper"),
        /**
         * 16 Oct (Boss's choice: "All three"): R64's 30-60-100 profit lock (variant A4, passed every research gate) on the three passed PAPER
         * arms - R51 Donchian 20, R52 Open outside value, Solo 2.0 ([passedLock]): new paper trades keep their own stop and time
         * exit, drop the fixed target and lock breakeven at +30%, +30% at +60%, +60% at +100%. Logged so the timeline shows it and
         * one tap undoes it (back to the research exits for new trades). Paper only, never live: no PIN either way.
         */
        PAPER_LOCK("strategies", "the 30-60-100 lock on the passed paper arms"),
        /**
         * 16 Oct (Boss: "Update normal Donchian as you recommended, T7 supertrend agree"; research R73 T7, passed every gate): R51
         * Donchian 20's paper breaks taken only when Supertrend (10, 3) agrees ([passedSupertrend]). It only skips entries, so on
         * lowers risk. Logged so the timeline shows it and one tap undoes it (back to the plain rules). Paper only: no PIN.
         */
        PAPER_FILTER("strategies", "an entry filter on a passed paper arm"),
        /**
         * 18 Oct (Boss: "What ever strategies are present for paper, should be present for live too ... i will switch it off, if i
         * need it"): a paper strategy's own "Trade live" switch ([armLive]) - Boss's own change, logged so the timeline shows it and
         * one tap undoes it. LIVE scope: on adds live risk, so an undo that turns it back on asks the PIN; off is free. Never
         * proposed or applied by Autopilot.
         */
        ARM_LIVE("strategies", "an arm's own live switch"),
        /**
         * 18 Oct (Boss: "add a shadow button, so that even i move to live, until is on, it will not trade, but when i see thats making
         * money, i will make it off"): an arm's own Shadow switch ([armShadow]) - Boss's own change, logged so the timeline shows it and
         * one tap undoes it. LIVE scope: off sends real live orders (adds live risk), so an undo that takes it out of shadow asks the
         * PIN; on is free. Never proposed or applied by Autopilot.
         */
        ARM_SHADOW("strategies", "an arm's own shadow switch"),
        /**
         * 21 Oct (Boss: "Yes, give commodities their own day lock"): the MCX paper arms on their own PAPER day lock and loss limit
         * ([segmentSplit], [SegmentLock]) - Boss's own change, logged so the timeline shows it and one tap undoes it (back to the
         * shared paper lock). Paper only, never live: no PIN either way. Never proposed or applied by Autopilot.
         */
        SEGMENT_SPLIT("risk guards", "commodities' own paper limits"),
        /**
         * 22 Oct (Boss: "if the 10% is received, make the stoploss to the start point"): Boss's own breakeven at +10% on the Liquidity
         * PAPER books switched on or off from the Strategy lab card ([liqBreakeven]; research R100 A4 did not pass, so it is their
         * choice): logged so the change timeline shows it and its Undo flips the switch back. Never proposed or applied by Autopilot.
         */
        LIQ_BREAKEVEN("strategies", "your breakeven at +10% on Liquidity paper"),
        /**
         * 28 Oct (Boss: "Dont create a pine script or stratergies automatically, until 65% + winrate is found"): Boss's win-rate rule
         * for automatic ideas ([IdeaWinRate], [ideaRule]) - logged once as Boss's own when the update switches it on; one tap
         * undoes it (the behaviour before 28 Oct: no win-rate check). Taking it away loosens Boss's own rule, so that undo asks
         * the PIN where one is set. Never proposed or applied by Autopilot.
         */
        IDEA_RULE("automatic ideas", "your win-rate rule for automatic ideas"),
        /**
         * 28 Oct: an automatic idea (a forge proposal, a lab variant, a shadow re-arm, a Pine script of Jarvis's) held by that rule
         * ([ideaHeld]): kept as a note only (SKIPPED: nothing was made, nothing to undo).
         */
        IDEA_HELD("automatic ideas", "an automatic idea held by your win-rate rule"),
        /**
         * 30 Oct (Boss: "Make stop bot different for index and comodities"): one side's day stop made or lifted by Boss ("Stop index
         * bots", "Stop commodities", the tile, Jarvis) - logged so the timeline shows it ([dayStop]). Its Undo lifts the stop (the
         * side's own "Start again", which never lifts a loss stop) or stops the side again. The index side governs live entries, so
         * an Undo that lifts its stop asks the PIN where one is set; stopping only lowers risk. Never proposed or applied by Autopilot.
         */
        DAY_STOP("risk guards", "a side's day stop"),
        /**
         * 19 Nov 2026 (Boss's choice, "Go"): the daily loss limit's stop of today lifted because Boss switched that limit off, or
         * raised it past today's loss, with his PIN ([lossLift]): logged so the timeline shows it - a record only, with no Undo (the
         * way back is the limit itself). Never proposed or applied by Autopilot.
         */
        LOSS_LIFT("risk guards", "a loss-limit stop lifted on your choice"),
        /**
         * 22 Nov 2026 (B6 review): a note about Boss's limits, logged once by an update ([deadOrderLimits]): recorded SKIPPED, as a held
         * idea is - nothing was changed, so there is nothing to undo. Never proposed or applied by Autopilot.
         */
        SETTING_NOTE("settings", "a note on your limits"),
        SAFETY_SETTING("settings", "a safety setting", never = true),
        SIZE("sizing", "size or lots", never = true),
        STOP_WIDER("stops", "a wider stop", never = true),
        STRATEGY_LIVE("strategies", "a strategy going live", never = true),
        REAL_ORDERS("orders", "real-order permissions", never = true),
    }

    /** The evidence behind a change: how many, the rupees (sum), the mean a case, which way, and how sure. */
    data class Evidence(val n: Int, val rs: Double, val confidence: AgentLessons.Confidence, val sign: Int = 0) {
        val mean: Double get() = if (n == 0) 0.0 else rs / n
        fun words(): String = "$n case${if (n == 1) "" else "s"}, ${AgentLessons.rs(rs)}, ${confidence.word}"
    }

    data class Change(
        val kind: Kind,
        /** What it changes: "spec:solo:oi", "mgr:pine:live", "paper:night_r3", "live:liquidity", "flow:orb", "knob:trap.lockout_sec". */
        val target: String,
        val from: String, val to: String,
        /** Plain words, with the numbers. */
        val reason: String,
        val evidence: Evidence,
        val risk: Risk, val scope: Scope,
        /** The lesson it came from (Jarvis learns from his own changes: [AgentLessons.autoStatus]). */
        val lessonId: String? = null,
        /** The sign of the outcome stream that justified it (probation sets what follows against it). */
        val expect: Int = 0,
        /** +1: its effect is the stream itself (the manager acting); -1: what it avoided (a mute, a pause); 0: shadow, no money. */
        val effect: Int = 0,
        /** A numeric change's allowed range (a weight's bounds, a knob's): outside it is NEVER. */
        val lo: Double? = null, val hi: Double? = null,
        /** The plain name ("the OI specialist on Solo (live)"). */
        val what: String = target,
        /**
         * This change puts an earlier one back ([inverse]: an undo or a revert). Only such a change may turn the order flow
         * back to CONFIRM (where an earlier change took it from); never kept in the log (worked out when needed).
         */
        val revert: Boolean = false,
    ) {
        val key: String get() = "${kind.name}:$target"
    }

    // ---- the numbers, each documented ----------------------------------------------------------------------------------------

    const val MAX_AUTO_DAY = 5
    const val MAX_LIVE_DAY = 2
    const val MAX_ASK_DAY = 2
    const val FLIP_DAYS = 3L
    const val REST_DAYS = 30L
    const val REOFFER_DAYS = 7L
    const val PROBATION_N = 15
    const val PROBATION_DAYS = 5
    const val MIN_JUDGE = 5
    const val Z_NOISE = 2.0
    const val REVERT_WINDOW_DAYS = 90L
    const val BLACKLIST_DAYS = 30L
    const val MAX_ENTRIES = 400

    /**
     * One agent's learnable number and its bounds (Boss: "document each bound"). [stricter]: +1 a higher value lowers risk,
     * -1 a lower value does, 0 neither (shadow only). [stricterOnly]: it may only ever move the stricter way by itself.
     */
    data class Knob(val key: String, val kind: Kind, val words: String, val default: Double, val min: Double, val max: Double, val step: Double,
                    val scope: Scope, val stricter: Int = 0, val stricterOnly: Boolean = false)

    val KNOBS: List<Knob> = listOf(
        // Trap guard (shadow candidates; the live guard keeps its researched constants, [TrapGuard]): the stop-hunt lockout
        // 60-300 s (default 120), the pull share 0.30-0.70 (0.50), the absorption multiple 2-5x (3x).
        Knob("trap.lockout_sec", Kind.TRAP_THRESHOLD, "the trap guard's stop-hunt lockout (s, shadow)", TrapGuard.LOCKOUT_SEC.toDouble(), 60.0, 300.0, 30.0, Scope.SHADOW, stricter = 1),
        Knob("trap.pull_drop", Kind.TRAP_THRESHOLD, "the trap guard's pull share (shadow)", TrapGuard.PULL_DROP, 0.30, 0.70, 0.05, Scope.SHADOW, stricter = -1),
        Knob("trap.absorb_x", Kind.TRAP_THRESHOLD, "the trap guard's absorption multiple (shadow)", TrapGuard.ABSORB_X, 2.0, 5.0, 0.5, Scope.SHADOW, stricter = -1),
        // WorkerWake: the safety-net pass with nothing held, within its own 15-60 s ([WorkerWake.NET_MIN_SEC]..[WorkerWake.NET_MAX_SEC]).
        Knob("wake.net_flat_sec", Kind.WAKE_SCHEDULE, "the safety-net pass with nothing held (s)", WorkerWake.NET_FLAT_DEFAULT_SEC.toDouble(),
            WorkerWake.NET_MIN_SEC.toDouble(), WorkerWake.NET_MAX_SEC.toDouble(), 5.0, Scope.SHADOW),
        // SelfHeal: the relay's breaker pause, 5-60 s (default 10 s). Zerodha's own requests are never tuned. (The candle feed's
        // pause, "heal.candles_open_ms", was removed in round 4 (G8-7): nothing read that breaker. A stored value or a logged change
        // for it is still read - as an unknown knob, never applied and never undone into anything.)
        Knob("heal.relay_open_ms", Kind.HEAL_BACKOFF, "the relay's retry pause (ms)", 10_000.0, 5_000.0, 60_000.0, 5_000.0, Scope.SHADOW),
        // MarketBrain (shadow only: what the learned thresholds would read, beside the real regime): busy at 1.5-3.0 z (2.0).
        Knob("brain.busy_z", Kind.REGIME_THRESHOLD, "the market brain's busy threshold (z, shadow)", MarketBrain.BUSY_Z, 1.5, 3.0, 0.25, Scope.SHADOW),
        // DriftReview: the park thresholds may only get stricter by themselves - z 3.3 down to 2.6, the drawdown multiple 2.5 down to 2.0.
        Knob("drift.z_crit", Kind.DRIFT_THRESHOLD, "the self-review's drift threshold (z)", DriftReview.Z_CRIT, 2.6, DriftReview.Z_CRIT, 0.1, Scope.LIVE, stricter = -1, stricterOnly = true),
        Knob("drift.dd_x", Kind.DRIFT_THRESHOLD, "the self-review's drawdown multiple", DriftReview.DD_X, 2.0, DriftReview.DD_X, 0.1, Scope.LIVE, stricter = -1, stricterOnly = true),
    )
    // The other families' learnable parts and their bounds, set where they live:
    //  - the trade manager's specialists: weights within SpecialistBook.MIN_X..MAX_X of the default, 10% a night, and mutes
    //    ([fromTuning] logs the specialists' own nightly tuning; [candidates] mutes on a negative record, un-mutes on a positive one);
    //  - the trade manager: ACT <-> SHADOW per strategy and account (never OFF by itself; LIVE to ACT only asked);
    //  - the order flow: the CONFIRM threshold in SHADOW within OrderFlow.MIN_THRESHOLD..MAX_THRESHOLD, [FLOW_STEP] at a time;
    //    its mode only toward SHADOW by itself (CONFIRM -> SHADOW on paper; on a live-capable strategy asked);
    //  - the paper arms (MCX, VIX, Night: [PAPER_ARMS]): new paper entries paused or resumed;
    //  - the self-review: a broken live strategy parked (DriftReview's own calibration), its thresholds only stricter;
    //  - the findings' consensus weights: classified ([Kind.FINDINGS_WEIGHT], shadow only) - the bus has no weights to learn yet.
    private val KNOB_BY = KNOBS.associateBy { it.key }
    fun knob(key: String): Knob? = KNOB_BY[key]

    /** The order flow's CONFIRM threshold may move in shadow within [OrderFlow.MIN_THRESHOLD]..[OrderFlow.MAX_THRESHOLD], 5 at a time. */
    const val FLOW_STEP = 5

    /**
     * The paper arms Autopilot may pause or resume by their record (MCX, VIX, Night; paper only), each with the words its
     * bot's name is matched by in the lessons (strat:<owner>).
     */
    val PAPER_ARMS: List<Pair<String, List<String>>> = listOf(
        "mcx_us_silver" to listOf("us night silver", "us-night silver"),
        "mcx_silverm_am" to listOf("silver morning"),
        "mcx_ng_eve" to listOf("natural gas", "mcx evening"),
        "mcx_trend12" to listOf("12-month trend", "12 month trend", "mcx trend"),
        "vix_div" to listOf("vix"),
        "night_r3" to listOf("night"),
    )

    fun paperArmOf(owner: String): String? {
        val o = owner.lowercase(Locale.ENGLISH)
        return PAPER_ARMS.firstOrNull { (_, ws) -> ws.any { it in o } }?.first
    }

    // ---- never ---------------------------------------------------------------------------------------------------------------

    /** A target or value naming a safety setting is never changed by Autopilot, whatever its kind says. */
    val DENY = Regex("(?i)(\\bpin\\b|app.?lock|\\bai.?live|ai trades|\\bguard\\b|kill.?switch|google|speech|day.?lock|\\blots?\\b|max.?lots|lot.?size|" +
        "\\bsize\\b|real.?orders?|zerodha|allow.?real|\\bk\\.mode|live.?mode|autolearn|autopilot|setting:|\\b(jarvis|g|k|pin|lock|sec|kite)\\.)")

    /** The safety settings by name (a change to any of them is NEVER, tested). */
    val SAFETY = listOf("pin", "app lock", "live mode", "ai-live", "ai trades go live", "guard", "kill switch", "google speech", "day lock",
        "autopilot learning", "lot size", "real orders")

    fun never(c: Change): Boolean = c.kind.never || DENY.containsMatchIn(c.target) || DENY.containsMatchIn(c.from) || DENY.containsMatchIn(c.to) ||
        // The order flow to CONFIRM: never by itself, except putting back a CONFIRM an earlier change took away (it only skips).
        (c.kind == Kind.FLOW_MODE && c.to == OrderFlow.Mode.CONFIRM.name && !(c.revert && c.from == OrderFlow.Mode.SHADOW.name)) ||
        (c.lo != null && c.to.toDoubleOrNull()?.let { it < c.lo - 1e-9 } == true) || (c.hi != null && c.to.toDoubleOrNull()?.let { it > c.hi + 1e-9 } == true) ||
        knobOutOfBounds(c)

    private fun knobOutOfBounds(c: Change): Boolean {
        if (!c.target.startsWith("knob:")) return false
        val k = knob(c.target.removePrefix("knob:")) ?: return true
        val to = c.to.toDoubleOrNull() ?: return true
        val from = c.from.toDoubleOrNull() ?: return true
        if (to < k.min - 1e-9 || to > k.max + 1e-9) return true
        // A stricter-only knob may never loosen by itself - but putting back a value it had ([inverse]: Boss's undo or a revert,
        // a live raise and so only with his PIN) is not loosening by itself: within its bounds it goes (review G5-3).
        return !c.revert && k.stricterOnly && k.stricter * (to - from) < -1e-9
    }

    /** The risk a change really carries, whatever it claims (a LOWER claim is never trusted: what it does decides). */
    fun riskOf(c: Change): Risk {
        val derived = when (c.kind) {
            Kind.SPECIALIST_MUTE -> if (c.to == MUTED) Risk.LOWER else Risk.RAISE
            Kind.MANAGER_MODE -> if (c.to == TradeManager.Mode.ACT.name) Risk.RAISE else Risk.LOWER
            Kind.PAPER_ENTRIES -> if (c.to == PAUSED) Risk.LOWER else Risk.RAISE
            Kind.LIVE_ENTRIES -> if (c.to == PARKED) Risk.LOWER else Risk.RAISE
            Kind.ARM_PARK -> if (c.to == PARKED) Risk.LOWER else Risk.RAISE
            // The trail only ever adds an earlier exit, on paper: on lowers risk, off takes that away.
            Kind.LIQ_TRAIL -> if (c.to == ON) Risk.LOWER else Risk.RAISE
            // A paper arm on adds paper trades (risk up, on paper); off takes them away.
            Kind.PAPER_ARM_ON -> if (c.to == ON) Risk.RAISE else Risk.LOWER
            // Hidden: switched off (lower); restored: it may come back on, on paper (adds risk, on paper).
            Kind.ARM_HIDE -> if (c.to == HIDDEN) Risk.LOWER else Risk.RAISE
            Kind.LIQ_INDEX_ON -> if (c.to == ON) Risk.RAISE else Risk.LOWER
            // An earlier exit on paper lowers risk (on, or a leg sold); off takes the earlier exits away.
            Kind.TREND_EXIT -> if (c.to == SWITCHED_OFF || c.to == HELD) Risk.RAISE else Risk.LOWER
            // The lock drops the fixed target (a trade may be held for more), so on counts as a raise (on paper); off puts the
            // research exits back.
            // 16 Oct: R66's L25 step ([L25_TARGET]) only raises a stop (an earlier exit), so on lowers risk; off takes it away.
            Kind.PAPER_LOCK -> if (c.target == L25_TARGET) { if (c.to == ON) Risk.LOWER else Risk.RAISE } else if (c.to == ON) Risk.RAISE else Risk.LOWER
            // 16 Oct: an entry filter only skips paper entries: on lowers risk, off takes the skips away.
            // 28 Oct: the paper book price ([BOOK_PRICE_TARGET]) is the one that adds entries (an untraded option bought at the ask):
            // on raises paper risk, off takes those entries away.
            // 6 Nov: R150's W20 label on R51 ([W20_TARGET]) is a log only - it never skips or changes a trade, on or off. (R151's pickers,
            // [PICK_TARGET], act: an entry filter like the others.)
            // 16 Nov: the fourth version's lock ([STEP_LOCK_TARGET]) only raises stops: to V5 lowers risk, back to V4 alone raises it.
            // (An entry the unmerged first build of 16 Nov wrote under this target with on / off reads as the switch it flipped: on lowers.)
            // 20 Nov 2026: the cheaper strike ([CHEAPER_TARGET]) adds live trades: on raises risk, off lowers it.
            Kind.PAPER_FILTER -> if (c.target == STEP_LOCK_TARGET) { if (c.to == V5_LOCK || c.to == ON) Risk.LOWER else Risk.RAISE }
                else if (c.target == CHEAPER_TARGET) { if (c.to == ON) Risk.RAISE else Risk.LOWER }
                // 1 Dec 2026: the R52 step-lock exit ([R52_STEP_LOCK_TARGET]) holds live trades past R52's own exits: on raises risk, off lowers it.
                else if (c.target == R52_STEP_LOCK_TARGET) { if (c.to == ON) Risk.RAISE else Risk.LOWER }
                // 1 Dec 2026: R51 V3 ([R51_V3_TARGET]) holds live trades with a wider stop and longer than R51's own exits: on raises risk.
                else if (c.target == R51_V3_TARGET) { if (c.to == ON) Risk.RAISE else Risk.LOWER }
                // 1 Dec 2026: the R72 combo ([R72_COMBO_TARGET]) buys 2 lots with no rule stop, held up to 90 minutes: on raises live risk.
                else if (c.target == R72_COMBO_TARGET) { if (c.to == ON) Risk.RAISE else Risk.LOWER }
                // 1 Dec 2026: Liquidity K75 ([LIQ_K75_TARGET]) has no rule stop (only the -80% disaster stop): on raises live risk.
                else if (c.target == LIQ_K75_TARGET) { if (c.to == ON) Risk.RAISE else Risk.LOWER }
                else if (c.target == W20_TARGET) Risk.NEUTRAL_SHADOW
                else if (c.target == BOOK_PRICE_TARGET) { if (c.to == ON) Risk.RAISE else Risk.LOWER } else if (c.to == ON) Risk.LOWER else Risk.RAISE
            // 18 Oct: an arm's own live switch on lets its live entries go (adds live risk); off keeps it on paper.
            Kind.ARM_LIVE -> if (c.to == ON) Risk.RAISE else Risk.LOWER
            // 18 Oct: an arm's Shadow on sends nothing live (lowers risk); off lets its real live entries go (adds live risk).
            Kind.ARM_SHADOW -> if (c.to == ON) Risk.LOWER else Risk.RAISE
            // 21 Oct: on, MCX paper arms are no longer stopped by NSE's paper results (more paper trades); off puts the shared lock back.
            Kind.SEGMENT_SPLIT -> if (c.to == ON) Risk.RAISE else Risk.LOWER
            // 22 Oct: the breakeven only ever adds an earlier exit, on paper: on lowers risk, off takes that away.
            Kind.LIQ_BREAKEVEN -> if (c.to == ON) Risk.LOWER else Risk.RAISE
            // 28 Oct: the win-rate rule only ever holds automatic ideas back: on lowers risk, off takes the hold away.
            Kind.IDEA_RULE -> if (c.to == ON) Risk.LOWER else Risk.RAISE
            // A held idea is a note: nothing was made. 22 Nov 2026: a note on Boss's limits likewise: nothing was changed.
            Kind.IDEA_HELD, Kind.SETTING_NOTE -> Risk.LOWER
            // 30 Oct: a side stopped lowers risk; started again it may trade again (adds risk).
            Kind.DAY_STOP -> if (c.to == STOPPED) Risk.LOWER else Risk.RAISE
            // 19 Nov 2026: lifted it may trade again today (adds risk); put back lowers risk.
            Kind.LOSS_LIFT -> if (c.to == LIFTED) Risk.RAISE else Risk.LOWER
            // CONFIRM only ever skips entries (lower risk); away from it takes the skips away (adds risk).
            Kind.FLOW_MODE -> if (c.scope == Scope.SHADOW) Risk.NEUTRAL_SHADOW else if (c.to == OrderFlow.Mode.CONFIRM.name) Risk.LOWER else Risk.RAISE
            Kind.SPECIALIST_WEIGHT -> if (c.scope == Scope.SHADOW) Risk.NEUTRAL_SHADOW else {
                val a = c.from.toDoubleOrNull(); val b = c.to.toDoubleOrNull()
                if (a != null && b != null && b < a) Risk.LOWER else Risk.RAISE
            }
            Kind.DRIFT_THRESHOLD -> {
                val k = knob(c.target.removePrefix("knob:"))
                val a = c.from.toDoubleOrNull(); val b = c.to.toDoubleOrNull()
                if (k != null && a != null && b != null && k.stricter * (b - a) > 0) Risk.LOWER else Risk.RAISE
            }
            Kind.FLOW_THRESHOLD, Kind.TRAP_THRESHOLD, Kind.WAKE_SCHEDULE, Kind.HEAL_BACKOFF, Kind.REGIME_THRESHOLD, Kind.FINDINGS_WEIGHT ->
                if (c.scope == Scope.SHADOW) Risk.NEUTRAL_SHADOW else Risk.RAISE
            else -> Risk.RAISE
        }
        // A RAISE claim always stands; any other claim gives way to what the change really does.
        return if (c.risk == Risk.RAISE) Risk.RAISE else derived
    }

    const val MUTED = "muted"
    const val COUNTS = "counts"
    const val PAUSED = "paused"
    const val ON = "on"
    /** An arm on, approving each entry ([Kind.ARM_PARK]'s "from" when it was not fully automatic). */
    const val ON_APPROVE = "on, approve each entry"
    const val PARKED = "parked"
    const val LIVE = "live"
    /** A switch off ([Kind.LIQ_TRAIL]'s "from" when it was switched on, its "to" when switched off). */
    const val SWITCHED_OFF = "off"
    /** An arm switched off and hidden by Boss's 15 Oct cleanup ([Kind.ARM_HIDE]'s "to"). */
    const val HIDDEN = "hidden"
    /** An arm restored from the Hidden arms list ([Kind.ARM_HIDE]'s "to" on a restore). */
    const val RESTORED = "restored"

    /**
     * Boss's own changes, only logged here so they show in the timeline and undo in one tap (13 Oct: the arms' park, the
     * Liquidity paper trail): never counted as Autopilot's change, never undone by "undo the last change" or "undo everything".
     */
    fun bossOwn(k: Kind): Boolean = k == Kind.ARM_PARK || k == Kind.LIQ_TRAIL || k == Kind.PAPER_ARM_ON || k == Kind.ARM_HIDE || k == Kind.LIQ_INDEX_ON ||
        k == Kind.TREND_EXIT || k == Kind.PAPER_LOCK || k == Kind.PAPER_FILTER || k == Kind.ARM_LIVE ||
        k == Kind.ARM_SHADOW || k == Kind.SEGMENT_SPLIT || k == Kind.LIQ_BREAKEVEN || k == Kind.IDEA_RULE || k == Kind.DAY_STOP ||
        k == Kind.LOSS_LIFT

    /** What may be done by itself on PAPER (b). */
    private val PAPER_AUTO = setOf(Kind.SPECIALIST_WEIGHT, Kind.SPECIALIST_MUTE, Kind.MANAGER_MODE, Kind.PAPER_ENTRIES, Kind.FLOW_MODE, Kind.DRIFT_THRESHOLD)
    /** What may be done by itself on LIVE, and only when it lowers risk (c). */
    private val LIVE_LOWER_AUTO = setOf(Kind.SPECIALIST_MUTE, Kind.MANAGER_MODE, Kind.LIVE_ENTRIES, Kind.DRIFT_THRESHOLD)

    /**
     * AUTO, ASK, NEVER or HOLD (not enough evidence yet, or Autopilot off) for [c] under [mode]. Live AUTO needs a STRONG
     * lesson, paper and shadow AUTO a BUILDING one.
     */
    fun classify(c: Change, mode: Mode = Mode.SAFE): Decision {
        if (never(c)) return Decision.NEVER
        if (mode == Mode.OFF) return Decision.HOLD
        val risk = riskOf(c)
        val conf = c.evidence.confidence
        val building = conf.ordinal >= AgentLessons.Confidence.BUILDING.ordinal
        return when (c.scope) {
            Scope.SHADOW -> if (risk == Risk.RAISE) Decision.ASK else if (building) Decision.AUTO else Decision.HOLD
            Scope.PAPER -> when {
                mode == Mode.SHADOW_ONLY -> if (building) Decision.ASK else Decision.HOLD
                c.kind in PAPER_AUTO -> if (building) Decision.AUTO else Decision.HOLD
                else -> if (building) Decision.ASK else Decision.HOLD
            }
            Scope.LIVE -> when {
                risk == Risk.RAISE -> if (building) Decision.ASK else Decision.HOLD
                mode == Mode.SHADOW_ONLY -> if (building) Decision.ASK else Decision.HOLD
                risk == Risk.LOWER && c.kind in LIVE_LOWER_AUTO && conf == AgentLessons.Confidence.STRONG -> Decision.AUTO
                building -> Decision.ASK
                else -> Decision.HOLD
            }
        }
    }

    /**
     * Boss's 13 Oct park of the arm [source] ([label]; Kind.ARM_PARK), for the change timeline: "on → parked", lowering risk,
     * on paper (its Undo switches the arm back on, on paper only - in Live it is armed with the PIN on its row). [tested]: its
     * two tested years in words; [rs]: their sum, rupees a lot; [automatic]: it was fully automatic (else "on, approve each
     * entry", as its Undo puts it back).
     */
    fun armPark(source: String, label: String, tested: String, rs: Double, automatic: Boolean = true): Change = Change(Kind.ARM_PARK, "arm:$source",
        if (automatic) ON else ON_APPROVE, PARKED,
        "your choice (13 Oct): $label lost money after costs in every tested year ($tested)", Evidence(2, rs, AgentLessons.Confidence.STRONG, -1),
        Risk.LOWER, Scope.PAPER, what = "$label's switch")

    /** The target prefix of an MCX paper arm switched off on Boss's OK ([mcxArmPark]); "arm:" stays the NSE arms'. */
    const val MCX_ARM = "mcx:"

    /**
     * An MCX PAPER arm [source] ([label]) switched off on Boss's OK (14 Oct: the SILVERM morning call, research R42), for the
     * change timeline: "on → parked", lowering risk, on paper (the MCX arms never reach Zerodha, so its Undo - the arm back on,
     * paper only - needs no PIN). [reason]: why, with the sample sizes; [n] trades and [rs] rupees of the losing test it
     * avoids (R42's walk-forward), as [armPark] keeps the tested losses (sign -1: what it avoided). Logged as Boss's
     * ([Kind.ARM_PARK]): never Autopilot's own change, undone only by its own tap.
     */
    fun mcxArmPark(source: String, label: String, reason: String, n: Int, rs: Double): Change = Change(Kind.ARM_PARK, "$MCX_ARM$source",
        ON, PARKED, reason, Evidence(n, rs, AgentLessons.Confidence.STRONG, -1), Risk.LOWER, Scope.PAPER, what = "$label's switch")

    /** The target of Boss's Liquidity paper trail switch ([Kind.LIQ_TRAIL]; no "liquidity" in it, so the paper-test freeze never holds its Undo). */
    const val TRAIL_TARGET = "trail:liq_paper"

    /**
     * Boss switching their own Rs 500 give-back trail on the Liquidity PAPER books [on] or off ([Kind.LIQ_TRAIL]), for the change
     * timeline: "off -> on" (or back), on paper only (live trades never use it), so its Undo needs no PIN.
     */
    fun liqTrail(on: Boolean): Change = Change(Kind.LIQ_TRAIL, TRAIL_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your choice (13 Oct): new Liquidity paper trades use your ₹500 give-back trail - failed research (R19b, R19c); " +
            "they are kept apart from the plain-rules record for the 26 Oct decision"
        else "your choice: new Liquidity paper trades are back on plain rules",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), if (on) Risk.LOWER else Risk.RAISE, Scope.PAPER,
        what = "Liquidity's ₹500 trail (paper)")

    /** The target of Boss's Liquidity paper breakeven switch ([Kind.LIQ_BREAKEVEN]; no "liquidity" in it, as [TRAIL_TARGET]). */
    const val BREAKEVEN_TARGET = "breakeven:liq_paper"

    /**
     * 22 Oct: Boss switching their own breakeven at +10% on the Liquidity PAPER books [on] or off ([Kind.LIQ_BREAKEVEN]), for the
     * change timeline: on lowers paper risk (it only ever adds an earlier exit), off takes that away. Paper only.
     */
    fun liqBreakeven(on: Boolean): Change = Change(Kind.LIQ_BREAKEVEN, BREAKEVEN_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your choice (22 Oct): once a new Liquidity paper trade is +10%, its stop moves to the price paid plus charges - did not " +
            "pass research (R100 A4); those trades are kept apart from the plain-rules record for the 26 Oct decision"
        else "your choice: new Liquidity paper trades are back on plain rules",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), if (on) Risk.LOWER else Risk.RAISE, Scope.PAPER,
        what = "Liquidity's breakeven at +10% (paper)")

    /** The target of the commodities' own paper limits ([Kind.SEGMENT_SPLIT]; no safety word in it, so its Undo is never held). */
    const val SPLIT_TARGET = "split:mcx_paper"

    /**
     * 21 Oct (Boss: "Yes, give commodities their own day lock"): the MCX paper arms on their own paper day lock and daily loss
     * limit, on the MCX paper day alone - "off → on" on paper, logged as Boss's (kept, never Autopilot's). One tap undoes it:
     * back to one shared paper figure. Paper only: Zerodha's lock and limit stay one account, so neither way needs the PIN.
     */
    fun segmentSplit(): Change = Change(Kind.SEGMENT_SPLIT, SPLIT_TARGET, SWITCHED_OFF, ON,
        "your choice (21 Oct): commodities keep their own paper day lock and daily loss limit, on the MCX paper day alone - NSE " +
            "results no longer stop the MCX arms and MCX results no longer stop the NSE arms; your stop, the kill switch and every live " +
            "guard still stop both. Paper only, never live",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.RAISE, Scope.PAPER, what = "Commodities' own paper limits")

    /** 30 Oct: a side's day stop ([Kind.DAY_STOP]): "daystop:index" or "daystop:mcx" ([DayStop.Side.wire]). */
    const val DAY_STOP = "daystop:"
    /** A side stopped for today / running ([Kind.DAY_STOP]'s from and to). */
    const val STOPPED = "stopped"
    const val RUNNING = "running"

    /** The side a [Kind.DAY_STOP] target names, or null. */
    fun dayStopSide(target: String): DayStop.Side? =
        if (!target.startsWith(DAY_STOP)) null else DayStop.Side.entries.firstOrNull { it.wire == target.removePrefix(DAY_STOP) }

    /**
     * 30 Oct (Boss: "Make stop bot different for index and comodities"): [side] stopped for today ([stopped]) or started again, by
     * Boss ([by]: "by you", "from the quick-settings tile", "by Jarvis on your word"), at [at] ("10:42"). The index side governs live
     * entries too (LIVE scope). 22 Nov 2026 (B6 review): so does the commodity side - the MCX arms are copied live (NRML orders) - LIVE
     * too (it was PAPER). An Undo that starts either side again asks the PIN whenever one is set (decided by the app, not [undoNeedsPin]).
     */
    fun dayStop(side: DayStop.Side, stopped: Boolean, by: String, at: String? = null): Change = Change(Kind.DAY_STOP, DAY_STOP + side.wire,
        if (stopped) RUNNING else STOPPED, if (stopped) STOPPED else RUNNING,
        if (stopped) "${side.title} stopped for today $by${at?.let { " at $it" } ?: ""}: no new entries; open positions keep their exits" +
            (if (side == DayStop.Side.INDEX) "; the commodity bots keep trading" else "; the index bots keep trading")
        else "${side.title} started again $by${at?.let { " at $it" } ?: ""} (a loss-limit stop is never lifted)",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), if (stopped) Risk.LOWER else Risk.RAISE,
        Scope.LIVE, what = "${side.title}' day stop")

    /** 22 Nov 2026 (B6 review): the target of the note on the two order limits nothing enforced ([deadOrderLimits]). */
    const val DEAD_LIMITS_TARGET = "note:dead_order_limits"
    /** Its "to". */
    const val NEVER_ENFORCED = "never enforced"

    /**
     * 22 Nov 2026 (B6 review): "max lots per order" ([lotsPerOrder], its default [lotsDefault]) and "max manual orders per day"
     * ([ordersPerDay], [ordersDefault]) could be set by voice but no order check ever read them, and they are gone. When either was set on
     * this phone - away from its default, or changed in the settings log ([logged]: the log's key names) - Boss is told once, in the
     * timeline, that it was never enforced and which limits are: the account guard's lots per instrument ([guardLots], each order too)
     * and orders a day ([guardOrders]); 0 is off. Nothing is tightened by it. Null: neither was set. Pure.
     */
    fun deadOrderLimits(lotsPerOrder: Int, lotsDefault: Int, ordersPerDay: Int, ordersDefault: Int, logged: Set<String>,
                        guardLots: Int, guardOrders: Int): Change? {
        val lots = lotsPerOrder.takeIf { it != lotsDefault || "LOTS_PER_ORDER" in logged }
        val orders = ordersPerDay.takeIf { it != ordersDefault || "ORDERS_PER_DAY" in logged }
        if (lots == null && orders == null) return null
        fun n(v: Int) = if (v > 0) v.toString() else "off"
        val old = listOfNotNull(lots?.let { "max lots per order ${n(it)}" }, orders?.let { "max manual orders per day ${n(it)}" })
        return Change(Kind.SETTING_NOTE, DEAD_LIMITS_TARGET, old.joinToString("; "), NEVER_ENFORCED,
            "${old.joinToString(" and ").replaceFirstChar { it.uppercase() }}, set earlier, ${if (old.size == 1) "was" else "were"} never checked " +
                "by any order. The limits in force are the account guard's: max lots per instrument ${n(guardLots)} (each order too) and max " +
                "orders per day ${n(guardOrders)}. Nothing was changed: set those on the Account guard page if you want them tighter",
            Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.LOWER, Scope.LIVE, what = "Order limits set by voice")
    }

    /** 19 Nov 2026: the target of a [Kind.LOSS_LIFT] (the index side's loss-limit stop of today). */
    const val LOSS_LIFT_TARGET = "lossstop:index"
    /** A [Kind.LOSS_LIFT]'s to: the stop lifted. Its from: [LOSS_STOP] and today's stop's kind ([SegmentLock.Trip.wire]). */
    const val LIFTED = "lifted"
    const val LOSS_STOP = "loss stop:"

    /**
     * 19 Nov 2026 (Boss's choice, "Go"): today's daily loss limit stop ([trip]) lifted because Boss [how] ("switched Zerodha's daily
     * loss limit off", "raised the paper bots' daily loss limit to ₹10,000") with his PIN, at [at]. The bots stay stopped until he
     * starts them; the limit, if still on, stops them again past it. A record only: no Undo ([undo]).
     */
    fun lossLift(trip: SegmentLock.Trip, how: String, at: String? = null): Change = Change(Kind.LOSS_LIFT, LOSS_LIFT_TARGET,
        LOSS_STOP + trip.wire, LIFTED,
        "today's daily loss limit stop lifted: you $how with your PIN${at?.let { " at $it" } ?: ""}. The index bots stay stopped until you start " +
            "them; a limit still on stops them again past it",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.RAISE, Scope.LIVE, what = "Today's loss-limit stop")

    /** The trip a [Kind.LOSS_LIFT]'s [LOSS_STOP] value names, or null. */
    fun lossStopTrip(v: String): SegmentLock.Trip? = if (!v.startsWith(LOSS_STOP)) null else SegmentLock.Trip.of(v.removePrefix(LOSS_STOP))

    /** The target of Boss's Hero ₹1,000 ticket switch ([Kind.PAPER_ARM_ON]). */
    const val TICKET_TARGET = "paperarm:hero_ticket"

    /**
     * 15 Oct (Boss: "add it directly to arm"): the Hero ₹1,000 ticket, a PAPER-only arm that did not pass research (R50), switched
     * on once by the update, on Boss's own choice - "off → on" on paper, logged as Boss's (kept, never Autopilot's), so the change
     * timeline shows it and one tap undoes it (the arm off; paper only, no PIN either way).
     */
    fun heroTicketOn(): Change = Change(Kind.PAPER_ARM_ON, TICKET_TARGET, SWITCHED_OFF, ON,
        "your choice (15 Oct): the Hero ₹1,000 ticket on, paper only - it did not pass research (R50: 0 of 28 hero rules passed; " +
            "cheap expiry tickets lose about ₹525 of every ₹1,000 on average, jackpots are rare); its trades are kept in their own record, " +
            "apart from the arms that passed and from the plain-rules record for 26 Oct",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.RAISE, Scope.PAPER, what = "Hero ₹1,000 ticket's switch (paper)")

    /**
     * 1 Nov (Boss: "Update all arms which helps", after research R144c part C): the Hero ₹1,000 ticket switched OFF once by the
     * update - "on → off" on paper, logged as Boss's (kept), undone in one tap (the arm back on; paper, no PIN). R144c: it lost
     * Rs 40,620 over 709 tickets in 2022-26 (unseen two years -Rs 27,129; Nov 2024 - Mar 2026 -Rs 14,507; Apr - Oct 2026
     * +Rs 1,016). Switched off, it keeps recording its would-be tickets in the switched-off shadow (30 Oct), nothing bought.
     */
    fun heroTicketOffR144c(): Change = Change(Kind.PAPER_ARM_ON, TICKET_TARGET, ON, SWITCHED_OFF,
        "your choice (1 Nov, \"Update all arms which helps\"): the Hero ₹1,000 ticket off - research R144c: it lost Rs 40,620 over " +
            "709 tickets in 2022-26 (16% won); its would-be tickets are still recorded in the switched-off shadow; one tap turns it back on",
        Evidence(709, -40620.0, AgentLessons.Confidence.STRONG, -1), Risk.LOWER, Scope.PAPER, what = "Hero ₹1,000 ticket's switch (paper)")

    /** 1 Nov: the target of FT3's R144c skips (monthly-only expiries, "long unwinding"). */
    const val R144C_FT3_TARGET = "filter:r144c_ft3_skips"
    /** 1 Nov: the target of Night's R144c skip (India VIX down more than 3.13% today). */
    const val R144C_NIGHT_TARGET = "filter:r144c_night_vix"

    /**
     * 1 Nov (Boss: "Update all arms which helps"): research R144c's skips on [target] ([R144C_FT3_TARGET] or [R144C_NIGHT_TARGET])
     * switched [on] or off on PAPER. FAILED GATES, BOSS'S EXCEPTION ([com.optionslab.engine.orb.R144cSkips]): found and judged
     * on the same years (hindsight). Live stays in shadow (logged only): an arm's trade that would really go live is never skipped
     * by them. On only skips paper entries, so it lowers paper risk; off takes that away. Null for any other target.
     */
    fun r144cSkips(target: String, on: Boolean): Change? {
        val (onWords, offWords, what) = when (target) {
            R144C_FT3_TARGET -> Triple(
                "your choice (1 Nov, \"Update all arms which helps\"; ${com.optionslab.engine.orb.R144cSkips.LABEL}): FT3 buys no ticket on " +
                    "BANKNIFTY, FINNIFTY or MIDCPNIFTY (monthly expiries only) and skips a pick whose option's price and OI both fell over the " +
                    "15 minutes before its mark (\"long unwinding\"). R144c, 2022-26 in hindsight: 378 -> 306 tickets, +Rs 6.24 -> 8.40 lakh, " +
                    "17% -> 20% won. Paper only; live stays in shadow (logged only)",
                "FT3's R144c skips are off: it trades every index and every pick again",
                "FT3's R144c skips (paper)")
            R144C_NIGHT_TARGET -> Triple(
                "your choice (1 Nov, \"Update all arms which helps\"; ${com.optionslab.engine.orb.R144cSkips.LABEL}): Night skips its 15:20 " +
                    "entry when India VIX is more than 3.13% under yesterday's close. R144c, 2022-26 in hindsight: 664 -> 536 trades, " +
                    "+Rs 1.77 -> 2.24 lakh (the 2022-24 drawdown got worse, Rs 24.7k -> 36.0k). Paper only; live stays in shadow (logged only)",
                "Night's R144c VIX skip is off: it takes every signal again",
                "Night's R144c VIX skip (paper)")
            else -> return null
        }
        return Change(Kind.PAPER_FILTER, target, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF, if (on) onWords else offWords,
            Evidence(0, 0.0, AgentLessons.Confidence.WEAK), if (on) Risk.LOWER else Risk.RAISE, Scope.PAPER, what = what)
    }

    /** The target of Boss's FT3 forward-test switch ([Kind.PAPER_ARM_ON]). */
    const val FT3_TARGET = "paperarm:ft3"

    /**
     * 21 Oct (Boss: "Add FT3 to the app paper bot until live, when live is started then it should move to live"): FT3 near-ATM
     * morning, the R98 forward test that did not pass research, switched on once by the update on Boss's own choice - "off → on"
     * on paper, logged as Boss's (kept, never Autopilot's), undone in one tap (the arm off; paper, no PIN either way). Its live path
     * is the standard one every paper arm has: nothing here touches Live, "AI trades go live", its "Trade live" switch or its Shadow.
     */
    fun ft3On(): Change = Change(Kind.PAPER_ARM_ON, FT3_TARGET, SWITCHED_OFF, ON,
        "your choice (21 Oct): FT3 near-ATM morning on, on paper - a forward test that did not pass research (R98e: the best of " +
            "8,280 variants, SPA p 0.96); its trades are kept in their own record, the forward test. Live goes only the standard " +
            "way: Live with your PIN, \"AI trades go live\", its own \"Trade live\" switch, and its Shadow off with your PIN",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.RAISE, Scope.PAPER, what = "FT3 near-ATM morning's switch (paper)")

    /** The target of IraThinker's flow's paper switch ([Kind.PAPER_ARM_ON], 28 Oct). */
    const val FLOW_TARGET = "paperarm:flow"

    /**
     * 28 Oct (Boss: "Also check flow page on Irathinker and implement that too"; "just take orders from flow, and keep it for index
     * only"): IraThinker's flow switched on once by the update on Boss's own ask - "off → on" on paper, logged as Boss's (kept),
     * undone in one tap (the arm off; paper, no PIN either way). NOT PROVEN: research R110 found no IraThinker strategy that
     * passed. Its live path is the standard one, with its own "Trade live" switch that starts off.
     */
    fun flowOn(): Change = Change(Kind.PAPER_ARM_ON, FLOW_TARGET, SWITCHED_OFF, ON,
        "your choice (28 Oct): IraThinker's flow on, on paper - index options only (NIFTY, BANKNIFTY, FINNIFTY), its Scanner, " +
            "IraScore, Time Machine and Risk Gate on Zerodha's stream; not proven (R110: no IraThinker strategy passed). Live goes " +
            "only the standard way: Live with your PIN, \"AI trades go live\" and its own \"Trade live\" switch, which starts off",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.RAISE, Scope.PAPER, what = "IraThinker's flow's switch (paper)")

    /** The target of S5 Trail's paper switch ([Kind.PAPER_ARM_ON], 28 Oct). */
    const val S5_TARGET = "paperarm:s5trail"

    /**
     * 28 Oct (Boss: "Add s5 trail to arms directly, if it does not perform I will turn it off"): S5 Trail switched on once by the
     * update on Boss's own ask - "off → on" on paper, logged as Boss's (kept), undone in one tap (the arm off; paper, no PIN either
     * way). It FAILED the research gates (R128: 41 holdout trades, worst month −₹18.6k): Boss's exception in CLAUDE.md. Never live.
     */
    fun s5On(): Change = Change(Kind.PAPER_ARM_ON, S5_TARGET, SWITCHED_OFF, ON,
        "your choice (28 Oct): S5 Trail on, on paper - R123's morning network pick (09:20, 09:25, 09:30 on the five indices) with " +
            "R128's profit lock; it FAILED the research gates (41 holdout trades, worst month −₹18.6k), so it runs as your exception; " +
            "paper only, never live",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.RAISE, Scope.PAPER, what = "S5 Trail's switch (paper)")

    /** The target of CISD + network's paper switch ([Kind.PAPER_ARM_ON], 29 Oct). */
    const val CISD_TARGET = "paperarm:cisdnet"

    /**
     * 29 Oct (Boss: "Build CISD (ICT's version) + network + index stop + lock. And add it as a arm, and do forward test too"): CISD +
     * network switched on by Boss from its row (it is built off: the phone has no Dhan IV) - "off → on" on paper, logged as Boss's
     * (kept), undone in one tap (the arm off; paper, no PIN either way). It FAILED the research gates (R133: 35 holdout trades, short of the 50 needed): Boss's second
     * exception in CLAUDE.md. Never live.
     */
    fun cisdOn(): Change = Change(Kind.PAPER_ARM_ON, CISD_TARGET, SWITCHED_OFF, ON,
        "your choice: CISD + network on, on paper - ICT's CISD on the five indices' 5-minute bars, taken only when R123's " +
            "network expects that side to pay, with the index stop and a 60% lock after +₹1,000; it FAILED the research gates (35 " +
            "holdout trades, short of the 50 needed), so it runs as your exception (failed gates, Boss's exception); its network's IV inputs are the phone's own estimate, not Dhan's; " +
            "paper only, never live",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.RAISE, Scope.PAPER, what = "CISD + network's switch (paper)")

    /** The target of Quiet-day Breakout's paper switch ([Kind.PAPER_ARM_ON], 14 Dec 2026). */
    const val QBO_TARGET = "paperarm:r231_qbo"

    /** Boss's words that asked for Quiet-day Breakout (14 Dec 2026), quoted as he wrote them. */
    const val CHOICE_QBO = "your choice (14 Dec: \"Best one, prove on paper\")"

    /**
     * 14 Dec 2026 (Boss, after R229 - R231: "Best one, prove on paper"): Quiet-day Breakout - R229's L0277 Volatility Breakout (R220's
     * S066, k 0.5) with R231's quiet-day filter - switched on once by the update, and again by Boss from its row: "off → on" on PAPER,
     * logged as Boss's (kept), undone in one tap (the arm off; paper, no PIN either way). It FAILED the research gates (Benjamini-
     * Hochberg q 1.00; 2023 and 2024 lost money): Boss's exception. Its live copy is the standard one, with its own Trade live switch,
     * which starts off: nothing here touches Live, "AI trades go live", its Trade live or its Shadow.
     */
    fun qboOn(): Change = Change(Kind.PAPER_ARM_ON, QBO_TARGET, SWITCHED_OFF, ON,
        "$CHOICE_QBO: Quiet-day Breakout switched on on paper - on NIFTY and SENSEX after a quiet previous session (its range at most " +
            "0.72% of its close), the first 1-minute close half that range beyond today's open buys the ATM option, 1 lot; out at −30%, " +
            "on a close back through the open, or at 15:15; it FAILED the research gates (R229 - R231: Benjamini-Hochberg q 1.00; 2023 " +
            "and 2024 lost money), so it runs as your exception (failed gates, Boss's exception) so new days decide; its Trade live " +
            "starts off - live only if you turn it on, then through every live gate",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.RAISE, Scope.PAPER, what = "Quiet-day Breakout's switch (paper)")

    /** The target of a passed-research paper arm's switch ([Kind.PAPER_ARM_ON]): "paperarm:" + its source. */
    const val PAPER_ARM = "paperarm:"
    /**
     * 19 Oct (Boss: "Yes, keep only breadth donchain"): a passed paper arm set to RECORD ONLY ([Kind.PAPER_ARM_ON]'s "to"): its breaks are
     * still decided, each kept as a would-be trade, and nothing is bought. Less risk than on (nothing on the account).
     */
    const val RECORD_ONLY = "record only"

    /**
     * 15 Oct (Boss: "Both"): the paper arm [source] ([label]) PASSED every research gate ([research]), so under CLAUDE.md's
     * PAPER rule the update switches it on at once - "off → on" on paper, logged as Boss's (kept, never Autopilot's), shown in
     * the timeline and undone in one tap (the arm off; paper only, no PIN). It never carries over to live by itself. [choice]: Boss's
     * words that asked for it (16 Oct: R72 Breadth Donchian's "Okay add it").
     */
    fun passedArmOn(source: String, label: String, research: String, choice: String = passedArmChoice(source)): Change = Change(Kind.PAPER_ARM_ON, PAPER_ARM + source, SWITCHED_OFF, ON,
        "$choice: $label passed every research gate ($research), so under the PAPER rule it trades on paper at once - " +
            "1 lot, its own record, never live; it never carries over to live by itself",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.RAISE, Scope.PAPER, what = "$label's switch (paper)")

    /**
     * 19 Oct: the passed paper arm [source] ([label]) set to record only ([RECORD_ONLY]) from [from] ("on" or "off"), on [choice] (Boss's
     * words): its breaks are kept as would-be trades, nothing is bought. Logged as Boss's (kept); one tap undoes it (back to [from]).
     * Paper only, no PIN either way; it never carries over to live by itself.
     */
    fun passedArmRecordOnly(source: String, label: String, from: String, choice: String): Change = Change(Kind.PAPER_ARM_ON, PAPER_ARM + source, from, RECORD_ONLY,
        "$choice: $label set to record only - its signals are still decided on the index and each is kept as a would-be trade " +
            "(its own record, labelled apart); nothing is bought, never live",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG, -1), Risk.LOWER, Scope.PAPER, what = "$label's switch (paper)")

    /** 19 Oct: Boss's answer that set R51 Donchian 20 to record only, beside R72 Breadth Donchian (quoted as Boss wrote it). */
    const val CHOICE_KEEP_BREADTH = "your \"Yes, keep only breadth donchain\" (19 Oct)"

    /** The 15 Oct update's words: Boss's "Both" (R51, R52, Solo 2.0). */
    const val CHOICE_BOTH = "your \"Both\" (15 Oct)"
    /** 16 Oct: R72 Breadth Donchian's: Boss's "Okay add it". */
    const val CHOICE_BREADTH = "your \"Okay add it\" (16 Oct, after R72)"

    /**
     * 16 Oct (R72 review): whose choice switched the paper arm [source] on, in the change log's words - the update's switch-on and
     * Boss's own switch-on from its row alike, so R72's never reads as the 15 Oct "Both".
     */
    fun passedArmChoice(source: String): String = if (source == com.optionslab.engine.orb.BreadthDonchianArm.SOURCE) CHOICE_BREADTH else CHOICE_BOTH

    /**
     * The paper arm [source] ([label]) switched itself off on its forward-test bar, set in advance ([why]): "on → off" on paper,
     * lowering risk, logged so the timeline shows it; its Undo switches it back on (Boss's choice; paper only, no PIN).
     */
    fun passedArmOff(source: String, label: String, why: String): Change = Change(Kind.PAPER_ARM_ON, PAPER_ARM + source, ON, SWITCHED_OFF,
        "$FORWARD_BAR_WORDS, set in advance: $why - so it switched itself off (that only lowers risk); switching it back on is your choice",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG, -1), Risk.LOWER, Scope.PAPER, what = "$label's switch (paper)")

    /** How [passedArmOff]'s reason starts ([byForwardBar]). */
    const val FORWARD_BAR_WORDS = "its forward-test bar"

    /** Whether [c] is an arm switched off by its own forward-test bar ([passedArmOff]), not by Boss. */
    fun byForwardBar(c: Change): Boolean = c.kind == Kind.PAPER_ARM_ON && c.to == SWITCHED_OFF && c.reason.startsWith(FORWARD_BAR_WORDS)

    /**
     * 25 Oct (app audit; 23 Oct: R51, R52 and Solo 2.0 were switched off between 09:49 and 10:36 and the change timeline showed only
     * their "off → on" at 10:36): a paper arm's switch turned OFF by Boss from its row ([target]: "paperarm:<source>", the FT3 or
     * the Hero ticket target; [label] its name), logged as a change of its own, dated the day it was made, so the timeline shows
     * every flip both ways with who and when. It only lowers risk (paper); its Undo switches the arm back on (paper only, no PIN).
     */
    fun paperArmOffByBoss(target: String, label: String): Change = Change(Kind.PAPER_ARM_ON, target, ON, SWITCHED_OFF,
        "you switched it off from its row: no new paper entries; what it holds still closes by its own exits (that only lowers risk); " +
            "switching it back on is your choice",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG, -1), Risk.LOWER, Scope.PAPER, what = "$label's switch (paper)")

    /** The target prefix of an arm's own live switch ([Kind.ARM_LIVE]): + its key ([com.optionslab.engine.orb.LiveMirror]). */
    const val ARM_LIVE = "armlive:"

    /**
     * 18 Oct (Boss): [label]'s own "Trade live" switch [on] or off, by Boss ([Kind.ARM_LIVE], LIVE scope, kept). It acts only with the
     * app in Live and "AI trades go live" on (only going Live with the PIN turns that on), never in the paper-only period.
     */
    fun armLive(key: String, label: String, on: Boolean): Change = Change(Kind.ARM_LIVE, ARM_LIVE + key, if (on) SWITCHED_OFF else ON,
        if (on) ON else SWITCHED_OFF,
        "your choice: $label ${if (on) "trades live again" else "stays on paper"} (\"What ever strategies are present for paper, should be present " +
            "for live too ... i will switch it off, if i need it\"); it acts only in Live with AI trades on, never in the paper-only period",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG, if (on) 1 else -1), if (on) Risk.RAISE else Risk.LOWER, Scope.LIVE,
        what = "$label's live switch")

    /** The target prefix of an arm's own Shadow switch ([Kind.ARM_SHADOW]): + its key ([com.optionslab.engine.orb.LiveMirror]). */
    const val ARM_SHADOW = "armshadow:"

    /**
     * 18 Oct (Boss): [label]'s own Shadow switch [on] (records what it would trade live, sends nothing) or off (real live entries, with
     * the PIN), by Boss ([Kind.ARM_SHADOW], LIVE scope, kept).
     */
    fun armShadow(key: String, label: String, on: Boolean): Change = Change(Kind.ARM_SHADOW, ARM_SHADOW + key, if (on) SWITCHED_OFF else ON,
        if (on) ON else SWITCHED_OFF,
        "your choice: $label ${if (on) "goes into shadow (it records what it would trade live and sends nothing)" else "leaves shadow (it may send real live orders)"} " +
            "(\"add a shadow button, so that even i move to live, until is on, it will not trade\"); real orders still need Live, AI trades and its Trade live switch",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG, if (on) -1 else 1), if (on) Risk.LOWER else Risk.RAISE, Scope.LIVE,
        what = "$label's shadow switch")

    /** ntfy alerts' paper trading switch ([Kind.PAPER_ARM_ON], 25 Oct). */
    const val NTFY_PAPER = "paperarm:ntfy"

    /**
     * 25 Oct: the prefix of the removed Telegram chats' paper switches. Their old timeline entries stay as history; their Undo does
     * nothing now (the feature is gone).
     */
    const val REMOVED_CHAT_PAPER = "paperarm:telegram:"

    /**
     * 25 Oct (Boss: "add a new feature which will read message from ntfy"): ntfy alerts' paper trading switched [on] by Boss - "off →
     * on" on paper, logged as Boss's (kept), undone in one tap (paper only, no PIN either way). An external message, not a researched
     * or proven strategy; its live path is separate (its own Trade live switch, the PIN, AI trades go live).
     */
    fun ntfyPaperOn(): Change = Change(Kind.PAPER_ARM_ON, NTFY_PAPER, SWITCHED_OFF, ON,
        "your choice (25 Oct): paper-trade the messages of your ntfy topic - an external message, not a researched or proven strategy; " +
            "paper only (live needs its own Trade live switch and your PIN)",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.RAISE, Scope.PAPER, what = "ntfy alerts' paper trading")

    /** The target prefix of an arm hidden by Boss's 15 Oct cleanup ([Kind.ARM_HIDE]): "hide:" + its key. */
    const val HIDE = "hide:"

    /**
     * Boss's 15 Oct cleanup switched [key] ([label]) off and hid it - only once it held nothing ([wasOn]: it was on, else it was
     * off already): "on → hidden" (or "off → hidden"), lowering risk. Its Undo restores it (back on, ON PAPER ONLY, when it was on).
     * [why]: whose choice and when (21 Oct: Boss's request to remove two MCX paper arms).
     */
    fun armHidden(key: String, label: String, wasOn: Boolean, why: String = "your cleanup (15 Oct)"): Change =
        Change(Kind.ARM_HIDE, HIDE + key, if (wasOn) ON else SWITCHED_OFF, HIDDEN,
        "$why: $label switched off and hidden" + (if (wasOn) " once it held nothing" else "") +
            "; its code, settings and trades are kept, and the Hidden arms list restores it in one tap",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG, -1), Risk.LOWER, Scope.PAPER, what = "$label (hidden arms)")

    /** Boss restored [key] ([label]) from the Hidden arms list: "hidden → restored" (back on paper only if it was on); its Undo hides it again. */
    fun armRestored(key: String, label: String): Change = Change(Kind.ARM_HIDE, HIDE + key, HIDDEN, RESTORED,
        "your choice: $label restored from the Hidden arms list - back on PAPER only if it was on (Live still takes your PIN on its row)",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.RAISE, Scope.PAPER, what = "$label (hidden arms)")

    /** The target prefix of a Liquidity index switched on by the 15 Oct cleanup ([Kind.LIQ_INDEX_ON]). */
    const val LIQ_INDEX = "liqindex:"

    /**
     * 15 Oct (Boss's choice): Liquidity 15+5's [index] books back on with its switch, ON PAPER - [parked]: it was parked (9 Oct),
     * else it was off. Never cleared for Zerodha; BANKNIFTY never. Its Undo parks the index again (books off; an open position
     * still exits by its own rules).
     */
    fun liqIndexOn(index: String, parked: Boolean): Change = Change(Kind.LIQ_INDEX_ON, LIQ_INDEX + index, if (parked) PARKED else SWITCHED_OFF, ON,
        "your choice (15 Oct): Liquidity 15+5 keeps its $index books on with its switch, on paper only - labelled \"Boss's choice\" and " +
            "kept apart; BANKNIFTY is not touched, so its plain-rules record stays separable for 26 Oct",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.RAISE, Scope.PAPER, what = "Liquidity 15+5 $index (paper)")

    /** The target prefix of a source's trend-turn exit on paper ([Kind.TREND_EXIT]): + the Trend watch's source key. */
    const val TREND_TARGET = "trendexit:"
    /** A leg still held ([trendExitSold]'s "from"); its Undo lands on it and switches the source's trend exit off. */
    const val HELD = "held"
    /** A leg sold on the trend turn ([trendExitSold]'s "to"). */
    const val SOLD_ON_TURN = "sold on the trend turn"

    /**
     * 16 Oct (Boss's ask, research R63): [label]'s trend-turn exit on PAPER switched on by the update - its rule ([rule]) passed
     * every gate ([research]), so under CLAUDE.md's PAPER rule it acts at once: "off → on", lowering risk (it only adds an earlier
     * exit), logged as Boss's, undone in one tap (the exit off; paper only, no PIN).
     */
    fun trendExitOn(source: String, label: String, rule: String, research: String): Change = Change(Kind.TREND_EXIT, TREND_TARGET + source,
        SWITCHED_OFF, ON,
        "your ask (16 Oct: \"if the trend changes, sell\"): $label's legs are sold on paper when the index turns against them ($rule), " +
            "which passed every research gate ($research) - so under the PAPER rule it acts at once; never live, and it never carries over to live",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), Risk.LOWER, Scope.PAPER, what = "$label's trend-turn exit (paper)")

    /**
     * One paper leg of [label] sold on the trend turn ([line]: what was sold, when, at what). Its Undo cannot buy the leg back:
     * it switches the source's trend exit off, so no further leg is sold that way (paper only, no PIN).
     */
    fun trendExitSold(source: String, label: String, line: String): Change = Change(Kind.TREND_EXIT, TREND_TARGET + source, HELD, SOLD_ON_TURN,
        "the Trend watch (research R63): $line. Undo switches $label's trend exit off; the leg sold stays sold",
        Evidence(1, 0.0, AgentLessons.Confidence.STRONG, -1), Risk.LOWER, Scope.PAPER, what = "$label's trend-turn exit (paper)")
    /** The target of R64's lock on the passed paper arms ([Kind.PAPER_LOCK]). */
    const val LOCK_TARGET = "lock:passed_paper"

    /**
     * 16 Oct (Boss's choice: "All three"): R64's 30-60-100 lock (A4) switched [on] for new trades of the three passed PAPER arms, or off again
     * ([Kind.PAPER_LOCK]). It passed every R64 gate on all three (final test 1 Apr - 13 Oct 2026, already read by R51 / R52 / R57:
     * the three together 2,202 trades, +Rs 2,22,063 against +Rs 2,03,566 on the research exits); not better in every period, so
     * it is Boss's choice. Paper only, never live: no PIN either way.
     */
    fun passedLock(on: Boolean): Change = Change(Kind.PAPER_LOCK, LOCK_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your choice (16 Oct): new paper trades of R51 Donchian 20, R52 Open outside value and Solo 2.0 keep their own stop and " +
            "time exit, drop the fixed target and lock breakeven at +30%, +30% at +60%, +60% at +100% (R64 A4: passed every gate; " +
            "final test 2,202 trades, ₹2,22,063 against ₹2,03,566 - about equal, not better in every period); paper only, never live"
        else "new paper trades of the passed arms are back on their research exits",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), if (on) Risk.RAISE else Risk.LOWER, Scope.PAPER,
        what = "the 30-60-100 lock on the passed paper arms")

    /** The target of R66's L25 step on the passed paper arms' lock ([Kind.PAPER_LOCK], versioned: its own target, its own undo). */
    const val L25_TARGET = "lock:passed_paper_l25"

    /**
     * 16 Oct (Boss's choice after R65 - R69: "Select the best"): R66's L25 switched [on] for NEW trades of the three passed PAPER arms
     * that enter under the 30-60-100 lock - once the option has been +25% above the fill, its stop is at least +5% above it - or off
     * again (new trades back on the plain 30-60-100 lock). Not proven: it beat A4 in design, walk-forward and final (+Rs 8,042 /
     * +Rs 18,050 / +Rs 5,396; final 2,202 trades) but failed the random-exit check, so it is Boss's choice. Paper only: no PIN.
     */
    fun passedL25(on: Boolean): Change = Change(Kind.PAPER_LOCK, L25_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your choice (16 Oct, \"Select the best\"): new paper trades of R51 Donchian 20, R52 Open outside value and Solo 2.0 under " +
            "the 30-60-100 lock also lock +5% once the option has been +25% (R66 L25: a small improvement, not proven - final test " +
            "2,202 trades, +₹5,396 over the 30-60-100 lock; design +₹8,042); open trades keep their exits; paper only, never live"
        else "new paper trades of the passed arms are back on the plain 30-60-100 lock (no +5% step)",
        Evidence(0, 0.0, AgentLessons.Confidence.BUILDING), if (on) Risk.LOWER else Risk.RAISE, Scope.PAPER,
        what = "the +5% once +25% step on the passed paper arms' lock")

    /** The target of R73 T7's Supertrend filter on R51 Donchian 20's paper entries ([Kind.PAPER_FILTER]). */
    const val ST_TARGET = "filter:r51_donchian20_supertrend"

    /**
     * 16 Oct (Boss: "Update normal Donchian as you recommended, T7 supertrend agree"): R73 T7 switched [on] for R51 Donchian 20's
     * NEW paper breaks - taken only when Supertrend (10, 3) on the same 5-minute index bars points the same way - or off again
     * (every break taken, the plain rules). It passed every R73 gate and beat Donchian in design, walk-forward and final (final
     * 1,670 trades, +Rs 1,34,743 vs +Rs 81,845). Paper only, never live: no PIN either way.
     */
    fun passedSupertrend(on: Boolean): Change = Change(Kind.PAPER_FILTER, ST_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your ask (16 Oct, \"T7 supertrend agree\"): R51 Donchian 20 takes a paper break only when Supertrend (10, 3) on the " +
            "same 5-minute index bars agrees (R73 T7: passed every gate; final test 1,670 trades, +₹1,34,743 against Donchian's " +
            "+₹81,845; it skipped 162 losers and 111 winners); open trades are not touched; its trades are labelled apart from the " +
            "plain rules'; paper only, never live"
        else "R51 Donchian 20 is back on its plain rules: every paper break is taken",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), if (on) Risk.LOWER else Risk.RAISE, Scope.PAPER,
        what = "R51 Donchian 20's Supertrend filter (paper)")

    /** 1 Nov 2026: the target of R140's wide-day skip on R72 Breadth Donchian's paper entries ([passedWideSkip]). */
    const val WIDE_TARGET = "filter:r72_wide_day_skip"
    /** 1 Nov 2026: the target of R142's 09:25 no-progress exit on R52 Open outside value's paper trades ([passedNoProgress]). */
    const val NO_PROGRESS_TARGET = "filter:r52_no_progress_0925"

    /**
     * 1 Nov 2026 (Boss: "Make the change the arms", after R144a's fresh-year test): R140's FB-R72-A10 switched [on] for R72 Breadth
     * Donchian's NEW paper breaks - none taken on a day after a very wide day (yesterday's range at least 1.32x its 20-session
     * average) - or off again. It passed R140's gates and held in all six periods tested, two of them never seen. It only skips
     * entries, so on lowers risk. Paper only: while R72 may be copied live its breaks are taken as before and the skip is only
     * logged (live in shadow). No PIN either way.
     */
    fun passedWideSkip(on: Boolean): Change = Change(Kind.PAPER_FILTER, WIDE_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your ask (1 Nov, \"Make the change the arms\"): R72 Breadth Donchian takes no new paper break on a day after a very " +
            "wide day - yesterday's range at least 1.32x its 20-session average (R140 FB-R72-A10: it cut R72's losing days in all six " +
            "periods tested; fresh year Nov 2021 - Nov 2022, never used before: -₹3.15 lakh instead of -₹3.89 lakh, beat random " +
            "skipping at p < 0.001); open trades are not touched; while R72 may be copied live its breaks are taken as before and " +
            "the skip is only logged (live in shadow)"
        else "R72 Breadth Donchian takes its breaks after a wide day again (plain rules)",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), if (on) Risk.LOWER else Risk.RAISE, Scope.PAPER,
        what = "R72 Breadth Donchian's wide-day skip (paper)")

    /**
     * 1 Nov 2026 (Boss: "Make the change the arms"): R142's NP5-52 switched [on] for R52 Open outside value's NEW paper trades - sold
     * at 09:25 when the option has not traded 5% above the fill in its first 5 minutes - or off again. It passed R142's gates and
     * held in all six periods tested. It only sells earlier, so on lowers risk (it lowers the win rate and costs profit in good
     * months). Paper only: a trade that may be copied live keeps the plain exits and the early exit is only logged. No PIN.
     */
    fun passedNoProgress(on: Boolean): Change = Change(Kind.PAPER_FILTER, NO_PROGRESS_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your ask (1 Nov, \"Make the change the arms\"): R52 Open outside value's new paper trades are sold at 09:25 when the " +
            "option has not traded 5% above the fill in its first 5 minutes (R142 NP5-52: it cut R52's losing days in all six periods " +
            "tested; fresh year Nov 2021 - Nov 2022: -₹1.87 lakh instead of -₹2.42 lakh; it lowers the win rate and costs profit in " +
            "good months); open trades keep their exits; a trade that may be copied live keeps the plain exits (live in shadow)"
        else "R52 Open outside value's new paper trades keep their plain exits (no 09:25 exit)",
        Evidence(0, 0.0, AgentLessons.Confidence.STRONG), if (on) Risk.LOWER else Risk.RAISE, Scope.PAPER,
        what = "R52 Open outside value's 09:25 no-progress exit (paper)")

    /** 6 Nov 2026: the target of R151's R72 and R51 pickers, acting on paper and live (Boss's exception, [passedPicker]). */
    const val PICK_TARGET = "filter:r72_r51_pickers"

    /**
     * 6 Nov 2026 (Boss: "I am the owner, i want you to skip the rule, and i want live"; CLAUDE.md's fourth exception): R151's R72 and R51
     * logistic pickers switched [on] - a new R72 / R51 break scored under its arm's threshold is skipped on paper and live (kept as a
     * would-be trade) - or off again. Both failed their gates. On only skips (risk down); off adds those live trades back (risk up,
     * live scope: its Undo takes the PIN).
     */
    fun passedPicker(on: Boolean): Change = Change(Kind.PAPER_FILTER, PICK_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your ask (6 Nov, \"I am the owner, i want you to skip the rule, and i want live\"): each R72 Breadth Donchian break " +
            "R151's R72 picker scores under 0.4656, and each R51 Donchian 20 break R151's R51 picker scores under 0.4469, is skipped on " +
            "paper and live (kept as a would-be trade); a break it cannot score yet is taken. Failed gates, Boss's exception: on Apr - Oct " +
            "2026 (a second look) R72's picks won 48.9% on 652 trades and R51's 49.9% on 693 (the bar was 50%), but made ₹2.19 lakh vs " +
            "R72's ₹1.71 lakh and ₹1.59 lakh vs R51's ₹1.35 lakh, with about half the drawdown or less"
        else "R72's and R51's breaks are taken without R151's pickers (the skipped ones come back, live too)",
        Evidence(0, 0.0, AgentLessons.Confidence.WEAK), if (on) Risk.LOWER else Risk.RAISE, Scope.LIVE,
        what = "R72 and R51 pickers, paper and live (R151; failed gates, Boss's exception)")

    /** 6 Nov 2026: the target of R150 B's W20, a shadow log on R51 Donchian 20's breaks ([passedW20]). */
    const val W20_TARGET = "filter:r51_w20_shadow"

    /**
     * 6 Nov 2026 (Boss: "Do whatever you recommend", on R51): R150 B's W20 switched [on] to LABEL each of R51 Donchian 20's breaks
     * ("W20 would skip / keep"), or off again. It failed R140's gate (the arm still losing in the unseen years), so it is a log only:
     * it never skips or changes a trade, paper or live - shadow either way, no PIN.
     */
    fun passedW20(on: Boolean): Change = Change(Kind.PAPER_FILTER, W20_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your ask (6 Nov, \"Do whatever you recommend\"): each R51 Donchian 20 break is labelled \"W20 would skip\" when a " +
            "5-minute support / resistance level (3+ touches, last 20 sessions) is within 0.25% ahead, else \"would keep\", and scored by " +
            "R151's R51 picker (would take at 0.4469 or more; Apr - Oct 2026, a second look: 693 trades won 49.9%, the bar was 50%, " +
            "+₹1.59 lakh vs R51's +₹1.35 lakh on 1,670 with 40% of the drawdown); nothing is " +
            "skipped or changed, paper or live. Failed gates, so a shadow log only: in Dec 2022 - Nov 2024 W20 lost -₹2.32 lakh on 2,717 " +
            "trades vs R51's -₹4.00 lakh on 4,815 (beat random skips, p < 0.001) and cut Apr - Oct 2026's drawdown to ₹46.5k (980 trades) " +
            "from ₹81.7k (1,670), but R51 still lost " +
            "money in those years; both judged after about 100 labelled trades"
        else "R51 Donchian 20's breaks are no longer labelled by W20 (none was ever skipped)",
        Evidence(0, 0.0, AgentLessons.Confidence.WEAK), Risk.NEUTRAL_SHADOW, Scope.SHADOW,
        what = "R51 shadow log: W20 + picker (R150 B, R151 E; failed gates; a shadow log only)")

    /**
     * 15 Nov 2026: the target of the ₹500 step trail on Liquidity 15+5, R51 and R72 ([stepTrail]; no "liquidity" in it, as [TRAIL_TARGET],
     * so the paper-test freeze never holds its Undo).
     */
    const val STEP_TRAIL_TARGET = "exit:step_trail_500"

    /**
     * 15 Nov 2026, third version: the target of the breakeven at +10% (V4) that replaced the ₹500 step trail ([stepTrail]), a target of its
     * own so the update is logged once in the timeline; [STEP_TRAIL_TARGET]'s older entries still undo the same switch ([superseded]).
     */
    const val BE10_TARGET = "exit:breakeven_10"

    /**
     * 16 Nov 2026, fourth version: the target of the step lock (R51, R72) and the breakeven at +₹1,000 (Liquidity) ON TOP of the breakeven at
     * +10% ([stepLock]): its own switch under the rule's ([stepTrail]), so its Undo goes back to V4 alone, never the whole rule off.
     */
    const val STEP_LOCK_TARGET = "exit:step_lock_be1000"
    /** [stepLock]'s two states, as the timeline shows them (no word the safety filter reads as a setting: [DENY]). */
    const val V4_ONLY = "V4: breakeven at +10% alone"
    const val V5_LOCK = "V5: step lock (R51, R72) and breakeven at +1,000 (Liquidity) on top"

    /** Whether [target] is the rule's main switch, any version's entries ([STEP_TRAIL_TARGET], [BE10_TARGET]; not [STEP_LOCK_TARGET]). */
    fun isStepTrailTarget(target: String): Boolean = target == STEP_TRAIL_TARGET || target == BE10_TARGET

    /**
     * 15 Nov 2026, third version (Boss: "Switch to + picker + breakeven at +10% (V4)"; CLAUDE.md's fifth exception; it replaced the
     * morning's ₹500 step trail): the rule's main switch - every new trade of Liquidity 15+5, R51 Donchian 20 and R72 Breadth Donchian keeps
     * its arm's own stop and moves it to breakeven once the option is 10% above the fill (16 Nov: plus the fourth version's lock while
     * [stepLock] is on), on paper and live - switched [on], or off again. Failed R179's gates. On only tightens stops (risk down); off puts
     * the arms' own wider exits back (risk up, live scope: its Undo takes the PIN).
     */
    fun stepTrail(on: Boolean): Change = Change(Kind.PAPER_FILTER, BE10_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your ask (15 Nov, \"Switch to + picker + breakeven at +10% (V4)\"): each new trade of Liquidity 15+5, R51 Donchian 20 and " +
            "R72 Breadth Donchian keeps its arm's own stop; once the option is 10% above the fill the stop moves to breakeven (the fill plus " +
            "the charges), never down; R72 / R51 keep the R151 picker; paper and live; the arms' own exits stay and the first one wins. It " +
            "replaced the ₹500 step trail. Failed gates, Boss's exception: ${com.optionslab.engine.orb.StepTrail.RECORD}"
        else "Liquidity 15+5, R51 and R72's new trades are back on their own exits (no breakeven at +10%, no step lock; live too)",
        Evidence(0, 0.0, AgentLessons.Confidence.WEAK), if (on) Risk.LOWER else Risk.RAISE, Scope.LIVE,
        what = "breakeven at +10% on Liquidity, R51 and R72, paper and live (failed gates, Boss's exception)")

    /**
     * 16 Nov 2026, fourth version (Boss, after R186: "For r51/r72 use Step lock (+₹500 at +₹1,000, and so on) And for liquidity use
     * Breakeven at +₹1,000"; CLAUDE.md's fifth exception): on top of V4 - R51 / R72 lock +₹500 a lot at +₹1,000 a lot net and step it up
     * ₹500 at a time; Liquidity moves to breakeven at +₹1,000 a lot if that comes before +10% - for new trades, paper and live: [on] from
     * V4 alone to V5, or back. Failed R186's gates. On only raises stops (risk down); back to V4 takes the lock away (risk up, live scope:
     * its Undo takes the PIN). The rule's main switch ([stepTrail]) is not touched either way.
     */
    fun stepLock(on: Boolean): Change = Change(Kind.PAPER_FILTER, STEP_LOCK_TARGET, if (on) V4_ONLY else V5_LOCK, if (on) V5_LOCK else V4_ONLY,
        if (on) "your ask (16 Nov, \"For r51/r72 use Step lock (+₹500 at +₹1,000, and so on) And for liquidity use Breakeven at +₹1,000\"): " +
            "new trades of Liquidity 15+5, R51 Donchian 20 and R72 Breadth Donchian keep their own stop and the breakeven at +10% (V4), and " +
            "${com.optionslab.engine.orb.StepTrail.LOCK_RULE}; R72 / R51 keep the R151 picker. Failed gates, Boss's exception: " +
            "${com.optionslab.engine.orb.StepTrail.LOCK_RECORD}"
        else "Liquidity 15+5, R51 and R72's new trades are back on V4 alone (the breakeven at +10%; no step lock, no breakeven at +₹1,000; live too)",
        Evidence(0, 0.0, AgentLessons.Confidence.WEAK), if (on) Risk.LOWER else Risk.RAISE, Scope.LIVE,
        what = "step lock (R51, R72) and breakeven at +₹1,000 (Liquidity) on top of V4, paper and live (failed gates, Boss's exception)")

    /** 20 Nov 2026: the target of the cheaper strike when funds are short ([cheaperStrike]; no "liquidity" in it, so the freeze never holds its Undo). */
    const val CHEAPER_TARGET = "filter:cheaper_strike"

    /**
     * 20 Nov 2026 (Boss's exception: "if its says insufficient balance for any trade, then try cheaper options increment it 1 by 1"): an
     * R51 / R72 / Liquidity 15+5 live option buy the free cash cannot pay for even one lot (after the lots cut), or that Zerodha refused for
     * funds, steps 100 points further out at a time (at most three) and buys one lot of the first that fits - switched [on], or off again.
     * It ADDS live trades: on raises live risk (the PIN, and so its Undo of an off); off lowers it (one tap, and the Undo of an on).
     */
    fun cheaperStrike(on: Boolean): Change = Change(Kind.PAPER_FILTER, CHEAPER_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your ask (20 Nov, \"if its says insufficient balance for any trade, then try cheaper options increment it 1 by 1\"): an R51, R72 " +
            "or Liquidity 15+5 live option buy the free cash cannot pay for even one lot (after the lots cut), or that Zerodha refused for funds, " +
            "steps 100 points further out (NIFTY 25000 PE -> 24900 -> 24800 -> 24700; a call higher; same expiry), at most three, and buys one lot of the first that fits, " +
            "through every live gate again. Boss's exception: live at once, not shadow first"
        else "an R51, R72 or Liquidity live buy the cash cannot pay for is no longer moved to a cheaper strike (it goes, or is skipped, as before)",
        Evidence(0, 0.0, AgentLessons.Confidence.WEAK), if (on) Risk.RAISE else Risk.LOWER, Scope.LIVE,
        what = "cheaper strike when funds are short, live (R51, R72, Liquidity; Boss's exception, 20 Nov)")

    /** 1 Dec 2026: the target of the R52 step-lock exit ([r52StepLock]). */
    const val R52_STEP_LOCK_TARGET = "filter:r52_step_lock"

    /**
     * 1 Dec 2026 (Boss's exception, failed gates: "make it only 1 lot, and capital as 50k"): R52 Open outside value's new trades, paper and
     * live, take 1 lot with a -30% stop and R207's step lock (+Rs 500 a lot once +Rs 1,000 a lot gross, then up Rs 500 a step), no target, out
     * after 90 minutes - switched [on], or off again. It can hold live trades longer than R52's own exits: on raises live risk (the PIN, and
     * so its Undo of an off); off lowers it (one tap, and the Undo of an on).
     */
    fun r52StepLock(on: Boolean): Change = Change(Kind.PAPER_FILTER, R52_STEP_LOCK_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your choice (1 Dec, \"make it only 1 lot, and capital as 50k\"): ${com.optionslab.engine.orb.R52StepLock.RULE}. Failed gates, " +
            "Boss's exception: ${com.optionslab.engine.orb.R52StepLock.RECORD}"
        else "R52 Open outside value's new trades keep its own exits (paper and live)",
        Evidence(0, 0.0, AgentLessons.Confidence.WEAK), if (on) Risk.RAISE else Risk.LOWER, Scope.LIVE,
        what = "R52 step-lock exit, paper and live (failed gates, Boss's exception, 1 Dec)")

    /** 1 Dec 2026: the target of R51 V3, step lock 45 + breadth gate ([r51V3]). */
    const val R51_V3_TARGET = "filter:r51_v3"

    /**
     * 1 Dec 2026 (Boss's exception, failed gates: "Live, owner exception"): R51 Donchian 20's new breaks, paper and live, are taken only when
     * 4 of the 5 indices broke the same way in the last 3 bars, and buy 1 lot with a -30% stop and R207's step lock (+Rs 500 a lot once
     * +Rs 1,000 a lot gross, then up Rs 500 a step), no target, out after 45 minutes - switched [on], or off again. The gate only skips, but
     * the exit holds live trades with a wider stop and longer than R51's own: on raises live risk (the PIN, and so its Undo of an off); off
     * lowers it (one tap, and the Undo of an on).
     */
    fun r51V3(on: Boolean): Change = Change(Kind.PAPER_FILTER, R51_V3_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your choice (1 Dec, \"Live, owner exception\"): ${com.optionslab.engine.orb.R51V3.RULE}. Failed gates, Boss's exception: " +
            com.optionslab.engine.orb.R51V3.RECORD
        else "R51 Donchian 20's new breaks keep its own entries and exits (paper and live)",
        Evidence(0, 0.0, AgentLessons.Confidence.WEAK), if (on) Risk.RAISE else Risk.LOWER, Scope.LIVE,
        what = "R51 V3: step lock 45 + breadth gate, paper and live (failed gates, Boss's exception, 1 Dec)")

    /** 1 Dec 2026: the target of the R72 combo, lock 1500/1000 90 + 5-min move gate + 2/1 lots ([r72Combo]). */
    const val R72_COMBO_TARGET = "filter:r72_combo"

    /** 1 Dec 2026: the target of Liquidity K75, lock 750/250 + options-data gate + score skip, 1 lot ([liqK75]). */
    const val LIQ_K75_TARGET = "filter:liq_k75"

    /**
     * 1 Dec 2026 (Boss's exception, failed gates: "Highest win rate, 1 lot use this"): Liquidity 15+5's new signals, every book, paper and
     * live, are refused when R213's options-data gate (fk_semi30 under 0.8128) or its score skip (under 0.3712) refuses them; those taken buy
     * 1 lot with only a -80% disaster stop and R207's step lock (+Rs 500 a lot once +Rs 750 a lot gross, then up Rs 250 a step), no target, out
     * after 30 minutes - switched [on], or off again. The gate and skip only refuse, but the exit adds live risk (no rule stop): on raises it
     * (the PIN, and so its Undo of an off); off lowers it (one tap, and the Undo of an on).
     */
    fun liqK75(on: Boolean): Change = Change(Kind.PAPER_FILTER, LIQ_K75_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your choice (1 Dec, \"Highest win rate, 1 lot use this\"): ${com.optionslab.engine.orb.LiqK75.RULE}. Failed gates, Boss's " +
            "exception: " + com.optionslab.engine.orb.LiqK75.RECORD
        else "Liquidity 15+5's new signals keep its own entries, lots and exits (paper and live)",
        Evidence(0, 0.0, AgentLessons.Confidence.WEAK), if (on) Risk.RAISE else Risk.LOWER, Scope.LIVE,
        what = "Liquidity K75: lock 750/250 + options-data gate + score skip, 1 lot, paper and live (failed gates, Boss's exception, 1 Dec)")

    /**
     * 1 Dec 2026 (Boss's exception, failed gates: "Live, owner exception, 2/1 lots"): R72 Breadth Donchian's new breaks, paper and live, are
     * refused when the index moved under 0.102% its way in the 5 minutes before, live copies buy 2 lots (1 when R211's sizing model scores the
     * break under its cut; never more than the lots setting), with only a -80% disaster stop and R207's step lock (+Rs 500 a lot once +Rs 1,500
     * a lot gross, then up Rs 1,000 a step), no target, out after 90 minutes - switched [on], or off again. The gate only skips, but the
     * sizing and the exit add live risk: on raises it (the PIN, and so its Undo of an off); off lowers it (one tap, and the Undo of an on).
     */
    fun r72Combo(on: Boolean): Change = Change(Kind.PAPER_FILTER, R72_COMBO_TARGET, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your choice (1 Dec, \"Live, owner exception, 2/1 lots\"): ${com.optionslab.engine.orb.R72Combo.RULE}. Failed gates, Boss's " +
            "exception: " + com.optionslab.engine.orb.R72Combo.RECORD
        else "R72 Breadth Donchian's new breaks keep its own entries, size and exits (paper and live)",
        Evidence(0, 0.0, AgentLessons.Confidence.WEAK), if (on) Risk.RAISE else Risk.LOWER, Scope.LIVE,
        what = "R72 combo: lock 1500/1000 90 + 5-min move gate + 2/1 lots, paper and live (failed gates, Boss's exception, 1 Dec)")

    /** 19 Nov 2026: whether [target] is one of the four automatic stops' switches on R51, R72 and Liquidity ([ArmAutoStops.Rule]). */
    fun isAutoStopTarget(target: String): Boolean = ArmAutoStops.Rule.ofTarget(target) != null

    /**
     * 19 Nov 2026 (Boss: "i want it to run until i stop them"; he chose all four, each a switch turned off by PIN): [rule] switched [on]
     * or off for R51, R72 and Liquidity 15+5. [reason]: what to show (the one-time change lists what the rule still holds stopped). Live
     * scope, as each stops live trades too: on lowers risk (one tap, no PIN); off - and the Undo of an on - takes the PIN. No "liquidity"
     * in the targets, so the paper-test freeze never holds their Undo.
     */
    fun armAutoStop(rule: ArmAutoStops.Rule, on: Boolean, reason: String): Change = Change(Kind.PAPER_FILTER, rule.target,
        if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF, reason, Evidence(0, 0.0, AgentLessons.Confidence.WEAK),
        if (on) Risk.LOWER else Risk.RAISE, Scope.LIVE, what = rule.switch)

    /** The target of the same-direction cap on the automatic paper entries ([Kind.PAPER_FILTER], [SameDirectionCap]). */
    const val SAME_DIR_TARGET = "filter:same_direction_cap"

    /** 20 Oct, enhancement round 1: the target of Liquidity's no-twin rule on paper ([liqNoTwin]; no "liquidity" in it, so the freeze never holds its Undo). */
    const val NO_TWIN_TARGET = "filter:liq_no_twin"

    /**
     * 20 Oct, enhancement round 1 (idea 3, [LiquidityTwin]; the 19 Oct triple stop): Liquidity's no-twin rule switched [on] for its
     * PAPER books - a book's entry on an option another Liquidity book already holds becomes a would-be trade - or off again. It
     * only skips entries, so on lowers risk. Paper only (live in shadow, logged only); no PIN either way.
     */
    fun liqNoTwin(on: Boolean): Change = Change(Kind.PAPER_FILTER, NO_TWIN_TARGET,
        if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "the 20 Oct update (19 Oct: both Liquidity BANKNIFTY books held the same put and were stopped together): a Liquidity " +
            "paper entry on an option another Liquidity book already holds becomes a would-be trade, counted apart from the plain-rules " +
            "record; live only logs what it would skip"
        else "Liquidity's no-twin rule is off for paper: both books may buy the same option again",
        Evidence(0, 0.0, AgentLessons.Confidence.BUILDING), if (on) Risk.LOWER else Risk.RAISE, Scope.PAPER,
        what = "Liquidity's no-twin rule (paper)")

    /**
     * 19 Oct (Boss: "Resolve the issues", after about 11 index puts on one 09:30 move lost Rs 18,121 on paper): the same-direction
     * cap switched [on] for the automatic PAPER entries - at most [max] automatic open index options betting the same way, across
     * all arms; a later one is refused and kept as a would-be entry - or off again. It only refuses entries, so on lowers risk.
     * Paper only: live stays in shadow (logged only) behind its own switch, off by default. No PIN either way.
     */
    fun sameDirCap(on: Boolean, max: Int = SameDirectionCap.DEFAULT_MAX): Change = Change(Kind.PAPER_FILTER, SAME_DIR_TARGET,
        if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your ask (19 Oct, \"Resolve the issues\"): at most $max automatic paper option positions betting the same way on the " +
            "index options, across all arms; a later entry is refused and kept as a would-be entry (Liquidity's counted apart); exits " +
            "and your own orders are never capped; live only logs what it would refuse"
        else "the same-direction cap is off for paper: automatic entries are no longer refused by it",
        Evidence(0, 0.0, AgentLessons.Confidence.BUILDING), if (on) Risk.LOWER else Risk.RAISE, Scope.PAPER,
        what = "the same-direction cap on automatic paper entries")

    /** 28 Oct: the target of Boss's win-rate rule for automatic ideas ([Kind.IDEA_RULE]). */
    const val IDEA_RULE_TARGET = "rule:idea_winrate"

    /**
     * 28 Oct (Boss: "Dont create a pine script or stratergies automatically, until 65% + winrate is found"): the win-rate rule for
     * automatic ideas ([IdeaWinRate]) switched [on] at [minPct], or off (the behaviour before 28 Oct). It only holds ideas back
     * (on lowers risk); things Boss makes or switches on by hand and the arms already running are not touched.
     */
    fun ideaRule(on: Boolean, minPct: Double = IdeaWinRate.DEFAULT_PCT): Change = Change(Kind.IDEA_RULE, IDEA_RULE_TARGET,
        if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your rule (28 Oct, \"Dont create a pine script or stratergies automatically, until 65% + winrate is found\"): a forge " +
            "proposal, a strategy lab variant, a shadow re-arm or a Pine script of Jarvis's is made only with a win rate of at least " +
            "${IdeaWinRate.pct(minPct)} out of sample, after charges and slippage, with enough trades and a profit - on top of every gate " +
            "it already has; below it the idea is kept as a note. Your own scripts and switches, and the arms already running, are not touched"
        else "automatic ideas are judged by their own gates only again (no win-rate check)",
        Evidence(0, 0.0, AgentLessons.Confidence.BUILDING), if (on) Risk.LOWER else Risk.RAISE, Scope.PAPER,
        what = "Automatic ideas: minimum win rate")

    /**
     * 28 Oct: [creator]'s idea [id] ([name]) held by the win-rate rule ([IdeaWinRate.held]'s [words]): a note only, recorded
     * SKIPPED - nothing was created, armed or traded.
     */
    fun ideaHeld(creator: IdeaWinRate.Creator, id: String, name: String, words: String): Change = Change(Kind.IDEA_HELD,
        "idea:${creator.name.lowercase(Locale.ENGLISH)}:${id.lowercase(Locale.ENGLISH).replace(Regex("[^a-z0-9._-]+"), "_").take(80)}",
        "would be made", HELD_NOTE, words, Evidence(0, 0.0, AgentLessons.Confidence.BUILDING), Risk.LOWER, Scope.PAPER,
        what = "${creator.words} ${name.take(120)}")

    /** A held idea's "to". */
    const val HELD_NOTE = "held as a note"

    /** 28 Oct: the target of the paper entries priced on the live book when an option has no last price ([paperBookPrice]). */
    const val BOOK_PRICE_TARGET = "filter:paper_book_price"

    /**
     * 28 Oct (Boss: "Yes fix finnifty"): automatic and manual PAPER entries on an option with a live bid and ask but no last price
     * ([BookPrice]: FINNIFTY23NOV2624250PE / CE were "not bought: no fresh price") fill at the ask, as a buyer pays it, when the book
     * is sane - switched [on], or off again (such entries refused, as before). It adds paper entries, so on raises paper risk. Paper
     * only: such a fill is never mirrored live. No PIN either way. Exits and marks always read the bid (never weakened).
     */
    fun paperBookPrice(on: Boolean): Change = Change(Kind.PAPER_FILTER, BOOK_PRICE_TARGET,
        if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF,
        if (on) "your ask (28 Oct, \"Yes fix finnifty\"): a paper entry on an option with a live bid and ask but no last price (an " +
            "untraded FINNIFTY strike) fills at the ask when the spread is sane (h14's 0.5% cap, or one tick); a wide or one-sided " +
            "book is refused with the reason; such a fill is never mirrored live"
        else "paper entries on an option with no last price are refused again (no fresh price); exits still read its bid",
        Evidence(0, 0.0, AgentLessons.Confidence.BUILDING), if (on) Risk.RAISE else Risk.LOWER, Scope.PAPER,
        what = "paper entries priced on the live book (no last price)")

    // ---- 25 Oct (Boss: "Do whatever you think better for application", on the app audit's open decisions) ----------------
    // Each new PAPER rule is logged once as Boss's decision (kept), shown in the timeline, and undone in one tap. None has
    // "liquidity" in its target, so the Liquidity paper-test freeze never holds its Undo. Paper only: live stays in shadow.

    /** The account stop rule's paper copy (-Rs 40,000 from the best, -Rs 13,000 a month; [BossRisk], R6). */
    const val ACCOUNT_STOP_PAPER_TARGET = "filter:account_stop_paper"
    /** The weekly loss stop on paper (Rs 20,000 a week; R7). */
    const val WEEKLY_STOP_PAPER_TARGET = "filter:weekly_stop_paper"
    /** The 2% per-trade risk cap on paper (R1). */
    const val RISK_CAP_PAPER_TARGET = "filter:risk_cap_paper"
    /** Opposite bets between arms on the same index refused on paper (R5). */
    const val OPPOSITE_PAPER_TARGET = "filter:opposite_bets_paper"
    /** Research h14's capped marketable limit on Liquidity's paper entries (E1). */
    const val CAPPED_LIMIT_PAPER_TARGET = "filter:liq_capped_limit_paper"
    /** Liquidity's paper books skip their index's own expiry day (the research rule; the arms audit). */
    const val EXPIRY_SKIP_PAPER_TARGET = "filter:liq_expiry_skip_paper"
    /** The Hero Rs 1,000 ticket's trail from the fill (R55's recommended cell; the arms audit). */
    const val TICKET_TRAIL_TARGET = "filter:ticket_trail_from_fill"

    /**
     * The risk limits whose switch-off LOOSENS a limit: their Undo asks the app PIN, as loosening the paper loss limit does
     * (CLAUDE.md: no bypass of the guard; Boss, 25 Oct: loosening any new limit asks the PIN).
     */
    val PIN_TO_LOOSEN: Set<String> = setOf(ACCOUNT_STOP_PAPER_TARGET, WEEKLY_STOP_PAPER_TARGET, RISK_CAP_PAPER_TARGET, OPPOSITE_PAPER_TARGET)

    /** All of 25 Oct's paper rules. */
    val BOSS_PAPER_RULES: List<String> = listOf(ACCOUNT_STOP_PAPER_TARGET, WEEKLY_STOP_PAPER_TARGET, RISK_CAP_PAPER_TARGET,
        OPPOSITE_PAPER_TARGET, CAPPED_LIMIT_PAPER_TARGET, EXPIRY_SKIP_PAPER_TARGET, TICKET_TRAIL_TARGET)

    /** Does undoing [c] loosen one of 25 Oct's paper risk limits (so it takes the PIN)? */
    fun undoLoosensLimit(c: Change): Boolean = c.kind == Kind.PAPER_FILTER && c.target in PIN_TO_LOOSEN && c.to == ON

    /**
     * 25 Oct: one of the new paper rules ([target], one of [BOSS_PAPER_RULES]) switched [on] or off, for the change timeline; null
     * for any other target. Each only skips, sizes down or exits sooner on paper, so on lowers risk and off takes that away.
     */
    fun bossPaperRule(target: String, on: Boolean, weeklyLimit: Double = BossRisk.PAPER_WEEKLY_DEFAULT): Change? {
        val (onWords, offWords, what) = when (target) {
            ACCOUNT_STOP_PAPER_TARGET -> Triple(
                "your decision on the app audit (25 Oct, R6): the account stop rule's paper copy - once the paper account is -Rs 40,000 " +
                    "from its best or -Rs 13,000 in a calendar month, the bots open no new paper position and say why; open positions keep " +
                    "their exits; live stays in shadow (logged only, its own switch off)",
                "the account stop rule's paper copy is off: paper entries are no longer stopped by it",
                "the account stop rule on paper")
            WEEKLY_STOP_PAPER_TARGET -> Triple(
                "your decision on the app audit (25 Oct, R7): once the paper week (Monday to Sunday) is down ${BossRisk.rs(weeklyLimit)}, the " +
                    "bots open no new paper position for the rest of the week; open positions keep their exits; loosening it takes your PIN; " +
                    "live stays in shadow",
                "the weekly loss stop is off for paper",
                "the weekly loss stop on paper")
            RISK_CAP_PAPER_TARGET -> Triple(
                "your decision on the app audit (25 Oct, R1, Aziz's 2%): a paper entry whose risk to its stop is over 2% of the account " +
                    "is sized down to the lots that fit, or skipped when one lot is over it (logged, kept as a would-be entry); never sized " +
                    "up; live stays in shadow",
                "the 2% risk cap is off for paper",
                "the 2% per-trade risk cap on paper")
            OPPOSITE_PAPER_TARGET -> Triple(
                "your decision on the app audit (25 Oct, R5; 23 Oct's R52 call against Solo 2.0's put): a later arm's paper entry that " +
                    "bets the other way on an index another arm already holds is skipped (logged, kept as a would-be entry); live stays in shadow",
                "opposite bets between arms are allowed again on paper",
                "opposite bets between arms (paper)")
            CAPPED_LIMIT_PAPER_TARGET -> Triple(
                "your decision on the app audit (25 Oct, E1; research h14 passed every gate): Liquidity's paper entries buy with a limit " +
                    "0.5% over the signal's price, worked 3 minutes and never moved; unfilled by then, the entry is let go (logged); its " +
                    "trades are labelled apart from the plain-rules record; live stays in shadow",
                "Liquidity's paper entries are plain market orders again",
                "h14's capped limit on Liquidity's paper entries")
            EXPIRY_SKIP_PAPER_TARGET -> Triple(
                "your decision on the arms audit (25 Oct): Liquidity's paper books skip their index's own expiry day, as every study they " +
                    "rest on did (research/liquidity_break.py), so the 26 Oct comparison is like for like; open positions keep their exits",
                "Liquidity's paper books trade their index's expiry day again",
                "Liquidity's expiry-day skip (paper)")
            TICKET_TRAIL_TARGET -> Triple(
                com.optionslab.engine.orb.HeroTicketRules.TRAIL_FILL_REASON,
                "the Hero ₹1,000 ticket's trail starts after 2× again (new tickets)",
                "the Hero ₹1,000 ticket's trail from the fill (paper)")
            else -> return null
        }
        return Change(Kind.PAPER_FILTER, target, if (on) SWITCHED_OFF else ON, if (on) ON else SWITCHED_OFF, if (on) onWords else offWords,
            Evidence(0, 0.0, AgentLessons.Confidence.STRONG), if (on) Risk.LOWER else Risk.RAISE, Scope.PAPER, what = what)
    }

    /** The change that undoes [c] (from and to swapped; its risk worked out afresh). */
    fun inverse(c: Change, reason: String): Change {
        val back = c.copy(from = c.to, to = c.from, reason = reason, risk = Risk.NEUTRAL_SHADOW, revert = true)
        return back.copy(risk = riskOf(back))
    }

    /**
     * Does undoing [c] raise live risk (and so need Boss's PIN)? 22 Nov 2026 (B6 review): a side's day stop ([Kind.DAY_STOP]) is decided by
     * the app as Boss's own start does it - with a PIN set an Undo that starts a side asks it, with none set there is no PIN step (one could
     * never be passed): never here.
     */
    fun undoNeedsPin(c: Change): Boolean = c.kind != Kind.DAY_STOP && c.scope == Scope.LIVE && riskOf(inverse(c, "")) == Risk.RAISE

    // ---- evidence from records -------------------------------------------------------------------------------------------------

    /** A stream of outcomes (oldest first) judged as [AgentLessons] judges a lesson: strong at 30+ with 2 of 3 time splits agreeing. */
    fun evidenceOf(values: List<Double>): Evidence {
        val n = values.size
        if (n == 0) return Evidence(0, 0.0, AgentLessons.Confidence.WEAK, 0)
        val sum = values.sum()
        val sign = sgn(sum)
        val k = AgentLessons.SPLITS
        val splits = if (n < k) emptyList() else (0 until k).map { i -> sgn(values.subList(i * n / k, (i + 1) * n / k).sum()) }
        val agree = splits.count { it == sign && it != 0 }
        val conf = when {
            n >= AgentLessons.STRONG_N && sign != 0 && agree >= AgentLessons.AGREE -> AgentLessons.Confidence.STRONG
            n >= AgentLessons.BUILDING_N -> AgentLessons.Confidence.BUILDING
            else -> AgentLessons.Confidence.WEAK
        }
        return Evidence(n, sum, conf, sign)
    }

    fun evidenceOf(l: AgentLessons.Lesson): Evidence = AgentLessons.evidence(l).let { Evidence(it.n, it.rs, l.confidence, l.sign) }

    private fun sgn(x: Double) = if (x > 1e-9) 1 else if (x < -1e-9) -1 else 0

    // ---- what the evidence points to ------------------------------------------------------------------------------------------

    /** What the agents kept, as the app reads it. */
    data class Inputs(
        val day: LocalDate,
        val lessons: List<AgentLessons.Lesson> = emptyList(),
        /** The trade manager's records (paper and live). */
        val records: List<TradeManager.Record> = emptyList(),
        val policy: TradeManager.Policy = TradeManager.Policy(),
        /** Per family, the specialists muted in the self-tuned book (shadow and paper) and in the frozen one (live), id to why. */
        val mutedPaper: Map<String, Map<String, String>> = emptyMap(),
        val mutedLive: Map<String, Map<String, String>> = emptyMap(),
        val drift: List<DriftReview.Review> = emptyList(),
        val parked: Set<String> = emptySet(),
        val paused: Set<String> = emptySet(),
        /** The order flow's settings that are not the default (key to mode and threshold). */
        val flow: Map<String, FlowShadow.Setting> = emptyMap(),
        /** The learned knob values now (absent: the default). */
        val knobs: Map<String, Double> = emptyMap(),
        /** Targets Autopilot itself paused, parked or muted (only those it may resume by itself on paper). */
        val ownPaused: Set<String> = emptySet(),
    )

    private fun live(l: AgentLessons.Lesson) = l.status != AgentLessons.Status.RETIRED && l.confidence != AgentLessons.Confidence.WEAK

    /** Every change the evidence points to now (not yet classified or capped), in a fixed order. */
    fun candidates(i: Inputs): List<Change> {
        val out = ArrayList<Change>()
        val byId = i.lessons.filter { live(it) }.associateBy { it.id }
        // 1. The specialists: mute on a negative record (live where the manager acts on live trades), un-mute on a positive one.
        for (l in byId.values.sortedBy { it.id }) {
            if (!l.id.startsWith("spec:")) continue
            val parts = l.id.split(':'); if (parts.size != 3) continue
            val fam = parts[1]; val id = parts[2]
            if (id !in ManagerTeam.IDS || TradeManager.familyOf(fam) == null) continue
            val ev = evidenceOf(l)
            val liveActs = i.policy.mode(fam, TradeManager.Account.LIVE) == TradeManager.Mode.ACT
            val paperActs = i.policy.mode(fam, TradeManager.Account.PAPER) == TradeManager.Mode.ACT
            val name = "the ${ManagerTeam.nameOf(id)} specialist on ${TradeManager.familyName(fam)}"
            val target = "spec:$fam:$id"
            if (l.sign < 0) {
                val scope = if (liveActs) Scope.LIVE else if (paperActs) Scope.PAPER else Scope.SHADOW
                val already = if (liveActs) i.mutedLive[fam]?.containsKey(id) == true else i.mutedPaper[fam]?.containsKey(id) == true
                if (!already) out += Change(Kind.SPECIALIST_MUTE, target, COUNTS, MUTED,
                    "$name hurt its exits against the original rules: ${ev.words()}", ev, Risk.LOWER, scope, l.id, expect = -1, effect = -1,
                    what = "$name (${scope.words})")
            } else if (l.sign > 0) {
                val m = if (liveActs) i.mutedLive[fam] else i.mutedPaper[fam]
                val why = m?.get(id)
                // Only a mute that was not Boss's own (his hand stays his).
                if (why != null && !why.startsWith("muted by you")) {
                    val scope = if (liveActs) Scope.LIVE else if (paperActs) Scope.PAPER else Scope.SHADOW
                    out += Change(Kind.SPECIALIST_MUTE, target, MUTED, COUNTS, "$name now helps its exits: ${ev.words()}", ev,
                        Risk.RAISE, scope, l.id, expect = 1, effect = 1, what = "$name (${scope.words})")
                }
            }
        }
        // 2. The trade manager per strategy, paper and live apart, from its own record against the original rules.
        for (f in TradeManager.FAMILIES) {
            for (acct in TradeManager.Account.entries) {
                val xs = i.records.filter { it.trade.family == f.key && it.trade.account == acct }
                    .mapNotNull { r -> r.vsOriginal?.let { v -> (r.actual?.atMs ?: r.trade.entryMs) to v } }.sortedBy { it.first }.map { it.second }
                if (xs.isEmpty()) continue
                val ev = evidenceOf(xs)
                val mode = i.policy.mode(f.key, acct)
                val isLive = acct == TradeManager.Account.LIVE
                val scope = if (isLive) Scope.LIVE else Scope.PAPER
                val target = "mgr:${f.key}:${acct.name.lowercase(Locale.ENGLISH)}"
                val who = "the trade manager on ${f.name} (${scope.words})"
                if (mode == TradeManager.Mode.ACT && ev.sign < 0)
                    out += Change(Kind.MANAGER_MODE, target, TradeManager.Mode.ACT.name, TradeManager.Mode.SHADOW.name,
                        "$who did worse than the original rules: ${ev.words()}; back to recording only (the original exits are always safe)",
                        ev, Risk.LOWER, scope, "mgr:${f.key}", expect = -1, effect = -1, what = who)
                else if (mode == TradeManager.Mode.SHADOW && ev.sign > 0 && f.canAct && (!isLive || (f.canActLive && !f.paperOnly)))
                    out += Change(Kind.MANAGER_MODE, target, TradeManager.Mode.SHADOW.name, TradeManager.Mode.ACT.name,
                        "$who would have done better than the original rules: ${ev.words()}", ev, Risk.RAISE, scope, "mgr:${f.key}",
                        expect = 1, effect = 1, what = who)
            }
        }
        // 3. The self-review: a broken live strategy parks (its review is calibrated: drifting counts as strong); a broken paper one pauses.
        for (r in i.drift) {
            if (r.verdict != DriftReview.Verdict.DRIFTING) continue
            val ev = Evidence(r.trades, r.windows.lastOrNull()?.let { it.mean * it.m } ?: 0.0, AgentLessons.Confidence.STRONG, -1)
            if (r.live && r.key !in i.parked)
                out += Change(Kind.LIVE_ENTRIES, "live:${r.key}", LIVE, PARKED, "${r.name} is drifting from its backtest: ${r.reasons.joinToString("; ")}",
                    ev, Risk.LOWER, Scope.LIVE, "drift:${r.key}:live", expect = -1, effect = -1, what = "${r.name}'s new live entries")
            if (!r.live && r.key !in i.paused)
                out += Change(Kind.PAPER_ENTRIES, "paper:${r.key}", ON, PAUSED, "${r.name} is drifting from its backtest on paper: ${r.reasons.joinToString("; ")}",
                    ev, Risk.LOWER, Scope.PAPER, "drift:${r.key}:paper", expect = -1, effect = -1, what = "${r.name}'s new paper entries")
        }
        // 4. The paper arms (MCX, VIX, Night) by their own trades: pause a losing one, resume one Autopilot paused when it turns.
        for (l in byId.values.sortedBy { it.id }) {
            if (!l.id.startsWith("strat:")) continue
            val key = paperArmOf(l.name) ?: continue
            val ev = evidenceOf(l)
            val target = "paper:$key"
            if (l.sign < 0 && key !in i.paused)
                out += Change(Kind.PAPER_ENTRIES, target, ON, PAUSED, "${l.name} loses money on paper: ${ev.words()}", ev, Risk.LOWER, Scope.PAPER,
                    l.id, expect = -1, effect = -1, what = "${l.name}'s new paper entries")
            else if (l.sign > 0 && key in i.paused && target in i.ownPaused)
                out += Change(Kind.PAPER_ENTRIES, target, PAUSED, ON, "${l.name} makes money on paper again: ${ev.words()}", ev, Risk.RAISE, Scope.PAPER,
                    l.id, expect = 1, effect = 1, what = "${l.name}'s new paper entries")
        }
        // 5. The order flow: in SHADOW its CONFIRM threshold moves 5 toward what the shadow log says (stricter when trades against
        // the flow lose, looser when they make money). A paper-only strategy under CONFIRM that skips winners goes back to SHADOW.
        for (s in FlowShadow.STRATEGIES) {
            val setting = i.flow[s.key] ?: FlowShadow.Setting(FlowShadow.DEFAULT)
            val l = byId["flow:${AgentLessons.norm(s.key)}:against"] ?: continue
            val ev = evidenceOf(l)
            when (setting.mode) {
                OrderFlow.Mode.SHADOW -> {
                    val next = (setting.threshold + (if (l.sign < 0) FLOW_STEP else -FLOW_STEP)).coerceIn(OrderFlow.MIN_THRESHOLD, OrderFlow.MAX_THRESHOLD)
                    if (l.sign != 0 && next != setting.threshold)
                        out += Change(Kind.FLOW_THRESHOLD, "flow:${s.key}", setting.threshold.toString(), next.toString(),
                            "${s.label} trades taken against the order flow ${if (l.sign < 0) "lose" else "make"} money: ${ev.words()}",
                            ev, Risk.NEUTRAL_SHADOW, Scope.SHADOW, l.id, expect = l.sign, effect = 0,
                            lo = OrderFlow.MIN_THRESHOLD.toDouble(), hi = OrderFlow.MAX_THRESHOLD.toDouble(), what = "${s.label}'s order flow threshold (shadow)")
                }
                OrderFlow.Mode.CONFIRM -> if (l.sign > 0)
                    out += Change(Kind.FLOW_MODE, "flow:${s.key}", OrderFlow.Mode.CONFIRM.name, OrderFlow.Mode.SHADOW.name,
                        "${s.label}: the entries the order flow would skip make money: ${ev.words()}", ev, Risk.RAISE,
                        if (s.liveCapable) Scope.LIVE else Scope.PAPER, l.id, expect = 1, effect = 1, what = "${s.label}'s order flow")
                OrderFlow.Mode.OFF -> {}
            }
        }
        // 6. The knobs (trap guard, wake, self-healing, brain, self-review), each from its own lessons.
        fun knobStep(k: Knob, dir: Int, ev: Evidence, lessonId: String?, why: String) {
            if (dir == 0) return
            val cur = i.knobs[k.key] ?: k.default
            val next = round4((cur + dir * k.step).coerceIn(k.min, k.max))
            if (abs(next - cur) < 1e-9) return
            if (k.stricterOnly && k.stricter * (next - cur) < 0) return
            val risk = if (k.scope == Scope.SHADOW) Risk.NEUTRAL_SHADOW else if (k.stricter * (next - cur) > 0) Risk.LOWER else Risk.RAISE
            out += Change(k.kind, "knob:${k.key}", fmt(cur), fmt(next), "$why: ${ev.words()}", ev, risk, k.scope, lessonId,
                expect = ev.sign, effect = 0, lo = k.min, hi = k.max, what = k.words)
        }
        fun knobStepL(k: Knob, dir: Int, l: AgentLessons.Lesson, why: String) = knobStep(k, dir, evidenceOf(l), l.id, why)
        val trapKnob = mapOf("stop_hunt" to "trap.lockout_sec", "failed_break" to "trap.lockout_sec", "pull_bid" to "trap.pull_drop", "pull_ask" to "trap.pull_drop",
            "absorption_buy" to "trap.absorb_x", "absorption_sell" to "trap.absorb_x", "exhaustion_buy" to "trap.absorb_x", "exhaustion_sell" to "trap.absorb_x")
        val trapsSeen = HashSet<String>()
        for (l in byId.values.sortedByDescending { AgentLessons.evidence(it).n }) {
            if (!l.id.startsWith("trap:")) continue
            val kk = trapKnob[l.id.removePrefix("trap:")] ?: continue
            if (!trapsSeen.add(kk)) continue
            val k = knob(kk) ?: continue
            // Trades taken with the flag up lose: the flag is right - stricter; they make money: looser.
            knobStepL(k, if (l.sign < 0) k.stricter else -k.stricter, l, "${l.name} ${if (l.sign < 0) "lose" else "make"} money")
        }
        byId["health:stream"]?.let { l -> knob("wake.net_flat_sec")?.let { k ->
            val cur = i.knobs[k.key] ?: k.default
            // Feed trouble often: the safety net checks more often; reliable: back toward its default.
            val dir = if (l.sign < 0) -1 else if (cur < k.default) 1 else 0
            knobStepL(k, dir, l, "the live price stream ${if (l.sign < 0) "has had trouble often" else "has been reliable"}")
        } }
        for ((dep, kk) in listOf("relay" to "heal.relay_open_ms")) {
            val l = byId["health:$dep"] ?: continue
            val k = knob(kk) ?: continue
            val cur = i.knobs[k.key] ?: k.default
            val dir = if (l.sign < 0) 1 else if (cur > k.default) -1 else 0
            knobStepL(k, dir, l, "${l.name} ${if (l.sign < 0) "has had trouble often: retries wait longer" else "has been reliable"}")
        }
        val pauseL = byId.values.filter { it.id.startsWith("pause:") }.maxByOrNull { AgentLessons.evidence(it).n }
        if (pauseL != null) knob("brain.busy_z")?.let { k ->
            // Entries during a would-be pause lose: the brain should call "busy" sooner (lower z); they make money: later.
            knobStepL(k, if (pauseL.sign < 0) -1 else 1, pauseL, "${pauseL.name} ${if (pauseL.sign < 0) "lose" else "make"} money")
        }
        // The self-review made stricter when a strategy it calls on track has lost money a trade over 30 or more trades.
        for (r in i.drift) {
            if (r.verdict != DriftReview.Verdict.ON_TRACK || r.expectation.lottery) continue
            val w = r.windows.lastOrNull() ?: continue
            if (w.m < AgentLessons.STRONG_N || w.mean >= 0 || r.expectation.mean <= 0) continue
            val ev = Evidence(w.m, w.mean * w.m, AgentLessons.Confidence.STRONG, -1)
            knob("drift.z_crit")?.let { k -> knobStep(k, -1, ev, "drift:${r.key}:${r.venue}",
                "${r.name} (${r.venue}) lost ${AgentLessons.rs(w.mean)} a trade over ${w.m} trades while its review said on track") }
            break
        }
        return out
    }

    private fun round4(x: Double) = Math.round(x * 10_000) / 10_000.0
    fun fmt(x: Double): String = if (abs(x - Math.rint(x)) < 1e-9) Math.rint(x).toLong().toString() else String.format(Locale.ENGLISH, "%.2f", x).trimEnd('0').trimEnd('.')

    /** The self-tuning's own weight changes for [family] ([SpecialistBook.tune]), to be logged as Autopilot's (applied already). */
    fun fromTuning(family: String, before: SpecialistBook.Tuning?, after: SpecialistBook.Tuning, base: ManagerConfig, scope: Scope): List<Change> {
        val out = ArrayList<Change>()
        for (id in ManagerTeam.IDS) {
            val def = base.spec(id).weight
            val a = before?.weights?.get(id) ?: def
            val b = after.weights[id] ?: def
            val name = "the ${ManagerTeam.nameOf(id)} specialist on ${TradeManager.familyName(family)}"
            if (abs(a - b) > 1e-9) out += Change(Kind.SPECIALIST_WEIGHT, "weight:$family:$id", fmt(a), fmt(b),
                "$name's record over ${SpecialistBook.MIN_SETTLED}+ settled decisions (the specialists' own nightly tuning)",
                Evidence(SpecialistBook.MIN_SETTLED, 0.0, AgentLessons.Confidence.BUILDING), Risk.NEUTRAL_SHADOW, scope, "spec:$family:$id",
                expect = if (b > a) 1 else -1, lo = SpecialistBook.MIN_X * def, hi = SpecialistBook.MAX_X * def, what = "$name's weight")
            val ma = before?.muted?.containsKey(id) == true
            val mb = after.muted.containsKey(id)
            if (!ma && mb) out += Change(Kind.SPECIALIST_MUTE, "spec:$family:$id", COUNTS, MUTED, after.muted[id] ?: "", Evidence(SpecialistBook.MIN_SETTLED, 0.0,
                AgentLessons.Confidence.BUILDING, -1), Risk.LOWER, scope, "spec:$family:$id", expect = -1, effect = -1, what = name)
        }
        return out
    }

    // ---- the book ------------------------------------------------------------------------------------------------------------

    data class Entry(
        val id: String, val atMs: Long, val day: LocalDate, val change: Change, val status: Status,
        /** Who did it: "autopilot", "specialists' tuning", "self-review". */
        val by: String = "autopilot",
        /** The day its status last moved, and why (a revert's reason). */
        val closedOn: LocalDate? = null, val note: String = "",
        /** Since it was made: the cases settled and the rupee effect against what it avoided or did (kept at the last review). */
        val afterN: Int = 0, val effect: Double = 0.0,
        /** The lesson's q-value when it was made (null: no lesson behind it, or not tested). */
        val q: Double? = null,
        /** The probation's sequential test in words ("deciding: 62% of the way (leaning keep), 9 cases"); empty: not run yet. */
        val test: String = "",
        /** Its pre-flight replay in words ([Preflight.Result.words]); empty: none (shadow, asked, or logged by an agent). */
        val preflight: String = "",
    ) {
        val applied: Boolean get() = status == Status.PROBATION || status == Status.KEPT || status == Status.REVERT_ASKED
    }

    data class Book(
        val entries: List<Entry> = emptyList(),
        val blacklist: Map<String, LocalDate> = emptyMap(),
        val rest: Map<String, LocalDate> = emptyMap(),
        val lastRun: LocalDate? = null,
        val lastMidday: LocalDate? = null,
        /** Every configuration Autopilot has ever tried (applied by itself, applied on Boss's yes, or started as an experiment). */
        val trials: Int = 0,
        /** The paper experiments, running and ended ([Experiments]). */
        val experiments: List<Experiments.Experiment> = emptyList(),
    )

    /** Who counts as a trial when recorded on probation: Autopilot itself and a graduated experiment (not the specialists' own tuning). */
    private val TRIERS = setOf("autopilot", Experiments.BY)

    /**
     * Can [kind] take a regime-conditional value (one setting per market regime)? None can yet: the specialists' weights,
     * mutes and the manager's mode are per strategy only ([SpecialistBook], [TradeManager.Policy]). A change whose lesson holds
     * under one regime only is therefore recorded ([Status.SKIPPED]) and not applied everywhere ([AutoGate]).
     */
    fun condCapable(kind: Kind): Boolean = false

    /** What [plan] decided for each candidate. */
    data class Plan(val auto: List<Change>, val ask: List<Change>, val held: List<Pair<Change, String>>, val never: List<Change>)

    private fun scopeRank(c: Change) = when (c.scope) { Scope.LIVE -> 0; Scope.PAPER -> 1; Scope.SHADOW -> 2 }

    /** Is [key] resting today: blacklisted, rested after Boss's undo or no, or changed within [FLIP_DAYS]? The reason, or null. */
    fun blocked(book: Book, key: String, day: LocalDate): String? {
        book.blacklist[key]?.let { if (!day.isAfter(it)) return "blacklisted after two reverts, until ${AgentLessons.day(it)}" }
        book.rest[key]?.let { if (!day.isAfter(it)) return "resting after your undo or no, until ${AgentLessons.day(it)}" }
        val last = book.entries.lastOrNull { it.change.key == key && it.status != Status.OFFERED && it.status != Status.DECLINED }
        // 15 Nov: lifted by Boss himself ([liftedByOwner]): no flip-flop wait, only not again the same day.
        if (last != null && last.note == LIFTED_BY_OWNER) {
            val on = last.closedOn ?: last.day
            if (!day.isAfter(on)) return "lifted by you on ${AgentLessons.day(on)}: not set again the same day"
        } else if (last != null) {
            val since = listOfNotNull(last.day, last.closedOn).max()
            // A skipped change (pre-flight failed, learning frozen, regime-only) changed nothing: it waits the same days before
            // it is tried again (SmarterLearningTest), said as what it is - never "changed on" (review G5-8).
            if (day.isBefore(since.plusDays(FLIP_DAYS))) return if (last.status == Status.SKIPPED)
                "tried on ${AgentLessons.day(since)} and skipped (nothing changed): tried again after $FLIP_DAYS days"
                else "changed on ${AgentLessons.day(since)}: no flip-flop within $FLIP_DAYS days"
        }
        val asked = book.entries.lastOrNull { it.change.key == key && it.status == Status.OFFERED }
        if (asked != null && day.isBefore(asked.day.plusDays(REOFFER_DAYS))) return "asked on ${AgentLessons.day(asked.day)}"
        return null
    }

    /**
     * Today's plan from [candidates]: classified, blocked targets held, the daily caps kept (counting what [book] already did
     * today); [healthOnly] (the 12:30 pass) keeps only risk-lowering changes. Deterministic: the same inputs, the same plan.
     */
    fun plan(book: Book, candidates: List<Change>, day: LocalDate, mode: Mode, healthOnly: Boolean = false): Plan {
        val auto = ArrayList<Change>(); val ask = ArrayList<Change>(); val held = ArrayList<Pair<Change, String>>(); val never = ArrayList<Change>()
        // A graduated experiment's change counts toward the day's caps like Autopilot's own.
        val todays = book.entries.filter { it.day == day && it.by in TRIERS }
        var autos = todays.count { it.status != Status.OFFERED && it.status != Status.DECLINED && it.status != Status.SKIPPED }
        var lives = todays.count { it.status != Status.OFFERED && it.status != Status.DECLINED && it.status != Status.SKIPPED && it.change.scope == Scope.LIVE }
        var asks = todays.count { it.status == Status.OFFERED || it.status == Status.DECLINED }
        val seen = HashSet<String>()
        val ordered = candidates.sortedWith(compareBy<Change>({ if (riskOf(it) == Risk.LOWER) 0 else 1 }, { scopeRank(it) },
            { -it.evidence.confidence.ordinal }, { -it.evidence.n }, { it.key }, { it.to }))
        for (c in ordered) {
            if (!seen.add(c.key)) { held += c to "another change to the same target today"; continue }
            val d = classify(c, mode)
            if (d == Decision.NEVER) { never += c; continue }
            if (d == Decision.HOLD) { held += c to if (mode == Mode.OFF) "Autopilot learning is off" else "not enough evidence yet"; continue }
            if (healthOnly && riskOf(c) != Risk.LOWER) { held += c to "the mid-day pass only lowers risk"; continue }
            val why = blocked(book, c.key, day)
            if (why != null) { held += c to why; continue }
            // 15 Nov (Boss's diagnostics: drift.z_crit stepped 3.2 -> 2.8 on 2, 5, 9 and 12 Nov on the same 32 trades): the self-review's
            // threshold steps again only on NEW evidence - more trades than its last step for the same review had.
            val stale = staleDrift(book, c, day)
            if (stale != null) { held += c to stale; continue }
            if (d == Decision.AUTO) {
                when {
                    autos >= MAX_AUTO_DAY -> held += c to "today's $MAX_AUTO_DAY changes are made"
                    c.scope == Scope.LIVE && lives >= MAX_LIVE_DAY -> held += c to "today's $MAX_LIVE_DAY live changes are made"
                    else -> { auto += c; autos++; if (c.scope == Scope.LIVE) lives++ }
                }
            } else {
                if (asks >= MAX_ASK_DAY) held += c to "today's questions are asked" else { ask += c; asks++ }
            }
        }
        return Plan(auto, ask, held, never)
    }

    /** [staleDrift]: at the review window's cap, a step may follow the last one after this many days. */
    const val DRIFT_FULL_WINDOW_DAYS = 14L

    /** Why [c], a step of the self-review's threshold, has no new evidence since its last step for the same review; null: it has (or is not one). */
    internal fun staleDrift(book: Book, c: Change, day: LocalDate): String? {
        if (c.kind != Kind.DRIFT_THRESHOLD || c.lessonId?.startsWith("drift:") != true) return null
        val last = book.entries.lastOrNull { it.change.kind == Kind.DRIFT_THRESHOLD && it.change.lessonId == c.lessonId &&
            (it.status == Status.PROBATION || it.status == Status.KEPT || it.status == Status.REVERT_ASKED) } ?: return null
        // Review: the review's window is capped ([DriftReview.WINDOWS]: 50 trades), so at the cap the count cannot grow - there a
        // step counts as new evidence again once [DRIFT_FULL_WINDOW_DAYS] have passed (the window has moved on).
        if (c.evidence.n >= DriftReview.WINDOWS.max() && java.time.temporal.ChronoUnit.DAYS.between(last.day, day) >= DRIFT_FULL_WINDOW_DAYS) return null
        return if (last.change.evidence.n >= c.evidence.n) "no new evidence since the last step (${last.change.evidence.n} trades then, ${c.evidence.n} now)" else null
    }

    private fun nextId(book: Book, day: LocalDate, k: Int = 0): String = "$day#${book.entries.size + k + 1}"

    /** [c] kept in the book with [status] (an AUTO change applied: PROBATION; one asked: OFFERED). The book and the entry. */
    fun record(book: Book, c: Change, status: Status, atMs: Long, day: LocalDate, by: String = "autopilot", note: String = "",
               q: Double? = null, preflight: String = ""): Pair<Book, Entry> {
        var id = nextId(book, day)
        var k = 1
        while (book.entries.any { it.id == id }) id = nextId(book, day, k++)
        val e = Entry(id, atMs, day, c, status, by, note = note, q = q, preflight = preflight)
        val tried = if (status == Status.PROBATION && by in TRIERS && c.kind !in UNTRIED) 1 else 0
        return capped(book.copy(entries = book.entries + e, trials = book.trials + tried)) to e
    }

    /**
     * Kinds whose change no agent acts on (the trap guard's learned thresholds are a shadow record only - the live guard keeps
     * its researched constants): not a configuration tried, so they never raise tonight's bar for real changes (review G5-6).
     */
    private val UNTRIED = setOf(Kind.TRAP_THRESHOLD)

    private fun capped(b: Book): Book {
        if (b.entries.size <= MAX_ENTRIES) return b
        // The oldest closed ones go first; what is on probation or asked stays.
        val open = setOf(Status.PROBATION, Status.OFFERED, Status.REVERT_ASKED)
        val drop = b.entries.filter { it.status !in open }.take(b.entries.size - MAX_ENTRIES).map { it.id }.toSet()
        return b.copy(entries = b.entries.filter { it.id !in drop })
    }

    private fun update(book: Book, id: String, f: (Entry) -> Entry): Book = book.copy(entries = book.entries.map { if (it.id == id) f(it) else it })

    fun entry(book: Book, id: String): Entry? = book.entries.firstOrNull { it.id == id }

    /** Boss said yes to an asked change: done, on probation from now. */
    fun accepted(book: Book, id: String, atMs: Long, day: LocalDate): Book {
        if (entry(book, id)?.status != Status.OFFERED) return book
        return update(book, id) { it.copy(status = Status.PROBATION, atMs = atMs, day = day, note = "on your yes") }.let { it.copy(trials = it.trials + 1) }
    }

    /** Boss said no: nothing done, and that target rests [REST_DAYS] days. */
    fun declined(book: Book, id: String, day: LocalDate): Book {
        val e = entry(book, id) ?: return book
        if (e.status != Status.OFFERED && e.status != Status.REVERT_ASKED) return book
        return if (e.status == Status.OFFERED)
            update(book, id) { it.copy(status = Status.DECLINED, closedOn = day) }.copy(rest = book.rest + (e.change.key to day.plusDays(REST_DAYS)))
        else update(book, id) { it.copy(status = Status.KEPT, closedOn = day, note = "you kept it") }
    }

    /** The undo of [id]: its inverse, and whether that needs Boss's PIN (it raises live risk); null when it cannot be undone. */
    data class Undo(val entry: Entry, val inverse: Change, val needsPin: Boolean)

    fun undo(book: Book, id: String): Undo? {
        val e = entry(book, id) ?: return null
        if (!e.applied || superseded(book, e)) return null
        // 19 Nov 2026: a loss-limit stop lifted on Boss's choice is a record only - the way back is the limit itself (switched on
        // again, it stops the bots past it); an Undo on another day, or with the limit still off, would stop them with no loss reached.
        if (e.change.kind == Kind.LOSS_LIFT) return null
        val inv = inverse(e.change, "undone by you")
        return Undo(e, inv, undoNeedsPin(e.change))
    }

    /**
     * Boss's Liquidity paper trail switch ([Kind.LIQ_TRAIL]) logged again since [e]: only the newest flip may be undone (13 Oct
     * review: undoing an older one would set the switch against what the newest entry shows). Every other change: false.
     */
    fun superseded(book: Book, e: Entry): Boolean {
        // 15 Oct: an arm hidden, restored and hidden again ([Kind.ARM_HIDE]) likewise - only its newest entry undoes.
        // 16 Oct: the Trend watch's paper exit ([Kind.TREND_EXIT]) and the passed arms' lock ([Kind.PAPER_LOCK]) likewise - the
        // switch flipped since is the one to undo.
        if (e.change.kind !in setOf(Kind.LIQ_TRAIL, Kind.ARM_HIDE, Kind.TREND_EXIT, Kind.PAPER_LOCK, Kind.PAPER_FILTER, Kind.ARM_LIVE,
                Kind.ARM_SHADOW, Kind.SEGMENT_SPLIT, Kind.LIQ_BREAKEVEN, Kind.IDEA_RULE, Kind.DAY_STOP)) return false
        val i = book.entries.indexOfFirst { it.id == e.id }
        // 15 Nov: the rule's first version (₹500 step trail) and the third (breakeven at +10%) are one switch (16 Nov: the fourth
        // version's lock is a switch of its own, [STEP_LOCK_TARGET]).
        // (An on / off entry under [STEP_LOCK_TARGET], from the unmerged first build of 16 Nov, flipped the main switch: grouped with it.)
        fun same(c: Change) = if (isStepTrailTarget(c.target) || (c.target == STEP_LOCK_TARGET && (c.to == ON || c.to == SWITCHED_OFF))) BE10_TARGET
            else c.target
        return i >= 0 && book.entries.drop(i + 1).any { it.change.kind == e.change.kind && same(it.change) == same(e.change) }
    }

    /** What Boss is told when he taps Undo on a [superseded] flip of his trail switch. */
    const val SUPERSEDED_UNDO = "That switch was changed again since: undo the newest change of it instead (or use the switch on the Strategy lab card). Nothing changed."

    /** The newest change that can be undone ("undo the last change"). */
    fun lastUndoable(book: Book): Entry? = book.entries.lastOrNull { it.applied && !bossOwn(it.change.kind) }

    /** 15 Nov: the note of an entry closed by [liftedByOwner] (never counted as "undone by you"). */
    const val LIFTED_BY_OWNER = "lifted by you"

    /**
     * 15 Nov (review): [id] - a pause or park that Boss lifted himself (his own switch or his PIN, not the timeline's Undo) - closed as
     * undone with [LIFTED_BY_OWNER], WITHOUT the [REST_DAYS] rest an Undo sets: if the strategy keeps drifting, Autopilot may set it
     * again (from the next day, [blocked]).
     */
    fun liftedByOwner(book: Book, id: String, day: LocalDate): Book {
        entry(book, id) ?: return book
        return update(book, id) { it.copy(status = Status.UNDONE, closedOn = day, note = LIFTED_BY_OWNER) }
    }

    /** Undone by Boss through the timeline's Undo (not a pause or park he lifted himself, [liftedByOwner]). */
    fun undoneByBoss(e: Entry): Boolean = e.status == Status.UNDONE && e.note != LIFTED_BY_OWNER

    /** [id] undone by Boss: its target rests [REST_DAYS] days (Autopilot does not redo what he undid). */
    fun undone(book: Book, id: String, day: LocalDate): Book {
        val e = entry(book, id) ?: return book
        return update(book, id) { it.copy(status = Status.UNDONE, closedOn = day, note = "undone by you") }.copy(rest = book.rest + (e.change.key to day.plusDays(REST_DAYS)))
    }

    // ---- probation: the auto-heal of learning itself -------------------------------------------------------------------------

    /** Weekdays after [from] up to and including [to] (the trading days, holidays aside). */
    fun tradingDays(from: LocalDate, to: LocalDate): Int {
        var n = 0
        var d = from.plusDays(1)
        while (!d.isAfter(to)) { if (d.dayOfWeek != DayOfWeek.SATURDAY && d.dayOfWeek != DayOfWeek.SUNDAY) n++; d = d.plusDays(1) }
        return n
    }

    enum class Verdict { WAIT, KEEP, REVERT, ASK_REVERT }

    /** One probation judged: what to do, the change that reverts it, and the reason in words. */
    data class Judged(val entry: Entry, val verdict: Verdict, val inverse: Change?, val why: String, val afterN: Int, val effect: Double)

    /** Is [after] (the outcomes since, oldest first) worse than [expect] beyond noise? */
    fun worse(after: List<Double>, expect: Int): Boolean {
        if (expect == 0 || after.size < MIN_JUDGE) return false
        val n = after.size
        val mean = after.average()
        if (expect * mean >= 0) return false
        val sd = sqrt(after.sumOf { (it - mean) * (it - mean) } / (n - 1))
        val se = sd / sqrt(n.toDouble())
        return se <= 1e-9 || abs(mean) > Z_NOISE * se
    }

    /** The probation's sequential test over [xs] (each signed by what [c] expected; nothing to test when it expected nothing). */
    fun sequential(c: Change, xs: List<Double>): LearnStats.Sprt.State? =
        if (c.expect == 0) null else LearnStats.Sprt.run(xs.map { c.expect * it }, minN = MIN_JUDGE)

    /**
     * Every change on probation judged on [day] from [after] (its outcomes since it was made; null: no stream for it). The
     * sequential test ([sequential]) keeps or reverts it as soon as it is clear; otherwise, once over the cap ([PROBATION_N]
     * cases or [PROBATION_DAYS] trading days): kept, or - worse beyond noise - reverted by itself (or asked when the revert
     * would raise live risk). Two reverts on one target blacklist it. The book and what to do.
     */
    fun review(book: Book, day: LocalDate, after: (Entry) -> List<Double>?): Pair<Book, List<Judged>> {
        var b = book
        val out = ArrayList<Judged>()
        for (e in book.entries) {
            if (e.status != Status.PROBATION) continue
            val xs = after(e).orEmpty()
            val effect = e.change.effect * xs.sum()
            val seq = sequential(e.change, xs)
            val test = seq?.words().orEmpty()
            val over = xs.size >= PROBATION_N || tradingDays(e.day, day) >= PROBATION_DAYS
            val call = seq?.call
            val n0 = seq?.n ?: xs.size
            if (call == null && !over) {
                b = update(b, e.id) { it.copy(afterN = xs.size, effect = effect, test = test) }
                out += Judged(e, Verdict.WAIT, null, "on probation", xs.size, effect); continue
            }
            if (call == LearnStats.Sprt.Call.KEEP || (call == null && !worse(xs, e.change.expect))) {
                val why = when {
                    call != null -> "kept: the sequential test decided early, after $n0 cases (${AgentLessons.rs(xs.take(n0).sum())}), as it expected"
                    xs.size < MIN_JUDGE -> "kept: too few cases since (${xs.size}) to judge it worse"
                    else -> "kept: ${xs.size} cases since, ${AgentLessons.rs(xs.sum())}, not worse than it expected"
                }
                b = update(b, e.id) { it.copy(status = Status.KEPT, closedOn = day, note = why, afterN = xs.size, effect = effect, test = test) }
                out += Judged(e, Verdict.KEEP, null, why, xs.size, effect)
                continue
            }
            val why = if (call == LearnStats.Sprt.Call.REVERT)
                "reverted: the sequential test decided early, after $n0 cases (${AgentLessons.rs(xs.take(n0).sum())}, " +
                    "${AgentLessons.rs(xs.take(n0).average())} each), against what it expected"
                else "reverted: since it was made ${xs.size} cases came to ${AgentLessons.rs(xs.sum())} (${AgentLessons.rs(xs.average())} each), " +
                "against what it expected, beyond noise"
            val inv = inverse(e.change, why)
            val asks = inv.scope == Scope.LIVE && riskOf(inv) == Risk.RAISE
            b = update(b, e.id) { it.copy(status = if (asks) Status.REVERT_ASKED else Status.REVERTED, closedOn = day, note = why, afterN = xs.size, effect = effect, test = test) }
            if (!asks) b = blacklistIfRepeated(b, e.change.key, day)
            out += Judged(e, if (asks) Verdict.ASK_REVERT else Verdict.REVERT, inv, why, xs.size, effect)
        }
        return b to out
    }

    /**
     * A revert [review] decided could not be made by itself (its agent refused: it needs Boss's PIN there, or nothing could be
     * changed): not recorded as reverted - asked of Boss instead ([Status.REVERT_ASKED], his PIN in the change log).
     */
    fun revertNotApplied(book: Book, id: String, why: String): Book {
        val e = entry(book, id) ?: return book
        if (e.status != Status.REVERTED) return book
        return update(book, id) { it.copy(status = Status.REVERT_ASKED, note = "$why - the revert could not be made by itself: yours, with your PIN") }
    }

    /**
     * Why a won experiment's paper change may not be made by itself on [day] under [mode] (null: it may) - the same gates as
     * any other automatic change: SAFE only, never a NEVER, paper only, a resting or blacklisted target left alone, and the
     * day's cap of automatic changes.
     */
    fun graduateHeld(book: Book, c: Change, day: LocalDate, mode: Mode): String? {
        if (never(c)) return "never changed by itself"
        if (c.scope != Scope.PAPER) return "experiments graduate on paper only"
        if (mode != Mode.SAFE) return if (mode == Mode.OFF) "Autopilot learning is off" else "Autopilot learning is on for shadow changes only"
        blocked(book, c.key, day)?.let { return it }
        val made = book.entries.count { it.day == day && it.by in TRIERS && it.status != Status.OFFERED && it.status != Status.DECLINED && it.status != Status.SKIPPED }
        if (made >= MAX_AUTO_DAY) return "today's $MAX_AUTO_DAY changes are made"
        return null
    }

    /** Boss said yes to an asked revert: reverted, and counted toward the blacklist. */
    fun revertAccepted(book: Book, id: String, day: LocalDate): Book {
        val e = entry(book, id) ?: return book
        if (e.status != Status.REVERT_ASKED) return book
        return blacklistIfRepeated(update(book, id) { it.copy(status = Status.REVERTED, closedOn = day) }, e.change.key, day)
    }

    private fun blacklistIfRepeated(b: Book, key: String, day: LocalDate): Book {
        val n = b.entries.count { it.change.key == key && it.status == Status.REVERTED && it.closedOn != null && !it.closedOn.isBefore(day.minusDays(REVERT_WINDOW_DAYS)) }
        return if (n >= 2) b.copy(blacklist = b.blacklist + (key to day.plusDays(BLACKLIST_DAYS))) else b
    }

    // ---- words ---------------------------------------------------------------------------------------------------------------

    fun line(e: Entry): String {
        val c = e.change
        return "${AgentLessons.day(e.day)} · ${c.kind.agent} · ${c.what}: ${c.from} → ${c.to} (${c.scope.words}, ${riskOf(c).words}) · ${e.status.words}" +
            (if (e.note.isNotEmpty()) " · ${e.note}" else "")
    }

    data class Summary(val today: Int, val todayPaper: Int, val todayLive: Int, val todayShadow: Int, val probation: Int, val kept: Int,
                       val reverted: Int, val asked: Int, val effect: Double)

    fun summary(book: Book, day: LocalDate): Summary {
        // Boss's own changes (13 Oct: the park, the Liquidity paper trail; [bossOwn]) are logged here, but they are not
        // Autopilot's: never counted as its change.
        @Suppress("NAME_SHADOWING") val book = book.copy(entries = book.entries.filter { !bossOwn(it.change.kind) })
        val t = book.entries.filter { it.day == day && it.applied }
        return Summary(t.size, t.count { it.change.scope == Scope.PAPER }, t.count { it.change.scope == Scope.LIVE }, t.count { it.change.scope == Scope.SHADOW },
            book.entries.count { it.status == Status.PROBATION }, book.entries.count { it.status == Status.KEPT },
            book.entries.count { it.status == Status.REVERTED }, book.entries.count { it.status == Status.OFFERED && it.day == day },
            book.entries.filter { it.applied || it.status == Status.REVERTED }.sumOf { it.effect })
    }

    /** The day's notification: "Autopilot made 3 changes (2 paper, 1 live risk-lowering). Tap to review."; null: none today. */
    fun notice(s: Summary): String? {
        if (s.today == 0) return null
        val parts = listOfNotNull(if (s.todayPaper > 0) "${s.todayPaper} paper" else null, if (s.todayShadow > 0) "${s.todayShadow} shadow" else null,
            if (s.todayLive > 0) "${s.todayLive} live risk-lowering" else null)
        return "Autopilot made ${s.today} change${if (s.today == 1) "" else "s"} (${parts.joinToString(", ")}). Tap to review."
    }

    /** "What did you change today?" */
    fun sayToday(book: Book, day: LocalDate): String {
        val t = book.entries.filter { it.day == day && (it.applied || it.status == Status.OFFERED) && !bossOwn(it.change.kind) }
        val reverted = book.entries.filter { it.closedOn == day && it.status == Status.REVERTED }
        if (t.isEmpty() && reverted.isEmpty()) return "I changed nothing by myself today, Boss."
        val lines = t.map { "• " + it.change.what + ": " + it.change.from + " → " + it.change.to + " (" + it.change.scope.words + ", " +
            (if (it.status == Status.OFFERED) "asked you" else riskOf(it.change).words) + ") - " + it.change.reason } +
            reverted.map { "• Reverted ${it.change.what}: ${it.note}" }
        return "Today, Boss:\n" + lines.joinToString("\n") + "\nEach is on probation and undoable in Home → Automation card → Autopilot → Change log."
    }

    /** "Why did you mute X?": the newest change whose target or name holds [subject]. */
    fun sayWhy(book: Book, subject: String?): String {
        val s = subject?.lowercase(Locale.ENGLISH)?.trim()?.removePrefix("the ")?.removeSuffix(" specialist")?.trim().orEmpty()
        val e = book.entries.lastOrNull { e -> e.status != Status.DECLINED && (s.isEmpty() || s in e.change.what.lowercase(Locale.ENGLISH) || s in e.change.target.lowercase(Locale.ENGLISH)) }
            ?: return if (s.isEmpty()) "I have not changed anything by myself yet, Boss." else "I have not changed anything about $subject by myself, Boss."
        return "${e.change.what}: ${e.change.from} → ${e.change.to} on ${AgentLessons.day(e.day)}, because ${e.change.reason}. " +
            "It is ${e.status.words}" + (if (e.note.isNotEmpty() && e.status != Status.PROBATION) " (${e.note})" else "") + "."
    }

    /** "How is autopilot doing?": kept against reverted, and the rupees against the counterfactual. */
    fun sayHow(book: Book, mode: Mode): String {
        // Boss's own changes ([bossOwn]: the park, the Liquidity paper trail) are logged here but are not Autopilot's.
        @Suppress("NAME_SHADOWING") val book = book.copy(entries = book.entries.filter { !bossOwn(it.change.kind) })
        if (book.entries.none { it.by == "autopilot" || it.applied }) return "Autopilot learning is ${mode.words} and has made no change yet, Boss."
        val kept = book.entries.count { it.status == Status.KEPT }
        val rev = book.entries.count { it.status == Status.REVERTED }
        val prob = book.entries.count { it.status == Status.PROBATION }
        val undone = book.entries.count { undoneByBoss(it) }
        val eff = book.entries.filter { it.applied || it.status == Status.REVERTED }.sumOf { it.effect }
        return "Autopilot learning is ${mode.words}: $kept kept, $rev reverted by its own check, $prob on probation" +
            (if (undone > 0) ", $undone undone by you" else "") +
            ". Against what would have happened without them: ${AgentLessons.rs(eff)} (shadow changes carry no rupees)." +
            (if (book.blacklist.isNotEmpty()) " ${book.blacklist.size} target${if (book.blacklist.size == 1) " is" else "s are"} left alone after two reverts." else "")
    }

    // ---- what Boss asks ------------------------------------------------------------------------------------------------------

    /**
     * SURE: "how sure are you about X?" ([subject]: X); EXPERIMENTS: "what experiments are running?"; SHADOW: "set autopilot to
     * shadow only" - a lowering from SAFE, a raise from OFF ([voiceSet] decides; review R5 #10).
     */
    enum class AskKind { TODAY, WHY, UNDO, OFF, RAISE, HOW, SURE, EXPERIMENTS, SHADOW }

    data class Ask(val kind: AskKind, val subject: String? = null)

    private const val LEAD = "^ (hey |ok |okay )?(jarvis )?(so )?(please )?(tell me |can you tell me |can you )?"
    private const val TAIL = "( please| boss| jarvis)* $"
    private const val AP = "(the )?(autopilot|auto pilot)( learning)?"
    private val TODAY = Regex(LEAD + "(what (did|have) you changed? (by yourself |yourself )?today|what did you change by yourself( today)?|" +
        "what changes did you make( today)?|what did $AP change( today)?|what has $AP changed( today)?|what (did|have) you changed? on your own( today)?|" +
        "aaj (tumne |aapne )?kya badla)" + TAIL)
    /** Its one capturing group is what the change was about. */
    private val WHY = Regex("^ (?:hey |ok |okay )?(?:jarvis )?(?:so )?(?:please )?(?:tell me |can you tell me )?why did (?:you|(?:the )?(?:autopilot|auto pilot)(?: learning)?) " +
        "(?:mute|pause|park|demote|unmute|un mute|resume) (.+?)(?: please| boss| jarvis)* $")
    // (A bare "undo the last change" is the settings' own undo command, as before: never taken here.)
    private val UNDO = Regex(LEAD + "(undo your last change|undo (the|your) last (autopilot|auto pilot) change|undo the last thing (you|autopilot) changed|" +
        "revert (the|your) last (autopilot|auto pilot) change|undo what $AP (did|changed)|undo $AP s last change|undo $AP last change)" + TAIL)
    private val OFF = Regex(LEAD + "((turn|switch) off $AP learning|(stop|disable) $AP learning|$AP learning off|(turn|switch) $AP learning off)" + TAIL)
    private val RAISE = Regex(LEAD + "((turn|switch) on $AP learning|(start|enable) $AP learning|$AP learning on|(turn|switch) $AP learning on|" +
        "set $AP to safe|(put|set) $AP learning (back )?(to|on) safe)" + TAIL)
    private val SHADOW = Regex(LEAD + "(set $AP to (shadow only|shadow)|(put|set) $AP learning (back )?(to|on) (shadow only|shadow))" + TAIL)
    private val HOW = Regex(LEAD + "(how is $AP doing|how s $AP doing|hows $AP doing|how is $AP|is $AP (helping|working)|$AP report|" +
        "how is (your|the) autopilot learning (doing|going)|how are your (own )?changes doing)" + TAIL)

    /** Its one capturing group is what Boss asks about ("how sure are you about the OI specialist on Pine?"). */
    private val SURE = Regex("^ (?:hey |ok |okay )?(?:jarvis )?(?:so )?(?:please )?(?:tell me )?(?:how (?:sure|confident|certain) (?:are you|is (?:the )?(?:autopilot|auto pilot)|r u)" +
        "|how much do you trust (?:your lesson |the lesson )?) (?:about|of|on|in) (.+?)(?: please| boss| jarvis)* $")
    private val EXPERIMENTS = Regex(LEAD + "((what|which) (paper )?experiments? (are|is) (running|going on|on)( now| right now)?|(any|are there any) (paper )?experiments( running)?|" +
        "(show|list)( me)? (the |your |autopilots )?(paper )?experiments|(what|which) experiments (are you|is autopilot|is the autopilot) running|" +
        "what are you testing on paper|what is autopilot testing|your experiments|autopilot experiments)" + TAIL)

    /** Words "how sure are you about X?" may name: one of Jarvis's lessons or one of Autopilot's own targets (never the market). */
    private val SURE_SUBJECT = Regex(" (specialists?|manager|autopilot|experiments?|lessons?|mute|muting|pause|pausing|park|parking|threshold|weight|" +
        "night|pine|solo|hero|orb|liquidity|vix divergence|mcx|order flow|trap guard|traps?|mornings?|middays?|afternoons?|busy days|quiet days|change|changes) ")

    private val askedKept = Kept<Ask?>(64)

    /** What Boss asked of Autopilot, or null. */
    fun asked(text: String): Ask? = askedKept.of(text) { askedFresh(text) }

    private fun askedFresh(text: String): Ask? {
        val t = Spaced.joined(text)
        if (t.contains(" sure ") || t.contains(" confident ") || t.contains(" certain ") || t.contains(" trust ")) {
            SURE.find(t)?.let { m ->
                val s = m.groupValues[1].trim()
                if (s.isNotEmpty() && SURE_SUBJECT.containsMatchIn(" $s ")) return Ask(AskKind.SURE, s)
            }
        }
        if (t.contains(" experiment") || t.contains(" testing")) EXPERIMENTS.find(t)?.let { return Ask(AskKind.EXPERIMENTS) }
        if (!t.contains(" auto") && !t.contains(" change") && !t.contains(" mute") && !t.contains(" un mute") && !t.contains(" unmute") &&
            !t.contains(" pause") && !t.contains(" park") && !t.contains(" demote") && !t.contains(" badla") && !t.contains(" resume") &&
            !t.contains(" stop")) return null
        if (OFF.containsMatchIn(t)) return Ask(AskKind.OFF)
        if (RAISE.containsMatchIn(t)) return Ask(AskKind.RAISE)
        if (SHADOW.containsMatchIn(t)) return Ask(AskKind.SHADOW)
        if (UNDO.containsMatchIn(t)) return Ask(AskKind.UNDO)
        if (TODAY.containsMatchIn(t)) return Ask(AskKind.TODAY)
        if (HOW.containsMatchIn(t)) return Ask(AskKind.HOW)
        WHY.find(t)?.let { m -> return Ask(AskKind.WHY, m.groupValues[1].trim()) }
        return null
    }

    /** A voice may lower Autopilot's level, never raise it: the level a spoken [want] leaves it at from [now]. */
    fun voiceSet(now: Mode, want: Mode): Mode = if (want.level <= now.level) want else now

    /** The words for a raise asked by voice (refused). */
    const val VOICE_RAISE = "I can't turn Autopilot learning up by voice, Boss: switch it in Settings → Bot settings → Autopilot learning " +
        "(SAFE asks for your PIN when the live account is on). Turning it off by voice always works."

    // ---- the file ------------------------------------------------------------------------------------------------------------

    private fun clean(s: String) = s.replace('|', '/').replace('\n', ' ').replace('\r', ' ').take(400)

    fun encode(b: Book): String {
        val sb = StringBuilder("V|1\n")
        sb.append("R|").append(b.lastRun ?: "").append('|').append(b.lastMidday ?: "").append('\n')
        for ((k, d) in b.blacklist.toSortedMap()) sb.append("B|").append(clean(k)).append('|').append(d).append('\n')
        for ((k, d) in b.rest.toSortedMap()) sb.append("S|").append(clean(k)).append('|').append(d).append('\n')
        if (b.trials > 0) sb.append("T|").append(b.trials).append('\n')
        for (e in b.entries) {
            sb.append("E|").append(clean(e.id)).append('|').append(e.atMs).append('|').append(e.day).append('|').append(e.status.name)
                .append('|').append(clean(e.by)).append('|').append(e.closedOn ?: "").append('|').append(clean(e.note))
                .append('|').append(e.afterN).append('|').append(e.effect)
            appendChange(sb, e.change)
            sb.append('|').append(e.q ?: "").append('|').append(clean(e.test)).append('|').append(clean(e.preflight)).append('\n')
        }
        for (x in b.experiments) sb.append(Experiments.encode(x)).append('\n')
        return sb.toString()
    }

    /** A change's 17 fields, each after a '|' (the log's and the experiments' lines share them). */
    internal fun appendChange(sb: StringBuilder, c: Change) {
        sb.append('|').append(c.kind.name).append('|').append(clean(c.target)).append('|').append(clean(c.from)).append('|').append(clean(c.to))
            .append('|').append(clean(c.reason)).append('|').append(c.evidence.n).append('|').append(c.evidence.rs).append('|').append(c.evidence.confidence.name)
            .append('|').append(c.evidence.sign).append('|').append(c.risk.name).append('|').append(c.scope.name).append('|').append(clean(c.lessonId.orEmpty()))
            .append('|').append(c.expect).append('|').append(c.effect).append('|').append(c.lo ?: "").append('|').append(c.hi ?: "").append('|').append(clean(c.what))
    }

    /** The change whose 17 fields start at [f]'s index [i] (throws on garbage: the caller skips the line). */
    internal fun changeAt(f: List<String>, i: Int): Change = Change(Kind.valueOf(f[i]), f[i + 1], f[i + 2], f[i + 3], f[i + 4],
        Evidence(f[i + 5].toInt(), f[i + 6].toDouble(), AgentLessons.Confidence.valueOf(f[i + 7]), f[i + 8].toInt()),
        Risk.valueOf(f[i + 9]), Scope.valueOf(f[i + 10]), f[i + 11].ifEmpty { null }, f[i + 12].toInt(), f[i + 13].toInt(),
        f[i + 14].toDoubleOrNull(), f[i + 15].toDoubleOrNull(), f[i + 16])

    fun decode(text: String?): Book {
        if (text.isNullOrBlank()) return Book()
        val entries = ArrayList<Entry>()
        val black = HashMap<String, LocalDate>(); val rest = HashMap<String, LocalDate>()
        var last: LocalDate? = null; var mid: LocalDate? = null
        var trials = 0
        val exps = ArrayList<Experiments.Experiment>()
        fun date(s: String?): LocalDate? = s?.takeIf { it.isNotEmpty() }?.let { runCatching { LocalDate.parse(it) }.getOrNull() }
        for (raw in text.lineSequence()) {
            val f = raw.split('|')
            runCatching {
                when (f[0]) {
                    "R" -> { last = date(f.getOrNull(1)); mid = date(f.getOrNull(2)) }
                    "B" -> black[f[1]] = LocalDate.parse(f[2])
                    "S" -> rest[f[1]] = LocalDate.parse(f[2])
                    "T" -> trials = f[1].toInt().coerceAtLeast(0)
                    "X" -> Experiments.decode(f)?.let { exps += it }
                    "E" -> if (f.size >= 27) {
                        val c = changeAt(f, 10)
                        entries += Entry(f[1], f[2].toLong(), LocalDate.parse(f[3]), c, Status.valueOf(f[4]), f[5], date(f[6]), f[7], f[8].toInt(), f[9].toDouble(),
                            q = f.getOrNull(27)?.toDoubleOrNull()?.takeIf { it in 0.0..1.0 }, test = f.getOrNull(28).orEmpty(), preflight = f.getOrNull(29).orEmpty())
                    }
                }
            }
        }
        return Book(entries.distinctBy { it.id }, black, rest, last, mid, trials, exps.distinctBy { it.id })
    }
}
