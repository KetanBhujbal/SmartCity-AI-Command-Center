package com.pothole.detector.di;

import android.content.Context;
import androidx.room.Room;
import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.pothole.detector.data.HeartbeatManager;
import com.pothole.detector.data.api.ApiConfig;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.DynamicUrlInterceptor;
import com.pothole.detector.data.detector.TFLiteDetector;
import com.pothole.detector.data.local.AppDatabase;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.data.local.DetectionDao;
import dagger.Module;
import dagger.Provides;
import dagger.hilt.InstallIn;
import dagger.hilt.android.qualifiers.ApplicationContext;
import dagger.hilt.components.SingletonComponent;
import okhttp3.OkHttpClient;
import okhttp3.logging.HttpLoggingInterceptor;
import retrofit2.Retrofit;
import retrofit2.converter.gson.GsonConverterFactory;
import javax.inject.Singleton;
import java.util.concurrent.TimeUnit;

@Module
@InstallIn(SingletonComponent.class)
public class AppModule {

    // ── Gson ──────────────────────────────────────────────────────────────────
    @Provides @Singleton
    public static Gson provideGson() {
        return new GsonBuilder()
                .setDateFormat("yyyy-MM-dd'T'HH:mm:ss")
                .serializeNulls()
                .create();
    }

    // ── OkHttpClient (with dynamic URL interceptor + logging) ─────────────────
    @Provides @Singleton
    public static OkHttpClient provideOkHttpClient(DynamicUrlInterceptor dynamicUrl) {
        HttpLoggingInterceptor logging = new HttpLoggingInterceptor();
        logging.setLevel(HttpLoggingInterceptor.Level.BODY);

        return new OkHttpClient.Builder()
                .addInterceptor(dynamicUrl)   // rewrites host per request
                .addInterceptor(logging)       // logs request/response bodies
                .connectTimeout(30, TimeUnit.SECONDS)
                .readTimeout(60, TimeUnit.SECONDS)    // image upload can be slow
                .writeTimeout(60, TimeUnit.SECONDS)
                .retryOnConnectionFailure(true)
                .build();
    }

    // ── Retrofit ──────────────────────────────────────────────────────────────
    // Base URL is a placeholder — DynamicUrlInterceptor replaces host at runtime.
    @Provides @Singleton
    public static Retrofit provideRetrofit(OkHttpClient client, Gson gson) {
        return new Retrofit.Builder()
                .baseUrl("http://localhost/")          // overridden by DynamicUrlInterceptor
                .client(client)
                .addConverterFactory(GsonConverterFactory.create(gson))
                .build();
    }

    // ── ApiService ────────────────────────────────────────────────────────────
    @Provides @Singleton
    public static ApiService provideApiService(Retrofit retrofit) {
        return retrofit.create(ApiService.class);
    }

    // ── AuthPrefs ─────────────────────────────────────────────────────────────
    @Provides @Singleton
    public static AuthPrefs provideAuthPrefs(@ApplicationContext Context ctx) {
        return new AuthPrefs(ctx);
    }

    // ── HeartbeatManager ──────────────────────────────────────────────────────
    @Provides @Singleton
    public static HeartbeatManager provideHeartbeatManager(
            ApiService apiService,
            AuthPrefs authPrefs
    ) {
        return new HeartbeatManager(apiService, authPrefs);
    }

    // ── Room Database ─────────────────────────────────────────────────────────
    @Provides @Singleton
    public static AppDatabase provideDatabase(@ApplicationContext Context ctx) {
        return Room.databaseBuilder(ctx, AppDatabase.class, "pothole_db")
                .addMigrations(AppDatabase.MIGRATION_3_4)
                .build();
    }

    @Provides @Singleton
    public static DetectionDao provideDetectionDao(AppDatabase db) {
        return db.detectionDao();
    }

    // ── TFLite Detector ───────────────────────────────────────────────────────
    @Provides @Singleton
    public static TFLiteDetector provideTFLiteDetector(@ApplicationContext Context ctx) {
        return new TFLiteDetector(ctx);
    }
}
