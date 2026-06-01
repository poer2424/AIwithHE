/**
 * 위험도 표시용 선형 스케일 (모델 원시 점수 0~1은 유지하고, 게이지·레이더만 확장).
 *
 * 기준: Training/results/final_report.json 의 `he_diagnostics.output_*_per_field`
 * (NHANES 검증 집합 순전파 분포). 재학습 시 이 구간을 함께 검토할 것.
 */

export type RiskScoreKey =
  | 'obesityRisk'
  | 'muscleLoss'
  | 'metabolicRisk'
  | 'hydrationRisk';

/**
 * [lo, hi]: 검증셋 순전파 min/max (final_report.json he_diagnostics, H=32·v3.3 라벨).
 * v3.2 이전 metabolic 구간(0.4~0.56)은 출력이 40~50에 고정되던 시기용이라 제거.
 */
const RISK_DISPLAY_BOUNDS: Record<RiskScoreKey, { lo: number; hi: number }> = {
  obesityRisk: { lo: 0.01, hi: 1 },
  muscleLoss: { lo: 0, hi: 0.72 },
  metabolicRisk: { lo: 0.01, hi: 1 },
  hydrationRisk: { lo: 0, hi: 0.76 },
};

/**
 * 위험도 원시 점수(0~1)를 게이지·레이더용 백분율(0~100)로 변환한다.
 * 원시 값은 변경하지 않으며, 판정(등급·⚠️ 임계값)에는 사용하지 않는다.
 */
export function riskScoreToDisplayPercent(key: RiskScoreKey, raw01: number): number {
  const v = Math.max(0, Math.min(1, raw01));
  const { lo, hi } = RISK_DISPLAY_BOUNDS[key];
  const span = hi - lo;
  if (span <= 1e-9) {
    return Math.round(v * 100);
  }
  const t = (v - lo) / span;
  return Math.round(Math.max(0, Math.min(100, t * 100)));
}

/** 세부 위험도 게이지·⚠️: 표시 백분율 기준 (원시 0.7 고정값과 분리) */
export const RISK_HIGH_THRESHOLD_PERCENT = 70;

export function isRiskHighByDisplayPercent(key: RiskScoreKey, raw01: number): boolean {
  return riskScoreToDisplayPercent(key, raw01) >= RISK_HIGH_THRESHOLD_PERCENT;
}
