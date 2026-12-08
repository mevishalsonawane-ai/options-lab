package com.optionslab.ira

import com.optionslab.engine.KiteTicks
import com.optionslab.ira.OrderFlow.Role
import java.lang.management.ManagementFactory
import java.security.MessageDigest
import kotlin.random.Random
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

/**
 * The order flow's memory and speed on a whole day (2 Dec 2026: Boss's crash, an OutOfMemoryError on the order-flow
 * thread at 15:05, inside [OrderFlow.rollingMean] under [OrderFlow.Board.read]). Each read boxed every second's value
 * (a `(Bar) -> Double` lambda returns a boxed Double), sorted a boxed copy of 1,800 seconds for the feed's median, and
 * copied every ATM option's 30 minutes just to sum its last 60 s - four times a second per underlying. The reads must
 * stay exactly what they were; only the garbage goes.
 */
class OrderFlowBudgetTest {
    /** 2 Dec 2026, 09:15 IST (epoch ms). */
    private val OPEN = java.time.LocalDateTime.of(2026, 12, 2, 9, 15).atZone(java.time.ZoneId.of("Asia/Kolkata")).toEpochSecond() * 1000

    // ---- the old functions, copied as they were at b27e658, to hold the new ones to ----

    private fun oldRolling(bars: List<OrderFlow.Bar>, n: Int, f: (OrderFlow.Bar) -> Double): DoubleArray {
        val out = DoubleArray(bars.size)
        var lo = 0; var s = 0.0
        for (i in bars.indices) {
            s += f(bars[i])
            while (bars[lo].sec <= bars[i].sec - n) { s -= f(bars[lo]); lo++ }
            out[i] = s
        }
        return out
    }

    private fun oldRollingMean(bars: List<OrderFlow.Bar>, n: Int, f: (OrderFlow.Bar) -> Double): DoubleArray {
        val out = DoubleArray(bars.size)
        var lo = 0; var s = 0.0; var k = 0
        for (i in bars.indices) {
            val v = f(bars[i]); if (!v.isNaN()) { s += v; k++ }
            while (bars[lo].sec <= bars[i].sec - n) { val u = f(bars[lo]); if (!u.isNaN()) { s -= u; k-- }; lo++ }
            out[i] = if (k > 0) s / k else Double.NaN
        }
        return out
    }

    private fun oldWindow(bars: List<OrderFlow.Bar>, nowSec: Long, n: Int, f: (OrderFlow.Bar) -> Double): Double {
        var s = 0.0
        for (i in bars.indices.reversed()) { val b = bars[i]; if (b.sec <= nowSec - n) break; if (b.sec <= nowSec) s += f(b) }
        return s
    }

    private fun oldMedian(xs: Collection<Double>): Double? {
        val s = xs.filter { !it.isNaN() }.sorted()
        if (s.isEmpty()) return null
        return if (s.size % 2 == 1) s[s.size / 2] else (s[s.size / 2 - 1] + s[s.size / 2]) / 2
    }

    private fun bar(sec: Long, v: Double) = OrderFlow.Bar(sec, 100.0, 100.0, v, 0, 0, 0, Double.NaN, Double.NaN, Double.NaN, 0, pdepth = v)

    /** Bars at [n] seconds: gaps of 1-40 s (quiet stretches), some repeated or backwards seconds, values with NaN, ±Inf, -0.0. */
    private fun randomBars(r: Random, n: Int, odd: Boolean): List<OrderFlow.Bar> {
        var sec = 1_700_000_000L + r.nextLong(0, 1000)
        return List(n) {
            sec += when {
                odd && r.nextInt(50) == 0 -> -r.nextLong(0, 5)   // the same or an earlier second (never in the app; the loop must agree anyway)
                r.nextInt(20) == 0 -> r.nextLong(2, 40)
                else -> 1
            }
            val v = when (r.nextInt(30)) {
                0, 1, 2 -> Double.NaN
                3 -> if (odd) Double.POSITIVE_INFINITY else 0.0
                4 -> -0.0
                5 -> r.nextDouble(-1e12, 1e12)
                else -> r.nextDouble(-1.0, 1.0) * 1000
            }
            bar(sec, v)
        }
    }

    /**
     * The same doubles bit for bit (-0.0 is not 0.0), every NaN counted as one: Java cannot tell NaNs apart (toString,
     * compare and isNaN agree), and the sign of a NaN from Inf - Inf is the processor's and the JIT's, not the code's.
     */
    private fun sameBits(a: DoubleArray, b: DoubleArray, why: String) {
        assertEquals(a.size, b.size, why)
        for (i in a.indices) assertEquals(a[i].toBits(), b[i].toBits(), "$why at $i: ${a[i]} vs ${b[i]}")
    }

    /** The bars' seconds and [f]'s values as the primitive arrays the board fills. */
    private fun arrays(bars: List<OrderFlow.Bar>, pad: Int = 0): Pair<LongArray, DoubleArray> {
        val s = LongArray(bars.size + pad) { 99 }; val v = DoubleArray(bars.size + pad) { 7.0 }
        for (i in bars.indices) { s[i] = bars[i].sec; v[i] = bars[i].pdepth }
        return s to v
    }

    @Test fun theRollingMeansAndSumsMatchTheOldOnesBitForBit() {
        val r = Random(20261202)
        val sizes = listOf(0, 1, 2, 3, 9, 10, 11, 59, 60, 61, 299, 300, 301, 1801, 25_000)
        for (odd in listOf(false, true)) for (size in sizes) for (w in listOf(1, 2, 10, 60, 300, 1800)) repeat(3) {
            val bars = randomBars(r, size, odd)
            val f: (OrderFlow.Bar) -> Double = { it.pdepth }
            val why = "size $size window $w odd $odd"
            val oldM = oldRollingMean(bars, w, f); val oldS = oldRolling(bars, w, f)
            sameBits(oldM, OrderFlow.rollingMean(bars, w) { it.pdepth }, "rollingMean $why")
            sameBits(oldS, OrderFlow.rolling(bars, w) { it.pdepth }, "rolling $why")
            // The board's own: scratch arrays longer than the bars (stale values past [len] must not leak in).
            val (secs, vals) = arrays(bars, pad = 5)
            val out = DoubleArray(size + 5) { -3.0 }
            sameBits(oldM, OrderFlow.rollingMeanInto(secs, vals, size, w, out).copyOf(size), "rollingMeanInto $why")
            sameBits(oldS, OrderFlow.rollingInto(secs, vals, size, w, out).copyOf(size), "rollingInto $why")
            for (now in listOf(bars.lastOrNull()?.sec ?: 0L, (bars.lastOrNull()?.sec ?: 0L) - 7, (bars.firstOrNull()?.sec ?: 0L) - 1))
                assertEquals(oldWindow(bars, now, w, f).toBits(), OrderFlow.window(bars, now, w) { it.pdepth }.toBits(), "window $why")
        }
    }

    @Test fun theEdgeWindowsAreTheOldOnes() {
        // Empty: nothing out. Shorter than the window: the mean of what there is. All NaN: NaN. A window of one second.
        assertEquals(0, OrderFlow.rollingMean(emptyList(), 60) { it.pdepth }.size)
        assertEquals(0, OrderFlow.rollingMeanInto(LongArray(0), DoubleArray(0), 0, 60, DoubleArray(0)).size)
        val short = listOf(bar(10, 1.0), bar(11, Double.NaN), bar(12, 3.0))
        sameBits(doubleArrayOf(1.0, 1.0, 2.0), OrderFlow.rollingMean(short, 60) { it.pdepth }, "short")
        val nan = listOf(bar(10, Double.NaN), bar(11, Double.NaN))
        assertTrue(OrderFlow.rollingMean(nan, 10) { it.pdepth }.all { it.isNaN() })
        sameBits(doubleArrayOf(1.0, Double.NaN, 3.0), OrderFlow.rollingMean(short, 1) { it.pdepth }, "window 1")
        val (s, v) = arrays(short)
        sameBits(doubleArrayOf(1.0, Double.NaN, 3.0), OrderFlow.rollingMeanInto(s, v, 3, 1, DoubleArray(3)), "window 1 into")
        // A window under one second is not a window (the old loop could run past the end): refused, never read stale scratch.
        assertTrue(runCatching { OrderFlow.rollingMeanInto(s, v, 3, 0, DoubleArray(3)) }.isFailure)
        assertTrue(runCatching { OrderFlow.rollingInto(s, v, 4, 10, DoubleArray(3)) }.isFailure)
    }

    @Test fun thePrimitiveMedianIsTheOldOne() {
        val r = Random(7)
        for (size in listOf(0, 1, 2, 3, 4, 10, 200, 300, 1801)) repeat(20) {
            val xs = DoubleArray(size) { if (r.nextInt(8) == 0) Double.NaN else if (r.nextInt(10) == 0) -0.0 else r.nextInt(-50, 50).toDouble() / 4 }
            val old = oldMedian(xs.toList())
            val got = TrapGuard.medianInPlace(xs.copyOf(size + 3), size)
            assertEquals(old?.toBits(), got?.toBits(), "size $size")
            assertEquals(old?.toBits(), TrapGuard.median(xs.toList())?.toBits())
            // The feed-stuffing check on the median taken in place: the same answer as on the boxed list.
            val ints = xs.map { if (it.isNaN()) 0 else Math.abs(it.toInt()) }
            val m = TrapGuard.medianInPlace(DoubleArray(ints.size) { ints[it].toDouble() }, ints.size)
            for ((two, v) in listOf(0 to 0L, 30 to 0L, 30 to 5L, 200 to 0L))
                assertEquals(TrapGuard.stuffing(ints, two, v), TrapGuard.stuffingAt(m, two, v), "stuffing size $size $two $v")
        }
        assertTrue(runCatching { TrapGuard.medianInPlace(DoubleArray(2), 3) }.isFailure)
    }

    // ---- a whole day ----

    private data class Day(val board: OrderFlow.Board, val fingerprint: String, val reads: Int, val readNanos: Long, val readBytes: Long)

    private fun level(p: Double, q: Long, o: Int) = KiteTicks.Level(p, q, o)

    /**
     * A busy day from 09:15 to 15:30 for BANKNIFTY's future and its ATM ±2 calls and puts (11 instruments): 1-4 packets a
     * second each, a quiet stretch, repeats, older states, a crossed book, lopsided pushes - read [readsPerSec] times a
     * second as the pump does. Every read's every field is folded into a fingerprint.
     */
    private fun day(seconds: Int, readsPerSec: Int, seed: Int = 42): Day {
        val r = Random(seed)
        val b = OrderFlow.Board()
        val opts = (1..10).map { i -> OrderFlow.Board.Entry(100L + i, "BANKNIFTY", if (i % 2 == 0) Role.CE else Role.PE, 55_000.0 + (i / 2 - 2) * 100) }
        b.layout(listOf(OrderFlow.Board.Entry(1, "BANKNIFTY", Role.FUTURE)) + opts)
        val vol = HashMap<Long, Long>(); val px = HashMap<Long, Double>()
        px[1] = 55_000.0; for (o in opts) px[o.token] = 200.0
        val md = MessageDigest.getInstance("SHA-256")
        var reads = 0; var nanos = 0L; var bytes = 0L
        val mx = ManagementFactory.getThreadMXBean() as com.sun.management.ThreadMXBean
        val me = Thread.currentThread().id
        var push = 0
        for (s in 0 until seconds) {
            val quiet = s in 4_000 until 4_090   // a 90 s hole in the feed
            if (s % 600 == 0) push = r.nextInt(-1, 2)
            val baseMs = OPEN + s * 1000L
            val events = ArrayList<Pair<Long, KiteTicks.Tick>>()
            if (!quiet) for (tok in listOf(1L) + opts.map { it.token }) {
                repeat(if (tok == 1L) r.nextInt(1, 5) else r.nextInt(0, 3)) {
                    val step = if (tok == 1L) 0.05 * r.nextInt(-4, 5) + push * 0.05 else 0.05 * r.nextInt(-2, 3)
                    val p = ((px.getValue(tok) + step) * 20).let { Math.round(it) / 20.0 }; px[tok] = p
                    val traded = if (r.nextInt(3) == 0) 0L else if (r.nextInt(200) == 0) r.nextLong(5_000, 50_000) else r.nextLong(1, 300) * 15
                    val v = (vol[tok] ?: 1000L) + traded
                    val older = r.nextInt(300) == 0
                    if (!older) vol[tok] = v
                    val bid = p - 0.05; val ask = if (r.nextInt(500) == 0) bid else p + 0.05   // now and then a locked book
                    val bq = r.nextLong(1, 600) + (if (push > 0) 200 else 0); val aq = r.nextLong(1, 600) + (if (push < 0) 200 else 0)
                    val last = if (r.nextBoolean()) ask else bid
                    val depth = KiteTicks.Depth(
                        listOf(level(bid, bq, 3), level(bid - 0.05, r.nextLong(0, 900), 2), level(bid - 0.1, r.nextLong(0, 900), 4),
                            level(bid - 0.15, r.nextLong(0, 5000), 1), level(bid - 0.2, r.nextLong(0, 900), 2)),
                        listOf(level(ask, aq, 3), level(ask + 0.05, r.nextLong(0, 900), 2), level(ask + 0.1, r.nextLong(0, 900), 4),
                            level(ask + 0.15, r.nextLong(0, 900), 1), level(ask + 0.2, r.nextLong(0, 5000), 2)))
                    val ms = baseMs + r.nextLong(0, 1000)
                    val t = KiteTicks.Tick(tok, last, volume = if (older) v - traded - 15 else v, oi = 1_000_000L + s * (if (tok == 1L) 7L else 1L),
                        bid = bid, ask = ask, bidQty = bq, askQty = aq, buyQty = r.nextLong(1000, 9000), sellQty = r.nextLong(1000, 9000),
                        lastTradeTime = if (traded > 0) ms / 1000 - r.nextLong(0, 3) else null, depth = depth)
                    events += ms to t
                    if (r.nextInt(40) == 0) events += (ms + 1) to t   // an exact repeat
                }
            }
            events.sortBy { it.first }
            for ((ms, t) in events) b.offer(t, ms)
            for (k in 0 until readsPerSec) {
                val now = baseMs + 999L * (k + 1) / readsPerSec
                val a0 = mx.getThreadAllocatedBytes(me); val t0 = System.nanoTime()
                val rd = b.read("BANKNIFTY", now)
                nanos += System.nanoTime() - t0; bytes += mx.getThreadAllocatedBytes(me) - a0
                reads++
                md.update((rd?.toString() ?: "null").toByteArray())
            }
        }
        return Day(b, md.digest().joinToString("") { "%02x".format(it) }, reads, nanos, bytes)
    }

    /** The fingerprint of 2 hours of reads, taken with the code as it was at b27e658 (before 2 Dec's change). */
    private val GOLDEN_2H = "2ddaa1ed6f50f7ea9eb5d13710612432c0aea455d20ac74bd1e95757a5726cf7"

    @Test fun theBoardsReadsAreExactlyTheOldOnes() {
        val d = day(seconds = 2 * 3600, readsPerSec = 1)
        println("order-flow golden 2h: ${d.fingerprint} reads ${d.reads}")
        assertEquals(GOLDEN_2H, d.fingerprint)
    }

    @Test fun aWholeDayStaysInsideAFixedMemoryAndTimeBudget() {
        // 09:15 - 15:30 (22,500 s), read twice a second (the pump reads up to four times; the budget is per read).
        val d = day(seconds = 22_500, readsPerSec = 2, seed = 1202)
        val perReadBytes = d.readBytes / d.reads
        val perReadMicros = d.readNanos / 1000 / d.reads
        println("order-flow day: ${d.reads} reads, ${perReadBytes} bytes and ${perReadMicros} us a read")
        // Before 2 Dec: about 1.2 MB a read (boxed values, copies). Now the read keeps its scratch: well under 64 KB.
        assertTrue(perReadBytes < 64 * 1024, "a read allocated $perReadBytes bytes")
        // A read is a few hundred microseconds on a laptop; 5 ms leaves room for a slow CI runner.
        assertTrue(perReadMicros < 5_000, "a read took $perReadMicros us")
        // What the board keeps does not grow with the day: 30 minutes of seconds per instrument, the tape's 400 prints, the
        // 10-second history's 30 minutes, the scratch sized once.
        val b = d.board
        assertTrue(b.history("BANKNIFTY").size <= OrderFlow.HISTORY_SEC / 10 + 1)
        assertTrue(b.window(0) { true }.groupBy { it.first.token }.values.all { it.size <= OrderFlow.HISTORY_SEC }, "a tracker kept more than 30 minutes")
        assertTrue(b.tape("BANKNIFTY", watch = false, n = 10_000).size <= 400)
        assertEquals(OrderFlow.HISTORY_SEC + 1, b.scratchSizeForTest())
    }

    @Test fun anOptionsMinuteIsSummedInPlaceAsTheOldCopyDid() {
        val r = Random(99)
        val t = OrderFlow.Tracker(5, "BANKNIFTY", Role.CE, 55_000.0)
        assertEquals(0.0, t.deltaWindow(0, 60))   // nothing yet
        var vol = 1000L; var px = 200.0
        var ms = OPEN
        repeat(6_000) { i ->
            // 1-3 packets a second, now and then a gap of up to 2 minutes (the ring wraps past its 1,800 seconds).
            ms += if (r.nextInt(100) == 0) r.nextLong(5_000, 120_000) else r.nextLong(100, 700)
            vol += if (r.nextInt(3) == 0) 0 else r.nextLong(1, 40) * 15
            px = Math.round((px + 0.05 * r.nextInt(-2, 3)) * 20) / 20.0
            val bid = px - 0.05; val ask = px + 0.05
            val last = if (r.nextBoolean()) ask else bid
            val tk = KiteTicks.Tick(5, last, volume = vol, oi = 1_000L, bid = bid, ask = ask, bidQty = 50, askQty = 50, buyQty = 500, sellQty = 500,
                depth = KiteTicks.Depth(listOf(level(bid, 50, 1)), listOf(level(ask, 50, 1))))
            OrderFlow.quoteOf(tk, ms)?.let { t.offer(it) }
            if (i % 7 == 0) for (now in listOf(ms / 1000, ms / 1000 + 1, ms / 1000 - 30, ms / 1000 + 90))
                for (w in listOf(1, 10, 60, 300))
                    assertEquals(oldWindow(t.bars(), now, w) { it.delta.toDouble() }.toBits(), t.deltaWindow(now, w).toBits(), "at $i now $now window $w")
        }
    }
}
