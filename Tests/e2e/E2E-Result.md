# E2E 통합 테스트 결과 (실제 풀스택 구동)

> **실행일:** 2026-05-31
> **드라이버:** `Tests/e2e/e2e_driver.mjs` (프론트 node-seal crypto를 Node.js로 재현)
> **구성:** HE 서버(FastAPI:8001) + 백엔드(Spring Boot:8077) + node-seal 클라이언트
> **입력:** 임의 인바디 값 (키178·체중82·골격근35·체지방18·체지방률22·BMI25.9·BMR1700·체수분42)

## 실행 흐름 (전 구간 동작 확인)

| 단계 | 결과 |
|---|---|
| node-seal 키 생성 (CKKS 16384/[60,40,40,40,60]/2^40) | ✓ |
| 입력 정규화 + 암호화 | ✓ (ciphertext 1.1MB) |
| `POST /api/v1/analyze` → 백엔드 → HE 서버 → 응답 | ✓ **HTTP 200 (7.5초)** |
| 응답 파싱 (5개 청크, remainingLevel=2) | ✓ |
| node-seal SK로 결과 복호화 | ✓ (예외 없음) |

→ **파이프라인은 기계적으로 전 구간 통합 동작** (서비스 연결·직렬화·역직렬화·복호화 모두 성공).

## ❌ 핵심 결함: 복호화 결과가 garbage

| 출력 | 복호화 raw 값 | 기대 |
|---|---|---|
| obesityRisk | -5.27e+6 | [0,1] |
| muscleLoss | +3.35e+7 | [0,1] |
| metabolicRisk | -7.87e+6 | [0,1] |
| hydrationRisk | -8.45e+5 | [0,1] |
| overallScore | +1.72e+7 | [0,1] |

복호화는 성공하나 값이 **10^6~10^7 규모의 garbage** (정상 범위 [0,1]에서 완전 이탈).

## 원인 진단 (코드 확인)

`AI-HE/HE-Inference/server.py`가 **클라이언트의 relin/galois 키를 무시하고 서버가 자체 키를 새로 생성**:
```python
ctx.generate_relin_keys()    # ← 서버 SK 기반 새 키
ctx.generate_galois_keys()
...
engine.forward(context_bytes, ciphertext_bytes, None, None)  # ← 클라 키 None 전달
```
- 클라이언트 암호문은 **클라이언트 SK**로 암호화됨
- 서버는 **서버 SK 기반 relin 키**로 square()/relinearize() 수행 → **키 불일치**
- 결과 암호문을 클라이언트 SK로 복호화 → 수학적으로 무효 → garbage

이는 이슈 #20이 명시한 **핵심 난제(P1: "TenSEAL에 외부 연산키를 삽입하는 API가 없음")** 의 실증이다. 현재 server.py는 이 문제를 우회하지 못하고 자체 키 생성으로 대체해 정확성이 깨진 상태.

## ⚠ 부수 관찰

- **Galois 키 = 148.4MB** — 이슈 #20 P5의 "연산키 전송 병목(30s~1분)" 실증. 전송·압축 최적화 필수.
- 백엔드 기본 포트 8000이 머신의 다른 프로세스와 충돌 → 8077로 우회 기동.

## 결론

- **통합 배선(서비스 연결·계약·직렬화)은 정상** — 프론트↔백엔드↔HE 서버 경로가 실제로 연결되어 200 응답·복호화까지 도달.
- **암호학적 정확성은 미달** — node-seal↔TenSEAL 키 삽입 문제(이슈 P1)가 미해결이라 결과가 garbage.
- **발표 포지셔닝**: "풀스택 통합 경로는 동작 확인, 단 cross-library 키 호환(TenSEAL 외부키 삽입)이 미해결이라 정확한 추론값 산출은 후속 과제" — 정직하게.

## 후속 과제 (정확성 복구)

1. **클라이언트 키 사용** — server.py가 클라이언트 relin/galois(SEAL-native)를 TenSEAL 컨텍스트에 삽입. 단 TenSEAL 외부키 삽입 API 부재(P1)가 근본 장벽.
2. **단일 SEAL 스택 통일** — 이슈 #20 한계점대로 node-seal↔TenSEAL 이원화 대신 단일 스택 또는 자체 로직.
3. **Galois 키 경량화** — 필요한 회전 step만 생성, 압축·세션 캐시.

## 재현
```bash
# 1. HE 서버
cd AI-HE/HE-Inference && python server.py        # :8001
# 2. 백엔드 (HE URL·포트 지정)
cd Backend && java -jar target/backend-0.0.1-SNAPSHOT.jar \
  --server.port=8077 --he.server.url=http://localhost:8001/api/inference
# 3. E2E 드라이버
node Tests/e2e/e2e_driver.mjs http://localhost:8077/api/v1
```
