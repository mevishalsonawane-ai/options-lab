package com.optionslab.engine.orb

import java.time.LocalDate
import kotlin.math.abs
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * Liquidity K75's edges ([LiqK75]): the decision's every verdict, the inputs on thin, gappy or missing data (never a crash, never a later
 * minute read, the 7 cross-index inputs always median-filled), the exit on a path with no fill, a gap at its 30th minute and a missing
 * square-off print, and the small pieces' unknowns.
 */
class LiqK75EdgesTest {
    private val day = LocalDate.of(2026, 6, 2)

    private fun bars(rnd: Random, days: Int, tf: Int, start: Double = 54_000.0): List<Bar> {
        val out = ArrayList<Bar>()
        var px = start
        for (d in days downTo 0) {
            val dd = day.minusDays(d.toLong())
            for (k in 0 until 375 / tf) {
                val o = px
                px *= 1 + rnd.nextDouble(-0.002, 0.002)
                val h = maxOf(o, px) * (1 + rnd.nextDouble(0.0, 0.001))
                val l = minOf(o, px) * (1 - rnd.nextDouble(0.0, 0.001))
                out += Bar(dd.atTime(9, 15).plusMinutes((k * tf).toLong()), o, h, l, px)
            }
        }
        return out
    }

    private fun minutes(rnd: Random, holes: Double): PassedArms.DayBars {
        val o = DoubleArray(375); val h = DoubleArray(375); val l = DoubleArray(375); val c = DoubleArray(375)
        var px = 54_000.0
        for (r in 0 until 375) {
            o[r] = px; px *= 1 + rnd.nextDouble(-0.0008, 0.0008); c[r] = px
            h[r] = maxOf(o[r], c[r]) + rnd.nextDouble(0.0, 5.0); l[r] = minOf(o[r], c[r]) - rnd.nextDouble(0.0, 5.0)
            if (rnd.nextDouble() < holes) { o[r] = Double.NaN; h[r] = Double.NaN; l[r] = Double.NaN; c[r] = Double.NaN }
        }
        return PassedArms.DayBars(day, o, h, l, c)
    }

    private fun leg(rnd: Random, px: Double, holes: Double) = LiqK75.Leg(
        DoubleArray(375) { if (rnd.nextDouble() < holes) Double.NaN else px * (1 + rnd.nextDouble(-0.05, 0.05)) },
        DoubleArray(375) { if (rnd.nextDouble() < holes) Double.NaN else rnd.nextInt(0, 5_000).toDouble() },
        DoubleArray(375) { if (rnd.nextDouble() < holes) Double.NaN else rnd.nextInt(10_000, 900_000).toDouble() })

    private fun input(rnd: Random, case: Int): LiqK75.Input {
        val tf = listOf(5, 15, 30)[case % 3]
        val und = listOf("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTY", "SENSEX")[case % 5]
        val step = LiquidityRules.strikeStep(und).toDouble()
        val today = minutes(rnd, holes = if (case % 4 == 0) 0.3 else 0.02)
        val t = listOf(3, 10, 40, 100, 229, 330)[case % 6]
        val b = bars(rnd, if (case % 7 == 0) 0 else 3, tf)
        val k0 = LiqK75.atm(54_000.0, step)
        val legs = HashMap<Pair<String, Double>, LiqK75.Leg>()
        val strikes = listOf(k0 - step, k0, k0 + step)
        for (s in listOf("C", "P")) for (k in strikes) {
            if (case % 5 == 2 && k == k0 + step && s == "P") continue      // a strike not listed: the OI set is missing
            legs[s to k] = leg(rnd, 300.0, if (case % 3 == 1) 0.4 else 0.05)
        }
        val chain = if (case % 8 == 3) null else LiqK75.Chain(k0, step, day.plusDays(if (case % 2 == 0) 7 else 0), legs)
        val vix = if (case % 6 == 5) null else DoubleArray(375) { if (rnd.nextDouble() < 0.2) Double.NaN else 14.0 + rnd.nextDouble() }
        return LiqK75.Input(und, day, tf, if (case % 2 == 0) 1 else -1, t, b, 54_000.0 + rnd.nextDouble(-50.0, 50.0),
            if (case % 3 == 2) null else 54_200.0, today, if (case % 9 == 4) Double.NaN else 53_900.0, 54_300.0, 53_700.0, vix,
            if (case % 4 == 3) Double.NaN else 13.8, if (case % 5 == 1) listOf(13.0, 14.0) else (1..25).map { 13.0 + it * 0.01 }, chain,
            if (case % 10 == 7) emptyList() else listOf(day.plusDays(7), day.plusDays(35), day.plusDays(14)), { it.dayOfWeek.value <= 5 },
            if (case % 11 == 6) 0 else 30)
    }

    @Test fun theInputsOnThinGappyAndMissingDataNeverCrashAndNeverReadLaterMinutes() {
        val rnd = Random(75)
        val miss = LiqK75.APP_MISSING.map { LiqK75Model.FEATURES.indexOf(it) }
        var known = 0
        for (case in 0 until 220) {
            val x = input(rnd, case)
            val f = LiqK75.features(x)
            assertEquals(56, f.size)
            miss.forEach { assertTrue(f[it].isNaN(), "${LiqK75Model.FEATURES[it]} is median-filled") }
            val s = LiqK75.score(f)
            assertTrue(s.isFinite() && s in 0.0..1.0, "case $case: $s")
            known += f.count { it.isFinite() }
            // later minutes scrambled: the same inputs
            fun scr(a: DoubleArray) = a.copyOf().also { for (r in x.t + 1 until it.size) it[r] = 1e7 + r }
            val y = LiqK75.Input(x.und, x.date, x.tf, x.side, x.t, x.bars, x.level, x.target,
                PassedArms.DayBars(x.date, scr(x.today.o), scr(x.today.h), scr(x.today.l), scr(x.today.c)), x.prevClose, x.prevHigh, x.prevLow,
                x.vixToday?.let { scr(it) }, x.vixPrevClose, x.vixDaily,
                x.chain?.let { ch -> LiqK75.Chain(ch.k0, ch.step, ch.expiry, ch.legs.mapValues { (_, g) -> LiqK75.Leg(scr(g.close), scr(g.volume), scr(g.oi)) }) },
                x.expiries, x.isSession, x.lotQty)
            val g = LiqK75.features(y)
            for (k in f.indices) assertTrue(f[k].isNaN() && g[k].isNaN() || f[k] == g[k], "case $case ${LiqK75Model.FEATURES[k]}: ${f[k]} vs ${g[k]}")
            // and the decision on it: taken or refused with its words, never a crash
            val v = LiqK75.decide(x, chainRead = case % 13 != 0)
            assertTrue(v.words.startsWith(LiqK75.DIAG))
            if (case % 13 == 0) { assertFalse(v.taken); assertTrue(v.words.contains("could not be read")) }
        }
        assertTrue(known > 220 * 20, "most inputs are known on most cases: $known")
    }

    @Test fun everyVerdictOfTheDecision() {
        val rnd = Random(7)
        val base = input(rnd, 2)
        // a read that failed: refused, no score
        val failed = LiqK75.decide(base, chainRead = false)
        assertFalse(failed.taken); assertNull(failed.score); assertTrue(failed.fk.isNaN())
        // a calm index under a high IV: the gate refuses, with fk in the words
        val calm = DoubleArray(375) { 54_000.0 + (it % 2) }
        val gated = LiqK75.Input(base.und, base.date, 5, 1, 120, base.bars, base.level, base.target, PassedArms.DayBars(day, calm, calm, calm, calm),
            base.prevClose, base.prevHigh, base.prevLow, base.vixToday, base.vixPrevClose, base.vixDaily,
            LiqK75.Chain(54_000.0, 100.0, day.plusDays(7), mapOf(("C" to 54_000.0) to LiqK75.Leg(DoubleArray(375) { 1_500.0 }, DoubleArray(375) { 1.0 }, DoubleArray(375) { 1.0 }),
                ("P" to 54_000.0) to LiqK75.Leg(DoubleArray(375) { 1_500.0 }, DoubleArray(375) { 1.0 }, DoubleArray(375) { 1.0 }))),
            base.expiries, base.isSession, 30)
        val g = LiqK75.decide(gated, chainRead = true)
        assertFalse(g.taken); assertTrue(g.fk < LiqK75.GATE); assertNull(g.score); assertTrue(g.words.contains("options-data gate refused"))
        // no IV (no option print): the gate cannot tell and the score decides
        val noIv = LiqK75.Input(gated.und, gated.date, 5, 1, 120, gated.bars, gated.level, gated.target, gated.today, gated.prevClose, gated.prevHigh,
            gated.prevLow, gated.vixToday, gated.vixPrevClose, gated.vixDaily, LiqK75.Chain(54_000.0, 100.0, day.plusDays(7), emptyMap()),
            gated.expiries, gated.isSession, 30)
        val u = LiqK75.decide(noIv, chainRead = true)
        assertTrue(u.fk.isNaN()); assertNotNull(u.score)
        // (its verdict is the score's alone: taken exactly when the score is not under the cut, and its words say which)
        assertEquals(!LiqK75.skipped(u.score), u.taken, "score ${u.score}")
        assertTrue(u.words.contains(if (u.taken) "fk_semi30 unknown" else "score skip refused"), u.words)
        assertEquals(if (u.taken) LiqK75.Kind.TAKEN else LiqK75.Kind.SKIP, u.kind)
        // across many signals every verdict is consistent with its numbers and says them
        for (case in 0 until 200) {
            val v = LiqK75.decide(input(Random(case), case), chainRead = true)
            when {
                v.taken -> {
                    assertTrue(v.fk.isNaN() || v.fk >= LiqK75.GATE); assertFalse(LiqK75.skipped(v.score))
                    assertTrue(v.words.contains(if (v.fk.isNaN()) "fk_semi30 unknown" else "fk_semi30 "), v.words)
                }
                v.score != null -> { assertTrue(v.score!! < LiqK75Model.CUT); assertTrue(v.words.contains("score skip refused"), v.words) }
                else -> { assertTrue(v.fk < LiqK75.GATE); assertTrue(v.words.contains("options-data gate refused"), v.words) }
            }
        }
    }

    @Test fun theExitsEdges() {
        val n = 375
        val nan = DoubleArray(n) { Double.NaN }
        assertNull(LiqK75.simulate(nan, nan, nan, nan, 100, 350, 30), "no print in the 3 fill minutes: not filled")
        // a gap at the 30th minute: the last close seen, "missing"
        val o = DoubleArray(n) { 100.0 }; val h = DoubleArray(n) { 100.5 }; val l = DoubleArray(n) { 99.5 }; val c = DoubleArray(n) { 100.0 }
        for (a in listOf(o, h, l, c)) a[129] = Double.NaN
        val m = LiqK75.simulate(o, h, l, c, 100, 350, 30)!!
        assertEquals("missing", m.why); assertEquals(129, m.exitRow); assertEquals(100.0, m.exit)
        // the square-off before the 30th minute, its open missing: the next printed open
        val o2 = o.copyOf().also { it[120] = Double.NaN; it[121] = 98.0 }
        val s = LiqK75.simulate(o2, h, l, c, 100, 120, 30)!!
        assertEquals("square_off", s.why); assertEquals(98.0, s.exit)
        // no open at or after the square-off within 3 minutes: the last close
        val o3 = o.copyOf().also { for (r in 120..124) it[r] = Double.NaN }
        assertEquals(100.0, LiqK75.simulate(o3, h, l, c, 100, 120, 30)!!.exit)
        // a crash below the -80% opening under it: sold at that open; with no stop (the research's): the time exit
        val oc = o.copyOf().also { for (r in 105 until n) it[r] = 10.0 }
        val lc = l.copyOf().also { for (r in 105 until n) it[r] = 9.0 }
        val hc = h.copyOf().also { for (r in 105 until n) it[r] = 11.0 }
        val cc = c.copyOf().also { for (r in 105 until n) it[r] = 10.0 }
        val d = LiqK75.simulate(oc, hc, lc, cc, 100, 350, 30)!!
        assertEquals(LiqK75.WHY_STOP, d.why); assertEquals(10.0, d.exit); assertEquals(105, d.exitRow)
        assertEquals(LiqK75.WHY_TIME, LiqK75.simulate(oc, hc, lc, cc, 100, 350, 30, stopFraction = null)!!.why)
    }

    @Test fun theSmallPiecesUnknowns() {
        assertTrue(LiqK75.lastValid(null, 3, 2, true).isNaN())
        assertTrue(LiqK75.lastValid(doubleArrayOf(1.0), -1, 2, true).isNaN())
        assertEquals(2.0, LiqK75.lastValid(doubleArrayOf(2.0, 0.0, Double.NaN), 2, 3, true))
        assertEquals(0.0, LiqK75.lastValid(doubleArrayOf(2.0, 0.0, Double.NaN), 2, 3, false))
        assertTrue(LiqK75.bookAtr(bars(Random(1), 0, 30).take(10)).isNaN(), "under 15 bars")
        val flat = Bar(day.atTime(10, 0), 5.0, 5.0, 5.0, 5.0)
        assertTrue(LiqK75.opposingWick(flat, 1).isNaN())
        assertTrue(LiqK75.opposingWick(Bar(day.atTime(10, 0), 5.0, 6.0, 4.0, 5.5), 0).isNaN())
        assertEquals(0.25, LiqK75.opposingWick(Bar(day.atTime(10, 0), 5.0, 6.0, 4.0, 5.5), 1), 1e-12)
        assertEquals(0.5, LiqK75.opposingWick(Bar(day.atTime(10, 0), 5.0, 6.0, 4.0, 5.5), -1), 1e-12)
        val pf = LiqK75.poolFacts(bars(Random(2), 0, 30).take(20), 1, 54_000.0)
        assertTrue(pf[0].isNaN() && pf[4] == 0.0, "too few bars: no pool")
        assertTrue(LiqK75.semiVolPct(DoubleArray(40) { 100.0 + it }, 39, 0).isNaN())
        assertTrue(LiqK75.semiVolPct(DoubleArray(40) { 100.0 + it }, -1, 1).isNaN())
        assertTrue(LiqK75.semiVolPct(doubleArrayOf(100.0), 0, 1).isNaN())
        assertTrue(LiqK75.parkinsonRvPct(DoubleArray(3), DoubleArray(3), -1).isNaN())
        val ch = LiqK75.Chain(100.0, 1.0, day.plusDays(7), mapOf(("C" to 100.0) to LiqK75.Leg(DoubleArray(375) { 2.0 }, DoubleArray(375), DoubleArray(375))))
        assertTrue(LiqK75.atmIvAt(ch, DoubleArray(375) { 100.0 }, day, -1).isNaN())
        assertTrue(LiqK75.atmIvAt(ch, DoubleArray(375) { Double.NaN }, day, 10).isNaN())
        assertTrue(LiqK75.atmIvAt(ch, DoubleArray(375) { 150.0 }, day, 10).isNaN(), "the ATM is not one of the strikes read")
        assertTrue(LiqK75.atmIvAt(ch, DoubleArray(375) { 100.0 }, day, 10).isFinite(), "the call alone solves")
        assertTrue(LiqK75.straddleAt(ch, DoubleArray(375) { 100.0 }, 10).isNaN(), "no put: no straddle")
        assertTrue(LiqK75.straddleAt(ch, DoubleArray(375) { 100.0 }, 400).isNaN())
        assertTrue(LiqK75.straddleAt(ch, DoubleArray(375) { 150.0 }, 10).isNaN())
        assertEquals(LiqK75.WHY_STOP, LiqK75.whyAt(null, 100.0, null, 30))
        assertEquals(LiqK75.WHY_LOCK, LiqK75.whyAt(100.5, 100.0, null, 30), "a stop at or above the fill is the lock's")
        assertEquals(LiqK75.WHY_STOP, LiqK75.whyAt(99.0, 100.0, 101.0, 30))
        assertNull(LiqK75.lockLevel(100.0, null, 30))
        assertNull(LiqK75.lockLevel(100.0, Double.NaN, 30))
        assertNull(LiqK75.disasterStop(-1.0))
        assertNull(LiqK75.disasterStop(Double.POSITIVE_INFINITY))
        assertEquals(LiqK75.firstTrigger(100.0, 1), LiqK75.firstTrigger(100.0, 0), "a lot of 0 counts as 1")
        assertTrue(abs(LiqK75.atm(54_149.9, 100.0) - 54_100.0) < 1e-9)
        assertEquals(54_200.0, LiqK75.atm(54_150.0, 100.0), "halves up, as the research's floor(x / step + 0.5)")
        assertNull(LiqK75.whyWords(null))
        assertEquals("${LiqK75.WHY_TIME} (${LiqK75.STATUS})", LiqK75.whyWords(LiqK75.WHY_TIME))
        assertEquals("${LiqK75.WHY_STOP} (${LiqK75.STATUS})", LiqK75.whyWords(LiqK75.WHY_STOP))
    }

    /** One signal's inputs with [f] changing them (the base: a fuzz case with all data there). */
    private fun one(f: (LiqK75.Input) -> LiqK75.Input = { it }): DoubleArray = LiqK75.features(f(input(Random(11), 10)))

    private fun copy(x: LiqK75.Input, side: Int = x.side, t: Int = x.t, bars: List<Bar> = x.bars, target: Double? = x.target,
                     today: PassedArms.DayBars = x.today, prevClose: Double = x.prevClose, prevHigh: Double = x.prevHigh, prevLow: Double = x.prevLow,
                     vix: DoubleArray? = x.vixToday, vixPrev: Double = x.vixPrevClose, vixDaily: List<Double> = x.vixDaily,
                     chain: LiqK75.Chain? = x.chain, expiries: List<LocalDate> = x.expiries, lot: Int = x.lotQty, und: String = x.und,
                     date: LocalDate = x.date) =
        LiqK75.Input(und, date, x.tf, side, t, bars, x.level, target, today, prevClose, prevHigh, prevLow, vix, vixPrev, vixDaily, chain, expiries,
            x.isSession, lot)

    private fun f(name: String, a: DoubleArray) = a[LiqK75Model.FEATURES.indexOf(name)]

    @Test fun eachInputsUnknowns() {
        // no bars at all: no signal bar - its own inputs unknown, the rest still worked out
        val nb = one { copy(it, bars = emptyList()) }
        assertTrue(f("opp_wick", nb).isNaN() && f("book_atr_pct", nb).isNaN() && f("sweep_atr", nb).isNaN() && f("pool_found", nb) == 0.0)
        // the session before unknown or broken
        assertTrue(f("prev_range", one { copy(it, prevHigh = Double.NaN) }).isNaN())
        assertTrue(f("prev_range", one { copy(it, prevLow = Double.NaN) }).isNaN())
        assertTrue(f("prev_range", one { copy(it, prevClose = 0.0) }).isNaN())
        assertTrue(f("gap_dir", one { copy(it, prevClose = 0.0) }).isNaN())
        // VIX: yesterday's close 0, no minutes today, too few sessions for the regime; an even and an odd count of sessions
        assertTrue(f("vix_chg", one { copy(it, vixPrev = 0.0) }).isNaN())
        assertTrue(f("vix", one { copy(it, vix = null) }).isNaN() && f("vix_regime", one { copy(it, vix = null) }).isNaN())
        assertTrue(f("vix_regime", one { copy(it, vixDaily = List(9) { 14.0 }) }).isNaN())
        val vx = DoubleArray(375) { 15.0 }
        assertEquals(15.0 / 13.5, f("vix_regime", one { copy(it, vix = vx, vixDaily = List(5) { 13.0 } + List(5) { 14.0 }) }), 1e-12)
        assertEquals(15.0 / 14.0, f("vix_regime", one { copy(it, vix = vx, vixDaily = List(5) { 13.0 } + List(6) { 14.0 }) }), 1e-12)
        // no expiry known: the days to expiry and the monthly flag unknown; an expiry with a later one in its month is not monthly
        val ne = one { copy(it, expiries = emptyList()) }
        assertTrue(f("dte", ne).isNaN() && f("monthly_expiry", ne).isNaN())
        assertEquals(0.0, f("monthly_expiry", one { copy(it, expiries = listOf(LocalDate.of(2026, 6, 9), LocalDate.of(2026, 6, 30))) }))
        // before the SEBI change: era 0; an index with no higher timeframe of its own takes 15 minutes
        assertEquals(0.0, f("era_post", one { copy(it, date = LocalDate.of(2024, 11, 19)) }))
        assertTrue(f("htf_agree", one { copy(it, und = "BANKEX") }).isFinite())
        // the day's first minutes: no returns, no higher-timeframe bar yet, no 09:20 anchor
        val early = one { copy(it, t = 2) }
        assertTrue(f("ret5_dir", early).isNaN() && f("htf_agree", early).isNaN() && f("atm_iv_chg", early).isNaN() && f("strad_vs_0920", early).isNaN())
        // every minute missing: no sub-bar order, no higher-timeframe bar, no range, no semi-volatility
        val holes = PassedArms.DayBars(day, DoubleArray(375) { Double.NaN }, DoubleArray(375) { Double.NaN }, DoubleArray(375) { Double.NaN },
            DoubleArray(375) { Double.NaN })
        val nd = one { copy(it, today = holes) }
        assertTrue(f("subbar_gap", nd).isNaN() && f("htf_agree", nd).isNaN() && f("day_range", nd).isNaN() && f("fk_semi30", nd).isNaN())
        // the options: none read; the ATM legs missing (no volume, no OI set); a lot of 0 (no lots)
        val nc = one { copy(it, chain = null) }
        assertTrue(listOf("atm_iv", "fk_semi30", "pcr3", "oi_chg15_own", "opt_vol5_lots").all { n -> f(n, nc).isNaN() })
        val ch = input(Random(11), 10).chain!!
        val noOwn = one { copy(it, chain = LiqK75.Chain(ch.k0, ch.step, ch.expiry, ch.legs - ("C" to ch.k0) - ("P" to ch.k0))) }
        assertTrue(f("opt_vol5_lots", noOwn).isNaN() && f("pcr3", noOwn).isNaN())
        assertEquals(-1.0, f("side", one { copy(it, side = -1) }))
        assertTrue(f("opt_vol5_lots", one { copy(it, lot = 0) }).isNaN())
        // a put with no target ahead: no room, the flag set
        val nt = one { copy(it, side = -1, target = null) }
        assertTrue(f("target_atr", nt).isNaN() && f("no_target", nt) == 1.0)
    }

    @Test fun theModelsGuardsAndThePiecesOnBrokenNumbers() {
        kotlin.test.assertFailsWith<IllegalArgumentException> { LiqK75.score(DoubleArray(3)) }
        assertFalse(LiqK75.skipped(null))
        assertNull(LiqK75.whyWords("stop")); assertNull(LiqK75.whyWords("time_stop"))
        assertEquals("${LiqK75.WHY_LOCK} (${LiqK75.STATUS})", LiqK75.whyWords(LiqK75.WHY_LOCK))
        assertNull(LiqK75.disasterStop(0.06), "a fill too small for a tick under it")
        assertNull(LiqK75.disasterStop(Double.NaN))
        assertTrue(LiqK75.words(0.0, 30).contains("0.00"))
        assertTrue(LiqK75.volRatio(Double.NaN, 10.0).isNaN()); assertTrue(LiqK75.volRatio(10.0, -1.0).isNaN())
        assertNull(LiqK75.gatePasses(Double.POSITIVE_INFINITY))
        assertTrue(LiqK75.semiVolPct(DoubleArray(40) { if (it % 3 == 0) 0.0 else 100.0 + it }, 39, -1).isFinite())
        assertTrue(LiqK75.parkinsonRvPct(DoubleArray(40) { if (it % 4 == 0) Double.NaN else 101.0 }, DoubleArray(40) { if (it % 5 == 0) -1.0 else 100.0 }, 39).isFinite())
        assertTrue(LiqK75.parkinsonRvPct(DoubleArray(40) { 99.0 }, DoubleArray(40) { 100.0 }, 39).isNaN(), "a high under the low is never valid")
        for (b in listOf(Bar(day.atTime(10, 0), Double.NaN, 6.0, 4.0, 5.0), Bar(day.atTime(10, 0), 5.0, Double.NaN, 4.0, 5.0),
                Bar(day.atTime(10, 0), 5.0, 6.0, Double.NaN, 5.0), Bar(day.atTime(10, 0), 5.0, 6.0, 4.0, Double.NaN)))
            assertTrue(LiqK75.opposingWick(b, 1).isNaN())
        // the ATM IV and the straddle on a missing or unsolvable print
        val k = 100.0
        val legs = mapOf(("C" to k) to LiqK75.Leg(DoubleArray(375) { if (it == 10) Double.NaN else 0.01 }, DoubleArray(375), DoubleArray(375)),
            ("P" to k) to LiqK75.Leg(DoubleArray(375) { 2.0 }, DoubleArray(375), DoubleArray(375)))
        val ch = LiqK75.Chain(k, 1.0, day.plusDays(7), legs)
        val closes = DoubleArray(375) { 100.0 }
        assertTrue(LiqK75.atmIvAt(ch, closes, day, 10).isFinite(), "the put alone")
        assertTrue(LiqK75.atmIvAt(ch, DoubleArray(375) { 103.0 }, day, 20).isNaN(), "the ATM moved off the strikes read")
        assertTrue(LiqK75.straddleAt(ch, closes, 10).isNaN(), "the call's print missing")
        assertTrue(LiqK75.straddleAt(ch, DoubleArray(375) { -1.0 }, 10).isNaN())
        assertTrue(LiqK75.straddleAt(ch, closes, 11).isFinite())
        val onlyPut = LiqK75.Chain(k, 1.0, day.plusDays(7), mapOf(("P" to k) to legs.getValue("P" to k)))
        assertTrue(LiqK75.straddleAt(onlyPut, closes, 11).isNaN(), "no call: no straddle")
    }

    @Test fun theExitsLockAndOpenGaps() {
        val n = 375
        val o = DoubleArray(n) { 100.0 }; val h = DoubleArray(n) { 100.2 }; val l = DoubleArray(n) { 99.8 }; val c = DoubleArray(n) { 100.0 }
        // the entry minute has no print: filled at the next one's open
        o[100] = Double.NaN
        // up 30 (+Rs 900 a lot of 30): +Rs 500 locked (100 + 16.67), then a gap under it: sold at that open, the lock's sale
        for (r in 103..105) { o[r] = 130.0; h[r] = 130.5; l[r] = 129.5; c[r] = 130.0 }
        for (r in 106 until n) { o[r] = 110.0; h[r] = 110.5; l[r] = 109.5; c[r] = 110.0 }
        val s = LiqK75.simulate(o, h, l, c, 100, 350, 30)!!
        assertEquals(101, s.fillRow)
        assertEquals(LiqK75.WHY_LOCK, s.why); assertEquals(110.0, s.exit); assertEquals(106, s.exitRow)
        // the price at the lock with the minute opening above it: sold at the lock
        val o2 = o.copyOf().also { for (r in 106 until n) it[r] = 120.0 }
        val l2 = l.copyOf().also { for (r in 106 until n) it[r] = 115.0 }
        val s2 = LiqK75.simulate(o2, h, l2, c, 100, 350, 30)!!
        assertEquals(LiqK75.WHY_LOCK, s2.why); assertEquals(Math.rint((100.0 + 500.0 / 30) * 100) / 100, s2.exit)
        // a square-off past the minutes kept: the last close
        val sq = LiqK75.simulate(DoubleArray(10) { 50.0 }, DoubleArray(10) { 50.1 }, DoubleArray(10) { 49.9 }, DoubleArray(10) { 50.0 }, 2, 10, 30)!!
        assertEquals("missing", sq.why); assertEquals(50.0, sq.exit)
    }

    @Test fun theFillAndTheStopOnOddOpens() {
        val n = 375
        val h = DoubleArray(n) { 100.2 }; val l = DoubleArray(n) { 99.8 }; val c = DoubleArray(n) { 100.0 }
        // a zero open, then an unprinted one: filled at the third minute's open
        val o = DoubleArray(n) { 100.0 }.also { it[100] = 0.0; it[101] = Double.NaN; it[102] = 101.0 }
        assertEquals(102, LiqK75.simulate(o, h, l, c, 100, 350, 30)!!.fillRow)
        // all three fill minutes open at zero or below: not filled; the square-off inside them: not filled either
        val z = DoubleArray(n) { 100.0 }.also { it[100] = 0.0; it[101] = -1.0; it[102] = 0.0 }
        assertNull(LiqK75.simulate(z, h, l, c, 100, 350, 30))
        assertNull(LiqK75.simulate(z, h, l, c, 100, 102, 30))
        // the minute that falls through the disaster stop has no open printed: sold at the stop's level
        val o2 = DoubleArray(n) { 100.0 }.also { it[105] = Double.NaN }
        val l2 = l.copyOf().also { it[105] = 5.0 }
        val d = LiqK75.simulate(o2, h, l2, c, 100, 350, 30)!!
        assertEquals(LiqK75.WHY_STOP, d.why); assertEquals(20.0, d.exit); assertEquals(105, d.exitRow)
    }

    /** Review, 1 Dec: the days R199 never had, and the small pieces' last branches. */
    @Test fun theDaysNeverResearchedAndTheLastBranches() {
        // a session may still reach 300 minutes while no more than 75 are missing
        assertTrue(LiqK75.sessionMayReach(229, 230)); assertTrue(LiqK75.sessionMayReach(229, 155)); assertFalse(LiqK75.sessionMayReach(229, 154))
        assertTrue(LiqK75.sessionMayReach(0, 0), "the first minute missing: 1 of 75"); assertFalse(LiqK75.sessionMayReach(374, 299))
        for (w in listOf(LiqK75.EXPIRY_DAY, LiqK75.SHORT_SESSION)) { assertTrue(w.startsWith(LiqK75.DIAG) && w.contains("never researched"), w); assertFalse(w.contains("₹")) }
        assertEquals(6, LiqK75.Kind.values().size); assertEquals(LiqK75.Kind.DAY, LiqK75.Kind.valueOf("DAY"))
        // lastValid: none, a row past the end, the day's start, only positives
        assertTrue(LiqK75.lastValid(null, 5, 3, false).isNaN())
        assertTrue(LiqK75.lastValid(doubleArrayOf(1.0), -1, 3, false).isNaN())
        assertEquals(2.0, LiqK75.lastValid(doubleArrayOf(1.0, 2.0), 10, 20, false))
        assertTrue(LiqK75.lastValid(doubleArrayOf(1.0, 2.0), 10, 3, false).isNaN(), "the rows looked back at are past its end")
        assertEquals(1.0, LiqK75.lastValid(doubleArrayOf(1.0, 0.0, Double.NaN), 2, 3, true))
        assertEquals(0.0, LiqK75.lastValid(doubleArrayOf(1.0, 0.0, Double.NaN), 2, 3, false))
        // the ATM IV and the straddle: a row before the day or past it, no index price, a strike not read, one side missing
        val k = 54_000.0
        val leg = LiqK75.Leg(DoubleArray(375) { 300.0 }, DoubleArray(375) { 1.0 }, DoubleArray(375) { 1.0 })
        val both = LiqK75.Chain(k, 100.0, day.plusDays(7), mapOf(("C" to k) to leg, ("P" to k) to leg))
        val callOnly = LiqK75.Chain(k, 100.0, day.plusDays(7), mapOf(("C" to k) to leg))
        val closes = DoubleArray(375) { k }
        for (row in listOf(-1, 375, 400)) { assertTrue(LiqK75.atmIvAt(both, closes, day, row).isNaN()); assertTrue(LiqK75.straddleAt(both, closes, row).isNaN()) }
        val holes = DoubleArray(375) { if (it == 10) Double.NaN else if (it == 11) 0.0 else if (it == 12) 60_000.0 else k }
        for (row in 10..12) { assertTrue(LiqK75.atmIvAt(both, holes, day, row).isNaN(), "row $row"); assertTrue(LiqK75.straddleAt(both, holes, row).isNaN(), "row $row") }
        assertTrue(LiqK75.straddleAt(callOnly, closes, 50).isNaN(), "no put: no straddle")
        assertTrue(LiqK75.straddleAt(LiqK75.Chain(k, 100.0, day.plusDays(7), mapOf(("P" to k) to leg)), closes, 50).isNaN(), "no call: no straddle")
        assertTrue(LiqK75.atmIvAt(callOnly, closes, day, 50).isFinite(), "the call alone gives the IV")
        assertEquals(600.0 / k * 100.0, LiqK75.straddleAt(both, closes, 50), 1e-12)
        val nanPut = LiqK75.Chain(k, 100.0, day.plusDays(7), mapOf(("C" to k) to leg, ("P" to k) to LiqK75.Leg(DoubleArray(375) { Double.NaN }, DoubleArray(375), DoubleArray(375))))
        assertTrue(LiqK75.straddleAt(nanPut, closes, 50).isNaN())
        // the volatility pieces' unknowns
        assertTrue(LiqK75.semiVolPct(closes, 50, 0).isNaN()); assertTrue(LiqK75.semiVolPct(closes, -1, 1).isNaN())
        assertTrue(LiqK75.semiVolPct(DoubleArray(375) { Double.NaN }.also { it[3] = 1.0 }, 100, 1).isNaN())
        assertTrue(LiqK75.parkinsonRvPct(closes, closes, -1).isNaN())
        assertTrue(LiqK75.parkinsonRvPct(DoubleArray(375) { 1.0 }, DoubleArray(375) { 2.0 }, 100).isNaN(), "a high under its low is no minute")
        // the inputs at the day's first minutes: no completed higher-frame bar yet, the minutes all unprinted
        val x = input(Random(11), 10)
        val dark = PassedArms.DayBars(day, DoubleArray(375) { Double.NaN }, DoubleArray(375) { Double.NaN }, DoubleArray(375) { Double.NaN }, DoubleArray(375) { Double.NaN })
        for (t in listOf(0, 1, 14, 29, 60)) {
            val f = LiqK75.features(LiqK75.Input(x.und, x.date, 30, 1, t, x.bars, x.level, x.target, dark, x.prevClose, x.prevHigh, x.prevLow,
                x.vixToday, x.vixPrevClose, x.vixDaily, x.chain, x.expiries, x.isSession, x.lotQty))
            assertEquals(LiqK75Model.FEATURES.size, f.size)
            assertTrue(LiqK75.score(f).isFinite(), "unknown inputs take their medians: scored")
        }
        // the exit's square-off: its own open, the next printed within 3 minutes, or none (the last close) - and a square-off past the day
        val n = 375
        val o = DoubleArray(n) { 100.0 }; val h = DoubleArray(n) { 100.2 }; val l = DoubleArray(n) { 99.8 }; val c = DoubleArray(n) { 100.0 }
        assertEquals("square_off", LiqK75.simulate(o, h, l, c, 100, 110, 30)!!.why)
        assertEquals(100.0, LiqK75.simulate(o, h, l, c, 100, 110, 30)!!.exit)
        val oGap = o.copyOf().also { it[110] = Double.NaN; it[111] = Double.NaN; it[112] = Double.NaN; it[113] = 97.0 }
        assertEquals(97.0, LiqK75.simulate(oGap, h, l, c, 100, 110, 30)!!.exit, "the third printed open after the square-off")
        val short = LiqK75.simulate(DoubleArray(20) { 50.0 }, DoubleArray(20) { 50.1 }, DoubleArray(20) { 49.9 }, DoubleArray(20) { 50.0 }, 2, 20, 30)!!
        assertEquals("missing", short.why); assertEquals(20, short.exitRow)
        // the stop's and the lock's edges
        for (bad in listOf(0.0, -5.0, Double.NaN, Double.POSITIVE_INFINITY)) assertNull(LiqK75.disasterStop(bad))
        assertNull(LiqK75.disasterStop(0.1), "a premium too cheap for a stop a tick under 20% of it")
        assertNull(LiqK75.lockLevel(100.0, null, 30)); assertNull(LiqK75.lockLevel(100.0, 110.0, 30), "+300 a lot: not yet")
        assertEquals(LiqK75.WHY_STOP, LiqK75.whyAt(null, 100.0, 200.0, 30))
        assertEquals(LiqK75.WHY_LOCK, LiqK75.whyAt(100.0, 100.0, null, 30), "a stop at the fill is a lock's")
        assertEquals(LiqK75.WHY_STOP, LiqK75.whyAt(20.0, 100.0, null, 30))
        assertEquals("${LiqK75.WHY_TIME} (${LiqK75.STATUS})", LiqK75.whyWords(LiqK75.WHY_TIME))
        assertEquals("${LiqK75.WHY_STOP} (${LiqK75.STATUS})", LiqK75.whyWords(LiqK75.WHY_STOP))
        assertEquals(LiqK75.disasterStop(100.0), LiqK75.stopAt(100.0, null, 30))
        assertEquals(LiqK75.lockLevel(100.0, 130.0, 30), LiqK75.stopAt(100.0, 130.0, 30))
    }

    /** Review, 1 Dec: each unknown of the bar pieces and the day's levels, one at a time. */
    @Test fun eachBarUnknownAndEachDayLevelUnknown() {
        val bar = Bar(day.atTime(10, 0), 100.0, 103.0, 99.0, 101.0)
        assertEquals((103.0 - 101.0) / 4.0, LiqK75.opposingWick(bar, 1), 1e-12)
        assertEquals((100.0 - 99.0) / 4.0, LiqK75.opposingWick(bar, -1), 1e-12)
        assertTrue(LiqK75.opposingWick(bar, 0).isNaN())
        for (b in listOf(bar.copy(open = Double.NaN), bar.copy(high = Double.NaN), bar.copy(low = Double.NaN), bar.copy(close = Double.NaN),
            bar.copy(high = 99.0))) assertTrue(LiqK75.opposingWick(b, 1).isNaN(), "$b")
        val flat = (0..20).map { Bar(day.atTime(9, 15).plusMinutes(it * 5L), 100.0, 100.0, 100.0, 100.0) }
        assertTrue(LiqK75.bookAtr(flat).isNaN(), "a zero range: unknown")
        assertTrue(LiqK75.bookAtr(flat.take(10)).isNaN(), "too few bars")
        assertTrue(LiqK75.volRatio(Double.NaN, 10.0).isNaN()); assertTrue(LiqK75.volRatio(10.0, Double.POSITIVE_INFINITY).isNaN())
        assertFalse(LiqK75.skipped(null)); assertFalse(LiqK75.skipped(Double.NaN)); assertTrue(LiqK75.skipped(LiqK75Model.CUT - 1e-9))
        assertFalse(LiqK75.skipped(LiqK75Model.CUT))
        assertEquals(LiqK75.WHY_LOCK, LiqK75.whyAt(105.0, 100.0, 200.0, 30), "over the fill though under the lock earned: a lock's")
        assertEquals(LiqK75.WHY_STOP, LiqK75.whyAt(90.0, 100.0, 200.0, 30))
        val pf = LiqK75.poolFacts(flat + flat.map { it.copy(start = it.start.plusDays(1)) } + flat.map { it.copy(start = it.start.plusDays(2)) }, 1, 12_345.0)
        assertEquals(0.0, pf[4], "no pool at that level"); assertTrue(pf[0].isNaN())
        // the day's levels: each unknown alone leaves its own input unknown and the rest known
        val x = input(Random(11), 10)
        fun with(level: Double = x.level, prevClose: Double = x.prevClose, prevHigh: Double = x.prevHigh, prevLow: Double = x.prevLow,
                 lot: Int = x.lotQty, daily: List<Double> = x.vixDaily, expiries: List<LocalDate> = x.expiries) =
            LiqK75.features(LiqK75.Input(x.und, x.date, x.tf, x.side, x.t, x.bars, level, x.target, x.today, prevClose, prevHigh, prevLow, x.vixToday,
                x.vixPrevClose, daily, x.chain, expiries, x.isSession, lot))
        fun at(f: DoubleArray, n: String) = f[LiqK75Model.FEATURES.indexOf(n)]
        val base = with()
        assertTrue(at(base, "break_atr").isFinite() && at(base, "prev_range").isFinite() && at(base, "gap_dir").isFinite())
        assertTrue(at(with(level = Double.NaN), "break_atr").isNaN())
        for (f in listOf(with(prevHigh = Double.NaN), with(prevLow = Double.NaN), with(prevClose = Double.NaN), with(prevClose = 0.0)))
            assertTrue(at(f, "prev_range").isNaN())
        assertTrue(at(with(prevClose = -1.0), "gap_dir").isNaN())
        assertTrue(at(with(daily = (1..9).map { 13.0 }), "vix_regime").isNaN(), "under 10 earlier sessions")
        assertTrue(at(with(daily = (1..30).map { if (it % 2 == 0) Double.NaN else 13.0 }), "vix_regime").isFinite(), "15 known of 30")
        assertTrue(at(with(lot = 0), "opt_vol5_lots").isNaN())
        assertTrue(at(with(expiries = listOf(day.minusDays(3))), "monthly_expiry").isNaN(), "no expiry from today on")
    }

    @Test fun moreUnknownsOnTheMinutesAndTheOptions() {
        val x = input(Random(11), 10)
        // the closes all missing but the highs and lows printed: no range, no distance, no move
        val d = x.today
        val noClose = PassedArms.DayBars(day, d.o, d.h, d.l, DoubleArray(375) { Double.NaN })
        val a = one { copy(it, today = noClose) }
        assertTrue(f("day_range", a).isNaN() && f("dist_low", a).isNaN() && f("ret15_dir", a).isNaN())
        // the day's first open missing: no gap
        val noOpen = PassedArms.DayBars(day, d.o.copyOf().also { it[0] = Double.NaN }, d.h, d.l, d.c)
        assertTrue(f("gap_dir", one { copy(it, today = noOpen) }).isNaN())
        // VIX printed nowhere: its level and change unknown
        val v = one { copy(it, vix = DoubleArray(375) { Double.NaN }) }
        assertTrue(f("vix", v).isNaN() && f("vix_chg", v).isNaN() && f("vix_regime", v).isNaN())
        // every option's OI at 0 (no positive print): the OI changes and the put-call ratio unknown
        val ch = x.chain!!
        val zeroOi = LiqK75.Chain(ch.k0, ch.step, ch.expiry, ch.legs.mapValues { (_, g) -> LiqK75.Leg(g.close, g.volume, DoubleArray(375)) })
        val z = one { copy(it, chain = zeroOi) }
        assertTrue(f("oi_chg15_own", z).isNaN() && f("oi_chg30_opp", z).isNaN() && f("pcr3", z).isNaN())
        // every option's volume missing: no 5-minute volume
        val noVol = LiqK75.Chain(ch.k0, ch.step, ch.expiry, ch.legs.mapValues { (_, g) -> LiqK75.Leg(g.close, DoubleArray(375) { Double.NaN }, g.oi) })
        assertTrue(f("opt_vol5_lots", one { copy(it, chain = noVol) }).isNaN())
        // the straddle: the put's print missing at the minute; the ATM off the strikes read
        val k = 100.0
        val both = LiqK75.Chain(k, 1.0, day.plusDays(7), mapOf(("C" to k) to LiqK75.Leg(DoubleArray(375) { 2.0 }, DoubleArray(375), DoubleArray(375)),
            ("P" to k) to LiqK75.Leg(DoubleArray(375) { if (it == 12) Double.NaN else 2.0 }, DoubleArray(375), DoubleArray(375))))
        assertTrue(LiqK75.straddleAt(both, DoubleArray(375) { 100.0 }, 12).isNaN())
        assertEquals(4.0, LiqK75.straddleAt(both, DoubleArray(375) { 100.0 }, 13), 1e-12)
        assertTrue(LiqK75.straddleAt(both, DoubleArray(375) { 110.0 }, 13).isNaN())
        // the ATM IV with no usable print (a price of 0) on either side: unknown
        val deep = LiqK75.Chain(k, 1.0, day.plusDays(7), mapOf(("C" to k) to LiqK75.Leg(DoubleArray(375) { 0.0 }, DoubleArray(375), DoubleArray(375)),
            ("P" to k) to LiqK75.Leg(DoubleArray(375) { 0.0 }, DoubleArray(375), DoubleArray(375))))
        assertTrue(LiqK75.atmIvAt(deep, DoubleArray(375) { 100.4 }, day, 13).isNaN())
    }
}
