package ai.tour.guide.data.room.dao

import ai.tour.guide.data.room.entity.RouteSession
import ai.tour.guide.data.route.RouteSessionHistoryDto
import androidx.room.Dao
import androidx.room.Delete
import androidx.room.Insert
import androidx.room.Query
import androidx.room.Update
import kotlinx.coroutines.flow.Flow

@Dao
interface RouteSessionDao {
    @Insert
    suspend fun insert(session: RouteSession): Long

    @Update
    suspend fun update(session: RouteSession)

    @Delete
    suspend fun delete(session: RouteSession)

    @Query("SELECT * from sessions ORDER BY created_at DESC LIMIT 1")
    fun getLatestSessionFlow(): Flow<RouteSession?>

    @Query("SELECT * FROM sessions WHERE id = :sessionId")
    fun getSessionByIdFlow(sessionId: Int): Flow<RouteSession?>

    @Query(
        """
        SELECT
            s.id AS sessionId,
            s.created_at AS createdAt,
            s.ended_at AS endedAt,
            (SELECT COUNT(*) FROM stops WHERE session_id = s.id) AS stopsCount,
            (SELECT location_title FROM stops WHERE session_id = s.id AND location_title IS NOT NULL ORDER BY id ASC LIMIT 1) AS firstStopTitle
        FROM sessions s
        WHERE EXISTS(SELECT 1 FROM stops WHERE session_id = s.id)
        ORDER BY s.created_at DESC
    """
    )
    fun getSessionHistoryFlow(): Flow<List<RouteSessionHistoryDto>>

    @Query("SELECT * FROM sessions WHERE server_session_id = :serverId LIMIT 1")
    suspend fun getSessionByServerId(serverId: String): RouteSession?

    @Query("UPDATE sessions SET ended_at = :endTime WHERE id = :sessionId")
    suspend fun updateEndedAt(sessionId: Int, endTime: Long)
}