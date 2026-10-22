package ai.tour.guide.ui.screens.main.history

import ai.tour.guide.R
import ai.tour.guide.ui.screens.main.route.TourRouteSummaryContent
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation3.runtime.NavBackStack
import androidx.navigation3.runtime.NavKey
import org.koin.compose.viewmodel.koinViewModel
import org.koin.core.parameter.parametersOf

@Composable
fun TripHistorySummaryScreen(
    sessionId: Int,
    modifier: Modifier = Modifier,
    backStack: NavBackStack<NavKey>? = null,
    viewModel: TripHistorySummaryViewModel = koinViewModel(
        key = "trip_history_summary_$sessionId"
    ) { parametersOf(sessionId) }
) {
    val state by viewModel.stateFlow.collectAsStateWithLifecycle()

    TourRouteSummaryContent(
        modifier = modifier,
        state = state,
        ctaText = stringResource(R.string.trip_history_summary_go_back_cta_button_text),
        onCtaClick = { backStack?.removeLastOrNull() }
    )
}
