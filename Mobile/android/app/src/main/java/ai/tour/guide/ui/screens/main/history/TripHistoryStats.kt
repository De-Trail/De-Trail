package ai.tour.guide.ui.screens.main.history

import ai.tour.guide.data.room.entity.RoutePositionHistory
import android.location.Location

internal fun List<RoutePositionHistory>.totalDistanceKm(): Double {
    if (size < 2) return 0.0
    val results = FloatArray(1)
    var totalMeters = 0.0
    for (i in 0 until size - 1) {
        Location.distanceBetween(
            this[i].lat, this[i].lng,
            this[i + 1].lat, this[i + 1].lng,
            results
        )
        totalMeters += results[0]
    }
    return totalMeters / 1000.0
}

internal fun tripDurationMinutes(
    createdAt: Long,
    endedAt: Long?,
    history: List<RoutePositionHistory>
): Long {
    val endTime = endedAt ?: history.lastOrNull()?.createdAt ?: createdAt
    return ((endTime - createdAt) / 60_000).coerceAtLeast(0)
}

internal fun formatDistance(km: Double): String = "%.1f km".format(km)

internal fun formatDuration(minutes: Long): String {
    val hours = minutes / 60
    val mins = minutes % 60
    return if (hours > 0) "${hours}h ${mins}m" else "${mins}m"
}
