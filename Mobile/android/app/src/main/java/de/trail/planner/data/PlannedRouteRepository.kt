package de.trail.planner.data

import de.trail.planner.domain.SavedStop
import android.content.Context
import kotlinx.coroutines.flow.Flow
import org.koin.core.annotation.Single

@Single
class PlannedRouteRepository(context: Context) {
    private val dao by lazy { PlannerDatabase.create(context).plannedRouteDao() }

    val routeSummaries: Flow<List<PlannedRouteSummary>>
        get() = dao.getRouteSummaries()

    suspend fun getRouteWithStops(routeId: Int): Pair<PlannedRouteEntity, List<SavedStop>>? {
        val route = dao.getRoute(routeId) ?: return null
        val stops = dao.getStopsForRoute(routeId).map {
            SavedStop(name = it.name, lat = it.lat, lng = it.lng, description = it.description)
        }
        return route to stops
    }

    suspend fun savePlan(name: String, stops: List<SavedStop>, distanceMeters: Long?): Long =
        dao.insertRouteWithStops(
            route = PlannedRouteEntity(name = name.trim(), distanceMeters = distanceMeters),
            stops = stops.mapIndexed { index, stop ->
                PlannedRouteStopEntity(
                    position = index,
                    name = stop.name,
                    lat = stop.lat,
                    lng = stop.lng,
                    description = stop.description
                )
            }
        )
}
