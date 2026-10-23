package de.trail.app

import de.trail.app.di.AppModule
import de.trail.planner.PlannerModule
import android.app.Application
import org.koin.android.ext.koin.androidContext
import org.koin.android.ext.koin.androidLogger
import org.koin.core.annotation.KoinApplication
import org.koin.plugin.module.dsl.startKoin

@KoinApplication(modules = [AppModule::class, PlannerModule::class])
class DeTrailApplication : Application() {
    override fun onCreate() {
        super.onCreate()

        startKoin<DeTrailApplication> {
            androidLogger()
            androidContext(this@DeTrailApplication)
        }
    }
}
