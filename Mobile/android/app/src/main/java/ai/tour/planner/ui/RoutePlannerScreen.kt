package ai.tour.planner.ui

import ai.tour.guide.R
import ai.tour.planner.domain.GeoPoint
import ai.tour.planner.domain.PlannerSessionStatus
import ai.tour.planner.domain.RoutePlannerState
import ai.tour.planner.ui.components.PlannerBottomSheet
import ai.tour.planner.ui.components.PlannerSheetValue
import ai.tour.planner.ui.components.PlanningWizard
import ai.tour.planner.ui.components.PlanningWizardActions
import ai.tour.planner.ui.components.SelectedPlacesAction
import ai.tour.planner.ui.components.SelectedPlacesSheet
import android.widget.Toast
import androidx.activity.compose.LocalActivity
import androidx.compose.animation.core.MutableTransitionState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LifecycleStartEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.google.android.gms.maps.CameraUpdateFactory
import com.google.android.gms.maps.model.BitmapDescriptorFactory
import com.google.android.gms.maps.model.CameraPosition
import com.google.android.gms.maps.model.Dash
import com.google.android.gms.maps.model.Gap
import com.google.android.gms.maps.model.LatLng
import com.google.maps.android.compose.CameraPositionState
import com.google.maps.android.compose.GoogleMap
import com.google.maps.android.compose.MapUiSettings
import com.google.maps.android.compose.Marker
import com.google.maps.android.compose.Polyline
import com.google.maps.android.compose.rememberCameraPositionState
import com.google.maps.android.compose.rememberUpdatedMarkerState
import org.koin.compose.viewmodel.koinViewModel

private object PlannerMapConfig {
    val FallbackLocation = LatLng(0.0, 0.0)
    const val FallbackZoom = 2f
    const val LocationZoom = 14f
    const val PathWidth = 12f
    val PreviewPattern = listOf(Dash(24f), Gap(16f))
    const val SheetHeightFraction = 0.6f
    const val SheetHeightFractionWithKeyboard = 0.85f
    const val SheetExpandedFraction = 0.9f
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun RoutePlannerScreen(
    modifier: Modifier = Modifier,
    onPlanSaved: () -> Unit = {},
    viewModel: RoutePlannerViewModel = koinViewModel()
) {
    val state by viewModel.stateFlow.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val activity = LocalActivity.current

    LifecycleStartEffect(Unit) {
        viewModel.onScreenStarted()
        onStopOrDispose { }
    }

    DisposableEffect(Unit) {
        onDispose {
            if (activity?.isChangingConfigurations != true) {
                viewModel.onScreenDisposed()
            }
        }
    }

    val currentOnPlanSaved by rememberUpdatedState(onPlanSaved)
    LaunchedEffect(Unit) {
        viewModel.events.collect { event ->
            when (event) {
                RoutePlannerEvent.PlanSaved -> {
                    Toast.makeText(context, R.string.route_planner_saved, Toast.LENGTH_SHORT).show()
                    currentOnPlanSaved()
                }

                RoutePlannerEvent.PlanSaveFailed ->
                    Toast.makeText(context, R.string.route_planner_save_failed, Toast.LENGTH_SHORT).show()
            }
        }
    }

    val actions = remember(viewModel) {
        PlanningWizardActions(
            onNameChange = viewModel::onNameChanged,
            onStart = viewModel::onStartPlanning,
            onPoiSelect = viewModel::onPoiSelected,
            onNext = viewModel::onNext,
            onFinish = viewModel::onFinish,
            onRetryConnection = viewModel::onRetryConnection,
            onOpenSearch = viewModel::onOpenSearch,
            onCloseSearch = viewModel::onCloseSearch,
            onSearchQueryChange = viewModel::onSearchQueryChanged,
            onSearchResultSelect = viewModel::onSearchResultSelected,
            onConfirmSearchResult = viewModel::onConfirmSearchResult
        )
    }

    var sheetValue by rememberSaveable { mutableStateOf(PlannerSheetValue.PARTIAL) }
    val bodyVisibleState = remember { MutableTransitionState(sheetValue != PlannerSheetValue.COLLAPSED) }
    bodyVisibleState.targetState = sheetValue != PlannerSheetValue.COLLAPSED

    BoxWithConstraints(
        modifier = modifier
            .fillMaxSize()
            .imePadding()
            .testTag("route_planner_screen")
    ) {
        val sheetModifier = when (sheetValue) {
            PlannerSheetValue.EXPANDED -> Modifier.height(maxHeight * PlannerMapConfig.SheetExpandedFraction)
            PlannerSheetValue.PARTIAL, PlannerSheetValue.COLLAPSED -> Modifier.heightIn(
                max = maxHeight * if (WindowInsets.isImeVisible) {
                    PlannerMapConfig.SheetHeightFractionWithKeyboard
                } else {
                    PlannerMapConfig.SheetHeightFraction
                }
            )
        }

        Column(modifier = Modifier.fillMaxSize()) {
            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth()
            ) {
                PlannerMap(
                    state = state,
                    onMapClick = viewModel::onMapClick,
                    onMarkerClick = viewModel::onMarkerClick
                )
            }

            PlannerBottomSheet(
                value = sheetValue,
                onValueChange = { sheetValue = it },
                contentModifier = sheetModifier,
                animateSize = bodyVisibleState.isIdle
            ) {
                PlanningWizard(
                    state = state,
                    actions = actions,
                    bodyVisibleState = bodyVisibleState,
                    fillHeight = sheetValue == PlannerSheetValue.EXPANDED
                )
            }
        }
    }

    if (state.isSelectedPlacesOpen) {
        SelectedPlacesSheet(
            stops = state.savedStops,
            distanceMeters = state.route?.distanceMeters,
            onRemove = viewModel::onRemoveStop,
            onDismiss = viewModel::onHideSelectedPlaces
        )
    }
}

@Composable
fun RoutePlannerTopBarActions(viewModel: RoutePlannerViewModel = koinViewModel()) {
    val state by viewModel.stateFlow.collectAsStateWithLifecycle()
    if (state.sessionStatus == PlannerSessionStatus.READY) {
        SelectedPlacesAction(
            count = state.savedStops.size,
            onClick = viewModel::onShowSelectedPlaces
        )
    }
}

@Composable
private fun PlannerMap(
    state: RoutePlannerState,
    onMapClick: (GeoPoint) -> Unit,
    onMarkerClick: (String) -> Unit
) {
    val cameraPositionState = rememberCameraPositionState {
        position = CameraPosition.fromLatLngZoom(
            PlannerMapConfig.FallbackLocation,
            PlannerMapConfig.FallbackZoom
        )
    }
    var isMapLoaded by remember { mutableStateOf(false) }
    MoveToInitialTarget(cameraPositionState, state.initialCameraTarget, isMapLoaded)
    PanToPoint(cameraPositionState, state.selectedPoint, isMapLoaded)
    PanToPoint(
        cameraPositionState,
        state.selectedSearchResult?.let { GeoPoint(it.lat, it.lng) },
        isMapLoaded
    )

    GoogleMap(
        modifier = Modifier.fillMaxSize(),
        cameraPositionState = cameraPositionState,
        uiSettings = MapUiSettings(zoomControlsEnabled = false),
        onMapLoaded = { isMapLoaded = true },
        onMapClick = { latLng -> onMapClick(GeoPoint(latLng.latitude, latLng.longitude)) }
    ) {
        if (state.route != null && state.route.path.size >= 2) {
            Polyline(
                points = state.route.path.map { LatLng(it.lat, it.lng) },
                color = MaterialTheme.colorScheme.primary,
                width = PlannerMapConfig.PathWidth
            )
        }

        state.previewRoute?.takeIf { it.path.size >= 2 }?.let { preview ->
            Polyline(
                points = preview.path.map { LatLng(it.lat, it.lng) },
                color = MaterialTheme.colorScheme.tertiary,
                width = PlannerMapConfig.PathWidth,
                pattern = PlannerMapConfig.PreviewPattern
            )
        }

        state.savedStops.forEachIndexed { index, stop ->
            key("saved-$index-${stop.lat}-${stop.lng}") {
                Marker(
                    state = rememberUpdatedMarkerState(LatLng(stop.lat, stop.lng)),
                    title = "${index + 1}. ${stop.name}",
                    icon = BitmapDescriptorFactory.defaultMarker(BitmapDescriptorFactory.HUE_VIOLET)
                )
            }
        }

        state.foundPois.forEach { poi ->
            val isSelected = state.selectedPoi?.key == poi.key
            key(poi.key) {
                Marker(
                    state = rememberUpdatedMarkerState(LatLng(poi.lat, poi.lng)),
                    title = poi.name,
                    icon = BitmapDescriptorFactory.defaultMarker(
                        if (isSelected) BitmapDescriptorFactory.HUE_ORANGE else BitmapDescriptorFactory.HUE_AZURE
                    ),
                    onClick = {
                        onMarkerClick(poi.key)
                        false
                    }
                )
            }
        }

        state.selectedSearchResult?.let { result ->
            key("search-${result.key}") {
                Marker(
                    state = rememberUpdatedMarkerState(LatLng(result.lat, result.lng)),
                    title = result.name,
                    icon = BitmapDescriptorFactory.defaultMarker(BitmapDescriptorFactory.HUE_ORANGE)
                )
            }
        }

        val selectedPoint = state.selectedPoint
        val selectedIsFoundPoi = state.foundPois.any { it.key == state.selectedPoi?.key }
        if (selectedPoint != null && !selectedIsFoundPoi) {
            Marker(
                state = rememberUpdatedMarkerState(LatLng(selectedPoint.lat, selectedPoint.lng)),
                icon = BitmapDescriptorFactory.defaultMarker(BitmapDescriptorFactory.HUE_ORANGE)
            )
        }
    }
}

@Composable
private fun MoveToInitialTarget(
    cameraPositionState: CameraPositionState,
    target: GeoPoint?,
    isMapLoaded: Boolean
) {
    var hasMoved by remember { mutableStateOf(false) }
    LaunchedEffect(target, isMapLoaded) {
        if (hasMoved || !isMapLoaded || target == null) return@LaunchedEffect
        cameraPositionState.move(
            CameraUpdateFactory.newLatLngZoom(LatLng(target.lat, target.lng), PlannerMapConfig.LocationZoom)
        )
        hasMoved = true
    }
}

@Composable
private fun PanToPoint(
    cameraPositionState: CameraPositionState,
    point: GeoPoint?,
    isMapLoaded: Boolean
) {
    LaunchedEffect(point, isMapLoaded) {
        if (!isMapLoaded || point == null) return@LaunchedEffect
        val zoom = maxOf(cameraPositionState.position.zoom, PlannerMapConfig.LocationZoom)
        cameraPositionState.animate(
            CameraUpdateFactory.newLatLngZoom(LatLng(point.lat, point.lng), zoom)
        )
    }
}
