/**
 * data/supplements.ts
 *
 * 영양제 데이터베이스 (DB)
 *
 * - targets : 이 영양제가 개선을 돕는 위험도 지표 (복수 가능)
 * - time    : 권장 섭취 시간대
 * - conflict: 동시 섭취 시 흡수 경쟁이 발생하는 성분명
 */

export type RiskTarget = 'obesityRisk' | 'muscleLoss' | 'metabolicRisk' | 'hydrationRisk';

export interface SupplementEntry {
  targets:     RiskTarget[];
  time:        string;
  conflict:    string[];
  description: string;
}

export const supplementDB: Record<string, SupplementEntry> = {

  // ── 비만 위험도 (obesityRisk) ────────────────────────────────────────────
  'L-카르니틴': {
    targets:     ['obesityRisk'],
    time:        '운동 30분 전',
    conflict:    [],
    description: '지방을 에너지로 변환하는 데 도움을 줍니다.',
  },
  '가르시니아': {
    targets:     ['obesityRisk'],
    time:        '식사 30분 전',
    conflict:    [],
    description: '탄수화물이 지방으로 합성되는 것을 억제합니다.',
  },

  // ── 근손실 위험도 (muscleLoss) ───────────────────────────────────────────
  '유청 단백질 (WPI)': {
    targets:     ['muscleLoss'],
    time:        '운동 직후',
    conflict:    [],
    description: '빠른 근육 회복과 합성을 돕는 필수 단백질입니다.',
  },
  '칼슘': {
    targets:     ['muscleLoss'],
    time:        '저녁 식후',
    conflict:    ['철분', '마그네슘_고용량'],
    description: '근육 수축과 뼈 건강에 필수적인 미네랄입니다.',
  },

  // ── 대사 저하 위험도 (metabolicRisk) ────────────────────────────────────
  '비타민 B군 복합체': {
    targets:     ['metabolicRisk', 'obesityRisk'],
    time:        '아침 식후',
    conflict:    ['수면 직전'],
    description: '체내 에너지 생성과 피로 회복을 위한 필수 비타민입니다.',
  },
  '철분': {
    targets:     ['metabolicRisk'],
    time:        '아침 공복',
    conflict:    ['칼슘', '타닌(커피/녹차)'],
    description: '혈액 내 산소 운반을 도와 빈혈과 무기력증을 개선합니다.',
  },
  'rTG 오메가3': {
    targets:     ['metabolicRisk'],
    time:        '점심 식후',
    conflict:    [],
    description: '혈행 개선과 염증 완화에 도움을 줍니다.',
  },

  // ── 수분 부족 위험도 (hydrationRisk) ────────────────────────────────────
  '전해질 파우더': {
    targets:     ['hydrationRisk'],
    time:        '운동 중 또는 기상 직후',
    conflict:    [],
    description: '빠른 수분 흡수와 체내 이온 밸런스를 맞춰줍니다.',
  },
};
