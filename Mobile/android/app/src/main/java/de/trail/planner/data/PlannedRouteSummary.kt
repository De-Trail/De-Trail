package de.trail.planner.data

data class PlannedRouteSummary(
    val routeId: Int,
    val name: String,
    val createdAt: Long,
    val distanceMeters: Long?,
    val stopsCount: Int,
    val firstStopName: String?,
    val lastStopName: String?
)
