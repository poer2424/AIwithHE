// 인바디 입력 필드 (System-Design.md § 3 기준)
export interface InbodyInput {
  height: number;              // cm  | 100.0 ~ 250.0
  weight: number;              // kg  | 20.0 ~ 300.0
  skeletalMuscleMass: number;  // kg  | 5.0 ~ 80.0
  bodyFatMass: number;         // kg  | 1.0 ~ 150.0
  bodyFatPercentage: number;   // %   | 2.0 ~ 60.0
  bmi: number;                 // kg/m² | 10.0 ~ 60.0
  basalMetabolicRate: number;  // kcal | 500 ~ 5000
  totalBodyWater: number;      // L   | 10.0 ~ 80.0
}

// 슬롯 인코딩 순서 (서버와 반드시 일치해야 함)
export const FIELD_ORDER: (keyof InbodyInput)[] = [
  'height',
  'weight',
  'skeletalMuscleMass',
  'bodyFatMass',
  'bodyFatPercentage',
  'bmi',
  'basalMetabolicRate',
  'totalBodyWater',
];

// Min-Max 정규화 테이블 (AI팀 학습 시 동일 값 사용 필수)
export const NORMALIZATION: Record<keyof InbodyInput, { min: number; max: number }> = {
  height:             { min: 100.0, max: 250.0 },
  weight:             { min: 20.0,  max: 300.0 },
  skeletalMuscleMass: { min: 5.0,   max: 80.0  },
  bodyFatMass:        { min: 1.0,   max: 150.0 },
  bodyFatPercentage:  { min: 2.0,   max: 60.0  },
  bmi:                { min: 10.0,  max: 60.0  },
  basalMetabolicRate: { min: 500,   max: 5000  },
  totalBodyWater:     { min: 10.0,  max: 80.0  },
};

// 추론 결과 필드
export interface AnalysisResult {
  obesityRisk: number;    // 0~1 | 비만 위험도
  muscleLoss: number;     // 0~1 | 근손실 위험도
  metabolicRisk: number;  // 0~1 | 대사 위험도
  hydrationRisk: number;  // 0~1 | 수분 부족 위험도
  overallScore: number;   // 0~1 | 종합 건강 점수 (1.0 = 최상)
}

export const RESULT_FIELD_ORDER: (keyof AnalysisResult)[] = [
  'obesityRisk',
  'muscleLoss',
  'metabolicRisk',
  'hydrationRisk',
  'overallScore',
];

// 위험도 등급 (1=최상 ~ 5=위험)
export type RiskGrade = 1 | 2 | 3 | 4 | 5;

export interface GradeInfo {
  grade: RiskGrade;
  label: string;
  color: string;
}

export const GRADE_TABLE: GradeInfo[] = [
  { grade: 1, label: '매우 양호', color: '#22C55E' },
  { grade: 2, label: '양호',     color: '#84CC16' },
  { grade: 3, label: '주의',     color: '#EAB308' },
  { grade: 4, label: '경고',     color: '#F97316' },
  { grade: 5, label: '위험',     color: '#EF4444' },
];

export function scoreToGrade(score: number, invert = false): RiskGrade {
  const v = invert ? 1 - score : score;
  if (v <= 0.20) return 1;
  if (v <= 0.40) return 2;
  if (v <= 0.60) return 3;
  if (v <= 0.80) return 4;
  return 5;
}

// API 요청/응답 타입 (System-Design.md § 2 기준)
export interface AnalyzeRequest {
  ciphertext: string;
  /** TenSEAL context_from blob (Base64). 클라이언트 키로 추론 시 필수 */
  tensealContextBlob?: string;
  evalKeys: {
    relinKeys: string;
    galoisKeys: string;
  };
  heParams: {
    polyModulusDegree: number;
    coeffModulusBits: number[];
    scale: number;
  };
  metadata: {
    fieldOrder: (keyof InbodyInput)[];
    clientVersion: string;
  };
}

export interface AnalyzeResponse {
  resultCiphertext: string;
  resultFieldOrder: (keyof AnalysisResult)[];
  heContext: {
    remainingLevel: number;
    scale: number;
  };
  processingTimeMs: number;
}

export interface ApiError {
  error: {
    code: string;
    message: string;
    details: Record<string, unknown>;
  };
}
