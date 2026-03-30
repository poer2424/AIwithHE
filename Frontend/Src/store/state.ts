import type { InbodyInput, AnalysisResult } from '../types/inbody';

// 앱 전역 상태 (단순 객체 방식)
interface AppState {
  input: InbodyInput | null;
  resultCiphertext: string | null;
  result: AnalysisResult | null;
  isLoading: boolean;
  error: string | null;
}

export const state: AppState = {
  input: null,
  resultCiphertext: null,
  result: null,
  isLoading: false,
  error: null,
};

export function resetState(): void {
  state.input = null;
  state.resultCiphertext = null;
  state.result = null;
  state.isLoading = false;
  state.error = null;
}
