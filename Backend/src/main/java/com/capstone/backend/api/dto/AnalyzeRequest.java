package com.capstone.backend.api.dto;

import jakarta.validation.constraints.NotNull;

import java.util.List;

public record AnalyzeRequest(
       @NotNull(message = "MISSING_CIPHERTEXT") String ciphertext,
       @NotNull(message = "MISSING_EVAL_KEYS") EvalKeys evalKeys,
       @NotNull(message = "MISSING_HE_PARAM") HeParams heParams,
       @NotNull(message = "MISSING_METADATA") Metadata metadata
) {
    public record EvalKeys(
            @NotNull(message = "MISSING_PUBLIC_KEY")  String publicKey,
            @NotNull(message = "MISSING_RELIN_KEYS")  String relinKeys,
            @NotNull(message = "MISSING_GALOIS_KEYS") String galoisKeys
    ) {}
    public record HeParams(
            int polyModulusDegree,
            List<Integer> coeffModulusBits,
            long scale
    ){}
    public record Metadata(
            List<String> fieldOrder,
            String clientVersion
    ){}
}
