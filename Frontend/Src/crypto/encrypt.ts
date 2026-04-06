/**
 * crypto/encrypt.ts
 *
 * 인바디 평문 데이터 → CKKS 암호문 변환 모듈
 *
 * 처리 순서:
 *   1. 입력값 Min-Max 정규화 → [0, 1] 범위
 *   2. FIELD_ORDER 순서로 벡터 구성
 *   3. CKKS 인코더로 plaintext 변환
 *   4. PublicKey로 암호화
 *   5. Base64 직렬화하여 반환
 *
 * TODO (4주차): SEAL.js WASM 로드 후 실제 구현
 */

import { FIELD_ORDER, NORMALIZATION } from '../types/inbody';
import type { InbodyInput } from '../types/inbody';
import type { HEKeySet } from './keygen';

export interface EncryptResult {
  ciphertext: string;  // Base64 직렬화된 CKKS 암호문
}

/**
 * 입력값을 Min-Max 정규화하여 [0,1] 범위의 벡터로 변환
 * (암호화 전 전처리 — AI팀 학습 시 동일한 min/max 사용 필수)
 */
export function normalizeInput(input: InbodyInput): number[] {
  return FIELD_ORDER.map((field) => {
    const { min, max } = NORMALIZATION[field];
    return (input[field] - min) / (max - min);
  });
}

/**
 * 정규화된 벡터를 CKKS로 암호화하여 Base64 반환
 *
 * TODO (4주차): 실제 구현
 */
export async function encryptInput(
  _input: InbodyInput,
  _keySet: HEKeySet,
): Promise<EncryptResult> {
  throw new Error('encryptInput: 미구현 (4주차 예정)');
}
