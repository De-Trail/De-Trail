package de.trail.planner.ui.components

import de.trail.app.R
import de.trail.planner.domain.PlannerPoi
import de.trail.planner.domain.PlannerSessionStatus
import de.trail.planner.domain.RoutePlannerState
import de.trail.planner.domain.toCustomPoi
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.SizeTransform
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.LocationSearching
import androidx.compose.material.icons.outlined.PinDrop
import androidx.compose.material.icons.outlined.Place
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp

private enum class PickPane { PROBLEM, CONNECTING, HINT, LIST }

private const val PaneFadeMillis = 120

@Composable
fun PickLocationStep(
    state: RoutePlannerState,
    onPoiSelect: (PlannerPoi) -> Unit,
    onNext: () -> Unit,
    onFinish: () -> Unit,
    onRetryConnection: () -> Unit,
    modifier: Modifier = Modifier,
    fillHeight: Boolean = false
) {
    val customPoi =
        state.selectedPoint?.toCustomPoi(stringResource(R.string.route_planner_selected_point))
    val hasContent = customPoi != null || state.foundPois.isNotEmpty()

    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(12.dp)) {
        val pane = when {
            state.sessionStatus == PlannerSessionStatus.ERROR ||
                    state.sessionStatus == PlannerSessionStatus.IDLE -> PickPane.PROBLEM

            state.sessionStatus == PlannerSessionStatus.CONNECTING -> PickPane.CONNECTING
            !hasContent && !state.isPoisLoading -> PickPane.HINT
            else -> PickPane.LIST
        }
        AnimatedContent(
            targetState = pane,
            modifier = Modifier.weight(1f, fill = fillHeight),
            transitionSpec = {
                (fadeIn(tween(PaneFadeMillis, delayMillis = PaneFadeMillis)) togetherWith fadeOut(
                    tween(PaneFadeMillis)
                ))
                    .using(SizeTransform(clip = false) { _, _ -> snap() })
            },
            contentAlignment = Alignment.TopStart,
            label = "pick_pane"
        ) { currentPane ->
            when (currentPane) {
                PickPane.PROBLEM -> ConnectionErrorCard(onRetry = onRetryConnection)
                PickPane.CONNECTING -> LoadingRow(stringResource(R.string.route_planner_connecting))
                PickPane.HINT ->
                    PlannerHint(
                        Icons.Outlined.LocationSearching,
                        stringResource(R.string.route_planner_pick_hint)
                    )

                PickPane.LIST -> LazyColumn(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    customPoi?.let { poi ->
                        item(key = poi.key) {
                            PlannerListRow(
                                title = poi.name,
                                icon = Icons.Outlined.PinDrop,
                                isSelected = state.selectedPoi?.key == poi.key,
                                onClick = { onPoiSelect(poi) },
                                modifier = Modifier.animateItem()
                            )
                        }
                    }
                    if (state.isPoisLoading || state.foundPois.isNotEmpty()) {
                        item(key = "found-header") {
                            Text(
                                text = stringResource(R.string.route_planner_found_places),
                                style = MaterialTheme.typography.labelLarge,
                                color = MaterialTheme.colorScheme.primary,
                                modifier = Modifier
                                    .animateItem()
                                    .padding(start = 16.dp, top = 8.dp, bottom = 4.dp)
                            )
                        }
                    }
                    if (state.isPoisLoading) {
                        item(key = "found-loading") {
                            LoadingRow(
                                text = stringResource(R.string.route_planner_searching_nearby),
                                modifier = Modifier.animateItem()
                            )
                        }
                    }
                    items(state.foundPois, key = { it.key }) { poi ->
                        PlannerListRow(
                            title = poi.name,
                            subtitle = poi.description,
                            icon = Icons.Outlined.Place,
                            isSelected = state.selectedPoi?.key == poi.key,
                            onClick = { onPoiSelect(poi) },
                            modifier = Modifier.animateItem()
                        )
                    }
                }
            }
        }

        if (state.isStopLimitReached) {
            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Icon(
                    imageVector = Icons.Outlined.Info,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.size(18.dp)
                )
                Text(
                    text = stringResource(
                        R.string.route_planner_stop_limit,
                        RoutePlannerState.MAX_ROUTE_STOPS
                    ),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            FilledTonalButton(
                onClick = onNext,
                enabled = state.canGoNext,
                modifier = Modifier
                    .weight(1f)
                    .testTag("route_planner_next"),
                contentPadding = ButtonDefaults.ButtonWithIconContentPadding
            ) {
                ButtonLeadingIcon(state.isRoutePending, Icons.AutoMirrored.Filled.ArrowForward)
                Text(stringResource(R.string.route_planner_next))
            }
            Button(
                onClick = onFinish,
                enabled = state.canFinish,
                modifier = Modifier
                    .weight(1f)
                    .testTag("route_planner_done"),
                contentPadding = ButtonDefaults.ButtonWithIconContentPadding
            ) {
                ButtonLeadingIcon(state.isRoutePending || state.isSaving, Icons.Filled.Check)
                Text(stringResource(R.string.route_planner_done))
            }
        }
    }
}

@Composable
fun ButtonLeadingIcon(isLoading: Boolean, icon: ImageVector) {
    if (isLoading) {
        CircularProgressIndicator(
            modifier = Modifier.size(ButtonDefaults.IconSize),
            strokeWidth = 2.dp
        )
    } else {
        Icon(
            imageVector = icon,
            contentDescription = null,
            modifier = Modifier.size(ButtonDefaults.IconSize)
        )
    }
    Spacer(Modifier.size(ButtonDefaults.IconSpacing))
}
