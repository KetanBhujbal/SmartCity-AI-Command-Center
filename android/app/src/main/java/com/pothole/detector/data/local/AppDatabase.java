package com.pothole.detector.data.local;

import android.content.Context;
import androidx.annotation.NonNull;
import androidx.room.Database;
import androidx.room.Room;
import androidx.room.RoomDatabase;
import androidx.room.migration.Migration;
import androidx.sqlite.db.SupportSQLiteDatabase;

@Database(entities = {DetectionEntity.class}, version = 4, exportSchema = false)
public abstract class AppDatabase extends RoomDatabase {
    public abstract DetectionDao detectionDao();

    public static final Migration MIGRATION_3_4 = new Migration(3, 4) {
        @Override
        public void migrate(@NonNull SupportSQLiteDatabase db) {
            db.execSQL("ALTER TABLE detection_history ADD COLUMN complaintType TEXT NOT NULL DEFAULT 'POTHOLE'");
            db.execSQL("ALTER TABLE detection_history ADD COLUMN wasteCategory TEXT");
            db.execSQL("ALTER TABLE detection_history ADD COLUMN wasteConfidence REAL");
            db.execSQL("ALTER TABLE detection_history ADD COLUMN isManualWasteSelection INTEGER NOT NULL DEFAULT 0");
        }
    };

    private static volatile AppDatabase INSTANCE;

    public static AppDatabase getInstance(Context context) {
        if (INSTANCE == null) {
            synchronized (AppDatabase.class) {
                if (INSTANCE == null) {
                    INSTANCE = Room.databaseBuilder(
                            context.getApplicationContext(),
                            AppDatabase.class, "pothole_db"
                    ).addMigrations(MIGRATION_3_4).build();
                }
            }
        }
        return INSTANCE;
    }
}
