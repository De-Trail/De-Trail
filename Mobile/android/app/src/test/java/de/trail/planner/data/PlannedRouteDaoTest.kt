package de.trail.planner.data

import android.app.Application
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class)
class PlannedRouteDaoTest {

    private lateinit var database: PlannerDatabase
    private lateinit var dao: PlannedRouteDao

    @Before
    fun setUp() {
        database = Room.inMemoryDatabaseBuilder(
            ApplicationProvider.getApplicationContext(),
            PlannerDatabase::class.java
        ).allowMainThreadQueries().build()
        dao = database.plannedRouteDao()
    }

    @After
    fun tearDown() {
        database.close()
    }

    @Test
    fun `inserts a route with its stops in order`() = runTest {
        val routeId = dao.insertRouteWithStops(
            PlannedRouteEntity(name = "Kraków", distanceMeters = 2500),
            listOf(
                PlannedRouteStopEntity(position = 1, name = "Rynek", lat = 50.06, lng = 19.94),
                PlannedRouteStopEntity(
                    position = 0,
                    name = "Wawel",
                    lat = 50.05,
                    lng = 19.93,
                    description = "Castle"
                )
            )
        ).toInt()

        val routes = dao.getAllRoutes().first()
        assertEquals(1, routes.size)
        assertEquals("Kraków", routes[0].name)
        assertEquals(2500L, routes[0].distanceMeters)

        val stops = dao.getStopsForRoute(routeId)
        assertEquals(listOf("Wawel", "Rynek"), stops.map { it.name })
        assertEquals(listOf(routeId, routeId), stops.map { it.routeId })
        assertEquals("Castle", stops[0].description)
    }

    @Test
    fun `gets a single route by id or null when missing`() = runTest {
        val routeId = dao.insertRouteWithStops(
            PlannedRouteEntity(name = "Wrocław", distanceMeters = 1200),
            listOf(PlannedRouteStopEntity(position = 0, name = "Rynek", lat = 51.11, lng = 17.03))
        ).toInt()

        assertEquals("Wrocław", dao.getRoute(routeId)?.name)
        assertEquals(1200L, dao.getRoute(routeId)?.distanceMeters)
        assertNull(dao.getRoute(routeId + 100))
    }

    @Test
    fun `route summaries list newest first with stop count and endpoints`() = runTest {
        dao.insertRouteWithStops(
            PlannedRouteEntity(name = "Old", createdAt = 1_000L),
            listOf(PlannedRouteStopEntity(position = 0, name = "Solo", lat = 1.0, lng = 1.0))
        )
        dao.insertRouteWithStops(
            PlannedRouteEntity(name = "New", createdAt = 2_000L, distanceMeters = 1500),
            listOf(
                PlannedRouteStopEntity(position = 2, name = "End", lat = 3.0, lng = 3.0),
                PlannedRouteStopEntity(position = 0, name = "Start", lat = 1.0, lng = 1.0),
                PlannedRouteStopEntity(position = 1, name = "Middle", lat = 2.0, lng = 2.0)
            )
        )

        val summaries = dao.getRouteSummaries().first()

        assertEquals(listOf("New", "Old"), summaries.map { it.name })
        assertEquals(3, summaries[0].stopsCount)
        assertEquals("Start", summaries[0].firstStopName)
        assertEquals("End", summaries[0].lastStopName)
        assertEquals(1500L, summaries[0].distanceMeters)
        assertEquals(1, summaries[1].stopsCount)
        assertEquals("Solo", summaries[1].firstStopName)
        assertEquals(null, summaries[1].distanceMeters)
    }
}
