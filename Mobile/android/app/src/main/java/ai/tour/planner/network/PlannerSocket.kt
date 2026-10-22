package ai.tour.planner.network

import ai.tour.guide.config.AppConfig
import ai.tour.guide.data.appData.AppDataRepository
import ai.tour.guide.network.rest.ApiClient
import android.util.Log
import io.ktor.client.HttpClient
import io.ktor.client.plugins.websocket.DefaultClientWebSocketSession
import io.ktor.client.plugins.websocket.webSocket
import io.ktor.http.URLProtocol
import io.ktor.http.path
import io.ktor.websocket.Frame
import io.ktor.websocket.close
import io.ktor.websocket.readText
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.decodeFromJsonElement
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import org.koin.core.annotation.Factory

@Factory
class PlannerSocket(
    private val apiClient: ApiClient,
    private val appDataRepository: AppDataRepository,
    private val httpClient: HttpClient = plannerSocketHttpClient
) {
    private val _events = MutableSharedFlow<PlannerSocketEvent>(extraBufferCapacity = 64)
    val events: SharedFlow<PlannerSocketEvent> = _events.asSharedFlow()

    private var connectionJob: Job? = null
    private var session: DefaultClientWebSocketSession? = null

    val isConnected: Boolean
        get() = session != null

    fun open(scope: CoroutineScope) {
        if (connectionJob?.isActive == true) return
        connectionJob = scope.launch {
            apiClient.fetchBearerTokenIfNeeded()
            val token = appDataRepository.bearerTokenFlow.value
            if (token == null) {
                Log.w(TAG, "No bearer token, cannot open planner session")
                _events.emit(PlannerSocketEvent.Error)
                return@launch
            }
            try {
                httpClient.webSocket(request = {
                    url {
                        protocol = URLProtocol.WS
                        host = AppConfig.HTTPS_CLIENT_HOST
                        path(PATH)
                    }
                }) {
                    session = this
                    sendJson(buildJsonObject { put("token", token) }.toString())
                    for (frame in incoming) {
                        if (frame is Frame.Text) {
                            handleMessage(frame.readText())
                        }
                    }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.w(TAG, "Planner socket failed: ${e.message}")
                _events.emit(PlannerSocketEvent.Error)
            } finally {
                session = null
                _events.tryEmit(PlannerSocketEvent.Closed)
            }
        }
    }

    suspend fun sendPlanningLocation(lat: Double, lng: Double): Boolean {
        val activeSession = session ?: return false
        activeSession.sendJson(
            buildJsonObject {
                put("type", START_PLANNING)
                put("lat", lat)
                put("lng", lng)
            }.toString()
        )
        return true
    }

    fun close() {
        connectionJob?.cancel()
        connectionJob = null
        session = null
    }

    private suspend fun DefaultClientWebSocketSession.handleMessage(text: String) {
        val message = try {
            plannerJson.parseToJsonElement(text).jsonObject
        } catch (e: Exception) {
            Log.w(TAG, "Ignoring malformed planner message: ${e.message}")
            return
        }
        val type = message["type"]?.jsonPrimitive?.content
        val detail = message["detail"]?.jsonPrimitive?.content
        when {
            type == SESSION_START -> sendJson(buildJsonObject {
                put(
                    "type",
                    START_PLANNING
                )
            }.toString())

            type == PLANNING_STARTED -> _events.emit(PlannerSocketEvent.Ready)
            type == POIS -> {
                val pois = plannerJson.decodeFromJsonElement<PlannerPoisMessage>(message)
                _events.emit(PlannerSocketEvent.Pois(pois.data.map { it.toPlannerPoi(pois.narrationId) }))
            }

            detail == TIMEOUT -> close()
        }
    }

    private suspend fun DefaultClientWebSocketSession.sendJson(json: String) {
        send(Frame.Text(json))
    }

    private companion object {
        const val TAG = "PlannerSocket"
        const val PATH = "/route/ws"
        const val SESSION_START = "session_start"
        const val START_PLANNING = "start_planning"
        const val PLANNING_STARTED = "planning_started"
        const val POIS = "pois"
        const val TIMEOUT = "timeout"
    }
}
