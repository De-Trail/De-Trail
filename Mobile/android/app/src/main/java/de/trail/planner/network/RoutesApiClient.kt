package de.trail.planner.network

import de.trail.planner.domain.GeoPoint
import de.trail.planner.domain.WalkingRoute
import android.util.Log
import com.google.maps.android.PolyUtil
import io.ktor.client.HttpClient
import io.ktor.client.call.body
import io.ktor.client.request.header
import io.ktor.client.request.post
import io.ktor.client.request.setBody
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.contentType
import io.ktor.http.isSuccess
import kotlinx.coroutines.CancellationException
import org.koin.core.annotation.Single

@Single
class RoutesApiClient(
    private val keyProvider: MapsApiKeyProvider,
    private val httpClient: HttpClient = plannerRestHttpClient
) {
    suspend fun computeWalkingRoute(stops: List<GeoPoint>): WalkingRoute? {
        if (stops.size < 2) return null
        return try {
            val response = httpClient.post(COMPUTE_ROUTES_URL) {
                contentType(ContentType.Application.Json)
                header(HEADER_API_KEY, keyProvider.apiKey)
                header(HEADER_FIELD_MASK, FIELD_MASK)
                header(HEADER_ANDROID_PACKAGE, keyProvider.androidPackage)
                keyProvider.androidCertSha1?.let { header(HEADER_ANDROID_CERT, it) }
                setBody(stops.toComputeRoutesRequest())
            }
            if (!response.status.isSuccess()) {
                Log.w(TAG, "Routes API request failed: ${response.status} ${response.bodyAsText()}")
                return null
            }
            val route = response.body<ComputeRoutesResponse>().routes.firstOrNull() ?: return null
            WalkingRoute(
                distanceMeters = route.distanceMeters,
                path = route.polyline?.encodedPolyline
                    ?.let { encoded ->
                        PolyUtil.decode(encoded).map { GeoPoint(it.latitude, it.longitude) }
                    }
                    .orEmpty()
            )
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Log.w(TAG, "Routes API request failed: ${e.message}")
            null
        }
    }

    private fun List<GeoPoint>.toComputeRoutesRequest() = ComputeRoutesRequest(
        origin = first().toWaypoint(),
        destination = last().toWaypoint(),
        intermediates = subList(1, size - 1).map { it.toWaypoint() }
    )

    private fun GeoPoint.toWaypoint() = RoutesWaypoint(RoutesLocation(RoutesLatLng(lat, lng)))

    companion object {
        private const val TAG = "RoutesApiClient"
        const val COMPUTE_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
        const val FIELD_MASK = "routes.distanceMeters,routes.polyline.encodedPolyline"
        const val HEADER_API_KEY = "X-Goog-Api-Key"
        const val HEADER_FIELD_MASK = "X-Goog-FieldMask"
        const val HEADER_ANDROID_PACKAGE = "X-Android-Package"
        const val HEADER_ANDROID_CERT = "X-Android-Cert"
    }
}
