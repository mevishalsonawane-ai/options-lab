package com.optionslab.engine.orb

import com.optionslab.engine.sandbox.SandboxCosts
import java.math.BigDecimal
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import kotlin.math.floor
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * "R51 V3: step lock 45 + breadth gate" ([R51V3], Boss's exception, 1 Dec 2026).
 *  - The exit walk ([PassedArms.exitOnBars] with its rupee step lock) against the research's own pricing (android/tools/r51_v3_fixture.py
 *    exit: research/hunt/r207_r52_winrate65/r207sim.py `price` with geo(money=1, stop_f=0.30, rs_arm=1000, rs_step=500, tgt_rs=0,
 *    tmax=45), at R51's entry rows through the day) - every exit's minute, reason, price and net; then its edges.
 *  - The gate ([R51V3.breadth15]) against R200's breadth_count on synthetic five-index bars (the fixture's breadth part), then its edges:
 *    unknown, the day start, an index under 20 bars, the same index twice, the breaking index itself, a late bar.
 */
class R51V3Test {
    private fun fx(name: String): Map<String, Any?> {
        @Suppress("UNCHECKED_CAST")
        return MiniJson.parse(javaClass.getResourceAsStream("/r51v3/$name.json")!!.bufferedReader().readText()) as Map<String, Any?>
    }

    private fun arr(x: Any?, r0: Int): DoubleArray {
        val l = (x as List<*>).map { (it as Double?) ?: Double.NaN }
        return DoubleArray(PassedArms.Session.N) { if (it >= r0 && it - r0 < l.size) l[it - r0] else Double.NaN }
    }

    // ---- the research's fills (r206sim: R29's half-spread ticks from the 5 minutes' volume), for the parity only -----------------
    private fun r2(x: Double) = Math.rint(x * 100.0) / 100.0
    private fun vol5(v: DoubleArray, r: Int, qty: Double): Double { var s = 0.0; for (j in maxOf(r - 4, 0)..r) if (j >= 0 && j < v.size && !v[j].isNaN()) s += v[j]; return s / qty }
    private fun ticks(lots: Double) = if (lots >= 20.0) 1.0 else if (lots > 0.0) 2.0 else 4.0

    private fun at(day: LocalDate, row: Int): LocalDateTime = day.atTime(PassedArms.Session.time(row))

    private fun bars(day: LocalDate, o: DoubleArray, h: DoubleArray, l: DoubleArray, c: DoubleArray): List<Bar> =
        o.indices.filter { !l[it].isNaN() && !h[it].isNaN() && !o[it].isNaN() && !c[it].isNaN() }.map { Bar(at(day, it), o[it], h[it], l[it], c[it]) }

    /** The app's walk as its exit look runs it: once a minute after the entry minute, the first exit it finds. */
    private fun walk(entry: Double, entryMinute: LocalDateTime, bars: List<Bar>, qty: Int, until: LocalDateTime): PassedArms.Exit? {
        var now = entryMinute.plusMinutes(1)
        while (!now.isAfter(until)) {
            PassedArms.exitOnBars(entry, entryMinute, bars, null, now, R51V3.exits(qty)).exit?.let { return it }
            now = now.plusMinutes(1)
        }
        return null
    }

    @Suppress("UNCHECKED_CAST")
    @Test fun everyExitAndNetIsTheResearchs() {
        val f = fx("exit")
        val rule = f["rule"] as Map<String, Any?>
        assertEquals(R51V3.STOP, rule["stop"] as Double)
        assertEquals(R51V3.ARM, rule["rs_arm"] as Double)
        assertEquals(R51V3.STEP, rule["rs_step"] as Double)
        assertEquals(R51V3.TMAX, (rule["tmax"] as Double).toInt())
        assertEquals(DonchianArm.SQUARE_OFF, PassedArms.Session.time((rule["sq"] as Double).toInt()), "the research's square-off is R51's 15:15")
        val tk = rule["tk"] as Double
        val cases = f["cases"] as List<Map<String, Any?>>
        val seen = HashSet<String>()
        val rows = HashSet<Int>()
        for ((i, k) in cases.withIndex()) {
            val day = LocalDate.parse(k["day"] as String)
            val qty = (k["qty"] as Double).toInt()
            val e = (k["e"] as Double).toInt()
            val r0 = (k["r0"] as Double).toInt()
            val o = arr(k["o"], r0); val h = arr(k["h"], r0); val l = arr(k["l"], r0); val c = arr(k["c"], r0); val v = arr(k["v"], r0)
            val why = k["why"] as String
            seen += why; rows += e
            // The fill: the first open in the entry minute or the 2 after it (R51's fill window, [DonchianArm.FILL_SLACK_MINUTES]).
            val ef = (e..e + DonchianArm.FILL_SLACK_MINUTES.toInt()).firstOrNull { !o[it].isNaN() && o[it] > 0 } ?: -1
            assertEquals((k["ef"] as Double).toInt(), ef, "case $i: the fill row")
            if (ef < 0) { assertEquals("nofill", why, "case $i"); continue }
            val e0 = o[ef]
            assertEquals(k["E"] as Double, e0, 1e-9, "case $i: E")
            val realE = r2(e0 * 1.0005) + tk * ticks(vol5(v, ef - 1, qty.toDouble())) * 0.05
            assertEquals(k["real_e"] as Double, realE, 1e-9, "case $i: real fill")
            val x = walk(e0, at(day, ef), bars(day, o, h, l, c), qty, at(day, ef + R51V3.TMAX + 1))
            assertNotNull(x, "case $i: an exit by the time stop at the latest")
            val wantRow = (k["xr"] as Double).toInt()
            val (gotWhy, gotRow, realX) = when (x.kind) {
                PassedArms.ExitKind.STOP, PassedArms.ExitKind.LOCK -> {
                    val m = PassedArms.Session.row(x.at.toLocalTime())
                    Triple(if (x.kind == PassedArms.ExitKind.STOP) "stop" else "lock", m,
                        maxOf(r2(x.price * 0.999) - 2.0 * tk * ticks(vol5(v, m - 1, qty.toDouble())) * 0.05, 0.0))
                }
                PassedArms.ExitKind.TIME -> {
                    // Sold at the close of the 45th minute (at = the minute after it); its minute missing: the last close (the research's "missing").
                    val m = PassedArms.Session.row(x.at.toLocalTime()) - 1
                    val missing = l[m].isNaN()
                    Triple(if (missing) "missing" else "time", m, maxOf(r2(x.price * 0.9995) - tk * ticks(vol5(v, m, qty.toDouble())) * 0.05, 0.0))
                }
                else -> error("case $i: unexpected ${x.kind}")
            }
            assertEquals(why, gotWhy, "case $i: the reason")
            assertEquals(wantRow, gotRow, "case $i: the exit minute")
            assertEquals(k["real_x"] as Double, realX, 1e-6, "case $i: the exit price")
            val charges = SandboxCosts.charge("BUY", BigDecimal(realE), qty).toDouble() + SandboxCosts.charge("SELL", BigDecimal(realX), qty).toDouble()
            assertEquals(k["net"] as Double, (realX - realE) * qty - charges, 0.011, "case $i: the net")
        }
        assertTrue(seen.containsAll(listOf("stop", "lock", "time", "missing", "nofill")), "the fixture has every kind of exit: $seen")
        assertTrue(rows.size >= 5, "entries through the day: $rows")
    }

    // ---- the exit's edges ----------------------------------------------------------------------------------------------------------

    private val day = LocalDate.of(2026, 12, 2)
    private val entryMin = day.atTime(11, 0)
    private fun bar(min: Int, o: Double, h: Double, l: Double, c: Double) = Bar(entryMin.plusMinutes(min.toLong()), o, h, l, c)
    private fun flat(from: Int, to: Int, p: Double) = (from..to).map { bar(it, p, p, p, p) }

    @Test fun itsExitsAreTheRuleAndNoneOfR51sOwn() {
        val x = R51V3.exits(65)
        assertEquals(0.30, x.stop)
        assertNull(x.target, "no target (R51's +30% is off)")
        assertEquals(45, x.tmaxMinutes)
        assertTrue(x.steps.isEmpty(), "no L25 / R64 ladder")
        assertNull(x.noProgress)
        assertNull(x.stepTrail, "no V4 / V5")
        assertEquals(DonchianArm.SQUARE_OFF, x.squareOff)
        assertEquals(65, x.rsLock!!.qty)
        assertEquals(1000.0, x.rsLock!!.arm); assertEquals(500.0, x.rsLock!!.step)
        assertEquals(1, R51V3.exits(0).rsLock!!.qty, "a quantity never under 1")
        assertTrue(R51V3.covers(DonchianArm.SOURCE))
        assertFalse(R51V3.covers(BreadthDonchianArm.SOURCE) || R51V3.covers(OovArm.SOURCE), "R51 only, by source")
        assertTrue(R51V3.SWITCH.contains("failed gates, Boss's exception, 1 Dec"))
        assertTrue(R51V3.LABEL.contains("failed gates, Boss's exception"))
        assertEquals(1, R51V3.LOTS)
        assertTrue(R51V3.RECORD.contains("1,680 trades") && R51V3.RECORD.contains("69.0%") && R51V3.RECORD.contains("32%"))
        // Its live exit word is its own, never V5's, and shown with its label.
        assertTrue(R51V3.WHY_LOCK != StepTrail.WHY_LOCK && !StepTrail.isRuleWhy(R51V3.WHY_LOCK))
        assertEquals("R51 V3 step lock (failed gates, Boss's exception)", R51V3.whyWords(R51V3.WHY_LOCK))
        assertNull(R51V3.whyWords(StepTrail.WHY_LOCK)); assertNull(R51V3.whyWords(null))
    }

    @Test fun theLockStepsAndActsOnlyFromTheNextMinute() {
        val q = 65
        val lv = { best: Double -> R51V3.exits(q).rsLock!!.level(100.0, best) }
        assertNull(lv(100.0 + 999.0 / q))
        assertEquals(100.0 + 500.0 / q, lv(100.0 + 1000.0 / q)!!, 1e-9)
        assertEquals(100.0 + 1000.0 / q, lv(100.0 + 1500.0 / q)!!, 1e-9)
        for (g in listOf(1000.0, 1777.0, 4321.0)) {
            val k = floor((g - 1000.0) / 500.0 + 1e-9)
            assertEquals(100.0 + (500.0 + k * 500.0) / q, lv(100.0 + g / q)!!, 1e-9)
        }
        // Minute 3's high earns +500 while its own low is under it: no exit then; minute 4 under it: the lock.
        val bs = flat(0, 2, 100.0) + bar(3, 100.0, 100.0 + 1100.0 / q, 100.2, 101.0) + bar(4, 101.0, 101.5, 99.0, 100.5)
        val w3 = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(4), R51V3.exits(q))
        assertNull(w3.exit)
        assertEquals(100.0 + 500.0 / q, w3.lock!!, 1e-9)
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(5), R51V3.exits(q)).exit!!
        assertEquals(PassedArms.ExitKind.LOCK, x.kind)
        assertEquals(101.0, x.price, 1e-9, "opened under the lock: sold at the open")
    }

    @Test fun theEntryMinutesHighCountsOnlyWhenTheFillWasItsOpen() {
        val q = 65
        val spike = 100.0 + 1200.0 / q
        val atOpen = listOf(bar(0, 100.0, spike, 99.5, 101.0), bar(1, 101.0, 101.5, 100.5, 101.0))
        assertEquals(100.0 + 500.0 / q, PassedArms.exitOnBars(100.0, entryMin, atOpen, null, entryMin.plusMinutes(2), R51V3.exits(q)).lock!!, 1e-9)
        val midMinute = listOf(bar(0, 98.0, spike, 97.5, 100.5), bar(1, 100.5, 101.0, 100.0, 100.5))
        assertNull(PassedArms.exitOnBars(100.0, entryMin, midMinute, null, entryMin.plusMinutes(2), R51V3.exits(q)).lock)
    }

    @Test fun theStopAtThirtyPercentNotFifteen() {
        val bs = flat(0, 4, 100.0) + bar(5, 95.0, 96.0, 80.0, 82.0)
        assertNull(PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(6), R51V3.exits(65)).exit, "R51's own -15% would have sold here")
        val more = bs + bar(6, 82.0, 83.0, 69.0, 70.0)
        val x = PassedArms.exitOnBars(100.0, entryMin, more, null, entryMin.plusMinutes(7), R51V3.exits(65)).exit!!
        assertEquals(PassedArms.ExitKind.STOP, x.kind)
        assertEquals(70.0, x.price, 1e-9)
    }

    @Test fun aGapThroughTheStopOrTheLockSellsAtTheOpen() {
        val q = 65
        val gap = flat(0, 2, 100.0) + bar(3, 60.0, 61.0, 59.0, 60.0)
        val s = PassedArms.exitOnBars(100.0, entryMin, gap, null, entryMin.plusMinutes(4), R51V3.exits(q)).exit!!
        assertEquals(PassedArms.ExitKind.STOP, s.kind); assertEquals(60.0, s.price, 1e-9)
        val lk = flat(0, 2, 100.0) + bar(3, 100.0, 100.0 + 1600.0 / q, 100.0, 120.0) + bar(4, 99.0, 99.5, 98.0, 98.5)
        val x = PassedArms.exitOnBars(100.0, entryMin, lk, null, entryMin.plusMinutes(5), R51V3.exits(q)).exit!!
        assertEquals(PassedArms.ExitKind.LOCK, x.kind); assertEquals(99.0, x.price, 1e-9)
    }

    @Test fun theTimeStopAtTheFortyFifthMinutesCloseNotTheThirtieth() {
        val bs = flat(0, 60, 100.0).map { if (it.start == entryMin.plusMinutes(44)) it.copy(close = 101.5) else it }
        assertNull(PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(30), R51V3.exits(65)).exit, "R51's own 30 minutes do not apply")
        assertNull(PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(44), R51V3.exits(65)).exit)
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(45), R51V3.exits(65)).exit!!
        assertEquals(PassedArms.ExitKind.TIME, x.kind)
        assertEquals(101.5, x.price, 1e-9)
    }

    @Test fun missingMinutesNeverSellAndNoDataHoldsUntilTheClock() {
        val q = 65
        val bs = listOf(bar(0, 100.0, 100.0, 100.0, 100.0), bar(4, 100.0, 100.0 + 1000.0 / q, 100.0, 110.0), bar(6, 110.0, 110.0, 105.0, 106.0))
        assertNull(PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(4), R51V3.exits(q)).exit)
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(7), R51V3.exits(q)).exit!!
        assertEquals(PassedArms.ExitKind.LOCK, x.kind)
        assertEquals(100.0 + 500.0 / q, x.price, 1e-9)
        assertNull(PassedArms.exitOnBars(100.0, entryMin, emptyList(), null, entryMin.plusMinutes(30), R51V3.exits(q)).exit)
        assertEquals(PassedArms.ExitKind.TIME, PassedArms.exitOnBars(100.0, entryMin, emptyList(), null, entryMin.plusMinutes(45), R51V3.exits(q)).exit!!.kind)
    }

    @Test fun theSquareOffStillAppliesAndR51NeverTradesItsExpiryDay() {
        val late = day.atTime(14, 50)
        val x = PassedArms.exitOnBars(100.0, late, emptyList(), 101.0, day.atTime(15, 15), R51V3.exits(65)).exit!!
        assertEquals(PassedArms.ExitKind.SQUARE_OFF, x.kind, "a 14:50 trade is out at 15:15, before its 45 minutes")
        assertNull(PassedArms.exitOnBars(100.0, late, emptyList(), 101.0, day.atTime(15, 14), R51V3.exits(65)).exit)
        // The live copy's own backstops are unchanged: 15:15 intraday, 15:05 on its option's expiry day (R51 itself never enters on its
        // index's expiry day; its option's expiry is a later day).
        assertTrue(LiveMirror.squareOffDue(day.atTime(15, 5), "NFO", "MIS", day, day))
        assertTrue(LiveMirror.squareOffDue(day.atTime(15, 15), "NFO", "MIS", day.plusDays(7), day))
    }

    @Test fun theWordsSayTheLabelAndTheLevels() {
        val w = R51V3.words(100.0, 50)
        assertTrue(w.contains("failed gates, Boss's exception") && w.contains("stop 70.00") && w.contains("from 120.00") && w.contains("45 minutes"), w)
    }

    // ---- the gate: breadth15 against the research --------------------------------------------------------------------------------

    @Suppress("UNCHECKED_CAST")
    private fun fixtureSeries(): Map<String, List<PassedArms.Bar5>> {
        val bars = fx("breadth")["bars"] as Map<String, Map<String, Any?>>
        return bars.mapValues { (_, m) ->
            val d = (m["d"] as List<*>).map { LocalDate.parse(it as String) }
            val b = (m["b"] as List<*>).map { (it as Double).toInt() }
            val o = m["o"] as List<*>; val h = m["h"] as List<*>; val l = m["l"] as List<*>; val c = m["c"] as List<*>
            d.indices.map { PassedArms.Bar5(d[it], b[it], o[it] as Double, h[it] as Double, l[it] as Double, c[it] as Double) }
        }
    }

    @Suppress("UNCHECKED_CAST")
    @Test fun breadth15IsR200sBreadthCount() {
        val series = fixtureSeries()
        val breaks = fx("breadth")["breaks"] as List<Map<String, Any?>>
        // The research's flags are the app's own Donchian breaks (each index's own series): the same set.
        val mine = HashSet<String>()
        for ((u, s) in series) for (i in s.indices) DonchianArm.sideAt(s, i).takeIf { it != 0 }?.let { mine += "$u|${s[i].date}|${s[i].b}|$it" }
        val theirs = breaks.map { "${it["und"]}|${it["day"]}|${(it["b"] as Double).toInt()}|${(it["side"] as Double).toInt()}" }.toSet()
        assertEquals(theirs, mine, "the five indices' raw Donchian-20 breaks")
        var exact = 0
        val counts = HashSet<Int>()
        for (k in breaks) {
            val u = k["und"] as String
            val date = LocalDate.parse(k["day"] as String)
            val b = (k["b"] as Double).toInt()
            val side = (k["side"] as Double).toInt()
            val want = (k["breadth15"] as Double).toInt()
            val br = R51V3.breadth15(series, side, date, b)
            assertTrue(u in br.flagged, "$u $date $b: the breaking index counts itself")
            if (br.unknown.isEmpty()) {
                assertEquals(want, br.known, "$u $date bar $b side $side")
                exact++; counts += want
            } else {
                // Unknown (a bar of another index missing at this slot, or under 20 bars): the research's count lies in the range, and the
                // gate decides only when the range does.
                assertTrue(want in br.known..br.max, "$u $date $b: research $want in ${br.known}..${br.max} (${br.unknown})")
                br.passes?.let { assertEquals(want >= R51V3.MIN_BREADTH, it, "$u $date $b: a decided gate agrees with the research") }
            }
        }
        assertTrue(exact >= 140, "most breaks are known (a window bar missing is unknown): $exact of ${breaks.size}")
        assertTrue(counts.containsAll(listOf(1, 2, 3, 4, 5)), "every count is in the fixture: $counts")
    }

    // ---- the gate's edges --------------------------------------------------------------------------------------------------------

    private val d1 = LocalDate.of(2026, 11, 30)
    private val d2 = LocalDate.of(2026, 12, 1)

    /** A flat session [d] for an index at [px] (high +1, low -1), bars [from] .. [to]. */
    private fun session(d: LocalDate, px: Double, from: Int = 0, to: Int = 74) = (from..to).map { PassedArms.Bar5(d, it, px, px + 1, px - 1, px) }
    private fun up(d: LocalDate, b: Int, px: Double) = PassedArms.Bar5(d, b, px, px + 20, px - 1, px + 10)
    private fun dn(d: LocalDate, b: Int, px: Double) = PassedArms.Bar5(d, b, px, px + 1, px - 20, px - 10)

    /**
     * Five indices flat yesterday and today until [b]; [breaks] maps an index to the bars where it breaks up (each higher than the last, so
     * every one is a break). Today's bars through [b].
     */
    private fun five(b: Int, breaks: Map<String, Set<Int>>, today: LocalDate = d2): Map<String, List<PassedArms.Bar5>> =
        DonchianArm.UNDERLYINGS.associateWith { u ->
            session(d1, 100.0) + (0..b).map { j -> if (j in breaks[u].orEmpty()) up(today, j, 100.0 + 25.0 * j) else PassedArms.Bar5(today, j, 100.0, 101.0, 99.0, 100.0) }
        }

    @Test fun theCountTakesFourOfFiveOnAnyOfTheLastThreeBars() {
        // NIFTY breaks on bar 10; BANKNIFTY on 8, FINNIFTY on 9, SENSEX on 10: four within bars 8 - 10.
        val s = five(10, mapOf("NIFTY" to setOf(10), "BANKNIFTY" to setOf(8), "FINNIFTY" to setOf(9), "SENSEX" to setOf(10)))
        val br = R51V3.breadth15(s, 1, d2, 10)
        assertEquals(listOf("NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX"), br.flagged)
        assertTrue(br.unknown.isEmpty())
        assertEquals(true, br.passes)
        // BANKNIFTY's break on bar 7 is outside the window (8 - 10): three.
        val s3 = five(10, mapOf("NIFTY" to setOf(10), "BANKNIFTY" to setOf(7), "FINNIFTY" to setOf(9), "SENSEX" to setOf(10)))
        assertEquals(3, R51V3.breadth15(s3, 1, d2, 10).known)
        assertEquals(false, R51V3.breadth15(s3, 1, d2, 10).passes)
        // The other side never counts.
        assertEquals(0, R51V3.breadth15(s, -1, d2, 10).known)
        assertEquals(false, R51V3.breadth15(s, -1, d2, 10).passes)
    }

    @Test fun theBreakingIndexCountsItselfAndAnIndexBreakingTwiceCountsOnce() {
        val s = five(10, mapOf("NIFTY" to setOf(10), "BANKNIFTY" to setOf(8, 9, 10), "FINNIFTY" to setOf(10)))
        val br = R51V3.breadth15(s, 1, d2, 10)
        assertEquals(listOf("NIFTY", "BANKNIFTY", "FINNIFTY"), br.flagged, "distinct indices")
        assertEquals(3, br.known)
        // NIFTY alone: itself, one.
        assertEquals(listOf("NIFTY"), R51V3.breadth15(five(10, mapOf("NIFTY" to setOf(10))), 1, d2, 10).flagged)
        // A flag counts whether or not R51 could trade it (a 09:15 bar, before R51's window): bar 0 inside the window of bar 2.
        val early = five(2, mapOf("NIFTY" to setOf(2), "BANKNIFTY" to setOf(0), "FINNIFTY" to setOf(0), "SENSEX" to setOf(1)))
        assertEquals(4, R51V3.breadth15(early, 1, d2, 2).known)
    }

    @Test fun theWindowNeverReachesYesterday() {
        // Yesterday's last two bars broke up on four indices; today's bar 0 and 1: only NIFTY's own break counts.
        val s = DonchianArm.UNDERLYINGS.associateWith { u ->
            val y = session(d1, 100.0, 0, 72) + listOf(up(d1, 73, 100.0), up(d1, 74, 110.0)).takeIf { u != "MIDCPNIFTY" }.orEmpty()
            y + (0..1).map { j -> if (u == "NIFTY" && j == 1) up(d2, 1, 130.0) else PassedArms.Bar5(d2, j, 100.0, 101.0, 99.0, 100.0) }
        }
        val br = R51V3.breadth15(s, 1, d2, 1)
        assertEquals(listOf("NIFTY"), br.flagged)
        assertTrue(br.unknown.isEmpty())
        assertEquals(false, br.passes)
    }

    @Test fun unknownWhenABarIsNotClosedOrTheHistoryIsMissing() {
        val base = five(10, mapOf("NIFTY" to setOf(10), "BANKNIFTY" to setOf(10), "FINNIFTY" to setOf(10)))
        // SENSEX's bar 10 has not closed yet (a late bar): unknown; three known; with MIDCPNIFTY flat the most is 4: it depends.
        val late = base + ("SENSEX" to base.getValue("SENSEX").dropLast(1))
        val br = R51V3.breadth15(late, 1, d2, 10)
        assertEquals(listOf("SENSEX"), br.unknown)
        assertEquals(3, br.known); assertEquals(4, br.max)
        assertNull(br.passes, "unknown: taken, as the research took a missing breadth")
        // Once it lands (it broke too): four, known.
        val landed = base + ("SENSEX" to base.getValue("SENSEX").dropLast(1) + up(d2, 10, 400.0))
        assertEquals(true, R51V3.breadth15(landed, 1, d2, 10).passes)
        // No series at all for two indices (not read): unknown; with NIFTY alone known the most is 3 - decided: refused.
        val solo = mapOf("NIFTY" to base.getValue("NIFTY"), "BANKNIFTY" to five(10, emptyMap()).getValue("BANKNIFTY"),
            "FINNIFTY" to five(10, emptyMap()).getValue("FINNIFTY"))
        val r = R51V3.breadth15(solo, 1, d2, 10)
        assertEquals(listOf("MIDCPNIFTY", "SENSEX"), r.unknown)
        assertEquals(false, r.passes, "even both unknown ones breaking makes 3")
        // Every one unknown but NIFTY: 1 known, at most 5: unknown.
        assertNull(R51V3.breadth15(mapOf("NIFTY" to base.getValue("NIFTY")), 1, d2, 10).passes)
        assertTrue(R51V3.unknownWords(br).contains("SENSEX"))
        assertTrue(R51V3.refusedWords(r).contains("failed gates, Boss's exception"))
    }

    @Test fun anIndexWithFewerThanTwentyBarsIsUnknownUnlessItBroke() {
        // History missing: today's bars only, and bar 10 has only 10 bars before it - its channel cannot be read.
        val s = five(10, mapOf("NIFTY" to setOf(10), "BANKNIFTY" to setOf(10), "FINNIFTY" to setOf(10)))
            .mapValues { (u, l) -> if (u == "SENSEX" || u == "MIDCPNIFTY") l.filter { it.date == d2 } else l }
        val br = R51V3.breadth15(s, 1, d2, 10)
        assertEquals(listOf("MIDCPNIFTY", "SENSEX"), br.unknown)
        assertNull(br.passes)
        // Late in the day today's own 20 bars are enough (the research's channel is the previous 20 bars wherever they are).
        val noon = five(40, mapOf("NIFTY" to setOf(40), "BANKNIFTY" to setOf(40), "FINNIFTY" to setOf(40), "SENSEX" to setOf(39)))
            .mapValues { (u, l) -> if (u == "SENSEX") l.filter { it.date == d2 } else l }
        assertEquals(true, R51V3.breadth15(noon, 1, d2, 40).passes)
        // Review: a bar missing in the window (a feed gap) while the current one is there and nothing broke: unknown, never a known "no
        // break" (the research had every bar) - so a gap never refuses a break the research would have taken.
        val gap = five(10, mapOf("NIFTY" to setOf(10), "BANKNIFTY" to setOf(10), "FINNIFTY" to setOf(10)))
            .mapValues { (u, l) -> if (u == "SENSEX") l.filterNot { it.date == d2 && it.b == 9 } else l }
        val g = R51V3.breadth15(gap, 1, d2, 10)
        assertEquals(listOf("SENSEX"), g.unknown); assertEquals(3, g.known)
        assertNull(g.passes, "three known and SENSEX unknown: it could be four - taken")
        // A gap on an index that broke on another window bar: still flagged (known).
        val hitGap = five(10, mapOf("NIFTY" to setOf(10), "BANKNIFTY" to setOf(10), "FINNIFTY" to setOf(10), "SENSEX" to setOf(10)))
            .mapValues { (u, l) -> if (u == "SENSEX") l.filterNot { it.date == d2 && it.b == 9 } else l }
        assertEquals(true, R51V3.breadth15(hitGap, 1, d2, 10).passes)
        assertEquals(DonchianArm.UNDERLYINGS, R51V3.breadth15(gap, 0, d2, 10).unknown, "no side: nothing known")
    }
}
