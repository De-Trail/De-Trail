package ai.tour.guide.ui.screens.main.history

import ai.tour.guide.data.room.AppDatabase
import ai.tour.guide.ui.sharedFragments.tourSummary.TourRouteSummaryState
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import org.koin.core.annotation.InjectedParam
import org.koin.core.annotation.KoinViewModel

@KoinViewModel
class TripHistorySummaryViewModel(
    @InjectedParam sessionId: Int,
    appDatabase: AppDatabase
) : ViewModel() {

    val stateFlow: StateFlow<TourRouteSummaryState> = combine(
        appDatabase.routeSessionDao().getSessionByIdFlow(sessionId),
        appDatabase.routePosHistoryDao().getHistoryForSession(sessionId),
        appDatabase.routeStopDao().getStopMarkersForSession(sessionId)
    ) { session, history, stops ->
        if (session == null) {
            return@combine TourRouteSummaryState()
        }
        TourRouteSummaryState(
            durationText = formatDuration(
                tripDurationMinutes(session.createdAt, session.endedAt, history)
            ),
            distanceText = formatDistance(history.totalDistanceKm()),
            attractionsCountText = stops.size.toString(),
            visitedPlaces = stops
        )
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), TourRouteSummaryState())
}
