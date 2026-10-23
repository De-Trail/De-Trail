package de.trail.planner.network

import kotlinx.serialization.Serializable

@Serializable
data class ComputeRoutesRequest(
    val origin: RoutesWaypoint,
    val destination: RoutesWaypoint,
    val intermediates: List<RoutesWaypoint> = emptyList(),
    val travelMode: String = "WALK"
)

@Serializable
data class RoutesWaypoint(val location: RoutesLocation)

@Serializable
data class RoutesLocation(val latLng: RoutesLatLng)

@Serializable
data class RoutesLatLng(val latitude: Double, val longitude: Double)

@Serializable
data class ComputeRoutesResponse(val routes: List<RoutesRoute> = emptyList())

@Serializable
data class RoutesRoute(
    val distanceMeters: Long? = null,
    val polyline: RoutesPolyline? = null
)

@Serializable
data class RoutesPolyline(val encodedPolyline: String? = null)
