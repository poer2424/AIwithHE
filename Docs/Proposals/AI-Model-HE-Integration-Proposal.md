# AI 모델 설계 및 HE 엔진 연동 제안서

> **작성일:** 2026-04-19
> **대상 역할:** AI·HE-A (모델 담당)
> **검토 필요:** AI·HE-B, 백엔드, 프론트엔드
> **상태:** 제안 (미확정)
> **관련 문서:**
> - [System-Design.md](../Architecture/System-Design.md)
> - [Development-Plan-10W.md](../Weekly-Plans/Development-Plan-10W.md)
> - [AI-HE/Datasets/README.md](../../AI-HE/Datasets/README.md)

---

## 1. 배경

4주차부터 AI·HE 파트의 역할을 두 명으로 명확히 분리해야 한다. 이 문서는 그중 **A 역할(모델·정확도 담당)** 이 만들어야 할 초소형 신경망의 설계 방향과, 그 결정이 기존 설계 문서에 미치는 변동사항을 기록한다.

### 문제 정의

- **현황:** 3주차 A 작업(초경량 모델 학습 시작)이 지연되어 4주차와 병행 진행이 필요.
- **제약 1 — 곱셈 예산:** `coeffModulusBits = [60, 40, 40, 60]` → 레벨 체인 3 → **곱셈 2회만 허용**.
- **제약 2 — 라벨 불일치:** 데이터셋은 단일 `health_risk_score`(0~100)이지만 System-Design은 5개 출력(`obesityRisk`, `muscleLoss`, `metabolicRisk`, `hydrationRisk`, `overallScore`) 요구.
- **제약 3 — HE 연동 고려 부족:** Scale/level 관리, 슬롯 패킹 전략, 중간값 magnitude 통제 등 HE 고유 제약이 모델 설계에 반영돼 있지 않음.
- **제약 4 — 시간:** 캡스톤 10주, 잔여 6.5주. 디버깅 여지 확보가 정확도 최적화보다 우선.

### 설계 원칙

1. **단순함 > 최적 성능** — 디버깅 가능성을 우선한다.
2. **HE 제약을 모델 구조가 먼저 만족** — "학습 후 끼워 맞추기"가 아닌 "처음부터 HE에서 돌아갈 구조로 학습".
3. **인터페이스 우선** — A·B 간 합의가 선행되지 않으면 어떤 구현도 무의미.

---

## 2. 제안 내용

### 2.1 모델 스펙 (권장)

```
Input(8) → Linear(8→8) → Square(x²) → Linear(8→1) → [복호화 후 clip]
```

| 항목 | 값 | 비고 |
|------|-----|------|
| 입력 차원 | 8 | System-Design 슬롯 0~7 |
| 은닉층 | 1개, 뉴런 8개 | 성능 미달 시 16으로 증설 |
| 활성화 함수 | `f(x) = x²` (square) | 계수 없음, 가장 단순 |
| 출력 차원 | 1 (`overallScore`) | 나머지 4개는 프론트 룰로 파생 |
| 출력 제한 | **HE 안에서는 없음**, 복호화 후 `clip(0, 1)` | 곱셈 예산 준수 |
| 총 파라미터 수 | 81개 (8×8 + 8 + 8×1 + 1) | 상한 200개 이내 |
| 곱셈 깊이 | 2 (Square 1회 + Linear2 1회) | 예산 정확 소진 |

### 2.2 핵심 결정 사항과 근거

| 결정 항목 | 선택 | 근거 |
|-----------|------|------|
| **출력 sigmoid 처리** | 제거, 프론트에서 `clip(0,1)` | HE 파라미터 확장은 전파 비용 큼. 활성화 항등화는 비선형성 상실. 학습만 조정하면 끝 |
| **슬롯 패킹 전략** | **Tile packing** | 구현 단순성 > 성능. H=8이면 ciphertext 개수 감당 가능. Diagonal은 디버깅 난이도 치명적 |
| **출력 차원** | 단일 `overallScore` | 곱셈 예산 타이트, 데이터셋 라벨도 단일. 4개 파생은 프론트에서 룰 기반 처리 |
| **활성화 함수** | `f(x) = x²` | CryptoNets 계열 검증된 선택. 계수 0개로 학습/HE 양측 안정. degree-3은 예산 초과 |
| **은닉층 크기** | H = 8 (시작값) | 파라미터 81개, HE 연산량 통제. 성능 미달 시 H=16 증설 |
| **데이터셋** | 04_NHANES 단독 | 원본 필드 7개로 품질 최상. 2,088건이면 소형 모델에 충분. 혼합은 일관성 검증 비용 발생 |
| **가중치 포맷** | `.npz` | NumPy 표준, SEAL Python wrapper 호환, 복수 배열 패키징 용이 |
| **Regularization** | L2 (λ=1e-3) | 가중치 magnitude 통제 → CKKS 정밀도 손실 방지 |

### 2.3 Scale / Level 다이어그램 (A·B 공동 합의)

```
입력 ciphertext            (scale = 2^40, level = 3)
        │
        ├─ Linear1: × 가중치 + bias
        ├─ rescale
        ▼
                             (scale = 2^40, level = 2)
        │
        ├─ Square: x²
        ├─ rescale
        ▼
                             (scale = 2^40, level = 1)
        │
        ├─ Linear2: × 가중치 + bias
        ├─ rescale
        ▼
결과 ciphertext              (scale = 2^40, level = 0)
        │
        ├─ 프론트로 전송
        ├─ SK로 복호화
        ├─ clip(0, 1) 적용
        ▼
overallScore (float)
```

> `heContext.remainingLevel = 0` 상태로 반환. 복호화는 가능하지만 추가 HE 연산 불가.

### 2.4 가중치 파일 포맷 (`weights.npz`)

```
weights.npz
├── W1           : float64, shape (8, 8)      # 입력→은닉
├── b1           : float64, shape (8,)
├── W2           : float64, shape (8, 1)      # 은닉→출력
├── b2           : float64, shape (1,)
├── activation   : {
│                    "type": "square",
│                    "degree": 2,
│                    "coeffs": [0, 0, 1]        # 0 + 0*x + 1*x²
│                 }
├── norm_params  : {
│                    "min": [h_min, w_min, ...], # 8개 필드
│                    "max": [h_max, w_max, ...]
│                 }
├── field_order  : ["height", "weight", ..., "totalBodyWater"]
└── meta         : {
                     "dataset": "04_NHANES",
                     "plaintext_mae": float,
                     "grade_accuracy": float,
                     "trained_at": ISO8601,
                     "commit_hash": str,
                     "pytorch_version": str
                  }
```

### 2.5 A 담당자 작업 목록

#### A. 설계 확정 (B와 합의 필요, 착수 전 완료)
- [ ] 본 제안서 2.1~2.4 스펙에 대한 팀 합의
- [ ] Scale/Level 다이어그램 공동 검증
- [ ] System-Design 출력 스펙 수정 승인 (5개 → 1개)

#### B. 데이터 준비
- [ ] 04_NHANES `dataset_split.npz` 로더 구현
- [ ] 라벨 역변환 함수 (0~1 ↔ 0~100)
- [ ] 입력 필드 분포 통계 출력 (min/max, mean/std per feature)
- [ ] `norm_params.json` ↔ System-Design 정규화 값 일치 검증 스크립트

#### C. 모델 구현 (`AI-HE/Training/`)
- [ ] PyTorch 모델 클래스: `Linear → Square → Linear`
- [ ] NumPy 재구현 (HE 측 레퍼런스)
- [ ] 두 구현 결과 소수점 6자리 일치 테스트

#### D. 학습
- [ ] MSE loss + L2 regularization (λ=1e-3)
- [ ] Adam lr=1e-3 기준, 배치 크기·에폭 튜닝
- [ ] Seed 고정 (numpy, torch, cuda)
- [ ] 학습 중 중간 활성화값 magnitude 로깅
- [ ] 입력 clip `[0, 1]` 강제

#### E. 평가 (평문 목표)
- [ ] MAE ≤ 5점 (0~100 스케일)
- [ ] 5등급 분류 정확도 ≥ 85%
- [ ] ±1 등급 허용 정확도 ≥ 95%
- [ ] R² ≥ 0.85
- [ ] 오차 분포 히스토그램
- [ ] 5×5 혼동 행렬
- [ ] 경계값(20/40/60/80점) 안정성 테스트

#### F. 가중치 추출·전달 (B 연계)
- [ ] `export_weights.py` — 2.4 스펙대로 `.npz` 생성
- [ ] 검증 샘플 20개 (입력 벡터 + 평문 예측) JSON으로 제공
- [ ] 각 레이어 중간 tensor dump 스크립트 (단계별 HE 검증용)
- [ ] 허용 오차 기준 문서화 (절대 오차 < 1e-3 권장)

#### G. HE 통합 후 대응
- [ ] 평문 vs HE 예측 비교 리포트
- [ ] HE 추가 MAE ≤ 2점 검증
- [ ] 등급 불일치율 ≤ 5% 검증
- [ ] 초과 시: 입력 clip 범위 좁힘 → 재학습 → 재전달

#### H. 문서화
- [ ] `AI-HE/Training/README.md` 작성
- [ ] 모델 카드 1페이지
- [ ] 재현 절차 (의존성·커맨드)

### 2.6 성능 목표

| 층위 | 지표 | 목표 | 근거 |
|------|------|------|------|
| **평문 성능** | MAE (0~100) | ≤ 5점 | 등급 구간 20점의 1/4 |
| | 5등급 정확도 | ≥ 85% | 발표 기준선 |
| | ±1 등급 정확도 | ≥ 95% | 경계값 방어 |
| | R² | ≥ 0.85 | 보조 지표 |
| **HE 호환성** | 곱셈 깊이 | ≤ 2 | 파라미터 제약 |
| | 파라미터 수 | ≤ 200 | 연산량 통제 |
| | 입력 범위 | [0, 1] 고정 | 다항식 안정성 |
| **HE 결과 안정성** | 평문 대비 MAE 증가 | ≤ 2점 | 사용자 체감 허용치 |
| | 등급 불일치율 | ≤ 5% | UX 일관성 |
| | 남은 레벨 | ≥ 0 | 복호화 가능 |
| **서비스 가용성** | HE 추론 시간 | ≤ 10s (한계 60s) | API 타임아웃 여유 |

### 2.7 실패 시 대응 (사전 정의)

| 상황 | 대응 |
|------|------|
| 평문 MAE > 7 | H를 16으로 증설 → 재학습 |
| H=16에서도 MAE > 7 | 활성화를 `ax² + bx + c`로 확장 (계수 학습) |
| HE 결과 등급 불일치 > 10% | 입력 clip 범위를 `[0.05, 0.95]`로 좁혀 재학습 |
| HE 추론 시간 > 30s | 9주차 최적화 시 Diagonal packing 전환 검토 |
| 곱셈 예산 초과 | HE 파라미터 재협상 (`coeffModulusBits` 레벨 추가) — 프론트·백 전파 필요 |

---

## 3. 기존 문서 대비 변동사항

본 제안이 채택될 경우 아래 문서들에 수정이 필요하다.

### 3.1 `Docs/Architecture/System-Design.md`

| 위치 | 현재 내용 | 변경안 | 사유 |
|------|----------|--------|------|
| §2 API 명세 (응답) | `resultFieldOrder: ["obesityRisk", "muscleLoss", "metabolicRisk", "hydrationRisk", "overallScore"]` | `resultFieldOrder: ["overallScore"]` | 단일 출력 결정 |
| §2 API 명세 (응답) | `heContext.remainingLevel: 2` | `heContext.remainingLevel: 0` | 곱셈 2회 예산 소진 후 반환 |
| §3 결과 필드 정의 | 5개 필드 테이블 | `overallScore` 1개만 HE 결과. 4개 파생 위험도는 **"프론트 룰 기반 파생 필드"** 섹션으로 이동 | 모델 단일 출력에 맞춤 |
| §5 (신설 필요) | — | **"4개 파생 위험도 룰"** — 예: `obesityRisk = bodyFatPercentage_norm` 같은 룰 정의 | 프론트 구현 근거 확보 |

### 3.2 `Docs/Weekly-Plans/Development-Plan-10W.md`

| 위치 | 현재 내용 | 변경안 | 사유 |
|------|----------|--------|------|
| 3주차 AI·HE 구분 | `AI·HE-A`, `AI·HE-B` | 유지 (본 제안서가 A·B 역할 분리를 명확화) | — |
| 4주차 이후 | `AI·HE` 단일 표기 | `AI·HE-A` / `AI·HE-B` 분리. 본 제안서 2.5 목록을 A 작업으로 참조 | 역할 완전 분리 |
| 4주차 DoD | "단층 HE 추론 결과 수치가 평문 대비 허용 오차 내" | **"평문 MAE ≤ 5 (A), 단층 HE 결과 MAE 증가 ≤ 2 (B)"** | 수치 목표 명시 |
| 4주차 주요 작업 (A) | "활성화 함수 다항식 근사" | "3주차 모델 학습 + 4주차 다항식 근사 병행 진행. 산출물: 평문 모델 + 가중치 파일" | 지연분 흡수 명시 |
| 5주차 주요 작업 (A) | "다층 추론 모듈 완성" | "가중치 최종 export, B에 테스트 샘플 전달, 다항식 범위 검증" | 단층 구조 확정에 따른 변경 |
| 6주차 주요 작업 (A) | "평문 vs HE 오차 분석 1차 보고" | 유지 | — |

### 3.3 `AI-HE/Training/` (신설 필요)

| 파일 | 내용 |
|------|------|
| `README.md` | 학습 절차, 데이터, 하이퍼파라미터, 성능 요약 |
| `model.py` | PyTorch 모델 정의 |
| `model_numpy.py` | NumPy 재구현 (레퍼런스) |
| `train.py` | 학습 스크립트 |
| `eval.py` | 평가 스크립트 |
| `export_weights.py` | `.npz` 생성 |
| `tests/` | PyTorch↔NumPy 일치 테스트, 재현성 테스트 |

### 3.4 `AI-HE/HE-Inference/` (B 담당, 본 제안서 참고)

- `weights.npz` 로더 구현 기준이 본 제안서 2.4 포맷과 일치해야 함
- Scale/Level 다이어그램(2.3)을 구현 레퍼런스로 사용

---

## 4. 미결 사항 (팀 합의 필요)

이번 주 내 A·B 1회 회의에서 결정되어야 함:

- [ ] **출력 sigmoid 처리**: 본 제안(clip 방식)으로 확정하는가?
- [ ] **슬롯 패킹**: Tile packing으로 확정하는가?
- [ ] **출력 차원**: 단일 출력으로 확정하는가? (프론트팀 동의 필요)
- [ ] **활성화**: `x²` 고정? `ax²+bx+c` 여지를 남길 것인가?
- [ ] **데이터셋**: 04_NHANES 단독? 03 혼합 전략은 차후 옵션?
- [ ] **System-Design.md 수정**: 본 제안 3.1 항목을 적용할 것인가?

---

## 5. 변경 이력

| 일자 | 변경 | 작성자 |
|------|------|--------|
| 2026-04-19 | 초안 작성 | AI·HE-A (제안) |
