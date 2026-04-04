package com.capstone.backend.api.controller;


import com.capstone.backend.api.dto.AnalyzeRequest;
import com.capstone.backend.api.dto.AnalyzeResponse;
import com.capstone.backend.exception.HeValidationException;
import jakarta.validation.Valid;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Base64;
import java.util.List;

@RestController
@RequestMapping("/api/v1")
public class AnalyzeController {

    private static final Logger log = LoggerFactory.getLogger(AnalyzeController.class);
    private static final List<String> EXPECTED_FIELD_ORDER = List.of(
            "height", "weight", "skeletalMuscleMass", "bodyFatMass",
            "bodyFatPercentage", "bmi", "basalMetabolicRate", "totalBodyWater"
    );

    @PostMapping("/analyze")
    public ResponseEntity<AnalyzeResponse> AnalyzeInbody(@Valid @RequestBody AnalyzeRequest request) {
        long startTime = System.currentTimeMillis();

        //1. 요청 비즈니스 로직을 검증합니다.
        validateRequest(request);

        //2. Base64 역직렬화
        byte[] cipherBytes = decodeBase64(request.ciphertext(), "ciphertext");
        byte[] relinBytes = decodeBase64(request.evalkeys().relinkeys(), "relinKeys");
        byte[] galoisBytes = decodeBase64(request.evalkeys().galoiskeys(), "galoisKeys");

        log.info("검증 및 역직렬화 완료. 데이터 크기(Bytes) - Cipher: {}, Relin: {}, Galois: {}",
                cipherBytes.length, relinBytes.length, galoisBytes.length);

        // TODO: 역직렬화된 byte[] 배열들을 HE 추론 모듈로 전달하는 로직 추가

        log.info("인바디 분석 요청 수신 - Client Version: {}", request.metadata().clientVersion());
        log.info("PolyModulusDegree: {}", request.heparam().polyModulusDegree());

        // TODO: HE 추론 모듈 연동 및 연산 로직 추가 필요
        // 현재는 문서 스펙에 맞춘 더미(Dummy) 응답을 반환합니다.
        AnalyzeResponse.HeContext heContext = new AnalyzeResponse.HeContext(
                2,
                1099511627776L
        );

        AnalyzeResponse response = new AnalyzeResponse(
                "dummyresultCiphertextBase64==",
                List.of("obesityRisk", "muscleLoss", "metabolicRisk", "hydrationRisk", "overallScore"),
                heContext,
                System.currentTimeMillis() - startTime
        );

        return ResponseEntity.ok(response);
    }

    private void validateRequest(AnalyzeRequest request) {
        // 필드 순서 검증
        if (!EXPECTED_FIELD_ORDER.equals(request.metadata().fieldOrder())) {
            throw new HeValidationException("FIELD_ORDER_MISMATCH", "입력 필드 순서가 서버 스펙과 불일치합니다.");
        }

        // HE 파라미터 검증 (문서상 초기 권장 파라미터 기준)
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
