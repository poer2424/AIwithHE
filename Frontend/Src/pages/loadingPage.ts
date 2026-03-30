import { state } from '../store/state';
import { goTo } from '../router/index';

// 로딩 단계 정의
const STEPS = [
  { id: 'keygen',   label: '암호화 키 생성 중...' },
  { id: 'encrypt',  label: '데이터 암호화 중...' },
  { id: 'upload',   label: '서버로 전송 중...' },
  { id: 'infer',    label: 'HE 추론 중 (수초~수십초 소요)...' },
  { id: 'decrypt',  label: '결과 복호화 중...' },
];

export function renderLoadingPage(): void {
  if (!state.input) {
    goTo('#/');
    return;
  }

  const app = document.getElementById('app')!;
  app.innerHTML = `
    <div class="page" id="loading-page">
      <h1>분석 중...</h1>
      <p class="subtitle">개인 정보는 암호화된 상태로만 처리됩니다.</p>

      <div class="steps">
        ${STEPS.map((s) => `
          <div class="step" id="step-${s.id}">
            <span class="step-icon">⏳</span>
            <span class="step-label">${s.label}</span>
          </div>
        `).join('')}
      </div>

      <div id="loading-error" class="error-msg" style="display:none;">
        <p id="loading-error-msg"></p>
        <button class="btn-secondary" id="retry-btn">다시 시도</button>
      </div>
    </div>
  `;

  document.getElementById('retry-btn')?.addEventListener('click', () => goTo('#/'));

  // TODO (4주차): 실제 crypto → API 호출로 교체
  // 현재는 단계 UI 확인용 타이머로 동작
  simulateSteps();
}

function simulateSteps(): void {
  STEPS.forEach((step, i) => {
    setTimeout(() => {
      const el = document.getElementById(`step-${step.id}`);
      if (!el) return;
      el.querySelector('.step-icon')!.textContent = '✅';
      el.classList.add('done');

      if (i === STEPS.length - 1) {
        setTimeout(() => goTo('#/result'), 500);
      }
    }, (i + 1) * 800);
  });
}
