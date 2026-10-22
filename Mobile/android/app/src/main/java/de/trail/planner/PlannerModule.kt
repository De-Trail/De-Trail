package de.trail.planner

import de.trail.app.di.AppModule
import org.koin.core.annotation.ComponentScan
import org.koin.core.annotation.Module

@Module(includes = [AppModule::class])
@ComponentScan("de.trail.planner")
class PlannerModule
