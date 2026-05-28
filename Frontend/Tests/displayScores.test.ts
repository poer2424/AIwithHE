import { describe, expect, it } from 'vitest';
import {
  isRiskHighByDisplayPercent,
  riskScoreToDisplayPercent,
} from '../Src/utils/displayScores';

describe('riskScoreToDisplayPercent', () => {
  it('비만: 전 구간 선형', () => {
    expect(riskScoreToDisplayPercent('obesityRisk', 0)).toBe(0);
    expect(riskScoreToDisplayPercent('obesityRisk', 0.5)).toBe(50);
    expect(riskScoreToDisplayPercent('obesityRisk', 1)).toBe(100);
  });

  it('근손실: 상한 0.74를 100%로 매핑', () => {
    expect(riskScoreToDisplayPercent('muscleLoss', 0)).toBe(0);
    expect(riskScoreToDisplayPercent('muscleLoss', 0.37)).toBe(50);
    expect(riskScoreToDisplayPercent('muscleLoss', 0.74)).toBe(100);
    expect(riskScoreToDisplayPercent('muscleLoss', 1)).toBe(100);
  });

  it('대사: 좁은 구간을 펼침', () => {
    expect(riskScoreToDisplayPercent('metabolicRisk', 0.4)).toBe(0);
    expect(riskScoreToDisplayPercent('metabolicRisk', 0.48)).toBe(50);
    expect(riskScoreToDisplayPercent('metabolicRisk', 0.56)).toBe(100);
  });

  it('수분: 상한 0.85를 100%로 매핑', () => {
    expect(riskScoreToDisplayPercent('hydrationRisk', 0)).toBe(0);
    expect(riskScoreToDisplayPercent('hydrationRisk', 0.425)).toBe(50);
    expect(riskScoreToDisplayPercent('hydrationRisk', 0.85)).toBe(100);
  });

  it('표시 70% 미만이면 위험 아님, 70% 이상이면 위험', () => {
    expect(isRiskHighByDisplayPercent('obesityRisk', 0.69)).toBe(false);
    expect(isRiskHighByDisplayPercent('obesityRisk', 0.7)).toBe(true);
    expect(isRiskHighByDisplayPercent('metabolicRisk', 0.48)).toBe(false);
    expect(isRiskHighByDisplayPercent('metabolicRisk', 0.552)).toBe(true);
  });
});
