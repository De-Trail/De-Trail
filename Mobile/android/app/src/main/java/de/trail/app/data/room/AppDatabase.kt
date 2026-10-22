package de.trail.app.data.room

import de.trail.app.data.room.dao.RoutePOIDao
import de.trail.app.data.room.dao.RoutePositionHistoryDao
import de.trail.app.data.room.dao.RouteSessionDao
import de.trail.app.data.room.dao.RouteStopDao
import de.trail.app.data.room.entity.RoutePOI
import de.trail.app.data.room.entity.RoutePositionHistory
import de.trail.app.data.room.entity.RouteSession
import de.trail.app.data.room.entity.RouteStop
import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.room.TypeConverters

@Database(
    entities = [RouteSession::class, RouteStop::class, RoutePOI::class, RoutePositionHistory::class],
    version = 1,
    exportSchema = false
)
@TypeConverters(Converters::class)
abstract class AppDatabase : RoomDatabase() {
    abstract fun routeSessionDao(): RouteSessionDao
    abstract fun routeStopDao(): RouteStopDao
    abstract fun routePOIDao(): RoutePOIDao
    abstract fun routePosHistoryDao(): RoutePositionHistoryDao
}
