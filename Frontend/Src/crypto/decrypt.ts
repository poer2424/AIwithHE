/**
 * crypto/decrypt.ts
 *
 * 서버 응답 암호문 → 건강 위험도 점수 복호화 모듈 (node-seal v7)
 *
 * 처리 순서 (System-Design.md § 2):
 *   1. remainingLevel 검증 (복호화 가능 여부 확인)
 *   2. Base64 역직렬화 → SEAL Ciphertext 복원
 *   3. SecretKey로 복호화
 *   4. CKKSEncoder로 Float64 디코딩
 *   5. RESULT_FIELD_ORDER 순서로 슬롯 값 추출
 *   6. AnalysisResult 객체 반환
 */

import { RESULT_FIELD_ORDER } from '../types/inbody';
import type { AnalysisResult } from '../types/inbody';
import type { HEKeySet } from './keygen';

export interface DecryptInput {
  resultCiphertext: string;  // zstd 압축 Base64 직렬화된 결과 암호문
  remainingLevel: number;    // 남은 모듈러스 레벨 (0이면 복호화 불가)
}

/**
 * 서버 응답 암호문을 SK로 복호화하여 AnalysisResult를 반환한다.
 *
 * @throws remainingLevel이 0이면 `'DECRYPT_LEVEL_EXHAUSTED'` 에러 발생
 */
export function decryptResult(
  encrypted: DecryptInput,
  keySet: HEKeySet,
): AnalysisResult {
  if (encrypted.remainingLevel < 1) {
    throw new Error(
      'DECRYPT_LEVEL_EXHAUSTED: 남은 모듈러스 레벨이 부족하여 복호화할 수 없습니다. ' +
      `(remainingLevel=${encrypted.remainingLevel})`,
    );
  }

  const { seal, context } = keySet;

  // Base64 → SEAL Ciphertext 복원
  const resultCipher = new seal.Ciphertext();
  resultCipher.loadFromBase64(context, encrypted.resultCiphertext);

  // SecretKey로 복호화
  const decryptor  = new seal.Decryptor(context, keySet.secretKey);
  const plainText  = new seal.Plaintext();
  decryptor.decrypt(resultCipher, plainText);

  // Float64 디코딩 (전체 슬롯 반환 — 필요한 슬롯만 추출)
  const encoder  = new seal.CKKSEncoder(context);
  const decoded  = encoder.decodeFloat64(plainText) as Float64Array;
  const slots    = Array.from(decoded);

  // WASM 메모리 해제
  decryptor.delete();
  encoder.delete();
  resultCipher.delete();
  plainText.delete();

  return mapSlotsToResult(slots);
}

/**
 * 복호화된 슬롯 배열을 AnalysisResult 객체로 매핑한다.
 * 값은 [0, 1] 범위로 클리핑한다 (CKKS 부동소수점 오차 방어).
 */
export function mapSlotsToResult(slots: number[]): AnalysisResult {
  const result = {} as AnalysisResult;
  RESULT_FIELD_ORDER.forEach((field, i) => {
    result[field] = Math.max(0, Math.min(1, slots[i] ?? 0));
  });
  return result;
}
