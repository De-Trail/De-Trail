package de.trail.app.data.appData

import de.trail.app.data.appSettings.AppSettingsAppThemeType
import kotlinx.serialization.Serializable

@Serializable
data class PersistedAppData(
    val onboardingCompleted: Boolean = false,
    val refreshToken: String? = null,
    val appTheme: AppSettingsAppThemeType = AppSettingsAppThemeType.SYSTEM
)