# 04_NHANES_BIA_DXA_InBody

## 개요
- **출처**: 미국 국가건강영양조사 (NHANES 2003-2004)
- **파일 조인**: BMX_C(신체계측) + BIX_C(BIA) + DXX_C(DXA) + DEMO_C(인구통계)
- **건수**: 2,088건 (성인 18세+, 남녀)
- **원본 필드 수**: 7개 / 파생 필드 수: 1개 (BMR만 파생)

## 폴더 구조
```
04_NHANES_BIA_DXA_InBody/
├── raw/
│   └── nhanes_bia_dxa_raw.csv          # 원본 필드만 (7개 + label)
├── processed/
│   ├── nhanes_bia_dxa_processed.csv    # 8개 InBody 필드 + label (원본 스케일)
│   ├── nhanes_bia_dxa_normalized.csv   # [0,1] 정규화
│   ├── dataset_split.npz              # Train/Val/Test 분할
│   └── norm_params.json               # 정규화된 값을 원본 스케일로 되돌리기 위한 피처별 min/max 파라미터
└── README.md
```

## 원본 필드 (raw/)

| 필드 | 단위 | 출처 파일 | NHANES 변수 | 측정 장비 |
|------|------|-----------|-------------|-----------|
| `height` | cm | BMX_C | BMXHT | 신체계측 (직접 측정) |
| `weight` | kg | BMX_C | BMXWT | 신체계측 (직접 측정) |
| `BMI` | kg/m² | BMX_C | BMXBMI | 계산값 (기록) |
| `body_fat_mass` | kg | BIX_C | BIDFAT | **BIA 장비** (HYDRA 4200) |
| `body_fat_pct` | % | BIX_C | BIDPFAT | **BIA 장비** (HYDRA 4200) |
| `total_body_water` | L | BIX_C | BIDTBW | **BIA 장비** (HYDRA 4200) |
| `skeletal_muscle_mass` | kg | DXX_C | DXDLALE+DXDRALE+DXDLLLE+DXDRLLE÷1000 | **DXA 장비** (Hologic) |

> **골격근량 산출**: DXA Appendicular Lean Mass = 좌팔 + 우팔 + 좌다리 + 우다리 Lean Mass (g→kg)
> 이는 인바디 골격근량과 가장 가까운 DXA 기반 금표준(gold standard) 측정값입니다.

## 파생 필드 (processed/ 에서 추가)

| 필드 | 공식 | 참고문헌 |
|------|------|---------|
| `BMR` (kcal/day) | 남: 10×W + 6.25×H − 5×A + 5 / 여: …−161 | Mifflin-St Jeor (1990) |

## 전처리 과정
1. NHANES 2003-2004 파일 4개를 SEQN(응답자 번호)으로 inner join
2. DXA: 다중대체법 첫 번째 대체값(_MULT_==1) 사용
3. 성인(18세+), 남성(RIAGENDR=1)/여성(RIAGENDR=2) 필터
4. 결측치 제거
5. 생리학적 범위 필터: 키 140~210cm, 체중 30~180kg, BMI 10~60, 체지방률 3~60%, 골격근량 5~60kg, BMR 800~3500, 체수분량 10~80L

## 데이터 분할
- Train: 1,672 / Val: 208 / Test: 208 (80/10/10, seed=42)

## 참고
- 4개 데이터셋 중 원본 필드 수가 가장 많음 (7개/8개)
- 건수(2,088)가 적지만, 실제 의료 장비(BIA + DXA) 측정값이라 품질이 가장 높음
- 2003-2004 데이터이므로 연도가 오래되었다는 점 고려 필요
