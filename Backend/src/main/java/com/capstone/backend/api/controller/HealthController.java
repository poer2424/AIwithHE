package com.capstone.backend.api.controller;

import com.capstone.backend.api.dto.HealthResponse;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1")
public class HealthController {

    @GetMapping("/health")
    public HealthResponse checkHealth() {

        // 주의 : 아직 HeModule 연동이 어떻게 될지 모르므로 true 값으로 하드코딩하였습니다.
        return new HealthResponse("ok", "1.0.0", true);
    }
}
