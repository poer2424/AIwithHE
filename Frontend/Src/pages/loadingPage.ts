/**
 * pages/loadingPage.ts
 *
 * 분석 로딩 페이지 — 실제 HE 파이프라인 실행
 *
 * 파이프라인 단계:
 *   keygen  → encrypt → upload(API 전송) → infer(HE 추론 대기) → decrypt
 *
 * 각 단계 완료 시 해당 스텝 아이콘을 ✅로 업데이트하여 진행 상황을 시각화한다.
 * 에러 발생 시 에러 UI를 표시하고 재시도 버튼을 활성화한다.
 */

import { state } from '../store/state';
import { goTo } from '../router/index';
import { generateKeys, serializeEvalKeys } from '../crypto/keygen';
import { buildTenSEALContextBlobBase64 } from '../crypto/tensealContextBlob';
import { encryptInput } from '../crypto/encrypt';
import { decryptResult } from '../crypto/decrypt';
import { analyzeHealth, ApiClientError, ERROR_MESSAGES } from '../services/api';
import { HE_PARAMS, CLIENT_VERSION } from '../crypto/heParams';
import { FIELD_ORDER } from '../types/inbody';

// ── 단계 정의 ─────────────────────────────────────────────────────────────────

const STEPS = [
  { id: 'keygen',  label: '암호화 키 생성 중...' },
  { id: 'encrypt', label: '데이터 암호화 중...' },
  { id: 'upload',  label: '서버로 전송 중...' },
  { id: 'infer',   label: 'HE 추론 중 (수초~수십초 소요)...' },
  { id: 'decrypt', label: '결과 복호화 중...' },
] as const;

type StepId = (typeof STEPS)[number]['id'];

// ── 렌더링 ────────────────────────────────────────────────────────────────────

export function renderLoadingPage(): void {
  if (!state.input) {
    goTo('#/');
    return;
  }

  const app = document.getElementById('app')!;
  app.innerHTML = `
    <div class="lp-page" id="loading-page">
      <h1 class="lp-title">🔒 분석 중...</h1>
      <p class="lp-subtitle">개인 정보는 암호화된 상태로만 처리됩니다.</p>

      <div class="steps">
        ${STEPS.map((s) => `
          <div class="step" id="step-${s.id}">
            <span class="step-icon">⏳</span>
            <span class="step-label">${s.label}</span>
          </div>
        `).join('')}
      </div>

      <div id="loading-error" class="lp-error" style="display:none;">
        <p id="loading-error-msg"></p>
        <button class="lp-retry-btn" id="retry-btn">↩ 다시 시도</button>
      </div>
    </div>
  `;

  document.getElementById('retry-btn')?.addEventListener('click', () => goTo('#/'));

  runPipeline();
}

// ── 파이프라인 실행 ───────────────────────────────────────────────────────────

async function runPipeline(): Promise<void> {
  try {
    // 1단계: SEAL 초기화 + CKKS 키 생성
    const keySet = await generateKeys();
    completeStep('keygen');

    // 2단계: 입력값 정규화 + CKKS 암호화
    const { ciphertext } = encryptInput(state.input!, keySet);
    completeStep('encrypt');

    // 3단계: TenSEAL context blob 조립 + 서버 전송
    markInProgress('upload');
    const [evalKeys, tensealContextBlob] = await Promise.all([
      Promise.resolve(serializeEvalKeys(keySet)),
      buildTenSEALContextBlobBase64(keySet),
    ]);

    const response = await analyzeHealth({
      ciphertext,
      tensealContextBlob,
      evalKeys,
      heParams: {
        polyModulusDegree: HE_PARAMS.polyModulusDegree,
        coeffModulusBits: [...HE_PARAMS.coeffModulusBits],
        scale: HE_PARAMS.scale,
      },
      metadata: {
        fieldOrder: [...FIELD_ORDER],
        clientVersion: CLIENT_VERSION,
      },
    });

    // 4단계: 응답 수신 완료 — upload·infer 모두 완료 처리
    completeStep('upload');
    completeStep('infer');

    // 5단계: SK로 결과 암호문 복호화
    state.result = decryptResult(
      {
        resultCiphertext: response.resultCiphertext,
        remainingLevel:   response.heContext.remainingLevel,
      },
      keySet,
    );
    completeStep('decrypt');

    // 분석 완료 → 결과 페이지 이동
    setTimeout(() => goTo('#/result'), 400);

  } catch (err) {
    showError(resolveErrorMessage(err));
  }
}

// ── UI 헬퍼 ──────────────────────────────────────────────────────────────────

function completeStep(stepId: StepId): void {
  const el = document.getElementById(`step-${stepId}`);
  if (!el) return;
  el.querySelector('.step-icon')!.textContent = '✅';
  el.classList.add('done');
}

function markInProgress(stepId: StepId): void {
  const el = document.getElementById(`step-${stepId}`);
  if (!el) return;
  el.querySelector('.step-icon')!.textContent = '🔄';
}

function showError(message: string): void {
  const errorBox = document.getElementById('loading-error');
  const errorMsg = document.getElementById('loading-error-msg');
  if (errorBox && errorMsg) {
    errorMsg.textContent = message;
    errorBox.style.display = 'block';
  }
}

// ── 에러 메시지 해석 ──────────────────────────────────────────────────────────

function resolveErrorMessage(err: unknown): string {
  if (err instanceof ApiClientError) {
    return err.userMessage;
  }

  if (err instanceof Error) {
    // 복호화 레벨 부족 에러 (crypto/decrypt.ts에서 발생)
    if (err.message.startsWith('DECRYPT_LEVEL_EXHAUSTED')) {
      return ERROR_MESSAGES.DECRYPT_LEVEL_EXHAUSTED;
    }
    // SEAL 초기화 실패
    if (err.message.includes('SEAL WASM')) {
      return 'SEAL 암호화 모듈 로드에 실패했습니다. 페이지를 새로고침 후 다시 시도해 주세요.';
    }
    return err.message;
  }

  return ERROR_MESSAGES.UNKNOWN_ERROR;
}
