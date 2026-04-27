package com.capstone.backend.he;


import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

@Service
public class HeInferenceService {
    private static final Logger log = LoggerFactory.getLogger(HeInferenceService.class);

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
}
