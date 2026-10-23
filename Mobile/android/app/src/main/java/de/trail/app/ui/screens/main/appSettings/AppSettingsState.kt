package de.trail.app.ui.screens.main.appSettings

import de.trail.app.data.appSettings.AppSettingsAppThemeType
import de.trail.app.data.appSettings.AppSettingsDetailLevelType
import de.trail.app.network.schema.request.SaveAppSettingsRequestDto


data class AppSettingsState(
    val appTheme: AppSettingsAppThemeType = AppSettingsAppThemeType.SYSTEM,
    val language: String = "en",
    val pitch: Float = 50f,
    val speed: Float = 5f,
    val detailLevel: AppSettingsDetailLevelType = AppSettingsDetailLevelType.MEDIUM,
    val autoPlay: Boolean = true
) {
    companion object {
        fun default() = AppSettingsState()
    }
}

fun AppSettingsState.toRequestDto(): SaveAppSettingsRequestDto {
    return SaveAppSettingsRequestDto(
        language = this.language,
        pitch = this.pitch.toInt(),
        speed = this.speed.toInt(),
        detailLevel = this.detailLevel,
        autoPlay = this.autoPlay
    )
}