/**
 * Tests/api.test.ts
 *
 * API 서비스 레이어 단위 테스트
 * - ApiClientError 클래스 동작 검증
 * - 에러 코드 → 사용자 메시지 매핑 검증
 */

import { describe, it, expect } from 'vitest';
import { ApiClientError, ERROR_MESSAGES, type ApiErrorCode } from '../Src/services/api';

// ── ApiClientError ─────────────────────────────────────────────────────────────

describe('ApiClientError', () => {

  it('코드와 메시지를 올바르게 저장해야 한다', () => {
    const err = new ApiClientError('HE_INFERENCE_TIMEOUT', '추론 시간 초과');
    expect(err.code).toBe('HE_INFERENCE_TIMEOUT');
    expect(err.message).toBe('추론 시간 초과');
    expect(err.name).toBe('ApiClientError');
  });

  it('Error 클래스를 상속해야 한다', () => {
    const err = new ApiClientError('NETWORK_ERROR', '네트워크 오류');
    expect(err).toBeInstanceOf(Error);
  });

  it('userMessage는 ERROR_MESSAGES에서 가져와야 한다', () => {
    const err = new ApiClientError('HE_INFERENCE_TIMEOUT', 'raw message');
    expect(err.userMessage).toBe(ERROR_MESSAGES.HE_INFERENCE_TIMEOUT);
  });

  it('알 수 없는 코드에 대해서는 UNKNOWN_ERROR 메시지를 반환해야 한다', () => {
    const err = new ApiClientError('UNKNOWN_ERROR', 'unknown');
    expect(err.userMessage).toBe(ERROR_MESSAGES.UNKNOWN_ERROR);
  });
});

// ── ERROR_MESSAGES ─────────────────────────────────────────────────────────────

describe('ERROR_MESSAGES', () => {

  const expectedCodes: ApiErrorCode[] = [
    'INVALID_CIPHERTEXT',
    'INVALID_HE_PARAMS',
    'MISSING_EVAL_KEYS',
    'FIELD_ORDER_MISMATCH',
    'PAYLOAD_TOO_LARGE',
    'HE_INFERENCE_FAILED',
    'HE_INFERENCE_TIMEOUT',
    'NETWORK_ERROR',
    'DECRYPT_LEVEL_EXHAUSTED',
    'UNKNOWN_ERROR',
  ];

  it('모든 표준 에러 코드에 메시지가 정의되어 있어야 한다', () => {
    expectedCodes.forEach((code) => {
      expect(ERROR_MESSAGES[code]).toBeTruthy();
      expect(typeof ERROR_MESSAGES[code]).toBe('string');
    });
  });

  it('모든 메시지는 비어 있지 않아야 한다', () => {
    Object.values(ERROR_MESSAGES).forEach((msg) => {
      expect(msg.length).toBeGreaterThan(0);
    });
  });
});
