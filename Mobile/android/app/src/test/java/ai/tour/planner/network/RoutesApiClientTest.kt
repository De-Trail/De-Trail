package ai.tour.planner.network

import ai.tour.planner.domain.GeoPoint
import android.app.Application
import io.ktor.client.HttpClient
import io.ktor.client.engine.mock.MockEngine
import io.ktor.client.engine.mock.respond
import io.ktor.client.plugins.contentnegotiation.ContentNegotiation
import io.ktor.client.request.HttpRequestData
import io.ktor.http.ContentType
import io.ktor.http.HttpHeaders
import io.ktor.http.HttpStatusCode
import io.ktor.http.content.TextContent
import io.ktor.http.headersOf
import io.ktor.serialization.kotlinx.json.json
import io.mockk.every
import io.mockk.mockk
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = Application::class)
class RoutesApiClientTest {

    private val stops =
        listOf(GeoPoint(38.5, -120.2), GeoPoint(40.7, -120.95), GeoPoint(43.252, -126.453))

    private fun keyProvider(key: String) = mockk<MapsApiKeyProvider> {
        every { apiKey } returns key
        every { androidPackage } returns "ai.tour.guide.dev"
        every { androidCertSha1 } returns "ABCDEF"
    }

    private fun client(
        key: String = "test-key",
        status: HttpStatusCode = HttpStatusCode.OK,
        body: String = """{"routes":[{"distanceMeters":1234,"polyline":{"encodedPolyline":"_p~iF~ps|U_ulLnnqC_mqNvxq`@"}}]}""",
        onRequest: (HttpRequestData) -> Unit = {}
    ): RoutesApiClient {
        val engine = MockEngine { request ->
            onRequest(request)
            respond(
                body,
                status,
                headersOf(HttpHeaders.ContentType, ContentType.Application.Json.toString())
            )
        }
        val httpClient = HttpClient(engine) {
            install(ContentNegotiation) { json(plannerJson) }
        }
        return RoutesApiClient(keyProvider(key), httpClient)
    }

    @Test
    fun `sends a walking computeRoutes request with intermediates and required headers`() =
        runTest {
            var captured: HttpRequestData? = null
            client(onRequest = { captured = it }).computeWalkingRoute(stops)

            val request = captured!!
            assertEquals(RoutesApiClient.COMPUTE_ROUTES_URL, request.url.toString())
            assertEquals("test-key", request.headers[RoutesApiClient.HEADER_API_KEY])
            assertEquals(
                RoutesApiClient.FIELD_MASK,
                request.headers[RoutesApiClient.HEADER_FIELD_MASK]
            )
            assertEquals(
                "ai.tour.guide.dev",
                request.headers[RoutesApiClient.HEADER_ANDROID_PACKAGE]
            )
            assertEquals("ABCDEF", request.headers[RoutesApiClient.HEADER_ANDROID_CERT])

            val body = Json.parseToJsonElement((request.body as TextContent).text).jsonObject
            assertEquals("WALK", body["travelMode"]!!.jsonPrimitive.content)
            assertEquals(
                38.5,
                body["origin"]!!.jsonObject["location"]!!.jsonObject["latLng"]!!.jsonObject["latitude"]!!.jsonPrimitive.double,
                0.0
            )
            assertEquals(
                -126.453,
                body["destination"]!!.jsonObject["location"]!!.jsonObject["latLng"]!!.jsonObject["longitude"]!!.jsonPrimitive.double,
                0.0
            )
            assertEquals(1, body["intermediates"]!!.jsonArray.size)
        }

    @Test
    fun `parses distance and decodes the polyline`() = runTest {
        val route = client().computeWalkingRoute(stops)!!
        assertEquals(1234L, route.distanceMeters)
        assertEquals(3, route.path.size)
        assertEquals(38.5, route.path[0].lat, 1e-5)
        assertEquals(-120.2, route.path[0].lng, 1e-5)
        assertEquals(43.252, route.path[2].lat, 1e-5)
    }

    @Test
    fun `http error returns null`() = runTest {
        assertNull(
            client(
                status = HttpStatusCode.Forbidden,
                body = """{"error":{}}"""
            ).computeWalkingRoute(stops)
        )
    }

    @Test
    fun `fewer than two stops returns null`() = runTest {
        assertNull(client().computeWalkingRoute(stops.take(1)))
    }
}
