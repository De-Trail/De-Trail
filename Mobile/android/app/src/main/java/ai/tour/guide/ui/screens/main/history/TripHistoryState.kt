package ai.tour.guide.ui.screens.main.history

data class TripHistoryItem(
    val sessionId: Int,
    val title: String?,
    val dateText: String,
    val distanceText: String,
    val durationText: String,
    val stopsCount: Int
)

data class TripHistoryState(
    val isLoading: Boolean = true,
    val explorationsCount: Int = 0,
    val totalDistanceText: String = "-",
    val totalDurationText: String = "-",
    val totalAttractionsText: String = "-",
    val trips: List<TripHistoryItem> = emptyList()
)
