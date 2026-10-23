package de.trail.app.ui.sharedFragments.tourSummary

import de.trail.app.data.route.RouteStopDto


data class TourRouteSummaryState(
    val durationText: String = "-",
    val distanceText: String = "-",
    val attractionsCountText: String = "-",
    val visitedPlaces: List<RouteStopDto> = emptyList(),
    val activeStopId: Int? = null,
    val activePlaybackProgress: Float = 0f
)