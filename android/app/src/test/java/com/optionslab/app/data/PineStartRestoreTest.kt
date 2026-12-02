package com.optionslab.app.data

import com.optionslab.app.testing.RobolectricTest
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * 2 Dec 2026 (Boss's diagnostics: "live positions watched +29863 ms (slowest: Pine 24587 ms)"): the start's live restore reads Pine's
 * holdings without waiting for a Pine pass that holds the book's lock while it fetches candles ([PineAuto.restoreForStart]).
 */
class PineStartRestoreTest : RobolectricTest() {
    @Test fun aFreeBookIsLoadedAndSaysWhetherAnythingIsHeld() = runBlocking {
        assertFalse(PineAuto.restoreForStart())
    }

    @Test fun aPassHoldingTheLockNeverHoldsTheRestoreOnceTheBookIsRead() = runBlocking {
        PineAuto.load()                                                      // the pass's first step read the book
        val took = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        val pass = launch(Dispatchers.IO) { PineAuto.holdLockForTest { took.complete(Unit); release.await() } }
        took.await()
        val t0 = System.nanoTime()
        assertFalse(PineAuto.restoreForStart(waitMs = 10_000))
        val ms = (System.nanoTime() - t0) / 1_000_000
        assertTrue("answered in $ms ms, not after the pass", ms < 2_000)
        release.complete(Unit); pass.join()
    }

    @Test fun aBookNotReadInTimeCountsAsOpen() = runBlocking {
        PineAuto.startedForTest(ArmLive.LOST_LET_GO_MS)                       // the book not read yet in this process
        val took = CompletableDeferred<Unit>()
        val release = CompletableDeferred<Unit>()
        val pass = launch(Dispatchers.IO) { PineAuto.holdLockForTest { took.complete(Unit); release.await() } }
        took.await()
        val t0 = System.nanoTime()
        assertTrue("not read in time: open (the watch decides)", PineAuto.restoreForStart(waitMs = 300))
        assertTrue((System.nanoTime() - t0) / 1_000_000 < 3_000)
        release.complete(Unit); pass.join()
        assertFalse("read once the lock is free", PineAuto.restoreForStart())
    }
}
