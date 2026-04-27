package com.capstone.backend.api.controller;

import com.capstone.backend.api.dto.AnalyzeRequest;
import com.capstone.backend.api.dto.AnalyzeResponse;
import com.capstone.backend.service.AnalyzeService;
import jakarta.validation.Valid;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1")
public class AnalyzeController {

    private static final Logger log = LoggerFactory.getLogger(AnalyzeController.class);
    private final AnalyzeService analyzeService;

    public AnalyzeController(AnalyzeService analyzeService) {
        this.analyzeService = analyzeService;
    }

    @PostMapping("/analyze")
    public ResponseEntity<AnalyzeResponse> analyzeInbody(@Valid @RequestBody AnalyzeRequest request) {
        log.info("인바디 분석 요청 수신 - Client Version: {}", request.metadata().clientVersion());

        AnalyzeResponse response = analyzeService.processAnalysis(request);

        return ResponseEntity.ok(response);
    }
}