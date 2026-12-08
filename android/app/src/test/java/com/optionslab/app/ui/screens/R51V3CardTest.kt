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
import com.optionslab.app.data.R51V3Exit
import com.optionslab.app.ui.theme.IraAlgoTheme
import com.optionslab.engine.orb.R51V3
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * 1 Dec 2026 (Boss's exception): Bot settings' R51 V3 card, step lock 45 + breadth gate ([R51V3CardFlow]): off by default, labelled
 * "failed gates, Boss's exception"; on asks the PIN first and goes on only once it is given; off is one tap; unread, it says so and offers no
 * switch.
 */
@org.robolectric.annotation.Config(qualifiers = "w411dp-h2400dp")
@RunWith(AndroidJUnit4::class)
class R51V3CardTest {
    @get:Rule val compose = createAndroidComposeRule<ComponentActivity>()

    private fun shows(t: String, sub: Boolean = false) = compose.onAllNodesWithText(t, substring = sub).fetchSemanticsNodes().isNotEmpty()

    private fun show(view: R51V3Exit.View, off: () -> Unit, onConfirmed: () -> Unit) = compose.setContent {
        IraAlgoTheme("light") { Column(Modifier.verticalScroll(rememberScrollState())) {
            R51V3CardFlow(view, null, onOff = off, onOnConfirmed = onConfirmed) { ok, cancel ->
                Text("PIN asked")
                androidx.compose.material3.TextButton(onClick = ok) { Text("PIN right") }
                androidx.compose.material3.TextButton(onClick = cancel) { Text("PIN cancel") }
            }
        } }
    }

    @Test fun offByDefaultLabelledAndOnAsksThePinFirst() {
        var offs = 0; var ons = 0
        show(R51V3Exit.View(on = false, loaded = true), off = { offs++ }, onConfirmed = { ons++ })
        compose.waitForIdle()
        assertTrue(shows(R51V3.SWITCH))
        assertTrue("labelled", shows("failed gates, Boss's exception, 1 Dec", sub = true))
        assertTrue(shows("Off: R51's new breaks keep its own entries and exits"))
        assertTrue("its record is shown", shows("+₹2,46,321", sub = true))
        compose.onNodeWithText(R51V3.SWITCH).performClick(); compose.waitForIdle()
        assertTrue("the PIN first", shows("PIN asked"))
        assertEquals("not on before the PIN", 0, ons)
        compose.onNodeWithText("PIN cancel").performClick(); compose.waitForIdle()
        assertEquals(0, ons)
        compose.onNodeWithText(R51V3.SWITCH).performClick(); compose.waitForIdle()
        compose.onNodeWithText("PIN right").performClick(); compose.waitForIdle()
        assertEquals(1, ons); assertEquals(0, offs)
    }

    @Test fun onToOffIsOneTapWithNoPin() {
        var offs = 0; var ons = 0
        show(R51V3Exit.View(on = true, loaded = true), off = { offs++ }, onConfirmed = { ons++ })
        compose.waitForIdle()
        assertTrue(shows("On: R51's new breaks take it", sub = true))
        compose.onNodeWithText(R51V3.SWITCH).performClick(); compose.waitForIdle()
        assertTrue(!shows("PIN asked"))
        assertEquals(1, offs); assertEquals(0, ons)
    }

    @Test fun unreadItSaysSoAndOffersNoSwitch() {
        show(R51V3Exit.View(on = false, loaded = false), off = {}, onConfirmed = {})
        compose.waitForIdle()
        assertTrue(shows("Reading the switch..."))
        assertTrue(!shows(R51V3.SWITCH))
    }
}
