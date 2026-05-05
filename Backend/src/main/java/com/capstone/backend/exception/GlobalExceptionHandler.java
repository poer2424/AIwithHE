package com.capstone.backend.exception;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

import java.util.Map;

@RestControllerAdvice
public class GlobalExceptionHandler {
    private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

    @ExceptionHandler(HeValidationException.class)
    public ResponseEntity<Map<String, Object>> handleHeValidationException(HeValidationException ex) {
        log.warn("요청 검증 실패: {} - {}", ex.getCode(), ex.getMessage());
        return ResponseEntity.badRequest().body(Map.of(
                "error", Map.of(
                        "code", ex.getCode(),
                        "message", ex.getMessage(),
                        "details", Map.of()
                )
        ));
    }

    //He 추론중 타임아웃(504) 또는 실패(500)
    @ExceptionHandler(HeInferenceException.class)
    public ResponseEntity<Map<String, Object>> handleHeInferenceException(HeInferenceException ex) {
        log.error("HE 추론 시스템 에러: {} - {}", ex.getCode(), ex.getMessage());
        return ResponseEntity.status(ex.getStatus()).body(Map.of(
                "error", Map.of(
                        "code", ex.getCode(),
                        "message", ex.getMessage(),
                        "details", Map.of()
                )
        ));
    }
}
