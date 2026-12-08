package com.optionslab.engine.risk

/**
 * 2 Dec 2026 (Boss's diagnostics, 1 Dec: the app's protections tried to SELL options Boss did not hold - SELL 650 NIFTY 25900 PE at 09:18,
 * 65 and 390 of 25950 PE at 10:01 / 10:02, 520 of 26050 CE at 10:13 - and Zerodha refused each for margin, Rs 2.4 to 21.6 lakh: a sale
 * that would have opened a naked short). How much a protection's SELL may cover, and the order door's last check on it. Pure arithmetic;
 * the app reads the books and places the orders.
 *
 * The rule: a protection never sells more than is held LONG and not already covered - what Zerodha holds now (net, the contract's own
 * product row) less every working SELL on the contract (Boss's and the app's: SL, SL-M, LIMIT, MARKET) and every active GTT's sale on it,
 * in whole lots. Unknown is never "room": nothing is sent. This is the check of the protections' own SELL ORDERS ([doorRefusal] at
 * the order door); their GTTs and the modifies that grow a resting stop keep their own sizing from fresh books (what is held, lag-guarded,
 * less every other exit).
 */
object ProtectionCover {
    /**
     * What is held long now, from a positions row and an order book read AFTER it: the row's [net] plus the buys the order book shows
     * filled today ([buyFilled]) that the row's day buys ([dayBuy]) do not show yet - Zerodha's positions can trail a fresh fill, which
     * is then really held - at most [contractUnshown] ([unshownBuys] over every product's rows of the contract). Null when [net] is
     * unknown. A row whose day buys are unknown gets no such credit (only ever less).
     * The positions trailing a SALE are the caller's (the app's lag guard lowers [net] before it comes here).
     */
    fun heldLong(net: Int?, dayBuy: Int?, buyFilled: Int, contractUnshown: Int? = null): Int? {
        if (net == null) return null
        var credit = if (dayBuy == null) 0 else (buyFilled - dayBuy).coerceAtLeast(0)
        // (Review: never more than the whole contract's buys not shown yet, every product's rows together - a conversion moves a fill's
        // quantity to the other product's row, which is not a buy the positions trail. [contractUnshown] unknown: no credit at all.)
        if (credit > 0) credit = minOf(credit, contractUnshown?.coerceAtLeast(0) ?: 0)
        return net + credit
    }

    /** The buys of the whole contract the positions do not show yet: every product's [buyFilled] less every row's [dayBuy]; null unknown. */
    fun unshownBuys(dayBuy: Int?, buyFilled: Int): Int? = dayBuy?.let { (buyFilled - it).coerceAtLeast(0) }

    /**
     * The quantity a protection's SELL may send now: |[held]| long less [workingSells] (every working sale on the contract, what is left
     * of each), less [gttSells] (the most each active GTT on it can sell), less [unshown] (sales sent from here that the book does not
     * show yet), in whole [lot]s. Null when any figure is unknown (nothing may be sent). 0 when nothing is held long (flat or short) or
     * all of it is covered.
     */
    fun room(held: Int?, workingSells: Int?, gttSells: Int?, unshown: Int, lot: Int): Int? {
        if (held == null || workingSells == null || gttSells == null) return null
        if (held <= 0) return 0
        val free = held - workingSells.coerceAtLeast(0) - gttSells.coerceAtLeast(0) - unshown.coerceAtLeast(0)
        if (free <= 0) return 0
        val l = lot.coerceAtLeast(1)
        return free / l * l
    }

    /** What a working order still has to sell or buy ([ExitQty.remaining]). */
    fun left(qty: Int, filled: Int, pending: Int): Int = ExitQty.remaining(qty, filled, pending)

    /**
     * A fresh check's answer, kept in memory for the order door: the [room] a fresh read found for the contract at [atMs] (the phone's
     * clock), less what was sent on it since ([sent]).
     */
    data class Grant(val room: Int, val atMs: Long, val sent: Int = 0)

    /** How long a fresh check stands for the door: the protection's own sends follow it within milliseconds. */
    const val GRANT_MS = 15_000L

    /**
     * The order door's last check of a protection's SELL of [qty] (memory only): refused (the reason) when no fresh check ([grant])
     * stands for it - none, older than [GRANT_MS], or from the future - or when [qty] is more than that check's room less what was
     * sent since; and when a shared read newer than the check ([snapRoom], the room the app's last kept positions and orders show, read
     * after [grant] was made; null when there is none newer or it could not be told) shows less room than [qty]. Null: it may go.
     */
    fun doorRefusal(qty: Int, grant: Grant?, nowMs: Long, snapRoom: Int?): String? {
        if (qty <= 0) return "a protection's sale of $qty"
        val g = grant ?: return "no fresh read of what is held stands for it, so it could be a naked short"
        val age = nowMs - g.atMs
        if (age !in 0..GRANT_MS) return "its read of what is held is ${age / 1000} s old, so it could be a naked short"
        val left = g.room - g.sent
        if (qty > left) return "it would sell $qty, more than the $left held long and not already covered: that would open a short"
        if (snapRoom != null && qty > snapRoom) return "Zerodha's latest books show only $snapRoom held long and not already covered: that would open a short"
        return null
    }

    /** [grant] after a sale of [qty] went through the door. */
    fun spent(grant: Grant, qty: Int): Grant = grant.copy(sent = grant.sent + qty.coerceAtLeast(0))

    /**
     * After Zerodha refused a protection's sale for margin ([marginRefusal]): whether a new one on the contract waits. It waits while
     * what is held is what it was at the refusal ([heldAtRefusal]) - a refusal for margin means the app was about to open a short, so the
     * same sale is not tried again - and goes again once the position changed (Boss bought more, or sold), or [MARGIN_WAIT_MS] after
     * the refusal ([ageMs]).
     */
    fun waitsAfterMarginRefusal(heldAtRefusal: Int?, heldNow: Int?, ageMs: Long = 0L): Boolean =
        heldAtRefusal != null && heldNow != null && heldAtRefusal == heldNow && ageMs in 0 until MARGIN_WAIT_MS

    /** How long a margin refusal holds the same sale back (review: one refusal could be Zerodha still counting a stop just cancelled). */
    const val MARGIN_WAIT_MS = 10 * 60_000L

    /** Whether [message] is Zerodha's refusal for funds or margin. */
    fun marginRefusal(message: String?): Boolean = message != null &&
        listOf("insufficient funds", "insufficient fund", "margin required", "margin exceeds", "insufficient margin", "required margin")
            .any { message.contains(it, ignoreCase = true) }
}
