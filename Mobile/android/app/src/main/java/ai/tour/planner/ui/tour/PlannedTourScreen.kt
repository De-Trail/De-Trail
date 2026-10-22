package ai.tour.planner.ui.tour

import ai.tour.guide.R
import ai.tour.guide.ui.components.audio.AudioPlayerWidget
import ai.tour.guide.ui.navigation.Route
import ai.tour.guide.ui.sharedFragments.tourSummary.TourSummaryBottomSheet
import ai.tour.planner.domain.SavedStop
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LifecycleStartEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation3.runtime.NavBackStack
import androidx.navigation3.runtime.NavKey
import org.koin.compose.viewmodel.koinViewModel
import org.koin.core.parameter.parametersOf

@Composable
fun PlannedTourScreen(
    routeId: Int,
    modifier: Modifier = Modifier,
    backStack: NavBackStack<NavKey>? = null,
    viewModel: PlannedTourViewModel = koinViewModel(key = "planned_tour_$routeId") {
        parametersOf(
            routeId
        )
    }
) {
    val state by viewModel.stateFlow.collectAsStateWithLifecycle()
    val isPlaying by viewModel.isPlayingFlow.collectAsStateWithLifecycle()
    val playbackState by viewModel.playbackStateFlow.collectAsStateWithLifecycle()
    val playerEnabled by viewModel.playerEnabledFlow.collectAsStateWithLifecycle(false)
    val narrationIndex by viewModel.narrationIndexFlow.collectAsStateWithLifecycle(1)
    val narrationCount by viewModel.narrationCountFlow.collectAsStateWithLifecycle(1)
    val narrationStopId by viewModel.currentNarrationStopId.collectAsStateWithLifecycle(null)

    var showBottomSheet by remember { mutableStateOf(false) }
    val progressFraction = remember(playbackState.positionMs, playbackState.durationMs) {
        if (playbackState.durationMs <= 0L) {
            0f
        } else {
            (playbackState.positionMs.toFloat() / playbackState.durationMs.toFloat()).coerceIn(
                0f,
                1f
            )
        }
    }

    val onSessionFinished = {
        backStack?.clear()
        backStack?.add(Route.TripEndSummary)
    }

    LaunchedEffect(state.isFinished) {
        if (state.isFinished) onSessionFinished()
    }

    LifecycleStartEffect(Unit) {
        viewModel.onStart()

        onStopOrDispose {
            val isStillInBackStack = backStack?.any { it is Route.PlannedTour } ?: false
            if (!isStillInBackStack) {
                viewModel.onDestroy()
            }
        }
    }

    Surface(
        modifier = modifier
            .fillMaxSize()
            .testTag("planned_tour_screen"),
        color = MaterialTheme.colorScheme.background
    ) {
        TourSummaryBottomSheet(
            showBottomSheet = showBottomSheet,
            onDismissRequest = { showBottomSheet = false },
            activeStopIdOverride = narrationStopId
        )
        Column(modifier = Modifier.fillMaxSize()) {
            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth()
            ) {
                if (state.isLoading) {
                    CircularProgressIndicator(modifier = Modifier.align(Alignment.Center))
                } else {
                    PlannedTourNavigationMap(
                        stops = state.stops,
                        currentStopIndex = state.currentStopIndex,
                        modifier = Modifier.fillMaxSize()
                    )
                }
                StopsOverview(
                    currentStop = state.currentStop,
                    nextStop = state.nextStop,
                    currentIndex = state.currentStopIndex,
                    stopsCount = state.stops.size,
                    modifier = Modifier
                        .align(Alignment.TopCenter)
                        .padding(12.dp)
                )
            }
            Box(modifier = Modifier.padding(16.dp)) {
                AudioPlayerWidget(
                    controlsEnabled = playerEnabled,
                    onEndClicked = {
                        viewModel.endTour()
                        onSessionFinished()
                    },
                    onInfoClicked = { showBottomSheet = true },
                    onPreviousClicked = viewModel::onPrevClicked,
                    onPlayClicked = viewModel::onPlayClicked,
                    onPauseClicked = viewModel::onPauseClicked,
                    onNextClicked = viewModel::onNextClicked,
                    isPlaying = isPlaying,
                    progressFraction = progressFraction,
                    totalMediaCount = narrationCount,
                    currentMediaIndex = narrationIndex
                )
            }
        }
    }
}

@Composable
private fun StopsOverview(
    currentStop: SavedStop?,
    nextStop: SavedStop?,
    currentIndex: Int,
    stopsCount: Int,
    modifier: Modifier = Modifier
) {
    if (currentStop == null) return
    Card(
        modifier = modifier
            .fillMaxWidth()
            .testTag("planned_tour_overview"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer)
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            OverviewRow(
                label = stringResource(
                    R.string.planned_tour_current_stop,
                    currentIndex + 1,
                    stopsCount
                ),
                value = currentStop.name,
                emphasized = true
            )
            OverviewRow(
                label = stringResource(R.string.planned_tour_next_stop),
                value = nextStop?.name ?: stringResource(R.string.planned_tour_last_stop),
                emphasized = false
            )
        }
    }
}

@Composable
private fun OverviewRow(label: String, value: String, emphasized: Boolean) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        Text(
            text = value,
            style = if (emphasized) MaterialTheme.typography.titleMedium else MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
    }
}
