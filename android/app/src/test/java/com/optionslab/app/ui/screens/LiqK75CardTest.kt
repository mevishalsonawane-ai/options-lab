package com.optionslab.app.ui.screens

import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.optionslab.app.data.LiqK75Exit
import com.optionslab.app.ui.theme.IraAlgoTheme
import com.optionslab.engine.orb.LiqK75
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * 1 Dec 2026 (Boss's exception): Bot settings' Liquidity K75 card, lock 750/250 + options-data gate + score skip, 1 lot ([LiqK75CardFlow]): off
 * by default, labelled "failed gates, Boss's exception", with its record, the phone's own figures and the disaster stop's measured effect; on
 * asks the PIN first and goes on only once it is given; off is one tap; unread, it says so and offers no switch; today's refusals are said.
 */
@org.robolectric.annotation.Config(qualifiers = "w411dp-h2400dp")
@RunWith(AndroidJUnit4::class)
class LiqK75CardTest {
    @get:Rule val compose = createAndroidComposeRule<ComponentActivity>()

    private fun shows(t: String, sub: Boolean = false) = compose.onAllNodesWithText(t, substring = sub).fetchSemanticsNodes().isNotEmpty()

    private fun show(view: LiqK75Exit.View, off: () -> Unit, onConfirmed: () -> Unit) = compose.setContent {
        IraAlgoTheme("light") { Column(Modifier.verticalScroll(rememberScrollState())) {
            LiqK75CardFlow(view, null, onOff = off, onOnConfirmed = onConfirmed) { ok, cancel ->
                Text("PIN asked")
                androidx.compose.material3.TextButton(onClick = ok) { Text("PIN right") }
                androidx.compose.material3.TextButton(onClick = cancel) { Text("PIN cancel") }
            }
        } }
    }

    @Test fun offByDefaultLabelledAndOnAsksThePinFirst() {
        var offs = 0; var ons = 0
        show(LiqK75Exit.View(on = false, loaded = true), off = { offs++ }, onConfirmed = { ons++ })
        compose.waitForIdle()
        assertTrue(shows(LiqK75.SWITCH))
        assertTrue("labelled", shows("failed gates, Boss's exception, 1 Dec", sub = true))
        assertTrue(shows("Off: Liquidity's new signals keep its own entries and exits"))
        assertTrue("its record is shown", shows("+₹1,96,136", sub = true))
        assertTrue("its failure is shown", shows("joint q 0.90", sub = true))
        assertTrue("the phone's own figures are shown", shows("+₹1,95,799", sub = true))
        assertTrue("the disaster stop's effect is shown", shows("none of the 1,303 candidates reached it", sub = true))
        compose.onNodeWithText(LiqK75.SWITCH).performClick(); compose.waitForIdle()
        assertTrue("the PIN first", shows("PIN asked"))
        assertEquals("not on before the PIN", 0, ons)
        compose.onNodeWithText("PIN cancel").performClick(); compose.waitForIdle()
        assertEquals(0, ons)
        compose.onNodeWithText(LiqK75.SWITCH).performClick(); compose.waitForIdle()
        compose.onNodeWithText("PIN right").performClick(); compose.waitForIdle()
        assertEquals(1, ons); assertEquals(0, offs)
    }

    @Test fun onToOffIsOneTapWithNoPinAndTodaysRefusalsAreSaid() {
        var offs = 0; var ons = 0
        show(LiqK75Exit.View(on = true, loaded = true, gateToday = 2, skipToday = 1, takenToday = 1), off = { offs++ }, onConfirmed = { ons++ })
        compose.waitForIdle()
        assertTrue(shows("On: Liquidity's new signals take it", sub = true))
        assertTrue(shows("Today: 1 taken, 2 refused by the gate, 1 by the score.", sub = true))
        compose.onNodeWithText(LiqK75.SWITCH).performClick(); compose.waitForIdle()
        assertTrue(!shows("PIN asked"))
        assertEquals(1, offs); assertEquals(0, ons)
    }

    @Test fun liquiditysRowSaysItWhileItIsOn() {
        assertEquals(null, k75Line(false))
        val l = k75Line(true)!!
        assertTrue(l, l.contains(LiqK75.LABEL) && l.contains("V4 / V5 do not act on these trades") && l.contains(LiqK75.STATUS))
    }

    @Test fun unreadItSaysSoAndOffersNoSwitch() {
        show(LiqK75Exit.View(on = false, loaded = false), off = {}, onConfirmed = {})
        compose.waitForIdle()
        assertTrue(shows("Reading the switch..."))
        assertTrue(!shows(LiqK75.SWITCH))
    }
}
