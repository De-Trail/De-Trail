package de.trail.planner.ui.list

import de.trail.planner.data.PlannedRouteRepository
import de.trail.planner.data.PlannedRouteSummary
import android.app.Application
import io.mockk.every
import io.mockk.mockk
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@OptIn(ExperimentalCoroutinesApi::class)
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class)
class PlannedRoutesViewModelTest {

    private val testDispatcher = StandardTestDispatcher()
    private val summaries = MutableStateFlow<List<PlannedRouteSummary>>(emptyList())
    private lateinit var viewModel: PlannedRoutesViewModel

    @Before
    fun setUp() {
        Dispatchers.setMain(testDispatcher)
        val repository = mockk<PlannedRouteRepository> {
            every { routeSummaries } returns summaries
        }
        viewModel = PlannedRoutesViewModel(repository)
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `starts loading and shows an empty list when nothing is planned`() =
        runTest(testDispatcher) {
            assertTrue(viewModel.stateFlow.value.isLoading)
            backgroundScope.launch { viewModel.stateFlow.collect {} }
            advanceUntilIdle()

            assertFalse(viewModel.stateFlow.value.isLoading)
            assertTrue(viewModel.stateFlow.value.routes.isEmpty())
        }

    @Test
    fun `maps summaries to list items and follows database updates`() = runTest(testDispatcher) {
        backgroundScope.launch { viewModel.stateFlow.collect {} }
        summaries.value = listOf(
            PlannedRouteSummary(2, "Old town", 1_700_000_000_000L, 1500, 3, "Wawel", "Rynek"),
            PlannedRouteSummary(1, "Short", 1_600_000_000_000L, 800, 2, "A", "B")
        )
        advanceUntilIdle()

        val routes = viewModel.stateFlow.value.routes
        assertEquals(listOf(2, 1), routes.map { it.routeId })
        assertEquals("Old town", routes[0].name)
        assertEquals(3, routes[0].stopsCount)
        assertEquals("1.5 km", routes[0].distanceText)
        assertEquals("800 m", routes[1].distanceText)
        assertEquals("Wawel", routes[0].firstStopName)
        assertEquals("Rynek", routes[0].lastStopName)

        summaries.value =
            summaries.value.take(1) + PlannedRouteSummary(3, "No distance", 1L, null, 1, "X", "X")
        advanceUntilIdle()
        assertEquals(listOf(2, 3), viewModel.stateFlow.value.routes.map { it.routeId })
        assertNull(viewModel.stateFlow.value.routes[1].distanceText)
    }
}
