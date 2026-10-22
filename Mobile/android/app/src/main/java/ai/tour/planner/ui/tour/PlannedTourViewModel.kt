package ai.tour.planner.ui.tour

import ai.tour.guide.data.room.AppDatabase
import ai.tour.guide.domain.AppEventBus
import ai.tour.guide.domain.AppEventBusEvent
import ai.tour.guide.domain.route.RouteNarrationPlaybackService
import ai.tour.guide.domain.route.RouteService
import ai.tour.guide.domain.route.RouteSessionBackgroundService
import ai.tour.planner.data.PlannedRouteRepository
import ai.tour.planner.domain.GeoPoint
import ai.tour.planner.domain.resolveReachedStopIndex
import android.content.Context
import android.content.Intent
import android.util.Log
import androidx.core.content.ContextCompat
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import org.koin.core.annotation.InjectedParam
import org.koin.core.annotation.KoinViewModel

@OptIn(ExperimentalCoroutinesApi::class)
@KoinViewModel
class PlannedTourViewModel(
    @InjectedParam private val routeId: Int,
    private val appContext: Context,
    private val repository: PlannedRouteRepository,
    private val routeAudioService: RouteNarrationPlaybackService,
    private val routeService: RouteService,
    private val appEventBus: AppEventBus,
    appDatabase: AppDatabase
) : ViewModel() {

    private val _state = MutableStateFlow(PlannedTourState())
    val stateFlow: StateFlow<PlannedTourState> = _state.asStateFlow()

    private val stopDao = appDatabase.routeStopDao()
    private val sessionDao = appDatabase.routeSessionDao()
    private val historyDao = appDatabase.routePosHistoryDao()

    val isPlayingFlow = routeAudioService.isPlayingFlow
    val playbackStateFlow = routeAudioService.playbackStateFlow

    val currentNarrationStopId: Flow<Int?> = routeAudioService.navigationStateFlow
        .map { it.currentStopId }
        .distinctUntilChanged()

    val narrationIndexFlow: Flow<Int?> = currentNarrationStopId.flatMapLatest { stopId ->
        stopDao.getStopIndexById(stopId)
    }

    val narrationCountFlow: Flow<Int?> = routeAudioService.navigationStateFlow
        .map { it.currentLatestStopId }
        .distinctUntilChanged()
        .flatMapLatest { stopId -> stopDao.getStopsCountUntilStopId(stopId) }

    val playerEnabledFlow: Flow<Boolean> = routeService.currentSessionIdFlow.flatMapLatest { id ->
        stopDao.narrationFilesExistsForCurrentSession(id)
    }

    private var hasStarted = false
    private var listenersJob: Job? = null

    init {
        viewModelScope.launch { loadRoute() }
    }

    fun onStart() {
        if (hasStarted) return
        hasStarted = true

        listenersJob = viewModelScope.launch {
            launch { trackReachedStop() }
            launch { listenForTimeout() }
        }
        try {
            ContextCompat.startForegroundService(
                appContext, Intent(appContext, RouteSessionBackgroundService::class.java)
            )
        } catch (e: SecurityException) {
            Log.e(TAG, "Missing location permission, cant start tour", e)
        }
    }

    fun onDestroy() {
        appContext.stopService(Intent(appContext, RouteSessionBackgroundService::class.java))
        listenersJob?.cancel()
        listenersJob = null
        hasStarted = false
    }

    fun onPlayClicked() {
        viewModelScope.launch { routeAudioService.playNarration() }
    }

    fun onPauseClicked() {
        viewModelScope.launch { routeAudioService.pauseNarration() }
    }

    fun onNextClicked() = routeAudioService.skipToNext()

    fun onPrevClicked() = routeAudioService.skipToPrevious()

    fun endTour() = onDestroy()

    private suspend fun loadRoute() {
        val (route, stops) = repository.getRouteWithStops(routeId) ?: run {
            Log.w(TAG, "Planned route $routeId not found")
            _state.update { it.copy(isLoading = false) }
            return
        }
        _state.update { it.copy(isLoading = false, routeName = route.name, stops = stops) }
    }

    private suspend fun trackReachedStop() {
        val positions = routeService.currentSessionIdFlow.flatMapLatest { serverSessionId ->
            val session = serverSessionId?.let { sessionDao.getSessionByServerId(it) }
            if (session == null) {
                flowOf(emptyList())
            } else {
                historyDao.getHistoryForSession(session.id)
                    .map { history -> history.map { GeoPoint(it.lat, it.lng) } }
            }
        }
        val stops = _state.map { state -> state.stops.map { GeoPoint(it.lat, it.lng) } }
            .distinctUntilChanged()

        combine(stops, positions) { stopPoints, positionPoints -> stopPoints to positionPoints }
            .collect { (stopPoints, positionPoints) ->
                _state.update { state ->
                    state.copy(
                        currentStopIndex = resolveReachedStopIndex(
                            stops = stopPoints,
                            positions = positionPoints,
                            previous = state.currentStopIndex
                        )
                    )
                }
            }
    }

    private suspend fun listenForTimeout() {
        appEventBus.eventsFlow.collect { event ->
            if (event is AppEventBusEvent.RouteTimeout) {
                Log.i(TAG, "Route timeout: ${event.reason}")
                _state.update { it.copy(isFinished = true) }
            }
        }
    }

    override fun onCleared() {
        onDestroy()
        super.onCleared()
    }

    private companion object {
        const val TAG = "PlannedTourViewModel"
    }
}
