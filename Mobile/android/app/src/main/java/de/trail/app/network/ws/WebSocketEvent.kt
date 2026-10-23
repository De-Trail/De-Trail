package de.trail.app.network.ws

import de.trail.app.network.schema.response.NarrationResponseDto
import de.trail.app.network.schema.response.NarrationWordsResponseDto
import de.trail.app.network.schema.response.RoutePOIDto

sealed interface WSEvent {
    data object Connected : WSEvent
    data class Disconnected(val reason: String?) : WSEvent
}

sealed interface ServerEvent {
    data class SessionUpdated(val sessionId: String) : ServerEvent
    data class TourStarted(val sessionId: String) : ServerEvent
    data class NarrationTranscript(val data: NarrationResponseDto) : ServerEvent
    data class NarrationWords(val data: NarrationWordsResponseDto) : ServerEvent
    data class RoutePOIs(val data: RoutePOIDto) : ServerEvent
    data class EndOfStream(val sessionId: String) : ServerEvent
    data class Timeout(val reason: String? = null) : ServerEvent
}
