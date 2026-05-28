/**
 * pages/resultPage.ts
 *
 * PC 2열 건강 대시보드
 *
 * [왼쪽 열]                  [오른쪽 열]
 *  ① 종합 등급 (원형 프로그레스)  ③ 영양제 타임라인
 *  ② 위험도 레이더 차트              (아침 / 점심 / 저녁)
 *  ② 세부 위험도 게이지 바
 */

import { state } from '../store/state';
import { goTo } from '../router/index';
import type { AnalysisResult } from '../types/inbody';
import { scoreToGrade, GRADE_TABLE } from '../types/inbody';
import { generateDailyRoutine } from '../utils/routineGenerator';
import type { ScoredSupplement, TimeSlot } from '../utils/routineGenerator';
import {
  isRiskHighByDisplayPercent,
  riskScoreToDisplayPercent,
} from '../utils/displayScores';
import {
  Chart,
  RadarController,
  RadialLinearScale,
  PointElement,
  LineElement,
  Filler,
  Tooltip,
} from 'chart.js';

Chart.register(RadarController, RadialLinearScale, PointElement, LineElement, Filler, Tooltip);

// ── S / A / B / C 등급 ────────────────────────────────────────────────────────

interface GradeInfo { letter: string; label: string; color: string; message: string }

function getGrade(score: number): GradeInfo {
  if (score >= 0.80) return { letter: 'S', label: 'S등급', color: '#22C55E', message: '건강 상태가 매우 우수합니다!' };
  if (score >= 0.60) return { letter: 'A', label: 'A등급', color: '#84CC16', message: '전반적으로 건강 상태가 양호합니다.' };
  if (score >= 0.40) return { letter: 'B', label: 'B등급', color: '#EAB308', message: '일부 항목의 관리가 필요합니다.' };
  return                   { letter: 'C', label: 'C등급', color: '#EF4444', message: '건강 관리에 주의가 필요합니다.' };
}

// ── 메타데이터 ────────────────────────────────────────────────────────────────

const RISK_META = {
  obesityRisk:   { label: '비만 위험도',      short: '비만',   icon: '⚖️' },
  muscleLoss:    { label: '근손실 위험도',    short: '근손실', icon: '💪' },
  metabolicRisk: { label: '대사 저하 위험도', short: '대사',   icon: '⚡' },
  hydrationRisk: { label: '수분 부족 위험도', short: '수분',   icon: '💧' },
  overallScore:  { label: '종합 건강 점수',   short: '종합',   icon: '📊' },
} as const;

const RISK_KEYS   = ['obesityRisk', 'muscleLoss', 'metabolicRisk', 'hydrationRisk'] as const;
const RADAR_KEYS  = ['obesityRisk', 'muscleLoss', 'metabolicRisk', 'hydrationRisk', 'overallScore'] as const;

const TIME_SLOTS: { key: TimeSlot; icon: string; hint: string }[] = [
  { key: '아침',      icon: '🌅', hint: '기상 직후' },
  { key: '점심',      icon: '☀️', hint: '점심 식후' },
  { key: '저녁/운동', icon: '🌙', hint: '저녁 또는 운동 전후' },
];

// SVG 원형 프로그레스 (r = 65, viewBox 160×160)
const CIRC = 2 * Math.PI * 65;

// ── 렌더링 ────────────────────────────────────────────────────────────────────

export function renderResultPage(): void {
  const result: AnalysisResult = state.result ?? {
    obesityRisk:   0.75,
    muscleLoss:    0.62,
    metabolicRisk: 0.55,
    hydrationRisk: 0.30,
    overallScore:  0.45,
  };

  document.body.style.background = '#0f172a';

  const app = document.getElementById('app')!;
  app.classList.add('rp-wide');          // PC 레이아웃용 너비 확장

  const grade      = getGrade(result.overallScore);
  const pct        = Math.round(result.overallScore * 100);
  const offset     = CIRC * (1 - result.overallScore);
  const schedule   = generateDailyRoutine(result);
  const totalSupps = Object.values(schedule).flat().length;

  app.innerHTML = `
    <div class="rp-page">
      <div class="rp-layout">

        <!-- ════ 왼쪽 열 ════ -->
        <div class="rp-left">

          <!-- ① 종합 등급 카드 -->
          <div class="rp-section rp-grade-card">
            <svg class="rp-svg" viewBox="0 0 160 160">
              <circle cx="80" cy="80" r="65" class="rp-svg-track"/>
              <circle cx="80" cy="80" r="65" class="rp-svg-prog"
                stroke="${grade.color}"
                stroke-dasharray="${CIRC.toFixed(2)}"
                style="--rp-offset:${offset.toFixed(2)}"
                transform="rotate(-90 80 80)"/>
              <text x="80" y="74" class="rp-svg-letter" fill="${grade.color}">${grade.letter}</text>
              <text x="80" y="102" class="rp-svg-pct">${pct}점</text>
            </svg>
            <div class="rp-grade-info">
              <span class="rp-grade-badge" style="color:${grade.color};border-color:${grade.color}">${grade.label}</span>
              <p class="rp-grade-msg">${grade.message}</p>
              <p class="rp-grade-supp">오늘의 추천 영양제 <strong>${totalSupps}종</strong></p>
            </div>
          </div>

          <!-- ② 레이더 차트 -->
          <div class="rp-section">
            <p class="rp-section-title">📡 위험도 레이더</p>
            <div class="rp-radar-wrap">
              <canvas id="radar-chart"></canvas>
            </div>
          </div>

          <!-- ② 세부 위험도 게이지 바 -->
          <div class="rp-section">
            <p class="rp-section-title">📊 세부 위험도</p>
            <div class="rp-gauge-list">
              ${RISK_KEYS.map(k => {
                const risk   = result[k];
                const p      = riskScoreToDisplayPercent(k, risk);
                const isHigh = isRiskHighByDisplayPercent(k, risk);
                const fill   = isHigh ? '#EF4444' : '#60a5fa';
                const meta   = RISK_META[k];
                return `
                  <div class="rp-gauge-item${isHigh ? ' rp-gauge-item--high' : ''}">
                    <div class="rp-gauge-row">
                      <span class="rp-gauge-label">${meta.icon} ${meta.label}</span>
                      <span class="rp-gauge-pct${isHigh ? ' is-high' : ''}">${p}%${isHigh ? ' ⚠️' : ''}</span>
                    </div>
                    <div class="rp-gauge-track${isHigh ? ' is-high' : ''}">
                      <div class="rp-gauge-fill${isHigh ? ' is-high' : ''}" data-w="${p}" style="background:${fill}"></div>
                    </div>
                  </div>
                `;
              }).join('')}
            </div>
          </div>

        </div><!-- /rp-left -->

        <!-- ════ 오른쪽 열 ════ -->
        <div class="rp-right">
          <div class="rp-section rp-right-sticky">
            <p class="rp-section-title">💊 추천 루틴</p>
            ${totalSupps === 0
              ? `<p class="rp-empty">✅ 모든 지표가 양호합니다.<br>별도 추천 영양제가 없습니다.</p>`
              : `<div class="rp-timeline">
                  ${TIME_SLOTS.map(slot => {
                    const items = schedule[slot.key];
                    if (items.length === 0) return '';
                    return `
                      <div class="rp-time-block">
                        <div class="rp-time-head">
                          <span class="rp-time-icon">${slot.icon}</span>
                          <div>
                            <p class="rp-time-name">${slot.key}</p>
                            <p class="rp-time-hint">${slot.hint}</p>
                          </div>
                        </div>
                        <div class="rp-supp-col">
                          ${items.map(s => suppCard(s)).join('')}
                        </div>
                      </div>
                    `;
                  }).join('')}
                </div>`
            }
          </div>
        </div><!-- /rp-right -->

      </div><!-- /rp-layout -->

      <button class="rp-restart-btn" id="restart-btn">↩ 다시 분석하기</button>
    </div>
  `;

  document.getElementById('restart-btn')?.addEventListener('click', () => {
    document.body.style.background = '';
    app.classList.remove('rp-wide');
    state.result = null;
    state.input  = null;
    goTo('#/');
  });

  // 게이지 바 슬라이드인 애니메이션
  requestAnimationFrame(() => {
    document.querySelectorAll<HTMLElement>('.rp-gauge-fill').forEach(el => {
      el.style.width = `${el.dataset['w'] ?? 0}%`;
    });
  });

  renderRadarChart(result);
}

// ── 레이더 차트 ───────────────────────────────────────────────────────────────

function renderRadarChart(result: AnalysisResult): void {
  const canvas = document.getElementById('radar-chart') as HTMLCanvasElement | null;
  if (!canvas) return;

  // 레이더는 5축 모두 위험도 축(바깥 = 위험↑). 종합만 건강 점수 → 1 - 건강점수 로 변환.
  const data = RADAR_KEYS.map((k) => {
    if (k === 'overallScore') {
      const health = Math.max(0, Math.min(1, result[k]));
      return Math.round((1 - health) * 100);
    }
    return riskScoreToDisplayPercent(k, result[k]);
  });

  const pointColors = RADAR_KEYS.map((k) => {
    const risk01 =
      k === 'overallScore'
        ? 1 - Math.max(0, Math.min(1, result[k]))
        : result[k];
    return GRADE_TABLE[scoreToGrade(risk01) - 1].color;
  });

  new Chart(canvas, {
    type: 'radar',
    data: {
      labels: RADAR_KEYS.map(k => RISK_META[k].short),
      datasets: [{
        label: '지표',
        data,
        backgroundColor: 'rgba(96, 165, 250, 0.12)',
        borderColor:     'rgba(96, 165, 250, 0.85)',
        borderWidth: 2,
        pointBackgroundColor: pointColors,
        pointBorderColor:     '#1e293b',
        pointBorderWidth: 2,
        pointRadius:      5,
        pointHoverRadius: 7,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: true,
      scales: {
        r: {
          min: 0,
          max: 100,
          ticks: {
            stepSize: 25,
            font: { size: 9 },
            color: '#475569',
            backdropColor: 'transparent',
            callback: (v) => `${v}%`,
          },
          pointLabels: {
            font: { size: 12, weight: 'bold' },
            color: '#cbd5e1',
          },
          grid:       { color: 'rgba(100,116,139,0.2)' },
          angleLines: { color: 'rgba(100,116,139,0.2)' },
        },
      },
      plugins: {
        tooltip: {
          backgroundColor: '#1e293b',
          borderColor:     '#334155',
          borderWidth: 1,
          titleColor: '#f1f5f9',
          bodyColor:  '#94a3b8',
          padding: 10,
          callbacks: {
            title: (items) => RISK_META[RADAR_KEYS[items[0].dataIndex]].label,
            label: (ctx) => {
              const idx = ctx.dataIndex;
              const k = RADAR_KEYS[idx];
              const v = ctx.raw as number;
              if (k === 'overallScore') {
                const health = Math.round(result.overallScore * 100);
                return ` 종합 위험도 ${v}% (건강 점수 ${health}점)`;
              }
              return ` 위험도 ${v}%`;
            },
          },
        },
        legend: { display: false },
      },
    },
  });
}

// ── 아이템 카드 (영양제 + 액션 공용) ─────────────────────────────────────────

/** type 필드에 따른 카드 헤더 아이콘 */
const TYPE_ICON: Record<string, string> = {
  habit:    '💧',
  exercise: '🏃',
  diet:     '🥗',
  sleep:    '🛏️',
};

function suppCard(s: ScoredSupplement): string {
  const icon = s.type ? (TYPE_ICON[s.type] ?? '💊') : '💊';
  return `
    <div class="rp-supp-card">
      <p class="rp-supp-name">${icon} ${s.name}</p>
      <p class="rp-supp-desc">${s.description}</p>
      <span class="rp-supp-badge">${s.time}</span>
    </div>
  `;
}
