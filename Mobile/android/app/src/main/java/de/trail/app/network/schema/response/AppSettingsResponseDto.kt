package de.trail.app.network.schema.response

import de.trail.app.data.appSettings.AppSettingsAppThemeType
import de.trail.app.data.appSettings.AppSettingsDetailLevelType
import de.trail.app.data.appSettings.AppSettingsDto
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class AppSettingsResponseDto(

    val language: String? = null,

    val pitch: Int? = null,

    val speed: Int? = null,

    @SerialName("detail_level")
    val detailLevel: AppSettingsDetailLevelType? = null,

    @SerialName("auto_play")
    val autoPlay: Boolean? = null,

    override val detail: String? = null
) : IAPIResponseDto

fun AppSettingsResponseDto.toDto(currentTheme: AppSettingsAppThemeType? = null): AppSettingsDto {
    return AppSettingsDto(
        appTheme = currentTheme,
        language = this.language,
        pitch = this.pitch,
        speed = this.speed,
        detailLevel = this.detailLevel,
        autoPlay = this.autoPlay
    )
}