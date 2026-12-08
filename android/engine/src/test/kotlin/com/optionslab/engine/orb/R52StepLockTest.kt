package com.optionslab.engine.orb

import com.optionslab.engine.sandbox.SandboxCosts
import java.math.BigDecimal
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import kotlin.math.floor
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * "R52 step-lock exit" ([R52StepLock], Boss's exception, 1 Dec 2026): the exit walk ([PassedArms.exitOnBars] with its rupee step lock)
 * against the research's own pricing (android/tools/r52_steplock_fixture.py: research/hunt/r207_r52_winrate65/r207sim.py `price` with
 * geo(money=1, stop_f=0.30, rs_arm=1000, rs_step=500, tgt_rs=0, tmax=90)) on synthetic option paths - every exit's minute, reason, price
 * and net - then the rule's edges: the lock's steps, the lock only from the next minute, a gap through it, the stop first, the time stop,
 * missing minutes, no data, a restart, the square-off, the expiry day, the 1 lot.
 */
class R52StepLockTest {
    @Suppress("UNCHECKED_CAST")
    private val fx: Map<String, Any?> by lazy {
        MiniJson.parse(javaClass.getResourceAsStream("/r52steplock/parity.json")!!.bufferedReader().readText()) as Map<String, Any?>
    }

    private fun arr(x: Any?): DoubleArray = (x as List<*>).map { (it as Double?) ?: Double.NaN }.toDoubleArray()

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
            PassedArms.exitOnBars(entry, entryMinute, bars, null, now, R52StepLock.exits(qty)).exit?.let { return it }
            now = now.plusMinutes(1)
        }
        return null
    }

    @Suppress("UNCHECKED_CAST")
    @Test fun everyExitAndNetIsTheResearchs() {
        val rule = fx["rule"] as Map<String, Any?>
        assertEquals(R52StepLock.STOP, rule["stop"] as Double)
        assertEquals(R52StepLock.ARM, rule["rs_arm"] as Double)
        assertEquals(R52StepLock.STEP, rule["rs_step"] as Double)
        assertEquals(R52StepLock.TMAX, (rule["tmax"] as Double).toInt())
        val tk = rule["tk"] as Double
        val cases = fx["cases"] as List<Map<String, Any?>>
        val seen = HashSet<String>()
        for ((i, k) in cases.withIndex()) {
            val day = LocalDate.parse(k["day"] as String)
            val qty = (k["qty"] as Double).toInt()
            val o = arr(k["o"]); val h = arr(k["h"]); val l = arr(k["l"]); val c = arr(k["c"]); val v = arr(k["v"])
            val why = k["why"] as String
            seen += why
            // The fill: the first open in 09:20 - 09:22 (OovArm's window).
            val ef = (5..7).firstOrNull { !o[it].isNaN() && o[it] > 0 } ?: -1
            assertEquals((k["ef"] as Double).toInt(), ef, "case $i: the fill row")
            if (ef < 0) { assertEquals("nofill", why, "case $i"); continue }
            assertTrue(OovArm.mayFill(PassedArms.Session.time(ef)), "case $i: in R52's fill window")
            val e = o[ef]
            assertEquals(k["E"] as Double, e, 1e-9, "case $i: E")
            val realE = r2(e * 1.0005) + tk * ticks(vol5(v, ef - 1, qty.toDouble())) * 0.05
            assertEquals(k["real_e"] as Double, realE, 1e-9, "case $i: real fill")
            val bs = bars(day, o, h, l, c)
            val x = walk(e, at(day, ef), bs, qty, at(day, ef + R52StepLock.TMAX + 1))
            assertNotNull(x, "case $i: an exit by the time stop at the latest")
            val wantRow = (k["xr"] as Double).toInt()
            val (gotWhy, gotRow, realX) = when (x.kind) {
                PassedArms.ExitKind.STOP, PassedArms.ExitKind.LOCK -> {
                    val m = PassedArms.Session.row(x.at.toLocalTime())
                    Triple(if (x.kind == PassedArms.ExitKind.STOP) "stop" else "lock", m,
                        maxOf(r2(x.price * 0.999) - 2.0 * tk * ticks(vol5(v, m - 1, qty.toDouble())) * 0.05, 0.0))
                }
                PassedArms.ExitKind.TIME -> {
                    // Sold at the close of the 90th minute (at = the minute after it); its minute missing: the last close (the research's "missing").
                    val m = PassedArms.Session.row(x.at.toLocalTime()) - 1
                    val missing = l[m].isNaN()
                    Triple(if (missing) "missing" else "time", m, maxOf(r2(x.price * 0.9995) - tk * ticks(vol5(v, m, qty.toDouble())) * 0.05, 0.0))
                }
                else -> error("case $i: unexpected ${x.kind}")
            }
            assertEquals(why, gotWhy, "case $i: the reason")
            assertEquals(wantRow, gotRow, "case $i: the exit minute")
            assertEquals(k["real_x"] as Double, realX, 1e-6, "case $i: the exit price")
            // The net after the dated charges (from 1 Apr 2026: today's rates, the app's own SandboxCosts) - to the paisa.
            val charges = SandboxCosts.charge("BUY", BigDecimal(realE), qty).toDouble() + SandboxCosts.charge("SELL", BigDecimal(realX), qty).toDouble()
            assertEquals(k["net"] as Double, (realX - realE) * qty - charges, 0.011, "case $i: the net")
        }
        assertTrue(seen.containsAll(listOf("stop", "lock", "time", "missing", "nofill")), "the fixture has every kind of exit: $seen")
    }

    // ---- the rule's edges ------------------------------------------------------------------------------------------------------

    private val day = LocalDate.of(2026, 12, 2)
    private val entryMin = day.atTime(9, 20)
    private fun bar(min: Int, o: Double, h: Double, l: Double, c: Double) = Bar(entryMin.plusMinutes(min.toLong()), o, h, l, c)
    private fun flat(from: Int, to: Int, p: Double) = (from..to).map { bar(it, p, p, p, p) }

    private fun lockLevel(entry: Double, q: Int, best: Double?): Double? = best?.let { R52StepLock.exits(q).rsLock!!.level(entry, it) }

    @Test fun theLockStepsAreR207s() {
        val q = 75
        assertNull(lockLevel(100.0, q, 100.0 + 999.0 / q), "under +1,000 gross: no lock")
        assertEquals(100.0 + 500.0 / q, lockLevel(100.0, q, 100.0 + 1000.0 / q)!!, 1e-9, "+1,000 locks +500")
        assertEquals(100.0 + 500.0 / q, lockLevel(100.0, q, 100.0 + 1499.0 / q)!!, 1e-9, "+1,499 still +500")
        assertEquals(100.0 + 1000.0 / q, lockLevel(100.0, q, 100.0 + 1500.0 / q)!!, 1e-9, "+1,500 locks +1,000")
        assertEquals(100.0 + 2500.0 / q, lockLevel(100.0, q, 100.0 + 3000.0 / q)!!, 1e-9, "+3,000 locks +2,500")
        // The research's formula exactly, on a spread of bests.
        for (g in listOf(1000.0, 1234.5, 2000.0, 7777.0)) {
            val k = floor((g - 1000.0) / 500.0 + 1e-9)
            assertEquals(100.0 + (1000.0 - 500.0 + k * 500.0) / q, lockLevel(100.0, q, 100.0 + g / q)!!, 1e-9)
        }
        assertNull(lockLevel(100.0, q, null), "no best: no lock")
        assertNull(lockLevel(0.0, q, 120.0), "no fill: nothing")
        assertNull(lockLevel(100.0, q, Double.NaN), "a stale or missing price: nothing")
        assertEquals(100.0 + 1000.0 / q, R52StepLock.firstTrigger(100.0, q), 1e-9)
    }

    @Test fun itsExitsHaveNoTargetNoLadderNoEarlyExitNoV4() {
        val x = R52StepLock.exits(75)
        assertEquals(0.30, x.stop)
        assertNull(x.target)
        assertEquals(90, x.tmaxMinutes)
        assertTrue(x.steps.isEmpty(), "no Solo layer, no R64 / L25 ladder")
        assertNull(x.noProgress, "no 09:25 exit")
        assertNull(x.stepTrail, "no V4 / V5")
        assertEquals(OovArm.SQUARE_OFF, x.squareOff)
        assertEquals(75, x.rsLock!!.qty)
        assertEquals(1, R52StepLock.exits(0).rsLock!!.qty, "a quantity never under 1")
        assertTrue(R52StepLock.covers(OovArm.SOURCE))
        assertTrue(!R52StepLock.covers(DonchianArm.SOURCE) && !R52StepLock.covers(BreadthDonchianArm.SOURCE))
        assertTrue(R52StepLock.SWITCH.contains("failed gates, Boss's exception, 1 Dec"))
        assertEquals(1, R52StepLock.LOTS, "one lot")
    }

    /**
     * Review (1 Dec 2026): the entry minute's high earns the lock only when the fill is that minute's open (the research's fill, so all of
     * the minute traded after it); a mid-minute fill (a late one, up to 09:22) earns it only from the next minute - the entry minute's high
     * may have printed before the fill.
     */
    @Test fun theEntryMinutesHighEarnsTheLockOnlyWhenTheFillIsItsOpen() {
        val q = 75
        val spike = 100.0 + 1200.0 / q            // +1,200 a lot gross on a fill at 100
        // Filled at the open (100): the entry minute's high counts - locked from the next minute.
        val atOpen = listOf(bar(0, 100.0, spike, 99.5, 101.0), bar(1, 101.0, 101.5, 100.5, 101.0))
        assertEquals(100.0 + 500.0 / q, PassedArms.exitOnBars(100.0, entryMin, atOpen, null, entryMin.plusMinutes(2), R52StepLock.exits(q)).lock!!, 1e-9)
        // Filled mid-minute at 100 (the minute opened at 98): its high may be from before the fill - no lock from it.
        val midMinute = listOf(bar(0, 98.0, spike, 97.5, 100.5), bar(1, 100.5, 101.0, 100.0, 100.5))
        val w = PassedArms.exitOnBars(100.0, entryMin, midMinute, null, entryMin.plusMinutes(2), R52StepLock.exits(q))
        assertNull(w.lock, "the entry minute's high never arms it after a mid-minute fill")
        assertNull(w.exit)
        // The next minute's high does.
        val later = midMinute + bar(2, 100.5, spike, 100.0, 110.0)
        assertEquals(100.0 + 500.0 / q, PassedArms.exitOnBars(100.0, entryMin, later, null, entryMin.plusMinutes(3), R52StepLock.exits(q)).lock!!, 1e-9)
        // And the price-now high (another source of the best) raises it as a minute's high would.
        assertEquals(100.0 + 500.0 / q, PassedArms.exitOnBars(100.0, entryMin, midMinute, null, entryMin.plusMinutes(2), R52StepLock.exits(q), high = spike).lock!!, 1e-9)
    }

    @Test fun theLockActsOnlyFromTheNextMinute() {
        val q = 75
        // Minute 3's high earns +500 (106.67) while its own low is under it: no exit then; minute 4 under it: the lock.
        val bs = flat(0, 2, 100.0) + bar(3, 100.0, 100.0 + 1100.0 / q, 100.2, 101.0) + bar(4, 101.0, 101.5, 99.0, 100.5)
        val w3 = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(4), R52StepLock.exits(q))
        assertNull(w3.exit, "the high's own minute never sells by the lock it earned")
        assertEquals(100.0 + 500.0 / q, w3.lock!!, 1e-9, "earned, resting from the next minute")
        val w4 = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(5), R52StepLock.exits(q))
        assertEquals(PassedArms.ExitKind.LOCK, w4.exit!!.kind)
        assertEquals(entryMin.plusMinutes(4), w4.exit!!.at)
        assertEquals(101.0, w4.exit!!.price, 1e-9, "it opened under the lock: sold at the open")
    }

    @Test fun aGapThroughTheLockSellsAtTheOpen() {
        val q = 75
        val bs = flat(0, 2, 100.0) + bar(3, 100.0, 100.0 + 1600.0 / q, 100.0, 120.0) + bar(4, 99.0, 99.5, 98.0, 98.5)
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(5), R52StepLock.exits(q)).exit!!
        assertEquals(PassedArms.ExitKind.LOCK, x.kind)
        assertEquals(99.0, x.price, 1e-9, "a fast market sells below the lock (113.33): at the open")
    }

    @Test fun theStopBeforeAnyLock() {
        val bs = flat(0, 4, 100.0) + bar(5, 95.0, 96.0, 69.0, 70.0)
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(6), R52StepLock.exits(75)).exit!!
        assertEquals(PassedArms.ExitKind.STOP, x.kind)
        assertEquals(70.0, x.price, 1e-9, "at the −30% level")
        assertEquals(entryMin.plusMinutes(5), x.at)
    }

    @Test fun theLockNeverMovesDownAndStepsUp() {
        val q = 50
        // +1,000 (lock 110), +2,000 (lock 130), then lower highs: the lock stays at 130 until a low under it.
        val bs = flat(0, 1, 100.0) + bar(2, 100.0, 120.0, 100.0, 118.0) + bar(3, 118.0, 140.0, 118.0, 139.0) +
            bar(4, 139.0, 135.0, 131.0, 132.0) + bar(5, 132.0, 133.0, 129.0, 130.0)
        val w = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(5), R52StepLock.exits(q))
        assertNull(w.exit)
        assertEquals(130.0, w.lock!!, 1e-9)
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(6), R52StepLock.exits(q)).exit!!
        assertEquals(PassedArms.ExitKind.LOCK, x.kind)
        assertEquals(130.0, x.price, 1e-9)
    }

    @Test fun theTimeStopAtTheNinetiethMinutesClose() {
        val bs = flat(0, 100, 100.0).map { if (it.start == entryMin.plusMinutes(89)) it.copy(close = 101.5) else it }
        assertNull(PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(89), R52StepLock.exits(75)).exit, "still open in its 90th minute")
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(90), R52StepLock.exits(75)).exit!!
        assertEquals(PassedArms.ExitKind.TIME, x.kind)
        assertEquals(entryMin.plusMinutes(90), x.at)
        assertEquals(101.5, x.price, 1e-9, "the 90th minute's close")
    }

    @Test fun missingMinutesNeverSellAndTheLockStillComesFromTheHighs() {
        val q = 75
        // Minutes 1-3 missing; minute 4's high earns the lock; minute 6 (5 missing) under it sells.
        val bs = listOf(bar(0, 100.0, 100.0, 100.0, 100.0), bar(4, 100.0, 100.0 + 1000.0 / q, 100.0, 110.0), bar(6, 110.0, 110.0, 105.0, 106.0))
        assertNull(PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(4), R52StepLock.exits(q)).exit, "a gap in the minutes: no exit")
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(7), R52StepLock.exits(q)).exit!!
        assertEquals(PassedArms.ExitKind.LOCK, x.kind)
        assertEquals(100.0 + 500.0 / q, x.price, 1e-9)
    }

    @Test fun noDataHoldsThenTheClockSells() {
        assertNull(PassedArms.exitOnBars(100.0, entryMin, emptyList(), null, entryMin.plusMinutes(30), R52StepLock.exits(75)).exit,
            "no minutes, no price: nothing decided before the time stop")
        val x = PassedArms.exitOnBars(100.0, entryMin, emptyList(), null, entryMin.plusMinutes(90), R52StepLock.exits(75)).exit!!
        assertEquals(PassedArms.ExitKind.TIME, x.kind, "the time stop still acts with nothing read (the market closed, a dead feed)")
        assertNull(PassedArms.exitOnBars(0.0, entryMin, emptyList(), 50.0, entryMin.plusMinutes(95), R52StepLock.exits(75)).exit, "no fill: no exit")
    }

    @Test fun thePriceNowUnderTheLockSellsBetweenMinutes() {
        val q = 75
        val bs = flat(0, 1, 100.0) + bar(2, 100.0, 114.0, 100.0, 113.0)
        val now = entryMin.plusMinutes(3).plusSeconds(20)
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, 106.0, now, R52StepLock.exits(q)).exit!!
        assertEquals(PassedArms.ExitKind.LOCK, x.kind, "the price now (106) under the lock (106.67)")
        assertNull(PassedArms.exitOnBars(100.0, entryMin, bs, 108.0, now, R52StepLock.exits(q)).exit, "above it: held")
    }

    @Test fun aRestartKeepsTheLockItHadEarned() {
        val q = 75
        val lock = 100.0 + 1000.0 / q
        // The minutes that earned it are lost (only later ones read): the remembered lock still rests and sells.
        val bs = listOf(bar(10, 114.0, 114.5, 113.5, 114.2), bar(11, 114.2, 114.3, 112.5, 112.6))
        val known = entryMin.plusMinutes(5) to lock
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(12), R52StepLock.exits(q), known).exit!!
        assertEquals(PassedArms.ExitKind.LOCK, x.kind)
        assertEquals(lock, x.price, 1e-9)
    }

    @Test fun theSquareOffAndTheExpiryDayStillApply() {
        // A trade held into the square-off (a late fill after a restart): out at 15:10 before its 90 minutes.
        val late = day.atTime(14, 30)
        val x = PassedArms.exitOnBars(100.0, late, emptyList(), 101.0, day.atTime(15, 10), R52StepLock.exits(75)).exit!!
        assertEquals(PassedArms.ExitKind.SQUARE_OFF, x.kind)
        // The live copy's own backstops are unchanged: 15:15 intraday, 15:05 on its option's expiry day.
        assertTrue(LiveMirror.squareOffDue(day.atTime(15, 5), "NFO", "MIS", day, day))
        assertTrue(!LiveMirror.squareOffDue(day.atTime(15, 4), "NFO", "MIS", day, day))
        assertTrue(LiveMirror.squareOffDue(day.atTime(15, 15), "NFO", "MIS", day.plusDays(7), day))
        assertEquals(LocalTime.of(15, 10), R52StepLock.exits(75).squareOff)
    }

    @Test fun theWordsSayTheLabelAndTheLevels() {
        val w = R52StepLock.words(100.0, 50)
        assertTrue(w.contains("failed gates, Boss's exception") && w.contains("stop 70.00") && w.contains("from 120.00"), w)
    }
}
