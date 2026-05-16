/**
 * Tests/crypto.test.ts
 *
 * 암호화 관련 순수 함수 단위 테스트
 * (WASM 의존 함수는 제외 — SEAL 초기화가 필요한 함수는 통합 테스트로 분리)
 */

import { describe, it, expect } from 'vitest';
import { normalizeInput } from '../Src/crypto/encrypt';
import { mapSlotsToResult } from '../Src/crypto/decrypt';
import { HE_PARAMS } from '../Src/crypto/heParams';
import type { InbodyInput } from '../Src/types/inbody';
import { RESULT_FIELD_ORDER } from '../Src/types/inbody';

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

// ── normalizeInput ─────────────────────────────────────────────────────────────

describe('normalizeInput', () => {

  it('반환 벡터 길이는 polyModulusDegree / 2 (슬롯 수)와 같아야 한다', () => {
    const result = normalizeInput(validInput);
    expect(result.length).toBe(HE_PARAMS.polyModulusDegree / 2);
  });

  it('모든 정규화 값은 [0, 1] 범위 안에 있어야 한다 (정상 입력)', () => {
    const result = normalizeInput(validInput);
    result.forEach((v, i) => {
      if (i < 8) {
        // 입력 슬롯 (0~7)
        expect(v).toBeGreaterThanOrEqual(0);
        expect(v).toBeLessThanOrEqual(1);
      } else {
        // 패딩 슬롯은 0
        expect(v).toBe(0);
      }
    });
  });

  it('키(height) min값 정규화 결과는 0이어야 한다', () => {
    const input: InbodyInput = { ...validInput, height: 100.0 };
    const result = normalizeInput(input);
    expect(result[0]).toBeCloseTo(0, 10);
  });

  it('키(height) max값 정규화 결과는 1이어야 한다', () => {
    const input: InbodyInput = { ...validInput, height: 250.0 };
    const result = normalizeInput(input);
    expect(result[0]).toBeCloseTo(1, 10);
  });

  it('체중(weight) 중간값 정규화 결과는 0.5여야 한다 (min=20, max=300 → mid=160)', () => {
    const input: InbodyInput = { ...validInput, weight: 160.0 };
    const result = normalizeInput(input);
    expect(result[1]).toBeCloseTo(0.5, 10);
  });

  it('슬롯 8 이후는 모두 0(패딩)이어야 한다', () => {
    const result = normalizeInput(validInput);
    for (let i = 8; i < result.length; i++) {
      expect(result[i]).toBe(0);
    }
  });

  it('Float64Array 타입으로 반환되어야 한다', () => {
    const result = normalizeInput(validInput);
    expect(result).toBeInstanceOf(Float64Array);
  });
});

// ── mapSlotsToResult ───────────────────────────────────────────────────────────

describe('mapSlotsToResult', () => {

  it('슬롯 배열을 RESULT_FIELD_ORDER 순서로 AnalysisResult에 매핑해야 한다', () => {
    const slots = [0.3, 0.5, 0.7, 0.2, 0.8, ...Array(100).fill(0)];
    const result = mapSlotsToResult(slots);

    expect(result.obesityRisk).toBeCloseTo(0.3);
    expect(result.muscleLoss).toBeCloseTo(0.5);
    expect(result.metabolicRisk).toBeCloseTo(0.7);
    expect(result.hydrationRisk).toBeCloseTo(0.2);
    // 슬롯[4]=0.8 은 모델 위험 스코어 → 종합 건강 점수 1-0.8
    expect(result.overallScore).toBeCloseTo(0.2);
  });

  it('RESULT_FIELD_ORDER의 모든 필드가 결과에 포함되어야 한다', () => {
    const result = mapSlotsToResult([0.1, 0.2, 0.3, 0.4, 0.5]);
    RESULT_FIELD_ORDER.forEach((field) => {
      expect(result[field]).toBeDefined();
    });
  });

  it('음수 슬롯 값은 0으로 클리핑되어야 한다 (CKKS 부동소수점 오차 방어)', () => {
    const result = mapSlotsToResult([-0.01, 0.5, 0.5, 0.5, 0.5]);
    expect(result.obesityRisk).toBe(0);
  });

  it('1 초과 슬롯 값은 1로 클리핑되어야 한다', () => {
    const result = mapSlotsToResult([1.001, 0.5, 0.5, 0.5, 0.5]);
    expect(result.obesityRisk).toBe(1);
  });

  it('슬롯 배열이 짧을 때 누락된 필드는 0으로 채워져야 한다', () => {
    const result = mapSlotsToResult([0.5]); // 나머지 슬롯 없음
    expect(result.muscleLoss).toBe(0);
    expect(result.metabolicRisk).toBe(0);
    expect(result.hydrationRisk).toBe(0);
    expect(result.overallScore).toBe(0);
  });

  it('빈 슬롯 배열 입력 시 모든 필드가 0이어야 한다', () => {
    const result = mapSlotsToResult([]);
    RESULT_FIELD_ORDER.forEach((field) => {
      expect(result[field]).toBe(0);
    });
  });
});
