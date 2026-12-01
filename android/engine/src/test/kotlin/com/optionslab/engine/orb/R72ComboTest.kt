package com.optionslab.engine.orb

import com.optionslab.engine.sandbox.SandboxCosts
import java.math.BigDecimal
import java.time.LocalDate
import java.time.LocalDateTime
import java.util.zip.GZIPInputStream
import kotlin.math.floor
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * "R72 combo: lock 1500/1000 90 + 5-min move gate + 2/1 lots" ([R72Combo], Boss's exception, 1 Dec 2026), held to the research's own code
 * (android/tools/r72_combo_fixture.py, from branch research/r196-pr19-reproduce):
 *  - the exit walk ([PassedArms.exitOnBars] with its rupee step lock and the -80% disaster stop) against R207's `simulate` with R211's shape
 *    (lock 1500/1000, 90 minutes) plus stop_f 0.80, at 1 and 2 lots (the rupees per lot: the same premium levels) - every exit's minute,
 *    reason, price and net; then its edges;
 *  - the gate ([R72Combo.ret5]) against R199's ret_dir, then its edges (the day start, a missing close, a gap, the threshold);
 *  - the sizing model ([R72ComboModel], [R72Combo.Size]): its numbers against the JSON, the score against L's fit on 60 real R199 rows,
 *    and the phone's own 37 inputs computed from the R72 picker's three real days against R199 / R200's values; the cut; unscored.
 */
class R72ComboTest {
    private fun fx(name: String): Map<String, Any?> {
        @Suppress("UNCHECKED_CAST")
        return MiniJson.parse(javaClass.getResourceAsStream("/r72combo/$name.json")!!.bufferedReader().readText()) as Map<String, Any?>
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
    private fun walk(entry: Double, entryMinute: LocalDateTime, bars: List<Bar>, lot: Int, until: LocalDateTime): PassedArms.Exit? {
        var now = entryMinute.plusMinutes(1)
        while (!now.isAfter(until)) {
            PassedArms.exitOnBars(entry, entryMinute, bars, null, now, R72Combo.exits(lot)).exit?.let { return it }
            now = now.plusMinutes(1)
        }
        return null
    }

    @Suppress("UNCHECKED_CAST")
    @Test fun everyExitAndNetIsTheResearchsAtOneAndTwoLots() {
        val f = fx("exit")
        val rule = f["rule"] as Map<String, Any?>
        assertEquals(R72Combo.DISASTER_STOP, rule["stop"] as Double)
        assertEquals(LiveMirror.DISASTER_PCT, R72Combo.DISASTER_STOP, "the app's own disaster stop for live copies")
        assertEquals(R72Combo.ARM, rule["rs_arm"] as Double)
        assertEquals(R72Combo.STEP, rule["rs_step"] as Double)
        assertEquals(R72Combo.TMAX, (rule["tmax"] as Double).toInt())
        assertEquals(DonchianArm.SQUARE_OFF, PassedArms.Session.time((rule["sq"] as Double).toInt()), "R72's square-off, 15:15")
        val tk = rule["tk"] as Double
        val cases = f["cases"] as List<Map<String, Any?>>
        val seen = HashSet<String>()
        val lotsSeen = HashSet<Int>()
        var stopChanged = 0
        for ((i, k) in cases.withIndex()) {
            val day = LocalDate.parse(k["day"] as String)
            val lot = (k["lot"] as Double).toInt()
            val lots = (k["lots"] as Double).toInt()
            val qty = lot * lots
            val e = (k["e"] as Double).toInt()
            val r0 = (k["r0"] as Double).toInt()
            val o = arr(k["o"], r0); val h = arr(k["h"], r0); val l = arr(k["l"], r0); val c = arr(k["c"], r0); val v = arr(k["v"], r0)
            val why = k["why"] as String
            seen += why; lotsSeen += lots
            if (why != k["nostop_why"]) { stopChanged++; assertEquals("stop", why, "case $i: only the disaster stop differs from the research's no-stop exit") }
            val ef = (e..e + DonchianArm.FILL_SLACK_MINUTES.toInt()).firstOrNull { !o[it].isNaN() && o[it] > 0 } ?: -1
            assertEquals((k["ef"] as Double).toInt(), ef, "case $i: the fill row")
            if (ef < 0) { assertEquals("nofill", why, "case $i"); continue }
            val e0 = o[ef]
            assertEquals(k["E"] as Double, e0, 1e-9, "case $i: E")
            val realE = r2(e0 * 1.0005) + tk * ticks(vol5(v, ef - 1, qty.toDouble())) * 0.05
            assertEquals(k["real_e"] as Double, realE, 1e-9, "case $i: real fill")
            // The lock's rupees are per LOT: the exits take one lot's quantity, whatever the lots bought.
            val x = walk(e0, at(day, ef), bars(day, o, h, l, c), lot, at(day, ef + R72Combo.TMAX + 1))
            assertNotNull(x, "case $i: an exit by the time stop at the latest")
            val wantRow = (k["xr"] as Double).toInt()
            val (gotWhy, gotRow, realX) = when (x.kind) {
                PassedArms.ExitKind.STOP, PassedArms.ExitKind.LOCK -> {
                    val m = PassedArms.Session.row(x.at.toLocalTime())
                    Triple(if (x.kind == PassedArms.ExitKind.STOP) "stop" else "lock", m,
                        maxOf(r2(x.price * 0.999) - 2.0 * tk * ticks(vol5(v, m - 1, qty.toDouble())) * 0.05, 0.0))
                }
                PassedArms.ExitKind.TIME -> {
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
        assertTrue(seen.containsAll(listOf("stop", "lock", "time", "missing", "nofill")), "every kind of exit: $seen")
        assertEquals(setOf(1, 2), lotsSeen)
        assertTrue(stopChanged >= 1, "the disaster stop fires in the hand-made fall")
    }

    // ---- the exit's edges ----------------------------------------------------------------------------------------------------------

    private val day = LocalDate.of(2026, 12, 2)
    private val entryMin = day.atTime(11, 0)
    private fun bar(min: Int, o: Double, h: Double, l: Double, c: Double) = Bar(entryMin.plusMinutes(min.toLong()), o, h, l, c)
    private fun flat(from: Int, to: Int, p: Double) = (from..to).map { bar(it, p, p, p, p) }

    @Test fun itsExitsAreTheRuleAndNoneOfR72sOwn() {
        val x = R72Combo.exits(65)
        assertEquals(0.80, x.stop, "the disaster stop only")
        assertNull(x.target, "no target (R72's +30% is off)")
        assertEquals(90, x.tmaxMinutes)
        assertTrue(x.steps.isEmpty(), "no L25 / R64 ladder")
        assertNull(x.noProgress)
        assertNull(x.stepTrail, "no V4 / V5")
        assertEquals(DonchianArm.SQUARE_OFF, x.squareOff)
        assertEquals(65, x.rsLock!!.qty)
        assertEquals(1500.0, x.rsLock!!.arm); assertEquals(1000.0, x.rsLock!!.step)
        assertEquals(1, R72Combo.exits(0).rsLock!!.qty, "a quantity never under 1")
        assertTrue(R72Combo.covers(BreadthDonchianArm.SOURCE))
        assertFalse(R72Combo.covers(DonchianArm.SOURCE) || R72Combo.covers(OovArm.SOURCE), "R72 only, by source")
        assertTrue(R72Combo.SWITCH.contains("failed gates, Boss's exception, 1 Dec"))
        assertTrue(R72Combo.LABEL.contains("failed gates, Boss's exception"))
        assertEquals(2, R72Combo.MAX_LOTS)
        assertTrue(R72Combo.RECORD.contains("1,298 trades") && R72Combo.RECORD.contains("73.0%") && R72Combo.RECORD.contains("+₹13,58,343") &&
            R72Combo.RECORD.contains("0.148") && R72Combo.RECORD.contains("25.6%") && R72Combo.RECORD.contains("p 0.36"))
        assertTrue(R72Combo.STOP_RECORD.contains("no trade reached it"))
        assertTrue(R72Combo.WHY_LOCK != StepTrail.WHY_LOCK && R72Combo.WHY_LOCK != R51V3.WHY_LOCK && !StepTrail.isRuleWhy(R72Combo.WHY_LOCK))
        assertEquals("R72 combo step lock (failed gates, Boss's exception)", R72Combo.whyWords(R72Combo.WHY_LOCK))
        assertNull(R72Combo.whyWords(R51V3.WHY_LOCK)); assertNull(R72Combo.whyWords(null))
    }

    @Test fun theLockIsPerLotSoTwoLotsHaveTheSamePremiumLevels() {
        val lot = 65
        val one = R72Combo.exits(lot).rsLock!!
        val lv = { best: Double -> one.level(100.0, best) }
        assertNull(lv(100.0 + 1499.0 / lot))
        assertEquals(100.0 + 500.0 / lot, lv(100.0 + 1500.0 / lot)!!, 1e-9)
        assertEquals(100.0 + 500.0 / lot, lv(100.0 + 2499.0 / lot)!!, 1e-9)
        assertEquals(100.0 + 1500.0 / lot, lv(100.0 + 2500.0 / lot)!!, 1e-9)
        for (g in listOf(1500.0, 1777.0, 4321.0, 9999.0)) {
            val k = floor((g - 1500.0) / 1000.0 + 1e-9)
            assertEquals(100.0 + (500.0 + k * 1000.0) / lot, lv(100.0 + g / lot)!!, 1e-9)
        }
        // The research at 2 lots: the 2-lot quantity with the rupees x 2 (W's scale_shape) - the same premium levels.
        val two = PassedArms.RsLock(2 * R72Combo.ARM, 2 * R72Combo.STEP, 2 * lot)
        for (best in listOf(100.0, 120.0, 123.1, 140.0, 177.7)) assertEquals(one.level(100.0, best), two.level(100.0, best))
        assertEquals(100.0 + 1500.0 / lot, R72Combo.firstTrigger(100.0, lot), 1e-9)
    }

    @Test fun theLockActsOnlyFromTheNextMinuteAndAGapSellsAtTheOpen() {
        val q = 65
        val bs = flat(0, 2, 100.0) + bar(3, 100.0, 100.0 + 1600.0 / q, 100.2, 101.0) + bar(4, 101.0, 101.5, 99.0, 100.5)
        val w3 = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(4), R72Combo.exits(q))
        assertNull(w3.exit)
        assertEquals(100.0 + 500.0 / q, w3.lock!!, 1e-9)
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(5), R72Combo.exits(q)).exit!!
        assertEquals(PassedArms.ExitKind.LOCK, x.kind)
        assertEquals(101.0, x.price, 1e-9, "opened under the lock: sold at the open")
        val lk = flat(0, 2, 100.0) + bar(3, 100.0, 100.0 + 1600.0 / q, 100.0, 120.0) + bar(4, 99.0, 99.5, 98.0, 98.5)
        val g = PassedArms.exitOnBars(100.0, entryMin, lk, null, entryMin.plusMinutes(5), R72Combo.exits(q)).exit!!
        assertEquals(PassedArms.ExitKind.LOCK, g.kind); assertEquals(99.0, g.price, 1e-9)
    }

    @Test fun noRuleStopOnlyTheDisasterStopAtMinusEighty() {
        val bs = flat(0, 4, 100.0) + bar(5, 95.0, 96.0, 31.0, 35.0)
        assertNull(PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(6), R72Combo.exits(65)).exit,
            "R72's own -15% (and a -30% safety stop) would have sold here; the research held")
        val more = bs + bar(6, 35.0, 36.0, 19.0, 21.0)
        val x = PassedArms.exitOnBars(100.0, entryMin, more, null, entryMin.plusMinutes(7), R72Combo.exits(65)).exit!!
        assertEquals(PassedArms.ExitKind.STOP, x.kind)
        assertEquals(20.0, x.price, 1e-9, "the disaster stop's own level")
        assertTrue(R72Combo.words(100.0, 50, 2).let { it.contains("20.00") && it.contains("−80%") && it.contains("2 lots") && it.contains("from 130.00") })
    }

    @Test fun theTimeStopAtTheNinetiethMinutesCloseNotTheThirtieth() {
        val bs = flat(0, 120, 100.0).map { if (it.start == entryMin.plusMinutes(89)) it.copy(close = 101.5) else it }
        assertNull(PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(30), R72Combo.exits(65)).exit, "R72's own 30 minutes do not apply")
        assertNull(PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(89), R72Combo.exits(65)).exit)
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(90), R72Combo.exits(65)).exit!!
        assertEquals(PassedArms.ExitKind.TIME, x.kind)
        assertEquals(101.5, x.price, 1e-9)
    }

    @Test fun missingMinutesNeverSellAndNoDataHoldsUntilTheClock() {
        val q = 65
        val bs = listOf(bar(0, 100.0, 100.0, 100.0, 100.0), bar(4, 100.0, 100.0 + 1500.0 / q, 100.0, 120.0), bar(6, 120.0, 120.0, 105.0, 106.0))
        assertNull(PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(4), R72Combo.exits(q)).exit)
        val x = PassedArms.exitOnBars(100.0, entryMin, bs, null, entryMin.plusMinutes(7), R72Combo.exits(q)).exit!!
        assertEquals(PassedArms.ExitKind.LOCK, x.kind)
        assertEquals(100.0 + 500.0 / q, x.price, 1e-9)
        assertNull(PassedArms.exitOnBars(100.0, entryMin, emptyList(), null, entryMin.plusMinutes(60), R72Combo.exits(q)).exit)
        assertEquals(PassedArms.ExitKind.TIME, PassedArms.exitOnBars(100.0, entryMin, emptyList(), null, entryMin.plusMinutes(90), R72Combo.exits(q)).exit!!.kind)
    }

    @Test fun theSquareOffStillAppliesAndR72NeverTradesItsExpiryDay() {
        val late = day.atTime(14, 0)
        val x = PassedArms.exitOnBars(100.0, late, emptyList(), 101.0, day.atTime(15, 15), R72Combo.exits(65)).exit!!
        assertEquals(PassedArms.ExitKind.SQUARE_OFF, x.kind, "a 14:00 trade is out at 15:15, before its 90 minutes")
        assertNull(PassedArms.exitOnBars(100.0, late, emptyList(), 101.0, day.atTime(15, 14), R72Combo.exits(65)).exit)
        // The live copy's own backstops are unchanged: 15:15 intraday, 15:05 on its option's expiry day (R72 never enters on its index's
        // own expiry day, so its option's expiry is a later day).
        assertTrue(LiveMirror.squareOffDue(day.atTime(15, 5), "NFO", "MIS", day, day))
        assertTrue(LiveMirror.squareOffDue(day.atTime(15, 15), "NFO", "MIS", day.plusDays(7), day))
    }

    // ---- the gate: f_ret5 ------------------------------------------------------------------------------------------------------------

    @Suppress("UNCHECKED_CAST")
    @Test fun ret5IsR199sRetDir() {
        val f = fx("gate")
        assertEquals(R72Combo.GATE, f["threshold"] as Double)
        val cases = f["cases"] as List<Map<String, Any?>>
        var nan = 0; var pass = 0; var refuse = 0
        for ((i, k) in cases.withIndex()) {
            val t = (k["t"] as Double).toInt()
            val side = (k["side"] as Double).toInt()
            val c = (k["c"] as List<*>).map { (it as Double?) ?: Double.NaN }
            val d = PassedArms.DayBars(day, DoubleArray(PassedArms.Session.N) { Double.NaN }, DoubleArray(PassedArms.Session.N) { Double.NaN },
                DoubleArray(PassedArms.Session.N) { Double.NaN }, DoubleArray(PassedArms.Session.N) { if (it < c.size) c[it] else 1e6 * (1 + it) })
            val got = R72Combo.ret5(d, t + 1, side)
            val want = (k["ret5"] as Double?) ?: Double.NaN
            if (want.isNaN()) { assertTrue(got.isNaN(), "case $i: Python has none, got $got"); nan++ }
            else assertEquals(want, got, 1e-12, "case $i")
            when (R72Combo.gatePasses(got)) { null -> {}; true -> pass++; false -> refuse++ }
        }
        assertTrue(nan > 0 && pass > 0 && refuse > 0, "nan $nan pass $pass refuse $refuse")
    }

    private fun minutes(c: DoubleArray) = PassedArms.DayBars(day, c.copyOf(), c.copyOf(), c.copyOf(), c.copyOf())

    @Test fun theGatesEdges() {
        val n = PassedArms.Session.N
        val c = DoubleArray(n) { 100.0 }
        // The day's first 5 minutes: unknown (taken).
        assertTrue(R72Combo.ret5(minutes(c), 5, 1).isNaN(), "t = 4: no close 5 minutes earlier today")
        assertNull(R72Combo.gatePasses(R72Combo.ret5(minutes(c), 5, 1)))
        assertTrue(R72Combo.ret5(null, 50, 1).isNaN())
        // At the threshold: taken; a hair under: refused; the put's direction.
        c[9] = 100.0 * (1 + R72Combo.GATE)
        assertEquals(true, R72Combo.gatePasses(R72Combo.ret5(minutes(c), 10, 1)))
        c[9] = 100.0 * (1 + R72Combo.GATE * 0.999)
        assertEquals(false, R72Combo.gatePasses(R72Combo.ret5(minutes(c), 10, 1)))
        c[9] = 100.0 * (1 - 0.002)
        assertEquals(true, R72Combo.gatePasses(R72Combo.ret5(minutes(c), 10, -1)), "a put needs a fall")
        assertEquals(false, R72Combo.gatePasses(R72Combo.ret5(minutes(c), 10, 1)))
        // A missing close is read up to 4 minutes back; a gap of 5 or more is unknown.
        val g = DoubleArray(n) { 100.0 }
        g[29] = Double.NaN; g[28] = Double.NaN; g[27] = 100.5
        assertEquals(0.005, R72Combo.ret5(minutes(g), 30, 1), 1e-12)
        for (r in 20..29) g[r] = Double.NaN
        assertTrue(R72Combo.ret5(minutes(g), 30, 1).isNaN(), "a 10-minute feed gap: unknown, taken")
        // Nothing from the entry minute on is read.
        val h = DoubleArray(n) { 100.0 }; h[49] = 100.2
        val a = R72Combo.ret5(minutes(h), 50, 1)
        for (r in 50 until n) h[r] = 1e9
        assertEquals(a, R72Combo.ret5(minutes(h), 50, 1))
        assertTrue(R72Combo.refusedWords(0.0004).contains("+0.040%") && R72Combo.refusedWords(0.0004).contains("failed gates, Boss's exception"))
    }

    // ---- the sizing model ------------------------------------------------------------------------------------------------------------

    @Suppress("UNCHECKED_CAST")
    @Test fun theModelsNumbersAreTheGeneratorsJson() {
        val m = fx("model")
        assertEquals(m["features"] as List<String>, R72ComboModel.FEATURES)
        assertEquals(51, R72ComboModel.FEATURES.size)
        fun same(k: String, a: DoubleArray) {
            val l = m[k] as List<Double>
            assertEquals(l.size, a.size, k)
            l.indices.forEach { assertEquals(l[it], a[it], 0.0, "$k[$it]") }
        }
        same("median", R72ComboModel.MEDIAN); same("mean", R72ComboModel.MEAN); same("scale", R72ComboModel.SCALE); same("coef", R72ComboModel.COEF)
        assertEquals(m["intercept"] as Double, R72ComboModel.INTERCEPT, 0.0)
        assertEquals(m["clip"] as Double, R72ComboModel.CLIP, 0.0)
        assertEquals(0.41279848049750145, R72ComboModel.CUT, 0.0)
        assertEquals(m["cut"] as Double, R72ComboModel.CUT, 0.0)
        assertEquals(m["app_missing"] as List<String>, R72Combo.Size.APP_MISSING)
    }

    @Test fun theCutAndTheUnscored() {
        assertEquals(2, R72Combo.Size.lots(R72ComboModel.CUT), "at the cut: 2 lots")
        assertEquals(1, R72Combo.Size.lots(Math.nextDown(R72ComboModel.CUT)), "a hair under: 1 lot")
        assertEquals(2, R72Combo.Size.lots(0.9)); assertEquals(1, R72Combo.Size.lots(0.1))
        assertEquals(2, R72Combo.Size.lots(null), "unscored: 2 lots, as the research")
        assertEquals(2, R72Combo.Size.lots(Double.NaN))
        assertTrue(R72Combo.Size.words(null).contains("2 lots") && R72Combo.Size.words(0.1).contains("1 lot") && R72Combo.Size.words(0.5).contains("2 lots"))
        // Every input missing: the medians' score (finite), never a failure.
        val med = R72Combo.Size.score(DoubleArray(51) { Double.NaN })
        assertTrue(med > 0 && med < 1)
    }

    // ---- the phone's inputs on three real days -----------------------------------------------------------------------------------------

    private val pickerDays = listOf("2026-04-07", "2026-06-24", "2026-09-01")

    @Suppress("UNCHECKED_CAST")
    private fun picker(name: String): Map<String, Any?> = MiniJson.parse(
        GZIPInputStream(javaClass.getResourceAsStream("/r72picker/$name.json.gz")!!).bufferedReader().readText()) as Map<String, Any?>

    private fun d(v: Any?): Double = (v as Number?)?.toDouble() ?: Double.NaN

    @Suppress("UNCHECKED_CAST")
    private fun dayBars(date: LocalDate, rows: List<Any?>?): PassedArms.DayBars? {
        if (rows == null) return null
        val n = PassedArms.Session.N
        val o = DoubleArray(n) { Double.NaN }; val h = o.copyOf(); val l = o.copyOf(); val c = o.copyOf()
        rows.forEachIndexed { r, x ->
            val v = x as List<Any?>? ?: return@forEachIndexed
            o[r] = d(v[0]); h[r] = d(v[1]); l[r] = d(v[2]); c[r] = d(v[3])
        }
        return PassedArms.DayBars(date, o, h, l, c)
    }

    /** One real day: the five indices' earlier sessions and today's minutes, VIX's, and the research's rows, expiries, sessions, raw candidates. */
    private class Day(val date: LocalDate, val hist: Map<String, List<PassedArms.Bar5>>, val today: Map<String, PassedArms.DayBars?>,
                      val vix: PassedArms.DayBars?, val vixPrev: Double, val rows: List<Map<String, Any?>>, val raw: List<R72Combo.Cand>,
                      val expiries: Map<String, List<LocalDate>>, val sessions: Map<String, Set<LocalDate>>)

    @Suppress("UNCHECKED_CAST")
    private fun days(): List<Day> {
        val ours = (fx("features")["days"] as List<Map<String, Any?>>).associateBy { it["day"] as String }
        return pickerDays.map { name ->
            val p = picker(name)
            val date = LocalDate.parse(name)
            val sy = p["symbols"] as Map<String, Map<String, Any?>>
            val hist = BreadthDonchianArm.UNDERLYINGS.filter { it in sy }.associateWith { u ->
                (sy.getValue(u)["hist5"] as List<List<Any?>>).map { r ->
                    PassedArms.Bar5(LocalDate.parse(r[0] as String), (r[1] as Number).toInt(), d(r[2]), d(r[3]), d(r[4]), d(r[5]))
                }
            }
            val today = BreadthDonchianArm.UNDERLYINGS.associateWith { u -> dayBars(date, sy[u]?.get("today") as List<Any?>?) }
            val v = sy.getValue("INDIAVIX")
            val vixPrev = (v["prev_closes"] as List<List<Any?>>).last()[1].let { d(it) }
            val o = ours.getValue(name)
            val raw = (o["raw"] as List<Map<String, Any?>>).map { R72Combo.Cand(it["und"] as String, (it["er"] as Double).toInt(), if (it["side"] == "C") 1 else -1) }
            val exp = (o["expiries"] as Map<String, List<String>>).mapValues { (_, l) -> l.map { LocalDate.parse(it) } }
            val ses = (o["sessions"] as Map<String, List<String>>).mapValues { (_, l) -> l.map { LocalDate.parse(it) }.toSet() }
            Day(date, hist, today, dayBars(date, v["today"] as List<Any?>?), vixPrev, o["rows"] as List<Map<String, Any?>>, raw, exp, ses)
        }
    }

    /** Each index's series as R72's signals read it at entry row [er]: the earlier sessions, then today's bars closed by then. */
    private fun series(x: Day, er: Int = PassedArms.Session.N + 1): Map<String, List<PassedArms.Bar5>> =
        x.hist.mapValues { (u, h) -> h + (x.today[u]?.let { PassedArms.bars5(it, er - 1) } ?: emptyList()) }

    private fun input(x: Day, und: String, er: Int, side: Int, today: Map<String, PassedArms.DayBars?> = x.today, vix: PassedArms.DayBars? = x.vix) =
        R72Combo.SizeInput(und, x.date, er, side, series(x, er), today, vix, x.vixPrev, x.expiries.getValue(und),
            { it in x.sessions.getValue(und) }, x.raw)

    @Test fun theDaysRawCandidatesAreR72sOwnBreaksOnTheModelsIndices() {
        for (x in days()) {
            val mine = BreadthDonchianArm.signals(series(x), x.date).filter { it.underlying in R72Combo.Size.MODEL_INDICES }
                .map { R72Combo.Cand(it.underlying, it.bar.entryRow, it.side) }.toSet()
            assertEquals(x.raw.toSet(), mine, "${x.date}: R199's raw candidates (kept and dropped) are R72's own breaks")
        }
    }

    @Suppress("UNCHECKED_CAST")
    @Test fun everyInputThePhoneComputesAndTheScoreAreTheResearchsOnThreeRealDays() {
        val names = R72ComboModel.FEATURES
        var n = 0
        val lots = HashSet<Int>()
        for (x in days()) for (r in x.rows) {
            val und = r["und"] as String
            val er = (r["er"] as Double).toInt()
            val side = if (r["side"] == "C") 1 else -1
            val want = (r["x"] as List<Any?>).map { d(it) }
            val tag = "${x.date} $und $er $side"
            // L's fit on the research's own 51 inputs, and on the phone's 37 (the 14 option-chain ones median-filled).
            assertEquals(d(r["score"]), R72Combo.Size.score(want.toDoubleArray()), 1e-12, "$tag: the score from all 51")
            val got = R72Combo.Size.features(input(x, und, er, side))
            names.forEachIndexed { i, name ->
                if (name in R72Combo.Size.APP_MISSING) { assertTrue(got[i].isNaN(), "$tag $name: never computed on the phone"); return@forEachIndexed }
                val w = want[i]
                if (w.isNaN()) assertTrue(got[i].isNaN(), "$tag $name: Python has none, got ${got[i]}")
                else assertEquals(w, got[i], 1e-9 * maxOf(1.0, kotlin.math.abs(w)), "$tag $name")
            }
            val sc = R72Combo.Size.scoreOf(input(x, und, er, side))!!
            assertEquals(d(r["score_app"]), sc, 1e-9, "$tag: the phone's score")
            lots += R72Combo.Size.lots(sc)
            n++
        }
        assertEquals(60, n)
        assertEquals(setOf(1, 2), lots, "both sizes appear")
    }

    @Test fun nothingFromTheEntryMinuteOnIsRead() {
        val rnd = java.util.Random(72)
        for (x in days()) for (r in x.rows) {
            val und = r["und"] as String
            val er = (r["er"] as Double).toInt()
            val side = if (r["side"] == "C") 1 else -1
            fun scramble(b: PassedArms.DayBars?): PassedArms.DayBars? = b?.let { y ->
                fun cut(a: DoubleArray) = DoubleArray(a.size) { k -> if (k < er) a[k] else 1e5 * (1 + rnd.nextDouble()) }
                PassedArms.DayBars(y.date, cut(y.o), cut(y.h), cut(y.l), cut(y.c))
            }
            val a = R72Combo.Size.features(input(x, und, er, side))
            val b = R72Combo.Size.features(input(x, und, er, side, x.today.mapValues { scramble(it.value) }, scramble(x.vix)))
            for (i in a.indices) assertTrue((a[i].isNaN() && b[i].isNaN()) || a[i] == b[i], "${x.date} $und $er ${R72ComboModel.FEATURES[i]}")
        }
    }

    @Test fun banknittyIsUnscoredAndBuysTwoLotsAFeedGapIsAFailure() {
        val x = days().first()
        val r = x.rows.first()
        val und = r["und"] as String
        val er = (r["er"] as Double).toInt()
        val side = if (r["side"] == "C") 1 else -1
        val bn = R72Combo.SizeInput("BANKNIFTY", x.date, er, side, series(x, er), x.today, x.vix, x.vixPrev, emptyList(), { true }, x.raw)
        assertNull(R72Combo.Size.scoreOf(bn), "the research never scored BANKNIFTY")
        assertEquals(2, R72Combo.Size.lots(R72Combo.Size.scoreOf(bn)))
        // (Second review: a feed gap is a failure - the app buys 1 lot - never "unscored", which buys 2.)
        assertFailsWith<R72Combo.Size.FeedGap>("the index's own minutes not in") { R72Combo.Size.scoreOf(input(x, und, er, side, x.today - und)) }
        val blank = PassedArms.DayBars(x.date, DoubleArray(PassedArms.Session.N) { Double.NaN }, DoubleArray(PassedArms.Session.N) { Double.NaN },
            DoubleArray(PassedArms.Session.N) { Double.NaN }, DoubleArray(PassedArms.Session.N) { Double.NaN })
        assertFailsWith<R72Combo.Size.FeedGap> { R72Combo.Size.scoreOf(input(x, und, er, side, x.today + (und to blank))) }
        // VIX not in: scored (that input takes its median), never a failure.
        assertNotNull(R72Combo.Size.scoreOf(input(x, und, er, side, vix = null)))
    }

    @Test fun aStaleHistoryLeavesTheGapAndPreviousRangeMissing() {
        val x = days()[1]
        val r = x.rows.first()
        val und = r["und"] as String
        val er = (r["er"] as Double).toInt()
        val side = if (r["side"] == "C") 1 else -1
        val ser = series(x, er)
        val last = ser.getValue(und).filter { it.date.isBefore(x.date) }.last().date
        fun with(prev: LocalDate?) = R72Combo.Size.features(R72Combo.SizeInput(und, x.date, er, side, ser, x.today, x.vix, x.vixPrev,
            x.expiries.getValue(und), { it in x.sessions.getValue(und) }, x.raw, prevSession = prev))
        val gap = R72ComboModel.FEATURES.indexOf("f_gap"); val pr = R72ComboModel.FEATURES.indexOf("f_prev_range")
        assertTrue(with(last)[gap].isFinite() && with(last)[pr].isFinite(), "the calendar's previous session is the series' own: read")
        assertTrue(with(last.minusDays(7))[gap].isNaN() && with(last.minusDays(7))[pr].isNaN(), "another day: left missing (median)")
        assertEquals(with(null)[gap], with(last)[gap])
    }

    @Test fun theBreadthAndDteHelpers() {
        val mon = LocalDate.of(2026, 11, 30)
        val tue = mon.plusDays(1)
        assertEquals(0, R72Combo.Size.sessionsAfter(tue, tue) { true }, "0 on an expiry day")
        assertEquals(3, R72Combo.Size.sessionsAfter(mon, mon.plusDays(4)) { it.dayOfWeek.value <= 5 && it != mon.plusDays(2) }, "a holiday skipped")
        val bar = PassedArms.Bar5(mon, 10, 100.0, 110.0, 90.0, 105.0)
        assertEquals(0.25, R72Combo.Size.bodyShare(bar, 1), 1e-12); assertEquals(-0.25, R72Combo.Size.bodyShare(bar, -1), 1e-12)
        assertTrue(R72Combo.Size.bodyShare(bar.copy(high = 100.0, low = 100.0), 1).isNaN())
        assertTrue(R72Combo.Size.breadth(emptyMap(), 1, mon, 10, 3).isNaN(), "no series: unknown")
    }
}
