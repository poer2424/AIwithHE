package com.capstone.backend.api.dto;

public record HealthResponse(
        String status,
        String version,
        boolean heModuleReady
) {
}