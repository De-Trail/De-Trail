package de.trail.planner.data

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase

@Database(
    entities = [PlannedRouteEntity::class, PlannedRouteStopEntity::class],
    version = 1,
    exportSchema = false
)
abstract class PlannerDatabase : RoomDatabase() {
    abstract fun plannedRouteDao(): PlannedRouteDao

    companion object {
        private const val DATABASE_NAME = "route_planner_db"

        fun create(context: Context): PlannerDatabase =
            Room.databaseBuilder(context, PlannerDatabase::class.java, DATABASE_NAME).build()
    }
}
