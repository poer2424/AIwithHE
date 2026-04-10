# 02_ColombianBIA_InBody

## 개요
- **출처**: Mendeley Data 콜롬비아 BIA 연구 기반 합성 데이터
- **건수**: 345건 (234 남성, 111 여성, 18~60세)
- **특징**: 전체 합성 데이터 — 원본/파생 구분 없음

## 폴더 구조
```
02_ColombianBIA_InBody/
├── raw/
│   └── colombian_bia_raw.csv        # 8개 필드 + label (합성 원본)
├── processed/
│   ├── colombian_bia_processed.csv  # 8개 InBody 필드 + label (원본 스케일)
│   ├── colombian_bia_normalized.csv # [0,1] 정규화
│   ├── dataset_split.npz            # Train/Val/Test 분할
│   └── norm_params.json             # 정규화된 값을 원본 스케일로 되돌리기 위한 피처별 min/max 파라미터
└── README.md
```

## 필드 정의

> 이 데이터셋은 콜롬비아 BIA 연구 (Mendeley, 345명)의 인구 분포를 기반으로
> 의학 공식 + 생리학적 노이즈를 적용하여 합성한 데이터입니다.
> raw/와 processed/의 필드는 동일합니다.

| 필드 | 단위 | 생성 방식 |
|------|------|-----------|
| `height` | cm | 남: N(170, 7²) / 여: N(158, 6²) |
| `weight` | kg | 남: N(75, 12²) / 여: N(65, 11²) |
| `skeletal_muscle_mass` | kg | Lee (2000) + N(0, 1.5²) |
| `body_fat_mass` | kg | weight × body_fat_pct / 100 |
| `body_fat_pct` | % | Deurenberg (1991) + N(0, 2²) |
| `BMI` | kg/m² | weight / (height/100)² |
| `BMR` | kcal/day | Mifflin-St Jeor (1990) + N(0, 30²) |
| `total_body_water` | L | Watson (1980) + N(0, 1²) |

## 데이터 분할
- Train: 277 / Val: 34 / Test: 34 (80/10/10, seed=42)

## 참고
- 소규모(345건) 합성 데이터이므로 단독 학습보다 보조 데이터로 활용 권장
