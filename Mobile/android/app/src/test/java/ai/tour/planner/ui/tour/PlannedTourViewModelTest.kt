package ai.tour.planner.ui.tour

import ai.tour.guide.data.room.AppDatabase
import ai.tour.guide.data.room.entity.RoutePositionHistory
import ai.tour.guide.data.room.entity.RouteSession
import ai.tour.guide.domain.AppEventBus
import ai.tour.guide.domain.AppEventBusEvent
import ai.tour.guide.domain.route.RouteNarrationPlaybackService
import ai.tour.guide.domain.route.RouteNavigationState
import ai.tour.guide.domain.route.RoutePlaybackState
import ai.tour.guide.domain.route.RouteService
import ai.tour.planner.data.PlannedRouteEntity
import ai.tour.planner.data.PlannedRouteRepository
import ai.tour.planner.domain.SavedStop
import android.app.Application
import androidx.test.core.app.ApplicationProvider
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.every
import io.mockk.mockk
import io.mockk.verify
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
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
class PlannedTourViewModelTest {

    private val testDispatcher = StandardTestDispatcher()

    private val wawel = SavedStop("Wawel", 50.0540, 19.9354, "Castle")
    private val rynek = SavedStop("Rynek", 50.0617, 19.9373, null)
    private val barbakan = SavedStop("Barbakan", 50.0655, 19.9418, null)
    private val stops = listOf(wawel, rynek, barbakan)

    private val sessionId = MutableStateFlow<String?>(null)
    private val history = MutableStateFlow<List<RoutePositionHistory>>(emptyList())

    private lateinit var repository: PlannedRouteRepository
    private lateinit var playbackService: RouteNarrationPlaybackService
    private lateinit var eventBus: AppEventBus
    private lateinit var viewModel: PlannedTourViewModel

    @Before
    fun setUp() {
        Dispatchers.setMain(testDispatcher)
        repository = mockk {
            coEvery { getRouteWithStops(ROUTE_ID) } returns (PlannedRouteEntity(
                id = ROUTE_ID,
                name = "Old town"
            ) to stops)
        }
        playbackService = mockk(relaxed = true) {
            every { isPlayingFlow } returns MutableStateFlow(false)
            every { playbackStateFlow } returns MutableStateFlow(RoutePlaybackState())
            every { navigationStateFlow } returns MutableStateFlow(RouteNavigationState())
        }
        val routeService = mockk<RouteService> {
            every { currentSessionIdFlow } returns sessionId
        }
        val database = mockk<AppDatabase> {
            every { routeStopDao() } returns mockk(relaxed = true)
            every { routeSessionDao() } returns mockk {
                coEvery { getSessionByServerId("server-1") } returns RouteSession(
                    id = 7,
                    serverSessionId = "server-1"
                )
            }
            every { routePosHistoryDao() } returns mockk {
                every { getHistoryForSession(7) } returns history
            }
        }
        eventBus = AppEventBus()
        viewModel = PlannedTourViewModel(
            routeId = ROUTE_ID,
            appContext = ApplicationProvider.getApplicationContext(),
            repository = repository,
            routeAudioService = playbackService,
            routeService = routeService,
            appEventBus = eventBus,
            appDatabase = database
        )
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `loads the planned route and its stops`() = runTest(testDispatcher) {
        advanceUntilIdle()

        val state = viewModel.stateFlow.value
        assertFalse(state.isLoading)
        assertEquals("Old town", state.routeName)
        assertEquals(stops, state.stops)
        assertEquals(wawel, state.currentStop)
        assertEquals(rynek, state.nextStop)
    }

    @Test
    fun `missing route stops loading without stops`() = runTest(testDispatcher) {
        coEvery { repository.getRouteWithStops(ROUTE_ID) } returns null
        val vm = PlannedTourViewModel(
            ROUTE_ID, ApplicationProvider.getApplicationContext(), repository,
            playbackService, mockk { every { currentSessionIdFlow } returns sessionId }, eventBus,
            mockk(relaxed = true)
        )
        advanceUntilIdle()

        assertFalse(vm.stateFlow.value.isLoading)
        assertNull(vm.stateFlow.value.currentStop)
    }

    @Test
    fun `arriving near a stop moves the current and next stop`() = runTest(testDispatcher) {
        viewModel.onStart()
        sessionId.value = "server-1"
        advanceUntilIdle()
        assertEquals(0, viewModel.stateFlow.value.currentStopIndex)

        history.value = listOf(RoutePositionHistory(sessionId = 7, lat = 50.06188, lng = 19.9373))
        advanceUntilIdle()

        assertEquals(rynek, viewModel.stateFlow.value.currentStop)
        assertEquals(barbakan, viewModel.stateFlow.value.nextStop)

        history.value =
            history.value + RoutePositionHistory(sessionId = 7, lat = 50.0655, lng = 19.9418)
        advanceUntilIdle()

        assertEquals(barbakan, viewModel.stateFlow.value.currentStop)
        assertNull(viewModel.stateFlow.value.nextStop)
        viewModel.onDestroy()
    }

    @Test
    fun `player controls delegate to the narration playback service`() = runTest(testDispatcher) {
        viewModel.onPlayClicked()
        viewModel.onPauseClicked()
        viewModel.onNextClicked()
        viewModel.onPrevClicked()
        advanceUntilIdle()

        coVerify { playbackService.playNarration() }
        coVerify { playbackService.pauseNarration() }
        verify { playbackService.skipToNext() }
        verify { playbackService.skipToPrevious() }
    }

    @Test
    fun `route timeout finishes the tour`() = runTest(testDispatcher) {
        viewModel.onStart()
        advanceUntilIdle()

        eventBus.publish(AppEventBusEvent.RouteTimeout("idle"))
        advanceUntilIdle()

        assertTrue(viewModel.stateFlow.value.isFinished)
        viewModel.onDestroy()
    }

    private companion object {
        const val ROUTE_ID = 3
    }
}
