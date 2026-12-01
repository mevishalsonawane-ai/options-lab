package com.optionslab.engine.orb

import java.time.LocalDate
import java.time.LocalDateTime
import java.util.zip.GZIPInputStream
import kotlin.math.abs
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

/**
 * "Liquidity K75: lock 750/250 + options-data gate + score skip, 1 lot" ([LiqK75], Boss's exception, 1 Dec 2026), held to the research's own
 * code (android/tools/liq_k75_fixture.py, from branch research/r196-pr19-reproduce):
 *  - the skip model ([LiqK75Model]): its numbers against the JSON, the score against L's T3 fit on 200 real R199 rows to 1e-9 (all 56 inputs,
 *    and the 49 the phone computes with the 7 cross-index ones median-filled), the cut and unscored;
 *  - the gate: the semi-volatility and Parkinson RV against R199's functions on 49 real signals and synthetic minutes, the phone's ATM IV
 *    against the generator's Black-76, fk_semi30 and the threshold (its verdict against R199's own on the 34 both know);
 *  - the exit ([LiqK75.simulate]) against R213 E's `simulate` with the K75 shape, with no stop and with the -80% disaster stop, on 60 real
 *    1-ITM paths and 30 synthetic ones (gaps, missing minutes, a crash, an early square-off);
 *  - the phone's own inputs computed from 40 real signals' minutes (every book, each side, T1 / T2 / T3) against R199 / R200's values, and its
 *    IV-based inputs against R213 Y's own phone IV and semi-volatility and the data vendor's IV (R199's atm_iv).
 */
class LiqK75Test {
    @Suppress("UNCHECKED_CAST")
    private fun fx(name: String): Map<String, Any?> = MiniJson.parse(javaClass.getResourceAsStream("/liqk75/$name.json")!!.bufferedReader().readText()) as Map<String, Any?>

    @Suppress("UNCHECKED_CAST")
    private fun gz(name: String): Map<String, Any?> =
        MiniJson.parse(GZIPInputStream(javaClass.getResourceAsStream("/liqk75/$name.json.gz")!!).bufferedReader().readText()) as Map<String, Any?>

    private fun d(v: Any?): Double = (v as Number?)?.toDouble() ?: Double.NaN
    private fun arr(x: Any?, n: Int = PassedArms.Session.N): DoubleArray {
        val l = (x as List<*>).map { d(it) }
        return DoubleArray(maxOf(n, l.size)) { if (it < l.size) l[it] else Double.NaN }
    }
    private fun same(a: Double, b: Double, tol: Double, what: String) {
        if (a.isNaN() || b.isNaN()) assertEquals(a.isNaN(), b.isNaN(), "$what: $a vs $b") else assertTrue(abs(a - b) <= tol * maxOf(1.0, abs(b)), "$what: $a vs $b")
    }

    // ---- the model ----------------------------------------------------------------------------------------------------------------------

    @Suppress("UNCHECKED_CAST")
    @Test fun theModelIsTheResearchsT3Fit() {
        val m = fx("model")
        assertEquals(m["features"] as List<String>, LiqK75Model.FEATURES)
        assertEquals(56, LiqK75Model.FEATURES.size)
        for ((name, a) in listOf("median" to LiqK75Model.MEDIAN, "mean" to LiqK75Model.MEAN, "scale" to LiqK75Model.SCALE, "coef" to LiqK75Model.COEF)) {
            val l = (m[name] as List<*>).map { d(it) }
            assertEquals(l.size, a.size, name)
            for (k in l.indices) assertEquals(l[k], a[k], name + k)
        }
        assertEquals(d(m["intercept"]), LiqK75Model.INTERCEPT)
        assertEquals(d(m["cut"]), LiqK75Model.CUT)
        assertEquals(0.37124351891599044, LiqK75Model.CUT, "L's T3 skip cut, as the task and C/frozen_rules.json say")
        assertEquals(d(m["gate"]), LiqK75.GATE)
        assertEquals(0.8127798311860422, LiqK75.GATE, "the gate's T3 threshold (C/frozen_rules.json)")
        assertEquals(6.0, LiqK75Model.CLIP)
        assertEquals(m["app_missing"] as List<String>, LiqK75.APP_MISSING)
        assertTrue(LiqK75.APP_MISSING.all { it in LiqK75Model.FEATURES })
    }

    @Suppress("UNCHECKED_CAST")
    @Test fun theScoreIsTheResearchsOnRealRowsToOneInABillion() {
        val f = fx("score")
        val rows = f["rows"] as List<Map<String, Any?>>
        assertEquals(200, rows.size)
        val miss = LiqK75.APP_MISSING.map { LiqK75Model.FEATURES.indexOf(it) }
        var skipped = 0; var differ = 0
        for ((i, r) in rows.withIndex()) {
            val x = arr(r["x"], 0)
            assertEquals(56, x.size)
            val s = LiqK75.score(x)
            assertTrue(abs(s - d(r["score"])) < 1e-9, "row $i: $s vs ${r["score"]}")
            assertEquals(r["skipped"] as Boolean, LiqK75.skipped(s), "row $i")
            val xa = x.copyOf().also { a -> miss.forEach { a[it] = Double.NaN } }
            val sa = LiqK75.score(xa)
            assertTrue(abs(sa - d(r["score_app"])) < 1e-9, "row $i (phone): $sa vs ${r["score_app"]}")
            assertEquals(r["skipped_app"] as Boolean, LiqK75.skipped(sa), "row $i (phone)")
            if (LiqK75.skipped(s)) skipped++
            if (LiqK75.skipped(s) != LiqK75.skipped(sa)) differ++
        }
        assertTrue(skipped in 10..120, "some rows skipped, most taken: $skipped")
        assertTrue(differ < 30, "the 7 median-filled inputs change few decisions: $differ of 200")
    }

    @Test fun theCutAndUnscored() {
        assertFalse(LiqK75.skipped(LiqK75Model.CUT), "at the cut: taken (the research skips under it)")
        assertTrue(LiqK75.skipped(Math.nextDown(LiqK75Model.CUT)))
        assertFalse(LiqK75.skipped(null), "unscored: taken")
        assertFalse(LiqK75.skipped(Double.NaN), "unscored: taken")
        // every input missing: the medians' score - a real number, never NaN
        val s = LiqK75.score(DoubleArray(56) { Double.NaN })
        assertTrue(s.isFinite() && s in 0.0..1.0)
        // the clip: an input far out moves the score no more than 6 standard deviations
        val k = LiqK75Model.FEATURES.indexOf("pcr3")
        val a = DoubleArray(56) { Double.NaN }.also { it[k] = 1e9 }
        val b = DoubleArray(56) { Double.NaN }.also { it[k] = LiqK75Model.MEAN[k] + 6 * LiqK75Model.SCALE[k] }
        assertEquals(LiqK75.score(b), LiqK75.score(a), 1e-15)
    }

    // ---- the gate -----------------------------------------------------------------------------------------------------------------------

    @Suppress("UNCHECKED_CAST")
    @Test fun theGateIsTheResearchsOnRealSignalsAndSyntheticMinutes() {
        val f = fx("gate")
        val rows = f["rows"] as List<Map<String, Any?>>
        assertTrue(rows.size >= 40, "${rows.size} real signals")
        var agreeResearch = 0; var bothKnown = 0
        for ((i, r) in rows.withIndex()) {
            val t = (r["t"] as Double).toInt(); val side = (r["side"] as Double).toInt()
            val h = arr(r["h"]); val l = arr(r["l"]); val c = arr(r["c"])
            same(LiqK75.semiVolPct(c, t, side), d(r["semi"]), 1e-12, "semi $i")
            same(LiqK75.parkinsonRvPct(h, l, t), d(r["park"]), 1e-12, "park $i")
            val day = LocalDate.parse(r["day"] as String); val ex = LocalDate.parse(r["expiry"] as String)
            val k = d(r["strike"]); val step = d(r["step"])
            assertEquals(k, LiqK75.atm(c[t], step), "the ATM strike $i")
            val years = LiqK75.yearsTo(day, t, ex)
            val ivs = listOfNotNull(LiqK75.ivPct(d(r["ce"]), true, c[t], k, years).takeIf { it.isFinite() && it > 0 },
                LiqK75.ivPct(d(r["pe"]), false, c[t], k, years).takeIf { it.isFinite() && it > 0 })
            val iv = if (ivs.isEmpty()) Double.NaN else ivs.average()
            same(iv, d(r["iv"]), 1e-6, "iv $i")
            val fk = LiqK75.fkSemi30(c, t, side, iv)
            same(fk, d(r["fk"]), 1e-6, "fk $i")
            val legs = mapOf(("C" to k) to LiqK75.Leg(c.map { Double.NaN }.toDoubleArray().also { it[t] = d(r["ce"]) }, DoubleArray(375) { Double.NaN }, DoubleArray(375) { Double.NaN }),
                ("P" to k) to LiqK75.Leg(DoubleArray(375) { Double.NaN }.also { it[t] = d(r["pe"]) }, DoubleArray(375) { Double.NaN }, DoubleArray(375) { Double.NaN }))
            same(LiqK75.atmIvAt(LiqK75.Chain(k, step, ex, legs), c, day, t), d(r["iv"]), 1e-6, "atmIvAt $i")
            val rf = d(r["research_fk"])
            if (rf.isFinite() && fk.isFinite()) { bothKnown++; if ((rf >= LiqK75.GATE) == (fk >= LiqK75.GATE)) agreeResearch++ }
        }
        // the phone's IV is not the data vendor's (about 1% above it): its gate agrees with the research's on 33 of the 34 real signals both know
        assertEquals(34, bothKnown, "signals whose fk_semi30 both know")
        assertTrue(agreeResearch >= 33, "$agreeResearch of $bothKnown")
        for ((i, r) in (f["synthetic"] as List<Map<String, Any?>>).withIndex()) {
            val t = (r["t"] as Double).toInt(); val side = (r["side"] as Double).toInt()
            same(LiqK75.semiVolPct(arr(r["c"]), t, side), d(r["semi"]), 1e-12, "synthetic semi $i")
            same(LiqK75.parkinsonRvPct(arr(r["h"]), arr(r["l"]), t), d(r["park"]), 1e-12, "synthetic park $i")
        }
    }

    @Test fun theGatesEdges() {
        assertEquals(true, LiqK75.gatePasses(LiqK75.GATE), "at the threshold: taken")
        assertEquals(false, LiqK75.gatePasses(Math.nextDown(LiqK75.GATE)))
        assertNull(LiqK75.gatePasses(Double.NaN), "unknown: taken as the research")
        // the day's first minutes: under 15 returns -> unknown
        val c = DoubleArray(375) { Double.NaN }.also { for (r in 0..14) it[r] = 100.0 + r }
        assertTrue(LiqK75.semiVolPct(c, 14, 1).isNaN(), "14 returns: unknown")
        c[15] = 116.0
        assertTrue(LiqK75.semiVolPct(c, 15, 1).isFinite(), "15 returns: known")
        assertEquals(0.0, LiqK75.semiVolPct(c, 15, -1), "a put counts only falls: none")
        // IV: unknown or 0 -> NaN; under 1 -> divided by 1
        assertTrue(LiqK75.volRatio(10.0, Double.NaN).isNaN())
        assertTrue(LiqK75.volRatio(10.0, 0.0).isNaN())
        assertEquals(10.0, LiqK75.volRatio(10.0, 0.5))
        assertTrue(LiqK75.volRatio(-1.0, 10.0).isNaN())
        // a minute with no print at the signal: no IV, unknown
        val chain = LiqK75.Chain(100.0, 1.0, LocalDate.of(2026, 1, 27), emptyMap())
        assertTrue(LiqK75.atmIvAt(chain, DoubleArray(375) { 100.0 }, LocalDate.of(2026, 1, 20), 30).isNaN())
        // expiry passed: no time, no IV
        assertTrue(LiqK75.ivPct(5.0, true, 100.0, 100.0, 0.0).isNaN())
        assertTrue(LiqK75.yearsTo(LocalDate.of(2026, 1, 27), 374, LocalDate.of(2026, 1, 27)) <= 0, "15:30 on the expiry: no time left")
    }

    // ---- the exit -----------------------------------------------------------------------------------------------------------------------

    @Suppress("UNCHECKED_CAST")
    @Test fun everyExitIsTheResearchsWithAndWithoutTheDisasterStop() {
        val f = gz("exit")
        assertEquals("E3|lock 750/250 tgt none stop none time 30|1ITM|noix", f["shape"])
        val cases = f["cases"] as List<Map<String, Any?>>
        val whys = HashSet<String>()
        var stopExits = 0
        for ((i, k) in cases.withIndex()) {
            val o = arr(k["o"]); val h = arr(k["h"]); val l = arr(k["l"]); val c = arr(k["c"])
            val e = (k["entry_row"] as Double).toInt(); val sq = (k["sq"] as Double).toInt(); val lot = (k["lot"] as Double).toInt()
            for ((key, stop) in listOf("none" to null, "disaster" to LiqK75.DISASTER_STOP)) {
                val want = k[key] as Map<String, Any?>?
                val got = LiqK75.simulate(o, h, l, c, e, sq, lot, stop)
                if (want == null) { assertNull(got, "case $i $key: no fill"); continue }
                assertNotNull(got, "case $i $key")
                assertEquals(d(want["entry"]), got.entry, "case $i $key entry")
                assertEquals((want["fill_row"] as Double).toInt(), got.fillRow, "case $i $key fill row")
                assertEquals((want["exit_row"] as Double).toInt(), got.exitRow, "case $i $key exit row")
                assertEquals(want["why"], got.why, "case $i $key why")
                assertTrue(abs(d(want["exit"]) - got.exit) < 1e-9, "case $i $key exit ${want["exit"]} vs ${got.exit}")
                whys += got.why
                if (key == "disaster" && got.why == LiqK75.WHY_STOP) stopExits++
                if (k["kind"] == "real" && key == "disaster") {
                    val n = k["none"] as Map<String, Any?>
                    assertEquals(d(n["exit"]), got.exit, "case $i: on a real path the -80% never acts (the research's stop none = with it)")
                }
            }
        }
        assertTrue(LiqK75.WHY_LOCK in whys && LiqK75.WHY_TIME in whys, "$whys")
        assertTrue(stopExits > 0, "a synthetic crash reaches the disaster stop")
    }

    @Test fun theLockStepsAndTheStop() {
        val lot = 30
        val e = 100.0
        // +750 a lot gross = +25 on a lot of 30: locks +500 a lot (+16.67), then +250 a lot (8.33) a step
        assertNull(LiqK75.lockLevel(e, e + 24.99, lot))
        assertEquals(ProfitLock.onTick(e + 500.0 / 30), LiqK75.lockLevel(e, e + 25.0, lot))
        assertEquals(ProfitLock.onTick(e + 500.0 / 30), LiqK75.lockLevel(e, e + 33.0, lot), "short of the next step: the same lock")
        assertEquals(ProfitLock.onTick(e + 750.0 / 30), LiqK75.lockLevel(e, e + 1000.0 / 30, lot), "+1,000 locks +750")
        assertEquals(ProfitLock.onTick(e + 1000.0 / 30), LiqK75.lockLevel(e, e + 1250.0 / 30 + 0.01, lot), "+1,250 locks +1,000")
        assertEquals(e + 25.0, LiqK75.firstTrigger(e, lot))
        // the disaster stop: -80%, on the tick, under the fill; the higher of it and the lock rests
        assertEquals(20.0, LiqK75.disasterStop(100.0))
        assertEquals(0.05, LiqK75.disasterStop(0.3), "a tiny fill: one tick")
        assertNull(LiqK75.disasterStop(0.05), "no room under the fill")
        assertNull(LiqK75.disasterStop(Double.NaN))
        assertEquals(20.0, LiqK75.stopAt(e, null, lot))
        assertEquals(20.0, LiqK75.stopAt(e, e + 10, lot))
        assertEquals(ProfitLock.onTick(e + 500.0 / 30), LiqK75.stopAt(e, e + 26, lot))
        assertEquals(LiqK75.WHY_STOP, LiqK75.whyAt(20.0, e, null, lot))
        assertEquals(LiqK75.WHY_LOCK, LiqK75.whyAt(LiqK75.stopAt(e, e + 26, lot), e, e + 26, lot))
        // per lot: 2 lots keep the same premium levels (the trades are 1 lot; the levels never depend on the lots)
        assertEquals(LiqK75.lock(lot).level(e, e + 30), PassedArms.RsLock(750.0, 250.0, 30).level(e, e + 30))
        assertEquals(1, LiqK75.LOTS)
    }

    @Test fun theTimeExitAndCovers() {
        val fill = LocalDateTime.of(2026, 6, 2, 10, 5, 41)
        assertEquals(LocalDateTime.of(2026, 6, 2, 10, 35), LiqK75.timeDueAt(fill), "30 minutes from the fill minute (its 30th minute's close)")
        assertFalse(LiqK75.timeDue(fill, LocalDateTime.of(2026, 6, 2, 10, 34, 59)))
        assertTrue(LiqK75.timeDue(fill, LocalDateTime.of(2026, 6, 2, 10, 35)))
        for (b in LiquidityRules.BOOKS) assertTrue(LiqK75.covers(b.source), b.source)
        assertFalse(LiqK75.covers(BreadthDonchianArm.SOURCE))
        assertFalse(LiqK75.covers(LiquidityRules.BOOKS.first().label + "x"))
        assertEquals("${LiqK75.WHY_LOCK} (${LiqK75.STATUS})", LiqK75.whyWords(LiqK75.WHY_LOCK))
        assertNull(LiqK75.whyWords("stop"))
        assertTrue("1 lot" in LiqK75.words(100.0, 30) && "20.00" in LiqK75.words(100.0, 30) && "125.00" in LiqK75.words(100.0, 30))
        assertFalse(LiqK75.DIAG.contains("₹"), "the diagnostics hide rupee figures")
    }

    // ---- the phone's inputs -------------------------------------------------------------------------------------------------------------

    @Suppress("UNCHECKED_CAST")
    private fun input(r: Map<String, Any?>, scramble: Boolean = false): LiqK75.Input {
        val day = LocalDate.parse(r["day"] as String)
        val t = (r["t"] as Double).toInt()
        fun a(x: Any?): DoubleArray = arr(x).also { if (scramble) for (k in t + 1 until it.size) it[k] = 1e6 + k }
        val bars = (r["bars"] as List<List<Any?>>).map { b ->
            val m = (b[1] as Double).toInt()
            Bar(LocalDate.parse(b[0] as String).atTime(m / 60, m % 60), d(b[2]), d(b[3]), d(b[4]), d(b[5]))
        }
        val chain = (r["chain"] as Map<String, List<List<Any?>>>).entries.associate { (k, v) ->
            val (s, strike) = k.split("|")
            (s to strike.toDouble()) to LiqK75.Leg(a(v[0]), a(v[1]), a(v[2]))
        }
        val sessions = (r["sessions"] as List<String>).map { LocalDate.parse(it) }.toSet()
        return LiqK75.Input(r["und"] as String, day, (r["tf"] as Double).toInt(), (r["side"] as Double).toInt(), t, bars, d(r["level"]),
            d(r["target"]).takeIf { it.isFinite() }, PassedArms.DayBars(day, a(r["o"]), a(r["h"]), a(r["l"]), a(r["c"])), d(r["prev_close"]),
            d(r["prev_high"]), d(r["prev_low"]), a(r["vix"]), d(r["vix_prev_close"]), (r["vix_daily"] as List<*>).map { d(it) },
            LiqK75.Chain(d(r["k0"]), d(r["step"]), LocalDate.parse(r["expiry"] as String), chain),
            (r["expiries"] as List<String>).map { LocalDate.parse(it) }, { it in sessions }, (r["lot"] as Double).toInt())
    }

    @Suppress("UNCHECKED_CAST")
    @Test fun thePhonesInputsAreTheResearchsOnRealSignals() {
        val f = gz("features")
        val names = f["features"] as List<String>
        assertEquals(LiqK75Model.FEATURES, names)
        val ivBased = setOf("atm_iv", "atm_iv_chg", "fk_semi30", "fk_park30", "strad_vs_0920")
        val rows = f["rows"] as List<Map<String, Any?>>
        assertEquals(40, rows.size)
        // every book (FINNIFTY's 30-minute one with its 60-minute frame), each side, each of T1 / T2 / T3
        val books = rows.map { Triple(it["und"] as String, (it["tf"] as Double).toInt(), it["block"] as String) }.toSet()
        for (b in LiquidityRules.BOOKS) for (blk in listOf("T1", "T2", "T3"))
            assertTrue(Triple(LiquidityRules.underlyingOf(b), LiquidityRules.minutesOf(b), blk) in books, "${b.source} $blk")
        assertEquals(setOf(1, -1), rows.map { (it["side"] as Double).toInt() }.toSet())
        val ivAt = names.indexOf("atm_iv"); val fkAt = names.indexOf("fk_semi30")
        var yKnown = 0; var yAgree = 0; var vKnown = 0; var vClose = 0
        val agree = HashMap<String, Int>()
        val off = HashMap<String, MutableList<Int>>()
        for ((i, r) in rows.withIndex()) {
            val got = LiqK75.features(input(r))
            val research = arr(r["research"], 0)
            val phone = r["phone"] as Map<String, Any?>
            for ((k, n) in names.withIndex()) {
                when {
                    n in LiqK75.APP_MISSING -> assertTrue(got[k].isNaN(), "$n is median-filled")
                    n in ivBased -> same(got[k], d(phone[n]), 1e-6, "row $i $n (the phone's IV, its ATM from the index close)")
                    else -> if (if (got[k].isNaN() || research[k].isNaN()) got[k].isNaN() == research[k].isNaN() else abs(got[k] - research[k]) <= 1e-9 * maxOf(1.0, abs(research[k])))
                        agree.merge(n, 1, Int::plus) else { agree.merge(n, 0, Int::plus); off.getOrPut(n) { ArrayList() } += i }
                }
            }
            // R213 Y's own values for the row (its phone IV over the last 3 rows, at the vendor's ATM strike; its semi-volatility): the same
            val y = r["y"] as Map<String, Any?>
            val t = (r["t"] as Double).toInt()
            same(LiqK75.semiVolPct(arr(r["c"]), t, (r["side"] as Double).toInt()), d(y["semi"]), 1e-9, "row $i semi against Y")
            same(LiqK75.parkinsonRvPct(arr(r["h"]), arr(r["l"]), t), d(y["park"]), 1e-9, "row $i Parkinson against Y")
            if (got[ivAt].isFinite() && d(y["iv_last"]).isFinite()) { yKnown++; if (abs(got[ivAt] - d(y["iv_last"])) <= 1e-6 * maxOf(1.0, d(y["iv_last"]))) yAgree++ }
            // and beside the data vendor's IV the research used (R199's atm_iv)
            if (got[ivAt].isFinite() && research[ivAt].isFinite()) { vKnown++; if (abs(got[ivAt] / research[ivAt] - 1) < 0.05) vClose++ }
            if (got[fkAt].isFinite()) assertTrue(got[fkAt] > 0, "row $i fk")
            // only rows up to the signal's last minute are read
            assertEquals(got.toList(), LiqK75.features(input(r, scramble = true)).toList(), "row $i: later minutes change nothing")
            val sc = LiqK75.score(got)
            assertTrue(sc.isFinite())
        }
        // Every input the phone computes is the research's on every row, but for the two 30-minute OI changes on row 18 (FINNIFTY, 1 Feb 2026,
        // the Budget-day session): the research's OI arrays come from its own OI source (R199's liqdata.oi_arrays), which has the 27,050
        // strike's OI 30 minutes back; the lake's WEEK file this fixture reads lacks it, so the phone's sum is unknown there (the fixture's
        // data, not the phone's maths; every other OI input agrees on every row).
        val wrong = agree.filter { it.value < rows.size }
        assertEquals(setOf("oi_chg30_own", "oi_chg30_opp"), wrong.keys, "inputs that differ from the research on some rows: $wrong (rows $off)")
        for (n in wrong.keys) assertEquals<List<Int>?>(listOf(18), off[n], "$n differs only on row 18")
        // Y's phone IV: the same on all 40 rows
        assertEquals(40, yKnown); assertEquals(40, yAgree, "$yAgree of $yKnown against Y")
        // the vendor's IV: within 5% on 38 of 40 (the phone's is about 1% above it); the other two are FINNIFTY rows (18 Mar and 14 Aug 2026)
        // where R199's sessions-to-expiry put the expiry a month after the option file's series - the phone reads its expiry from the
        // instrument list, so that is the research's, not the app's
        assertEquals(40, vKnown); assertEquals(38, vClose, "$vClose of $vKnown within 5% of the vendor's IV")
    }
}
