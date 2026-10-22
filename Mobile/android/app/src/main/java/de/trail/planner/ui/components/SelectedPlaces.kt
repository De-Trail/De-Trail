package de.trail.planner.ui.components

import de.trail.app.R
import de.trail.planner.domain.SavedStop
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.LocationOn
import androidx.compose.material.icons.outlined.Straighten
import androidx.compose.material.icons.outlined.WrongLocation
import androidx.compose.material3.AssistChip
import androidx.compose.material3.AssistChipDefaults
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

@Composable
fun SelectedPlacesAction(
    count: Int,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    IconButton(
        onClick = onClick,
        modifier = modifier.testTag("route_planner_selected_places_button")
    ) {
        BadgedBox(badge = { if (count > 0) Badge { Text(count.toString()) } }) {
            Icon(
                imageVector = Icons.Outlined.LocationOn,
                contentDescription = stringResource(R.string.route_planner_selected_places)
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SelectedPlacesSheet(
    stops: List<SavedStop>,
    distanceMeters: Long?,
    onRemove: (Int) -> Unit,
    onDismiss: () -> Unit
) {
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(bottom = 16.dp)
                .testTag("route_planner_selected_places_sheet")
        ) {
            Row(
                modifier = Modifier.padding(horizontal = 24.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = stringResource(R.string.route_planner_selected_places),
                        style = MaterialTheme.typography.titleLarge
                    )
                    Text(
                        text = pluralStringResource(
                            R.plurals.route_planner_stops_count,
                            stops.size,
                            stops.size
                        ),
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                if (distanceMeters != null) {
                    AssistChip(
                        onClick = {},
                        enabled = false,
                        label = { Text(formatPlannerDistance(distanceMeters)) },
                        leadingIcon = {
                            Icon(
                                imageVector = Icons.Outlined.Straighten,
                                contentDescription = null,
                                modifier = Modifier.size(AssistChipDefaults.IconSize)
                            )
                        },
                        colors = AssistChipDefaults.assistChipColors(
                            disabledLabelColor = MaterialTheme.colorScheme.onSurface,
                            disabledLeadingIconContentColor = MaterialTheme.colorScheme.primary
                        )
                    )
                }
            }

            HorizontalDivider(modifier = Modifier.padding(top = 16.dp, bottom = 8.dp))

            if (stops.isEmpty()) {
                PlannerHint(
                    icon = Icons.Outlined.WrongLocation,
                    text = stringResource(R.string.route_planner_no_selected_places),
                    modifier = Modifier.padding(vertical = 16.dp)
                )
            } else {
                LazyColumn {
                    itemsIndexed(
                        stops,
                        key = { index, stop -> "$index-${stop.name}-${stop.lat}-${stop.lng}" }
                    ) { index, stop ->
                        SelectedPlaceItem(
                            index = index,
                            stop = stop,
                            onRemove = { onRemove(index) })
                    }
                }
            }
        }
    }
}

@Composable
private fun SelectedPlaceItem(index: Int, stop: SavedStop, onRemove: () -> Unit) {
    val showDescription = !stop.description.isNullOrBlank() && stop.description != stop.name
    ListItem(
        headlineContent = { Text(stop.name, maxLines = 1, overflow = TextOverflow.Ellipsis) },
        supportingContent = if (showDescription) {
            { Text(stop.description.orEmpty(), maxLines = 2, overflow = TextOverflow.Ellipsis) }
        } else {
            null
        },
        leadingContent = {
            Surface(
                shape = CircleShape,
                color = MaterialTheme.colorScheme.primaryContainer,
                contentColor = MaterialTheme.colorScheme.onPrimaryContainer,
                modifier = Modifier.size(40.dp)
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Text((index + 1).toString(), style = MaterialTheme.typography.titleSmall)
                }
            }
        },
        trailingContent = {
            IconButton(onClick = onRemove) {
                Icon(
                    imageVector = Icons.Outlined.DeleteOutline,
                    contentDescription = stringResource(R.string.route_planner_remove_stop_cd)
                )
            }
        },
        colors = ListItemDefaults.colors(containerColor = Color.Transparent)
    )
}

fun formatPlannerDistance(meters: Long): String =
    if (meters >= 1000) "%.1f km".format(meters / 1000.0) else "$meters m"
