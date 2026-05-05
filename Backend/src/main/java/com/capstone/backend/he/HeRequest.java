package com.capstone.backend.he;

// HE 서버로 보낼 요청 DTO
public record HeRequest(
        String ciphertext,
        String relinKeys,
        String galoisKeys
) {}