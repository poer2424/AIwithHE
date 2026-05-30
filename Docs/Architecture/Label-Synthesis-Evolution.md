# 라벨 합성 공식 진화 기록 (Label Synthesis Evolution)

> **작성일:** 2026-05-12
> **상위 문서:** [AI-Model-Technical-Report.md](./AI-Model-Technical-Report.md)
> **관련 코드:** `AI-HE/Training/data.py` → `synthesize_labels()`
> **관련 결과:** `AI-HE/Training/results/final_report*.json`

본 문서는 NHANES 데이터셋에 없는 4개 카테고리 라벨(obesityRisk, muscleLoss, metabolicRisk, hydrationRisk)을 합성하는 공식이 v3 → v3.3 으로 진화한 과정과, 각 단계의 동기·실측 성능·발견된 한계를 기록한다.

---

## §1. 변경 요약

| 버전 | 일자 | 변경 핵심 |
|---|---|---|
| v3 | 초안 | 4 카테고리 합성 공식 초안 (sigmoid 기반) |
| v3.1 | 학습 인프라 구축 | `metabolicRisk = 1 - exp(-|BMR - expected|)` (절대값, U-shape) |
| **v3.2** | **2026-05-12** | metabolicRisk 단조 sigmoid 로 재설계 |
| **v3.3** | **2026-05-12** | muscleLoss·hydrationRisk 비율 → 선형 결합으로 변경 |

각 변경은 동일한 모델 구조(`Linear(8→H) → x² → Linear(H→5)`) 와 동일한 학습 파이프라인 하에서 라벨 공식만 수정하여 비교 가능성을 확보했다.

---

## §2. v3.2 변경 — metabolicRisk 단조화

### 동기
사용자가 발견한 증상: **BMR이 낮은 사용자에게도 metabolicRisk 출력이 40~50 범위에 고정** 되어 입력 변화에 반응하지 않음.

### 원인 분석
이전 공식:
```python
bmr_residual = bmr - bmr_expected
t_abs = np.abs(bmr_residual) / bmr_std       # ← 절대값 (양방향)
metabolic_risk = 1.0 - np.exp(-t_abs)         # U-shape
```

- 라벨이 양방향 (BMR이 너무 높거나 너무 낮으면 둘 다 위험) → U-shape
- rank-8 quadratic 모델이 U-shape 함수를 표현하기 어려움
- 모델이 학습을 포기하고 **평균값(~0.45) 으로 회귀** → 출력 고정

### 변경 후 공식
```python
bmr_deficit = bmr_expected - bmr             # 양수 = BMR 부족 = 위험
bmr_std = max(float(np.std(bmr_deficit)), 1e-3)
metabolic_risk = 1.0 / (1.0 + np.exp(-bmr_deficit / bmr_std))   # 단조 증가 sigmoid
```

의학적 의미: "기대 BMR 보다 낮을수록 대사 위험 ↑" — 갑상선·대사 저하 시나리오와 일치.

### 실측 결과
- metabolicRisk per-task MSE: **0.0671 → 0.0021 (x31.8 개선)**
- 단조성 검증: BMR 0.0 → 1.0 변화 시 metabolicRisk 출력 1.000 → 0.000 (완전 단조)
- overallScore Test MAE: 0.350 → 0.265 (-24%, 공유 기저 학습 개선 효과)

---

## §3. v3.3 변경 — muscleLoss·hydrationRisk 비율 제거

### 동기
v3.2 적용 후 잔존 학습 어려움: **muscleLoss MSE 0.00330, hydrationRisk MSE 0.00080** — 다른 task 대비 여전히 높음.

### 원인 분석
이전 공식:
```python
smi = smm / (weight + EPS)                   # ← 비율
muscle_raw = -smi
muscle_loss = sigmoid(...)

tbw_ratio = tbw / (weight + EPS)             # ← 비율
hydration_raw = -tbw_ratio
hydration_risk = sigmoid(...)
```

핵심 문제: `Linear → x² → Linear` 는 다항식 모델로 **나눗셈(비율) 을 정확히 표현할 수 없음**. Taylor 무한급수 근사가 필요하므로 rank-8 quadratic 표현력의 큰 부분을 비율 학습에 소모.

### 변경 후 공식
```python
muscle_raw = 0.3 * weight - smm              # 체중 많고 SMM 적으면 위험
hydration_raw = 0.5 * weight - tbw            # 체중 많고 TBW 적으면 위험
```

의학적 의미: 체격이 크면 그만큼 더 많은 SMM·TBW 가 필요하다는 직관 보존. 단 비율 대신 가중 차이로 표현.

### 실측 결과 (v3.2 → v3.3)
- muscleLoss MSE: 0.00330 → **0.00029 (x11.4 개선)**
- hydrationRisk MSE: 0.00080 → **0.00018 (x4.4 개선)**
- overallScore Test MAE: 0.265 → **0.191 (-28%, 공유 기저 추가 개선)**
- 단조성 검증:
  - SMM ↓ → muscleLoss ↑ (Δ -0.805) ✓
  - weight ↑ → muscleLoss ↑ (Δ +0.163) ✓
  - TBW ↓ → hydrationRisk ↑ (Δ -0.353) ✓

---

## §4. 누적 성능 비교 (Test set 1회 평가)

### 전체 지표

| 지표 | v3.1 원본 | v3.2 metabolic 단조 | **v3.3 비율 제거** | 누적 개선 |
|---|---:|---:|---:|---:|
| overallScore MAE | 0.350 | 0.265 | **0.191** | **-45%** |
| Grade Acc | 0.981 | 0.995 | 0.995 | +1.4%p |
| ±1 Grade | 1.000 | 1.000 | 1.000 | — |
| R² | 0.9993 | 0.9996 | 0.9998 | +0.0005 |

### Per-task MSE 진화

| Task | v3.1 | v3.2 | v3.3 | 누적 개선 |
|---|---:|---:|---:|---:|
| obesityRisk | 0.00070 | 0.00056 | 0.00056 | x1.2 |
| **muscleLoss** | 0.00626 | 0.00330 | **0.00029** | **x21.7** |
| **metabolicRisk** | 0.06714 | 0.00211 | **0.00171** | **x39.2** |
| **hydrationRisk** | 0.00099 | 0.00080 | **0.00018** | **x5.6** |
| overallScore | 0.00002 | 0.00001 | 0.00001 | x3.4 |

### Autopilot 행보

| 버전 | iteration | 최종 H | 최종 task_weights |
|---|---|---|---|
| v3.1 | 3 | 8 | (0.3, 0.1, 0.1, 0.3, 1.0) |
| v3.2 | 5 | 32 | (0.3, 0.1, 0.1, 0.3, 1.0) |
| v3.3 | 5 | 32 | (0.3, 0.3, 0.1, 0.3, 1.0) |

라벨이 학습 가능 형태로 바뀔수록 autopilot 이 **더 큰 모델 표현력(H=32)** 을 안정적으로 활용. v3.3 에서 muscle weight 가 0.1 → 0.3 으로 자동 상향된 것은 카테고리가 학습 가능해진 결과를 autopilot 이 반영한 것.

---

## §5. v3.3 의 알려진 한계 — muscleLoss ↔ hydrationRisk 상관 +0.87

### 발견된 부작용
v3.3 의 두 라벨 공식이 모두 `α·weight - X` 패턴이므로 **weight 가 공통 분모**처럼 작동:

```
       라벨 상관    모델 출력 상관
muscleLoss ↔ hydrationRisk:   +0.840       +0.870
```

라벨 상관과 모델 출력 상관이 거의 일치 — 모델이 라벨을 충실히 학습한 결과이지 모델 결함은 아님.

### 영향 평가

| 관점 | 평가 |
|---|---|
| **의학적 타당성** | △ 부분적으로 자연스러움 (체격이 큰 사람은 SMM·TBW 상대 부족이 동반 경향). 다만 0.87은 다소 과도 |
| **영양제 추천 중복** | ✓ 무해 — 단백질·BCAA(근손실) vs 전해질·비타민(수분)은 카테고리가 달라 추천 다양성 유지 |
| **사용자 UX** | ⚠ 두 카테고리 등급이 거의 같이 매겨질 가능성 — "왜 항상 같이 위험?" 의문 가능 |
| **5등급 매핑** | ⚠ 카테고리 독립성 일부 손실 |
| **모델 학습 안정성** | ✓ 긍정적 — 공유 기저가 두 task 동시 학습으로 안정 |

### 의사 결정 — 유지

본 한계는 다음 이유로 수용:
1. **정확도 이득이 압도적** — Test MAE 28% 추가 감소
2. **영양제 추천 시스템에서 실질 가치 손실 작음** — 다른 영양제 카테고리
3. **변경 비용 대비 효과** — `data.py` 6줄 변경
4. **단조성·HE 호환·API 계약 모두 보존**

발표·UI 에서 다음을 명시할 것:
> "근손실 위험과 수분 부족 위험은 체격 요인으로 인해 함께 나타나는 경향이 있습니다."

---

## §6. 향후 개선 후보 (현재는 적용하지 않음)

| 후보 | 예상 효과 | 비용 |
|---|---|---|
| hydration 공식에 `tbw_norm` 직접 의존 강화 | muscle/hydration 상관 0.87 → 0.5~0.6 | data.py 1줄 |
| 입력 피처에 `smm/weight`, `tbw/weight` 비율 추가 | 모든 task 추가 개선 가능 | 큰 비용 (HE 엔진·Frontend·API 영향) |
| metabolic 라벨에 양방향 위험 별도 카테고리 분리 (대사 항진 vs 저하) | 의학적 정밀성 향상 | 출력 차원 변경, System-Design 수정 |

---

## §7. 의사 결정 이력

| 일자 | 결정 | 근거 |
|---|---|---|
| 2026-05-12 | v3.2 적용 — metabolicRisk 단조화 | 모델 평균회귀 증상 해결 |
| 2026-05-12 | v3.3 적용 — 비율 제거 | muscle/hydration MSE 추가 5~22배 개선 |
| 2026-05-12 | v3.3 유지 결정 | 정확도 이득 > 카테고리 독립성 손실 |

---

## §8. 재현 정보

### 결과 백업 위치
- `AI-HE/Training/results/final_report_before_metabolic_fix.json` — v3.1 (원본)
- `AI-HE/Training/results/final_report_before_ratio_fix.json` — v3.2
- `AI-HE/Training/results/final_report.json` — **v3.3 (현재 활성)**
- `AI-HE/Training/results/best_config_before_metabolic_fix.json` — v3.1 config

### 최종 산출물 (v3.3 기준)
- `AI-HE/Training/checkpoints/weights.npz` — HE 엔진 인계용
- `AI-HE/Training/checkpoints/validation_samples.npz` — 검증 샘플 20개
- `AI-HE/Training/checkpoints/student_best.pt` — PyTorch 체크포인트

### 재현 절차
```bash
cd AI-HE/Training
python autopilot.py       # 5 iter, 약 1분
python distill.py         # 5 teachers + α ablation
python finalize.py        # Test 평가 + weights.npz export
```

---

## §9. 핵심 교훈

본 진화 기록에서 도출된 일반 원칙:

1. **사용자가 발견한 증상이 가장 중요한 진단 신호** — "40~50 고정" 증상이 라벨 U-shape 의 모델 평균회귀 결과임을 추적
2. **라벨 형태가 모델 표현력과 정렬되어야 함** — Linear→x²→Linear 는 비율(나눗셈) 표현 불가, 선형 결합으로 변환 필요
3. **단조성은 의학적 직관과 모델 학습 가능성을 동시에 만족시키는 핵심 속성**
4. **라벨 변경이 다른 task 학습에도 파급 효과** — metabolic 학습 가능해지면 공유 기저가 더 풍부해져 모든 task 개선
5. **솔직한 한계 문서화** — muscle ↔ hydration 상관 0.87 같은 부작용을 은폐하지 않고 발표·문서에 명시
