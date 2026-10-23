package de.trail.planner.domain

data class RoutePlannerState(
    val step: PlannerStep = PlannerStep.NAME,
    val planName: String = "",
    val sessionStatus: PlannerSessionStatus = PlannerSessionStatus.IDLE,
    val foundPois: List<PlannerPoi> = emptyList(),
    val isPoisLoading: Boolean = false,
    val selectedPoint: GeoPoint? = null,
    val selectedPoi: PlannerPoi? = null,
    val savedStops: List<SavedStop> = emptyList(),
    val isRoutePending: Boolean = false,
    val route: WalkingRoute? = null,
    val previewRoute: WalkingRoute? = null,
    val searchQuery: String = "",
    val searchResults: List<PlannerPoi> = emptyList(),
    val isSearchLoading: Boolean = false,
    val selectedSearchResult: PlannerPoi? = null,
    val isSaving: Boolean = false,
    val isSelectedPlacesOpen: Boolean = false,
    val initialCameraTarget: GeoPoint? = null
) {
    val canStart: Boolean get() = planName.isNotBlank()
    val isStopLimitReached: Boolean get() = savedStops.size >= MAX_ROUTE_STOPS
    val canGoNext: Boolean get() = selectedPoi != null && !isRoutePending && !isStopLimitReached
    val canFinish: Boolean get() = !isRoutePending && !isSaving && savedStops.size >= MIN_ROUTE_STOPS

    companion object {
        const val MAX_ROUTE_STOPS = 25
        const val MIN_ROUTE_STOPS = 2
    }
}
