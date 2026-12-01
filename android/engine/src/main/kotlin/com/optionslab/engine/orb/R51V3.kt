package com.optionslab.engine.orb

import java.time.LocalDate

/**
 * "R51 V3: step lock 45 + breadth gate" (Boss, 1 Dec 2026: "Live, owner exception", for R51's highest win-rate version; failed gates, Boss's
 * exception): a new entry gate and a new exit for R51 Donchian 20's trades ([DonchianArm]: paper and its live copy, all five indices R51
 * trades), for the trades that enter while its Bot settings switch is on (off by default; a trade keeps the exit it entered with).
 *
 *   gate      breadth15 >= 4 ([breadth15]): a break is taken only if at least 4 of the five indices (NIFTY, BANKNIFTY, FINNIFTY,
 *             MIDCPNIFTY, SENSEX; the breaking index counts itself) made a same-way raw Donchian-20 break ([DonchianArm.sideAt]) on any of
 *             the last 3 five-minute bars (this bar included; today only, never before 09:15). A flag counts whether or not R51 could
 *             trade that break. Unknown (an index's bar not closed yet or a window bar missing, its history missing): taken as before, as
 *             the research took a missing breadth. The window is today's 09:15-aligned slots (the research's panel rows: the same unless
 *             a slot is missing on all five). R51's Supertrend filter and R151's picker stay, before it; a break it refuses is kept as a
 *             would-be trade that holds its side and counts in the day's caps on R51's OWN exits (-15% / +30% / 30 minutes: R209 priced
 *             R202's walk, where a refused break was an R51 trade, with no re-walk), as the picker's skips.
 *   size      exactly 1 lot ([LOTS]) - never more than Boss's lots setting; a setting above 1 still buys 1 lot here.
 *   stop      -30% of the fill ([STOP]), resting at Zerodha (SL).
 *   lock      R207's rupee step lock ([PassedArms.RsLock], as R52's): once the best price since the fill is worth +Rs 1,000 a lot GROSS
 *             ((best high - fill) x qty), the stop rises to the fill + 500 / qty; then Rs 500 a lot more for each further Rs 500 a lot.
 *             Earned from the highs after the fill (the entry minute's high only when the fill was its open), acting from the minute after
 *             the high that earned it, never down; resting at Zerodha, modified up. As V4 / V5's, it may also rise inside a minute from the
 *             checked prices now (paper: the sane prices of the looks while the minutes lag; live: checked stream trades or the sane bid),
 *             not only from closed minutes - this can only exit earlier than the research, never later.
 *   no target; out 45 minutes after the fill ([TMAX], at that minute's close); the square-off 15:15 as R51's.
 *   not on it R51's -15% stop and +30% target, the L25 / R64 ladder, Boss's exit rule V4 / V5 (StepTrail), the 30-minute time stop.
 *
 * Research: R209 follow-up (research/hunt/r209_r51_enhance/live_variants.py, row V3; branch research/r196-pr19-reproduce) - [RECORD]. It
 * failed the research gates (R209's joint test had no finalist; R210, research/experiments/entries/r210-r51-unseen.yaml: R51 lost every
 * unseen year 2021 - 2024 and the breadth gate was no better than random skips; V3 itself never ran on those years): [STATUS].
 * Signal source: the index (each index's own 5-minute Donchian-20 break, and the five indices' breaks for the gate); only the stop and lock
 * are on the option's premium. Pure: no clock, no I/O.
 */
object R51V3 {
    const val STATUS = "failed gates, Boss's exception"
    /** Bot settings' switch. */
    const val SWITCH = "R51 V3: step lock 45 + breadth gate (failed gates, Boss's exception, 1 Dec)"
    /** How the trades and rows name it. */
    const val LABEL = "R51 V3 step lock 45 + breadth gate ($STATUS)"
    /** The diagnostics' name: no rupee sign and no grouped figure (the uploaded diagnostics hide every rupee figure). */
    const val DIAG = "R51 V3 step lock 45 + breadth gate (failed gates, Boss's exception)"
    /**
     * The exit reason a live copy's sale at its step lock is booked with - its own word, never V5's ([StepTrail.WHY_LOCK]), so the two
     * exceptions' records stay apart.
     */
    const val WHY_LOCK = "R51 V3 step lock"

    /** [why] as a fill card or a line shows it: [WHY_LOCK] with its [STATUS]; null for any other reason. */
    fun whyWords(why: String?): String? = if (why == WHY_LOCK) "$why ($STATUS)" else null

    /** The lots it buys: one, always (never more than Boss's lots setting). */
    const val LOTS = 1
    /** The stop, a fraction of the fill. */
    const val STOP = 0.30
    /** The gross rupees a lot at which the lock starts, and its step. */
    const val ARM = 1000.0
    const val STEP = 500.0
    /** Out this many minutes after the fill (the fill minute counted), at that minute's close. */
    const val TMAX = 45
    /** The gate: at least this many of the five indices broke the same way ... */
    const val MIN_BREADTH = 4
    /** ... on any of this many five-minute bars, the signal bar included (R200's `breadth_count(..., 3)`). */
    const val SPAN = 3

    const val RULE = "R51 Donchian 20, 1 lot: a break is taken only when at least 4 of the five indices broke the same way (a close beyond " +
        "their previous 20 five-minute bars) on any of the last 3 bars today (unknown: taken); stop −30% of the fill; once the best price is " +
        "+₹1,000 a lot (gross) above the fill the stop rises to +₹500 a lot, then ₹500 more for each further ₹500 a lot; no target; out 45 " +
        "minutes after the fill; square-off 15:15; R51's −15% stop, +30% target, L25 ladder, 30-minute exit and V4 / V5 are off for these " +
        "trades; the stop and lock rest at Zerodha; paper and live"
    const val RECORD = "R209 follow-up (live_variants.py, V3), 2x costs, 1 lot, 20 Nov 2024 - 13 Nov 2026: 1,680 trades, 69.0% won, " +
        "+₹2,46,321; Apr 2025 - Nov 2026 won 70.2% / 71.4% / 69.0% in the three blocks, +₹2.97 lakh, max drawdown ₹37.9k; Nov 2024 - Mar " +
        "2025 −₹50,781; whole-window max drawdown ₹1.12 lakh; worst trade −₹12.5k; a ₹50,000 account fell to ₹25,000 in 32% of its Monte " +
        "Carlo runs; paired p against R51 today 0.056; one of 6 rows picked in-sample after the window was read, no Benjamini-Hochberg " +
        "pass; about 40 of its counted entries (31 in Apr 2025 - Nov 2026) overlap an earlier 45-minute hold, so the app may take fewer. It " +
        "failed the research gates: R209's joint test had no finalist; R210 (unseen years 2021 - 2024): R51 itself lost every year, 6,954 " +
        "trades, −₹7.09 lakh at 2x, and the breadth gate was no better than random skips of the same count (twin p 0.76) and still lost " +
        "every year; this exact V3 combination was never run on those years"

    /** The exits of a trade that entered with it, on its quantity [qty] (one lot: Zerodha's lot size). */
    fun exits(qty: Int): PassedArms.PremiumExits = PassedArms.PremiumExits(stop = STOP, target = null, tmaxMinutes = TMAX, steps = emptyList(),
        squareOff = DonchianArm.SQUARE_OFF, rsLock = PassedArms.RsLock(ARM, STEP, qty.coerceAtLeast(1)))

    /** The best price at which the first lock is earned (+Rs 1,000 a lot gross) for a fill at [entry] on [qty]. */
    fun firstTrigger(entry: Double, qty: Int): Double = entry + ARM / qty.coerceAtLeast(1)

    /** Whether the arm [source] is the one it covers: R51 Donchian 20, by source (never by name). */
    fun covers(source: String): Boolean = source == DonchianArm.SOURCE

    /** The exit in words for a trade filled at [entry] on [qty] ("stop 70.00; +₹500 a lot locked from 115.38, ..."). */
    fun words(entry: Double, qty: Int): String =
        "$LABEL: stop %.2f; +₹500 a lot locked from %.2f, then up ₹500 a lot a step; no target; out after $TMAX minutes".format(
            java.util.Locale.ENGLISH, entry * (1 - STOP), firstTrigger(entry, qty))

    // ---- the gate: breadth15 ------------------------------------------------------------------------------------------------------

    /**
     * The gate's count for one break: [flagged] the indices known to have broken that way on one of the window's bars (the breaking index
     * included), [unknown] those that cannot be told (named, for the log). The count lies between [flagged].size and [max].
     */
    data class Breadth(val flagged: List<String>, val unknown: List<String>) {
        val known: Int get() = flagged.size
        val max: Int get() = flagged.size + unknown.size
        /**
         * True: at least [MIN_BREADTH] known (taken); false: fewer than [MIN_BREADTH] even if every unknown index had broken (refused - the
         * research, which counted a missing bar as no break, refuses it too); null: it depends on the unknown ones (taken, as before).
         */
        val passes: Boolean? get() = when {
            known >= MIN_BREADTH -> true
            max < MIN_BREADTH -> false
            else -> null
        }
    }

    /**
     * R200's `breadth_count(flags[side], rs, r, 3)` (research/hunt/r200_overnight/r51/r51data.py, on r72rules.Panel's per-index up / dn
     * flags) for a [side] break on bar [b] of [date]: of the five indices, how many made a raw Donchian-20 break that way
     * ([DonchianArm.sideAt]: a close beyond the highest high / lowest low of the previous 20 bars of its own continuous 5-minute series)
     * on any of today's bars max(0, b - 2) .. b (09:15-aligned slots; nothing before 09:15 today is read). Each index of [seriesByIndex]
     * (oldest first, earlier sessions then today's closed bars) is:
     *  - flagged when one of those bars broke that way;
     *  - UNKNOWN when it has no series (not read, or its history left out by the caller), when its bar [b] is not in it (not closed yet,
     *    or missing), or when none of its window's bars broke but one of them is missing (a feed gap: review, 1 Dec 2026 - the research
     *    had every bar, so a gap is never a known "no break") or has fewer than 20 bars before it (its history missing) - the research's
     *    series ran continuously from 2021, so it always had 20;
     *  - otherwise not flagged.
     * The window is today's 09:15-aligned slots b - 2 .. b; the research's was its panel rows (the union of the five indices' bars), the
     * same slots unless a slot is missing on all five.
     * Only the five [DonchianArm.UNDERLYINGS] count. Pure.
     */
    fun breadth15(seriesByIndex: Map<String, List<PassedArms.Bar5>>, side: Int, date: LocalDate, b: Int): Breadth {
        val flagged = ArrayList<String>()
        val unknown = ArrayList<String>()
        if (side == 0) return Breadth(flagged, DonchianArm.UNDERLYINGS)
        val from = maxOf(0, b - SPAN + 1)
        for (u in DonchianArm.UNDERLYINGS) {
            val s = seriesByIndex[u]
            if (s == null) { unknown += u; continue }
            if (s.indexOfLast { it.date == date && it.b == b } < 0) { unknown += u; continue }
            var hit = false
            var short = false
            for (j in from..b) {
                val i = s.indexOfLast { it.date == date && it.b == j }
                // (Review: a window bar missing - a feed gap - is not a known "no break": the research had every bar.)
                if (i < 0) { short = true; continue }
                if (i < DonchianArm.LOOKBACK) { short = true; continue }
                if (DonchianArm.sideAt(s, i) == side) { hit = true; break }
            }
            when { hit -> flagged += u; short -> unknown += u }
        }
        return Breadth(flagged, unknown)
    }

    /** The gate's words for a refused break (its count, and the indices that broke). */
    fun refusedWords(br: Breadth): String =
        "R51 V3's breadth gate: only ${br.known} of the five indices broke that way in the last 3 bars" +
            (if (br.flagged.isNotEmpty()) " (${br.flagged.joinToString(", ")})" else "") +
            (if (br.unknown.isNotEmpty()) ", ${br.unknown.size} not known (${br.unknown.joinToString(", ")}), still under 4" else "") +
            ", under 4 ($STATUS)"

    /** The gate's words for a break taken because its count is unknown (said in the arm's notes). */
    fun unknownWords(br: Breadth): String =
        "R51 V3's breadth gate could not tell (${br.known} known, ${br.unknown.joinToString(", ")} not known: a bar not closed yet or its " +
            "history missing), so the break is taken as before (the research took a missing breadth)"
}
