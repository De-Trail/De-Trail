package de.trail.planner.network

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.util.Log
import org.koin.core.annotation.Single
import java.security.MessageDigest

@Single
class MapsApiKeyProvider(private val context: Context) {

    val apiKey: String by lazy { readManifestApiKey().orEmpty() }

    val androidPackage: String
        get() = context.packageName

    val androidCertSha1: String? by lazy { readSigningCertSha1() }

    private fun readManifestApiKey(): String? = try {
        val packageManager = context.packageManager
        val appInfo = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            packageManager.getApplicationInfo(
                context.packageName,
                PackageManager.ApplicationInfoFlags.of(PackageManager.GET_META_DATA.toLong())
            )
        } else {
            @Suppress("DEPRECATION")
            packageManager.getApplicationInfo(context.packageName, PackageManager.GET_META_DATA)
        }
        appInfo.metaData?.getString(MANIFEST_KEY_NAME)
    } catch (e: Exception) {
        Log.w(TAG, "Cannot read Maps API key from manifest: ${e.message}")
        null
    }

    private fun readSigningCertSha1(): String? = try {
        val packageManager = context.packageManager
        val signatures = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            val signingInfo = packageManager
                .getPackageInfo(context.packageName, PackageManager.GET_SIGNING_CERTIFICATES)
                .signingInfo
            if (signingInfo?.hasMultipleSigners() == true) {
                signingInfo.apkContentsSigners
            } else {
                signingInfo?.signingCertificateHistory
            }
        } else {
            @Suppress("DEPRECATION")
            packageManager.getPackageInfo(
                context.packageName,
                PackageManager.GET_SIGNATURES
            ).signatures
        }
        signatures?.firstOrNull()?.toByteArray()?.let { bytes ->
            MessageDigest.getInstance("SHA-1").digest(bytes).joinToString("") { "%02X".format(it) }
        }
    } catch (e: Exception) {
        Log.w(TAG, "Cannot read signing certificate: ${e.message}")
        null
    }

    private companion object {
        const val TAG = "MapsApiKeyProvider"
        const val MANIFEST_KEY_NAME = "com.google.android.geo.API_KEY"
    }
}
