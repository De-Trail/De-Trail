package ai.tour.guide.ui.screens.main.history

import ai.tour.guide.data.room.AppDatabase
import ai.tour.guide.data.room.dao.RoutePositionHistoryDao
import ai.tour.guide.data.room.dao.RouteSessionDao
import ai.tour.guide.data.room.dao.RouteStopDao
import ai.tour.guide.data.room.entity.RoutePositionHistory
import ai.tour.guide.data.room.entity.RouteSession
import ai.tour.guide.data.route.RouteSessionHistoryDto
import ai.tour.guide.data.route.RouteStopDto
import android.app.Application
import io.mockk.every
import io.mockk.mockk
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@OptIn(ExperimentalCoroutinesApi::class)
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class)
class TripHistoryViewModelTest {

    private val testDispatcher = StandardTestDispatcher()
    private lateinit var appDatabase: AppDatabase
    private lateinit var sessionDao: RouteSessionDao
    private lateinit var historyDao: RoutePositionHistoryDao
    private lateinit var stopDao: RouteStopDao

    @Before
    fun setUp() {
        Dispatchers.setMain(testDispatcher)
        appDatabase = mockk(relaxed = true)
        sessionDao = mockk(relaxed = true)
        historyDao = mockk(relaxed = true)
        stopDao = mockk(relaxed = true)
        every { appDatabase.routeSessionDao() } returns sessionDao
        every { appDatabase.routePosHistoryDao() } returns historyDao
        every { appDatabase.routeStopDao() } returns stopDao
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `history list shows each trip and aggregated totals`() = runTest {
        val start = 1_700_000_000_000L
        every { sessionDao.getSessionHistoryFlow() } returns flowOf(
            listOf(
                RouteSessionHistoryDto(
                    2,
                    start + 86_400_000,
                    start + 86_400_000 + 30 * 60_000,
                    3,
                    "Wawel"
                ),
                RouteSessionHistoryDto(1, start, start + 90 * 60_000, 2, null)
            )
        )
        every { historyDao.getAllHistory() } returns flowOf(
            listOf(
                RoutePositionHistory(sessionId = 1, lat = 50.0, lng = 19.0, createdAt = start),
                RoutePositionHistory(sessionId = 1, lat = 50.01, lng = 19.0, createdAt = start + 1)
            )
        )

        val viewModel = TripHistoryViewModel(appDatabase)
        backgroundScope.launch { viewModel.stateFlow.collect {} }
        advanceUntilIdle()

        val state = viewModel.stateFlow.value
        assertFalse(state.isLoading)
        assertEquals(2, state.explorationsCount)
        assertEquals("5", state.totalAttractionsText)
        assertEquals("2h 0m", state.totalDurationText)
        assertEquals(listOf(2, 1), state.trips.map { it.sessionId })
        assertEquals("Wawel", state.trips[0].title)
        assertEquals(3, state.trips[0].stopsCount)
        assertEquals("30m", state.trips[0].durationText)
        assertEquals("0.0 km", state.trips[0].distanceText)
        assertEquals("1h 30m", state.trips[1].durationText)
        assertTrue(state.trips[1].distanceText.startsWith("1.1"))
    }

    @Test
    fun `empty history stops loading with no trips`() = runTest {
        every { sessionDao.getSessionHistoryFlow() } returns flowOf(emptyList())
        every { historyDao.getAllHistory() } returns flowOf(emptyList())

        val viewModel = TripHistoryViewModel(appDatabase)
        backgroundScope.launch { viewModel.stateFlow.collect {} }
        advanceUntilIdle()

        val state = viewModel.stateFlow.value
        assertFalse(state.isLoading)
        assertTrue(state.trips.isEmpty())
        assertEquals(0, state.explorationsCount)
    }

    @Test
    fun `summary for a past trip uses only that session's data`() = runTest {
        val start = 1_700_000_000_000L
        every { sessionDao.getSessionByIdFlow(7) } returns flowOf(
            RouteSession(id = 7, createdAt = start, endedAt = start + 45 * 60_000)
        )
        every { historyDao.getHistoryForSession(7) } returns flowOf(emptyList())
        val stops = listOf(RouteStopDto(1, "Wawel", "Castle", 50.0, 19.0))
        every { stopDao.getStopMarkersForSession(7) } returns flowOf(stops)

        val viewModel = TripHistorySummaryViewModel(7, appDatabase)
        backgroundScope.launch { viewModel.stateFlow.collect {} }
        advanceUntilIdle()

        val state = viewModel.stateFlow.value
        assertEquals("45m", state.durationText)
        assertEquals("0.0 km", state.distanceText)
        assertEquals("1", state.attractionsCountText)
        assertEquals(stops, state.visitedPlaces)
        assertEquals(null, state.activeStopId)
    }
}
