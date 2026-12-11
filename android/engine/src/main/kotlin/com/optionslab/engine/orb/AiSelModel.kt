package com.optionslab.engine.orb

import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * "The AI selector"'s model (11 Dec 2026; research R249 / R250): a frozen LightGBM blend, read from two app assets and walked in
 * plain Kotlin. This file is the evaluator only: nothing here decides a trade, and no arm reads it yet.
 *
 *   the blend   some classifiers (binary: a booster's output is the sigmoid of its trees' sum) and some regressors (huber: the sum
 *               itself). p = the classifiers' mean, ev = the regressors' mean ([Model.raw]).
 *   the score   where p and ev fall among the frozen training predictions, 0..1 each (the count of training values at or under
 *               it, over the count of all), averaged ([Model.scoreOf]: research/ai_trader/r249forward.py `score`, numpy's
 *               searchsorted with side "right"). A proposal is taken when its score is at least the frozen threshold
 *               ([Model.takes]). Each row is scored on its own: no other row or call can change it.
 *   the assets  aisel/aisel.json + aisel/aisel.bin, written by android/tools/ai_sel_model_fixture.py `pack` from the research's
 *               frozen folder (the layout is in that tool's notes and in [parseModel]). The number of inputs, boosters, trees
 *               and leaves is whatever the files say: nothing here assumes R249's 217 inputs, 300 trees or 15 leaves.
 *
 * One input at one split node, exactly as LightGBM reads it (its NumericalDecision and the dense-row reader in front of it;
 * measured on hand-written models with lightgbm 4.7.0 and held by AiSelModelTest's tiny fixture):
 *   - an input within [ZERO_BAND] of zero is read as 0.0 (so -1e-35f does not go left at a split of -1e-35f);
 *   - NaN at a node whose missing type is "nothing" is read as 0.0;
 *   - a node whose missing type is "zero" sends 0.0 (a NaN included) to its default side; one whose type is "NaN" sends NaN there;
 *   - otherwise left when value <= split.
 *
 * Parity: the trees' sums and ev are LightGBM's to the last bit (the same doubles added in the same order). p goes through exp:
 * [StrictMath.exp] here (the same on the JVM tests and on the phone), the C library's in LightGBM, so p can differ in its last
 * digit: on the 406 fixture rows 12 do, by 1.1e-16. Only where p lands exactly on a training value can that move the score, by
 * one tie group (at most 12 of 203,715 rows in R249's table: 3e-5).
 *
 * Pure: no clock, no network, no storage, no orders. A [Model] never changes after it is built, so any thread may call it.
 */
object AiSelModel {
    const val ASSET_META = "aisel/aisel.json"
    const val ASSET_BIN = "aisel/aisel.bin"
    const val FORMAT = "aisel-1"
    /** LightGBM's kZeroThreshold (1e-35 as a float): an input this close to zero is read as 0.0. */
    const val ZERO_BAND = 1.0000000180025095e-35
    private const val MISSING_NONE = 0
    private const val MISSING_ZERO = 1
    private const val FLAGS_MAX = 5            // missing type 2 (NaN) with default left

    /** One LightGBM model of the blend: its trees are [from] until [to] of the file's; [sigmoid]: the output is 1 / (1 + e^-sum). */
    class Booster(val name: String, val classifier: Boolean, val sigmoid: Boolean, val from: Int, val to: Int)

    /**
     * The blend and its two score tables. [features]: the inputs in the model's order; [threshold]: the frozen score a proposal
     * must reach; [top]: the training quantile that threshold was (for the record); [rows]: the training rows behind each table.
     */
    class Model internal constructor(
        val features: List<String>, val threshold: Double, val top: Double, val boosters: List<Booster>, val sha256: String,
        private val root: IntArray, private val feature: IntArray, private val left: IntArray, private val right: IntArray,
        private val flags: ByteArray, private val split: DoubleArray, private val leaf: DoubleArray,
        private val pa: DoubleArray, private val ea: DoubleArray,
    ) {
        val rows: Int get() = pa.size
        private val clfs = boosters.filter { it.classifier }.toTypedArray()
        private val regs = boosters.filter { !it.classifier }.toTypedArray()

        /** [p, ev] for one row of inputs ([features]' order; NaN = missing): the classifiers' mean and the regressors' mean. */
        fun raw(x: DoubleArray): DoubleArray {
            require(x.size == features.size) { "expected ${features.size} inputs, got ${x.size}" }
            return doubleArrayOf(mean(clfs, x), mean(regs, x))
        }

        /** The row's score, 0..1 ([scoreOf] of its [raw]). */
        fun score(x: DoubleArray): Double {
            require(x.size == features.size) { "expected ${features.size} inputs, got ${x.size}" }
            return scoreOf(mean(clfs, x), mean(regs, x))
        }

        /** Whether the research rule takes this row: its score is at least [threshold]. */
        fun takes(x: DoubleArray): Boolean = score(x) >= threshold

        /**
         * The score of a (p, ev) pair: the share of training predictions at or under each, averaged. A NaN (finite leaves cannot
         * make one) gives NaN, which [takes] never takes.
         */
        fun scoreOf(p: Double, ev: Double): Double {
            if (p.isNaN() || ev.isNaN()) return Double.NaN
            return (atOrUnder(pa, p) / pa.size.toDouble() + atOrUnder(ea, ev) / ea.size.toDouble()) / 2.0
        }

        private fun mean(bs: Array<Booster>, x: DoubleArray): Double {
            var s = 0.0
            for (b in bs) {
                val sum = sum(b, x)
                s += if (b.sigmoid) 1.0 / (1.0 + StrictMath.exp(-sum)) else sum
            }
            return s / bs.size
        }

        /** One booster's trees walked and added in the file's order, as LightGBM adds them. */
        private fun sum(b: Booster, x: DoubleArray): Double {
            var s = 0.0
            for (t in b.from until b.to) {
                var n = root[t]
                while (n >= 0) {
                    val v = x[feature[n]]
                    val f = flags[n].toInt()
                    val missing = f shr 1
                    val goLeft = when {
                        v.isNaN() -> if (missing == MISSING_NONE) 0.0 <= split[n] else (f and 1) == 1
                        v >= -ZERO_BAND && v <= ZERO_BAND -> if (missing == MISSING_ZERO) (f and 1) == 1 else 0.0 <= split[n]
                        else -> v <= split[n]
                    }
                    n = if (goLeft) left[n] else right[n]
                }
                s += leaf[n.inv()]
            }
            return s
        }
    }

    /** How many values of the sorted [a] are at or under [v] (numpy's searchsorted, side "right"). */
    private fun atOrUnder(a: DoubleArray, v: Double): Int {
        var lo = 0
        var hi = a.size
        while (lo < hi) {
            val mid = (lo + hi) ushr 1
            if (a[mid] <= v) lo = mid + 1 else hi = mid
        }
        return lo
    }

    private class Section(val name: String, val type: String, val size: Int, val n: Int)

    /**
     * The model from the two assets: [meta] (aisel.json's text) and [bin] (aisel.bin's bytes). Any mismatch is an error.
     *
     * aisel.bin, little-endian (T trees, N split nodes, L = N + T leaves, R training rows), each section at a multiple of its
     * item size: int32 root[T] (a tree's first node; < 0: the tree is the one leaf ~v), int32 feature[N], int32 left[N],
     * int32 right[N] (>= 0 a later split node, < 0 the leaf ~v), uint8 flags[N] (bit 0: missing goes left; bits 1-2: what is
     * missing - 0 nothing, 1 zero, 2 NaN), float64 split[N], float64 leaf[L], float64 pa[R], float64 ea[R] (both sorted).
     */
    fun parseModel(meta: String, bin: ByteArray): Model {
        @Suppress("UNCHECKED_CAST")
        val o = MiniJson.parse(meta) as? Map<String, Any?> ?: throw MiniJson.Error("not an object")
        require(o["format"] == FORMAT) { "aisel.json is not in the $FORMAT format" }
        val features = list(o, "features").map { it as? String ?: throw IllegalArgumentException("aisel.json: a feature name is not text") }
        require(features.isNotEmpty() && features.toSet().size == features.size) { "aisel.json: no feature names, or one repeats" }
        val threshold = num(o, "threshold")
        val top = num(o, "top")
        val rows = count(o, "rows")
        val trees = count(o, "trees")
        val nodes = count(o, "nodes")
        val leaves = count(o, "leaves")
        require(rows >= 1 && leaves.toLong() == nodes.toLong() + trees) { "aisel.json: no training rows, or the leaves are not nodes + trees" }

        val boosters = ArrayList<Booster>()
        var next = 0
        for (e in list(o, "boosters")) {
            @Suppress("UNCHECKED_CAST")
            val b = e as? Map<String, Any?> ?: throw IllegalArgumentException("aisel.json: a booster is not an object")
            val name = b["name"] as? String ?: throw IllegalArgumentException("aisel.json: a booster has no name")
            val kind = b["kind"]
            require(kind == "clf" || kind == "reg") { "aisel.json: $name is neither a classifier nor a regressor" }
            val sigmoid = b["sigmoid"] as? Boolean ?: throw IllegalArgumentException("aisel.json: $name has no sigmoid flag")
            val n = count(b, "trees")
            require(n >= 1 && n <= trees - next) { "aisel.json: $name's trees do not fit the file's $trees" }
            boosters += Booster(name, kind == "clf", sigmoid, next, next + n)
            next += n
        }
        require(next == trees) { "aisel.json: the boosters hold $next trees, the file $trees" }
        require(boosters.any { it.classifier } && boosters.any { !it.classifier }) { "aisel.json: the blend needs a classifier and a regressor" }

        // The layout is fixed by the counts; aisel.json must say the same, and aisel.bin must be exactly that long.
        val sections = listOf(Section("root", "i4", 4, trees), Section("feature", "i4", 4, nodes), Section("left", "i4", 4, nodes),
            Section("right", "i4", 4, nodes), Section("flags", "u1", 1, nodes), Section("split", "f8", 8, nodes),
            Section("leaf", "f8", 8, leaves), Section("pa", "f8", 8, rows), Section("ea", "f8", 8, rows))
        val offsets = LongArray(sections.size)
        var end = 0L
        val layout = sections.mapIndexed { i, s ->
            offsets[i] = (end + s.size - 1) / s.size * s.size
            end = offsets[i] + s.n.toLong() * s.size
            mapOf("name" to s.name, "type" to s.type, "n" to s.n.toDouble(), "offset" to offsets[i].toDouble())
        }
        require(o["layout"] == layout) { "aisel.json: the layout is not $FORMAT's for these counts" }
        require(o["bytes"] == end.toDouble() && bin.size.toLong() == end) { "aisel.bin has ${bin.size} bytes, the layout says $end" }
        val sha = java.security.MessageDigest.getInstance("SHA-256").digest(bin).joinToString("") { "%02x".format(it) }
        require(sha == o["sha256"]) { "aisel.bin does not match its checksum" }

        fun ints(i: Int) = IntArray(sections[i].n).also {
            ByteBuffer.wrap(bin, offsets[i].toInt(), it.size * 4).order(ByteOrder.LITTLE_ENDIAN).asIntBuffer().get(it)
        }
        fun doubles(i: Int) = DoubleArray(sections[i].n).also {
            ByteBuffer.wrap(bin, offsets[i].toInt(), it.size * 8).order(ByteOrder.LITTLE_ENDIAN).asDoubleBuffer().get(it)
        }
        val root = ints(0)
        val feature = ints(1)
        val left = ints(2)
        val right = ints(3)
        val flags = bin.copyOfRange(offsets[4].toInt(), offsets[4].toInt() + nodes)
        val split = doubles(5)
        val leaf = doubles(6)
        val pa = doubles(7)
        val ea = doubles(8)

        // A walk can only move to a later node or stop at a leaf, so it always ends and never leaves the arrays.
        fun goes(to: Int, from: Int) = if (to >= 0) to > from && to < nodes else to.inv() < leaves
        for (t in 0 until trees) require(goes(root[t], -1)) { "aisel.bin: tree $t starts outside the file" }
        for (n in 0 until nodes) {
            require(feature[n] >= 0 && feature[n] < features.size) { "aisel.bin: node $n reads input ${feature[n]} of ${features.size}" }
            require(flags[n] >= 0 && flags[n] <= FLAGS_MAX) { "aisel.bin: node $n has unknown flags ${flags[n]}" }
            require(goes(left[n], n) && goes(right[n], n)) { "aisel.bin: node $n does not lead to a later node or a leaf" }
            require(!split[n].isNaN()) { "aisel.bin: node $n has no split value" }
        }
        require(leaf.all { it.isFinite() }) { "aisel.bin: a leaf value is not a number" }
        require(sorted(pa) && sorted(ea)) { "aisel.bin: a score table is not sorted" }
        return Model(features, threshold, top, boosters, sha, root, feature, left, right, flags, split, leaf, pa, ea)
    }

    private fun num(o: Map<String, Any?>, key: String): Double =
        o[key] as? Double ?: throw IllegalArgumentException("aisel.json: $key is missing or not a number")

    private fun count(o: Map<String, Any?>, key: String): Int {
        val d = num(o, key)
        require(d >= 0.0 && d.toInt().toDouble() == d) { "aisel.json: $key is not a count" }
        return d.toInt()
    }

    private fun list(o: Map<String, Any?>, key: String): List<*> =
        o[key] as? List<*> ?: throw IllegalArgumentException("aisel.json: $key is missing or not a list")

    /** Never falling, and no NaN (a NaN compares false). */
    private fun sorted(a: DoubleArray): Boolean {
        var last = Double.NEGATIVE_INFINITY
        for (v in a) {
            if (!(v >= last)) return false
            last = v
        }
        return true
    }
}
