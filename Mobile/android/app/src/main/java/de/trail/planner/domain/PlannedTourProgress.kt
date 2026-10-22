package de.trail.planner.domain

import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

const val STOP_ARRIVAL_RADIUS_METERS = 50.0

fun resolveReachedStopIndex(
    stops: List<GeoPoint>,
    positions: List<GeoPoint>,
    previous: Int,
    radiusMeters: Double = STOP_ARRIVAL_RADIUS_METERS
): Int {
    if (stops.isEmpty()) return 0
    val reached = stops.indices.lastOrNull { index ->
        positions.any { distanceMeters(it, stops[index]) <= radiusMeters }
    } ?: 0
    return maxOf(reached, previous).coerceAtMost(stops.lastIndex)
}

internal fun distanceMeters(a: GeoPoint, b: GeoPoint): Double {
    val lat1 = Math.toRadians(a.lat)
    val lat2 = Math.toRadians(b.lat)
    val dLat = lat2 - lat1
    val dLng = Math.toRadians(b.lng - a.lng)
    val h = sin(dLat / 2).pow(2) + cos(lat1) * cos(lat2) * sin(dLng / 2).pow(2)
    return 2 * EARTH_RADIUS_METERS * asin(sqrt(h))
}

private const val EARTH_RADIUS_METERS = 6_371_000.0
