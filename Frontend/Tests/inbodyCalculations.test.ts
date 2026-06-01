import { describe, expect, it } from 'vitest';
import { calcBodyFatPercentage, calcBMI } from '../Src/utils/inbodyCalculations';

describe('inbodyCalculations', () => {
  it('체지방률 = 체지방량 / 체중 × 100', () => {
    expect(calcBodyFatPercentage(15, 65)).toBeCloseTo(23.0769, 2);
    expect(calcBodyFatPercentage(49, 123)).toBeCloseTo(39.8374, 2);
  });

  it('BMI = 체중 / (키/100)²', () => {
    expect(calcBMI(170, 65)).toBeCloseTo(22.49, 1);
  });
});
