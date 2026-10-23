package de.trail.planner.domain

data class GeoPoint(val lat: Double, val lng: Double)

data class PlannerPoi(
    val key: String,
    val name: String,
    val lat: Double,
    val lng: Double,
    val photos: List<String> = emptyList(),
    val description: String? = null
)

data class SavedStop(
    val name: String,
    val lat: Double,
    val lng: Double,
    val description: String?
)

data class WalkingRoute(
    val distanceMeters: Long?,
    val path: List<GeoPoint>
)

enum class PlannerSessionStatus { IDLE, CONNECTING, READY, ERROR }

enum class PlannerStep {
    NAME, PICK, SEARCH;

    companion object {
        val numbered: List<PlannerStep> = listOf(NAME, PICK)
    }
}

fun PlannerPoi.toSavedStop() =
    SavedStop(name = name, lat = lat, lng = lng, description = description)

fun GeoPoint.toCustomPoi(name: String) = PlannerPoi(
    key = "custom-$lat-$lng",
    name = name,
    lat = lat,
    lng = lng
)
