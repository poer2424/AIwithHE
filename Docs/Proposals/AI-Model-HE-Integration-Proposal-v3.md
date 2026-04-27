# AI 모델 설계 및 HE 엔진 연동 제안서 v3

> **작성일:** 2026-04-19
> **버전:** v3 (v2의 대체)
> **대상 역할:** AI·HE-A (모델 담당)
> **검토 필요:** AI·HE-B, 백엔드, 프론트엔드
> **상태:** 제안 (미확정)
> **관련 문서:**
> - [AI-Model-HE-Integration-Proposal-v2.md](./AI-Model-HE-Integration-Proposal-v2.md) — v2 (보존)
> - [AI-Model-HE-Integration-Proposal.md](./AI-Model-HE-Integration-Proposal.md) — v1 (보존)
> - [System-Design.md](../Architecture/System-Design.md)
> - [Development-Plan-10W.md](../Weekly-Plans/Development-Plan-10W.md)
> - [AI-HE/Datasets/README.md](../../AI-HE/Datasets/README.md)

---

## §1. 배경 및 v2 대비 주요 변경

### v2의 한계

v2는 라벨 포화·회전 대칭성·평가 엄밀성 문제를 해결했으나, 독립 리뷰에서 다음 **정확성·설계 완결성** 문제가 추가 발견됨:

1. **Pre-activation L2와 Dead Square의 구조적 자기모순** — `x²` gradient = `2·(W_1 x + b_1)`이므로 `λ_a`가 pre-activation을 0으로 끌수록 gradient도 동시 소실 → 뉴런 사망 복구 불가
2. **metabolicRisk 라벨의 자기모순** — 가우시안 + clip 조합이 큰 편차에서 sigmoid 포화와 구조적으로 동일
3. **W₂ 비대칭 규제** — `λ_a`가 `W_1`에만 작용, `W_2`는 `λ_w` 단독 → W₂ magnitude 폭주 가능
4. **임의값 17개가 근거 없이 설정됨** — 정확성 주장의 근거 스택이 "측정 후 재교정"에 의존하는데, 측정 전 달성 가능성을 논리적으로 판정 불가

### v3의 핵심 변경

| # | 변경 항목 | v2 | v3 |
|---|----------|----|-----|
| 1 | **Dead Square 방어** | 모니터링만 | **Warmup 기간(30 epochs) `λ_a` 비활성 + 뉴런 사망 판정·복구 프로토콜** |
| 2 | **metabolicRisk 라벨** | 가우시안 `1-exp(-2t²)` + clip | **Scaled `tanh²(t)` — clip 없이 자연 [0,1] 수렴** |
| 3 | **W₂ 규제 대칭화** | `λ_w`만 | **`λ_w` + `λ_{w2} · ‖W_2‖_F²` 추가** (또는 거절 사유 명시) |
| 4 | **의학적 anchor 초기화 정규화** | 절대값 (`1.0` 등) | **Xavier magnitude(≈0.35) 규모로 L2 정규화** |
| 5 | **임의값 3중 분류** | 모호 | **§9 신설 — A/B/C급 분류 + 실증 재결정 계획** |
| 6 | **Distillation α ablation** | "α=0.5 기본값" 단일값 | **α ∈ {0.3, 0.5, 0.7} ablation 의무화** |
| 7 | **Consistency `weighted_mean` 가중치** | 미정의 | **명시적으로 `[0.25, 0.25, 0.25, 0.25]` 균등** |
| 8 | **Teacher 다양성 판정** | 없음 | **Teacher 간 코사인 유사도 < 0.95 조건** |
| 9 | **라벨 τ 결정 알고리즘** | "분포 보고 조정" | **분위수 기반 알고리즘 (30/70 분위) + 포화율 피드백 루프** |

---

## §2. 최종 모델 설계

### 2.1 구조 (v2에서 유지)

```
Input(8) → Linear(8→8) → x² → Linear(8→5) → [복호화 후 clip(0,1)]

파라미터: 85개
곱셈 깊이: 2 (Square 1회 + Linear2 1회)
```

### 2.2 수학적 위치 (v2에서 유지)

$$
y_k(x) = x^\top A_k x + \alpha_k^\top x + c_k
$$

- $A_k = \sum_j W_2[k,j] \cdot w_j w_j^\top$ — rank ≤ 8 대칭 행렬
- 본 모델의 정체: **"rank-8 공유 기저 2차 다항 회귀"**
- $H = 8$이 수학적 sweet spot, $b_1$은 구조적 필수

### 2.3 입출력 계약 (v2에서 유지)

입력 8개, 출력 5개, 방향 통일 "1.0 = 위험". System-Design §3 수정 필요.

---

### 2.4 라벨 전략 (v3 핵심 변경)

**metabolicRisk를 `clip` 의존에서 해방하고 τ 결정 알고리즘화.**

```python
# 모든 입력: [0,1] min-max 정규화. ε = 1e-6

# 1. 비만 위험도 — 체지방률·BMI 가중 결합
obesityRisk = clip(0.6*bfp_norm + 0.4*bmi_norm - TAU_OBESITY, 0, 1)

# 2. 근손실 위험도 — SMI (SMM/weight) 낮을수록 위험
smi = smm_norm / (weight_norm + epsilon)
muscleLoss = clip(TAU_MUSCLE - smi, 0, 1)

# 3. 대사 위험도 — Scaled tanh² (v3 재설계)
#    clip 없이 자연스럽게 [0,1] 범위 수렴, 포화 구간 없음
bmr_expected = fit_linear_regression(BMR, [weight, height])  # 학습 데이터로 실제 회귀 적합
metabolicRisk = tanh(1.0 * (BMR_norm - bmr_expected)) ** 2
# tanh² 특성: t=0에서 0, |t|→∞에서 1, 연속 미분 가능, 포화 없음

# 4. 수분 부족 위험도
tbw_ratio = tbw_norm / (weight_norm + epsilon)
hydrationRisk = clip(TAU_HYDRATION - tbw_ratio, 0, 1)

# 5. 종합 점수 — 실라벨
overallScore = health_risk_score / 100
```

#### τ 결정 알고리즘 (v3 신설)

v2의 "분포 보고 조정" 모호함을 대체:

```python
def determine_tau(raw_label_values, target_positive_rate=0.30):
    """
    분위수 기반 τ 결정.
    target_positive_rate = 상위 위험 샘플 비율 (의학 통계 근거로 30% 설정)
    """
    tau = np.quantile(raw_label_values, 1 - target_positive_rate)
    return tau

# 각 카테고리별:
TAU_OBESITY = determine_tau(0.6*bfp + 0.4*bmi, 0.30)
TAU_MUSCLE = determine_tau(0.70 - smi, 0.30)  # 역방향
TAU_HYDRATION = determine_tau(0.55 - tbw_ratio, 0.30)
```

근거: 임상 가이드라인의 위험 인구 비율(성인 과체중 유병률 약 30%, 근감소증 고위험 20~30%, 수분 부족 성인 약 25%) 참조.

#### metabolicRisk 재설계 정당성

| 항목 | v2 (`1-exp(-2t²)` + clip) | v3 (`tanh²(t)`) |
|---|---|---|
| 포화 영역 존재 | ✓ 큰 편차에서 1 포화 | ✗ `tanh`의 미분이 0 접근하나 연속 |
| clip gradient 0 구간 | ✓ 존재 | ✗ 없음 |
| 2차 모델 근사 적합성 | 모호 | Taylor: `tanh²(t) ≈ t² - (2/3)t⁴ + ...`, 소구간 2차 근사 우수 |
| 수학적 단순성 | 3연산 (exp, 1-, clip) | 2연산 (tanh, square) |

#### 라벨 분포 수용 기준 (v2에서 엄격화)

- [ ] 각 카테고리 포화 비율 (값 = 0 또는 1) **< 5%** (v2 10% → 강화)
- [ ] 각 카테고리 std > 0.15
- [ ] `overallScore`와 4 카테고리의 상관 0.3~0.7
- [ ] **metabolicRisk의 clip 경계 샘플 0개** (tanh² 사용으로 자연 보장)
- 미달 시 τ 재계산 (`target_positive_rate` 조정) 또는 스케일 계수 변경

---

### 2.5 학습 스택 (v3 핵심 변경)

#### Loss 함수 (W₂ 규제 추가)

$$
\mathcal{L} = \underbrace{\sum_k w_k \cdot \text{MSE}(y_k, \hat{y}_k)}_{\text{data fit}} + \underbrace{\lambda_w \|W_1\|_F^2 + \lambda_{w2} \|W_2\|_F^2}_{\text{weight regularization}} + \underbrace{\lambda_a(t) \cdot \|W_1 x + b_1\|^2}_{\text{pre-activation (warmup-aware)}} + \underbrace{\lambda_c \cdot \mathcal{L}_{\text{consist}}}_{\text{consistency}}
$$

**Task weights:** `overallScore: 1.0`, 4 카테고리 각 `0.3`

**Consistency loss (가중치 명시화, v3):**
$$
\mathcal{L}_{\text{consist}} = \text{MSE}\left(y_{\text{overall}}, \; \frac{1}{4}(y_{\text{obesity}} + y_{\text{muscle}} + y_{\text{metabolic}} + y_{\text{hydration}})\right)
$$
→ 명시적 균등 가중치 `[0.25, 0.25, 0.25, 0.25]`. 4개 카테고리가 "건강 위험도"로서 동등 중요하다는 가정.

#### Warmup-aware `λ_a(t)` 스케줄 (Dead Square 방어, v3 신설)

```python
def lambda_a_schedule(epoch, base=5e-5, warmup_epochs=30):
    """
    Warmup 기간(첫 30 epochs) 동안 λ_a = 0.
    뉴런이 활성화 분포로 수렴한 후에만 pre-activation 규제 적용.
    """
    if epoch < warmup_epochs:
        return 0.0
    # Linear ramp-up over next 20 epochs
    ramp = min((epoch - warmup_epochs) / 20.0, 1.0)
    return base * ramp
```

#### Dead Square 판정·대응 프로토콜 (v3 신설)

**뉴런 사망 지표:**
```python
def dead_square_monitor(pre_activations, threshold=0.05):
    """
    각 은닉 뉴런 j에 대해:
      μ_j = mean(|W_1[j,:] · x + b_1[j]|) over train batch
      grad_j = mean(|∂L/∂W_1[j,:]|)
    μ_j < threshold AND grad_j < threshold → 뉴런 사망
    """
    dead_count = sum(mu_j < threshold and grad_j < threshold
                     for j in range(H))
    return dead_count
```

**대응 규칙 (학습 루프에 내장):**
- `dead_count == 0`: 정상 진행
- `dead_count ∈ [1, 2]`: 경고 로그, λ_a 자동 절반 하향, 학습 지속
- `dead_count ≥ 3`: 학습 중단, 전체 재초기화 (다른 seed 또는 `λ_a` 수동 재조정)

#### 하이퍼파라미터 (v3 업데이트)

| 항목 | 값 | 변경 |
|---|---|---|
| `λ_w` (W_1 L2) | `1e-3` | 유지 |
| **`λ_{w2}` (W_2 L2)** | **`1e-3`** | **v3 신설** — W_2 magnitude 폭주 방지 |
| `λ_a` base | `5e-5` | 유지 (단 warmup 후에만 적용) |
| `λ_a` warmup epochs | **`30`** | **v3 신설** |
| `λ_c` (consistency) | `0.03` | 유지 |
| Task weights | `[1.0, 0.3, 0.3, 0.3, 0.3]` | 유지 |
| Optimizer / lr | Adam, `1e-3 → 1e-5` cosine | 유지 |
| Batch size | 64 | 유지 |
| Max epochs | 300 | 유지 |
| Early stopping patience | 20 | 유지 |
| SWA window | 마지막 10 epochs | 유지 |

#### 초기화 전략 (v3 정규화)

**Xavier 표준 magnitude:** $\sigma_{\text{xavier}} = \sqrt{2/(8+8)} \approx 0.35$

| 레이어 | 초기화 |
|---|---|
| `W_1[0..3]` (anchor) | **의학적 방향을 Xavier magnitude로 L2 정규화** |
| `W_1[4..7]` (자유) | Xavier (× 1.0, v2의 `×1.5` 배수 근거 부재로 표준 복귀) |
| `b_1` | `N(0, 0.1²)` (v2 `U(-0.3, 0.3)` → 더 엄격한 Xavier 정렬) |
| `W_2` | Xavier 표준 |
| `b_2` | 0 |

**의학적 $W_1$ anchor 초기화 (정규화 적용, v3):**
```python
# 원시 방향 벡터 (의학적 의미)
raw_directions = np.array([
    [0, 0, 0, 0.7, 1.0, 1.0, 0, 0],   # 비만 축
    [0, -0.3, 1.0, 0, 0, 0, 0, 0],     # 근량 축
    [0.3, 0.3, 0, 0, 0, 0, 1.0, 0],    # 대사 축
    [0, -0.3, 0, 0, 0, 0, 0, 1.0],     # 수분 축
])

# Xavier magnitude로 L2 정규화 → anchor와 자유 뉴런의 pre-activation 규모 통일
xavier_std = np.sqrt(2.0 / (8 + 8))
W_1_init[0:4] = raw_directions / np.linalg.norm(raw_directions, axis=1, keepdims=True) * xavier_std * np.sqrt(8)
W_1_init[4:8] = xavier_random_init(4, 8, std=xavier_std)
```

**정규화 이유:** Anchor와 자유 뉴런의 pre-activation magnitude를 동일 규모로 유지 → `λ_a` 균등 적용 가능 (v2의 symmetry breaking 문제 해결).

---

### 2.6 Ensemble 전략 — Output Distillation (α ablation 의무화)

#### Flow (v2 유지)

```
Phase 1: 5 seeds teacher 학습 (각 SWA)
Phase 2: 소프트 라벨 y_soft = mean(5 teachers)
Phase 3: Student 재학습
  Loss = α * MSE(student, y_true) + (1-α) * MSE(student, y_soft)
Phase 4: Student의 weights.npz export
```

#### α Ablation (v3 신설)

**의무:** α ∈ {0.3, 0.5, 0.7} 3개 값으로 각각 student 학습 → **validation MAE 최소값 선택**.

```python
for alpha in [0.3, 0.5, 0.7]:
    student = train_student(alpha=alpha, teachers=teachers_5)
    val_mae[alpha] = evaluate(student, val_set)

best_alpha = argmin(val_mae)
final_student = retrain_with_full_train_val(best_alpha)
```

#### Teacher 다양성 판정 (v3 신설)

Teacher 5개가 동일한 회전 기저로 수렴했다면 앙상블 효과 없음. 따라서:

```python
def teacher_diversity(teachers):
    """
    5 teachers의 W_1 행렬을 Procrustes 정렬 후 평균 코사인 유사도 계산.
    유사도 < 0.95 = 충분한 다양성.
    """
    similarities = []
    for i, j in combinations(range(5), 2):
        W1_i_aligned = procrustes_align(teachers[i].W_1, teachers[j].W_1)
        sim = mean_cosine_similarity(W1_i_aligned, teachers[j].W_1)
        similarities.append(sim)
    return np.mean(similarities)

assert teacher_diversity(teachers) < 0.95, "Teachers 수렴 점 너무 유사, seed 변경 또는 초기화 변경"
```

---

### 2.7 평가 프로토콜 (v2에서 유지 + 경계값 flip 추가)

#### 이중 보고 구조 (v2 유지)

- **A. AI 성능** (실라벨 `overallScore`): MAE, R², 5등급 정확도, ±1 허용
- **B. 룰 재현 Sanity Check** (4 합성 카테고리): MSE per-task

#### 성능 목표 (baseline 측정 후 재교정 원칙 유지)

| 층위 | 지표 | 초기 목표 | 재교정 기준 |
|---|---|---|---|
| 평문 | MAE (0~100) | ≤ 5 | Ridge baseline × 1.0 이하 |
| 평문 | 5등급 정확도 | ≥ 85% | Majority-class + 15%p 이상 |
| 평문 | R² | ≥ 0.85 | Poly2+Ridge × 0.95 이상 |
| HE 추가 | MAE 증가 | ≤ 2 | paired bootstrap 95% CI 상한 |
| HE 추가 | 등급 불일치율 | ≤ 5% | 경계 ±2점 샘플 부분집합 별도 보고 |

#### Baseline (v2 유지)
Majority-class, 2-피처 로지스틱, k-NN, LinearRegression, Ridge, GBM, **PolynomialFeatures(d=2) + Ridge**, 03_KNHANES pre-train ablation.

#### 통계 검정 (v2 유지)
Paired bootstrap (1,000), Wilcoxon signed-rank, 95% CI, Repeated 5-fold (3 repeats), BH 보정.

#### Test Set 접근 프로토콜 (v2 유지 + 강제 메커니즘)
- Test set 6주차 최종 리포트 1회만 평가
- **강제:** `AI-HE/Training/.test_locked/` 디렉터리에 권한 격리, 또는 git pre-commit hook으로 test 경로 읽기 차단

#### 사후 분석 (v2 유지 + 1개 추가)
PDP, SHAP/group-permutation, Subgroup, Calibration, Worst-case error analysis, HE 경계값 flip 율, `w_j` Procrustes 정렬, **Teacher 간 다양성 리포트 (v3 신설)**.

---

### 2.8 가중치 파일 포맷 (v2에서 유지 + meta 확장)

```
weights.npz
├── W1, b1, W2, b2
├── activation: {"type": "square", "coeffs": [0, 0, 1], "coeffs_order": "ascending"}
├── norm_params
├── output_fields
└── meta: {
    ...
    "ensemble_method": "output_distillation",
    "teacher_seeds": [42, 43, 44, 45, 46],
    "teacher_diversity": float,             # v3 신설
    "student_alpha": float,                  # v3: best_alpha
    "student_alpha_grid": [0.3, 0.5, 0.7],  # v3 신설
    "lambda_a_warmup_epochs": 30,            # v3 신설
    "lambda_w2": 1e-3,                       # v3 신설
    "dead_count_final": int,                 # v3 신설
    "pre_activation_mean_per_neuron": list,  # v3 신설
    ...
}
```

---

## §3. HE 호환성 체크포인트

v3의 모든 변경은 HE 추론 그래프(Linear → Square → Linear)에 영향 없음.

### 1차 학습 직후 B에게 공유할 지표 (v3 확장)

- [ ] `pre_activation_magnitude`: mean, std, max per neuron
- [ ] `output_range` (clip 전): 각 출력별 min, max
- [ ] Worst 5 샘플의 $|(W_1 x + b_1)^2|_{\max}$
- [ ] **Dead neuron count (v3)**
- [ ] **Teacher diversity score (v3)**
- [ ] **`|W_2|_F` magnitude (v3)** — `λ_{w2}` 효과 검증

---

## §4. 기존 문서 변동사항 (v2에서 유지)

### 4.1 `Docs/Architecture/System-Design.md`
§3 `overallScore` 방향 "1.0 = 위험"으로 통일, §2 `heContext.remainingLevel: 2 → 0`, §5 `종합 등급 = grade(overallScore)`.

### 4.2 `Docs/Weekly-Plans/Development-Plan-10W.md`
3주차 이후 `AI·HE-A` / `AI·HE-B` 분리, 4~6주차 A 작업 상세화.

### 4.3 `AI-HE/Training/` 신설 (v3 파일 확장)

| 파일 | 내용 |
|------|------|
| `README.md` | 학습 절차, **Test peeking 금지 + Dead Square 프로토콜 + v3 metabolicRisk 공식** |
| `model.py`, `model_numpy.py` | PyTorch + NumPy 재구현 |
| `labels.py` | v3 라벨 공식 (tanh² metabolicRisk, τ 결정 알고리즘) |
| `train_teacher.py`, `train_student.py` | Teacher/Student 분리 |
| **`dead_square_monitor.py`** (v3) | 뉴런 사망 판정·대응 프로토콜 |
| **`teacher_diversity.py`** (v3) | Procrustes 정렬 + 코사인 유사도 |
| `eval.py`, `baselines.py`, `analysis.py` | 평가 전체 |
| `export_weights.py` | `.npz` 생성 |
| `tests/` | 수치 일치, 재현성, peeking 방지, **Dead Square 주입 테스트 (v3)** |

---

## §5. 실행 일정 (v2에서 유지)

### 4주차
- Day 1: 합의, VIF, 라벨 히스토그램, **τ 결정 알고리즘 실행**, Baseline 7종 시작
- Day 2~3: 인프라, PyTorch+NumPy 구현, Baseline 완료
- Day 4~5: 1차 학습 (warmup 30 epochs → `λ_a` 램프업), Dead Square 모니터링, 1차 리포트

### 5주차
- Teacher 5 학습 + 다양성 판정 + SWA
- Student α ablation (3회)
- Best student export v1.0 → B

### 6주차
- Test 1회 평가, PDP/SHAP/Subgroup/Calibration/Error analysis
- `w_j` Procrustes 정렬, 03 ablation, H ablation
- 모델 카드

---

## §6. 알려진 한계·실증 과제 (v2 계승 + v3 업데이트)

### 6.1 구조적 한계 (v2 유지)
- 의학적 $W_1$ 초기화 paint over — Procrustes 정렬로 방어 시도
- H = 8 과잉 파라미터화 가능성 — H=4/8/16 ablation으로 판정
- `x²` 활성화 3차 이상 비선형 표현 불가 — 구조적 상한

### 6.2 데이터·라벨 한계 (v2 유지)
- 04_NHANES 한국인 도메인 시프트
- 4 카테고리 라벨의 "룰 근사" 본질

### 6.3 실험 리스크 (v3 업데이트)
- **Distillation의 rank gap** (v3 신규 인식) — Teacher 5개 평균의 암시 rank가 40까지 가능, Student(rank ≤ 8)의 근사 gap 필연. 6주차에 "teacher 평균 vs student MAE gap" 별도 보고
- **Dead Square 재발 가능성** (v3 대응됨) — Warmup + 모니터링 + 자동 대응 프로토콜로 방어
- Consistency loss와 MSE gradient balance — `λ_c = 0.03` 추적
- 208건 validation 통계 한계 — Repeated 5-fold CV로 보완

### 6.4 실험 수 예산 (v3 업데이트)
- 기본 + Baseline + Ablation + Teacher 5 + Student 3(α) = 약 16회 (필수)
- Grid search (`λ_w, λ_{w2}, λ_a`) 3×3×3 = 27회 (v3: 하이퍼파라미터 2개 추가)
- Repeated 5-fold (3 repeats) × 8 모델 = 120회 (최종 비교용)
- **총 약 160회 학습**. 85 파라미터 모델이라 CPU 기준 실제 시간 부담은 분석·리포트 작성이 병목

---

## §7. 변경 이력

| 일자 | 버전 | 변경 요약 | 작성자 |
|------|------|------|--------|
| 2026-04-19 | v1 | 초안: 단일 출력, sigmoid 라벨, 가중치 평균 앙상블 | AI·HE-A |
| 2026-04-19 | v2 | 6단계 심화 논의 + 리뷰 2회 반영: 5 출력 복원, clip 라벨, Output Distillation, 이중 보고, rank-H 프레이밍 | AI·HE-A |
| 2026-04-19 | v3 | 정확성·완결성 리뷰 반영:<br>• Dead Square 방어 (warmup λ_a + 모니터링 프로토콜)<br>• metabolicRisk 재설계 (tanh² 기반, clip 제거)<br>• W₂ 비대칭 해소 (`λ_{w2}` 추가)<br>• Anchor 초기화 Xavier magnitude 정규화<br>• τ 결정 알고리즘 (분위수 기반)<br>• α ablation 의무화<br>• Consistency weighted_mean 명시<br>• Teacher 다양성 판정<br>• §9 임의값 3중 분류 신설 | AI·HE-A |

---

## §8. 미결 사항 (팀 합의 필요)

### 8.1 v3 제안 수용
- [ ] 본 제안서 v3를 v2 대체로 채택
- [ ] metabolicRisk 라벨 재설계 수용
- [ ] `λ_{w2}` 도입 수용
- [ ] Dead Square 프로토콜 수용

### 8.2 프론트/백엔드 영향 (v2에서 유지)
- [ ] System-Design §3 방향 통일
- [ ] `heContext.remainingLevel = 0` 응답 처리

### 8.3 A·B 공동 결정 (v2에서 유지 + 확장)
- [ ] Scale/Level 다이어그램 (v1 §2.3 계승)
- [ ] 가중치 포맷 `.npz` 스펙
- [ ] 검증 샘플 + 중간 tensor dump 전달 시점
- [ ] HE 호환 체크포인트 지표 수신 프로세스
- [ ] **Teacher diversity, Dead count 지표가 B에게 유의미한가 (v3)**

---

## §9. 임의값 분류와 실증 재결정 계획 (v3 신설)

v2 리뷰에서 "근거 없이 설정된 값 17개"로 지적된 항목을 3중 분류하여 처리 방침 명확화.

### A급 — 관행 수용 (실증 전 착수 가능)

실증 결과와 무관하게 표준 관행값으로 채택. 재결정 불필요.

| 값 | 위치 | 근거 |
|---|---|---|
| `λ_w = 1e-3` | §2.5 | sklearn 기본값 · NN 소형 모델 관행 |
| Adam | §2.5 | 표준 optimizer |
| `lr = 1e-3 → 1e-5 cosine` | §2.5 | Transformer 이후 표준 warmup+decay |
| Batch 64 | §2.5 | 2,088건 데이터에서 26 batch/epoch 적정 |
| SWA window 10 | §2.6 | SWA 원논문(Izmailov et al. 2018) 관행 |
| Max epochs 300 | §2.5 | Early stopping 전제 상한 |
| Early stopping patience 20 | §2.5 | NN 회귀 관행 |

### B급 — 1차 학습 후 재조정 (4주차 Day 5 리포트 기준)

초기값으로 시작하되, 1차 학습 결과의 **구체 지표**를 보고 재조정. 조정 규칙 사전 정의.

| 값 | 초기값 | 재조정 기준 |
|---|---|---|
| `λ_{w2}` | `1e-3` | `‖W_2‖_F` > 10 → `λ_{w2}` × 2, < 1 → × 0.5 |
| `λ_a` base | `5e-5` | Dead count ≥ 1 → `λ_a` × 0.5 (자동) |
| `λ_a` warmup epochs | `30` | 30 epoch에서도 pre-activation std < 0.1 → warmup 50으로 연장 |
| `λ_c` | `0.03` | consistency loss / total loss > 0.2 → `λ_c` × 0.5 |
| Task weights | `[1.0, 0.3, 0.3, 0.3, 0.3]` | Category MSE가 overall의 5배 이상 → 가중치 0.3 → 0.2 |
| `TAU_OBESITY, TAU_MUSCLE, TAU_HYDRATION` | 분위수 30 | 포화율 > 5% → target_positive_rate 조정 (25 또는 35) |
| `metabolicRisk` tanh 스케일 `1.0` | — | metabolicRisk std < 0.1 → 스케일 × 2 |
| Distillation `α` | {0.3, 0.5, 0.7} grid | Val MAE 최소값 선택 (ablation 의무) |
| Teacher seeds 5개 | {42..46} | Diversity < 0.95 → seed 범위 확장 |
| Consistency 가중치 `[0.25]×4` | 균등 | 실증 결과 편향 발견 시 overall 회귀 기반 재추정 |
| `b_1` 초기화 `N(0, 0.1²)` | — | 부호 분포 한쪽 쏠림 관찰 시 `N(0, 0.2²)` |

### C급 — 구조적 결정 (ablation으로 판정, v4 갱신 가능)

모델 구조 자체를 결정하는 값. 별도 ablation 실험으로 판정 후 필요 시 v4 제안.

| 값 | 초기값 | Ablation 범위 | 판정 기준 |
|---|---|---|---|
| **Hidden size H** | 8 | {4, 8, 16, 32} | Val MAE 최소 + 1 표준편차 이내 최소값 선택 |
| **의학적 anchor 뉴런 수** | 4 (4:4 분할) | {0, 2, 4, 6, 8} | Anchor 수에 따른 수렴 속도와 최종 MAE trade-off |
| **Anchor 방향 벡터** | §2.5 의학적 정의 | Procrustes 정렬 후 seed 간 안정성 | 5 seeds에서 anchor 뉴런 코사인 유사도 > 0.9 |
| **Activation `x²`** | 단순 제곱 | `x², ax²+bx+c` | `x²` 대비 개선 > 10% MAE 감소 시 전환 (6주차 이후) |
| **Xavier × 1.5 복원 여부** | Xavier × 1.0 | {× 1.0, × 1.5, × 2.0} | Dead count 0 유지되는 최대 분산 |
| **Consistency loss 유무** | 포함 | {포함, 제외} | overall 회귀 성능 저하 < 5% 시 consistency 유지 |

### 재결정 프로세스 (v3 신설)

```
4주차 Day 5:
  └─ 1차 학습 결과 리포트 생성
  └─ B급 17개 항목 각각에 재조정 규칙 적용 (자동 스크립트)
  └─ 조정 결과를 v3.1 supplementary로 기록

5주차:
  └─ 재조정된 하이퍼파라미터로 Teacher 5 학습
  └─ α ablation 수행 → best α 결정

6주차:
  └─ C급 ablation 수행 (H, anchor 수, activation 등)
  └─ 결과가 v3와 구조적으로 다르면 v4 제안서 작성
```

---

**본 제안서 v3는 v2의 정확성·완결성 지적을 반영한 갱신본이며, v2와 달리 "임의값"을 명시적 분류·재결정 계획으로 관리한다.** 채택 시 §8 미결 사항 확정 후 4주차 Day 1 착수 가능.
