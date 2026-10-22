package de.trail.planner.ui.list

data class PlannedRouteItem(
    val routeId: Int,
    val name: String,
    val dateText: String,
    val stopsCount: Int,
    val distanceText: String?,
    val firstStopName: String?,
    val lastStopName: String?
)

data class PlannedRoutesState(
    val isLoading: Boolean = true,
    val routes: List<PlannedRouteItem> = emptyList()
)
