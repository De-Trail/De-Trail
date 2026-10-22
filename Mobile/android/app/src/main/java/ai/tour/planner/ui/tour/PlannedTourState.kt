package ai.tour.planner.ui.tour

import ai.tour.planner.domain.SavedStop

data class PlannedTourState(
    val isLoading: Boolean = true,
    val routeName: String = "",
    val stops: List<SavedStop> = emptyList(),
    val currentStopIndex: Int = 0,
    val isFinished: Boolean = false
) {
    val currentStop: SavedStop? get() = stops.getOrNull(currentStopIndex)
    val nextStop: SavedStop? get() = stops.getOrNull(currentStopIndex + 1)
}
