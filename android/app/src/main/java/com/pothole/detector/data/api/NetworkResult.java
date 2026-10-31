package com.pothole.detector.data.api;

/**
 * Generic wrapper for API call states: LOADING, SUCCESS, ERROR.
 * Used with LiveData to drive UI state machines.
 */
public class NetworkResult<T> {

    public enum Status { LOADING, SUCCESS, ERROR }

    public final Status status;
    public final T      data;
    public final String message;
    public final int    code;    // HTTP code when available, 0 otherwise

    private NetworkResult(Status status, T data, String message, int code) {
        this.status  = status;
        this.data    = data;
        this.message = message;
        this.code    = code;
    }

    public static <T> NetworkResult<T> loading() {
        return new NetworkResult<>(Status.LOADING, null, null, 0);
    }

    public static <T> NetworkResult<T> success(T data) {
        return new NetworkResult<>(Status.SUCCESS, data, null, 200);
    }

    public static <T> NetworkResult<T> error(String message, int code) {
        return new NetworkResult<>(Status.ERROR, null, message, code);
    }

    public static <T> NetworkResult<T> error(String message) {
        return error(message, 0);
    }

    public boolean isLoading() { return status == Status.LOADING; }
    public boolean isSuccess() { return status == Status.SUCCESS; }
    public boolean isError()   { return status == Status.ERROR; }

    @Override
    public String toString() {
        return "NetworkResult{" + status + ", msg=" + message + ", code=" + code + "}";
    }
}
