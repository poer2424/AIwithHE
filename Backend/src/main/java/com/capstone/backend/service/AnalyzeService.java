package com.capstone.backend.service;

import com.capstone.backend.api.dto.AnalyzeRequest;
import com.capstone.backend.api.dto.AnalyzeResponse;
import com.capstone.backend.exception.HeValidationException;
import com.capstone.backend.he.HeInferenceService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.util.Base64;
import java.util.List;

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
        byte[] relinBytes = decodeBase64(request.evalkeys().relinkeys(), "relinKeys");
        byte[] galoisBytes = decodeBase64(request.evalkeys().galoiskeys(), "galoisKeys");

        log.info("검증/역직렬화 완료. Cipher: {}B, Relin: {}B, Galois: {}B",
                cipherBytes.length, relinBytes.length, galoisBytes.length);

        // 3. HE 추론 모듈 호출 (현재는 Mock)
        byte[] resultCipherBytes = heInferenceService.runInferenceMock(cipherBytes, relinBytes, galoisBytes);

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
        if (request.heparam().polyModulusDegree() != 8192) {
            throw new HeValidationException("INVALID_HE_PARAMS", "지원하지 않는 polyModulusDegree 입니다.");
        }
        if (!List.of(60, 40, 40, 60).equals(request.heparam().coeffModulusBits())) {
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