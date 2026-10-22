package de.trail.app.data.route

data class RouteSessionHistoryDto(
    val sessionId: Int,
    val createdAt: Long,
    val endedAt: Long?,
    val stopsCount: Int,
    val firstStopTitle: String?
)
