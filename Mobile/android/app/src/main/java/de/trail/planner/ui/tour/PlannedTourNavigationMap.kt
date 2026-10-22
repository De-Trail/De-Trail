package de.trail.planner.ui.tour

import de.trail.app.R
import de.trail.planner.domain.SavedStop
import android.util.Log
import androidx.activity.compose.LocalActivity
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.google.android.gms.maps.CameraUpdateFactory
import com.google.android.gms.maps.model.LatLng
import com.google.android.gms.maps.model.LatLngBounds
import com.google.android.libraries.navigation.ForceNightMode
import com.google.android.libraries.navigation.NavigationApi
import com.google.android.libraries.navigation.NavigationView
import com.google.android.libraries.navigation.Navigator
import com.google.android.libraries.navigation.RoutingOptions
import com.google.android.libraries.navigation.TermsAndConditionsCheckOption
import com.google.android.libraries.navigation.Waypoint

@Composable
fun PlannedTourNavigationMap(
    stops: List<SavedStop>,
    currentStopIndex: Int,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val activity = LocalActivity.current
    val navigationView = remember { NavigationView(context).apply { onCreate(null) } }
    var navigator by remember { mutableStateOf<Navigator?>(null) }
    var errorCode by remember { mutableStateOf<Int?>(null) }

    NavigationViewLifecycle(navigationView)

    val isDarkTheme = MaterialTheme.colorScheme.background.luminance() < 0.5f
    LaunchedEffect(isDarkTheme) {
        navigationView.setForceNightMode(if (isDarkTheme) ForceNightMode.FORCE_NIGHT else ForceNightMode.FORCE_DAY)
    }

    LaunchedEffect(activity) {
        if (activity == null) return@LaunchedEffect
        NavigationApi.getNavigator(
            activity,
            object : NavigationApi.NavigatorListener {
                override fun onNavigatorReady(ready: Navigator) {
                    navigator = ready
                }

                override fun onError(code: Int) {
                    Log.w(TAG, "Navigator unavailable, error code $code")
                    errorCode = code
                }
            },
            TermsAndConditionsCheckOption.ENABLED
        )
    }

    var droppedStops by remember { mutableIntStateOf(-1) }

    LaunchedEffect(navigator, stops) {
        val nav = navigator ?: return@LaunchedEffect
        val firstDestination = destinationStartIndex(currentStopIndex)
        val remaining = stops.drop(firstDestination)
        if (remaining.isEmpty()) return@LaunchedEffect
        droppedStops = firstDestination
        nav.setDestinations(
            remaining.map { it.toWaypoint() },
            RoutingOptions().travelMode(RoutingOptions.TravelMode.WALKING)
        ).setOnResultListener { status ->
            Log.i(TAG, "Walking route status: $status")
            if (status == Navigator.RouteStatus.OK) fitStops(navigationView, stops)
        }
    }

    LaunchedEffect(navigator, currentStopIndex) {
        val nav = navigator ?: return@LaunchedEffect
        if (droppedStops < 0) return@LaunchedEffect
        val target = destinationStartIndex(currentStopIndex)
        if (target >= stops.size) {
            nav.clearDestinations()
            droppedStops = target
            return@LaunchedEffect
        }
        while (droppedStops < target) {
            nav.continueToNextDestination()
            droppedStops++
        }
    }

    DisposableEffect(navigator) {
        val nav = navigator
        onDispose { nav?.clearDestinations() }
    }

    Box(modifier = modifier) {
        AndroidView(factory = { navigationView }, modifier = Modifier.fillMaxSize())
        errorCode?.let { code ->
            Text(
                text = stringResource(navigatorErrorText(code)),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.error,
                textAlign = TextAlign.Center,
                modifier = Modifier
                    .align(Alignment.Center)
                    .padding(24.dp)
            )
        }
    }
}

internal fun destinationStartIndex(currentStopIndex: Int): Int =
    if (currentStopIndex <= 0) 0 else currentStopIndex + 1

private fun fitStops(navigationView: NavigationView, stops: List<SavedStop>) {
    if (stops.isEmpty()) return
    navigationView.getMapAsync { map ->
        navigationView.post {
            val update = if (stops.size == 1) {
                CameraUpdateFactory.newLatLngZoom(
                    LatLng(stops[0].lat, stops[0].lng),
                    SINGLE_STOP_ZOOM
                )
            } else {
                val bounds = LatLngBounds.builder().apply {
                    stops.forEach { include(LatLng(it.lat, it.lng)) }
                }.build()
                CameraUpdateFactory.newLatLngBounds(bounds, BOUNDS_PADDING_PX)
            }
            map.moveCamera(update)
        }
    }
}

private fun SavedStop.toWaypoint(): Waypoint =
    Waypoint.builder().setLatLng(lat, lng).setTitle(name).build()

private fun navigatorErrorText(code: Int): Int = when (code) {
    NavigationApi.ErrorCode.TERMS_NOT_ACCEPTED -> R.string.planned_tour_navigation_terms_declined
    NavigationApi.ErrorCode.LOCATION_PERMISSION_MISSING -> R.string.planned_tour_navigation_location_missing
    else -> R.string.planned_tour_navigation_unavailable
}

@Composable
private fun NavigationViewLifecycle(navigationView: NavigationView) {
    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner, navigationView) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START -> navigationView.onStart()
                Lifecycle.Event.ON_RESUME -> navigationView.onResume()
                Lifecycle.Event.ON_PAUSE -> navigationView.onPause()
                Lifecycle.Event.ON_STOP -> navigationView.onStop()
                else -> Unit
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            val state = lifecycleOwner.lifecycle.currentState
            if (state.isAtLeast(Lifecycle.State.RESUMED)) navigationView.onPause()
            if (state.isAtLeast(Lifecycle.State.STARTED)) navigationView.onStop()
            navigationView.onDestroy()
        }
    }
}

private const val TAG = "PlannedTourNavigation"
private const val SINGLE_STOP_ZOOM = 16f
private const val BOUNDS_PADDING_PX = 160
