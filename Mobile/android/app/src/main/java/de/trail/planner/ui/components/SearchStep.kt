package de.trail.planner.ui.components

import de.trail.app.R
import de.trail.planner.domain.PlannerPoi
import de.trail.planner.domain.RoutePlannerState
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.SizeTransform
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Place
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.SearchOff
import androidx.compose.material.icons.outlined.TravelExplore
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp

private enum class SearchPane { LOADING, HINT, EMPTY, RESULTS }

private const val PaneFadeMillis = 120

@Composable
fun SearchStep(
    state: RoutePlannerState,
    onQueryChange: (String) -> Unit,
    onResultSelect: (PlannerPoi) -> Unit,
    onConfirm: () -> Unit,
    modifier: Modifier = Modifier,
    fillHeight: Boolean = false
) {
    val focusRequester = remember { FocusRequester() }
    LaunchedEffect(Unit) { focusRequester.requestFocus() }

    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(12.dp)) {
        OutlinedTextField(
            value = state.searchQuery,
            onValueChange = onQueryChange,
            modifier = Modifier
                .fillMaxWidth()
                .focusRequester(focusRequester)
                .testTag("route_planner_search_input"),
            placeholder = { Text(stringResource(R.string.route_planner_search_placeholder)) },
            leadingIcon = { Icon(imageVector = Icons.Outlined.Search, contentDescription = null) },
            trailingIcon = if (state.searchQuery.isNotEmpty()) {
                {
                    IconButton(onClick = { onQueryChange("") }) {
                        Icon(
                            imageVector = Icons.Outlined.Close,
                            contentDescription = stringResource(R.string.route_planner_clear_search_cd)
                        )
                    }
                }
            } else {
                null
            },
            shape = CircleShape,
            singleLine = true,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search)
        )

        val pane = when {
            state.isSearchLoading -> SearchPane.LOADING
            state.searchQuery.isBlank() -> SearchPane.HINT
            state.searchResults.isEmpty() -> SearchPane.EMPTY
            else -> SearchPane.RESULTS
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
            label = "search_pane"
        ) { currentPane ->
            when (currentPane) {
                SearchPane.LOADING -> LoadingRow(stringResource(R.string.route_planner_searching))
                SearchPane.HINT ->
                    PlannerHint(
                        Icons.Outlined.TravelExplore,
                        stringResource(R.string.route_planner_search_hint)
                    )

                SearchPane.EMPTY ->
                    PlannerHint(
                        Icons.Outlined.SearchOff,
                        stringResource(R.string.route_planner_no_results)
                    )

                SearchPane.RESULTS -> LazyColumn(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    items(state.searchResults, key = { "${it.key}-${it.name}" }) { place ->
                        PlannerListRow(
                            title = place.name,
                            subtitle = place.description,
                            subtitleMaxLines = 1,
                            icon = Icons.Outlined.Place,
                            isSelected = state.selectedSearchResult == place,
                            onClick = { onResultSelect(place) },
                            modifier = Modifier.animateItem()
                        )
                    }
                }
            }
        }

        FilledTonalButton(
            onClick = onConfirm,
            enabled = state.selectedSearchResult != null,
            modifier = Modifier.fillMaxWidth(),
            contentPadding = ButtonDefaults.ButtonWithIconContentPadding
        ) {
            ButtonLeadingIcon(isLoading = false, icon = Icons.AutoMirrored.Filled.ArrowForward)
            Text(stringResource(R.string.route_planner_next))
        }
    }
}
