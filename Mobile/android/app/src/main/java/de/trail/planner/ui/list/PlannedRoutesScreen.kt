package de.trail.planner.ui.list

import de.trail.app.R
import de.trail.planner.ui.components.PlannerHint
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.outlined.Directions
import androidx.compose.material.icons.outlined.EditRoad
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import org.koin.compose.viewmodel.koinViewModel

@Composable
fun PlannedRoutesScreen(
    modifier: Modifier = Modifier,
    onRouteClick: (Int) -> Unit = {},
    viewModel: PlannedRoutesViewModel = koinViewModel()
) {
    val state by viewModel.stateFlow.collectAsStateWithLifecycle()

    Surface(
        modifier = modifier
            .fillMaxSize()
            .testTag("planned_routes_screen"),
        color = MaterialTheme.colorScheme.background
    ) {
        if (state.isLoading) {
            Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                CircularProgressIndicator()
            }
            return@Surface
        }

        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            item {
                Column(
                    modifier = Modifier.padding(bottom = 4.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Text(
                        text = stringResource(R.string.planned_routes_header),
                        style = MaterialTheme.typography.displayMediumEmphasized,
                        color = MaterialTheme.colorScheme.onBackground
                    )
                    Text(
                        text = stringResource(R.string.planned_routes_header_subtext),
                        style = MaterialTheme.typography.bodyLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
            if (state.routes.isEmpty()) {
                item {
                    PlannerHint(
                        icon = Icons.Outlined.EditRoad,
                        text = stringResource(R.string.planned_routes_empty),
                        modifier = Modifier.padding(vertical = 32.dp)
                    )
                }
            } else {
                items(state.routes, key = { it.routeId }) { route ->
                    PlannedRouteCard(
                        route = route,
                        onClick = { onRouteClick(route.routeId) }
                    )
                }
            }
        }
    }
}

@Composable
private fun PlannedRouteCard(route: PlannedRouteItem, onClick: () -> Unit) {
    val details = listOfNotNull(
        route.dateText,
        pluralStringResource(
            R.plurals.route_planner_stops_count,
            route.stopsCount,
            route.stopsCount
        ),
        route.distanceText
    ).joinToString(" · ")
    val endpoints =
        if (route.firstStopName != null && route.lastStopName != null && route.stopsCount > 1) {
            stringResource(
                R.string.planned_routes_endpoints,
                route.firstStopName,
                route.lastStopName
            )
        } else {
            route.firstStopName
        }

    Card(
        modifier = Modifier
            .fillMaxWidth()
            .testTag("planned_route_item_${route.routeId}")
    ) {
        ListItem(
            modifier = Modifier.clickable(onClick = onClick),
            colors = ListItemDefaults.colors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
            leadingContent = {
                Icon(
                    imageVector = Icons.Outlined.Directions,
                    contentDescription = null
                )
            },
            overlineContent = endpoints?.let {
                { Text(text = it, maxLines = 1, overflow = TextOverflow.Ellipsis) }
            },
            headlineContent = {
                Text(text = route.name, maxLines = 2, overflow = TextOverflow.Ellipsis)
            },
            supportingContent = { Text(text = details) },
            trailingContent = {
                Icon(
                    imageVector = Icons.AutoMirrored.Filled.KeyboardArrowRight,
                    contentDescription = null
                )
            }
        )
    }
}
