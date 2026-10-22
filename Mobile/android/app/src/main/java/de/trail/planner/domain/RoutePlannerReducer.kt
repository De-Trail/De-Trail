package de.trail.planner.domain

sealed interface PlannerAction {
    data class NameChanged(val name: String) : PlannerAction
    data object PlanningStarted : PlannerAction
    data class SessionStatusChanged(val status: PlannerSessionStatus) : PlannerAction
    data object PoisLoading : PlannerAction
    data class PoisReceived(val pois: List<PlannerPoi>) : PlannerAction
    data class PointSelected(val point: GeoPoint) : PlannerAction
    data class PoiSelected(val poi: PlannerPoi) : PlannerAction
    data class StopSaved(val poi: PlannerPoi) : PlannerAction
    data class StopRemoved(val index: Int) : PlannerAction
    data object RoutePending : PlannerAction
    data class RouteReady(val route: WalkingRoute?) : PlannerAction
    data class PreviewRouteReady(val route: WalkingRoute?) : PlannerAction
    data object SearchOpened : PlannerAction
    data object SearchClosed : PlannerAction
    data class SearchQueryChanged(val query: String) : PlannerAction
    data object SearchLoading : PlannerAction
    data class SearchResultsReceived(val results: List<PlannerPoi>) : PlannerAction
    data class SearchResultSelected(val poi: PlannerPoi) : PlannerAction
    data class SavingChanged(val isSaving: Boolean) : PlannerAction
    data class SelectedPlacesVisibilityChanged(val isOpen: Boolean) : PlannerAction
    data class CameraTargetResolved(val target: GeoPoint) : PlannerAction
    data object Reset : PlannerAction
}

object RoutePlannerReducer {
    fun reduce(state: RoutePlannerState, action: PlannerAction): RoutePlannerState = when (action) {
        is PlannerAction.NameChanged -> state.copy(planName = action.name)
        PlannerAction.PlanningStarted -> state.copy(step = PlannerStep.PICK)
        is PlannerAction.SessionStatusChanged -> state.copy(
            sessionStatus = action.status,
            isPoisLoading = state.isPoisLoading && action.status == PlannerSessionStatus.READY
        )

        PlannerAction.PoisLoading -> state.copy(isPoisLoading = true)
        is PlannerAction.PoisReceived -> state.copy(foundPois = action.pois, isPoisLoading = false)
        is PlannerAction.PointSelected -> state.copy(
            selectedPoint = action.point,
            selectedPoi = null,
            previewRoute = null
        )

        is PlannerAction.PoiSelected -> state.copy(
            selectedPoint = GeoPoint(action.poi.lat, action.poi.lng),
            selectedPoi = action.poi,
            previewRoute = null
        )

        is PlannerAction.StopSaved -> {
            if (state.isStopLimitReached) {
                state
            } else {
                val savedStops = state.savedStops + action.poi.toSavedStop()
                state.copy(
                    savedStops = savedStops,
                    selectedPoi = null,
                    previewRoute = null,
                    foundPois = emptyList(),
                    isRoutePending = savedStops.size >= RoutePlannerState.MIN_ROUTE_STOPS
                )
            }
        }

        is PlannerAction.StopRemoved -> state.copy(
            savedStops = state.savedStops.filterIndexed { index, _ -> index != action.index },
            previewRoute = null
        )

        PlannerAction.RoutePending -> state.copy(isRoutePending = true)
        is PlannerAction.RouteReady -> state.copy(isRoutePending = false, route = action.route)
        is PlannerAction.PreviewRouteReady -> state.copy(previewRoute = action.route)
        PlannerAction.SearchOpened -> state.copy(step = PlannerStep.SEARCH)
        PlannerAction.SearchClosed -> state.copy(
            step = PlannerStep.PICK,
            searchQuery = "",
            searchResults = emptyList(),
            isSearchLoading = false,
            selectedSearchResult = null,
            previewRoute = null
        )

        is PlannerAction.SearchQueryChanged -> state.copy(
            searchQuery = action.query,
            selectedSearchResult = null,
            previewRoute = null,
            searchResults = if (action.query.isBlank()) emptyList() else state.searchResults
        )

        PlannerAction.SearchLoading -> state.copy(isSearchLoading = true)
        is PlannerAction.SearchResultsReceived -> state.copy(
            searchResults = action.results,
            isSearchLoading = false
        )

        is PlannerAction.SearchResultSelected -> state.copy(
            selectedSearchResult = action.poi,
            previewRoute = null
        )

        is PlannerAction.SavingChanged -> state.copy(isSaving = action.isSaving)
        is PlannerAction.SelectedPlacesVisibilityChanged -> state.copy(isSelectedPlacesOpen = action.isOpen)
        is PlannerAction.CameraTargetResolved -> state.copy(initialCameraTarget = action.target)
        PlannerAction.Reset -> RoutePlannerState(initialCameraTarget = state.initialCameraTarget)
    }
}
