# 시스템 사전 설계서

> **프로젝트:** 동형암호를 이용한 사생활 보호 인바디 분석 웹 서비스  
> **목적:** 개발 착수 전, 팀 전체가 합의해야 할 인터페이스·규약·정책을 정의한다.

---

## 목차

1. [전체 데이터 흐름도 (암호 파이프라인)](#1-전체-데이터-흐름도)
2. [API 명세 (REST 엔드포인트, 스키마)](#2-api-명세)
3. [공통 데이터 모델 (인바디 필드 정의)](#3-공통-데이터-모델)
4. [동형암호 파라미터 및 키 관리 정책](#4-동형암호-파라미터-및-키-관리-정책)
5. [최종 위험도 점수 스케일 및 매칭 룰](#5-최종-위험도-점수-스케일-및-매칭-룰)

---

## 1. 전체 데이터 흐름도

### 1-1. 파이프라인 개요

```
사용자(브라우저)                        서버(백엔드 + HE 추론)
─────────────                        ──────────────────
     │                                        │
     │  ① 인바디 데이터 입력 (평문)              │
     │                                        │
     │  ② 키 생성                              │
     │     SecretKey (SK) → 클라이언트 보관      │
     │     PublicKey  (PK) → 서버 전송용         │
     │     EvalKeys (RelinKey, GaloisKey)       │
     │                                        │
     │  ③ 평문 인코딩 → PK로 암호화              │
     │     plaintext → ciphertext              │
     │                                        │
     │  ④ 암호문 + EvalKeys 전송                │
     │ ──────────── POST /api/v1/analyze ──→   │
     │                                        │
     │                    ⑤ EvalKeys로 HE 추론  │
     │                       (신경망 순전파)     │
     │                       ciphertext_result │
     │                                        │
     │  ⑥ 암호문 결과 수신                       │
     │ ←──────────── 200 OK ──────────────     │
     │                                        │
     │  ⑦ SK로 복호화 → 결과 평문 획득            │
     │                                        │
     │  ⑧ 규칙 기반 솔루션 매칭 & 결과 표시        │
     └────────────────────────────────────────┘
```

### 1-2. 단계별 상세

| 단계 | 위치 | 설명 |
|------|------|------|
| ① 입력 | 프론트 | 사용자가 인바디 측정값(키, 체중, 골격근량 등)을 입력 폼에 기재 |
| ② 키 생성 | 프론트 | CKKS 스킴 기반으로 SK/PK/EvalKeys를 생성. SK는 **절대 서버에 전송하지 않음** |
| ③ 암호화 | 프론트 | 입력값을 CKKS 인코더로 plaintext 벡터로 변환 후 PK로 암호화 |
| ④ 전송 | 프론트→백 | 암호문(ciphertext)과 EvalKeys를 Base64 인코딩하여 REST API로 전송 |
| ⑤ HE 추론 | 백엔드 | EvalKeys를 이용해 암호문 상태에서 신경망 순전파 수행 (가중치는 평문, 입력만 암호문) |
| ⑥ 결과 반환 | 백→프론트 | 추론 결과 암호문을 Base64로 인코딩해 응답 |
| ⑦ 복호화 | 프론트 | SK로 결과 암호문을 복호화하여 건강 위험도 점수 획득 |
| ⑧ 솔루션 | 프론트 | 점수를 규칙 테이블에 매칭하여 건강 조언·운동·식단 추천 표시 |

### 1-3. 시퀀스 다이어그램

```mermaid
sequenceDiagram
    actor U as 사용자
    participant F as 프론트엔드 (브라우저)
    participant B as 백엔드 (REST API)
    participant HE as HE 추론 모듈

    U->>F: 인바디 데이터 입력
    F->>F: CKKS 키 생성 (SK, PK, EvalKeys)
    F->>F: 평문 인코딩 → PK 암호화
    F->>B: POST /api/v1/analyze<br/>{ciphertext, evalKeys}
    B->>B: 요청 검증, 역직렬화
    B->>HE: 암호문 + EvalKeys 전달
    HE->>HE: 암호문 신경망 순전파
    HE-->>B: 결과 암호문 반환
    B-->>F: 200 OK {resultCiphertext}
    F->>F: SK로 복호화 → 위험도 점수
    F->>F: 규칙 기반 솔루션 매칭
    F->>U: 결과 대시보드 + 건강 솔루션 표시
```

### 1-4. 보안 원칙

| 원칙 | 설명 |
|------|------|
| **SK 클라이언트 격리** | SecretKey는 브라우저 메모리에서만 존재. localStorage/sessionStorage에 저장하지 않음. 세션 종료 시 파기 |
| **서버 무지(Server-Ignorant)** | 서버는 평문 데이터를 절대 볼 수 없음. 암호문 상태에서만 연산 |
| **전송 암호화** | HTTPS(TLS 1.3) 위에서 통신. HE 암호문 자체가 암호화이지만 전송 계층도 보호 |
| **키 수명** | 한 번의 분석 세션 동안만 유효. 새 분석 시 새 키 쌍 생성 권장 |

---

## 2. API 명세

### 2-1. 기본 정보

| 항목 | 값 |
|------|-----|
| Base URL | `https://{host}/api/v1` |
| Content-Type | `application/json` |
| 인코딩 | 바이너리 데이터는 **Base64** 문자열로 직렬화 |

### 2-2. 엔드포인트

#### `GET /health`

서버 상태 확인.

**Response 200:**
```json
{
  "status": "ok",
  "version": "1.0.0",
  "heModuleReady": true
}
```

---

#### `POST /analyze`

암호문을 전송하여 HE 기반 건강 분석을 요청한다.

**Request Body:**
```json
{
  "ciphertext": "<Base64 string>",
  "evalKeys": {
    "relinKeys": "<Base64 string>",
    "galoisKeys": "<Base64 string>"
  },
  "heParams": {
    "polyModulusDegree": 8192,
    "coeffModulusBits": [60, 40, 40, 60],
    "scale": 1099511627776
  },
  "metadata": {
    "fieldOrder": ["height", "weight", "skeletalMuscleMass", "bodyFatMass", "bodyFatPercentage", "bmi", "basalMetabolicRate", "totalBodyWater"],
    "clientVersion": "1.0.0"
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
|------|------|------|------|
| `ciphertext` | string (Base64) | Y | CKKS로 암호화된 인바디 벡터 |
| `evalKeys.relinKeys` | string (Base64) | Y | 재선형화 키 (곱셈 후 차수 축소) |
| `evalKeys.galoisKeys` | string (Base64) | Y | 갈루아 키 (슬롯 회전) |
| `heParams.polyModulusDegree` | integer | Y | 다항식 모듈러스 차수 |
| `heParams.coeffModulusBits` | int[] | Y | 계수 모듈러스 비트 체인 |
| `heParams.scale` | number | Y | CKKS 스케일 값 (2^40 등) |
| `metadata.fieldOrder` | string[] | Y | 암호문 슬롯에 인코딩된 필드 순서 |
| `metadata.clientVersion` | string | Y | 클라이언트 버전 (호환성 확인) |

**Response 200:**
```json
{
  "resultCiphertext": "<Base64 string>",
  "resultFieldOrder": ["obesityRisk", "muscleLoss", "metabolicRisk", "hydrationRisk", "overallScore"],
  "heContext": {
    "remainingLevel": 2,
    "scale": 1099511627776
  },
  "processingTimeMs": 4200
}
```

| 필드 | 타입 | 설명 |
|------|------|------|
| `resultCiphertext` | string (Base64) | HE 추론 결과 암호문 |
| `resultFieldOrder` | string[] | 결과 슬롯에 담긴 점수 순서 |
| `heContext.remainingLevel` | integer | 남은 모듈러스 레벨 (복호화 가능 확인용) |
| `heContext.scale` | number | 결과 스케일 |
| `processingTimeMs` | integer | 서버 추론 소요 시간 (ms) |

---

#### 에러 응답 규약

모든 에러는 아래 형식을 따른다:

```json
{
  "error": {
    "code": "HE_INFERENCE_TIMEOUT",
    "message": "HE inference exceeded maximum allowed time (60s)",
    "details": {}
  }
}
```

| HTTP 상태 | 에러 코드 | 설명 |
|-----------|----------|------|
| 400 | `INVALID_CIPHERTEXT` | 암호문 역직렬화 실패 (형식 오류, 손상) |
| 400 | `INVALID_HE_PARAMS` | HE 파라미터가 서버 지원 범위 밖 |
| 400 | `MISSING_EVAL_KEYS` | EvalKeys 누락 |
| 400 | `FIELD_ORDER_MISMATCH` | fieldOrder가 모델 입력 스펙과 불일치 |
| 413 | `PAYLOAD_TOO_LARGE` | 요청 크기 초과 (EvalKeys 포함 최대 50MB) |
| 500 | `HE_INFERENCE_FAILED` | HE 추론 중 내부 오류 |
| 504 | `HE_INFERENCE_TIMEOUT` | 추론 시간 초과 (기본 60초) |

---

## 3. 공통 데이터 모델

### 3-1. 인바디 입력 필드 정의

사용자가 입력하고, CKKS 슬롯에 인코딩되는 필드 목록.

| # | 필드명 (영문 키) | 한글명 | 타입 | 단위 | 유효 범위 | 비고 |
|---|-----------------|--------|------|------|----------|------|
| 0 | `height` | 키 | float | cm | 100.0 ~ 250.0 | |
| 1 | `weight` | 체중 | float | kg | 20.0 ~ 300.0 | |
| 2 | `skeletalMuscleMass` | 골격근량 | float | kg | 5.0 ~ 80.0 | |
| 3 | `bodyFatMass` | 체지방량 | float | kg | 1.0 ~ 150.0 | |
| 4 | `bodyFatPercentage` | 체지방률 | float | % | 2.0 ~ 60.0 | |
| 5 | `bmi` | 체질량지수 | float | kg/m² | 10.0 ~ 60.0 | 서버에서도 검증 가능 |
| 6 | `basalMetabolicRate` | 기초대사량 | float | kcal | 500 ~ 5000 | |
| 7 | `totalBodyWater` | 체수분량 | float | L | 10.0 ~ 80.0 | |

### 3-2. 정규화 규약

HE 신경망 입력의 수치 안정성을 위해 **Min-Max 정규화**를 적용한다.

```
x_norm = (x - min) / (max - min)    →  결과 범위: [0, 1]
```

| 필드 | min | max |
|------|-----|-----|
| height | 100.0 | 250.0 |
| weight | 20.0 | 300.0 |
| skeletalMuscleMass | 5.0 | 80.0 |
| bodyFatMass | 1.0 | 150.0 |
| bodyFatPercentage | 2.0 | 60.0 |
| bmi | 10.0 | 60.0 |
| basalMetabolicRate | 500 | 5000 |
| totalBodyWater | 10.0 | 80.0 |

> **중요:** 정규화는 **프론트엔드에서 암호화 전에** 수행한다. AI·HE팀은 학습 시 동일한 min/max를 사용해야 한다.

### 3-3. CKKS 슬롯 배치

8개 필드를 CKKS 슬롯 0~7에 순서대로 패킹한다.

```
slot[0] = height_norm
slot[1] = weight_norm
slot[2] = skeletalMuscleMass_norm
slot[3] = bodyFatMass_norm
slot[4] = bodyFatPercentage_norm
slot[5] = bmi_norm
slot[6] = basalMetabolicRate_norm
slot[7] = totalBodyWater_norm
slot[8..N-1] = 0  (미사용 슬롯은 0으로 패딩)
```

### 3-4. 추론 결과 필드 정의

신경망 출력(복호화 후 획득)은 다음 5개 위험도 점수이다.

| # | 필드명 (영문 키) | 한글명 | 범위 | 설명 |
|---|-----------------|--------|------|------|
| 0 | `obesityRisk` | 비만 위험도 | 0.0 ~ 1.0 | 체지방 기반 비만 위험 |
| 1 | `muscleLoss` | 근손실 위험도 | 0.0 ~ 1.0 | 골격근량 부족 위험 |
| 2 | `metabolicRisk` | 대사 위험도 | 0.0 ~ 1.0 | 기초대사량 이상 위험 |
| 3 | `hydrationRisk` | 수분 부족 위험도 | 0.0 ~ 1.0 | 체수분 부족 위험 |
| 4 | `overallScore` | 종합 건강 점수 | 0.0 ~ 1.0 | 전체 건강 상태 종합 (1.0 = 최상) |

---

## 4. 동형암호 파라미터 및 키 관리 정책

### 4-1. 스킴 선정

| 항목 | 값 | 이유 |
|------|-----|------|
| **스킴** | CKKS | 실수(float) 연산이 필요하므로 근사 산술 스킴 사용 |
| **라이브러리** | OpenFHE 또는 SEAL | WASM 빌드 지원 여부에 따라 최종 결정 (3주차 PoC) |

### 4-2. 권장 파라미터 (초기 설정)

> 신경망 깊이(곱셈 횟수)에 따라 조정 필요. 아래는 **2~3층 네트워크** 기준 초기값.

| 파라미터 | 값 | 설명 |
|----------|----|------|
| `polyModulusDegree` (N) | **8192** | 슬롯 수 = N/2 = 4096. 입력 8개에 충분 |
| `coeffModulusBits` | **[60, 40, 40, 60]** | 레벨 체인 길이 = 3 (곱셈 2회 지원) |
| `scale` | **2^40** (≈ 1.1 × 10¹²) | 소수점 약 12자리 정밀도 |
| `securityLevel` | **128-bit** | 표준 보안 수준 |

| 상황 | 조정 방향 |
|------|----------|
| 신경망 층수 증가 (곱셈 3회 이상) | coeffModulusBits에 40 추가, N을 16384로 확대 |
| 추론 시간 과다 | N 축소 검토, 모델 경량화 우선 |
| 정밀도 부족 (오차 > 허용 범위) | scale을 2^45~2^50으로 상향 |

### 4-3. 키 종류 및 역할

| 키 | 생성 위치 | 전송 | 크기 (추정) | 용도 |
|----|----------|------|------------|------|
| **SecretKey (SK)** | 프론트엔드 | **전송 금지** | ~0.1 MB | 복호화 전용. 브라우저 메모리에만 존재 |
| **PublicKey (PK)** | 프론트엔드 | 전송 불필요 | ~0.2 MB | 암호화 전용. 클라이언트만 사용 |
| **RelinKeys** | 프론트엔드 | **서버로 전송** | ~5~15 MB | 곱셈 후 암호문 차수를 줄이는 데 사용 |
| **GaloisKeys** | 프론트엔드 | **서버로 전송** | ~10~30 MB | 슬롯 회전 연산에 사용 |

### 4-4. 키 수명 정책

```
[세션 시작] ─→ 키 생성 ─→ 분석 요청 ─→ 결과 복호화 ─→ [키 파기]
                                                        │
                                    세션 종료 or 탭 닫기 시 자동 파기
```

| 정책 | 규칙 |
|------|------|
| **생성 시점** | 사용자가 "분석 시작" 버튼 클릭 시 |
| **파기 시점** | 결과 확인 완료 후, 또는 세션 종료(탭 닫기/새로고침) 시 |
| **저장 금지** | SK를 localStorage, sessionStorage, IndexedDB, Cookie에 저장하지 않음 |
| **재사용 금지** | 매 분석마다 새 키 쌍 생성. 이전 키로 새 요청 불가 |
| **서버 측** | EvalKeys는 추론 완료 즉시 메모리에서 삭제. 디스크 저장 금지 |

### 4-5. EvalKeys 전송 최적화 (검토 사항)

EvalKeys는 수십 MB에 달할 수 있어 전송 병목이 된다.

| 방안 | 설명 | 장단점 |
|------|------|--------|
| **A. 요청에 포함** | analyze API 한 번에 같이 전송 | 단순하지만 payload 거대 |
| **B. 분리 업로드** | 별도 `POST /eval-keys` → 이후 analyze에 keyId 참조 | 재전송 회피, 구현 복잡 |
| **C. 압축 전송** | gzip/zstd 압축 후 전송 | 30~50% 절감 가능, 양쪽 압축/해제 필요 |

> **초기 구현:** 방안 A + C (gzip 압축 포함 단일 전송)로 시작하고, 성능 이슈 시 방안 B 도입.

---

## 5. 최종 위험도 점수 스케일 및 매칭 룰

### 5-1. 점수 스케일

신경망 출력은 시그모이드 근사를 통해 **0.0 ~ 1.0** 범위로 정규화된다.

| 점수 구간 | 등급 | 라벨 | 색상 코드 |
|-----------|------|------|----------|
| 0.00 ~ 0.20 | 1 (최상) | 매우 양호 | `#22C55E` (녹색) |
| 0.21 ~ 0.40 | 2 (양호) | 양호 | `#84CC16` (연두) |
| 0.41 ~ 0.60 | 3 (보통) | 주의 | `#EAB308` (노란) |
| 0.61 ~ 0.80 | 4 (경고) | 경고 | `#F97316` (주황) |
| 0.81 ~ 1.00 | 5 (위험) | 위험 | `#EF4444` (빨강) |

> **종합 점수(`overallScore`)는 반대:** 1.0이 최상, 0.0이 최악.  
> UI에서는 (1 - overallScore)로 변환하여 동일 등급표에 매핑한다.

### 5-2. 카테고리별 매칭 룰

#### 비만 위험도 (`obesityRisk`)

| 등급 | 판정 | 솔루션 키워드 |
|------|------|-------------|
| 1~2 | 정상 체지방 | 현재 식단·운동 유지 권장 |
| 3 | 경계 과체중 | 유산소 운동 주 3회, 식이섬유 섭취 증가 |
| 4 | 과체중 | 칼로리 제한 식단, 유산소 주 5회 + 근력 주 2회 |
| 5 | 비만 | 전문가 상담 권고, 저탄수화물 식단, 체계적 운동 프로그램 |

#### 근손실 위험도 (`muscleLoss`)

| 등급 | 판정 | 솔루션 키워드 |
|------|------|-------------|
| 1~2 | 근육량 양호 | 현재 운동 루틴 유지 |
| 3 | 근육량 부족 경계 | 단백질 섭취 증가 (체중 kg당 1.2g), 근력 운동 주 3회 |
| 4 | 근육량 부족 | 고단백 식단 (체중 kg당 1.5g), 근력 운동 주 4회, 분할 운동 |
| 5 | 심각한 근손실 | 전문가 상담 권고, 체계적 근력 프로그램, 보충제 검토 |

#### 대사 위험도 (`metabolicRisk`)

| 등급 | 판정 | 솔루션 키워드 |
|------|------|-------------|
| 1~2 | 대사 정상 | 규칙적 식사·수면 유지 |
| 3 | 대사 저하 경계 | 식사 간격 규칙화, 가벼운 운동 습관화 |
| 4 | 대사 저하 | 근력 운동 병행 (기초대사량 향상), 수면 질 개선 |
| 5 | 대사 이상 | 전문가 상담 권고, 종합 생활습관 개선 필요 |

#### 수분 부족 위험도 (`hydrationRisk`)

| 등급 | 판정 | 솔루션 키워드 |
|------|------|-------------|
| 1~2 | 수분 상태 양호 | 현재 수분 섭취 유지 |
| 3 | 경미한 부족 | 일일 수분 섭취량 2L 이상 권장 |
| 4 | 수분 부족 | 수분 섭취 알림 설정, 전해질 보충 고려 |
| 5 | 심각한 탈수 경계 | 즉시 수분 보충, 지속 시 전문가 상담 |

### 5-3. 종합 점수 요약 룰

```
종합 등급 = grade(1 - overallScore)

if 종합 등급 ≤ 2:
    메시지 = "전반적으로 건강 상태가 양호합니다."
elif 종합 등급 == 3:
    메시지 = "일부 항목에서 관리가 필요합니다. 아래 항목을 확인하세요."
elif 종합 등급 ≥ 4:
    메시지 = "건강 관리에 주의가 필요합니다. 전문가 상담을 권장합니다."
```

### 5-4. UI 표시 규칙

| 규칙 | 설명 |
|------|------|
| **우선순위** | 등급이 높은(위험한) 카테고리를 상단에 표시 |
| **하이라이트** | 등급 4~5 카테고리는 경고 배지 표시 |
| **솔루션 카드** | 등급 3 이상인 카테고리만 상세 솔루션 카드를 펼쳐 표시 |
| **종합 대시보드** | 종합 점수 게이지 + 카테고리별 레이더 차트로 시각화 |

---

## 변경 이력

| 날짜 | 버전 | 변경 내용 |
|------|------|----------|
| 2026-03-26 | 0.1 | 초안 작성 |
