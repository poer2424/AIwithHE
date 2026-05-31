# AI 모델 기술 보고서

> **작성일:** 2026-04-19
> **대상:** AI·HE 파트 설계·구현 산출물
> **관련 산출물:**
> - 제안서: [AI-Model-HE-Integration-Proposal-v3.md](../Proposals/AI-Model-HE-Integration-Proposal-v3.md)
> - 코드: `AI-HE/Training/`
> - 최종 가중치: `AI-HE/Training/checkpoints/weights.npz`
> - 결과: `AI-HE/Training/results/final_report.json`

본 문서는 동형암호 기반 인바디 분석 서비스의 AI 모델 제작에 직·간접적으로 영향을 끼친 **모든 기술을 카테고리별로 정리**한 기술 보고서다. 각 기술은 **원전·핵심 원리·본 프로젝트에서의 적용**을 함께 기술한다.

---

## §1. 동형암호 (Homomorphic Encryption) 계열

### 1.1 CKKS Scheme (Cheon-Kim-Kim-Song, 2017)

| 항목 | 내용 |
|---|---|
| **원전** | Cheon, J.H., Kim, A., Kim, M., Song, Y. — "Homomorphic Encryption for Arithmetic of Approximate Numbers," ASIACRYPT 2017 |
| **원리** | 실수 근사 산술을 지원하는 격자 기반 FHE 스킴. 암호문에 대한 덧셈·곱셈·회전(rotation)이 평문 근사 연산으로 대응 |
| **본 프로젝트 적용** | 입력 인바디 8필드를 ciphertext 하나에 SIMD 패킹, HE 추론 후 결과를 복호화. `polyModulusDegree=8192`, `coeffModulusBits=[60,40,40,60]`, `scale=2^40`으로 128-bit 보안 유지 |
| **파급 효과** | 본 모델의 구조적 제약(곱셈 예산 2회, 활성화 다항식 근사, 평문 가중치 인코딩 전략) 전부 CKKS 특성에서 파생 |

### 1.2 Microsoft SEAL 라이브러리

| 항목 | 내용 |
|---|---|
| **원전** | Microsoft Research — SEAL (Simple Encrypted Arithmetic Library), 2018~ |
| **원리** | CKKS·BFV 스킴의 C++ 레퍼런스 구현. relinearization, rescale, modulus switching 등 저수준 연산 노출 |
| **본 프로젝트 적용** | `System-Design.md §4` 라이브러리 선정. EvalKeys (`relinKeys`, `galoisKeys`)를 브라우저에서 생성해 서버로 전송하는 구조의 기반 |

### 1.3 곱셈 깊이 제약 (Multiplicative Depth)

| 항목 | 내용 |
|---|---|
| **원리** | CKKS에서 곱셈 1회마다 scale이 제곱되어 rescale로 복구해야 하며, 각 rescale은 레벨 체인을 1단계 소비. `coeffModulusBits=[60,40,40,60]` → rescale 가능 횟수 2회 |
| **본 프로젝트 적용** | 모델을 `Linear → Square → Linear` 구조로 고정. Square(cipher²) + Linear2(plain×cipher) = 정확히 곱셈 2회 소진 |
| **코드** | `AI-HE/Training/model.py` `QuadraticHE` |

### 1.4 다항식 활성화 근사 (Polynomial Activation Approximation)

| 항목 | 내용 |
|---|---|
| **원전** | Gilad-Bachrach et al. — "CryptoNets: Applying Neural Networks to Encrypted Data with High Throughput and Accuracy," ICML 2016 |
| **원리** | CKKS는 ReLU·sigmoid 같은 비다항 함수를 직접 평가 불가. degree-2 다항식 `f(x) = x²` 으로 비선형성을 흉내내면 깊이 1만 소비하며 학습·추론 양측 호환 |
| **본 프로젝트 적용** | 활성화 `f(x) = x²` 채택. v1~v3 검토에서 `ax²+bx+c` 확장은 표현력 이득 없음을 증명(활성화 내 bias는 `Linear₁`의 bias로 포섭됨) |
| **코드** | `AI-HE/Training/model.py` `forward_with_pre` |

### 1.5 슬롯 패킹 / SIMD

| 항목 | 내용 |
|---|---|
| **원전** | Smart-Vercauteren packing (2011, 2014) |
| **원리** | CKKS의 `N/2`개 슬롯 벡터에 여러 값을 패킹해 element-wise 연산으로 동시 계산. Tile packing은 구현 단순, Diagonal packing(Halevi-Shoup)은 행렬-벡터 곱 3~5배 고속 |
| **본 프로젝트 적용** | 입력 8필드를 슬롯 0~7에 직접 패킹. Tile packing 채택(구현 단순성 우선, 9주차 Diagonal 전환 여지) |

### 1.6 Scale 및 Level 관리

| 항목 | 내용 |
|---|---|
| **원리** | CKKS 곱셈 후 scale은 `s²`가 되므로 rescale로 `s`로 복구 + level 1 감소. 덧셈은 scale 일치 필요. Plain-cipher 곱셈에서는 plaintext를 `ct.parms_id()`에 맞춰 encode |
| **본 프로젝트 적용** | `Linear₁(plain·cipher) + rescale` → `Square(cipher²) + relin + rescale` → `Linear₂(plain·cipher) + rescale` → level 0 반환. `heContext.remainingLevel = 0` 응답 스펙 |
| **참고** | 제안서 v1 §2.3 Scale/Level 다이어그램, 리뷰에서 "rescale 3회는 예산 소진" 지적 반영 |

---

## §2. Privacy-Preserving 머신러닝 계보

### 2.1 CryptoNets (2016)

CKKS/FV 기반 MNIST 분류로 **모든 비선형성을 `x²`로 대체**하는 계보의 출발점. 본 모델은 입력 크기만 차이가 있을 뿐 구조적으로 직접 후속. 다만 CryptoNets는 분류(batch norm 포함 H≥100), 본 프로젝트는 회귀(H=32, batch norm 없음)로 맥락 차이 존재.

### 2.2 GAZELLE, Delphi, Cheetah 등 후속 연구

| 시스템 | 기여 |
|---|---|
| **GAZELLE** (Juvekar et al., USENIX 2018) | Homomorphic + MPC 하이브리드, 비선형 계층을 OT로 처리 |
| **Delphi** (Mishra et al., USENIX 2020) | 사전 계산 + 다항식 활성화 최적화 |
| **Cheetah** (Huang et al., USENIX 2022) | Silent OT + HE 혼합으로 지연 대폭 감소 |

본 프로젝트는 **순수 HE** 경로 (MPC 미도입). 클라이언트-서버 non-interactive 추론으로 구조 단순화.

### 2.3 클라이언트 측 키 관리

| 항목 | 내용 |
|---|---|
| **원리** | SecretKey(SK)는 절대 서버에 보내지 않음. PublicKey + EvalKeys만 서버 전송 |
| **본 프로젝트 적용** | `System-Design §4` 키 수명 정책: SK는 브라우저 메모리에만, 매 분석마다 새 키 쌍 생성, localStorage 저장 금지 |

---

## §3. 모델 아키텍처 이론

### 3.1 Rank-Constrained Quadratic Form

| 항목 | 내용 |
|---|---|
| **원리** | `Linear(d→H) → x² → Linear(H→k)` 구조는 수학적으로 $y_k = x^\top A_k x + \alpha_k^\top x + c_k$ 형태로 전개되며, $A_k = \sum_j W_2[k,j] w_j w_j^\top$는 **rank ≤ H 대칭 행렬**. 5개 출력이 동일한 $\{w_j w_j^\top\}$ 기저를 공유 |
| **본 프로젝트 적용** | 제안서 v2 §2.2에서 수학적 프레이밍 확정 — "신경망"이 아닌 "rank-H 공유 기저 2차 다항 회귀"로 재정의 |
| **귀결** | H=8 sweet spot 수학적 근거 (H≥8이면 full-rank 대칭 행렬 표현 가능), Linear₁ bias 구조적 필수성 증명 |

### 3.2 Positive Semidefinite 분해 (Mercer-style)

Rank-$r$ PSD 행렬 $M \in \mathbb{R}^{d\times d}$는 $M = \sum_{j=1}^r \lambda_j v_j v_j^\top$으로 분해됨. 우리 모델의 $A_k$는 PSD가 아닐 수 있지만 $W_2[k,j]$의 부호로 음의 고유값도 포함 가능. 학습된 $w_j$는 "공유 잠재 방향" 해석 대상.

### 3.3 Xavier / Glorot 초기화 (Glorot & Bengio, 2010)

| 항목 | 내용 |
|---|---|
| **원전** | "Understanding the difficulty of training deep feedforward neural networks," AISTATS 2010 |
| **원리** | $\text{Var}(W) = 2/(\text{fan\_in} + \text{fan\_out})$로 설정해 layer-wise 분산 보존 |
| **본 프로젝트 적용** | 자유 뉴런 표준 Xavier. 의학적 anchor 4개는 원시 방향 벡터를 Xavier magnitude(≈0.35)로 L2 정규화 |
| **코드** | `AI-HE/Training/model.py` `medical_init_W1` |

### 3.4 Medical Prior Initialization (의학적 Inductive Bias)

도메인 지식(비만/근량/대사/수분 축)을 은닉 뉴런의 초기 방향으로 주입. 리뷰에서 "공유 기저의 치환 불변성으로 학습 중 paint over될 수 있음" 지적 → `W_2` L1 sparsity 또는 사후 Procrustes 정렬로 방어 시도. 실제 실험에서 H=32로 확장 시 자유 뉴런 28개가 anchor 4개를 압도해 paint over 관측됨.

---

## §4. Multi-Task Learning

### 4.1 Hard Parameter Sharing

| 항목 | 내용 |
|---|---|
| **원전** | Caruana, "Multitask Learning," Machine Learning 1997 |
| **원리** | 여러 task가 공유 은닉 표현을 학습하고 task-specific 헤드로 분리 |
| **본 프로젝트 적용** | 5개 출력이 `Linear₁(8→H) → x²` 공유 인코더를 사용, `Linear₂`의 각 행이 task-specific 선형 결합 |

### 4.2 Weighted Multi-Task Loss

| 항목 | 내용 |
|---|---|
| **원리** | $\mathcal{L} = \sum_k w_k \text{MSE}(y_k, \hat{y}_k)$. task 간 난이도·중요도 차이를 가중치로 조정 |
| **본 프로젝트 적용** | 최종 설정: `overall 2.0, 각 카테고리 0.3` — 실라벨(overall)이 합성라벨(4 카테고리)보다 우선 |
| **코드** | `AI-HE/Training/train.py` `compute_loss` |

### 4.3 Output Consistency Loss

자체 설계 요소. $\mathcal{L}_{\text{consist}} = \text{MSE}(\hat{y}_{\text{overall}}, \tfrac{1}{4}\sum \hat{y}_{\text{cat}})$. overallScore가 4개 카테고리 위험도의 균등 평균과 가깝도록 soft constraint. 실험에서 $\lambda_c$를 0으로 수렴시키는 것이 MAE에 유리했음.

---

## §5. Regularization 계열

### 5.1 L2 Weight Decay (Tikhonov)

| 항목 | 내용 |
|---|---|
| **원전** | Tikhonov, "Solution of incorrectly formulated problems and the regularization method," 1963 |
| **원리** | Loss에 $\lambda \|W\|_F^2$ 추가, 큰 weight에 penalty |
| **본 프로젝트 적용** | `W_1`에 $\lambda_{w1}$, `W_2`에 $\lambda_{w2}$ 비대칭 규제. v3에서 W₂ 전용 regularization 추가(리뷰 [N] 대응). 자율 루프에서 `1e-3 → 3.9e-6`까지 단계적 하향 |

### 5.2 Pre-activation L2 (자체 설계)

v3의 핵심 regularization. $\lambda_a \|W_1 x + b_1\|^2$ 을 추가해 은닉 활성화 magnitude를 직접 제어 → CKKS scale 안정성 향상 + Dead Square 방어.

- **Dead Square 역설**: `x²` gradient = $2(W_1 x + b_1)$이므로 pre-activation을 0으로 끌면 gradient도 소실 → 뉴런 사망
- **Warmup-aware schedule**: 첫 30 epochs는 $\lambda_a = 0$, 이후 선형 ramp-up. `AI-HE/Training/train.py` `lambda_a_schedule`
- **Dead Square 모니터링**: 뉴런별 $|\mu_j|$ 추적, threshold 미만 시 `λ_a` 자동 절반, 과도 시 halt

### 5.3 Early Stopping

| 원리 | Validation metric이 개선되지 않으면 학습 중단. Overfitting 방지의 가장 간단하고 효과적인 기법 |
|---|---|
| 본 프로젝트 | `patience=20` 기본, val MAE 기준. `AI-HE/Training/train.py` |

---

## §6. 모델 앙상블·평균화

### 6.1 Stochastic Weight Averaging (SWA)

| 항목 | 내용 |
|---|---|
| **원전** | Izmailov et al., "Averaging Weights Leads to Wider Optima and Better Generalization," UAI 2018 |
| **원리** | 학습 후반의 여러 checkpoint weight를 평균 → flatter minima 탐색, 일반화 개선 |
| **본 프로젝트 적용** | 각 teacher의 마지막 10 epochs weight 평균. `torch.optim.swa_utils.AveragedModel` 사용 |

### 6.2 Knowledge Distillation

| 항목 | 내용 |
|---|---|
| **원전** | Hinton, Vinyals, Dean — "Distilling the Knowledge in a Neural Network," NIPS Deep Learning Workshop 2014 |
| **원리** | Teacher 모델의 예측(soft target)을 Student가 모방하면서 ground truth도 함께 학습: $\mathcal{L} = \alpha \mathcal{L}_{\text{hard}} + (1-\alpha) \mathcal{L}_{\text{soft}}$ |
| **본 프로젝트 적용** | 5 teachers의 평균 예측을 soft label로 student에게 증류. α ablation 의무화 {0.3, 0.5, 0.7}, 실험에서 α=0.3 최적 |
| **코드** | `AI-HE/Training/distill.py` |

### 6.3 Output-space vs Weight-space Ensemble

| 방식 | 특성 |
|---|---|
| Weight-space averaging | NN 파라미터 공간의 비볼록성·회전 등가 솔루션으로 인한 파괴적 간섭 위험 (`(W_1, W_2)` vs `(W_1 Q, Q^\top W_2)`) |
| Output-space averaging (본 프로젝트) | 회전 등가 솔루션들이 동일 출력을 내므로 평균 안전. Student 학습 시 자기 자신의 회전 기저 선택 |

리뷰에서 "회전 대칭성 붕괴" 지적 후 Weight-space에서 Output-space distillation으로 전환. HE 비용 0 유지 (단일 student export).

### 6.4 Rotation Equivalence of Neural Networks

2차 모델 `(W_1 Q)(Q^\top W_2)` 변환 하에 출력 불변. 이 대칭성이 weight-space 평균 시 충돌을 일으킴. Procrustes alignment는 두 모델 간 회전 Q를 추정.

---

## §7. 최적화 기법

### 7.1 Adam Optimizer

| 항목 | 내용 |
|---|---|
| **원전** | Kingma & Ba — "Adam: A Method for Stochastic Optimization," ICLR 2015 |
| **원리** | 1차·2차 gradient moment의 exponential moving average로 adaptive learning rate |
| **본 프로젝트 적용** | `lr=1e-3` 시작, `weight_decay=0` (수동 L2로 제어) |

### 7.2 Cosine Annealing with Warmup

| 항목 | 내용 |
|---|---|
| **원전** | Loshchilov & Hutter, "SGDR: Stochastic Gradient Descent with Warm Restarts," ICLR 2017 |
| **원리** | 학습률을 초기에 선형 warmup, 이후 cosine으로 점진 감소 → 수렴 안정 + 탐색 강화 |
| **본 프로젝트 적용** | 5 epoch linear warmup, `1e-3 → 1e-5` cosine decay over max_epochs |
| **코드** | `AI-HE/Training/train.py` `cosine_lr` |

### 7.3 Minibatch SGD

Batch 64, 2,088건에서 batch 32회/epoch. 소규모 데이터에서는 full-batch가 이론적으로 가능하지만 noise injection 효과를 위해 minibatch 유지.

---

## §8. 통계 검증·분석

### 8.1 Bootstrap Confidence Intervals

| 항목 | 내용 |
|---|---|
| **원전** | Efron, "Bootstrap Methods: Another Look at the Jackknife," Annals of Statistics 1979 |
| **원리** | 원 샘플에서 복원 추출로 통계량 분포 근사 → CI 계산 |
| **본 프로젝트 적용** | Baseline MAE 95% CI, NN vs Ridge paired bootstrap 1000회 |
| **코드** | `AI-HE/Training/baselines.py` `bootstrap_ci`, `finalize.py` `paired_bootstrap_vs_ridge` |

### 8.2 Paired Bootstrap for Model Comparison

쌍체 샘플 (같은 테스트 케이스에서 NN 오차 vs Ridge 오차)에서 차이의 분포를 bootstrap. p-value = "NN이 Ridge보다 나쁜 경우의 비율". 실험 결과 **P(NN worse than Ridge) = 1.000** — 선형 라벨 환경에서 Ridge 구조적 우위 재확인.

### 8.3 Wilcoxon Signed-Rank Test

비모수 쌍체 비교. 제안서 v3에서 paired bootstrap과 병행 도입 권장(구현은 scipy.stats).

### 8.4 Procrustes Analysis

| 항목 | 내용 |
|---|---|
| **원전** | Schönemann, "A generalized solution of the orthogonal Procrustes problem," Psychometrika 1966 |
| **원리** | 두 행렬 $A, B$에 대해 $\|A - BR\|$을 최소화하는 직교 회전 $R$을 구함: $R = UV^\top$ where $BS A^\top = U\Sigma V^\top$ |
| **본 프로젝트 적용** | Teacher 간 $W_1$ 정렬 후 코사인 유사도로 다양성 측정 |
| **코드** | `AI-HE/Training/distill.py` `teacher_diversity` using `scipy.linalg.orthogonal_procrustes` |

### 8.5 Cosine Similarity

벡터 간 각도 기반 유사도 $\cos\theta = a \cdot b / (\|a\|\|b\|)$. Procrustes 정렬 후 teacher pair의 row-wise 코사인 평균으로 다양성 지표 0.36 측정 (v3 기준 < 0.95 충족).

### 8.6 Variance Inflation Factor (VIF)

| 항목 | 내용 |
|---|---|
| **원리** | 특정 피처를 다른 피처로 회귀했을 때 $R_j^2$에서 $\text{VIF}_j = 1/(1-R_j^2)$. VIF > 10이면 심한 다중공선성 |
| **본 프로젝트 적용** | 04_NHANES 8 피처 중 BMR이 유일한 파생, 나머지 생리적 공선성 존재 (weight↔BMI, bfp↔bfm). 제안서 §3에서 진단 계획 수립 |

---

## §9. 데이터셋·도메인 기술

### 9.1 NHANES 2003-2004 (U.S. CDC)

| 항목 | 내용 |
|---|---|
| **출처** | National Health and Nutrition Examination Survey, U.S. Centers for Disease Control and Prevention |
| **본 프로젝트 적용** | 04번 데이터셋 2,088건 (BIA + DXA 병행 측정), 7개 원본 필드 + BMR 1개 파생 |

### 9.2 측정 기법

| 기법 | 원리 |
|---|---|
| **BIA** (Bioelectrical Impedance Analysis) | 저전류에 대한 체수분 저항으로 체성분 추정 |
| **DXA** (Dual-energy X-ray Absorptiometry) | 이중 에너지 X선으로 골밀도·지방·근량 측정, 골드 스탠다드 |
| **BMX** (Body Measures) | 키·체중 등 기본 인체 측정 |

### 9.3 임상 파생 공식

| 공식 | 수식 | 본 프로젝트 적용 |
|---|---|---|
| **Mifflin-St Jeor (1990)** | 남: $10W + 6.25H - 5A + 5$, 여: $-161$ | BMR 파생 |
| **Watson (1980)** | 남: $2.447 - 0.09156A + 0.1074H + 0.3362W$ | TBW (04에선 원본 사용) |
| **Lee et al. (2000, AJCN)** | $0.244W + 7.80H(m) + 6.6\text{Sex} - 0.098A - 3.3$ | SMM (04에선 DXA 원본) |
| **Deurenberg et al. (1991)** | $1.20\text{BMI} + 0.23A - 10.8\text{Sex} - 5.4$ | BFP (04에선 BIA 원본) |

v3 §2.4 라벨 합성에서 `bmr_expected`는 학습 데이터에서 $\text{BMR} \sim a_w W + a_h H + b$로 회귀 적합 후 기대치 산출에 사용.

### 9.4 Min-Max 정규화

$x_{\text{norm}} = (x - \min) / (\max - \min)$. System-Design §3 사전 정의된 min/max로 프론트엔드·학습·HE 모두 동일 파라미터 사용 보장.

### 9.5 WHO / Asian BMI 기준

성인 비만 기준 차이: WHO 25 vs Asian 23. 본 프로젝트는 04_NHANES(미국) 단독 사용, 도메인 시프트를 "알려진 한계"로 모델 카드에 명시.

---

## §10. 라벨 합성 기술

### 10.1 Sigmoid Soft Thresholding

$\sigma((x - \tau)/s)$로 경계를 부드럽게 만듦. v2에서 $\sigma$를 좁게 설정해 포화 문제 → v3에서 `scale = std(raw)`로 완화. 최종 구현은 실증 후 sigmoid 유지.

### 10.2 Tanh² U-shape Label

$\tanh^2(x)$는 $x=0$에서 0, $|x| \to \infty$에서 1로 수렴. Clip 없이 자연 [0,1] 매핑. BMR 편차의 U-shape 위험도 표현에 사용.

- 대체 후보: $1 - \exp(-kx^2)$ (가우시안 보수) — 큰 편차에서 포화로 기각
- Taylor 전개: $\tanh^2(t) \approx t^2 - \tfrac{2}{3}t^4 + \cdots$, 2차 모델 근사 상성 좋음

### 10.3 Quantile-based Thresholding

$\tau = Q_{1-p}(\text{raw})$로 정의 (여기서 $p$는 목표 양성 비율). 분포 비의존, 데이터 주도적 임계값 결정. v3 §2.4 알고리즘화.

### 10.4 라벨 진화 (v3 → v3.3)

학습 인프라 구축 이후 라벨 합성 공식은 두 번 더 진화했다 (v3.2, v3.3). 핵심 변경:

- **v3.2** — `metabolicRisk` 를 절대값 U-shape 에서 단조 sigmoid 로 재설계 → metabolic per-task MSE x31.8 개선
- **v3.3** — `muscleLoss` · `hydrationRisk` 라벨에서 비율 (`smm/weight`, `tbw/weight`) 을 선형 결합 (`α·weight - X`) 으로 교체 → muscle MSE x21.7, hydration MSE x5.6 개선
- 누적 효과: overallScore Test MAE **0.350 → 0.191 (-45%)**, 모든 task MSE 개선

각 변경의 동기·실측 성능·발견된 한계 (특히 v3.3 의 `muscleLoss ↔ hydrationRisk` 상관 0.87) 는 별도 문서에 상세 기록:

→ **[Label-Synthesis-Evolution.md](./Label-Synthesis-Evolution.md)** — 라벨 합성 공식 진화 기록

---

## §11. 자율 하이퍼파라미터 튜닝

### 11.1 Rule-based Auto-adjustment

Bayesian Optimization이나 grid search 대신 **규칙 기반 drill-down**. B급 11개 규칙을 사전 정의, 학습 결과 지표를 기반으로 다음 iteration 파라미터 자동 생성.

- 예: `||W_2||_F > 10 → λ_w2 *= 2`
- 예: `MAE in [1.5, 4]*target → λ_w x 0.5, λ_c x 0.3`
- 예: `No improvement 3 iters → C급: H *= 2`

**코드:** `AI-HE/Training/autopilot.py` `compute_adjustments`

### 11.2 Dead Neuron Detection (Dead ReLU 유비)

| 원리 | ReLU network에서 pre-activation이 음의 영역에 고정되면 gradient = 0, 뉴런 사망 영구화. 본 프로젝트의 `x²` 구조에서는 pre-activation이 0 근처에 고정되면 gradient 소실 |
|---|---|
| 본 프로젝트 | 뉴런별 $|\mu_j| < 0.05$ AND $|\nabla_{W_1[j]}| < 0.05$ 시 사망 판정. 3단계 대응: 경고 → λ_a 절반 → halt |
| 코드 | `AI-HE/Training/train.py` `monitor_pre_activations` |

### 11.3 Catastrophic Failure Recovery

자율 루프에서 `R² < 0` 또는 `MAE > 10` 시 이전 best config로 롤백. 본 프로젝트 실험에서 H=32 전환 시 발생, 복구 후 정상 수렴 달성.

### 11.4 Monitor-and-Halt Pattern

학습 중 지표 임계값 위반 시 조기 중단 → 시간 낭비 방지. Early stopping의 안정성 확장.

---

## §12. 모델 해석 기법 (계획됨, 일부 구현)

### 12.1 Partial Dependency Plot (PDP)

| 원전 | Friedman, "Greedy Function Approximation: A Gradient Boosting Machine," Annals of Statistics 2001 |
|---|---|
| 원리 | 한 피처를 범위에서 변화시키며 나머지 피처는 평균 또는 marginal에서 고정, 출력 변화 관찰 |
| 본 프로젝트 | 단조성 위반 탐지용으로 제안서 §2.7에 포함. 85 파라미터 2차 모델은 analytic PDP 가능 |

### 12.2 SHAP (SHapley Additive exPlanations)

| 원전 | Lundberg & Lee, "A Unified Approach to Interpreting Model Predictions," NIPS 2017 |
|---|---|
| 원리 | 게임 이론의 Shapley value로 각 피처의 기여도 할당. 공선성 하에서도 이론적으로 정합 |
| 본 프로젝트 | Permutation importance의 다중공선성 함정 대체로 제안서 §2.7에 포함 (구현은 `shap` 라이브러리) |

### 12.3 Permutation Importance의 한계

공선 피처 쌍에서 permutation은 기여도를 무작위로 한쪽에 몰아줌. 그룹 단위 permutation 또는 SHAP로 보완 필요.

### 12.4 Calibration (Reliability Diagram / ECE)

예측 확률·점수가 실제 빈도와 정렬되는지 측정. 등급 UX에서 accuracy만큼 중요. 제안서 §2.7 포함.

---

## §13. 소프트웨어·도구

| 라이브러리 | 용도 |
|---|---|
| **PyTorch 2.5.1** | 모델 정의·학습. `torch.optim.Adam`, `torch.optim.swa_utils.AveragedModel` |
| **NumPy 1.26** | 레퍼런스 구현, 수치 일치 테스트 (PyTorch vs NumPy: 차이 4.4e-16) |
| **scikit-learn 1.7** | 8종 baseline (LinearRegression, Ridge, GBM, kNN, PolynomialFeatures) |
| **SciPy** | `scipy.linalg.orthogonal_procrustes` for teacher diversity |
| **Microsoft SEAL** (예정) | HE 엔진 측, B 담당자가 사용 |

---

## §14. 본 프로젝트에서 관측된 이론·실무 간극

### 14.1 선형 라벨의 함정

데이터셋 `health_risk_score`가 피처의 **거의 완벽한 선형 함수**(LinearRegression MAE=0.08, R²=1.0)로 드러남. 귀결:

- NN의 "AI 부가가치"는 0에 수렴 (Ridge 대비 paired bootstrap P(worse)=1.0)
- 본 프로젝트의 가치는 **HE 추론 파이프라인 실증**에 있음. 모델 성능 자체는 2차 목표
- 이를 솔직히 문서화 → 심사 방어 전략

### 14.2 H=8 Sweet Spot 가정 반박

v3에서 "H=8은 수학적 sweet spot"으로 정당화했으나, 실증 결과 **H=32**가 최적. 다중공선성 심한 데이터에서 과잉 파라미터화(실효 자유도 대비 과다)가 오히려 수렴에 도움 — double descent 현상의 한 형태로 해석 가능.

### 14.3 Medical Anchor의 Paint Over

H=32에서 자유 뉴런 28개가 anchor 4개를 학습 중 압도, 의학적 초기 방향 소실. 리뷰에서 예측한 공유 기저 치환 불변성 효과 확인.

### 14.4 Distillation Rank Gap

Teacher 5개 평균의 암시 rank(최대 160)를 student(rank 32)가 근사 → **Teacher ensemble MAE 0.196 vs Student MAE 0.400**. HE 비용 제약으로 student 채택하지만 이론적 한계 실증.

### 14.5 CryptoNets 맥락 차이

CryptoNets는 MNIST 분류 (batch norm + H≥100), 본 프로젝트는 회귀 (H=32, batch norm 없음). `x²` 활성화는 공통이나 수렴 특성은 다름 (data normalization과 regularization이 대체).

---

## §15. 참고 문헌

**FHE/CKKS**
1. Cheon, Kim, Kim, Song. "Homomorphic Encryption for Arithmetic of Approximate Numbers." ASIACRYPT 2017.
2. Smart & Vercauteren. "Fully Homomorphic SIMD Operations." Designs, Codes and Cryptography, 2014.
3. Halevi & Shoup. "Algorithms in HElib." CRYPTO 2014.

**Privacy-Preserving ML**
4. Gilad-Bachrach et al. "CryptoNets: Applying Neural Networks to Encrypted Data with High Throughput and Accuracy." ICML 2016.
5. Juvekar, Vaikuntanathan, Chandrakasan. "GAZELLE: A Low Latency Framework for Secure Neural Network Inference." USENIX Security 2018.
6. Mishra et al. "Delphi: A Cryptographic Inference Service for Neural Networks." USENIX Security 2020.

**ML Foundations**
7. Glorot & Bengio. "Understanding the difficulty of training deep feedforward neural networks." AISTATS 2010.
8. Kingma & Ba. "Adam: A Method for Stochastic Optimization." ICLR 2015.
9. Loshchilov & Hutter. "SGDR: Stochastic Gradient Descent with Warm Restarts." ICLR 2017.
10. Izmailov et al. "Averaging Weights Leads to Wider Optima and Better Generalization." UAI 2018.
11. Hinton, Vinyals, Dean. "Distilling the Knowledge in a Neural Network." NIPS Deep Learning Workshop 2014.
12. Caruana. "Multitask Learning." Machine Learning 28, 1997.

**Statistics**
13. Efron. "Bootstrap Methods: Another Look at the Jackknife." Annals of Statistics 7, 1979.
14. Schönemann. "A generalized solution of the orthogonal Procrustes problem." Psychometrika 31, 1966.

**Interpretability**
15. Friedman. "Greedy Function Approximation: A Gradient Boosting Machine." Annals of Statistics 29, 2001.
16. Lundberg & Lee. "A Unified Approach to Interpreting Model Predictions." NIPS 2017.

**Clinical formulas**
17. Mifflin et al. "A new predictive equation for resting energy expenditure in healthy individuals." American Journal of Clinical Nutrition 51, 1990.
18. Watson, Watson, Batt. "Total body water volumes for adult males and females estimated from simple anthropometric measurements." American Journal of Clinical Nutrition 33, 1980.
19. Lee et al. "Total-body skeletal muscle mass: development and cross-validation of anthropometric prediction models." American Journal of Clinical Nutrition 72, 2000.
20. Deurenberg, Weststrate, Seidell. "Body mass index as a measure of body fatness: age- and sex-specific prediction formulas." British Journal of Nutrition 65, 1991.

**Datasets**
21. National Center for Health Statistics. "National Health and Nutrition Examination Survey 2003-2004." U.S. CDC.

---

## §16. 기술별 본 프로젝트 파일 매핑

| 기술 | 파일 |
|---|---|
| CKKS 파라미터·HE 호환성 | `Docs/Architecture/System-Design.md` §2, §4 |
| `Linear → x² → Linear` 아키텍처 | `AI-HE/Training/model.py` |
| 의학적 초기화 | `AI-HE/Training/model.py` `medical_init_W1` |
| 라벨 합성 (sigmoid + tanh²) | `AI-HE/Training/data.py` `synthesize_labels` |
| Quantile thresholding | `AI-HE/Training/data.py` `_determine_tau` |
| BMR 회귀 적합 | `AI-HE/Training/data.py` `_fit_bmr_expected` |
| Task-weighted MSE + L2 + Pre-act + Consistency | `AI-HE/Training/train.py` `compute_loss` |
| Warmup-aware λ_a | `AI-HE/Training/train.py` `lambda_a_schedule` |
| Dead Square 모니터링·대응 | `AI-HE/Training/train.py` `monitor_pre_activations`, `train_single` |
| Cosine LR + warmup | `AI-HE/Training/train.py` `cosine_lr` |
| Adam + SWA | `AI-HE/Training/train.py` |
| 자율 재조정 엔진 (B급 규칙) | `AI-HE/Training/autopilot.py` `compute_adjustments` |
| Catastrophic failure recovery | `AI-HE/Training/autopilot.py` `run_autopilot` |
| 5 Teacher + Distillation | `AI-HE/Training/distill.py` `train_teachers`, `train_student` |
| Procrustes diversity | `AI-HE/Training/distill.py` `teacher_diversity` |
| Paired bootstrap | `AI-HE/Training/finalize.py` `paired_bootstrap_vs_ridge` |
| Bootstrap CI | `AI-HE/Training/baselines.py` `bootstrap_ci` |
| Baseline 8종 | `AI-HE/Training/baselines.py` |
| HE 호환 진단 | `AI-HE/Training/finalize.py` `he_compatibility_diagnostics` |
| `weights.npz` export | `AI-HE/Training/finalize.py` `export_weights_npz` |

---

## §17. 최종 실험 결과 (Test Set 1회 평가)

| 지표 | 목표 | 달성 | 판정 |
|---|---|---|---|
| MAE (0-100 scale) | ≤ 0.5 | **0.335** | ✓ |
| 5등급 정확도 | ≥ 0.95 | **0.990** | ✓ |
| ±1 등급 허용 | ≥ 0.99 | **1.000** | ✓ |
| R² | ≥ 0.999 | **0.9993** | ✓ |

**HE 호환 진단 (Val set):**
- Pre-activation $|\mu_j|$ 범위: [0.093, 0.625] (Dead neuron 0개)
- Output pre-clip 범위: [-0.012, 1.111]
- Worst $|\text{pre-act}|_{\max}$: 1.145 → CKKS scale $2^{40}$ 여유 확보

**Paired bootstrap vs Ridge (Test set):**
- $\Delta(\text{MAE}) = +0.252$ (NN이 Ridge보다 나쁨)
- 95% CI: [0.210, 0.294]
- P(NN worse than Ridge) = 1.000 → 선형 라벨 환경에서 Ridge 우위 통계적 유의

**모델 산출물:**
- 구조: `Linear(8→32) → x² → Linear(32→5)`
- 파라미터 수: 453 (W₁ 256 + b₁ 32 + W₂ 160 + b₂ 5)
- Ensemble: 5 teachers (seeds 42-46) → soft label → student (α=0.3)
- Teacher diversity: pairwise cosine 0.36 (v3 기준 <0.95 충족)

---

## §18. 결론

본 프로젝트는 **동형암호 제약 하의 ML 모델 설계**라는 교차 영역에서 **17개 이상의 세부 기술**을 통합 적용했다. 주요 기여:

1. **수학적 프레이밍 명확화**: 본 모델을 "신경망"이 아닌 "rank-H 공유 기저 2차 다항 회귀"로 재정의 → baseline 선정과 해석 방어력 확보
2. **Dead Square 방어 프로토콜**: `x²` 활성화 고유의 gradient 소실 문제에 warmup-aware $\lambda_a$ + 뉴런 사망 모니터링 + 자동 대응 규칙으로 해결
3. **Output Distillation 전환**: weight-space 평균의 회전 대칭성 붕괴를 출력 공간 평균으로 우회, HE 비용 0 유지
4. **자율 하이퍼파라미터 최적화**: B급 11개 규칙 + C급 구조 변경 + 재앙 복구 메커니즘으로 10 iteration에 목표 달성
5. **솔직한 한계 문서화**: 라벨이 선형 함수로 드러남 → "AI 부가가치" 질문에 대한 방어 서사를 "HE 추론 파이프라인 실증"으로 재포지셔닝

**한계**: 선형 라벨로 Ridge를 이길 수 없음, paint over로 의학적 해석 제한, teacher-student rank gap 존재. 본 보고서는 이들을 은폐하지 않고 기술적 귀인과 함께 문서화.

**후속 과제**: HE 엔진(B)과의 통합 검증(경계값 flip 율, CKKS scale 안정성), 한국인 도메인 시프트 대응(03_KNHANES ablation), Diagonal packing 전환 성능 측정.
