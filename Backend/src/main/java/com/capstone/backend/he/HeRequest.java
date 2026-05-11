package com.capstone.backend.he;

import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

// HE 서버로 보낼 요청 DTO
public record HeRequest(
        String ciphertext,
        String relinKeys,
        String galoisKeys,
        HeParams heParams
) {
    public record HeParams(
            @JsonProperty("poly_modulus_degree") int polyModulusDegree,
            @JsonProperty("coeff_mod_bit_sizes") List<Integer> coeffModulusBits,
            long scale
    ) {}
}