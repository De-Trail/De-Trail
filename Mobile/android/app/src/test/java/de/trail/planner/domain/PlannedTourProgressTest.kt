package de.trail.planner.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class PlannedTourProgressTest {

    private val wawel = GeoPoint(50.0540, 19.9354)
    private val rynek = GeoPoint(50.0617, 19.9373)
    private val barbakan = GeoPoint(50.0655, 19.9418)
    private val stops = listOf(wawel, rynek, barbakan)

    private val nearRynek = GeoPoint(50.06188, 19.9373)

    @Test
    fun `starts at the first stop when there are no positions`() {
        assertEquals(0, resolveReachedStopIndex(stops, emptyList(), previous = 0))
    }

    @Test
    fun `stays put while the user is far from every stop`() {
        val farAway = GeoPoint(50.08, 19.90)
        assertEquals(0, resolveReachedStopIndex(stops, listOf(farAway), previous = 0))
    }

    @Test
    fun `advances when the user comes within the arrival radius`() {
        assertTrue(distanceMeters(nearRynek, rynek) < STOP_ARRIVAL_RADIUS_METERS)
        assertEquals(1, resolveReachedStopIndex(stops, listOf(wawel, nearRynek), previous = 0))
    }

    @Test
    fun `skips ahead when a later stop is reached first`() {
        assertEquals(2, resolveReachedStopIndex(stops, listOf(barbakan), previous = 0))
    }

    @Test
    fun `never moves backwards`() {
        assertEquals(2, resolveReachedStopIndex(stops, listOf(wawel), previous = 2))
    }

    @Test
    fun `returns zero for a route without stops`() {
        assertEquals(0, resolveReachedStopIndex(emptyList(), listOf(rynek), previous = 3))
    }

    @Test
    fun `distance matches a known span`() {
        val distance = distanceMeters(wawel, rynek)
        assertTrue("was $distance", distance in 840.0..900.0)
    }
}
