package de.trail.planner.ui

import de.trail.app.domain.location.LocationService
import de.trail.planner.data.PlannedRouteRepository
import de.trail.planner.domain.GeoPoint
import de.trail.planner.domain.PlannerPoi
import de.trail.planner.domain.PlannerSessionStatus
import de.trail.planner.domain.PlannerStep
import de.trail.planner.domain.SavedStop
import de.trail.planner.domain.WalkingRoute
import de.trail.planner.network.PlaceSearchClient
import de.trail.planner.network.PlannerSocket
import de.trail.planner.network.PlannerSocketEvent
import de.trail.planner.network.RoutesApiClient
import android.app.Application
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.every
import io.mockk.mockk
import io.mockk.verify
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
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
class RoutePlannerViewModelTest {

    private val testDispatcher = StandardTestDispatcher()
    private val socketEvents = MutableSharedFlow<PlannerSocketEvent>(extraBufferCapacity = 16)
    private var socketConnected = false

    private lateinit var socket: PlannerSocket
    private lateinit var searchClient: PlaceSearchClient
    private lateinit var routesApiClient: RoutesApiClient
    private lateinit var repository: PlannedRouteRepository
    private lateinit var viewModel: RoutePlannerViewModel

    private val wawel = PlannerPoi("n1Wawel", "Wawel", 50.054, 19.935, description = "Castle")
    private val rynek = PlannerPoi("n2Rynek", "Rynek", 50.061, 19.937)
    private val sukiennice = PlannerPoi("n3Sukiennice", "Sukiennice", 50.0617, 19.9373)

    @Before
    fun setUp() {
        Dispatchers.setMain(testDispatcher)
        socket = mockk(relaxed = true) {
            every { events } returns socketEvents
            every { isConnected } answers { socketConnected }
            every { open(any()) } answers { socketConnected = true }
            coEvery { sendPlanningLocation(any(), any()) } answers { socketConnected }
        }
        searchClient = mockk()
        routesApiClient = mockk {
            coEvery { computeWalkingRoute(any()) } returns WalkingRoute(
                900,
                listOf(GeoPoint(0.0, 0.0), GeoPoint(1.0, 1.0))
            )
        }
        repository = mockk {
            coEvery { savePlan(any(), any(), any()) } returns 1L
        }
        val locationService = mockk<LocationService>(relaxed = true)
        viewModel = RoutePlannerViewModel(
            socket,
            searchClient,
            routesApiClient,
            repository,
            locationService
        )
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    private fun TestScope.startReadySession(name: String = "Old town") {
        viewModel.onNameChanged(name)
        viewModel.onStartPlanning()
        runCurrent()
        socketEvents.tryEmit(PlannerSocketEvent.Ready)
        runCurrent()
    }

    @Test
    fun `starting planning opens the socket and becomes ready`() = runTest(testDispatcher) {
        viewModel.onNameChanged("Old town")
        viewModel.onStartPlanning()
        runCurrent()

        assertEquals(PlannerStep.PICK, viewModel.stateFlow.value.step)
        assertEquals(PlannerSessionStatus.CONNECTING, viewModel.stateFlow.value.sessionStatus)
        verify { socket.open(any()) }

        socketEvents.tryEmit(PlannerSocketEvent.Ready)
        runCurrent()
        assertEquals(PlannerSessionStatus.READY, viewModel.stateFlow.value.sessionStatus)
    }

    @Test
    fun `cannot start without a name`() = runTest(testDispatcher) {
        viewModel.onStartPlanning()
        assertEquals(PlannerStep.NAME, viewModel.stateFlow.value.step)
        verify(exactly = 0) { socket.open(any()) }
    }

    @Test
    fun `map click requests pois and received pois fill the list`() = runTest(testDispatcher) {
        startReadySession()

        viewModel.onMapClick(GeoPoint(50.0, 19.0))
        runCurrent()
        assertTrue(viewModel.stateFlow.value.isPoisLoading)
        coVerify { socket.sendPlanningLocation(50.0, 19.0) }

        socketEvents.tryEmit(PlannerSocketEvent.Pois(listOf(wawel, rynek)))
        runCurrent()
        val state = viewModel.stateFlow.value
        assertEquals(listOf(wawel, rynek), state.foundPois)
        assertTrue(!state.isPoisLoading)
    }

    @Test
    fun `map click is ignored until the session is ready`() = runTest(testDispatcher) {
        viewModel.onMapClick(GeoPoint(50.0, 19.0))
        runCurrent()
        assertNull(viewModel.stateFlow.value.selectedPoint)
        coVerify(exactly = 0) { socket.sendPlanningLocation(any(), any()) }
    }

    @Test
    fun `next saves the stop, asks for pois around it and computes the route from two stops`() =
        runTest(testDispatcher) {
            startReadySession()

            viewModel.onPoiSelected(wawel)
            viewModel.onNext()
            runCurrent()
            coVerify { socket.sendPlanningLocation(wawel.lat, wawel.lng) }
            coVerify(exactly = 0) { routesApiClient.computeWalkingRoute(any()) }

            viewModel.onPoiSelected(rynek)
            viewModel.onNext()
            advanceUntilIdle()

            val state = viewModel.stateFlow.value
            assertEquals(listOf("Wawel", "Rynek"), state.savedStops.map { it.name })
            assertEquals(900L, state.route?.distanceMeters)
            assertTrue(!state.isRoutePending)
            coVerify {
                routesApiClient.computeWalkingRoute(
                    listOf(
                        GeoPoint(wawel.lat, wawel.lng),
                        GeoPoint(rynek.lat, rynek.lng)
                    )
                )
            }
        }

    @Test
    fun `selecting a poi after a saved stop previews the walking leg and saving clears it`() =
        runTest(testDispatcher) {
            startReadySession()

            viewModel.onPoiSelected(wawel)
            advanceUntilIdle()
            assertNull(viewModel.stateFlow.value.previewRoute)
            coVerify(exactly = 0) { routesApiClient.computeWalkingRoute(any()) }

            viewModel.onNext()
            viewModel.onPoiSelected(rynek)
            advanceUntilIdle()

            assertEquals(900L, viewModel.stateFlow.value.previewRoute?.distanceMeters)
            assertNull(viewModel.stateFlow.value.route)
            coVerify {
                routesApiClient.computeWalkingRoute(
                    listOf(
                        GeoPoint(wawel.lat, wawel.lng),
                        GeoPoint(rynek.lat, rynek.lng)
                    )
                )
            }

            viewModel.onMapClick(GeoPoint(50.0, 19.9))
            assertNull(viewModel.stateFlow.value.previewRoute)

            viewModel.onPoiSelected(rynek)
            advanceUntilIdle()
            viewModel.onNext()
            assertNull(viewModel.stateFlow.value.previewRoute)
        }

    @Test
    fun `removing a stop below two clears the route`() = runTest(testDispatcher) {
        startReadySession()
        viewModel.onPoiSelected(wawel); viewModel.onNext()
        viewModel.onPoiSelected(rynek); viewModel.onNext()
        advanceUntilIdle()

        viewModel.onRemoveStop(0)
        advanceUntilIdle()

        val state = viewModel.stateFlow.value
        assertEquals(listOf("Rynek"), state.savedStops.map { it.name })
        assertNull(state.route)
    }

    @Test
    fun `finish saves the plan locally with the selected extra stop and resets`() =
        runTest(testDispatcher) {
            startReadySession(name = "  Old town  ")
            viewModel.onPoiSelected(wawel); viewModel.onNext()
            viewModel.onPoiSelected(rynek); viewModel.onNext()
            advanceUntilIdle()
            viewModel.onPoiSelected(sukiennice)

            viewModel.onFinish()
            advanceUntilIdle()

            coVerify {
                repository.savePlan(
                    "  Old town  ",
                    listOf(
                        SavedStop("Wawel", wawel.lat, wawel.lng, "Castle"),
                        SavedStop("Rynek", rynek.lat, rynek.lng, null),
                        SavedStop("Sukiennice", sukiennice.lat, sukiennice.lng, null)
                    ),
                    900L
                )
            }
            verify { socket.close() }
            assertEquals(RoutePlannerEvent.PlanSaved, viewModel.events.first())
            val state = viewModel.stateFlow.value
            assertEquals(PlannerStep.NAME, state.step)
            assertTrue(state.savedStops.isEmpty())
            assertEquals("", state.planName)
        }

    @Test
    fun `finish failure keeps the plan and reports an error`() = runTest(testDispatcher) {
        coEvery {
            repository.savePlan(
                any(),
                any(),
                any()
            )
        } throws IllegalStateException("disk full")
        startReadySession()
        viewModel.onPoiSelected(wawel); viewModel.onNext()
        viewModel.onPoiSelected(rynek); viewModel.onNext()
        advanceUntilIdle()

        viewModel.onFinish()
        advanceUntilIdle()

        assertEquals(RoutePlannerEvent.PlanSaveFailed, viewModel.events.first())
        val state = viewModel.stateFlow.value
        assertEquals(2, state.savedStops.size)
        assertTrue(!state.isSaving)
    }

    @Test
    fun `search is debounced and confirming a result adds it as a stop`() =
        runTest(testDispatcher) {
            coEvery { searchClient.search("wawel") } returns listOf(wawel)
            startReadySession()
            viewModel.onOpenSearch()

            viewModel.onSearchQueryChanged("waw")
            advanceTimeBy(200)
            viewModel.onSearchQueryChanged("wawel")
            advanceTimeBy(399)
            coVerify(exactly = 0) { searchClient.search(any()) }
            advanceTimeBy(2)
            runCurrent()

            coVerify(exactly = 1) { searchClient.search("wawel") }
            assertEquals(listOf(wawel), viewModel.stateFlow.value.searchResults)

            viewModel.onSearchResultSelected(wawel)
            viewModel.onConfirmSearchResult()
            runCurrent()

            val state = viewModel.stateFlow.value
            assertEquals(PlannerStep.PICK, state.step)
            assertEquals(listOf("Wawel"), state.savedStops.map { it.name })
        }

    @Test
    fun `socket error marks the session as failed and retry reconnects`() =
        runTest(testDispatcher) {
            startReadySession()
            socketEvents.tryEmit(PlannerSocketEvent.Error)
            socketEvents.tryEmit(PlannerSocketEvent.Closed)
            runCurrent()
            assertEquals(PlannerSessionStatus.ERROR, viewModel.stateFlow.value.sessionStatus)

            viewModel.onRetryConnection()
            assertEquals(PlannerSessionStatus.CONNECTING, viewModel.stateFlow.value.sessionStatus)
            verify(exactly = 2) { socket.open(any()) }
        }

    @Test
    fun `leaving the screen closes the socket and resets the planner`() = runTest(testDispatcher) {
        startReadySession()
        viewModel.onPoiSelected(wawel); viewModel.onNext()
        runCurrent()

        viewModel.onScreenDisposed()

        verify { socket.close() }
        assertEquals(PlannerStep.NAME, viewModel.stateFlow.value.step)
        assertTrue(viewModel.stateFlow.value.savedStops.isEmpty())
    }

    @Test
    fun `selected places sheet opens, closes and is closed after saving`() =
        runTest(testDispatcher) {
            startReadySession()
            viewModel.onShowSelectedPlaces()
            assertTrue(viewModel.stateFlow.value.isSelectedPlacesOpen)
            viewModel.onHideSelectedPlaces()
            assertTrue(!viewModel.stateFlow.value.isSelectedPlacesOpen)

            viewModel.onPoiSelected(wawel); viewModel.onNext()
            viewModel.onPoiSelected(rynek); viewModel.onNext()
            advanceUntilIdle()
            viewModel.onShowSelectedPlaces()
            viewModel.onFinish()
            advanceUntilIdle()
            assertTrue(!viewModel.stateFlow.value.isSelectedPlacesOpen)
        }
}
