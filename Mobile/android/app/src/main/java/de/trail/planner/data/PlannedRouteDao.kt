package de.trail.planner.data

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.Query
import androidx.room.Transaction
import kotlinx.coroutines.flow.Flow

@Dao
interface PlannedRouteDao {
    @Insert
    suspend fun insertRoute(route: PlannedRouteEntity): Long

    @Insert
    suspend fun insertStops(stops: List<PlannedRouteStopEntity>)

    @Transaction
    suspend fun insertRouteWithStops(
        route: PlannedRouteEntity,
        stops: List<PlannedRouteStopEntity>
    ): Long {
        val routeId = insertRoute(route)
        insertStops(stops.map { it.copy(routeId = routeId.toInt()) })
        return routeId
    }

    @Query("SELECT * FROM planned_routes ORDER BY created_at DESC")
    fun getAllRoutes(): Flow<List<PlannedRouteEntity>>

    @Query(
        """
        SELECT
            r.id AS routeId,
            r.name AS name,
            r.created_at AS createdAt,
            r.distance_m AS distanceMeters,
            (SELECT COUNT(*) FROM planned_route_stops WHERE route_id = r.id) AS stopsCount,
            (SELECT name FROM planned_route_stops WHERE route_id = r.id ORDER BY position ASC LIMIT 1) AS firstStopName,
            (SELECT name FROM planned_route_stops WHERE route_id = r.id ORDER BY position DESC LIMIT 1) AS lastStopName
        FROM planned_routes r
        ORDER BY r.created_at DESC, r.id DESC
        """
    )
    fun getRouteSummaries(): Flow<List<PlannedRouteSummary>>

    @Query("SELECT * FROM planned_routes WHERE id = :routeId")
    suspend fun getRoute(routeId: Int): PlannedRouteEntity?

    @Query("SELECT * FROM planned_route_stops WHERE route_id = :routeId ORDER BY position ASC")
    suspend fun getStopsForRoute(routeId: Int): List<PlannedRouteStopEntity>
}
