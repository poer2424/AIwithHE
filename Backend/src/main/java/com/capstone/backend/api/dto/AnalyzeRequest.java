package com.capstone.backend.api.dto;

import java.util.List;

public record AnalyzeRequest(
        String ciphertext,
        Evalkeys evalkeys,
        Heparam heparam,
        Metadata metadata
) {
    public record Evalkeys(
            String relinkeys,
            String galoinskeys
    ) {}
    public record Heparam(
            int polyModulusDegree,
            List<Integer> coeffModulusBits,
            long scale
    ){}
    public record Metadata(
            List<String> fieldOrder,
            int clientVersion
    ){}
}
