package com.optionslab.engine.orb

import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.MessageDigest
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.zip.GZIPInputStream
import kotlin.math.abs
import kotlin.math.exp
import kotlin.test.Test
import kotlin.test.assertContentEquals
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/**
 * The AI selector's model ([AiSelModel], 11 Dec 2026): the blend the app ships (assets aisel/) gives LightGBM's own p, ev and the
 * research's score on 406 rows made from the model's split thresholds (android/tools/ai_sel_model_fixture.py `rows`); a small
 * folder of hand-rolled trees with every decision type does the same (`tiny`); one split node answers every input as LightGBM
 * itself does (`decisions`); hand-built models hold the sums, the sigmoid, the means, the rank among ties and the threshold;
 * every way the two assets can disagree is an error; and a row's score never depends on another call.
 */
class AiSelModelTest {
    private val dir = File(System.getProperty("olx.assets"))
    private val model: AiSelModel.Model by lazy {
        AiSelModel.parseModel(File(dir, AiSelModel.ASSET_META).readText(), File(dir, AiSelModel.ASSET_BIN).readBytes())
    }

    private fun text(path: String): String = javaClass.getResourceAsStream(path)!!.bufferedReader().readText()

    @Suppress("UNCHECKED_CAST")
    private fun gz(path: String): Map<String, Any?> =
        MiniJson.parse(GZIPInputStream(javaClass.getResourceAsStream(path)!!).bufferedReader().readText()) as Map<String, Any?>

    private fun arr(x: Any?): DoubleArray = (x as List<*>).map { (it as Double?) ?: Double.NaN }.toDoubleArray()

    // ---- parity with LightGBM ------------------------------------------------------------------------------------------

    /** The fixture's rows through [m]: (rows, worst |p|, worst |ev|, worst |score|, rows whose p is LightGBM's to the last bit). */
    private fun parity(m: AiSelModel.Model, fx: Map<String, Any?>): DoubleArray {
        assertEquals(fx["cols"], m.features, "the inputs, in meta.json's order")
        assertEquals(fx["threshold"], m.threshold, "meta.json's threshold")
        @Suppress("UNCHECKED_CAST") val rows = fx["rows"] as List<Map<String, Any?>>
        var worstP = 0.0; var worstEv = 0.0; var worstScore = 0.0; var exact = 0; var taken = 0
        for (r in rows) {
            val x = arr(r["x"])
            val p = r["p"] as Double; val ev = r["ev"] as Double; val score = r["score"] as Double
            val raw = m.raw(x)
            assertEquals(2, raw.size)
            worstP = maxOf(worstP, abs(raw[0] - p)); worstEv = maxOf(worstEv, abs(raw[1] - ev))
            if (raw[0] == p) exact++
            // The rank itself, from LightGBM's own p and ev: exact, ties included.
            assertEquals(score, m.scoreOf(p, ev), "the research's score of p $p, ev $ev")
            assertEquals(m.scoreOf(raw[0], raw[1]), m.score(x), "score is scoreOf(raw)")
            // From the inputs: where a table value sits on p, exp's last digit decides the rank, so held only when p is exact.
            if (r["tie"] == false || raw[0] == p) {
                worstScore = maxOf(worstScore, abs(m.score(x) - score))
                assertEquals(r["takes"], m.takes(x), "takes, score $score against ${m.threshold}")
            }
            if (m.takes(x)) taken++
        }
        assertTrue(worstP <= 1e-15, "p off by $worstP (exp's last digit at most; the fixture's tie mark is 1e-15 wide)")
        assertTrue(worstEv <= 1e-12, "ev off by $worstEv")
        assertTrue(worstScore <= 1e-12, "score off by $worstScore")
        assertTrue(taken > 0 && taken < rows.size, "the fixture has rows on both sides of the threshold ($taken of ${rows.size})")
        println("AiSelModel parity (${fx["source"]}): ${rows.size} rows, worst |p| $worstP ($exact exact), |ev| $worstEv, |score| $worstScore, $taken taken")
        return doubleArrayOf(rows.size.toDouble(), worstP, worstEv, worstScore, exact.toDouble())
    }

    @Test fun theShippedModelGivesLightGbmsOwnNumbers() {
        val d = parity(model, gz("/aisel/model_rows.json.gz"))
        assertEquals(406.0, d[0])
        assertEquals(0.0, d[2], "the regressors' mean has no exp in it: the same doubles in the same order")
        assertEquals(64, model.sha256.length)
        assertEquals(model.boosters.last().to, model.boosters.sumOf { it.to - it.from }, "the boosters' trees follow each other")
        assertTrue(model.boosters.all { it.sigmoid == it.classifier } && model.boosters.map { it.name }.toSet().size == model.boosters.size)
        assertTrue(model.top > 0.0 && model.top < 1.0 && model.threshold > 0.0 && model.threshold < 1.0 && model.rows > 0)
    }

    @Test fun handRolledTreesOfEveryDecisionTypeMatchLightGbm() {
        val m = AiSelModel.parseModel(text("/aisel/tiny/aisel.json"), javaClass.getResourceAsStream("/aisel/tiny/aisel.bin")!!.readBytes())
        assertEquals(listOf("alpha", "beta", "gamma", "delta", "eps"), m.features)
        assertEquals(listOf(8, 6, 7, 9), m.boosters.map { it.to - it.from }, "boosters of different lengths")
        assertEquals(306, m.rows)
        val d = parity(m, gz("/aisel/tiny_rows.json.gz"))
        assertEquals(306.0, d[0])
        assertEquals(0.0, d[2])
    }

    @Test fun oneSplitNodeAnswersAsLightGbmDoes() {
        @Suppress("UNCHECKED_CAST") val fx = MiniJson.parse(text("/aisel/decisions.json")) as Map<String, Any?>
        val values = arr(fx["values"])
        @Suppress("UNCHECKED_CAST") val cases = fx["cases"] as List<Map<String, Any?>>
        assertEquals(42, cases.size)
        assertEquals(setOf(0.0, 1.0, 2.0, 3.0, 4.0, 5.0), cases.map { it["flags"] }.toSet(), "missing nothing / zero / NaN, default right / left")
        for (c in cases) {
            val m = build(oneNode((c["flags"] as Double).toInt(), c["split"] as Double))
            val got = values.map { v -> if (m.raw(doubleArrayOf(v, 0.0))[0] == 1.0) 'L' else 'R' }.joinToString("")
            assertEquals(c["left"], got, "split ${c["split"]}, decision type ${c["decision_type"]}")
        }
    }

    @Test fun theZeroBandNanAndDefaultSidesByHand() {
        val band = AiSelModel.ZERO_BAND
        fun left(flags: Int, split: Double, v: Double) = build(oneNode(flags, split)).raw(doubleArrayOf(v, 0.0))[0] == 1.0
        // Missing type "nothing" (flags 0 / 1): NaN is read as 0.0; the default side is never used.
        assertTrue(left(0, 0.5, Double.NaN)); assertTrue(left(1, 0.5, Double.NaN))
        assertFalse(left(0, -0.5, Double.NaN)); assertFalse(left(1, -0.5, Double.NaN))
        // Missing type "zero" (2: default right, 3: default left): 0.0, -0.0, the band and NaN take the default side.
        for (v in doubleArrayOf(0.0, -0.0, band, -band, 5e-36, Double.NaN)) {
            assertFalse(left(2, 0.5, v), "zero is missing, default right: $v"); assertTrue(left(3, -0.5, v), "zero is missing, default left: $v")
        }
        assertTrue(left(2, 0.5, 0.25)); assertFalse(left(3, -0.5, 0.25))
        // Missing type "NaN" (4: default right, 5: default left): only NaN takes the default side; zero is compared.
        assertFalse(left(4, 0.5, Double.NaN)); assertTrue(left(5, -0.5, Double.NaN))
        assertTrue(left(4, 0.5, 0.0)); assertFalse(left(5, -0.5, 0.0))
        // The zero band is read as 0.0 before the comparison: -1e-35f is not left of a split at -1e-35f, the next double under it is.
        assertFalse(left(0, -band, -band)); assertTrue(left(0, -band, Math.nextDown(-band)))
        assertTrue(left(0, 0.0, 5e-36)); assertFalse(left(0, 0.0, Math.nextUp(band)))
        // Left is value <= split.
        assertTrue(left(0, 0.5, 0.5)); assertFalse(left(0, 0.5, Math.nextUp(0.5))); assertTrue(left(0, 0.5, -1e300)); assertFalse(left(0, 0.5, 1e300))
    }

    // ---- hand-built models ---------------------------------------------------------------------------------------------

    /** A model as the packer lays it out, written here on its own (not with the tool, not with the reader). */
    private class Spec(
        var features: List<String>, var boosters: List<Map<String, Any?>>, var root: IntArray, var feature: IntArray, var left: IntArray,
        var right: IntArray, var flags: IntArray, var split: DoubleArray, var leaf: DoubleArray, var pa: DoubleArray, var ea: DoubleArray,
        var threshold: Double = 0.5,
    )

    private fun booster(name: String, kind: String, sigmoid: Boolean, trees: Int): Map<String, Any?> =
        linkedMapOf("name" to name, "kind" to kind, "sigmoid" to sigmoid, "trees" to trees)

    /** One split node on input 0 (left: 1.0, right: 2.0) read without a sigmoid, and a regressor that is one leaf (7.0). */
    private fun oneNode(flags: Int, split: Double) = Spec(
        features = listOf("a", "b"), boosters = listOf(booster("c", "clf", false, 1), booster("r", "reg", false, 1)),
        root = intArrayOf(0, 2.inv()), feature = intArrayOf(0), left = intArrayOf(0.inv()), right = intArrayOf(1.inv()),
        flags = intArrayOf(flags), split = doubleArrayOf(split), leaf = doubleArrayOf(1.0, 2.0, 7.0),
        pa = doubleArrayOf(1.0, 2.0), ea = doubleArrayOf(7.0, 8.0))

    /**
     * Two classifiers and two regressors over inputs a, b, c; 6 trees, 5 split nodes, 11 leaves:
     *   c0 (sigmoid)  tree 0: node 0 (a <= 0.5; NaN goes left) -> node 1 (b <= -1) -> leaf 0 / leaf 1; else leaf 2.  tree 1: leaf 3.
     *   c1 (sigmoid)  tree 2: node 2 (c <= 0; zero is missing and goes right) -> leaf 4 / leaf 5.
     *   r0            tree 3: node 3 (a <= 2) -> leaf 6 / leaf 7.
     *   r1            tree 4: leaf 8.  tree 5: node 4 (b <= 0; NaN goes right) -> leaf 9 / leaf 10.
     */
    private fun blend() = Spec(
        features = listOf("a", "b", "c"),
        boosters = listOf(booster("c0", "clf", true, 2), booster("c1", "clf", true, 1), booster("r0", "reg", false, 1), booster("r1", "reg", false, 2)),
        root = intArrayOf(0, 3.inv(), 2, 3, 8.inv(), 4),
        feature = intArrayOf(0, 1, 2, 0, 1), left = intArrayOf(1, 0.inv(), 4.inv(), 6.inv(), 9.inv()),
        right = intArrayOf(2.inv(), 1.inv(), 5.inv(), 7.inv(), 10.inv()), flags = intArrayOf(5, 0, 2, 0, 4),
        split = doubleArrayOf(0.5, -1.0, 0.0, 2.0, 0.0),
        leaf = doubleArrayOf(0.25, -0.5, 1.5, 0.125, -2.0, 0.75, 10.0, -20.0, 3.0, 100.0, -300.0),
        pa = doubleArrayOf(0.1, 0.2, 0.2, 0.2, 0.7), ea = doubleArrayOf(-150.0, -8.5, 6.5, 6.5, 56.5), threshold = 0.6)

    private fun json(v: Any?): String = when (v) {
        null -> "null"
        is String -> "\"$v\""
        is Map<*, *> -> v.entries.joinToString(",", "{", "}") { "\"${it.key}\":${json(it.value)}" }
        is List<*> -> v.joinToString(",", "[", "]") { json(it) }
        else -> v.toString()
    }

    private fun sha(b: ByteArray) = MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }

    /** aisel.json's text and aisel.bin's bytes for [s]; [edit] changes the json's object after the checksum is taken. */
    private fun pack(s: Spec, edit: (MutableMap<String, Any?>) -> Unit = {}): Pair<String, ByteArray> {
        val sections = listOf(Triple("root", "i4", s.root.size), Triple("feature", "i4", s.feature.size), Triple("left", "i4", s.left.size),
            Triple("right", "i4", s.right.size), Triple("flags", "u1", s.flags.size), Triple("split", "f8", s.split.size),
            Triple("leaf", "f8", s.leaf.size), Triple("pa", "f8", s.pa.size), Triple("ea", "f8", s.ea.size))
        var at = 0
        val layout = sections.map { (name, type, n) ->
            val size = type.substring(1).toInt()
            while (at % size != 0) at++
            linkedMapOf<String, Any?>("name" to name, "type" to type, "n" to n, "offset" to at).also { at += n * size }
        }
        val bb = ByteBuffer.allocate(at).order(ByteOrder.LITTLE_ENDIAN)
        val ints = listOf(s.root, s.feature, s.left, s.right)
        val doubles = listOf(s.split, s.leaf, s.pa, s.ea)
        for ((i, a) in ints.withIndex()) a.forEachIndexed { k, v -> bb.putInt(layout[i]["offset"] as Int + 4 * k, v) }
        s.flags.forEachIndexed { k, v -> bb.put(layout[4]["offset"] as Int + k, v.toByte()) }
        for ((i, a) in doubles.withIndex()) a.forEachIndexed { k, v -> bb.putDouble(layout[5 + i]["offset"] as Int + 8 * k, v) }
        val bin = bb.array()
        val o = linkedMapOf<String, Any?>("format" to "aisel-1", "source" to "hand", "features" to s.features, "threshold" to s.threshold,
            "top" to 0.95, "rows" to s.pa.size, "boosters" to s.boosters, "trees" to s.root.size, "nodes" to s.feature.size,
            "leaves" to s.leaf.size, "layout" to layout, "bytes" to at, "sha256" to sha(bin))
        edit(o)
        return json(o) to bin
    }

    /** One value of one section of the json's layout changed. */
    @Suppress("UNCHECKED_CAST")
    private fun section(o: MutableMap<String, Any?>, name: String, key: String, value: Any) {
        o["layout"] = (o["layout"] as List<Map<String, Any?>>).map { if (it["name"] == name) it + (key to value) else it }
    }

    private fun build(s: Spec, edit: (MutableMap<String, Any?>) -> Unit = {}): AiSelModel.Model = pack(s, edit).let { AiSelModel.parseModel(it.first, it.second) }

    private fun sig(v: Double) = 1.0 / (1.0 + exp(-v))

    @Test fun aHandBuiltBlendAddsItsTreesAndAveragesItsBoosters() {
        val m = build(blend())
        assertEquals(listOf("a", "b", "c"), m.features)
        assertEquals(0.6, m.threshold); assertEquals(0.95, m.top); assertEquals(5, m.rows)
        assertEquals(listOf("c0", "c1", "r0", "r1"), m.boosters.map { it.name })
        assertEquals(listOf(0 to 2, 2 to 3, 3 to 4, 4 to 6), m.boosters.map { it.from to it.to })
        fun check(x: DoubleArray, c0: Double, c1: Double, r0: Double, r1: Double) {
            val raw = m.raw(x)
            assertEquals((sig(c0) + sig(c1)) / 2, raw[0], 1e-15, "p of ${x.toList()}")
            assertEquals((r0 + r1) / 2, raw[1], "ev of ${x.toList()}")
        }
        // a <= 0.5, b <= -1: leaf 0, + the one-leaf tree; c = 1 > 0: leaf 5; a <= 2: leaf 6; the one-leaf tree + b <= 0: leaf 9.
        check(doubleArrayOf(0.3, -2.0, 1.0), 0.25 + 0.125, 0.75, 10.0, 3.0 + 100.0)
        // b > -1: leaf 1; c = -1 <= 0: leaf 4; b > 0: leaf 10.
        check(doubleArrayOf(0.3, 4.0, -1.0), -0.5 + 0.125, -2.0, 10.0, 3.0 - 300.0)
        // a > 0.5: leaf 2; a > 2: leaf 7; c = 0 is missing there and goes right: leaf 5.
        check(doubleArrayOf(2.5, 4.0, 0.0), 1.5 + 0.125, 0.75, -20.0, 3.0 - 300.0)
        // Nothing known. a NaN: node 0 sends it left, node 3 reads 0.0 (left); b NaN: node 1 reads 0.0 (> -1, right), node 4 sends
        // it right; c NaN: read as 0.0, which is missing at node 2 (right).
        check(DoubleArray(3) { Double.NaN }, -0.5 + 0.125, 0.75, 10.0, 3.0 - 300.0)
        // All zero: a 0 <= 0.5, b 0 > -1: leaf 1; c zero: right; b 0 <= 0: leaf 9.
        check(DoubleArray(3), -0.5 + 0.125, 0.75, 10.0, 3.0 + 100.0)
        check(DoubleArray(3) { -0.0 }, -0.5 + 0.125, 0.75, 10.0, 3.0 + 100.0)
    }

    @Test fun theScoreIsTheShareOfTrainingValuesAtOrUnder() {
        val m = build(blend())                     // pa 0.1, 0.2, 0.2, 0.2, 0.7; ea -150, -8.5, 6.5, 6.5, 56.5
        assertEquals(0.0, m.scoreOf(0.05, -151.0), "under every training value")
        assertEquals(1.0, m.scoreOf(0.7, 56.5), "on the largest: all are at or under it")
        assertEquals(1.0, m.scoreOf(5.0, 1e9))
        assertEquals((1 / 5.0 + 1 / 5.0) / 2, m.scoreOf(0.1, -150.0), "on the smallest: it counts itself")
        assertEquals((1 / 5.0 + 1 / 5.0) / 2, m.scoreOf(Math.nextDown(0.2), Math.nextDown(-8.5)))
        assertEquals((4 / 5.0 + 4 / 5.0) / 2, m.scoreOf(0.2, 6.5), "a tie counts every equal value (side \"right\")")
        assertEquals((4 / 5.0 + 2 / 5.0) / 2, m.scoreOf(0.69, 0.0))
        assertEquals((0 / 5.0 + 5 / 5.0) / 2, m.scoreOf(Double.NEGATIVE_INFINITY, Double.POSITIVE_INFINITY))
        assertTrue(m.scoreOf(Double.NaN, 0.0).isNaN() && m.scoreOf(0.5, Double.NaN).isNaN(), "no number, no score")
        // From inputs: p = (sig(0.375) + sig(0.75)) / 2 = 0.636 (4 of 5), ev = 56.5 (5 of 5): 0.9.
        val x = doubleArrayOf(0.3, -2.0, 1.0)
        assertEquals(0.9, m.score(x))
        assertTrue(m.takes(x), "0.9 against 0.6")
        // p = (sig(-0.375) + sig(-2)) / 2 = 0.263 (4 of 5), ev = (10 - 297) / 2 = -143.5 (1 of 5): 0.5.
        val y = doubleArrayOf(0.3, 4.0, -1.0)
        assertEquals(0.5, m.score(y))
        assertFalse(m.takes(y), "0.5 against 0.6")
        // The threshold itself is taken; a hair above it is not reached.
        assertTrue(build(blend().also { it.threshold = 0.5 }).takes(y))
        assertFalse(build(blend().also { it.threshold = Math.nextUp(0.5) }).takes(y))
        assertTrue(build(blend().also { it.threshold = 0.9 }).takes(x))
    }

    @Test fun aRowsScoreDependsOnNothingElse() {
        @Suppress("UNCHECKED_CAST") val rows = (gz("/aisel/model_rows.json.gz")["rows"] as List<Map<String, Any?>>).map { arr(it["x"]) }
        val copies = rows.map { it.copyOf() }
        fun fresh() = AiSelModel.parseModel(File(dir, AiSelModel.ASSET_META).readText(), File(dir, AiSelModel.ASSET_BIN).readBytes())
        val alone = fresh().let { m -> rows.map { m.score(it) } }
        // A model that has scored nothing else gives a row the same score.
        for (i in listOf(0, 137, rows.size - 1)) assertEquals(alone[i].toRawBits(), fresh().score(rows[i]).toRawBits())
        // Backwards, twice over, and with other calls in between: the same bits.
        for (i in rows.indices.reversed()) {
            model.raw(rows[(i * 7 + 3) % rows.size]); model.takes(rows[(i * 13 + 5) % rows.size])
            assertEquals(alone[i].toRawBits(), model.score(rows[i]).toRawBits())
            assertEquals(alone[i].toRawBits(), model.score(rows[i]).toRawBits())
        }
        // The inputs are only read.
        for (i in rows.indices) assertContentEquals(copies[i], rows[i])
        // Many threads at once on the one model.
        val pool = Executors.newFixedThreadPool(8)
        try {
            val jobs = (0 until 8).map { t ->
                pool.submit(Callable { rows.indices.map { k -> val i = (k * (2 * t + 1) + t) % rows.size; i to model.score(rows[i]).toRawBits() } })
            }
            for (j in jobs) for ((i, bits) in j.get()) assertEquals(alone[i].toRawBits(), bits)
        } finally {
            pool.shutdownNow()
        }
    }

    // ---- the checks on the assets --------------------------------------------------------------------------------------

    private fun refused(words: String, meta: String, bin: ByteArray) {
        val e = assertFailsWith<IllegalArgumentException> { AiSelModel.parseModel(meta, bin) }
        assertTrue(e.message!!.contains(words), "expected \"$words\" in: ${e.message}")
    }

    private fun refused(words: String, s: Spec = blend(), edit: (MutableMap<String, Any?>) -> Unit = {}) = pack(s, edit).let { refused(words, it.first, it.second) }

    @Test fun theShippedAssetsAreChecked() {
        val meta = File(dir, AiSelModel.ASSET_META).readText()
        val bin = File(dir, AiSelModel.ASSET_BIN).readBytes()
        refused("checksum", meta, bin.copyOf().also { it[100] = (it[100] + 1).toByte() })
        refused("checksum", meta, bin.copyOf().also { it[bin.size - 1] = (it[bin.size - 1] + 1).toByte() })
        refused("bytes", meta, bin.copyOf(bin.size - 8))
        refused("bytes", meta, bin.copyOf(bin.size + 8))
        refused("bytes", meta, ByteArray(0))
        refused("checksum", meta.replace(model.sha256, "0".repeat(64)), bin)
        refused("nodes + trees", meta.replace("\"trees\": 1800", "\"trees\": 1799"), bin)
        refused("layout", meta.replace("\"rows\": 203715", "\"rows\": 203714"), bin)
        assertFailsWith<MiniJson.Error> { AiSelModel.parseModel("[1]", bin) }
        assertFailsWith<MiniJson.Error> { AiSelModel.parseModel("", bin) }
        assertFailsWith<MiniJson.Error> { AiSelModel.parseModel(meta.dropLast(3), bin) }
        assertFailsWith<MiniJson.Error> { AiSelModel.parseModel("not json", bin) }
    }

    @Test fun aJsonThatDoesNotDescribeTheBytesIsRefused() {
        build(blend())                                                 // the hand-built pair itself is good
        refused("format") { it["format"] = "aisel-2" }
        refused("format") { it.remove("format") }
        refused("features is missing") { it.remove("features") }
        refused("features is missing") { it["features"] = "a" }
        refused("not text") { it["features"] = listOf("a", 2, "c") }
        refused("feature names") { it["features"] = emptyList<String>() }
        refused("feature names") { it["features"] = listOf("a", "b", "a") }
        refused("threshold is missing") { it.remove("threshold") }
        refused("threshold is missing") { it["threshold"] = "0.6" }
        refused("top is missing") { it["top"] = null }
        for (k in listOf("rows", "trees", "nodes", "leaves")) {
            refused("$k is missing") { it.remove(k) }
            refused("$k is not a count") { it[k] = -1 }
            refused("$k is not a count") { it[k] = 2.5 }
            refused("$k is not a count") { it[k] = 1e12 }
        }
        refused("no training rows") { it["rows"] = 0 }
        refused("nodes + trees") { it["leaves"] = 12 }
        refused("nodes + trees") { it["nodes"] = 6 }
        refused("boosters is missing") { it.remove("boosters") }
        refused("not an object") { it["boosters"] = listOf("c0") }
        refused("has no name") { it["boosters"] = listOf(booster("c0", "clf", true, 6) - "name") }
        refused("neither a classifier nor a regressor") { it["boosters"] = listOf(booster("c0", "rank", true, 6)) }
        refused("neither a classifier nor a regressor") { it["boosters"] = listOf(booster("c0", "clf", true, 6) - "kind") }
        refused("no sigmoid flag") { it["boosters"] = listOf(booster("c0", "clf", true, 6) - "sigmoid") }
        refused("no sigmoid flag") { it["boosters"] = listOf(booster("c0", "clf", true, 6) + ("sigmoid" to 1)) }
        refused("trees is missing") { it["boosters"] = listOf(booster("c0", "clf", true, 6) - "trees") }
        refused("do not fit") { it["boosters"] = listOf(booster("c0", "clf", true, 0), booster("r0", "reg", false, 6)) }
        refused("do not fit") { it["boosters"] = listOf(booster("c0", "clf", true, 4), booster("r0", "reg", false, 3)) }
        refused("the boosters hold 5 trees, the file 6") { it["boosters"] = listOf(booster("c0", "clf", true, 4), booster("r0", "reg", false, 1)) }
        refused("the boosters hold 0 trees") { it["boosters"] = emptyList<Any>() }
        refused("a classifier and a regressor") { it["boosters"] = listOf(booster("c0", "clf", true, 6)) }
        refused("a classifier and a regressor") { it["boosters"] = listOf(booster("r0", "reg", false, 2), booster("r1", "reg", false, 4)) }
        // Counts that add up but are not the bytes' own: another layout, another length.
        refused("layout") { it["trees"] = 5; it["nodes"] = 6; it["boosters"] = listOf(booster("c0", "clf", true, 4), booster("r0", "reg", false, 1)) }
        refused("layout") { it["rows"] = 4 }
        refused("layout") { it.remove("layout") }
        refused("layout") { o -> o["layout"] = (o["layout"] as List<*>).reversed() }
        refused("layout") { section(it, "flags", "offset", 68) }
        refused("layout") { section(it, "pa", "type", "f4") }
        refused("layout") { section(it, "leaf", "n", 12) }
        refused("layout") { section(it, "ea", "name", "eb") }
        refused("bytes") { o -> o["bytes"] = (o["bytes"] as Int) + 8 }
        refused("bytes") { it.remove("bytes") }
        refused("checksum") { it["sha256"] = "00" }
        refused("checksum") { it.remove("sha256") }
        val (meta, bin) = pack(blend())
        refused("bytes", meta, bin.copyOf(bin.size - 1))
        refused("bytes", meta, bin + ByteArray(8))
        refused("checksum", meta, bin.copyOf().also { it[0] = 1 })
    }

    @Test fun treesThatLeadNowhereAreRefused() {
        fun bad(words: String, change: (Spec) -> Unit) = refused(words, blend().also(change))
        bad("tree 2 starts outside") { it.root[2] = 5 }                // a node past the last
        bad("tree 1 starts outside") { it.root[1] = 11.inv() }         // a leaf past the last
        bad("node 1 reads input -1") { it.feature[1] = -1 }
        bad("node 4 reads input 3 of 3") { it.feature[4] = 3 }
        bad("node 0 has unknown flags 6") { it.flags[0] = 6 }
        bad("node 3 has unknown flags -128") { it.flags[3] = 0x80 }
        bad("node 1 does not lead") { it.left[1] = 1 }                 // itself: it would never end
        bad("node 1 does not lead") { it.left[1] = 0 }                 // backwards
        bad("node 2 does not lead") { it.left[2] = 5 }                 // a node past the last
        bad("node 2 does not lead") { it.left[2] = 11.inv() }          // a leaf past the last
        bad("node 0 does not lead") { it.right[0] = 0 }
        bad("node 4 does not lead") { it.right[4] = 99.inv() }
        bad("node 3 has no split value") { it.split[3] = Double.NaN }
        bad("leaf value") { it.leaf[7] = Double.NaN }
        bad("leaf value") { it.leaf[0] = Double.POSITIVE_INFINITY }
        bad("not sorted") { it.pa[1] = 0.05 }
        bad("not sorted") { it.ea[4] = 6.0 }
        bad("not sorted") { it.pa[0] = Double.NaN }
        bad("not sorted") { it.ea[2] = Double.NaN }
        // What is allowed: a node may skip ahead, infinite splits, equal table values, a table of one row.
        build(blend().also { it.split[3] = Double.POSITIVE_INFINITY; it.split[4] = Double.NEGATIVE_INFINITY; it.pa.fill(0.5) })
        val one = build(oneNode(0, 0.0).also { it.pa = doubleArrayOf(1.5); it.ea = doubleArrayOf(7.0) })
        assertEquals(1, one.rows)
        assertEquals(0.5, one.score(doubleArrayOf(0.0, 0.0)), "p 1.0 is under the one value, ev 7.0 is on it")
        assertEquals(1.0, one.score(doubleArrayOf(1.0, 0.0)))
    }

    @Test fun aRowOfTheWrongLengthIsRefused() {
        val m = build(blend())
        for (n in listOf(0, 2, 4)) {
            assertTrue(assertFailsWith<IllegalArgumentException> { m.raw(DoubleArray(n)) }.message!!.contains("expected 3 inputs, got $n"))
            assertFailsWith<IllegalArgumentException> { m.score(DoubleArray(n)) }
            assertFailsWith<IllegalArgumentException> { m.takes(DoubleArray(n)) }
        }
        assertFailsWith<IllegalArgumentException> { model.raw(DoubleArray(model.features.size - 1)) }
        assertFailsWith<IllegalArgumentException> { model.score(DoubleArray(model.features.size + 1)) }
        assertEquals(2, model.raw(DoubleArray(model.features.size)).size)
    }
}
