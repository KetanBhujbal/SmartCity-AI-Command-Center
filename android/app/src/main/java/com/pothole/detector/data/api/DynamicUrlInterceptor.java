package com.pothole.detector.data.api;

import androidx.annotation.NonNull;
import java.io.IOException;
import javax.inject.Inject;
import javax.inject.Singleton;
import okhttp3.HttpUrl;
import okhttp3.Interceptor;
import okhttp3.Request;
import okhttp3.Response;

/**
 * OkHttp interceptor that rewrites the scheme, host, and port of every request
 * to match the currently configured base URL from ApiConfig.
 *
 * This allows the user to change the server URL in Settings at runtime without
 * requiring a Retrofit instance rebuild or app restart.
 *
 * Example:
 *   Retrofit placeholder URL: http://localhost/
 *   ApiConfig.getBaseUrl():   http://192.168.1.5:8000/
 *   Request to /api/reports/ → http://192.168.1.5:8000/api/reports/
 */
@Singleton
public class DynamicUrlInterceptor implements Interceptor {

    private final ApiConfig config;

    @Inject
    public DynamicUrlInterceptor(ApiConfig config) {
        this.config = config;
    }

    @NonNull
    @Override
    public Response intercept(@NonNull Chain chain) throws IOException {
        Request original = chain.request();
        HttpUrl newBase  = HttpUrl.parse(config.getBaseUrl());

        if (newBase == null) return chain.proceed(original);

        // Replace only scheme + host + port; keep path/query from Retrofit
        HttpUrl newUrl = original.url().newBuilder()
                .scheme(newBase.scheme())
                .host(newBase.host())
                .port(newBase.port())
                .build();

        Request newRequest = original.newBuilder()
                .url(newUrl)
                .build();

        return chain.proceed(newRequest);
    }
}
