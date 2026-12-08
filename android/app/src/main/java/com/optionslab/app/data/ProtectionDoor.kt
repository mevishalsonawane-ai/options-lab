package com.optionslab.app.data

import com.optionslab.engine.Kite
import com.optionslab.engine.risk.ProtectionCover
import java.util.concurrent.ConcurrentHashMap

/**
 * 2 Dec 2026 (Boss's diagnostics, 1 Dec: "Protection (live)" SELLs of options Boss did not hold - 650 NIFTY 25900 PE, 65 and 390 of
 * 25950 PE, 520 of 26050 CE - each refused by Zerodha for margin, Rs 2.4 to 21.6 lakh; "Protection (live): order rejected - 85 times on 7
 * days"). The protections' SELLs pass two checks, so none can ever open a short:
 *  - [Protections.coverRoom], just before each one: Zerodha's positions and orders and GTTs read fresh, what is held long (lag-guarded)
 *    less every working sale on the contract (Boss's and the app's) and every GTT's - in whole lots. Unknown or 0: nothing is sent.
 *    Its answer is kept here ([grant]) for a few seconds.
 *  - the order door ([Broker.placeOrder], [refusal]): a SELL tagged as a protection's ("iraprotect") goes only with such a fresh answer
 *    that has room for it, less what was sent on it since, and only if the shared positions and orders read since show room for it too.
 *    Memory only: nothing is read or written on the order path.
 * A protection's sale Zerodha refused for margin is not sent again on the same position for 10 minutes ([noteMarginRefusal],
 * [waitsAfterRefusal]): the app was about to open a short. It is said loudly. (The protections' GTTs and the modifies that grow a resting
 * stop are not orders through this door: they keep their own sizing from fresh books.)
 */
object ProtectionDoor {
    /** The protections' tag at Zerodha. */
    const val TAG = "iraprotect"

    private val grants = ConcurrentHashMap<String, ProtectionCover.Grant>()

    /** Day + contract to what was held when Zerodha refused a protection's sale on it for margin, and when. */
    private val marginRefused = ConcurrentHashMap<String, Pair<Int, Long>>()

    fun key(exchange: String, symbol: String, product: String): String = "$exchange:$symbol:$product"

    private fun dayKey(exchange: String, symbol: String, product: String): String =
        "${runCatching { Market.today() }.getOrElse { java.time.LocalDate.now(com.optionslab.engine.IST) }}|${key(exchange, symbol, product)}"

    private fun now(): Long = System.currentTimeMillis()

    /** A fresh check found [room] for the contract now: kept for the door ([ProtectionCover.GRANT_MS]). */
    fun grant(exchange: String, symbol: String, product: String, room: Int, atMs: Long = now()) {
        if (grants.size > 200) grants.entries.removeIf { atMs - it.value.atMs !in 0..ProtectionCover.GRANT_MS }
        grants[key(exchange, symbol, product)] = ProtectionCover.Grant(room.coerceAtLeast(0), atMs)
    }

    /**
     * What a fresh check made in the last [ProtectionCover.GRANT_MS] still leaves on the contract (its room less what went through the door
     * since); null when none stands. [Protections.placeTracked] sends on it without reading again (a protection set again: the first check,
     * made before the old orders were cancelled, with them left out; slices: one check for all of them).
     */
    fun standing(exchange: String, symbol: String, product: String, nowMs: Long = now()): Int? =
        grants[key(exchange, symbol, product)]?.takeIf { nowMs - it.atMs in 0..ProtectionCover.GRANT_MS }?.let { it.room - it.sent }

    /** When the last fresh check on the contract was made (null: none). */
    fun grantedAt(exchange: String, symbol: String, product: String): Long? = grants[key(exchange, symbol, product)]?.atMs

    /** Whether [o] is a protection's SELL (the door's check is for these). */
    fun isProtectionSell(o: Kite.Order): Boolean = o.tag == TAG && o.side == Kite.Side.SELL

    /**
     * The door's check of [o] (a protection's SELL), memory only: the reason it is refused, or null (it goes, and its quantity is taken
     * off the fresh check's room). [snapRoom]: the room the shared reads made after the fresh check show (null: none newer).
     */
    fun refusal(o: Kite.Order, snapRoom: Int?, nowMs: Long = now()): String? {
        var why: String? = null
        grants.compute(key(o.exchange, o.tradingSymbol, o.product)) { _, g ->
            why = ProtectionCover.doorRefusal(o.quantity, g, nowMs, snapRoom)
            if (why == null && g != null) ProtectionCover.spent(g, o.quantity) else g
        }
        return why?.let { "Not sent: a protection's SELL ${o.quantity} ${o.tradingSymbol}: $it." }
    }

    /** Zerodha refused a protection's sale on the contract for margin while [held] was held (null: not known). */
    fun noteMarginRefusal(exchange: String, symbol: String, product: String, held: Int?) {
        if (held == null) return
        if (marginRefused.size > 200) marginRefused.clear()
        marginRefused[dayKey(exchange, symbol, product)] = held to now()
    }

    /**
     * Whether a protection's sale on the contract waits: Zerodha refused one for margin in the last [ProtectionCover.MARGIN_WAIT_MS] while
     * the same [heldNow] was held.
     */
    fun waitsAfterRefusal(exchange: String, symbol: String, product: String, heldNow: Int?, nowMs: Long = now()): Boolean {
        val (held, at) = marginRefused[dayKey(exchange, symbol, product)] ?: return false
        return ProtectionCover.waitsAfterMarginRefusal(held, heldNow, nowMs - at)
    }

    /** TEST ONLY: nothing kept. */
    internal fun resetForTest() { grants.clear(); marginRefused.clear() }

    /** Kept nothing for an erase. */
    fun wipe() { grants.clear(); marginRefused.clear() }
}
