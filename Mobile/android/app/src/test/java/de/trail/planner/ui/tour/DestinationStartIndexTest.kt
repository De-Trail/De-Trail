package de.trail.planner.ui.tour

import org.junit.Assert.assertEquals
import org.junit.Test

class DestinationStartIndexTest {

    @Test
    fun `first stop stays a destination until a later stop is reached`() {
        assertEquals(0, destinationStartIndex(0))
    }

    @Test
    fun `reaching a stop routes on from the stop after it`() {
        assertEquals(2, destinationStartIndex(1))
        assertEquals(5, destinationStartIndex(4))
    }
}
