# AI 모델 설계 및 HE 엔진 연동 제안서 v2

> **작성일:** 2026-04-19
> **버전:** v2 (v1의 대체)
> **대상 역할:** AI·HE-A (모델 담당)
> **검토 필요:** AI·HE-B, 백엔드, 프론트엔드
> **상태:** 제안 (미확정)
> **관련 문서:**
> - [AI-Model-HE-Integration-Proposal.md](./AI-Model-HE-Integration-Proposal.md) — v1 (보존)
> - [System-Design.md](../Architecture/System-Design.md)
> - [Development-Plan-10W.md](../Weekly-Plans/Development-Plan-10W.md)
> - [AI-HE/Datasets/README.md](../../AI-HE/Datasets/README.md)

---

## §1. 배경 및 v1 대비 주요 변경

### v1의 한계

v1은 HE 제약 하의 기본 설계(곱셈 예산 2회, `x²` 활성화, 단일 출력)를 확립했으나, **6단계 심화 논의와 독립 리뷰**를 거치며 다음 구조적 마찰이 드러남:

1. **단일 출력 축소가 시스템 설계 계약과 충돌** — [System-Design §3](../Architecture/System-Design.md)의 5개 출력 스펙 복원 필요
2. **라벨 합성 전략이 공유 기저 학습 동기를 소멸시킴** — sigmoid 포화로 유효 랭크가 1에 근접
3. **Seed ensemble 가중치 평균이 회전 등가 솔루션 간 파괴적 간섭** 유발 가능
4. **평가 프로토콜이 실라벨과 합성라벨을 구분하지 않음** — "AI 부가가치"와 "룰 재현 정확도"가 혼동
5. **통계적 유의성 검정 부재** — 208건 validation에서 MAE 차이의 유의성 판정 불가
6. **수학적 구조 분석 결여** — 본 모델이 "신경망"이 아닌 **rank-H 공유 기저 2차 모델**임을 명시하지 않아 baseline 선정·해석 주장이 방어 불가

### v2의 핵심 변경

| # | 변경 항목 | v1 | v2 |
|---|----------|----|-----|
| 1 | 출력 차원 | 단일 `overallScore` | **5개 출력** (System-Design 계약 복원) |
| 2 | 라벨 전략 | sigmoid 합성 | **Clip된 선형/2차 합성** + metabolicRisk 가우시안 |
| 3 | 방향 통일 | 혼재 | **전부 "1.0 = 위험"** (System-Design §3 수정) |
| 4 | Ensemble | 가중치 평균 | **Output Distillation** (출력 공간 평균) |
| 5 | Regularization | L2 weights만 | L2 weights + **Pre-activation L2** + **Output consistency** |
| 6 | 초기화 | Xavier | Xavier × 1.5 + **의학적 $W_1$ anchor** + bias `U(-0.3, 0.3)` |
| 7 | Baseline | 3종 | **7종 + 03 pre-train ablation** |
| 8 | 평가 보고 | 통합 | **실라벨/합성라벨 이중 보고** + 95% CI + paired bootstrap |
| 9 | 수학적 위치 | "신경망" | **"rank-8 공유 기저 2차 모델"** (명시적 프레이밍) |

---

## §2. 최종 모델 설계

### 2.1 구조 (v1에서 유지·확장)

```
Input(8) → Linear(8→8) → x² → Linear(8→5) → [복호화 후 clip(0,1)]

파라미터: 8×8 + 8 + 8×5 + 5 = 85개
곱셈 깊이: 2 (Square 1회 + Linear2 1회) = HE 예산 정확 소진
```

### 2.2 수학적 위치 — 이 모델의 본질

전개식:

$$
y_k(x) = x^\top A_k x + \alpha_k^\top x + c_k
$$

- $A_k = \sum_j W_2[k,j] \cdot w_j w_j^\top$ — rank ≤ 8 대칭 행렬
- $\alpha_k = \sum_j 2 W_2[k,j] \cdot b_{1,j} \cdot w_j$ — 선형 항
- $c_k = \sum_j W_2[k,j] \cdot b_{1,j}^2 + b_{2,k}$ — 상수

**본 모델의 정확한 정체:** "rank-8 공유 기저 2차 다항 회귀" — 5개 출력이 동일한 $w_j w_j^\top$ 기저를 공유하며 $W_2[k,j]$ 계수로 섞는 구조. "신경망"이 아닌 이 프레이밍을 발표·문서에서 일관 사용.

**함의:**
- $H = 8$은 수학적 sweet spot ($H \geq 8$이면 full-rank 대칭 행렬 $A_k$ 표현 가능)
- Linear₁ bias $b_1$은 **구조적 필수** ($b_1 = 0$이면 선형 항 $\alpha_k$ 소실)
- 표현력 상한은 "교차항 포함 2차 다항 회귀" — 3차 이상 비선형·임계값 급변은 근사만 가능

### 2.3 입출력 계약 (System-Design 준수)

**입력 (8개, [System-Design §3](../Architecture/System-Design.md) 슬롯 0~7):**
```
["height", "weight", "skeletalMuscleMass", "bodyFatMass",
 "bodyFatPercentage", "bmi", "basalMetabolicRate", "totalBodyWater"]
```

**출력 (5개, 슬롯 0~4):**
```
["obesityRisk", "muscleLoss", "metabolicRisk", "hydrationRisk", "overallScore"]
```

**방향 통일:** 전부 **"1.0 = 위험, 0.0 = 정상"** → System-Design §3 `overallScore` 정의 수정 필요 ("1.0 = 최상" → "1.0 = 위험").

---

### 2.4 라벨 전략 (v2 핵심 변경)

데이터셋에는 단일 `health_risk_score` 만 존재. 4 카테고리 라벨은 합성 필요. **sigmoid 포화 회피**를 위해 clip된 선형/2차 조합 사용:

```python
# 모든 입력: [0,1] min-max 정규화된 값
# ε = 1e-6 (0 분모 방지)

# 1. 비만 위험도 — 체지방률·BMI 가중 결합
obesityRisk = clip(0.6*bfp_norm + 0.4*bmi_norm - 0.35, 0, 1)

# 2. 근손실 위험도 — SMI (SMM/weight) 낮을수록 위험
smi = smm_norm / (weight_norm + epsilon)
muscleLoss = clip(0.70 - smi, 0, 1)

# 3. 대사 위험도 — BMR U-shape (기대치 이탈 시 위험)
bmr_expected = 0.4*weight_norm + 0.3*height_norm + 0.15  # 필요시 회귀 적합
metabolicRisk = clip(1 - exp(-2.0 * (BMR_norm - bmr_expected)**2), 0, 1)

# 4. 수분 부족 위험도 — TBW/weight 비율
tbw_ratio = tbw_norm / (weight_norm + epsilon)
hydrationRisk = clip(0.55 - tbw_ratio, 0, 1)

# 5. 종합 점수 — 데이터셋 실라벨
overallScore = health_risk_score / 100
```

#### 라벨 전략 정당성

| 항목 | v1 (sigmoid) | v2 (clip 선형/2차) |
|---|---|---|
| 포화 경향 | 강함 (σ 작을 때 0/1 이진화) | 약함 (중간 영역 선형) |
| MSE gradient | 포화 구간에서 소실 | 선형 영역에서 보존 |
| 유효 랭크 | 1 (단순 선형의 sigmoid 변환) | 2~3 (다중 피처 결합) |
| 공유 기저 학습 동기 | 약함 | **강함** |
| BMR U-shape 반영 | ❌ | ✅ (metabolicRisk만 가우시안) |

#### 라벨 분포 수용 기준 (착수 전 검증)

라벨 생성 직후 **분포 히스토그램** 출력. 수용 조건:
- [ ] 각 카테고리별 포화 비율 (값 = 0 또는 1) **< 10%**
- [ ] 각 카테고리 std > 0.15 (학습 신호 충분)
- [ ] 5개 라벨 간 상관관계 행렬 출력 — `overallScore`와 4 카테고리의 상관이 0.3~0.7 범위
- 미달 시 τ (임계값) 또는 스케일 계수 조정

---

### 2.5 학습 스택

#### Loss 함수

$$
\mathcal{L} = \sum_k w_k \cdot \text{MSE}(y_k, \hat{y}_k) + \lambda_w \|W\|^2 + \lambda_a \|W_1 x + b_1\|^2 + \lambda_c \cdot \mathcal{L}_{\text{consist}}
$$

**Task weights:** `overallScore: 1.0`, 4 카테고리 각 `0.3`

**Consistency loss:**
$$
\mathcal{L}_{\text{consist}} = \text{MSE}(y_{\text{overall}}, \text{weighted\_mean}(y_{\text{obesity}}, y_{\text{muscle}}, y_{\text{metabolic}}, y_{\text{hydration}}))
$$

#### 하이퍼파라미터 (리뷰 권고 반영)

| 항목 | 값 | 비고 |
|---|---|---|
| `λ_w` (weight L2) | `1e-3` | 표준 |
| `λ_a` (pre-activation L2) | **`5e-5`** | v1 `1e-4` → 하향. sigmoid 포화 완화 후 보수적 |
| `λ_c` (consistency) | **`0.03`** | v1 `0.1` → 하향. MSE gradient 압도 방지 |
| Optimizer | Adam | 표준 |
| Learning rate | `1e-3 → 1e-5` cosine | warmup 5 epochs |
| Batch size | 64 | 26 batch/epoch |
| Max epochs | 300 | Early stopping으로 조기 종료 |
| Early stopping patience | 20 | val_mae 기준 |

#### 초기화 전략

| 레이어 | 초기화 |
|---|---|
| `W_1` | **의학적 anchor 4개 + Xavier × 1.5 분산 4개** |
| `b_1` | **`U(-0.3, 0.3)`** (v1 `U(-0.5, 0.5)` → Xavier magnitude 정렬) |
| `W_2` | Xavier 표준 |
| `b_2` | 0 |

**의학적 $W_1$ 초기화 (4개 뉴런만 anchor):**
```python
# 슬롯 순서: [height, weight, smm, bfm, bfp, bmi, bmr, tbw]
W_1_init[0] = [0, 0, 0, 0.7, 1.0, 1.0, 0, 0]  # 비만 축
W_1_init[1] = [0, -0.3, 1.0, 0, 0, 0, 0, 0]    # 근량 축
W_1_init[2] = [0.3, 0.3, 0, 0, 0, 0, 1.0, 0]   # 대사 축
W_1_init[3] = [0, -0.3, 0, 0, 0, 0, 0, 1.0]    # 수분 축
W_1_init[4:8] = Xavier × 1.5                    # 자유 학습
```

> **주의:** 공유 기저의 치환 불변성으로 학습 중 paint over될 수 있음. 해석 가능성은 **사후 Procrustes 정렬 + seed 간 코사인 유사도**로 방어. 실패 시 모델 카드에서 "해석 시도" 수준으로 격하.

---

### 2.6 Ensemble 전략 — Output Distillation (v2 핵심 변경)

#### Flow

```
Phase 1: Teacher 학습 (5 seeds)
  └─ seed_i = {42, 43, 44, 45, 46}
  └─ 각 seed: Adam cosine + SWA (마지막 10 epochs 평균)
  └─ Teacher_i: 완료된 5개 모델

Phase 2: 소프트 라벨 생성
  └─ y_soft(x) = mean(Teacher_1(x), ..., Teacher_5(x))
  └─ Train + Val set 전체에 대해 생성

Phase 3: Student 재학습 (단일 모델)
  └─ Loss = α * MSE(student(x), y_true) 
         + (1-α) * MSE(student(x), y_soft)
  └─ α = 0.5 기본값
  └─ 동일 하이퍼파라미터 + SWA 적용

Phase 4: 최종 export
  └─ Student의 weights.npz → HE 추론 1회 (비용 증가 0)
```

#### 회전 대칭성 문제 해결 원리

- **가중치 평균 (v1 방식의 위험):** $(W_1, W_2)$와 $(W_1 Q, Q^\top W_2)$ 는 회전 등가 솔루션. 평균 시 출력이 원본의 절반 미만으로 **붕괴**
- **출력 평균 (v2 방식):** 회전 등가 솔루션들은 **같은 출력**을 내므로 평균해도 정보 보존. Student는 자기 자신의 회전 기저로 soft target을 추적

#### 비용

- 총 학습 횟수: 5 (teacher) + 1 (student) = **6회**
- 85 파라미터 모델이라 실질 부담 미미 (GPU 분 단위, CPU 수 분)

---

### 2.7 평가 프로토콜

#### 이중 보고 구조 (리뷰 2 핵심 권고)

학습 입력과 합성 라벨이 같은 8 피처를 공유하므로 4 카테고리 성능은 **룰 근사 정확도**일 뿐. "AI 부가가치"는 실라벨 기반으로만 판정.

| 섹션 | 라벨 | 지표 | 해석 |
|---|---|---|---|
| **A. AI 성능** | `overallScore` (실라벨) | MAE, R², 5등급 정확도, ±1 허용 | **AI 부가가치 판정 기준** |
| **B. 룰 재현 Sanity Check** | 4 카테고리 (합성) | MSE per-task | 구현 정확성 검증만 |

발표 자료·모델 카드에 **"AI 성능은 A로만 판정"** 명시.

#### 성능 목표 (baseline 측정 후 재교정)

| 층위 | 지표 (overallScore 기준) | 초기 목표 | 근거 |
|---|---|---|---|
| **평문** | MAE (0~100) | ≤ 5 | Ridge MAE 측정 후 재설정 |
| | 5등급 정확도 | ≥ 85% | Majority-class baseline 대비 |
| | R² | ≥ 0.85 | 데이터 난이도에 따라 조정 |
| **HE 추가** | 평문 대비 MAE 증가 | ≤ 2 | 사용자 체감 허용치 |
| | 등급 불일치율 | ≤ 5% | 경계값 샘플 별도 보고 |

#### Baseline 확장

| 구분 | 모델 | 목적 |
|---|---|---|
| 자명 | **Majority-class** | 등급 정확도 85% 의미 판정 |
| 자명 | **2-피처 로지스틱** (`σ(a·bfp + b·bmi)`) | **진짜 경쟁자** — NN이 이를 이기지 못하면 85 파라미터 가치 소실 |
| 자명 | **k-NN (k=10)** | 소형 데이터 강한 baseline |
| 표준 | LinearRegression | 선형 상한 |
| 표준 | Ridge (λ tuning) | 정규화된 선형 |
| 표준 | GradientBoosting | 비모수 상한 |
| **핵심** | **PolynomialFeatures(d=2) + Ridge** | **표현력 상한 비교** — 본 모델은 rank-8 제약 부분집합 |
| ablation | **03_KNHANES pre-train → 04 fine-tune** | "04 단독" 결정 방어 |

#### 통계적 엄밀성

- **Paired bootstrap** (1,000 resample) — 모델 간 MAE 차이의 유의성
- **Wilcoxon signed-rank** — 쌍체 비교
- **모든 지표에 95% CI 첨부** (bootstrap)
- **Repeated 5-fold CV (3 repeats)** — 최종 비교용
- **Multiple comparison 보정** — Benjamini-Hochberg

#### Test Set 접근 프로토콜

- **Test set은 6주차 최종 리포트 시 1회만 평가**
- Hyperparameter 선택, SWA 선택, distillation `α` 선택 모두 **val만 사용**
- Ensemble teacher 선택도 val만
- 이 조항을 `AI-HE/Training/README.md` 상단에 명시

#### 사후 분석

| 분석 | 목적 | 도구 |
|---|---|---|
| **PDP** | 단조성 위반 탐지 (검증 한정) | matplotlib |
| **SHAP** or **group-permutation** | 공선성 하 피처 기여도 | shap 라이브러리 |
| **Subgroup 성능** | 성별·연령·BMI 구간별 MAE | pandas groupby |
| **Calibration** | reliability diagram + ECE | sklearn.calibration |
| **Worst-case error analysis** | worst 20 cases 정성 검토 | 수기 |
| **HE 경계값 flip 율** | 등급 경계 ±2점 샘플 부분집합 | HE 결과 대조 |
| **`w_j` 해석 방어** | Procrustes 정렬 + seed 간 코사인 유사도 | scipy.spatial |

---

### 2.8 가중치 파일 포맷 (`weights.npz`)

```
weights.npz
├── W1           : float64, shape (8, 8)
├── b1           : float64, shape (8,)
├── W2           : float64, shape (8, 5)
├── b2           : float64, shape (5,)
├── activation   : {
│                    "type": "square",
│                    "coeffs": [0, 0, 1],
│                    "coeffs_order": "ascending"   # coeffs[i] = x^i 계수
│                 }
├── norm_params  : {
│                    "field_order": ["height", "weight", ..., "totalBodyWater"],
│                    "min": [100.0, 20.0, ...],
│                    "max": [250.0, 300.0, ...]
│                 }
├── output_fields: ["obesityRisk", "muscleLoss", "metabolicRisk",
│                   "hydrationRisk", "overallScore"]
└── meta         : {
                     "dataset": "04_NHANES",
                     "model_type": "rank-8 shared-basis quadratic",
                     "plaintext_mae_overall": float,
                     "plaintext_grade_acc": float,
                     "plaintext_mae_ci95": [low, high],
                     "ensemble_method": "output_distillation",
                     "teacher_seeds": [42, 43, 44, 45, 46],
                     "student_alpha": 0.5,
                     "trained_at": ISO8601,
                     "commit_hash": str,
                     "pytorch_version": str,
                     "numpy_version": str
                  }
```

---

## §3. HE 호환성 체크포인트

v2의 모든 설계 결정은 **HE 추론 그래프(Linear → Square → Linear)에 영향 없음**이 검증됨. 다만 1회 운영 체크 필요:

### 1차 학습 직후 B에게 공유할 지표
- [ ] `pre_activation_magnitude`: mean, std, max
- [ ] `output_range` (clip 전): 각 출력별 min, max
- [ ] Worst 5 샘플의 $|(W_1 x + b_1)^2|_{\max}$

### B의 판정
- CKKS scale `2^40`이 여유 있는지
- 문제 발견 시 SEAL 파라미터 미세 조정 논의 (A·B 공동)

### 라벨 전략 변경의 scale 영향
- 라벨이 여전히 `[0, 1]` 범위 유지 → 출력 magnitude 자연 제한
- Pre-activation L2 `λ_a`가 magnitude 자동 제어
- 실질 리스크 낮음

---

## §4. 기존 문서 변동사항

### 4.1 `Docs/Architecture/System-Design.md`

| 위치 | 현재 내용 | 변경안 | 사유 |
|------|----------|--------|------|
| §3 결과 필드 | `overallScore` **"1.0 = 최상"** | **"1.0 = 위험"** (모든 필드 통일) | 방향 통일 |
| §3 결과 필드 | 5개 필드 정의 유지 | 유지 | v1에서 변경 제안했으나 v2에서 복원 |
| §2 API 응답 | `heContext.remainingLevel: 2` | `heContext.remainingLevel: 0` | 곱셈 예산 정확 소진 |
| §5 종합 점수 룰 | `종합 등급 = grade(1 - overallScore)` | `종합 등급 = grade(overallScore)` | 방향 통일에 따른 수정 |

### 4.2 `Docs/Weekly-Plans/Development-Plan-10W.md`

| 위치 | 변경안 | 사유 |
|------|--------|------|
| 3주차 이후 | `AI·HE` → `AI·HE-A` / `AI·HE-B` 분리 표기 | 역할 완전 분리 |
| 4주차 DoD | "평문 overall MAE ≤ 5 (A), 평문 Ridge baseline 대비 개선 유의 (A)" | 수치 + 통계 유의성 |
| 5주차 A 작업 | "Distillation student 완성, gradient 기반 export v1.0 제공" | v2 Ensemble 전략 반영 |
| 6주차 A 작업 | "PDP + SHAP + Subgroup + Calibration + Error analysis 리포트" | 사후 분석 확장 |

### 4.3 `AI-HE/Training/` (신설)

| 파일 | 내용 |
|------|------|
| `README.md` | 학습 절차, **Test set peeking 금지 조항 상단 명시** |
| `model.py` | PyTorch 모델 (`Linear→Square→Linear`) |
| `model_numpy.py` | NumPy 재구현 (HE 측 레퍼런스) |
| `labels.py` | §2.4 라벨 합성 공식 구현 |
| `train_teacher.py` | 5 seeds teacher 학습 |
| `train_student.py` | Distillation student 학습 |
| `eval.py` | 이중 보고 구조 (A/B 섹션) |
| `baselines.py` | 7종 baseline + 03 pre-train ablation |
| `analysis.py` | PDP, SHAP, Subgroup, Calibration, Error analysis |
| `export_weights.py` | `.npz` 생성 |
| `tests/` | PyTorch↔NumPy 수치 일치, 재현성, peeking 방지 |

---

## §5. 실행 일정 (계단식)

### 4주차 (현재 주) — 3주차 압축 흡수 + 4주차 1차 학습

**Day 1 (월요일) — 설계 확정 + EDA**
- [ ] 본 제안서 팀 합의 (A·B·프론트·백엔드)
- [ ] System-Design §3 방향 통일 수정 승인
- [ ] VIF + 상관행렬 출력 (04_NHANES)
- [ ] 라벨 히스토그램 + 분포 수용 기준 검증
- [ ] **Baseline 7종 + 2-피처 로지스틱 측정** (MAE, 95% CI)

**Day 2~3 — 인프라 + 모델 구현**
- [ ] 실험 추적 인프라 (wandb or CSV) 고정
- [ ] PyTorch + NumPy 재구현 + 소수점 6자리 일치 테스트
- [ ] 학습 스크립트 기본 스택 (MSE + L2_w + Adam cosine + Early stopping)

**Day 4~5 — 1차 학습 + 평가**
- [ ] Single seed로 1차 학습 → overall MAE 측정
- [ ] Baseline 대비 유의성 검정 (paired bootstrap)
- [ ] 1차 리포트: A(실라벨) / B(합성) 분리
- [ ] HE 호환 체크포인트: pre-activation magnitude, output range → B에 공유

### 5주차 — Ensemble + Distillation + Export v1.0

- [ ] `λ_a`, consistency loss 추가
- [ ] 5 seeds teacher 학습 + 각 SWA
- [ ] 소프트 라벨 생성
- [ ] Distillation student 학습
- [ ] **`weights.npz` v1.0 export → B 전달**
- [ ] 검증 샘플 20개 (입력 + 평문 예측) JSON 제공
- [ ] 중간 tensor dump 스크립트 (HE 단계별 검증용)

### 6주차 — 최종 평가 + 사후 분석

- [ ] Test set 평가 (6주차 1회 한정)
- [ ] PDP, SHAP, Subgroup, Calibration, Error analysis
- [ ] `w_j` Procrustes 정렬 + 코사인 유사도
- [ ] 03 pre-train ablation 1회
- [ ] Ablation report (H=8 vs 16, x² vs ax²+bx+c, L2 유무)
- [ ] 모델 카드 1페이지

### 7주차 이후 (HE 통합 대응)

- [ ] 평문 vs HE 비교 리포트 (overallScore 기준 + 경계값 flip 율)
- [ ] 초과 시: 입력 clip 범위 조정 → 재학습 → 재export (6주차 데드라인 엄수)

---

## §6. 알려진 한계·실증 과제 (자체 감사)

리뷰에서 받은 핵심 지적 중 **v2에서 완전 해소하지 못하고 실증으로 판정해야 할 항목**:

### 6.1 구조적 한계

- **의학적 $W_1$ 초기화의 paint over** — 공유 기저 치환 불변성으로 학습 후 의미가 희석될 수 있음. Procrustes 정렬로 방어 시도, 실패 시 모델 카드에서 "해석 시도" 수준으로 격하
- **H = 8의 유효 과잉 파라미터화 가능성** — 입력 공선성으로 실효 랭크가 4~5일 수 있음. H = 4, 8, 16 ablation으로 판정
- **`x²` 활성화의 3차 이상 비선형 표현 불가** — 임계값 급변 근사만 가능. 성능 목표 설정 시 감안

### 6.2 데이터·라벨 한계

- **04_NHANES 2,088건의 한국인 도메인 시프트** — 모델 카드에 명시, 배포 시 편향 가능성 경고
- **4 카테고리 라벨의 "룰 근사" 본질** — v2의 다중 피처 조합 합성으로 유효 랭크 회복 시도했으나, "AI 부가가치는 실라벨에서만 판정" 원칙은 유지

### 6.3 실험 리스크

- **SWA의 회전 대칭성 상호작용** — Output distillation으로 우회했으나, student 학습 중 재발 가능성 모니터링
- **Consistency loss와 MSE의 gradient balance** — `λ_c = 0.03`으로 하향했으나 실제 비율은 학습 중 추적 필요
- **208건 validation의 통계적 한계** — Repeated 5-fold CV로 보완하나, 절대적 신뢰성 확보 불가

### 6.4 실험 수 예산

- 기본 스택 1차: 1회
- Baseline 7종 + ablation 1 + teacher 5 + student 1 = 14회 (필수)
- `λ_w, λ_a, λ_c` 각 3×3×3 grid = **27회 추가**
- 총 약 **40회 학습**. 85 파라미터 모델이라 CPU 기준 2~3분/회 → 총 2시간 내외. 실질 부담은 **분석·리포트 작성 시간**

---

## §7. 변경 이력

| 일자 | 버전 | 변경 | 작성자 |
|------|------|------|--------|
| 2026-04-19 | v1 | 초안 작성 — 단일 출력, sigmoid 라벨, 가중치 평균 앙상블 | AI·HE-A |
| 2026-04-19 | v2 | 심화 논의 + 리뷰 2회 반영<br>• 5개 출력 복원 및 방향 통일<br>• 라벨: sigmoid → clip 선형/2차 + metabolicRisk 가우시안<br>• Ensemble: 가중치 평균 → Output Distillation<br>• Pre-activation L2 + Consistency loss 추가<br>• 수학적 프레이밍: "rank-8 공유 기저 2차 모델"<br>• 평가: 실라벨/합성라벨 이중 보고<br>• Baseline 7종 + 03 ablation<br>• Paired bootstrap + 95% CI + Test peeking 프로토콜<br>• 의학적 $W_1$ 초기화 + 하이퍼파라미터 하향 조정 | AI·HE-A |

---

## §8. 미결 사항 (팀 합의 필요)

### 8.1 v2 제안 수용 여부

- [ ] 본 제안서 v2를 v1 대체로 채택
- [ ] System-Design §3 `overallScore` 방향 통일 ("1.0 = 위험")
- [ ] Development-Plan-10W 주차별 DoD 수치화

### 8.2 프론트엔드 영향 확인

- [ ] 4개 파생 위험도를 모델이 생산하므로 **프론트는 단순 표시만** (v1의 "프론트 룰 파생" 요구 해제)
- [ ] `overallScore` 방향 통일에 따른 UI 문구 조정 ("건강 위험도 N%")

### 8.3 백엔드 영향 확인

- [ ] `heContext.remainingLevel = 0` 응답 직렬화 로직 검증
- [ ] 5개 슬롯 필드 순서 검증

### 8.4 A·B 공동 결정

- [ ] Scale/Level 다이어그램 재확정 (v1 §2.3을 계승)
- [ ] 가중치 포맷 `.npz` 스펙 최종 합의
- [ ] 검증 샘플 20개 + 중간 tensor dump 전달 시점 확정 (5주차)
- [ ] HE 호환 체크포인트 지표 수신 프로세스 (4주차 말)
