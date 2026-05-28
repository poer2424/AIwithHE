/**
 * pages/inputPage.ts
 *
 * 인바디 수치 입력 페이지
 *
 * - 키 + 체중 입력 시 BMI 자동 계산 (몸무게 / (키/100)²)
 * - 체지방량 + 체중 입력 시 체지방률 자동 계산 (체지방량 / 체중 × 100)
 * - 키, 체중, 나이, 성별 입력 시 BMR 예상치를 Mifflin-St Jeor 공식으로 산출
 *   → "예상 BMR: 1650 kcal 사용하기" 칩 클릭 시 필드 자동 채움
 */

import { state } from '../store/state';
import { goTo }  from '../router/index';
import type { InbodyInput } from '../types/inbody';
import { validateInbodyInput } from '../utils/validation';
import {
  calcBMI,
  calcBMR,
  calcBodyFatPercentage,
  type Gender,
} from '../utils/inbodyCalculations';

// ── 렌더링 ────────────────────────────────────────────────────────────────────

export function renderInputPage(): void {
  const app = document.getElementById('app')!;

  app.innerHTML = `
    <div class="ip-page">

      <div class="ip-header">
        <h1 class="ip-title">🔐 인바디 건강 분석</h1>
        <p class="ip-subtitle">측정값은 동형암호로 암호화된 상태로만 처리됩니다.</p>
      </div>

      <!-- 보조 정보 (BMI 자동 / BMR 예상) -->
      <div class="ip-helper-section">
        <p class="ip-helper-title">💡 나이 · 성별 입력 시 BMR 예상치 자동 산출</p>
        <div class="ip-helper-grid">
          <div class="ip-form-group">
            <label class="ip-label">나이</label>
            <input class="ip-input" type="number" id="helper-age"
                   placeholder="예: 25" min="10" max="100" />
          </div>
          <div class="ip-form-group">
            <label class="ip-label">성별</label>
            <div class="ip-gender-row">
              <label class="ip-gender-btn">
                <input type="radio" name="gender" value="male" checked /> 남성
              </label>
              <label class="ip-gender-btn">
                <input type="radio" name="gender" value="female" /> 여성
              </label>
            </div>
          </div>
        </div>
      </div>

      <!-- 메인 폼 -->
      <form id="inbody-form">
        <div class="ip-form-grid">

          <div class="ip-form-group">
            <label class="ip-label">키 (cm)</label>
            <input class="ip-input" type="number" name="height" id="f-height"
                   placeholder="예: 170" step="0.1" required />
          </div>

          <div class="ip-form-group">
            <label class="ip-label">체중 (kg)</label>
            <input class="ip-input" type="number" name="weight" id="f-weight"
                   placeholder="예: 65" step="0.1" required />
          </div>

          <div class="ip-form-group">
            <label class="ip-label">골격근량 (kg)</label>
            <input class="ip-input" type="number" name="skeletalMuscleMass"
                   placeholder="예: 28" step="0.1" required />
          </div>

          <div class="ip-form-group">
            <label class="ip-label">체지방량 (kg)</label>
            <input class="ip-input" type="number" name="bodyFatMass" id="f-bfm"
                   placeholder="예: 15" step="0.1" required />
          </div>

          <div class="ip-form-group">
            <label class="ip-label">
              체지방률 (%)
              <span class="ip-auto-tag" id="bfp-auto-tag" style="display:none">⚡ 자동</span>
            </label>
            <input class="ip-input" type="number" name="bodyFatPercentage" id="f-bfp"
                   placeholder="예: 22" step="0.1" required />
          </div>

          <div class="ip-form-group">
            <label class="ip-label">
              BMI (kg/m²)
              <span class="ip-auto-tag" id="bmi-auto-tag" style="display:none">⚡ 자동</span>
            </label>
            <input class="ip-input" type="number" name="bmi" id="f-bmi"
                   placeholder="예: 22.5" step="0.01" required />
          </div>

          <div class="ip-form-group">
            <label class="ip-label">기초대사량 (kcal)</label>
            <input class="ip-input" type="number" name="basalMetabolicRate" id="f-bmr"
                   placeholder="예: 1600" step="1" required />
            <span class="ip-bmr-hint" id="bmr-hint" style="display:none"></span>
          </div>

          <div class="ip-form-group">
            <label class="ip-label">체수분량 (L)</label>
            <input class="ip-input" type="number" name="totalBodyWater"
                   placeholder="예: 35" step="0.1" required />
          </div>

        </div>

        <div id="form-error" class="ip-error" style="display:none;"></div>
        <button type="submit" class="ip-submit-btn">🔍 분석 시작</button>
      </form>

    </div>
  `;

  setupForm();
}

// ── 폼 이벤트 ─────────────────────────────────────────────────────────────────

function setupForm(): void {
  const heightEl = document.getElementById('f-height')   as HTMLInputElement;
  const weightEl = document.getElementById('f-weight')   as HTMLInputElement;
  const bfmEl    = document.getElementById('f-bfm')      as HTMLInputElement;
  const bfpEl    = document.getElementById('f-bfp')      as HTMLInputElement;
  const bmiEl    = document.getElementById('f-bmi')      as HTMLInputElement;
  const bmrEl    = document.getElementById('f-bmr')      as HTMLInputElement;
  const ageEl    = document.getElementById('helper-age') as HTMLInputElement;
  const bmiTag   = document.getElementById('bmi-auto-tag')!;
  const bfpTag   = document.getElementById('bfp-auto-tag')!;
  const bmrHint  = document.getElementById('bmr-hint')!;

  const getGender = (): Gender =>
    (document.querySelector<HTMLInputElement>('input[name="gender"]:checked')?.value ?? 'male') as Gender;

  // BMI 자동 계산
  const updateBMI = () => {
    const h = parseFloat(heightEl.value);
    const w = parseFloat(weightEl.value);
    if (h > 0 && w > 0) {
      bmiEl.value = calcBMI(h, w).toFixed(1);
      bmiEl.classList.add('ip-input-auto');
      bmiTag.style.display = 'inline';
    }
  };

  // 체지방률 자동 계산 (체지방량 / 체중 × 100)
  const updateBFP = () => {
    const w = parseFloat(weightEl.value);
    const f = parseFloat(bfmEl.value);
    if (w > 0 && f > 0) {
      bfpEl.value = calcBodyFatPercentage(f, w).toFixed(1);
      bfpEl.classList.add('ip-input-auto');
      bfpTag.style.display = 'inline';
    }
  };

  // BMR 예상치 칩 업데이트
  const updateBMR = () => {
    const h = parseFloat(heightEl.value);
    const w = parseFloat(weightEl.value);
    const a = parseFloat(ageEl.value);
    if (h > 0 && w > 0 && a > 0) {
      const bmr = calcBMR(h, w, a, getGender());
      bmrHint.textContent       = `💡 예상 BMR: ${bmr} kcal — 클릭하여 사용`;
      bmrHint.style.display     = 'inline-block';
      bmrHint.dataset['bmr']    = String(bmr);
    } else {
      bmrHint.style.display = 'none';
    }
  };

  heightEl.addEventListener('input', () => { updateBMI(); updateBMR(); });
  weightEl.addEventListener('input', () => { updateBMI(); updateBFP(); updateBMR(); });
  bfmEl.addEventListener('input', updateBFP);

  ageEl.addEventListener('input', updateBMR);
  document.querySelectorAll('input[name="gender"]').forEach(r =>
    r.addEventListener('change', updateBMR),
  );

  // BMR 힌트 클릭 → 필드 채우기
  bmrHint.addEventListener('click', () => {
    if (bmrHint.dataset['bmr']) {
      bmrEl.value           = bmrHint.dataset['bmr'];
      bmrHint.style.display = 'none';
    }
  });

  // BMI / 체지방률 수동 수정 시 자동 계산 표시 해제
  bmiEl.addEventListener('input', () => {
    bmiEl.classList.remove('ip-input-auto');
    bmiTag.style.display = 'none';
  });
  bfpEl.addEventListener('input', () => {
    bfpEl.classList.remove('ip-input-auto');
    bfpTag.style.display = 'none';
  });

  const form = document.getElementById('inbody-form') as HTMLFormElement;
  form.addEventListener('submit', e => {
    e.preventDefault();

    const data    = Object.fromEntries(new FormData(form));
    const errorEl = document.getElementById('form-error')!;

    const input: InbodyInput = {
      height:             parseFloat(data['height']             as string),
      weight:             parseFloat(data['weight']             as string),
      skeletalMuscleMass: parseFloat(data['skeletalMuscleMass'] as string),
      bodyFatMass:        parseFloat(data['bodyFatMass']        as string),
      bodyFatPercentage:  parseFloat(data['bodyFatPercentage']  as string),
      bmi:                parseFloat(data['bmi']                as string),
      basalMetabolicRate: parseFloat(data['basalMetabolicRate'] as string),
      totalBodyWater:     parseFloat(data['totalBodyWater']     as string),
    };

    const { valid, error } = validateInbodyInput(input);
    if (!valid) {
      errorEl.textContent   = error;
      errorEl.style.display = 'block';
      return;
    }
    errorEl.style.display = 'none';
    state.input = input;
    goTo('#/loading');
  });
}
