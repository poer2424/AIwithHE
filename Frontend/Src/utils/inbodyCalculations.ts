/** 인바디 파생 지표 (입력 폼 자동 계산용) */

export function calcBMI(heightCm: number, weightKg: number): number {
  return weightKg / Math.pow(heightCm / 100, 2);
}

/** 체지방률(%) = 체지방량(kg) / 체중(kg) × 100 */
export function calcBodyFatPercentage(bodyFatMassKg: number, weightKg: number): number {
  if (weightKg <= 0) return 0;
  return (bodyFatMassKg / weightKg) * 100;
}

export type Gender = 'male' | 'female';

/** Mifflin-St Jeor */
export function calcBMR(
  heightCm: number,
  weightKg: number,
  age: number,
  gender: Gender,
): number {
  const base = 10 * weightKg + 6.25 * heightCm - 5 * age;
  return Math.round(gender === 'male' ? base + 5 : base - 161);
}
