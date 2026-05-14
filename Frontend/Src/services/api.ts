/**
 * services/api.ts
 *
 * 백엔드 REST API 호출 서비스 레이어 (System-Design.md § 2 기준)
 *
 * 에러 처리 규약:
 *   - 모든 API 오류는 ApiClientError로 래핑하여 일관된 에러 코드 제공
 *   - 표준 에러 코드: System-Design.md § 2 참고
 *   - 네트워크 단절, 타임아웃, 서버 오류를 구분하여 처리
 */

import axios, { AxiosError } from 'axios';
import type { AnalyzeRequest, AnalyzeResponse, ApiError } from '../types/inbody';

// 환경변수 미설정 시 Vite 개발 프록시 경로 사용 (/api → localhost:8080)
// 배포 시에는 .env.production의 VITE_API_BASE_URL로 실제 서버 주소를 지정
const BASE_URL: string =
  (typeof import.meta !== 'undefined' && (import.meta as { env?: { VITE_API_BASE_URL?: string } }).env?.VITE_API_BASE_URL)
  || '/api/v1';

// HE 추론은 최대 60초이므로 클라이언트 타임아웃은 75초로 설정 (여유 15초)
const REQUEST_TIMEOUT_MS = 75_000;

const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: REQUEST_TIMEOUT_MS,
  headers: { 'Content-Type': 'application/json' },
});

// ── 에러 코드 ─────────────────────────────────────────────────────────────────

/** 백엔드 표준 에러 코드 목록 (System-Design.md § 2) */
export type ApiErrorCode =
  | 'INVALID_CIPHERTEXT'
  | 'INVALID_HE_PARAMS'
  | 'MISSING_EVAL_KEYS'
  | 'FIELD_ORDER_MISMATCH'
  | 'PAYLOAD_TOO_LARGE'
  | 'HE_INFERENCE_FAILED'
  | 'HE_INFERENCE_TIMEOUT'
  | 'NETWORK_ERROR'
  | 'DECRYPT_LEVEL_EXHAUSTED'
  | 'UNKNOWN_ERROR';

/** 에러 코드 → 사용자 친화적 한국어 메시지 */
export const ERROR_MESSAGES: Record<ApiErrorCode, string> = {
  INVALID_CIPHERTEXT:
    '암호문 형식이 올바르지 않습니다. 다시 시도해 주세요.',
  INVALID_HE_PARAMS:
    'HE 파라미터가 서버 규격과 다릅니다. 클라이언트 버전을 확인해 주세요.',
  MISSING_EVAL_KEYS:
    '암호화 키 전송 중 오류가 발생했습니다. 다시 시도해 주세요.',
  FIELD_ORDER_MISMATCH:
    '입력 필드 순서가 서버 스펙과 맞지 않습니다.',
  PAYLOAD_TOO_LARGE:
    '전송 데이터가 너무 큽니다. (허용 최대: 50 MB)',
  HE_INFERENCE_FAILED:
    '서버에서 HE 추론 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.',
  HE_INFERENCE_TIMEOUT:
    'HE 추론 시간이 초과되었습니다. (서버 한도: 60초)\n서버가 바쁜 상태일 수 있습니다. 잠시 후 다시 시도해 주세요.',
  NETWORK_ERROR:
    '서버에 연결할 수 없습니다. 네트워크 상태를 확인해 주세요.',
  DECRYPT_LEVEL_EXHAUSTED:
    '결과 복호화에 실패했습니다. (모듈러스 레벨 부족)\n관리자에게 문의해 주세요.',
  UNKNOWN_ERROR:
    '알 수 없는 오류가 발생했습니다. 다시 시도해 주세요.',
};

// ── 에러 클래스 ───────────────────────────────────────────────────────────────

export class ApiClientError extends Error {
  constructor(
    public readonly code: ApiErrorCode,
    message: string,
  ) {
    super(message);
    this.name = 'ApiClientError';
  }

  /** 사용자에게 표시할 메시지를 반환한다. */
  get userMessage(): string {
    return ERROR_MESSAGES[this.code] ?? ERROR_MESSAGES.UNKNOWN_ERROR;
  }
}

/** 에러 코드 문자열을 ApiErrorCode 타입으로 안전하게 변환한다. */
function toApiErrorCode(code: string): ApiErrorCode {
  return (code in ERROR_MESSAGES) ? (code as ApiErrorCode) : 'UNKNOWN_ERROR';
}

/** Axios 에러를 ApiClientError로 변환한다. */
function wrapAxiosError(err: AxiosError): ApiClientError {
  // 타임아웃 (클라이언트 측 또는 서버 504)
  if (err.code === 'ECONNABORTED' || err.response?.status === 504) {
    return new ApiClientError('HE_INFERENCE_TIMEOUT', err.message);
  }

  // 요청 크기 초과
  if (err.response?.status === 413) {
    return new ApiClientError('PAYLOAD_TOO_LARGE', 'Payload Too Large');
  }

  // 서버 반환 표준 에러 body 파싱
  const body = err.response?.data as ApiError | undefined;
  if (body?.error?.code) {
    return new ApiClientError(toApiErrorCode(body.error.code), body.error.message);
  }

  // 네트워크 단절 (응답 없음)
  if (!err.response) {
    return new ApiClientError('NETWORK_ERROR', err.message);
  }

  return new ApiClientError('UNKNOWN_ERROR', err.message);
}

// ── API 함수 ──────────────────────────────────────────────────────────────────

/**
 * POST /analyze
 * 암호문 + EvalKeys를 전송하여 HE 추론 결과 암호문을 수신한다.
 *
 * @throws ApiClientError — 모든 API/네트워크 오류
 */
export async function analyzeHealth(request: AnalyzeRequest): Promise<AnalyzeResponse> {
  try {
    const { data } = await apiClient.post<AnalyzeResponse>('/analyze', request);
    return data;
  } catch (err) {
    if (err instanceof AxiosError) throw wrapAxiosError(err);
    throw err;
  }
}

/**
 * GET /health
 * 서버 상태 및 HE 모듈 준비 여부를 확인한다.
 */
export async function checkServerHealth(): Promise<{ ok: boolean; heModuleReady: boolean }> {
  try {
    const { data } = await apiClient.get<{ status: string; heModuleReady: boolean }>('/health');
    return { ok: data.status === 'ok', heModuleReady: data.heModuleReady };
  } catch {
    return { ok: false, heModuleReady: false };
  }
}
