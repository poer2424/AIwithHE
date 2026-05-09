package com.capstone.backend.api.dto;

import jakarta.validation.constraints.NotNull;

import java.util.List;

public record AnalyzeRequest(
       @NotNull(message = "MISSING_CIPHERTEXT") String ciphertext,
       @NotNull(message = "MISSING_EVAL_KEYS") Evalkeys evalkeys,
       @NotNull(message = "MISSING_HE_PARAM") Heparam heparam,
       @NotNull(message = "MISSING_METADATA") Metadata metadata
) {
    public record Evalkeys(
            @NotNull(message = "MISSING_RELIN_KEYS") String relinkeys,
            @NotNull(message = "MISSING_GALOIS_KEYS") String galoiskeys
    ) {}
    public record Heparam(
            int polyModulusDegree,
            List<Integer> coeffModulusBits,
            long scale
    ){}
    public record Metadata(
            List<String> fieldOrder,
            String clientVersion
    ){}
}
