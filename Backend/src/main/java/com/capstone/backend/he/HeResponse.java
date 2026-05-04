package com.capstone.backend.he;

// HE 서버로부터 받을 응답 DTO
public record HeResponse(
        String resultCiphertext
) {}