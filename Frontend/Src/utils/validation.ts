import type { InbodyInput } from '../types/inbody';

export interface ValidationResult {
  valid: boolean;
  error: string | null;
}

// 필드별 유효 범위 (System-Design.md § 3 기준)
const FIELD_RANGES: Record<keyof InbodyInput, { min: number; max: number; label: string; unit: string }> = {
  height:             { min: 100.0, max: 250.0, label: '키',         unit: 'cm'    },
  weight:             { min: 20.0,  max: 300.0, label: '체중',       unit: 'kg'    },
  skeletalMuscleMass: { min: 5.0,   max: 80.0,  label: '골격근량',   unit: 'kg'    },
  bodyFatMass:        { min: 1.0,   max: 150.0, label: '체지방량',   unit: 'kg'    },
  bodyFatPercentage:  { min: 2.0,   max: 60.0,  label: '체지방률',   unit: '%'     },
  bmi:                { min: 10.0,  max: 60.0,  label: 'BMI',        unit: 'kg/m²' },
  basalMetabolicRate: { min: 500,   max: 5000,  label: '기초대사량', unit: 'kcal'  },
  totalBodyWater:     { min: 10.0,  max: 80.0,  label: '체수분량',   unit: 'L'     },
};

/**
 * 인바디 입력값 전체 유효성 검증
 * @returns valid=true 이면 오류 없음, false 이면 error에 메시지
 */
export function validateInbodyInput(input: InbodyInput): ValidationResult {
  for (const [field, range] of Object.entries(FIELD_RANGES)) {
    const key = field as keyof InbodyInput;
    const value = input[key];

    if (value === undefined || value === null || isNaN(value)) {
      return { valid: false, error: `${range.label} 값이 입력되지 않았습니다.` };
    }

    if (value < range.min || value > range.max) {
      return {
        valid: false,
        error: `${range.label}은(는) ${range.min}~${range.max}${range.unit} 사이여야 합니다. (입력값: ${value})`,
      };
    }
  }

  return { valid: true, error: null };
}

/**
 * 단일 필드 유효성 검증 (실시간 입력 피드백용)
 */
export function validateField(field: keyof InbodyInput, value: number): ValidationResult {
  const range = FIELD_RANGES[field];

  if (isNaN(value)) {
    return { valid: false, error: `${range.label} 값이 올바르지 않습니다.` };
  }

  if (value < range.min || value > range.max) {
    return {
      valid: false,
      error: `${range.min}~${range.max}${range.unit} 사이여야 합니다.`,
    };
  }

  return { valid: true, error: null };
}
