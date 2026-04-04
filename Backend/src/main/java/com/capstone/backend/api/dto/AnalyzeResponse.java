package com.capstone.backend.api.dto;

import java.util.List;

public record AnalyzeResponse (
        String resultCiphertext,
        List<String> resultFieldOrder,
        HeContext heContext,
        long processingTimeMs
) {
    public record HeContext (
            int remainingLevel,
            long scale
    ) {}
}
