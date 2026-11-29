package com.optionslab.app.data

/**
 * Shadow-by-default opposing-wick absorption gate (R195: oppWick < 0.35 on R72 and Liquidity 15+5).
 * Off by default per CLAUDE.md safety rule: while off, absorbed bars are logged as
 * "would have skipped (opposing wick)" and NEVER skip paper or live entries.
 * Only skips entries once explicitly enabled.
 */
object WickAbsorptionGate {
    @Volatile
    private var enabled: Boolean = false

    fun isEnabled(): Boolean = enabled

    fun setEnabled(on: Boolean) {
        enabled = on
    }

    /**
     * Evaluates an opposing-wick check result ([passed] = true means clean candle, false means oppWick >= 35%).
     * Returns `true` to allow the entry (clean candle, or shadow mode while off), and `false` only when
     * the gate is explicitly enabled and [passed] is `false`.
     */
    fun judge(armLabel: String, barLabel: String, passed: Boolean): Boolean {
        if (passed) return true
        if (!enabled) {
            runCatching {
                Diag.record("orb", "$armLabel $barLabel: would have skipped (opposing wick >= 35%; shadow, off by default)")
            }
            return true
        }
        runCatching {
            Diag.record("orb", "$armLabel $barLabel: skipped (opposing wick >= 35%)")
        }
        return false
    }
}
