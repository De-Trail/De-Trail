package de.trail.planner.ui.list

import de.trail.planner.data.PlannedRouteRepository
import de.trail.planner.data.PlannedRouteSummary
import de.trail.planner.ui.components.formatPlannerDistance
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import org.koin.core.annotation.KoinViewModel
import java.text.DateFormat
import java.util.Date

@KoinViewModel
class PlannedRoutesViewModel(
    repository: PlannedRouteRepository
) : ViewModel() {

    val stateFlow: StateFlow<PlannedRoutesState> = repository.routeSummaries
        .map { summaries ->
            val dateFormat = DateFormat.getDateInstance(DateFormat.MEDIUM)
            PlannedRoutesState(
                isLoading = false,
                routes = summaries.map { it.toItem(dateFormat) }
            )
        }
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), PlannedRoutesState())

    private fun PlannedRouteSummary.toItem(dateFormat: DateFormat) = PlannedRouteItem(
        routeId = routeId,
        name = name,
        dateText = dateFormat.format(Date(createdAt)),
        stopsCount = stopsCount,
        distanceText = distanceMeters?.let { formatPlannerDistance(it) },
        firstStopName = firstStopName,
        lastStopName = lastStopName
    )
}
