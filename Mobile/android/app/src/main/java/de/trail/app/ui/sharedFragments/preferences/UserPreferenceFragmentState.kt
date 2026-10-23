package de.trail.app.ui.sharedFragments.preferences

data class UserPreferenceFragmentState(
    val selectedSingleOptions: Map<String, String> = emptyMap(),
    val selectedMultipleOptions: Map<String, Set<String>> = emptyMap()
)
