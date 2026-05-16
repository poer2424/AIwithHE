package com.capstone.backend.he;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

@JsonInclude(JsonInclude.Include.NON_NULL)
public record HeRequest(
        String ciphertext,
        String relinKeys,
        String galoisKeys,
        HeParams heParams,
        @JsonProperty("tensealContextBlob") String tensealContextBlob
) {
    public record HeParams(
            @JsonProperty("poly_modulus_degree") int polyModulusDegree,
            @JsonProperty("coeff_mod_bit_sizes") List<Integer> coeffModulusBits,
            long scale
    ) {}
}