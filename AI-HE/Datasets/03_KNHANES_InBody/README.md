# 03_KNHANES_InBody

## 개요
- **출처**: 국민건강영양조사 (KNHANES, 2009~2024)
- **건수**: 30,661건 (성인 18세+, 남녀)
- **원본 필드 수**: 3개 / 파생 필드 수: 5개

## 폴더 구조
```
03_KNHANES_InBody/
├── raw/
│   └── knhanes_raw.csv            # 원본 필드만 (3개 + label)
├── processed/
│   ├── knhanes_processed.csv      # 8개 InBody 필드 + label (원본 스케일)
│   ├── knhanes_normalized.csv     # [0,1] 정규화
│   ├── dataset_split.npz          # Train/Val/Test 분할
│   └── norm_params.json           # 정규화된 값을 원본 스케일로 되돌리기 위한 피처별 min/max 파라미터
└── README.md
```

## 원본 필드 (raw/)

| 필드 | 단위 | KNHANES 변수 | 설명 |
|------|------|-------------|------|
| `height` | cm | HE_ht | 신장 (직접 측정) |
| `weight` | kg | HE_wt | 체중 (직접 측정) |
| `BMI` | kg/m² | HE_BMI | 체질량지수 (건강검진 기록) |

## 파생 필드 (processed/ 에서 추가)

| 필드 | 공식 | 참고문헌 |
|------|------|---------|
| `skeletal_muscle_mass` (kg) | 0.244×W + 7.80×H(m) + 6.6×Sex(남=1) − 0.098×Age − 3.3 | Lee et al. (2000, AJCN) |
| `body_fat_pct` (%) | 1.20×BMI + 0.23×Age − 10.8×Sex(남=1) − 5.4 | Deurenberg et al. (1991) |
| `body_fat_mass` (kg) | weight × (body_fat_pct / 100) | 단순 계산 |
| `BMR` (kcal/day) | 남: 10×W + 6.25×H − 5×A + 5 / 여: …−161 | Mifflin-St Jeor (1990) |
| `total_body_water` (L) | 남: 2.447−0.09156×A+0.1074×H+0.3362×W / 여: −2.097+0.1069×H+0.2466×W | Watson (1980) |

## 전처리 조건
- KNHANES 원시 SAS 파일에서 성인(18세+) 추출
- 연도별 데이터 통합 후 결측치 제거
- 생리학적 범위 필터 적용

## 데이터 분할
- Train: 24,529 / Val: 3,066 / Test: 3,066 (80/10/10, seed=42)

## 참고
- 가장 큰 데이터셋(30,661건)이지만 원본 필드가 3개로 적음
- 대규모 학습에 적합하나, 파생 필드 의존도가 높다는 한계가 있음
