/**
 * data/actions.ts
 *
 * 생활습관 액션 데이터베이스 (DB)
 *
 * supplements.ts 와 함께 masterDB 로 병합되어 routineGenerator 에서 사용됩니다.
 *
 * - type: 'habit' | 'exercise' | 'diet' | 'sleep'
 * - conflict 필드 없음 (생활습관 액션은 동시 수행 가능)
 */

import type { RiskTarget } from './supplements';

export type ActionType = 'habit' | 'exercise' | 'diet' | 'sleep';

export interface ActionEntry {
  targets:     RiskTarget[];
  time:        string;
  type:        ActionType;
  description: string;
}

export const actionDB: Record<string, ActionEntry> = {

  // ── 수분 부족 위험도 (hydrationRisk) ────────────────────────────────────
  '기상 직후 미온수 1잔': {
    targets:     ['hydrationRisk', 'metabolicRisk'],
    time:        '아침',
    type:        'habit',
    description: '밤새 끈적해진 혈액을 맑게 하고 신진대사를 깨웁니다.',
  },
  '일과 중 수분 2L 달성': {
    targets:     ['hydrationRisk'],
    time:        '점심',
    type:        'habit',
    description: '커피나 녹차가 아닌 순수 생수로 수분을 보충하세요.',
  },

  // ── 비만 위험도 (obesityRisk) ────────────────────────────────────────────
  '공복 유산소 30분': {
    targets:     ['obesityRisk'],
    time:        '아침',
    type:        'exercise',
    description: '체내 탄수화물이 고갈된 상태라 지방 연소 효율이 극대화됩니다.',
  },
  '당류/정제 탄수화물 컷팅': {
    targets:     ['obesityRisk'],
    time:        '점심',
    type:        'diet',
    description: '액상과당, 빵, 면을 줄이고 혈당 스파이크를 방지하세요.',
  },
  '저녁 식후 가벼운 산책': {
    targets:     ['obesityRisk', 'metabolicRisk'],
    time:        '저녁/운동',
    type:        'habit',
    description: '식후 혈당 상승을 억제하고 소화를 돕습니다.',
  },

  // ── 근손실 위험도 (muscleLoss) ───────────────────────────────────────────
  '체중당 1.6g 단백질 섭취': {
    targets:     ['muscleLoss'],
    time:        '점심',
    type:        'diet',
    description: '닭가슴살, 계란, 두부 등 자연식 단백질을 매 끼니 포함하세요.',
  },
  '주 3회 대근육 웨이트': {
    targets:     ['muscleLoss'],
    time:        '저녁/운동',
    type:        'exercise',
    description: '스쿼트, 데드리프트, 벤치프레스 등 큰 근육 위주로 자극을 주세요.',
  },

  // ── 대사 저하 위험도 (metabolicRisk) ────────────────────────────────────
  '고강도 인터벌 트레이닝 (HIIT)': {
    targets:     ['metabolicRisk'],
    time:        '저녁/운동',
    type:        'exercise',
    description: '짧고 굵은 운동으로 하루 종일 칼로리가 타는 애프터번 효과를 만듭니다.',
  },
  '7시간 이상 숙면 확보': {
    targets:     ['metabolicRisk', 'muscleLoss'],
    time:        '저녁/운동',
    type:        'sleep',
    description: '수면 중 분비되는 성장 호르몬이 근육을 회복하고 대사를 정상화합니다.',
  },
};
