package com.capstone.backend.he;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import tools.jackson.databind.json.JsonMapper;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Base64;

@Service
public class HeInferenceService {
    private static final Logger log = LoggerFactory.getLogger(HeInferenceService.class);

    private final JsonMapper jsonMapper;
    private final String heServerUrl;

    public HeInferenceService(
            JsonMapper jsonMapper,
            @Value("${he.server.url:http://localhost:8001/api/inference}") String heServerUrl
    ) {
        this.jsonMapper = jsonMapper;
        this.heServerUrl = stripTrailingSlash(heServerUrl == null ? "" : heServerUrl.trim());
    }

    private static String stripTrailingSlash(String u) {
        if (u.isEmpty()) {
            return "http://localhost:8001/api/inference";
        }
        int i = u.indexOf("://");
        if (i < 0) {
            return u;
        }
        int path = u.indexOf('/', i + 3);
        if (path < 0) {
            return u;
        }
        while (u.length() > path + 1 && u.endsWith("/")) {
            u = u.substring(0, u.length() - 1);
        }
        return u;
    }

    public byte[] runInferenceMock(byte[] ciphertext, byte[] relinKeys, byte[] galoisKeys) {
        log.info("Mock He 추론 모듈 실행, 5초 대기 시뮬레이션");
        try {
            Thread.sleep(5000);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        return "dummy_encrypted_result_bytes".getBytes();
    }

    public byte[] runInferenceWithClientContext(
            byte[] cipherBytes, byte[] contextBlobBytes, HeRequest.HeParams heParams) {
        log.info("HE 추론 (클라이언트 context), context={}B", contextBlobBytes.length);
        HeRequest body = new HeRequest(
                Base64.getEncoder().encodeToString(cipherBytes),
                "",
                "",
                heParams,
                Base64.getEncoder().encodeToString(contextBlobBytes)
        );
        return sendInferenceRequest(body);
    }

    public byte[] runInference(byte[] cipherBytes, byte[] relinBytes, byte[] galoisBytes, HeRequest.HeParams heParams) {
        log.info("HE 추론 (레거시 EvalKeys)");
        HeRequest body = new HeRequest(
                Base64.getEncoder().encodeToString(cipherBytes),
                Base64.getEncoder().encodeToString(relinBytes),
                Base64.getEncoder().encodeToString(galoisBytes),
                heParams,
                null
        );
        return sendInferenceRequest(body);
    }

    private byte[] sendInferenceRequest(HeRequest requestBody) {
        String json;
        try {
            json = jsonMapper.writeValueAsString(requestBody);
        } catch (tools.jackson.core.JacksonException e) {
            throw new IllegalStateException("HE 요청 JSON 직렬화 실패", e);
        }

        byte[] body = json.getBytes(StandardCharsets.UTF_8);
        String responseText = postJson(heServerUrl, body);

        HeResponse response;
        try {
            response = jsonMapper.readValue(responseText, HeResponse.class);
        } catch (tools.jackson.core.JacksonException e) {
            throw new RuntimeException("INVALID_HE_RESPONSE_JSON", e);
        }

        if (response == null || response.resultCiphertext() == null) {
            throw new RuntimeException("INVALID_HE_RESPONSE");
        }

        log.info("HE 추론 모듈 연산 성공 및 응답 수신 완료");
        return Base64.getDecoder().decode(response.resultCiphertext());
    }

    private String postJson(String urlString, byte[] bodyBytes) {
        HttpURLConnection conn = null;
        try {
            URL url = URI.create(urlString).toURL();
            conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod("POST");
            conn.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
            conn.setRequestProperty("Accept", "application/json");
            conn.setDoOutput(true);
            conn.setInstanceFollowRedirects(false);
            conn.setConnectTimeout(30_000);
            conn.setReadTimeout(300_000);
            conn.setFixedLengthStreamingMode(bodyBytes.length);

            try (OutputStream os = conn.getOutputStream()) {
                os.write(bodyBytes);
            }

            int code = conn.getResponseCode();
            if (code >= 300 && code < 400) {
                throw new RuntimeException("HE_REDIRECT_" + code + ": " + conn.getHeaderField("Location"));
            }

            String text = readBody(code >= 400 ? conn.getErrorStream() : conn.getInputStream());
            if (code >= 400) {
                log.error("HE 서버 HTTP {} — {}", code, text.length() > 2000 ? text.substring(0, 2000) + "…" : text);
                throw new RuntimeException("HE_HTTP_" + code + ": " + (text.length() > 500 ? text.substring(0, 500) : text));
            }
            return text;
        } catch (IOException e) {
            throw new RuntimeException("HE 모듈 HTTP 실패: " + e.getMessage(), e);
        } finally {
            if (conn != null) {
                conn.disconnect();
            }
        }
    }

    private static String readBody(InputStream in) throws IOException {
        if (in == null) {
            return "";
        }
        try (InputStream stream = in; ByteArrayOutputStream buf = new ByteArrayOutputStream()) {
            stream.transferTo(buf);
            return buf.toString(StandardCharsets.UTF_8);
        }
    }
}
