package ai.tour.planner.network

import ai.tour.guide.config.AppConfig
import ai.tour.guide.data.appData.AppDataRepository
import ai.tour.planner.domain.PlannerPoi
import android.util.Log
import io.ktor.client.HttpClient
import io.ktor.client.call.body
import io.ktor.client.request.get
import io.ktor.client.request.header
import io.ktor.http.HttpHeaders
import io.ktor.http.isSuccess
import io.ktor.http.path
import kotlinx.coroutines.CancellationException
import kotlinx.serialization.Serializable
import org.koin.core.annotation.Single

@Serializable
data class PlaceResultDto(
    val name: String,
    val lat: Double,
    val lng: Double,
    val description: String? = null
)

@Single
class PlaceSearchClient(
    private val appDataRepository: AppDataRepository,
    private val httpClient: HttpClient = plannerRestHttpClient
) {
    suspend fun search(query: String): List<PlannerPoi> {
        if (query.isBlank()) return emptyList()
        return try {
            val response = httpClient.get {
                url {
                    protocol = AppConfig.HTTPS_CLIENT_PROTOCOL
                    host = AppConfig.HTTPS_CLIENT_HOST
                    path(PATH)
                    parameters.append("q", query.trim())
                }
                appDataRepository.bearerTokenFlow.value?.let { token ->
                    header(HttpHeaders.Authorization, "Bearer $token")
                }
            }
            if (!response.status.isSuccess()) {
                Log.w(TAG, "Place search failed with ${response.status}")
                return emptyList()
            }
            response.body<List<PlaceResultDto>>().map { place ->
                PlannerPoi(
                    key = "search-${place.lat}-${place.lng}",
                    name = place.name,
                    lat = place.lat,
                    lng = place.lng,
                    description = place.description
                )
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Log.w(TAG, "Place search failed: ${e.message}")
            emptyList()
        }
    }

    private companion object {
        const val TAG = "PlaceSearchClient"
        const val PATH = "/search"
    }
}
