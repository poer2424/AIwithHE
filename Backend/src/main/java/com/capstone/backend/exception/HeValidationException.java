package com.capstone.backend.exception;

public class HeValidationException extends RuntimeException {
    private final String code;

    public HeValidationException(String code, String message) {
        super(message);
        this.code = code;
    }

    public String getCode() {
        return code;
    }
}
