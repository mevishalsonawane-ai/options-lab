package com.optionslab.app

import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * 10 Dec 2026 (Boss's out-of-memory crash on the DefaultExecutor thread, release 187d48c, no mapping kept): the crash report
 * names the build it came from and how full the Java heap was, and never an exception's message.
 */
@RunWith(AndroidJUnit4::class)
class CrashReportBuildTest {
    @Test fun theReportNamesTheBuildAndTheHeap() {
        val r = IraAlgoApp.crashReport(Thread.currentThread(), OutOfMemoryError("Failed to allocate 24 bytes; secret-ish words"))
        val first = r.lineSequence().first()
        assertTrue(first, "· build ${BuildConfig.COMMIT} ·" in first)
        assertTrue(first, Regex("· heap \\d+ of \\d+ MB ·").containsMatchIn(first))
        assertTrue(r, "\njava.lang.OutOfMemoryError\n" in r)
        assertFalse("messages are never kept", "secret-ish" in r || "Failed to allocate" in r)
    }

    @Test fun heapWords() {
        assertEquals("heap 498 of 512 MB", IraAlgoApp.heapWords(498L shl 20, 512L shl 20))
        // Rounded down to whole MB.
        assertEquals("heap 0 of 512 MB", IraAlgoApp.heapWords((1L shl 20) - 1, 512L shl 20))
        // A negative use (a read between two counters) is 0, never a minus.
        assertEquals("heap 0 of 256 MB", IraAlgoApp.heapWords(-5, 256L shl 20))
        // No limit known.
        assertEquals("heap 10 MB", IraAlgoApp.heapWords(10L shl 20, Long.MAX_VALUE))
        assertEquals("heap 10 MB", IraAlgoApp.heapWords(10L shl 20, 0))
    }

    @Test fun aLongChainStaysUnderTheCap() {
        var e: Throwable = IllegalStateException("x")
        repeat(500) { e = RuntimeException("y", e) }
        val r = IraAlgoApp.crashReport(Thread.currentThread(), e)
        assertTrue(r.length <= 12_000)
        assertTrue("build ${BuildConfig.COMMIT}" in r)
    }
}
