package com.capstone.backend.config;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Primary;
import tools.jackson.core.StreamReadConstraints;
import tools.jackson.core.json.JsonFactory;
import tools.jackson.databind.json.JsonMapper;

@Configuration
public class JacksonConfig {

    private static final int MAX_JSON_STRING_CHARS = Integer.MAX_VALUE;

    static {
        StreamReadConstraints.overrideDefaultStreamReadConstraints(
                StreamReadConstraints.builder()
                        .maxStringLength(MAX_JSON_STRING_CHARS)
                        .build()
        );
    }

    @Bean
    @Primary
    public JsonMapper jsonMapper() {
        JsonFactory factory = JsonFactory.builder()
                .streamReadConstraints(
                        StreamReadConstraints.builder()
                                .maxStringLength(MAX_JSON_STRING_CHARS)
                                .build()
                )
                .build();
        return JsonMapper.builder(factory).build();
    }
}