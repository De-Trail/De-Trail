package de.trail.planner.ui.components

import de.trail.app.R
import de.trail.planner.domain.PlannerPoi
import de.trail.planner.domain.PlannerStep
import de.trail.planner.domain.RoutePlannerState
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.SizeTransform
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.MutableTransitionState
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp

class PlanningWizardActions(
    val onNameChange: (String) -> Unit,
    val onStart: () -> Unit,
    val onPoiSelect: (PlannerPoi) -> Unit,
    val onNext: () -> Unit,
    val onFinish: () -> Unit,
    val onRetryConnection: () -> Unit,
    val onOpenSearch: () -> Unit,
    val onCloseSearch: () -> Unit,
    val onSearchQueryChange: (String) -> Unit,
    val onSearchResultSelect: (PlannerPoi) -> Unit,
    val onConfirmSearchResult: () -> Unit
)

@Composable
fun PlanningWizard(
    state: RoutePlannerState,
    actions: PlanningWizardActions,
    modifier: Modifier = Modifier,
    bodyVisibleState: MutableTransitionState<Boolean> = remember { MutableTransitionState(true) },
    fillHeight: Boolean = false
) {
    val stepCount = PlannerStep.numbered.size
    val progressStep = if (state.step == PlannerStep.SEARCH) PlannerStep.PICK else state.step
    Column(modifier = modifier.testTag("route_planner_wizard")) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = stringResource(state.step.titleRes()),
                    style = MaterialTheme.typography.titleLarge,
                    color = MaterialTheme.colorScheme.onSurface
                )
                if (state.step != PlannerStep.SEARCH) {
                    Text(
                        text = stringResource(
                            R.string.route_planner_step_counter,
                            state.step.ordinal + 1,
                            stepCount
                        ),
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
            when (state.step) {
                PlannerStep.PICK -> IconButton(onClick = actions.onOpenSearch) {
                    Icon(
                        imageVector = Icons.Outlined.Search,
                        contentDescription = stringResource(R.string.route_planner_open_search_cd)
                    )
                }

                PlannerStep.SEARCH -> IconButton(onClick = actions.onCloseSearch) {
                    Icon(
                        imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                        contentDescription = stringResource(R.string.route_planner_back_cd)
                    )
                }

                PlannerStep.NAME -> Unit
            }
        }
        LinearProgressIndicator(
            progress = { (progressStep.ordinal + 1) / stepCount.toFloat() },
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 12.dp)
        )

        AnimatedVisibility(
            visibleState = bodyVisibleState,
            modifier = if (fillHeight) Modifier.weight(1f) else Modifier,
            enter = expandVertically(
                animationSpec = tween(SheetAnimationMillis, easing = FastOutSlowInEasing),
                expandFrom = Alignment.Bottom
            ) + fadeIn(tween(SheetAnimationMillis)),
            exit = shrinkVertically(
                animationSpec = tween(SheetAnimationMillis, easing = FastOutSlowInEasing),
                shrinkTowards = Alignment.Bottom
            ) + fadeOut(tween(SheetAnimationMillis))
        ) {
            AnimatedContent(
                targetState = state.step,
                transitionSpec = {
                    (fadeIn() togetherWith fadeOut()).using(SizeTransform(clip = false) { _, _ -> snap() })
                },
                contentAlignment = Alignment.BottomStart,
                label = "planner_step",
                modifier = if (fillHeight) Modifier.fillMaxHeight() else Modifier
            ) { step ->
                val stepModifier = Modifier
                    .padding(top = 16.dp)
                    .then(if (fillHeight) Modifier.fillMaxHeight() else Modifier)
                when (step) {
                    PlannerStep.NAME -> PlanNameStep(
                        name = state.planName,
                        canStart = state.canStart,
                        onNameChange = actions.onNameChange,
                        onStart = actions.onStart,
                        modifier = stepModifier
                    )

                    PlannerStep.PICK -> PickLocationStep(
                        state = state,
                        onPoiSelect = actions.onPoiSelect,
                        onNext = actions.onNext,
                        onFinish = actions.onFinish,
                        onRetryConnection = actions.onRetryConnection,
                        modifier = stepModifier,
                        fillHeight = fillHeight
                    )

                    PlannerStep.SEARCH -> SearchStep(
                        state = state,
                        onQueryChange = actions.onSearchQueryChange,
                        onResultSelect = actions.onSearchResultSelect,
                        onConfirm = actions.onConfirmSearchResult,
                        modifier = stepModifier,
                        fillHeight = fillHeight
                    )
                }
            }
        }
    }
}

private fun PlannerStep.titleRes(): Int = when (this) {
    PlannerStep.NAME -> R.string.route_planner_step_name_title
    PlannerStep.PICK -> R.string.route_planner_step_pick_title
    PlannerStep.SEARCH -> R.string.route_planner_step_search_title
}
