package com.capstone.backend.he;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.converter.json.JacksonJsonHttpMessageConverter;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;
import tools.jackson.databind.json.JsonMapper;

import java.util.Base64;

@Service
public class HeInferenceService {
    private static final Logger log = LoggerFactory.getLogger(HeInferenceService.class);
    private final RestClient restClient;

    //todo: 실제 he모듈 서버주소 기입해야됨.
    @Value("${he.server.url:http://localhost:8000/api/inference}")
    private String heServerUrl;

    public HeInferenceService(JsonMapper jsonMapper) {
        this.restClient = RestClient.builder()
                .configureMessageConverters(builder -> builder
                        .registerDefaults()
                        .withJsonConverter(new JacksonJsonHttpMessageConverter(jsonMapper)))
                .build();
    }

    //테스트용 mock 호출 메소드입니다.
    public byte[] runInferenceMock(byte[] ciphertext, byte[] relinKeys, byte[] galoisKeys) {
        log.info("Mock He 추론 모듈 실행, 5초 대기 시뮬레이션");
        try {
            //실제 추론간처럼 약간의 딜레이 부여
            Thread.sleep(5000);
        } catch (InterruptedException e){
            Thread.currentThread().interrupt();
        }
        //프론트엔드가 복호화 테스트를 할 수 있도록 임의의 더미바이트 배열 변혼
        return "dummy_encrypted_result_bytes".getBytes();
    }

    public byte[] runInference(byte[] cipherBytes, byte[] relinBytes, byte[] galoisBytes, HeRequest.HeParams heParams) {
        log.info("실제 HE 추론 모듈 REST API 호출 시작 (URL: {})", heServerUrl);

        // 1. 내부 통신용 JSON Body 생성 (byte[] -> Base64)
        HeRequest requestBody = new HeRequest(
                Base64.getEncoder().encodeToString(cipherBytes),
                Base64.getEncoder().encodeToString(relinBytes),
                Base64.getEncoder().encodeToString(galoisBytes),
                heParams
        );

        // 2. 외부 HE 서버로 POST 요청 전송
        HeResponse response = restClient.post()
                .uri(heServerUrl)
                .contentType(MediaType.APPLICATION_JSON)
                .body(requestBody)
                .retrieve()
                .body(HeResponse.class);

        // 3. 응답 검증
        if (response == null || response.resultCiphertext() == null) {
            log.error("HE 모듈로부터 유효한 응답을 받지 못했습니다.");
            throw new RuntimeException("INVALID_HE_RESPONSE");
        }

        log.info("HE 추론 모듈 연산 성공 및 응답 수신 완료");

        // 4. 결과를 다시 byte[]로 디코딩하여 반환
        return Base64.getDecoder().decode(response.resultCiphertext());
    }


}
