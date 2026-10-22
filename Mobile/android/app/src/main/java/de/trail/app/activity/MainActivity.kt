package de.trail.app.activity

import de.trail.app.data.appData.AppDataRepository
import de.trail.app.data.appSettings.AppSettingsAppThemeType
import de.trail.app.ui.navigation.AppNavigationDisplay
import de.trail.app.ui.navigation.Route
import de.trail.app.ui.theme.DeTrailAppTheme
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.testTagsAsResourceId
import org.koin.android.ext.android.inject

class MainActivity : ComponentActivity() {
    val appDataRepository: AppDataRepository by inject()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            val onboardingCompleted by appDataRepository.onboardingCompletedFlow.collectAsState(
                initial = null
            )

            val currentAppTheme by appDataRepository.appThemeFlow.collectAsState(
                initial = AppSettingsAppThemeType.SYSTEM
            )

            val isSystemDark = isSystemInDarkTheme()
            val isDarkTheme = when (currentAppTheme) {
                AppSettingsAppThemeType.LIGHT -> false
                AppSettingsAppThemeType.DARK -> true
                AppSettingsAppThemeType.SYSTEM -> isSystemDark
            }

            DeTrailAppTheme(darkTheme = isDarkTheme) {
                onboardingCompleted?.let { completed ->
                    val startRoute = if (!completed) {
                        Route.OnboardingWelcomeStepScreen
                    } else {
                        Route.Dashboard
                    }
                    key(completed) {
                        AppNavigationDisplay(
                            modifier = Modifier.semantics {
                                testTagsAsResourceId = true
                            },
                            initialRoute = startRoute
                        )
                    }
                }
            }
        }
    }
}
