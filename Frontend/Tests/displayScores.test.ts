import { describe, expect, it } from 'vitest';
import {
  isRiskHighByDisplayPercent,
  riskScoreToDisplayPercent,
} from '../Src/utils/displayScores';

describe('riskScoreToDisplayPercent', () => {
  it('비만: 검증셋 하한 0.01~상한 1 선형', () => {
    expect(riskScoreToDisplayPercent('obesityRisk', 0)).toBe(0);
    expect(riskScoreToDisplayPercent('obesityRisk', 0.505)).toBe(50);
    expect(riskScoreToDisplayPercent('obesityRisk', 1)).toBe(100);
  });

  it('근손실: 검증셋 상한 0.72를 100%로 매핑', () => {
    expect(riskScoreToDisplayPercent('muscleLoss', 0)).toBe(0);
    expect(riskScoreToDisplayPercent('muscleLoss', 0.36)).toBe(50);
    expect(riskScoreToDisplayPercent('muscleLoss', 0.72)).toBe(100);
    expect(riskScoreToDisplayPercent('muscleLoss', 1)).toBe(100);
  });

  it('대사: v3.2 이후 전체 출력 구간(0.01~1.0)을 펼침', () => {
    expect(riskScoreToDisplayPercent('metabolicRisk', 0.01)).toBe(0);
    expect(riskScoreToDisplayPercent('metabolicRisk', 0.505)).toBe(50);
    expect(riskScoreToDisplayPercent('metabolicRisk', 1)).toBe(100);
    expect(riskScoreToDisplayPercent('metabolicRisk', 0.56)).toBe(56);
  });

  it('수분: 검증셋 상한 0.76을 100%로 매핑', () => {
    expect(riskScoreToDisplayPercent('hydrationRisk', 0)).toBe(0);
    expect(riskScoreToDisplayPercent('hydrationRisk', 0.38)).toBe(50);
    expect(riskScoreToDisplayPercent('hydrationRisk', 0.76)).toBe(100);
  });

  it('표시 70% 미만이면 위험 아님, 70% 이상이면 위험', () => {
    expect(isRiskHighByDisplayPercent('obesityRisk', 0.69)).toBe(false);
    expect(isRiskHighByDisplayPercent('obesityRisk', 0.7)).toBe(true);
    expect(isRiskHighByDisplayPercent('metabolicRisk', 0.65)).toBe(false);
    expect(isRiskHighByDisplayPercent('metabolicRisk', 0.71)).toBe(true);
  });
});
