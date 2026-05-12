# InBody HE Analysis API Specification

본 문서는 동형암호(HE) 기반 사생활 보호 인바디 분석 서비스의 API 명세서입니다.

---

## 1. Frontend → Backend

- **Base URL:** `http://localhost:8080/api/v1`
- **Content-Type:** `application/json`
- **Encoding:** Binary 데이터(암호문, 키)는 **Base64** 문자열로 처리

---

### [GET] 서버 상태 확인 (Health Check)

- **Endpoint:** `/health`
- **Method:** `GET`

#### Response Body

| 필드명 | 타입 | 설명 |
| :--- | :--- | :--- |
| `status` | String | 서버 상태 (`"ok"`) |
| `version` | String | API 버전 |
| `heModuleReady` | Boolean | HE 추론 모듈 연결 상태 |

**Example Response:**
```json
{
  "status": "ok",
  "version": "1.0.0",
  "heModuleReady": true
}
```

---

### [POST] 인바디 분석 요청 (Analyze)

- **Endpoint:** `/analyze`
- **Method:** `POST`

#### Request Body

| 필드명 | 타입 | 필수 | 설명 |
| :--- | :--- | :--- | :--- |
| `ciphertext` | String | Y | CKKS로 암호화된 인바디 데이터 (Base64) |
| `evalKeys` | Object | Y | 연산용 키 세트 |
| `evalKeys.relinKeys` | String | Y | 재선형화 키 (Base64) |
| `evalKeys.galoisKeys` | String | Y | 갈루아 키 (Base64) |
| `heParams` | Object | Y | HE 연산 파라미터 |
| `heParams.polyModulusDegree` | Integer | Y | 다항식 차수 (16384 고정) |
| `heParams.coeffModulusBits` | List\<Integer\> | Y | 계수 모듈러스 비트 체인 (`[60,40,40,40,60]` 고정) |
| `heParams.scale` | Long | Y | CKKS 스케일 값 (2^40 = 1099511627776) |
| `metadata` | Object | Y | 메타데이터 |
| `metadata.fieldOrder` | List\<String\> | Y | 암호문에 인코딩된 필드 순서 |
| `metadata.clientVersion` | String | Y | 클라이언트 버전 (예: `"2.0.0"`) |

**Example Request:**
```json
{
  "ciphertext": "<Base64>",
  "evalKeys": {
    "relinKeys": "<Base64>",
    "galoisKeys": "<Base64>"
  },
  "heParams": {
    "polyModulusDegree": 16384,
    "coeffModulusBits": [60, 40, 40, 40, 60],
    "scale": 1099511627776
  },
  "metadata": {
    "fieldOrder": ["height", "weight", "skeletalMuscleMass", "bodyFatMass", "bodyFatPercentage", "bmi", "basalMetabolicRate", "totalBodyWater"],
    "clientVersion": "2.0.0"
  }
}
```

#### Response Body

| 필드명 | 타입 | 설명 |
| :--- | :--- | :--- |
| `resultCiphertext` | String | 분석 결과 암호문 (Base64) |
| `resultFieldOrder` | List\<String\> | 결과 암호문의 슬롯별 필드 순서 |
| `heContext` | Object | 결과 암호문의 HE 상태 정보 |
| `heContext.remainingLevel` | Integer | 남은 연산 가능 레벨 |
| `heContext.scale` | Long | 결과 데이터의 스케일 |
| `processingTimeMs` | Long | 서버측 처리 소요 시간 (ms) |

**Example Response:**
```json
{
  "resultCiphertext": "<Base64>",
  "resultFieldOrder": ["obesityRisk", "muscleLoss", "metabolicRisk", "hydrationRisk", "overallScore"],
  "heContext": {
    "remainingLevel": 2,
    "scale": 1099511627776
  },
  "processingTimeMs": 4200
}
```

---

### 에러 코드 정의

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Error description message"
  }
}
```

| HTTP 상태 | 에러 코드 | 설명 |
| :--- | :--- | :--- |
| 400 | `INVALID_CIPHERTEXT` | 암호문 역직렬화 실패 또는 데이터 손상 |
| 400 | `INVALID_HE_PARAMS` | 지원하지 않는 HE 파라미터 값 요청 |
| 400 | `MISSING_EVAL_KEYS` | 재선형화/갈루아 키 누락 |
| 400 | `FIELD_ORDER_MISMATCH` | 필드 순서(fieldOrder)가 서버 스펙과 불일치 |
| 413 | `PAYLOAD_TOO_LARGE` | 요청 크기 초과 (최대 100MB) |
| 500 | `HE_INFERENCE_FAILED` | HE 추론 엔진 내부 오류 |
| 504 | `HE_INFERENCE_TIMEOUT` | 추론 시간 초과 (60초) |

---

## 2. Backend → HE 모듈

- **Base URL:** `http://localhost:8000/api`
- **Content-Type:** `application/json`
- **Encoding:** Binary 데이터는 **Base64** 문자열로 처리

---

### [POST] HE 추론 요청

- **Endpoint:** `/inference`
- **Method:** `POST`

#### Request Body

| 필드명 | 타입 | 설명 |
| :--- | :--- | :--- |
| `ciphertext` | String | 암호화된 인바디 벡터 (Base64) |
| `relinKeys` | String | 재선형화 키 (Base64) |
| `galoisKeys` | String | 갈루아 키 (Base64) |

**Example Request:**
```json
{
  "ciphertext": "<Base64>",
  "relinKeys": "<Base64>",
  "galoisKeys": "<Base64>"
}
```

#### Response Body

| 필드명 | 타입 | 설명 |
| :--- | :--- | :--- |
| `resultCiphertext` | String | HE 추론 결과 암호문 — 5개 출력 슬롯을 binary packed 형태로 직렬화한 뒤 Base64 인코딩 |

**Example Response:**
```json
{
  "resultCiphertext": "<Base64>"
}
```

> **resultCiphertext 내부 포맷 (binary packed):**
> 5개의 독립 암호문(obesityRisk, muscleLoss, metabolicRisk, hydrationRisk, overallScore 순)을 아래 구조로 순차 패킹.
> ```
> [4바이트 길이(big-endian)][암호문 데이터] × 5
> ```
> 복호화는 프론트엔드에서 SK로 수행.