import { state } from '../store/state';
import { goTo } from '../router/index';
import type { InbodyInput } from '../types/inbody';
import { validateInbodyInput } from '../utils/validation';

export function renderInputPage(): void {
  const app = document.getElementById('app')!;
  app.innerHTML = `
    <div class="page" id="input-page">
      <h1>인바디 건강 분석</h1>
      <p class="subtitle">측정값을 입력하면 동형암호로 암호화된 상태로 분석합니다.</p>

      <form id="inbody-form">
        <div class="form-group">
          <label>키 (cm)</label>
          <input type="number" name="height" placeholder="예: 170" step="0.1" required />
        </div>
        <div class="form-group">
          <label>체중 (kg)</label>
          <input type="number" name="weight" placeholder="예: 65" step="0.1" required />
        </div>
        <div class="form-group">
          <label>골격근량 (kg)</label>
          <input type="number" name="skeletalMuscleMass" placeholder="예: 28" step="0.1" required />
        </div>
        <div class="form-group">
          <label>체지방량 (kg)</label>
          <input type="number" name="bodyFatMass" placeholder="예: 15" step="0.1" required />
        </div>
        <div class="form-group">
          <label>체지방률 (%)</label>
          <input type="number" name="bodyFatPercentage" placeholder="예: 22" step="0.1" required />
        </div>
        <div class="form-group">
          <label>BMI (kg/m²)</label>
          <input type="number" name="bmi" placeholder="예: 22.5" step="0.1" required />
        </div>
        <div class="form-group">
          <label>기초대사량 (kcal)</label>
          <input type="number" name="basalMetabolicRate" placeholder="예: 1600" step="1" required />
        </div>
        <div class="form-group">
          <label>체수분량 (L)</label>
          <input type="number" name="totalBodyWater" placeholder="예: 35" step="0.1" required />
        </div>

        <div id="form-error" class="error-msg" style="display:none;"></div>
        <button type="submit" class="btn-primary">분석 시작</button>
      </form>
    </div>
  `;

  const form = document.getElementById('inbody-form') as HTMLFormElement;
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    const errorEl = document.getElementById('form-error')!;

    const input: InbodyInput = {
      height:             parseFloat(data.height as string),
      weight:             parseFloat(data.weight as string),
      skeletalMuscleMass: parseFloat(data.skeletalMuscleMass as string),
      bodyFatMass:        parseFloat(data.bodyFatMass as string),
      bodyFatPercentage:  parseFloat(data.bodyFatPercentage as string),
      bmi:                parseFloat(data.bmi as string),
      basalMetabolicRate: parseFloat(data.basalMetabolicRate as string),
      totalBodyWater:     parseFloat(data.totalBodyWater as string),
    };

    const { valid, error } = validateInbodyInput(input);
    if (!valid) {
      errorEl.textContent = error;
      errorEl.style.display = 'block';
      return;
    }

    errorEl.style.display = 'none';
    state.input = input;
    goTo('#/loading');
  });
}
