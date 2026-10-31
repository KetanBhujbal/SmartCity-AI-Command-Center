package com.pothole.detector.data.local;

import androidx.lifecycle.LiveData;
import androidx.room.*;
import java.util.List;

@Dao
public interface DetectionDao {
    @Query("SELECT * FROM detection_history ORDER BY timestamp DESC")
    LiveData<List<DetectionEntity>> getAllLive();

    @Query("SELECT * FROM detection_history WHERE id = :id LIMIT 1")
    DetectionEntity getById(String id);

    @Query("SELECT * FROM detection_history WHERE serverId = :serverId LIMIT 1")
    DetectionEntity getByServerId(String serverId);

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    void insert(DetectionEntity entity);

    @Update
    void update(DetectionEntity entity);

    @Query("UPDATE detection_history SET serverStatus = :status WHERE serverId = :serverId")
    void updateServerStatus(String serverId, String status);

    @Query("DELETE FROM detection_history WHERE id = :id")
    void deleteById(String id);
}
