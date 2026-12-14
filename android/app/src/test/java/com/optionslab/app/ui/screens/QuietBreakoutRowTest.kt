package com.optionslab.app.ui.screens

import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Column
import androidx.compose.ui.test.assertIsOff
import androidx.compose.ui.test.assertIsOn
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performSemanticsAction
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.optionslab.app.data.QuietBreakoutArm
import com.optionslab.app.ui.theme.IraAlgoTheme
import com.optionslab.engine.orb.QuietBreakout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import java.time.LocalDate
import java.time.LocalDateTime

/**
 * 14 Dec 2026 (Boss: "Best one, prove on paper"): Quiet-day Breakout on Home's Strategies card - named "Quiet-day Breakout (failed gates,
 * Boss's exception)", labelled on its status line and first in its name's dialog, its rules, signal source and record there, today's
 * decisions without rupee figures, its live copy's Trade live said (off until Boss turns it on), and its switch, one tap either way.
 */
@RunWith(AndroidJUnit4::class)
@org.robolectric.annotation.Config(qualifiers = "w411dp-h2400dp")
class QuietBreakoutRowTest {
    @get:org.junit.Rule val marketClock = com.optionslab.app.testing.MarketClockRule()
    @get:Rule val compose = createAndroidComposeRule<ComponentActivity>()

    private val d = LocalDate.of(2026, 12, 14)
    private val looks = listOf(
        QuietBreakoutArm.Look(d, "NIFTY", LocalDateTime.of(2026, 12, 14, 10, 31, 3), 1, 75,
            "bullish break: 10:31's close 25080 at or over 25061; taken: NIFTY26DEC25100CE 65 @ 120.5 · paper", true),
        QuietBreakoutArm.Look(d, "SENSEX", LocalDateTime.of(2026, 12, 14, 10, 36, 3), -1, 80,
            "bearish break: 10:36's close 81700; not taken: today's realised result is −₹2,350 (no new entry at −₹2,000 or worse)", false))

    private fun row(v: QuietBreakoutArm.View, liveOn: Boolean = false, onArm: (Boolean) -> Unit = {}) = compose.setContent {
        IraAlgoTheme("light") { Column { QuietBreakoutRowContent(v, liveOn, onArm) } }
    }

    @Test fun itIsLabelledItsTradeLiveSaidOffAndOneTapSwitchesItOff() {
        val asked = ArrayList<Boolean>()
        row(QuietBreakoutArm.View(armed = true, looks = looks), onArm = { asked += it })
        compose.waitForIdle()
        compose.onNodeWithText(QuietBreakout.SHOWN).assertExists()
        assertEquals("Quiet-day Breakout (failed gates, Boss's exception)", QuietBreakout.SHOWN)
        compose.onNodeWithText("ON · PAPER · FAILED GATES, BOSS'S EXCEPTION").assertExists()
        compose.onNodeWithText("Today: 0 taken, 1 decided not · 0 closed so far, 0 won").assertExists()
        compose.onNodeWithText("Trade live: off - paper only until you turn it on").assertExists()
        compose.onNodeWithContentDescription("About ${QuietBreakout.SHOWN}").performSemanticsAction(androidx.compose.ui.semantics.SemanticsActions.OnClick)
        compose.waitForIdle()
        fun top(s: String) = compose.onNodeWithText(keepNumbersWhole(s)).fetchSemanticsNode().boundsInRoot.top
        assertTrue("the label first", top(QuietBreakout.NOT_PROVEN + ".") < top(QuietBreakout.RULES + "."))
        compose.onNodeWithText(keepNumbersWhole(QuietBreakout.SIGNAL + ".")).assertExists()
        compose.onNodeWithText(keepNumbersWhole(QuietBreakout.RECORD + ".")).assertExists()
        compose.onNodeWithText(keepNumbersWhole("NIFTY 10:31 call: taken")).assertExists()
        compose.onNodeWithText("OK").performSemanticsAction(androidx.compose.ui.semantics.SemanticsActions.OnClick)
        compose.waitForIdle()
        compose.onNodeWithContentDescription("On paper: switch ${QuietBreakout.SHOWN}").assertIsOn().performClick()
        compose.waitForIdle()
        assertEquals(listOf(false), asked)
    }

    @Test fun offHoldingAndItsLiveOnAreSaidAndOneTapSwitchesItBackOn() {
        val held = QuietBreakoutArm.Pos("NIFTY", "NIFTY26DEC25100CE", "CE", 1, 65, 120.5, LocalDateTime.of(2026, 12, 14, 10, 31, 3), "P1",
            25_000.0, 75, 84.35, "S1")
        val asked = ArrayList<Boolean>()
        row(QuietBreakoutArm.View(armed = false, open = listOf(held), today = listOf(held)), liveOn = true, onArm = { asked += it })
        compose.waitForIdle()
        compose.onNodeWithText("OFF · SHADOW · FAILED GATES, BOSS'S EXCEPTION").assertExists()
        compose.onNodeWithText("HOLDING 1 · PAPER").assertExists()
        compose.onNodeWithText("Trade live: on (Bot settings) - only through every live gate").assertExists()
        compose.onNodeWithContentDescription("On paper: switch ${QuietBreakout.SHOWN}").assertIsOff().performClick()
        compose.waitForIdle()
        assertEquals("on again is one tap (paper only)", listOf(true), asked)
    }

    @Test fun theDialogCarriesNoRupeeFigureAndSaysWhatWaits() {
        val lines = quietBreakoutExplanation(QuietBreakoutArm.View(armed = true, looks = looks,
            waiting = mapOf("SENSEX" to "a quiet day (0.49%); no break yet")), liveOn = false)
        assertEquals(QuietBreakout.NOT_PROVEN + ".", lines.first())
        assertTrue(lines.any { it.contains("Trade live is OFF") })
        assertTrue(lines.any { it == "SENSEX (waiting): a quiet day (0.49%); no break yet" })
        assertTrue("the decisions carry no rupee figure", lines.filter { it.startsWith("NIFTY") || it.startsWith("SENSEX") }.none { it.contains(Regex("₹-?\\d")) })
        assertTrue(lines.toString(), lines.any { it.startsWith("SENSEX 10:36 put: bearish break") })
    }
}
