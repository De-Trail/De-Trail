package de.trail.planner.network

import io.ktor.client.HttpClient
import io.ktor.client.engine.okhttp.OkHttp
import io.ktor.client.plugins.contentnegotiation.ContentNegotiation
import io.ktor.client.plugins.websocket.WebSockets
import io.ktor.serialization.kotlinx.json.json
import kotlinx.serialization.json.Json

internal val plannerJson = Json {
    ignoreUnknownKeys = true
    encodeDefaults = true
    explicitNulls = false
}

internal val plannerRestHttpClient by lazy {
    HttpClient(OkHttp) {
        install(ContentNegotiation) { json(plannerJson) }
    }
}

internal val plannerSocketHttpClient by lazy {
    HttpClient(OkHttp) {
        install(WebSockets)
    }
}
