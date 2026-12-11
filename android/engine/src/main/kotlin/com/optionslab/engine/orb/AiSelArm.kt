package com.optionslab.engine.orb

import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime

/**
 * "AI picks, small target (R250)" (11 Dec 2026, Boss: "Add it to paper, and whenever i click live, it should go live"): research R250's
 * small-target AI selector as a PAPER arm (research/ai_trader/PREREG_PHONE.md, FORWARD.md, r250ref.py and r250phone.py, branch
 * claude/ai-trader-20261209). It passed its pre-registered research bar on paper data, so under CLAUDE.md's PAPER rule it may act on a
 * paper arm, logged and undoable. It is an ARM, like R51 Donchian 20 - never one of Jarvis's own trades.
 *
 *   signal   at each 5-minute index bar close (09:20 .. 14:45; the bar's last minute dm = 4, 9, .. 329 after 09:15) the 16 simple proposers
 *            of [AiSelInputs] propose on NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY and SENSEX; the frozen tree model ([AiSelModel]) scores
 *            each proposal of that bar, and those it takes ([AiSelModel.Model.takes]) are the picks, best score first ([picks]). The
 *            Donchian family (DON20, BREADTH) is computed - the confluence input counts it - but never bought ([NEVER]).
 *   take     a pick only while this arm holds no open trade on that index, and it has taken fewer than [MAX_DAY] entries today on all
 *            five together ([mayTake]). A pick a guard or cap refuses is simply not taken: it holds nothing and does not count.
 *   own book its paper trades are kept in the arm's OWN paper book ([OWN_BOOK]), never placed on the shared paper account (11 Dec 2026,
 *            the safety review: on that account its lots, its losses and its profits would count in the other arms' same-direction cap,
 *            held-option check, paper daily loss limit and day lock, and so could skip their paper and LIVE entries). It is priced at the
 *            ask it would pay and the bid it would get, with the sandbox's charges; it always yields to the other arms and never the
 *            other way round.
 *   entry    the 1-ITM option ([strike]: [PassedArms.itmStrike] on the index close of the bar's last minute) of the nearest expiry
 *            after today ([expiry]: R51 Donchian 20's own choice), 1 lot, at market, only within [FILL_SECONDS] of the bar's close
 *            ([mayFill]): the research fills at the next minute's open and a fill one minute late roughly halves the edge, so a later
 *            pick is let go. On the index's own expiry day ([expiryDay]) the research buys the option expiring that day; the app's
 *            contract is the next expiry (R51's choice) while the model is fed 0 days to expiry - a combination the research never
 *            priced. So on that day the arm takes NO entry on that index (11 Dec 2026, the safety review; the lower-risk side): the
 *            pick is kept as a would-be trade, nothing bought, never sent live, which holds its index and counts in the day's 3 as
 *            the trade would have ([EXPIRY_DAY]).
 *   exits    stop -15% of the fill, target +10% of the fill, out 30 minutes after the fill, square-off 15:15 ([EXITS]) - walked by
 *            [PassedArms.exitOnBars] as R51's own. Nothing else: no ladder, no filter, no picker.
 *   inputs   the five indices' minutes of today and the [AiSelInputs.K] sessions before - which must be the 20 trading sessions
 *            immediately before today, whole ([historyWhy]) - India VIX of today and its last 30 minutes of the session before
 *            ([vixPrev]), the days to expiry, NSE's participant file of the latest session before today ([Participants]) and the
 *            event flags (0 here). A feed gap is never a known value: while a bar is not whole the arm takes no entry ([todayWhy],
 *            [vixWhy]).
 *
 * Where the phone cannot match the research it takes the lower-risk side, and says so where it does (the host's notes).
 * Signal source: the index's own bars (the default). Pure: no clock, no network, no storage, no orders.
 */
object AiSelArm {
    const val SOURCE = "r250_ai_small"
    const val LABEL = "AI picks, small target (R250)"
    const val RESEARCH_ID = "R250 (the small-target AI selector as the phone runs it)"
    val UNDERLYINGS: List<String> = AiSelInputs.UNDS

    const val MONEY = 1
    const val LOTS = 1
    /** Entries a day, all five indices together. */
    const val MAX_DAY = 3
    /** A pick is bought only this long after its bar's close; later it is let go ("late, not taken"). */
    const val FILL_SECONDS = 60L
    /**
     * 11 Dec 2026 (second review): the live order is not SENT with fewer than this many seconds of the 60 left - a resting order's wait
     * and its cancel's confirmation then end inside the window in the normal case (a fill that still arrives late is kept, with its stop).
     */
    const val LIVE_SEND_MARGIN_SECONDS = 5L
    /** The first and the last deciding minute after 09:15 (the 09:15 bar's and the 14:40 bar's last minutes). */
    const val FIRST_DM = 4
    const val LAST_DM = 329
    /** Proposers computed (the confluence input counts them) but never bought. */
    val NEVER: Set<String> = setOf("DON20", "BREADTH")

    val SQUARE_OFF: LocalTime = LocalTime.of(15, 15)
    /** Every trade's exits (it never trades on its index's own expiry day, [EXPIRY_DAY], and never holds an expiring contract). */
    val EXITS = PassedArms.PremiumExits(stop = 0.15, target = 0.10, tmaxMinutes = 30, squareOff = SQUARE_OFF)

    /**
     * 11 Dec 2026 (the safety review): where its paper trades are kept, said wherever its record is shown - the arm's own paper book,
     * priced at the ask it would pay and the bid it would get with the sandbox's charges, never on the shared paper account.
     */
    const val OWN_BOOK = "its own paper book - not in the paper account's P&L"
    /** Why a pick on an index's own expiry day is not bought (11 Dec 2026, the safety review). */
    const val EXPIRY_DAY = "expiry day, never researched on the app's contract"
    /** What it is, in one plain sentence (its row and dialog, Jarvis). */
    const val WHAT = "An AI model picks among 14 simple setups on the five indices; target +10%, stop −15%, 30 minutes, 1 lot, at most 3 a day"
    const val RULES = "At each 5-minute index bar close, 09:20-14:45, 14 simple setups (opening-range break, yesterday's high / low, EMA cross, " +
        "Supertrend flip, RSI, Bollinger, sweep, pivot, big bar, engulfing, supply / demand zone, pivot break and reject, open outside value) " +
        "propose a call or a put on NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY and SENSEX; a frozen tree model scores each and the arm buys the " +
        "best it takes: the 1-ITM option of the nearest expiry, 1 lot, ordered within 60 seconds of the bar's close (later: let go); stop −15%, " +
        "target +10% on the premium, out after 30 minutes, square-off 15:15; one open trade per index, at most 3 entries a day; no entry on " +
        "an index's own expiry day (never researched on the app's contract: kept as a would-be trade); the Donchian setups are counted " +
        "but never bought. Its paper trades are kept in " + OWN_BOOK
    /** Its research record (R250's phone row P, research/ai_trader/results/phone_rows.json; 11 Dec 2026). */
    const val RECORD = "R250, trained without option-chain inputs and scored on the phone's own inputs, 2024-26 at 2x costs: 732 trades, 64.2% won, " +
        "+Rs 1,75,611, max drawdown Rs 25,471; almost all of it in 2025-26 (2021-24 together about +Rs 12,800); a fill one minute late makes " +
        "+Rs 74,598 with 2024 a losing year; with the participant file missing every day 2021 turns negative; no forward test has run yet"
    /** What every row, notice and Jarvis answer of this arm says first (as [PassedArms.PASSED] for the four). */
    const val PASSED = "Passed its pre-registered research bar on paper data (R250) — a paper / forward test; live it trades only with " +
        "its own Trade live switch on"
    /** Its live copy, in words. */
    const val LIVE_WORDS = "Live: only with its own Trade live switch on (it starts off; on takes your PIN), 1 lot, ordered within 60 " +
        "seconds of the bar's close (never sent in the last $LIVE_SEND_MARGIN_SECONDS of them), through every live gate; its −15% stop rests " +
        "at Zerodha, its target and 30-minute exit are the app's"
    const val SIGNAL = "the five indices' 5-minute bars (an AI model picks among 14 simple setups; VIX, the calendar and NSE's participant " +
        "file as context)"

    // ---- the bar and its fill window ------------------------------------------------------------------------------------------

    /**
     * The deciding minute (the bar's last, after 09:15) of the 5-minute bar that closed last at or before [t]; null when no deciding
     * bar has closed yet (before 09:20) or the last one that closed is past [LAST_DM] (after the 14:45 close's own bar: from 14:50).
     */
    fun dmAt(t: LocalTime): Int? {
        val m = PassedArms.Session.row(t)
        if (m < FIRST_DM + 1) return null
        val dm = m / 5 * 5 - 1
        return dm.takeIf { it <= LAST_DM }
    }

    /** The moment the bar deciding at [dm] closes on [day] (the research's fill minute: the next minute's open). */
    fun closeOf(day: LocalDate, dm: Int): LocalDateTime = day.atTime(PassedArms.Session.time(dm + 1))

    /** The first moment a pick of the bar deciding at [dm] may no longer be bought ([FILL_SECONDS] after its close). */
    fun windowEnd(day: LocalDate, dm: Int): LocalDateTime = closeOf(day, dm).plusSeconds(FILL_SECONDS)

    /** [now] is inside the fill window of the bar deciding at [dm]. */
    fun mayFill(day: LocalDate, dm: Int, now: LocalDateTime): Boolean = !now.isBefore(closeOf(day, dm)) && now.isBefore(windowEnd(day, dm))

    // ---- the picks --------------------------------------------------------------------------------------------------------------

    /** A proposal the model takes: [strat] on [und] at bar [b] (decided at minute [dm]), [side] +1 call / -1 put, with its [score]. */
    data class Pick(val strat: String, val und: String, val b: Int, val dm: Int, val side: Int, val score: Double) {
        val right: String get() = if (side > 0) "CE" else "PE"
    }

    /**
     * The picks of the bar deciding at [dm] among [frame] ([AiSelInputs.frame]'s proposals, their inputs in [model]'s order): the
     * proposals of that bar whose proposer is not one of [NEVER] and which the model takes (its score at least its threshold; a
     * score that is no number is never taken), best score first - equal scores in the frame's own order (index, then proposer).
     */
    fun picks(model: AiSelModel.Model, frame: List<AiSelInputs.Proposal>, dm: Int): List<Pick> =
        frame.filter { it.dm == dm && it.strat !in NEVER }
            .map { Pick(it.strat, it.und, it.b, it.dm, it.side, model.score(it.x)) }
            .filter { it.score >= model.threshold }
            .sortedByDescending { it.score }

    /**
     * The picks of the bar deciding at [d]'s `upto`: the frame with the model's own inputs ([AiSelModel.Model.features]: nothing here
     * assumes how many) and the library ([AiSelLib]), then [picks]. Throws when the model asks for an input the phone cannot compute
     * ([cannotCompute] tells beforehand).
     */
    fun decide(d: AiSelInputs.DayIn, model: AiSelModel.Model): List<Pick> =
        picks(model, AiSelInputs.frame(d, model.features) { _, o, h, l, c -> AiSelLib.library(o, h, l, c) }, d.upto)

    /** The inputs among [features] the phone cannot compute (the option chain's; an unknown name): a model asking for one cannot run here. */
    fun cannotCompute(features: List<String>): List<String> = features.filter { !AiSelInputs.computes(it) }

    /**
     * The expiry a pick buys: the nearest listed strictly after [today] - R51 Donchian 20's own choice ([OrbRules.expiryAfter]); null:
     * none listed. On every day but the index's own expiry day that is the research's nearest expiry; on that day the research buys
     * the option expiring that day, the app's choice would be the next one - and the arm takes no entry there at all ([EXPIRY_DAY]).
     */
    fun expiry(today: LocalDate, listed: Collection<LocalDate>): LocalDate? = OrbRules.expiryAfter(today, listed)

    /**
     * 11 Dec 2026 (second review): the minutes the exit walk may judge for a trade filled at [fill]. The arm fills some seconds into its
     * entry minute, so that minute's candle holds prices from BEFORE the fill: a high at +10% or a low at -15% printed then would book a
     * target or a stop that never happened (and sell the live copy). So the entry minute's candle is left out, unless the fill is in its
     * first second; inside that minute only the price seen after the fill judges (the walk's price now, [PassedArms.exitOnBars]); from
     * the next minute on, the candles as ever. The 30 minutes still count from the fill's minute.
     */
    fun walkBars(bars: List<Bar>, fill: LocalDateTime): List<Bar> {
        val minute = fill.withSecond(0).withNano(0)
        return if (fill.second == 0) bars else bars.filter { it.start != minute }
    }

    /** Whether [today] is the index's own expiry day by its [listed] expiries (the nearest on or after today is today): no entry ([EXPIRY_DAY]). */
    fun expiryDay(today: LocalDate, listed: Collection<LocalDate>): Boolean = HeroRules.isExpiryDay(today, listed)

    /** The strike a pick on [und] buys: 1-ITM of the index [close] at the bar's last minute ([PassedArms.itmStrike], as R51's). */
    fun strike(und: String, side: Int, close: Double): Int = PassedArms.itmStrike(und, side, close, MONEY)

    /**
     * May a pick on [und] be taken now? [openIndices]: the indices this arm holds an open trade on; [takenToday]: its entries so far
     * today on all indices. Null: yes; else why not.
     */
    fun mayTake(und: String, openIndices: Set<String>, takenToday: Int): String? = when {
        takenToday >= MAX_DAY -> "$MAX_DAY entries today already"
        und in openIndices -> "its earlier trade on $und is still open (one open trade per index)"
        else -> null
    }

    // ---- the inputs' checks (a feed gap is never a known value) ---------------------------------------------------------------

    /**
     * Why [und]'s earlier [sessions] cannot stand for the [AiSelInputs.K] trading sessions immediately before [today]; null: they
     * stand. They must hold [AiSelInputs.K] sessions before today; no trading day by the calendar ([isTradingDay]) between the first
     * of them and today may be missing; and each session of a trading day must have all [AiSelInputs.NB] of its 5-minute bars. A
     * session on a day the calendar does not call a trading day (a special session: Diwali's hour) is taken as it is - the data
     * knows better, and its length cannot be judged.
     */
    fun historyWhy(und: String, sessions: List<PassedArms.DayBars>, today: LocalDate, isTradingDay: (LocalDate) -> Boolean): String? {
        val s = earlier(sessions, today)
        if (s.size < AiSelInputs.K) return "$und: only ${s.size} of the ${AiSelInputs.K} earlier sessions are in"
        val have = s.map { it.date }.toSet()
        var d = s.first().date.plusDays(1)
        while (d.isBefore(today)) {
            if (d !in have && isTradingDay(d)) return "$und: the session of $d is missing"
            d = d.plusDays(1)
        }
        for (x in s) {
            if (!isTradingDay(x.date)) continue
            val missing = AiSelInputs.NB - fiveMinuteBars(x, PassedArms.Session.N - 1)
            if (missing > 0) return "$und: the session of ${x.date} lacks $missing of its ${AiSelInputs.NB} five-minute bars"
        }
        return null
    }

    /** The last [AiSelInputs.K] of [sessions] before [today] that have a bar, oldest first: what the frame is given. */
    fun earlier(sessions: List<PassedArms.DayBars>, today: LocalDate): List<PassedArms.DayBars> =
        sessions.filter { it.date.isBefore(today) && it.count > 0 }.sortedBy { it.date }.takeLast(AiSelInputs.K)

    /** How many of [d]'s 5-minute bars up to the one holding row [lastRow] have a close. */
    private fun fiveMinuteBars(d: PassedArms.DayBars, lastRow: Int): Int =
        (0..lastRow / 5).count { b -> (5 * b..minOf(5 * b + 4, lastRow)).any { d.c[it].isFinite() } }

    /**
     * Why today's minutes ([bars]: each index's, null when its read failed) cannot decide the bar whose last minute is [dm]; null:
     * they can. Every index must have each minute of that bar (so its last minute has closed and reached the phone), and a 5-minute
     * bar before it today with no minute at all is a feed gap. [late]: only the deciding bar's own minutes are missing (they may
     * still land: look again inside the fill window).
     */
    fun todayWhy(bars: Map<String, PassedArms.DayBars?>, dm: Int): Wait? {
        for (u in UNDERLYINGS) {
            val d = bars[u] ?: return Wait("$u's minutes could not be read", late = true)
            val first = dm - 4
            for (b in 0 until first / 5) if ((5 * b..5 * b + 4).none { d.c[it].isFinite() })
                return Wait("$u has no bar at ${PassedArms.Session.time(5 * b)} today (a feed gap)", late = false)
            for (r in first..dm) if (!d.c[r].isFinite())
                return Wait("$u's ${PassedArms.Session.time(r)} minute has not reached the phone", late = true)
        }
        return null
    }

    /** Why a bar cannot be decided yet ([why]); [late]: what is missing may still land inside the fill window. */
    data class Wait(val why: String, val late: Boolean)

    /**
     * Why India VIX's minutes of today ([vix]: null when its read failed) cannot stand at the bar deciding at [dm]; null: they can.
     * A proposal of that bar reads VIX at the bar's first minute (the last print up to it), so VIX must have printed in that bar:
     * an older last print may only be late.
     */
    fun vixWhy(vix: PassedArms.DayBars?, dm: Int): Wait? {
        if (vix == null) return Wait("India VIX's minutes could not be read", late = true)
        if ((dm - 4..dm).none { vix.c[it].isFinite() }) return Wait("India VIX has no minute since ${PassedArms.Session.time(dm - 4)}", late = true)
        return null
    }

    /**
     * The research's "last VIX" of the session before ([prev]): the mean of its last 30 minutes' closes (15:00 .. 15:29), those that
     * printed (r230features: `nanmean(vix[d][-30:])`); NaN when none did, or there is no such session.
     */
    fun vixPrev(prev: PassedArms.DayBars?): Double {
        if (prev == null) return Double.NaN
        var sum = 0.0
        var n = 0
        for (r in PassedArms.Session.N - 30 until PassedArms.Session.N) if (prev.c[r].isFinite()) { sum += prev.c[r]; n++ }
        return if (n == 0) Double.NaN else sum / n
    }

    /** Trading sessions from [today] to the nearest listed expiry on or after it (0 on its expiry day); NaN: none listed ([Solo2.dte]). */
    fun dte(today: LocalDate, expiries: Collection<LocalDate>, isTradingDay: (LocalDate) -> Boolean): Double = Solo2.dte(today, expiries, isTradingDay)

    /** The three event flags as this arm feeds them: 0 (no budget, RBI-policy or overnight-FOMC flag is set on the phone). */
    val EVENTS: Map<String, Double> = AiSelInputs.EVENTS.associateWith { 0.0 }

    // ---- NSE's participant-wise open interest ---------------------------------------------------------------------------------

    /**
     * The six participant inputs from NSE's public daily file "fao_participant_oi_DDMMYYYY.csv" (research/ai_trader/r230data.py
     * `participants()`, step for step): the header is the first line holding "Client Type"; the rows "Client" and "FII"; of each the
     * columns "Future Index Long / Short", "Option Index Call Long / Short" and "Option Index Put Long / Short" (names trimmed; a
     * figure may be written with commas); fut_net = (long - short) / (long + short), likewise call_net and put_net.
     */
    object Participants {
        /** All six unknown: what the arm feeds when no file of the last 7 days could be read (the research measures that case). */
        val UNKNOWN: Map<String, Double> = AiSelInputs.PART.associateWith { Double.NaN }

        private val WHO = listOf("FII" to "fii", "Client" to "client")
        private val NETS = listOf("fut_net" to ("Future Index Long" to "Future Index Short"),
            "call_net" to ("Option Index Call Long" to "Option Index Call Short"),
            "put_net" to ("Option Index Put Long" to "Option Index Put Short"))
        private val AS_ON = Regex("(?i)as on\\s+([A-Za-z]{3})[a-z]*\\.?\\s+(\\d{1,2}),?\\s+(\\d{4})")
        private val MONTHS = listOf("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")

        /**
         * The six inputs ([AiSelInputs.PART]) of the file's text [csv]; a participant whose row or one of whose columns is missing
         * has its three unknown (NaN), as a figure that is no number makes its own net. Null: not that file (no "Client Type"
         * header, or neither row - the research then has no entry for that date).
         */
        fun parse(csv: String): Map<String, Double>? {
            val lines = csv.replace("﻿", "").split('\n').map { it.trimEnd('\r') }
            val h = lines.indexOfFirst { "Client Type" in it }
            if (h < 0) return null
            val head = fields(lines[h]).map { it.trim() }
            val rows = lines.drop(h + 1).map { fields(it) }
            val out = LinkedHashMap(UNKNOWN)
            var any = false
            for ((who, tag) in WHO) {
                val r = rows.firstOrNull { it.firstOrNull()?.trim() == who } ?: continue
                fun cell(name: String): Double? { val i = head.indexOf(name); return if (i < 0) null else number(r.getOrNull(i)) }
                val pairs = NETS.map { (_, cols) -> cell(cols.first) to cell(cols.second) }
                // (The research drops the participant's whole row when one of the six columns is not in the file.)
                if (pairs.any { it.first == null || it.second == null }) continue
                any = true
                for ((k, p) in NETS.map { it.first }.zip(pairs)) out["${k}_$tag"] = (p.first!! - p.second!!) / (p.first!! + p.second!!)
            }
            return if (any) out else null
        }

        /** The trade date in the file's title ("... as on Dec 10, 2026"); null when it has none. */
        fun dateOf(csv: String): LocalDate? {
            val m = AS_ON.find(csv) ?: return null
            val month = MONTHS.indexOf(m.groupValues[1].lowercase()) + 1
            if (month == 0) return null
            return runCatching { LocalDate.of(m.groupValues[3].toInt(), month, m.groupValues[2].toInt()) }.getOrNull()
        }

        /** A figure as pandas reads it: commas dropped, spaces trimmed; NaN when it is no number (or missing). */
        private fun number(cell: String?): Double = cell?.replace(",", "")?.trim()?.toDoubleOrNull() ?: Double.NaN

        /** One CSV line's fields (a quoted field may hold commas; a doubled quote inside one is a quote). */
        internal fun fields(line: String): List<String> {
            val out = ArrayList<String>()
            val cur = StringBuilder()
            var quoted = false
            var i = 0
            while (i < line.length) {
                val ch = line[i]
                when {
                    quoted && ch == '"' && i + 1 < line.length && line[i + 1] == '"' -> { cur.append('"'); i++ }
                    ch == '"' -> quoted = !quoted
                    ch == ',' && !quoted -> { out += cur.toString(); cur.setLength(0) }
                    else -> cur.append(ch)
                }
                i++
            }
            out += cur.toString()
            return out
        }
    }
}
