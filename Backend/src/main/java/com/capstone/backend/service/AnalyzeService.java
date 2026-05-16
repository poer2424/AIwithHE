package com.capstone.backend.service;

import com.capstone.backend.api.dto.AnalyzeRequest;
import com.capstone.backend.api.dto.AnalyzeResponse;
import com.capstone.backend.exception.HeInferenceException;
import com.capstone.backend.exception.HeValidationException;
import com.capstone.backend.he.HeInferenceService;
import com.capstone.backend.he.HeRequest;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;

import java.util.Base64;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

@Service
public class AnalyzeService {
    private static final Logger log = LoggerFactory.getLogger(AnalyzeService.class);
    private static final List<String> EXPECTED_FIELD_ORDER = List.of(
            "height", "weight", "skeletalMuscleMass", "bodyFatMass",
            "bodyFatPercentage", "bmi", "basalMetabolicRate", "totalBodyWater"
    );

    private final HeInferenceService heInferenceService;

    public AnalyzeService(HeInferenceService heInferenceService) {
        this.heInferenceService = heInferenceService;
    }

    public AnalyzeResponse processAnalysis(AnalyzeRequest request) {
        long startTime = System.currentTimeMillis();

        // 1. 검증
        validateRequest(request);

        // 2. Base64 역직렬화
        byte[] cipherBytes = decodeBase64(request.ciphertext(), "ciphertext");
        AnalyzeRequest.HeParams src = request.heParams();
        HeRequest.HeParams heParams = new HeRequest.HeParams(
                src.polyModulusDegree(), src.coeffModulusBits(), src.scale());

        boolean useClientContext = request.tensealContextBlob() != null
                && !request.tensealContextBlob().isBlank();

        final byte[] contextBlobBytes;
        final byte[] relinBytes;
        final byte[] galoisBytes;

        if (useClientContext) {
            contextBlobBytes = decodeBase64(request.tensealContextBlob(), "tensealContextBlob");
            relinBytes = new byte[0];
            galoisBytes = new byte[0];
            log.info("클라이언트 TenSEAL context. Cipher: {}B, Context: {}B",
                    cipherBytes.length, contextBlobBytes.length);
        } else {
            contextBlobBytes = null;
            relinBytes = decodeBase64(request.evalKeys().relinKeys(), "relinKeys");
            galoisBytes = decodeBase64(request.evalKeys().galoisKeys(), "galoisKeys");
            log.info("레거시 EvalKeys. Cipher: {}B, Relin: {}B, Galois: {}B",
                    cipherBytes.length, relinBytes.length, galoisBytes.length);
        }

        byte[] resultCipherBytes;
        try {
            resultCipherBytes = CompletableFuture.supplyAsync(() -> {
                if (contextBlobBytes != null) {
                    return heInferenceService.runInferenceWithClientContext(
                            cipherBytes, contextBlobBytes, heParams);
                }
                return heInferenceService.runInference(cipherBytes, relinBytes, galoisBytes, heParams);
            }).orTimeout(60, TimeUnit.SECONDS).join();

        } catch (CompletionException e) {
            Throwable cause = e.getCause();
            if (cause instanceof TimeoutException) {
                // 60초 초과 시 504 Timeout 발생
                throw new HeInferenceException(HttpStatus.GATEWAY_TIMEOUT, "HE_INFERENCE_TIMEOUT", "HE 추론 시간(60초)을 초과했습니다.");
            }
            // 실제 원인(HTTP 응답 본문, 연결 실패, TenSEAL 예외 등)은 메시지가 숨겨지므로 반드시 로깅
            log.error("HE 추론 비동기 작업 실패 — 원인: {}", cause != null ? cause.getMessage() : e.getMessage(), cause != null ? cause : e);
            throw new HeInferenceException(HttpStatus.INTERNAL_SERVER_ERROR, "HE_INFERENCE_FAILED", "HE 모듈 내부 연산 중 오류가 발생했습니다.");
        }

        // 4. 결과를 다시 Base64로 인코딩
        String resultCiphertextBase64 = Base64.getEncoder().encodeToString(resultCipherBytes);

        // 5. 응답 객체 조립
        AnalyzeResponse.HeContext heContext = new AnalyzeResponse.HeContext(2, 1099511627776L);
        return new AnalyzeResponse(
                resultCiphertextBase64,
                List.of("obesityRisk", "muscleLoss", "metabolicRisk", "hydrationRisk", "overallScore"),
                heContext,
                System.currentTimeMillis() - startTime
        );
    }

    private void validateRequest(AnalyzeRequest request) {
        if (!EXPECTED_FIELD_ORDER.equals(request.metadata().fieldOrder())) {
            throw new HeValidationException("FIELD_ORDER_MISMATCH", "입력 필드 순서가 서버 스펙과 불일치합니다.");
        }
        if (request.heParams().polyModulusDegree() != 16384) {
            throw new HeValidationException("INVALID_HE_PARAMS", "지원하지 않는 polyModulusDegree 입니다.");
        }
        if (!List.of(60, 40, 40, 40, 60).equals(request.heParams().coeffModulusBits())) {
            throw new HeValidationException("INVALID_HE_PARAMS", "지원하지 않는 coeffModulusBits 체인입니다.");
        }
    }

    private byte[] decodeBase64(String base64String, String fieldName) {
        try {
            return Base64.getDecoder().decode(base64String);
        } catch (IllegalArgumentException e) {
            throw new HeValidationException("INVALID_CIPHERTEXT", fieldName + "의 Base64 역직렬화에 실패했습니다.");
        }
    }
}