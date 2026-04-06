import { describe, it, expect } from 'vitest';
import { validateInbodyInput, validateField } from '../Src/utils/validation';
import type { InbodyInput } from '../Src/types/inbody';

// 모든 필드가 유효 범위 안에 있는 기준 입력값
const validInput: InbodyInput = {
  height:             170.0,
  weight:             65.0,
  skeletalMuscleMass: 28.0,
  bodyFatMass:        15.0,
  bodyFatPercentage:  23.0,
  bmi:                22.5,
  basalMetabolicRate: 1600,
  totalBodyWater:     35.0,
};

// ── validateInbodyInput ───────────────────────────────────────────────────────

describe('validateInbodyInput', () => {

  it('정상 입력값은 valid=true를 반환한다', () => {
    const result = validateInbodyInput(validInput);
    expect(result.valid).toBe(true);
    expect(result.error).toBeNull();
  });

  // 경계값 테스트 (min/max 포함)
  it('각 필드의 최솟값은 허용된다', () => {
    const input: InbodyInput = {
      height:             100.0,
      weight:             20.0,
      skeletalMuscleMass: 5.0,
      bodyFatMass:        1.0,
      bodyFatPercentage:  2.0,
      bmi:                10.0,
      basalMetabolicRate: 500,
      totalBodyWater:     10.0,
    };
    expect(validateInbodyInput(input).valid).toBe(true);
  });

  it('각 필드의 최댓값은 허용된다', () => {
    const input: InbodyInput = {
      height:             250.0,
      weight:             300.0,
      skeletalMuscleMass: 80.0,
      bodyFatMass:        150.0,
      bodyFatPercentage:  60.0,
      bmi:                60.0,
      basalMetabolicRate: 5000,
      totalBodyWater:     80.0,
    };
    expect(validateInbodyInput(input).valid).toBe(true);
  });

  // 각 필드 범위 초과 테스트
  it('키가 최솟값(100) 미만이면 valid=false를 반환한다', () => {
    const result = validateInbodyInput({ ...validInput, height: 99.9 });
    expect(result.valid).toBe(false);
    expect(result.error).toContain('키');
  });

  it('키가 최댓값(250) 초과면 valid=false를 반환한다', () => {
    const result = validateInbodyInput({ ...validInput, height: 250.1 });
    expect(result.valid).toBe(false);
    expect(result.error).toContain('키');
  });

  it('체중이 범위 밖이면 valid=false를 반환한다', () => {
    expect(validateInbodyInput({ ...validInput, weight: 19.9 }).valid).toBe(false);
    expect(validateInbodyInput({ ...validInput, weight: 300.1 }).valid).toBe(false);
  });

  it('골격근량이 범위 밖이면 valid=false를 반환한다', () => {
    expect(validateInbodyInput({ ...validInput, skeletalMuscleMass: 4.9 }).valid).toBe(false);
    expect(validateInbodyInput({ ...validInput, skeletalMuscleMass: 80.1 }).valid).toBe(false);
  });

  it('체지방량이 범위 밖이면 valid=false를 반환한다', () => {
    expect(validateInbodyInput({ ...validInput, bodyFatMass: 0.9 }).valid).toBe(false);
    expect(validateInbodyInput({ ...validInput, bodyFatMass: 150.1 }).valid).toBe(false);
  });

  it('체지방률이 범위 밖이면 valid=false를 반환한다', () => {
    expect(validateInbodyInput({ ...validInput, bodyFatPercentage: 1.9 }).valid).toBe(false);
    expect(validateInbodyInput({ ...validInput, bodyFatPercentage: 60.1 }).valid).toBe(false);
  });

  it('BMI가 범위 밖이면 valid=false를 반환한다', () => {
    expect(validateInbodyInput({ ...validInput, bmi: 9.9 }).valid).toBe(false);
    expect(validateInbodyInput({ ...validInput, bmi: 60.1 }).valid).toBe(false);
  });

  it('기초대사량이 범위 밖이면 valid=false를 반환한다', () => {
    expect(validateInbodyInput({ ...validInput, basalMetabolicRate: 499 }).valid).toBe(false);
    expect(validateInbodyInput({ ...validInput, basalMetabolicRate: 5001 }).valid).toBe(false);
  });

  it('체수분량이 범위 밖이면 valid=false를 반환한다', () => {
    expect(validateInbodyInput({ ...validInput, totalBodyWater: 9.9 }).valid).toBe(false);
    expect(validateInbodyInput({ ...validInput, totalBodyWater: 80.1 }).valid).toBe(false);
  });

  it('NaN 값은 valid=false를 반환한다', () => {
    const result = validateInbodyInput({ ...validInput, height: NaN });
    expect(result.valid).toBe(false);
  });
});

// ── validateField ─────────────────────────────────────────────────────────────

describe('validateField', () => {

  it('정상 범위의 필드는 valid=true를 반환한다', () => {
    expect(validateField('height', 170).valid).toBe(true);
    expect(validateField('weight', 65).valid).toBe(true);
    expect(validateField('bmi', 22.5).valid).toBe(true);
  });

  it('범위 밖 값은 valid=false와 에러 메시지를 반환한다', () => {
    const result = validateField('height', 50);
    expect(result.valid).toBe(false);
    expect(result.error).toBeTruthy();
  });

  it('NaN 값은 valid=false를 반환한다', () => {
    expect(validateField('weight', NaN).valid).toBe(false);
  });
});
