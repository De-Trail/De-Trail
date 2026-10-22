package de.trail.planner.ui.components

import de.trail.app.R
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp

enum class PlannerSheetValue { COLLAPSED, PARTIAL, EXPANDED }

private val DragThreshold = 48.dp

const val SheetAnimationMillis = 300

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PlannerBottomSheet(
    value: PlannerSheetValue,
    onValueChange: (PlannerSheetValue) -> Unit,
    modifier: Modifier = Modifier,
    contentModifier: Modifier = Modifier,
    animateSize: Boolean = true,
    content: @Composable () -> Unit
) {
    val currentValue by rememberUpdatedState(value)
    val thresholdPx = with(LocalDensity.current) { DragThreshold.toPx() }
    var dragOffset by remember { mutableFloatStateOf(0f) }
    val expandLabel = stringResource(R.string.route_planner_expand_cd)
    val collapseLabel = stringResource(R.string.route_planner_collapse_cd)

    Surface(
        modifier = modifier
            .fillMaxWidth()
            .then(
                if (animateSize) {
                    Modifier.animateContentSize(
                        animationSpec = tween(
                            durationMillis = SheetAnimationMillis,
                            easing = FastOutSlowInEasing
                        ),
                        alignment = Alignment.BottomCenter
                    )
                } else {
                    Modifier
                }
            ),
        shape = BottomSheetDefaults.ExpandedShape,
        color = BottomSheetDefaults.ContainerColor,
        tonalElevation = BottomSheetDefaults.Elevation,
        shadowElevation = 8.dp
    ) {
        Column(modifier = contentModifier.padding(start = 24.dp, end = 24.dp, bottom = 16.dp)) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .draggable(
                        orientation = Orientation.Vertical,
                        state = rememberDraggableState { delta -> dragOffset += delta },
                        onDragStarted = { dragOffset = 0f },
                        onDragStopped = {
                            when {
                                dragOffset < -thresholdPx -> onValueChange(currentValue.larger())
                                dragOffset > thresholdPx -> onValueChange(currentValue.smaller())
                            }
                            dragOffset = 0f
                        }
                    )
                    .clickable(
                        onClickLabel = if (value == PlannerSheetValue.COLLAPSED) expandLabel else collapseLabel,
                        onClick = {
                            onValueChange(
                                if (value == PlannerSheetValue.COLLAPSED) PlannerSheetValue.PARTIAL
                                else PlannerSheetValue.COLLAPSED
                            )
                        }
                    )
                    .semantics {
                        customActions = listOfNotNull(
                            value.larger().takeIf { it != value }?.let {
                                CustomAccessibilityAction(expandLabel) { onValueChange(it); true }
                            },
                            value.smaller().takeIf { it != value }?.let {
                                CustomAccessibilityAction(collapseLabel) { onValueChange(it); true }
                            }
                        )
                    }
                    .testTag("route_planner_sheet_handle"),
                contentAlignment = Alignment.Center
            ) {
                BottomSheetDefaults.DragHandle(color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            content()
        }
    }
}

private fun PlannerSheetValue.larger() = when (this) {
    PlannerSheetValue.COLLAPSED -> PlannerSheetValue.PARTIAL
    PlannerSheetValue.PARTIAL, PlannerSheetValue.EXPANDED -> PlannerSheetValue.EXPANDED
}

private fun PlannerSheetValue.smaller() = when (this) {
    PlannerSheetValue.EXPANDED -> PlannerSheetValue.PARTIAL
    PlannerSheetValue.PARTIAL, PlannerSheetValue.COLLAPSED -> PlannerSheetValue.COLLAPSED
}
