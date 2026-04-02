package com.capstone.backend.api.controller;


import com.capstone.backend.api.dto.AnalyzeRequest;
import com.capstone.backend.api.dto.AnalyzeResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/v1")
public class AnalyzeController {

    private static final Logger log = LoggerFactory.getLogger(AnalyzeController.class);

    @PostMapping("/analyze")
    public ResponseEntity<AnalyzeResponse> AnalyzeInbody(@RequestBody AnalyzeRequest request) {
        long startTime = System.currentTimeMillis();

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

}
