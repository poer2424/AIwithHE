package com.capstone.backend.config;

import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Info;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class SwaggerConfig {
    @Bean
    public OpenAPI openAPI() {
        return new OpenAPI()
                .info(new Info()
                        .title("InBody HE Analysis API")
                        .description("동형암호 기반 사생활 보호 인바디 분석 웹 서비스 API 명세서")
                        .version("v1.0.0"));
    }
}
