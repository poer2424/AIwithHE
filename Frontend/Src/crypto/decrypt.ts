/**
 * crypto/decrypt.ts
 *
 * 서버 응답 암호문 → 건강 위험도 점수 복호화 모듈
 *
 * 처리 순서:
 *   1. Base64 역직렬화 → CKKS 암호문 복원
 *   2. SecretKey로 복호화
 *   3. RESULT_FIELD_ORDER 순서로 슬롯 값 추출
 *   4. AnalysisResult 객체로 반환
 *
 * TODO (5주차): SEAL.js WASM 로드 후 실제 구현
 */

import { RESULT_FIELD_ORDER } from '../types/inbody';
import type { AnalysisResult } from '../types/inbody';
import type { HEKeySet } from './keygen';

export interface DecryptInput {
  resultCiphertext: string;  // Base64 직렬화된 결과 암호문
  remainingLevel: number;    // 남은 모듈러스 레벨 (복호화 가능 여부 확인)
}

/**
 * 서버 응답 암호문을 SK로 복호화하여 AnalysisResult 반환
 *
 * TODO (5주차): 실제 구현
 */
export async function decryptResult(
  _encrypted: DecryptInput,
  _keySet: HEKeySet,
): Promise<AnalysisResult> {
  throw new Error('decryptResult: 미구현 (5주차 예정)');
}

/**
 * 복호화 결과 슬롯 배열을 AnalysisResult 객체로 매핑
 * (실제 SEAL 복호화 후 내부적으로 사용)
 */
export function mapSlotsToResult(slots: number[]): AnalysisResult {
  const result = {} as AnalysisResult;
  RESULT_FIELD_ORDER.forEach((field, i) => {
    result[field] = Math.max(0, Math.min(1, slots[i] ?? 0));
  });
  return result;
}
