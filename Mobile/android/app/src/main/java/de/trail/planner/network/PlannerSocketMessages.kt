package de.trail.planner.network

import de.trail.planner.domain.PlannerPoi
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class PlannerPoisMessage(
    @SerialName("narration_id")
    val narrationId: String? = null,
    val data: List<PlannerPoiDto> = emptyList()
)

@Serializable
data class PlannerPoiDto(
    val name: String,
    val lat: Double,
    val lng: Double,
    val photos: List<String> = emptyList(),
    val desc: String? = null
)

fun PlannerPoiDto.toPlannerPoi(narrationId: String?) = PlannerPoi(
    key = narrationId.orEmpty() + name,
    name = name,
    lat = lat,
    lng = lng,
    photos = photos,
    description = desc
)

sealed interface PlannerSocketEvent {
    data object Ready : PlannerSocketEvent
    data class Pois(val pois: List<PlannerPoi>) : PlannerSocketEvent
    data object Error : PlannerSocketEvent
    data object Closed : PlannerSocketEvent
}
