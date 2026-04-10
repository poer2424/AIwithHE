# 01_Wearables_InBody

## 개요
- **출처**: Kaggle Wearables Dataset (`personal_health_data.csv`)
- **건수**: 5,585건 (성인 18세+, 남녀)
- **원본 필드 수**: 4개 / 파생 필드 수: 4개

## 폴더 구조
```
01_Wearables_InBody/
├── raw/
│   └── wearables_raw.csv          # 원본 필드만 (4개 + label)
├── processed/
│   ├── wearables_processed.csv    # 8개 InBody 필드 + label (원본 스케일)
│   ├── wearables_normalized.csv   # [0,1] 정규화
│   ├── dataset_split.npz          # Train/Val/Test 분할
│   └── norm_params.json           # 정규화된 값을 원본 스케일로 되돌리기 위한 피처별 min/max 파라미터
└── README.md
```

## 원본 필드 (raw/)

| 필드 | 단위 | 원본 변수명 | 설명 |
|------|------|-------------|------|
| `height` | cm | Height | 신장 (직접 측정) |
| `weight` | kg | Weight | 체중 (직접 측정) |
| `skeletal_muscle_mass` | kg | Muscle_Mass | 골격근량 (직접 측정) |
| `body_fat_pct` | % | Body_Fat_Percentage | 체지방률 (직접 측정) |

## 파생 필드 (processed/ 에서 추가)

| 필드 | 공식 | 참고문헌 |
|------|------|---------|
| `body_fat_mass` (kg) | weight × (body_fat_pct / 100) | 단순 계산 |
| `BMI` (kg/m²) | weight / (height/100)² | 표준 BMI |
| `BMR` (kcal/day) | 남: 10×W + 6.25×H − 5×A + 5 / 여: …−161 | Mifflin-St Jeor (1990) |
| `total_body_water` (L) | 남: 2.447−0.09156×A+0.1074×H+0.3362×W / 여: −2.097+0.1069×H+0.2466×W | Watson (1980) |

## 전처리 조건
- 연령 >= 18세, 성별: 남/여만 포함
- BMI 10~60, 체지방률 3~60%, 골격근량 10~90 kg, BMR 800~3000 kcal/day

## 데이터 분할
- Train: 4,469 / Val: 558 / Test: 558 (80/10/10, seed=42)
