/**
 * utils/routineGenerator.ts
 *
 * 위험도 점수를 기반으로 하루 영양제 + 생활습관 루틴을 생성한다.
 *
 * 2패스 알고리즘:
 *   1패스 — 아침 / 점심 / 저녁 슬롯에 최고점 항목 1개씩 우선 배정 (슬롯 균형 보장)
 *   2패스 — 남은 여유분(MAX_ITEMS - 현재 선택 수)을 점수 내림차순으로 채움
 */

import type { AnalysisResult } from '../types/inbody';
import { supplementDB } from '../data/supplements';
import { actionDB }     from '../data/actions';

// ── 타입 ─────────────────────────────────────────────────────────────────────

export type TimeSlot = '아침' | '점심' | '저녁/운동';
export type DailySchedule = Record<TimeSlot, ScoredSupplement[]>;

export interface ScoredSupplement {
  name:        string;
  score:       number;
  targets:     string[];
  time:        string;
  description: string;
  conflict?:   string[];   // 영양제만 존재
  type?:       string;     // 액션만 존재 ('habit' | 'exercise' | 'diet' | 'sleep')
}

// supplementDB 와 actionDB 를 하나의 masterDB 로 병합
const masterDB: Record<string, Omit<ScoredSupplement, 'name' | 'score'>> = {
  ...supplementDB,
  ...actionDB,
};

// ── 상수 ─────────────────────────────────────────────────────────────────────

const SCORE_THRESHOLD = 0.6;
const MAX_ITEMS       = 6;  // 슬롯당 최소 1개(3) + 추가 여유분(3)

// ── 헬퍼 ─────────────────────────────────────────────────────────────────────

/** 섭취/실행 시간 문자열을 TimeSlot 키로 변환한다. */
function toSlot(time: string): TimeSlot {
  if (time.includes('아침')) return '아침';
  if (time.includes('운동') || time.includes('저녁')) return '저녁/운동';
  return '점심';
}

/** 기선택 Set 기준 충돌 여부를 반환한다. */
function hasConflict(item: ScoredSupplement, selected: Set<string>): boolean {
  const conflict = item.conflict ?? [];
  return [...selected].some(name => conflict.includes(name));
}

// ── 메인 함수 ─────────────────────────────────────────────────────────────────

/**
 * 위험도 점수를 기반으로 하루 루틴(영양제 + 생활습관)을 생성한다.
 */
export function generateDailyRoutine(userRisks: AnalysisResult): DailySchedule {
  // 1. Demand Score 산출 + 임계점 필터링 + 내림차순 정렬
  const candidates: ScoredSupplement[] = [];

  for (const [name, data] of Object.entries(masterDB)) {
    const score = data.targets.reduce(
      (sum, target) => sum + ((userRisks as unknown as Record<string, number>)[target] ?? 0),
      0,
    );
    if (score >= SCORE_THRESHOLD) {
      candidates.push({ name, score, ...data });
    }
  }
  candidates.sort((a, b) => b.score - a.score);

  const schedule: DailySchedule = { '아침': [], '점심': [], '저녁/운동': [] };
  const selected = new Set<string>();

  // 2. 1패스: 슬롯별 최고점 항목 1개씩 우선 배정 (점심 공백 방지)
  const SLOTS: TimeSlot[] = ['아침', '점심', '저녁/운동'];

  for (const slot of SLOTS) {
    for (const item of candidates) {
      if (selected.has(item.name)) continue;
      if (hasConflict(item, selected)) continue;
      if (toSlot(item.time) !== slot) continue;

      schedule[slot].push(item);
      selected.add(item.name);
      break; // 슬롯당 1개만 보장
    }
  }

  // 3. 2패스: 남은 여유분을 점수 내림차순으로 채움
  for (const item of candidates) {
    if (selected.size >= MAX_ITEMS) break;
    if (selected.has(item.name)) continue;
    if (hasConflict(item, selected)) continue;

    schedule[toSlot(item.time)].push(item);
    selected.add(item.name);
  }

  return schedule;
}
