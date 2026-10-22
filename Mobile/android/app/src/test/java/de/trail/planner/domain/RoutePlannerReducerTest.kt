package de.trail.planner.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RoutePlannerReducerTest {

    private fun poi(name: String, lat: Double = 50.0, lng: Double = 19.0) =
        PlannerPoi(key = "n1$name", name = name, lat = lat, lng = lng, description = "desc $name")

    private fun reduce(state: RoutePlannerState, vararg actions: PlannerAction) =
        actions.fold(state) { acc, action -> RoutePlannerReducer.reduce(acc, action) }

    @Test
    fun `start is only allowed with a non blank name`() {
        assertFalse(RoutePlannerState().canStart)
        assertFalse(reduce(RoutePlannerState(), PlannerAction.NameChanged("   ")).canStart)
        assertTrue(reduce(RoutePlannerState(), PlannerAction.NameChanged("Kraków")).canStart)
    }

    @Test
    fun `selecting a point clears the selected poi`() {
        val state = reduce(
            RoutePlannerState(),
            PlannerAction.PoiSelected(poi("Wawel")),
            PlannerAction.PointSelected(GeoPoint(1.0, 2.0))
        )
        assertEquals(GeoPoint(1.0, 2.0), state.selectedPoint)
        assertNull(state.selectedPoi)
    }

    @Test
    fun `selecting a poi moves the selected point to it`() {
        val state =
            reduce(RoutePlannerState(), PlannerAction.PoiSelected(poi("Wawel", 50.05, 19.93)))
        assertEquals(GeoPoint(50.05, 19.93), state.selectedPoint)
        assertEquals("Wawel", state.selectedPoi?.name)
    }

    @Test
    fun `saving a stop clears found pois and marks route pending from the second stop`() {
        val first = reduce(
            RoutePlannerState(foundPois = listOf(poi("A"))),
            PlannerAction.PoiSelected(poi("A")),
            PlannerAction.StopSaved(poi("A"))
        )
        assertEquals(1, first.savedStops.size)
        assertTrue(first.foundPois.isEmpty())
        assertNull(first.selectedPoi)
        assertFalse(first.isRoutePending)
        assertFalse(first.canFinish)

        val second = reduce(first, PlannerAction.StopSaved(poi("B")))
        assertEquals(listOf("A", "B"), second.savedStops.map { it.name })
        assertEquals("desc B", second.savedStops[1].description)
        assertTrue(second.isRoutePending)
        assertFalse(second.canFinish)

        val ready = reduce(second, PlannerAction.RouteReady(WalkingRoute(1200, emptyList())))
        assertFalse(ready.isRoutePending)
        assertEquals(1200L, ready.route?.distanceMeters)
        assertTrue(ready.canFinish)
    }

    @Test
    fun `stop limit blocks next and further saves`() {
        val full = RoutePlannerState(
            savedStops = List(RoutePlannerState.MAX_ROUTE_STOPS) {
                SavedStop(
                    "S$it",
                    0.0,
                    0.0,
                    null
                )
            },
            selectedPoi = poi("Extra")
        )
        assertTrue(full.isStopLimitReached)
        assertFalse(full.canGoNext)
        assertEquals(full, RoutePlannerReducer.reduce(full, PlannerAction.StopSaved(poi("Extra"))))
    }

    @Test
    fun `next requires a selected poi and no pending route`() {
        assertFalse(RoutePlannerState().canGoNext)
        assertTrue(RoutePlannerState(selectedPoi = poi("A")).canGoNext)
        assertFalse(RoutePlannerState(selectedPoi = poi("A"), isRoutePending = true).canGoNext)
    }

    @Test
    fun `removing a stop drops it by index`() {
        val state = reduce(
            RoutePlannerState(),
            PlannerAction.StopSaved(poi("A")),
            PlannerAction.StopSaved(poi("B")),
            PlannerAction.StopSaved(poi("C")),
            PlannerAction.StopRemoved(1)
        )
        assertEquals(listOf("A", "C"), state.savedStops.map { it.name })
    }

    @Test
    fun `closing search returns to pick step and clears search state`() {
        val state = reduce(
            RoutePlannerState(step = PlannerStep.PICK),
            PlannerAction.SearchOpened,
            PlannerAction.SearchQueryChanged("rynek"),
            PlannerAction.SearchResultsReceived(listOf(poi("Rynek"))),
            PlannerAction.SearchResultSelected(poi("Rynek")),
            PlannerAction.SearchClosed
        )
        assertEquals(PlannerStep.PICK, state.step)
        assertEquals("", state.searchQuery)
        assertTrue(state.searchResults.isEmpty())
        assertNull(state.selectedSearchResult)
    }

    @Test
    fun `losing the session stops poi loading`() {
        val state = reduce(
            RoutePlannerState(sessionStatus = PlannerSessionStatus.READY),
            PlannerAction.PoisLoading,
            PlannerAction.SessionStatusChanged(PlannerSessionStatus.ERROR)
        )
        assertFalse(state.isPoisLoading)
    }

    @Test
    fun `reset keeps only the camera target`() {
        val target = GeoPoint(50.0, 19.0)
        val state = reduce(
            RoutePlannerState(initialCameraTarget = target),
            PlannerAction.NameChanged("Plan"),
            PlannerAction.PlanningStarted,
            PlannerAction.StopSaved(poi("A")),
            PlannerAction.Reset
        )
        assertEquals(RoutePlannerState(initialCameraTarget = target), state)
    }
}
