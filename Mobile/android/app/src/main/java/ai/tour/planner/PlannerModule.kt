package ai.tour.planner

import ai.tour.guide.di.AppModule
import org.koin.core.annotation.ComponentScan
import org.koin.core.annotation.Module

@Module(includes = [AppModule::class])
@ComponentScan("ai.tour.planner")
class PlannerModule
