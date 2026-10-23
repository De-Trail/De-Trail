package de.trail.app.data.route

data class RouteStopDto(
    val stopId: Int,
    val title: String?,
    val snippet: String?,
    val latitude: Double?,
    val longitude: Double?
)