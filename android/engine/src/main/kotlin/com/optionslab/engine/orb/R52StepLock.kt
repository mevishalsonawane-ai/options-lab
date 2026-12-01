package com.optionslab.engine.orb

/**
 * "R52 step-lock exit" (Boss, 1 Dec 2026: "make it only 1 lot, and capital as 50k"; failed gates, Boss's exception): a new exit for R52 Open
 * outside value's trades ([OovArm]: paper and its live copy, every index R52 trades), for the trades that enter while its Bot settings
 * switch is on (off by default; a trade keeps the exit it entered with).
 *
 *   size      exactly R52's size, at most 1 lot ([LOTS]) - never more than Boss's lots setting; a setting above 1 still buys 1 lot here.
 *   strike    R52's own: 1-ITM, nearest expiry ([OovArm.strike]), as the research.
 *   stop      -30% of the fill ([STOP]), resting at Zerodha (SL).
 *   lock      R207's rupee step lock ([PassedArms.RsLock]): once the best price since the fill is worth +Rs 1,000 a lot GROSS
 *             ((best high - fill) x qty >= 1,000), the stop rises to the fill + 500 / qty (+Rs 500 a lot gross); then Rs 500 a lot more for
 *             each further Rs 500 a lot of gross gain - lv = E + (1,000 - 500 + k x 500) / qty, k = floor((gross - 1,000) / 500). On the
 *             fill, as the research's raw fill E (the minute's open). It acts from the minute after the high that earned it, never moves
 *             down, and rests at Zerodha, modified up.
 *   no target; out 90 minutes after the fill ([TMAX], at that minute's close); square-off 15:10 and the expiry rules as R52's.
 *   not on it R52's L25 / R64 lock, the 09:25 no-progress exit (R142), R57's Solo layer, Boss's exit rule V4 / V5.
 *
 * Research: R207's step lock at 1-ITM (registry neighbours A3_1ITM_L1000_500_Tnone_S30_M60 / _M120); the 90-minute form in
 * research/hunt/r207_r52_winrate65/one_lot_50k.py (branch research/r196-pr19-reproduce, "R207 follow-up: 1-lot step-lock form") -
 * [RECORD]. It failed the research gates (in sample only: the window was searched by R206 - R208): [STATUS].
 * Signal source: the index (R52's value area and 09:20 open, unchanged); only the stop and lock are on the option's premium.
 * Pure: no clock, no I/O.
 */
object R52StepLock {
    const val STATUS = "failed gates, Boss's exception"
    /** Bot settings' switch. */
    const val SWITCH = "R52 step-lock exit (failed gates, Boss's exception, 1 Dec)"
    /** How the trades and rows name it. */
    const val LABEL = "R52 step-lock exit ($STATUS)"
    /** The diagnostics' name: no rupee sign and no grouped figure (the uploaded diagnostics hide every rupee figure). */
    const val DIAG = "R52 step-lock exit (failed gates, Boss's exception)"

    /** The lots it buys: one, always (Boss, 1 Dec: "make it only 1 lot"). */
    const val LOTS = 1
    /** The stop, a fraction of the fill. */
    const val STOP = 0.30
    /** The gross rupees a lot at which the lock starts, and its step. */
    const val ARM = 1000.0
    const val STEP = 500.0
    /** Out this many minutes after the fill (the fill minute counted), at that minute's close. */
    const val TMAX = 90

    const val RULE = "R52 Open outside value, 1 lot: stop −30% of the fill; once the best price is +₹1,000 a lot (gross) above the fill the " +
        "stop rises to +₹500 a lot, then ₹500 more for each further ₹500 a lot; no target; out 90 minutes after the fill; square-off 15:10; " +
        "R52's L25 lock, 09:25 exit and Solo layer are off for these trades; the stop and lock rest at Zerodha; paper and live"
    const val RECORD = "R207 follow-up (one_lot_50k.py), 1-ITM, 2x costs, Apr 2025 - Nov 2026: won 77.5% / 72.7% / 75.0% in the three blocks, " +
        "net +₹2.37 lakh, max drawdown ₹54k. On a ₹50,000 account (R52 alone, 1 lot, 20 Nov 2024 - 13 Nov 2026): it ends at ₹2.62 lakh, its " +
        "low is ₹23.7k, and 123 trades are skipped for cash. It failed the research gates (in sample only)"

    /** The exits of a trade that entered with it, on its quantity [qty] (one lot: Zerodha's lot size). */
    fun exits(qty: Int): PassedArms.PremiumExits = PassedArms.PremiumExits(stop = STOP, target = null, tmaxMinutes = TMAX, steps = emptyList(),
        squareOff = OovArm.SQUARE_OFF, rsLock = PassedArms.RsLock(ARM, STEP, qty.coerceAtLeast(1)))

    /** The lock for a trade filled at [entry] on [qty] whose best price so far is [best] (null: not earned yet). */
    fun lockLevel(entry: Double, qty: Int, best: Double?): Double? =
        best?.let { PassedArms.RsLock(ARM, STEP, qty.coerceAtLeast(1)).level(entry, it) }

    /** The best price at which the first lock is earned (+Rs 1,000 a lot gross) for a fill at [entry] on [qty]. */
    fun firstTrigger(entry: Double, qty: Int): Double = entry + ARM / qty.coerceAtLeast(1)

    /** The lots it buys out of Boss's setting [setLots] and what the free cash fits [fitLots]: 1 when at least one fits, else 0. */
    fun lots(setLots: Int, fitLots: Int): Int = if (setLots >= 1 && fitLots >= 1) LOTS else 0

    /** Whether the arm [source] is the one it covers: R52 Open outside value, by source (never by name). */
    fun covers(source: String): Boolean = source == OovArm.SOURCE

    /** The exit in words for a trade filled at [entry] on [qty] ("stop 70.00, lock +₹500 a lot from 113.33, ..."). */
    fun words(entry: Double, qty: Int): String =
        "$LABEL: stop %.2f; +₹500 a lot locked from %.2f, then up ₹500 a lot a step; no target; out after $TMAX minutes".format(
            java.util.Locale.ENGLISH, entry * (1 - STOP), firstTrigger(entry, qty))
}
