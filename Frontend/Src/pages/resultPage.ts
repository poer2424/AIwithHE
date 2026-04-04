import { state } from '../store/state';
import { goTo } from '../router/index';
import { scoreToGrade, GRADE_TABLE } from '../types/inbody';
import type { AnalysisResult } from '../types/inbody';

const CATEGORY_LABELS: Record<keyof AnalysisResult, string> = {
  obesityRisk:   '비만 위험도',
  muscleLoss:    '근손실 위험도',
  metabolicRisk: '대사 위험도',
  hydrationRisk: '수분 부족 위험도',
  overallScore:  '종합 건강 점수',
};

export function renderResultPage(): void {
  // 복호화 결과가 없으면 mock 데이터로 UI 확인 (4~5주차에 실제 데이터로 교체)
  const result: AnalysisResult = state.result ?? {
    obesityRisk:   0.45,
    muscleLoss:    0.20,
    metabolicRisk: 0.65,
    hydrationRisk: 0.30,
    overallScore:  0.60,
  };

  const app = document.getElementById('app')!;

  const overallGrade = scoreToGrade(result.overallScore, true);
  const overallInfo = GRADE_TABLE[overallGrade - 1];

  const categories = (Object.keys(CATEGORY_LABELS) as (keyof AnalysisResult)[])
    .filter(k => k !== 'overallScore')
    .map(k => {
      const grade = scoreToGrade(result[k]);
      return { key: k, label: CATEGORY_LABELS[k], score: result[k], grade, info: GRADE_TABLE[grade - 1] };
    })
    .sort((a, b) => b.grade - a.grade);

  app.innerHTML = `
    <div class="page" id="result-page">
      <h1>분석 결과</h1>

      <div class="overall-card" style="border-color: ${overallInfo.color}">
        <p class="overall-label">종합 건강 점수</p>
        <p class="overall-score" style="color: ${overallInfo.color}">${overallInfo.label}</p>
        <p class="overall-detail">${getOverallMessage(overallGrade)}</p>
      </div>

      <div class="category-list">
        ${categories.map(c => `
          <div class="category-card ${c.grade >= 4 ? 'highlight' : ''}">
            <div class="category-header">
              <span class="category-name">${c.label}</span>
              <span class="category-badge" style="background:${c.info.color}">${c.info.label}</span>
            </div>
            ${c.grade >= 3 ? `<div class="solution-card">${getSolution(c.key, c.grade)}</div>` : ''}
          </div>
        `).join('')}
      </div>

      <button class="btn-secondary" id="restart-btn">다시 분석하기</button>
    </div>
  `;

  document.getElementById('restart-btn')?.addEventListener('click', () => {
    state.result = null;
    state.input = null;
    goTo('#/');
  });
}

function getOverallMessage(grade: number): string {
  if (grade <= 2) return '전반적으로 건강 상태가 양호합니다.';
  if (grade === 3) return '일부 항목에서 관리가 필요합니다. 아래 항목을 확인하세요.';
  return '건강 관리에 주의가 필요합니다. 전문가 상담을 권장합니다.';
}

function getSolution(key: keyof AnalysisResult, grade: number): string {
  const solutions: Record<keyof AnalysisResult, Record<number, string>> = {
    obesityRisk: {
      3: '유산소 운동 주 3회, 식이섬유 섭취 증가를 권장합니다.',
      4: '칼로리 제한 식단, 유산소 주 5회 + 근력 운동 주 2회를 권장합니다.',
      5: '전문가 상담을 권고합니다. 저탄수화물 식단과 체계적인 운동 프로그램이 필요합니다.',
    },
    muscleLoss: {
      3: '단백질 섭취 증가(체중 kg당 1.2g), 근력 운동 주 3회를 권장합니다.',
      4: '고단백 식단(체중 kg당 1.5g), 근력 운동 주 4회를 권장합니다.',
      5: '전문가 상담을 권고합니다. 체계적인 근력 프로그램과 보충제 검토가 필요합니다.',
    },
    metabolicRisk: {
      3: '식사 간격 규칙화, 가벼운 운동 습관을 권장합니다.',
      4: '근력 운동 병행(기초대사량 향상), 수면 질 개선을 권장합니다.',
      5: '전문가 상담을 권고합니다. 종합적인 생활습관 개선이 필요합니다.',
    },
    hydrationRisk: {
      3: '일일 수분 섭취량 2L 이상을 권장합니다.',
      4: '수분 섭취 알림 설정, 전해질 보충을 권장합니다.',
      5: '즉시 수분을 보충하세요. 지속될 경우 전문가 상담이 필요합니다.',
    },
    overallScore: { 3: '', 4: '', 5: '' },
  };

  return solutions[key][grade] ?? solutions[key][5] ?? '';
}
