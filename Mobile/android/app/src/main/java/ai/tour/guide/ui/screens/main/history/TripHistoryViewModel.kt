package ai.tour.guide.ui.screens.main.history

import ai.tour.guide.data.room.AppDatabase
import ai.tour.guide.data.room.entity.RoutePositionHistory
import ai.tour.guide.data.route.RouteSessionHistoryDto
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import org.koin.core.annotation.KoinViewModel
import java.text.DateFormat
import java.util.Date

@KoinViewModel
class TripHistoryViewModel(
    appDatabase: AppDatabase
) : ViewModel() {

    val stateFlow: StateFlow<TripHistoryState> = combine(
        appDatabase.routeSessionDao().getSessionHistoryFlow(),
        appDatabase.routePosHistoryDao().getAllHistory()
    ) { sessions, history ->
        buildState(sessions, history.groupBy { it.sessionId })
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), TripHistoryState())

    private fun buildState(
        sessions: List<RouteSessionHistoryDto>,
        historyBySession: Map<Int?, List<RoutePositionHistory>>
    ): TripHistoryState {
        val dateFormat = DateFormat.getDateInstance(DateFormat.MEDIUM)
        var totalDistanceKm = 0.0
        var totalDurationMin = 0L

        val trips = sessions.map { session ->
            val history = historyBySession[session.sessionId].orEmpty()
            val distanceKm = history.totalDistanceKm()
            val durationMin = tripDurationMinutes(session.createdAt, session.endedAt, history)
            totalDistanceKm += distanceKm
            totalDurationMin += durationMin

            TripHistoryItem(
                sessionId = session.sessionId,
                title = session.firstStopTitle,
                dateText = dateFormat.format(Date(session.createdAt)),
                distanceText = formatDistance(distanceKm),
                durationText = formatDuration(durationMin),
                stopsCount = session.stopsCount
            )
        }

        return TripHistoryState(
            isLoading = false,
            explorationsCount = sessions.size,
            totalDistanceText = formatDistance(totalDistanceKm),
            totalDurationText = formatDuration(totalDurationMin),
            totalAttractionsText = sessions.sumOf { it.stopsCount }.toString(),
            trips = trips
        )
    }
}
