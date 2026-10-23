package de.trail.planner.ui

import de.trail.app.domain.location.LocationService
import de.trail.planner.data.PlannedRouteRepository
import de.trail.planner.domain.GeoPoint
import de.trail.planner.domain.PlannerAction
import de.trail.planner.domain.PlannerPoi
import de.trail.planner.domain.PlannerSessionStatus
import de.trail.planner.domain.RoutePlannerReducer
import de.trail.planner.domain.RoutePlannerState
import de.trail.planner.domain.SavedStop
import de.trail.planner.network.PlaceSearchClient
import de.trail.planner.network.PlannerSocket
import de.trail.planner.network.PlannerSocketEvent
import de.trail.planner.network.RoutesApiClient
import android.annotation.SuppressLint
import android.util.Log
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import org.koin.core.annotation.KoinViewModel

sealed interface RoutePlannerEvent {
    data object PlanSaved : RoutePlannerEvent
    data object PlanSaveFailed : RoutePlannerEvent
}

@KoinViewModel
class RoutePlannerViewModel(
    private val socket: PlannerSocket,
    private val placeSearchClient: PlaceSearchClient,
    private val routesApiClient: RoutesApiClient,
    private val repository: PlannedRouteRepository,
    private val locationService: LocationService
) : ViewModel() {

    private val _state = MutableStateFlow(RoutePlannerState())
    val stateFlow: StateFlow<RoutePlannerState> = _state.asStateFlow()

    private val _events = Channel<RoutePlannerEvent>(Channel.BUFFERED)
    val events: Flow<RoutePlannerEvent> = _events.receiveAsFlow()

    private var routeJob: Job? = null
    private var previewJob: Job? = null
    private var searchJob: Job? = null
    private var cameraJob: Job? = null

    init {
        viewModelScope.launch {
            socket.events.collect(::onSocketEvent)
        }
    }

    private fun dispatch(action: PlannerAction) {
        _state.update { RoutePlannerReducer.reduce(it, action) }
    }

    fun onScreenStarted() {
        if (_state.value.initialCameraTarget != null || cameraJob?.isActive == true) return
        cameraJob = viewModelScope.launch { resolveCameraTarget() }
    }

    fun onScreenDisposed() {
        socket.close()
        routeJob?.cancel()
        previewJob?.cancel()
        searchJob?.cancel()
        dispatch(PlannerAction.Reset)
    }

    fun onNameChanged(name: String) = dispatch(PlannerAction.NameChanged(name))

    fun onStartPlanning() {
        if (!_state.value.canStart) return
        dispatch(PlannerAction.PlanningStarted)
        connect()
    }

    fun onRetryConnection() = connect()

    fun onMapClick(point: GeoPoint) {
        if (_state.value.sessionStatus != PlannerSessionStatus.READY) return
        previewJob?.cancel()
        dispatch(PlannerAction.PointSelected(point))
        requestPoisAround(point)
    }

    fun onMarkerClick(poiKey: String) {
        val poi = _state.value.foundPois.firstOrNull { it.key == poiKey } ?: return
        onPoiSelected(poi)
    }

    fun onPoiSelected(poi: PlannerPoi) {
        dispatch(PlannerAction.PoiSelected(poi))
        requestPreview(poi)
    }

    fun onNext() {
        val poi = _state.value.selectedPoi ?: return
        if (!_state.value.canGoNext) return
        saveStop(poi)
    }

    fun onRemoveStop(index: Int) {
        previewJob?.cancel()
        dispatch(PlannerAction.StopRemoved(index))
        recomputeRoute()
    }

    fun onFinish() {
        val state = _state.value
        if (!state.canFinish) return
        val extraStop = state.selectedPoi?.takeUnless { state.isStopLimitReached }
        val stops = state.savedStops + listOfNotNull(extraStop?.let {
            SavedStop(it.name, it.lat, it.lng, it.description)
        })
        dispatch(PlannerAction.SavingChanged(true))
        viewModelScope.launch {
            try {
                val distance = if (extraStop == null) {
                    state.route?.distanceMeters
                } else {
                    routesApiClient.computeWalkingRoute(stops.map { GeoPoint(it.lat, it.lng) })
                        ?.distanceMeters
                }
                repository.savePlan(state.planName, stops, distance)
                socket.close()
                routeJob?.cancel()
                previewJob?.cancel()
                searchJob?.cancel()
                dispatch(PlannerAction.Reset)
                _events.send(RoutePlannerEvent.PlanSaved)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e(TAG, "Failed to save planned route", e)
                dispatch(PlannerAction.SavingChanged(false))
                _events.send(RoutePlannerEvent.PlanSaveFailed)
            }
        }
    }

    fun onShowSelectedPlaces() = dispatch(PlannerAction.SelectedPlacesVisibilityChanged(true))

    fun onHideSelectedPlaces() = dispatch(PlannerAction.SelectedPlacesVisibilityChanged(false))

    fun onOpenSearch() = dispatch(PlannerAction.SearchOpened)

    fun onCloseSearch() {
        searchJob?.cancel()
        previewJob?.cancel()
        dispatch(PlannerAction.SearchClosed)
    }

    fun onSearchQueryChanged(query: String) {
        dispatch(PlannerAction.SearchQueryChanged(query))
        searchJob?.cancel()
        previewJob?.cancel()
        if (query.isBlank()) return
        searchJob = viewModelScope.launch {
            delay(SEARCH_DEBOUNCE_MS)
            dispatch(PlannerAction.SearchLoading)
            dispatch(PlannerAction.SearchResultsReceived(placeSearchClient.search(query)))
        }
    }

    fun onSearchResultSelected(poi: PlannerPoi) {
        dispatch(PlannerAction.SearchResultSelected(poi))
        requestPreview(poi)
    }

    fun onConfirmSearchResult() {
        val poi = _state.value.selectedSearchResult ?: return
        if (!_state.value.isStopLimitReached) {
            saveStop(poi)
        }
        onCloseSearch()
    }

    private fun connect() {
        dispatch(PlannerAction.SessionStatusChanged(PlannerSessionStatus.CONNECTING))
        socket.open(viewModelScope)
    }

    private fun saveStop(poi: PlannerPoi) {
        previewJob?.cancel()
        dispatch(PlannerAction.StopSaved(poi))
        requestPoisAround(GeoPoint(poi.lat, poi.lng))
        recomputeRoute()
    }

    private fun requestPoisAround(point: GeoPoint) {
        if (!socket.isConnected) return
        dispatch(PlannerAction.PoisLoading)
        viewModelScope.launch {
            if (!socket.sendPlanningLocation(point.lat, point.lng)) {
                dispatch(PlannerAction.PoisReceived(emptyList()))
            }
        }
    }

    private fun requestPreview(target: PlannerPoi) {
        previewJob?.cancel()
        val state = _state.value
        val last = state.savedStops.lastOrNull() ?: return
        if (state.isStopLimitReached) return
        previewJob = viewModelScope.launch {
            val route = routesApiClient.computeWalkingRoute(
                listOf(GeoPoint(last.lat, last.lng), GeoPoint(target.lat, target.lng))
            )
            dispatch(PlannerAction.PreviewRouteReady(route))
        }
    }

    private fun recomputeRoute() {
        routeJob?.cancel()
        val waypoints = _state.value.savedStops.map { GeoPoint(it.lat, it.lng) }
        if (waypoints.size < RoutePlannerState.MIN_ROUTE_STOPS) {
            dispatch(PlannerAction.RouteReady(null))
            return
        }
        dispatch(PlannerAction.RoutePending)
        routeJob = viewModelScope.launch {
            dispatch(PlannerAction.RouteReady(routesApiClient.computeWalkingRoute(waypoints)))
        }
    }

    private fun onSocketEvent(event: PlannerSocketEvent) {
        when (event) {
            PlannerSocketEvent.Ready ->
                dispatch(PlannerAction.SessionStatusChanged(PlannerSessionStatus.READY))

            is PlannerSocketEvent.Pois -> dispatch(PlannerAction.PoisReceived(event.pois))
            PlannerSocketEvent.Error ->
                dispatch(PlannerAction.SessionStatusChanged(PlannerSessionStatus.ERROR))

            PlannerSocketEvent.Closed -> {
                if (_state.value.sessionStatus != PlannerSessionStatus.ERROR) {
                    dispatch(PlannerAction.SessionStatusChanged(PlannerSessionStatus.IDLE))
                }
            }
        }
    }

    @SuppressLint("MissingPermission")
    private suspend fun resolveCameraTarget() {
        val location = try {
            locationService.getLastKnownLocation()
        } catch (e: SecurityException) {
            null
        } ?: return
        dispatch(
            PlannerAction.CameraTargetResolved(
                GeoPoint(
                    location.latitude,
                    location.longitude
                )
            )
        )
    }

    override fun onCleared() {
        socket.close()
        super.onCleared()
    }

    private companion object {
        const val TAG = "RoutePlannerViewModel"
        const val SEARCH_DEBOUNCE_MS = 400L
    }
}
