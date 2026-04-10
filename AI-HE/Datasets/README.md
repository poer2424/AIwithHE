# InBodyData — InBody 체성분 분석 AI 학습용 데이터셋

## 프로젝트 개요

InBody 체성분 분석 결과를 기반으로 건강 위험도를 예측하는 AI 모델 학습용 데이터셋 모음입니다.

## 공통 스펙

- **InBody 8개 피처**: `height`, `weight`, `skeletal_muscle_mass`, `body_fat_mass`, `body_fat_pct`, `BMI`, `BMR`, `total_body_water`
- **라벨**: `health_risk_score` (0~100)
- **정규화**: Min-Max [0, 1]
- **분할**: Train 80% / Val 10% / Test 10% (seed=42)
- **norm_params.json**: 정규화된 값을 원본 스케일로 되돌리기 위한 피처별 min/max 파라미터

## 데이터셋 요약

| # | 데이터셋 | 건수 | 원본 필드 | 파생 필드 | 출처 |
|---|----------|------|-----------|-----------|------|
| 01 | Wearables_InBody | 5,585 | 4개 | 4개 | Kaggle |
| 02 | ColombianBIA_InBody | 345 | 합성 | 합성 | Mendeley 기반 시뮬레이션 |
| 03 | KNHANES_InBody | 30,661 | 3개 | 5개 | 국민건강영양조사 (한국) |
| 04 | NHANES_BIA_DXA_InBody | 2,088 | **7개** | 1개 | NHANES 2003-2004 (미국) |

## 원본/파생 필드 비교

| 피처 | 01 Wearables | 02 Colombian | 03 KNHANES | 04 NHANES |
|------|:---:|:---:|:---:|:---:|
| height | 원본 | 합성 | 원본 | 원본 (BMX) |
| weight | 원본 | 합성 | 원본 | 원본 (BMX) |
| skeletal_muscle_mass | **원본** | 합성 | 파생 (Lee) | **원본 (DXA)** |
| body_fat_mass | 파생 | 합성 | 파생 | **원본 (BIA)** |
| body_fat_pct | **원본** | 합성 | 파생 (Deurenberg) | **원본 (BIA)** |
| BMI | 파생 | 합성 | 원본 | 원본 (BMX) |
| BMR | 파생 (Mifflin) | 합성 | 파생 (Mifflin) | 파생 (Mifflin) |
| total_body_water | 파생 (Watson) | 합성 | 파생 (Watson) | **원본 (BIA)** |
| **원본 필드 수** | **4** | **0 (합성)** | **3** | **7** |

## 폴더 구조

```
InBodyData/
├── README.md                          # 이 파일
├── 01_Wearables_InBody/
│   ├── raw/                           # 원본 필드만 (4개)
│   │   └── wearables_raw.csv
│   ├── processed/                     # 8개 InBody 필드 (정규화·분할 포함)
│   │   ├── wearables_processed.csv
│   │   ├── wearables_normalized.csv
│   │   ├── dataset_split.npz
│   │   └── norm_params.json
│   └── README.md
├── 02_ColombianBIA_InBody/
│   ├── raw/
│   │   └── colombian_bia_raw.csv
│   ├── processed/
│   │   ├── colombian_bia_processed.csv
│   │   ├── colombian_bia_normalized.csv
│   │   ├── dataset_split.npz
│   │   └── norm_params.json
│   └── README.md
├── 03_KNHANES_InBody/
│   ├── raw/
│   │   └── knhanes_raw.csv
│   ├── processed/
│   │   ├── knhanes_processed.csv
│   │   ├── knhanes_normalized.csv
│   │   ├── dataset_split.npz
│   │   └── norm_params.json
│   └── README.md
└── 04_NHANES_BIA_DXA_InBody/
    ├── raw/
    │   └── nhanes_bia_dxa_raw.csv
    ├── processed/
    │   ├── nhanes_bia_dxa_processed.csv
    │   ├── nhanes_bia_dxa_normalized.csv
    │   ├── dataset_split.npz
    │   └── norm_params.json
    └── README.md
```

## 파생 필드 산출 공식

| 공식명 | 수식 | 사용처 |
|--------|------|--------|
| **Mifflin-St Jeor (1990)** | 남: 10W + 6.25H − 5A + 5 / 여: 10W + 6.25H − 5A − 161 | BMR |
| **Watson (1980)** | 남: 2.447 − 0.09156A + 0.1074H + 0.3362W / 여: −2.097 + 0.1069H + 0.2466W | total_body_water |
| **Lee et al. (2000, AJCN)** | 0.244W + 7.80H(m) + 6.6×Sex(남=1) − 0.098A − 3.3 | skeletal_muscle_mass |
| **Deurenberg et al. (1991)** | 1.20×BMI + 0.23×Age − 10.8×Sex(남=1) − 5.4 | body_fat_pct |

(W=체중kg, H=키cm, A=나이, Sex: 남=1/여=0)

## 사용 가이드

### 모델 학습 시 권장 조합
- **품질 우선**: 04_NHANES (7개 원본, 2,088건) — 원본 필드가 가장 많아 신뢰도 높음
- **규모 우선**: 03_KNHANES (3개 원본, 30,661건) — 대규모 학습에 적합
- **혼합 전략**: 04번으로 fine-tuning, 03번으로 pre-training

### norm_params.json 사용법
정규화된 값을 원본 스케일로 역변환할 때 사용합니다.
- **정규화**: `정규화값 = (원본값 - min) / (max - min)`
- **역변환**: `원본값 = 정규화값 × (max - min) + min`
