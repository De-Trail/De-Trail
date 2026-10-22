package de.trail.app.domain.appSettings


import de.trail.app.data.appData.AppDataRepository
import de.trail.app.data.appSettings.AppSettingsRepository
import de.trail.app.data.appSettings.toState
import de.trail.app.network.rest.ApiBaseResponseResult
import de.trail.app.network.rest.ApiClient
import de.trail.app.network.rest.ApiClientRoute
import de.trail.app.network.schema.request.SaveAppSettingsRequestDto
import de.trail.app.network.schema.response.EmptyAPIResponse
import de.trail.app.network.schema.response.toDto
import de.trail.app.ui.screens.main.appSettings.AppSettingsState
import de.trail.app.ui.screens.main.appSettings.toRequestDto
import kotlinx.coroutines.flow.first
import org.koin.core.annotation.Single

@Single
class AppSettingsService(
    private val appSettingsRepository: AppSettingsRepository,
    private val appDataRepository: AppDataRepository,
    private val apiClient: ApiClient
) {

    suspend fun fetchSettingsIfEmpty(): AppSettingsState? {
        val localTheme = appDataRepository.appThemeFlow.first()
        return appSettingsRepository.fetchSettingsIfEmpty()?.toDto(localTheme)?.toState()
    }

    suspend fun saveSettings(state: AppSettingsState): ApiBaseResponseResult {
        appDataRepository.updateAppTheme(state.appTheme)

        val requestDto = state.toRequestDto()
        return apiClient.post<SaveAppSettingsRequestDto, EmptyAPIResponse>(
            ApiClientRoute.USER_NARRATION_SETTINGS,
            requestDto
        )
    }
}