package com.capstone.backend.exception;

import org.springframework.http.HttpStatus;

public class HeInferenceException extends RuntimeException {
    private final HttpStatus status;
    private final String code;

    public HeInferenceException(HttpStatus status, String code, String message) {
        super(message);
        this.status = status;
        this.code = code;
    }

    public HttpStatus getStatus() { return status; }
    public String getCode() { return code; }
}