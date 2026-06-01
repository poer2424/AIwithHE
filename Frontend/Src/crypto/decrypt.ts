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
  resultCiphertext: string;  // Base64 직렬화된 결과 암호문(legacy 단일 또는 v2 패킹)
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

  // v2.0: [4-byte length][cipher bytes] * 5 패킹 우선 파싱 시도.
  // 실패 시 legacy(단일 암호문 Base64)로 자동 fallback.
  const packedChunks = tryParseLengthPrefixedPayload(encrypted.resultCiphertext, RESULT_FIELD_ORDER.length);
  if (packedChunks) {
    return decryptPackedCiphertexts(packedChunks, keySet);
  }

  return decryptSingleCiphertext(encrypted.resultCiphertext, keySet);
}

function decryptSingleCiphertext(resultCiphertext: string, keySet: HEKeySet): AnalysisResult {
  const { seal, context } = keySet;

  const resultCipher = new seal.Ciphertext();
  try {
    const raw = base64ToBytes(resultCiphertext);
    resultCipher.loadFromArray(context, raw);
  } catch {
    resultCipher.loadFromBase64(context, resultCiphertext);
  }

  const decryptor = new seal.Decryptor(context, keySet.secretKey);
  const plainText = new seal.Plaintext();
  decryptor.decrypt(resultCipher, plainText);

  const encoder = new seal.CKKSEncoder(context);
  const decoded = encoder.decodeFloat64(plainText) as Float64Array;
  const slots = Array.from(decoded);

  decryptor.delete();
  encoder.delete();
  resultCipher.delete();
  plainText.delete();

  return mapSlotsToResult(slots);
}

function decryptPackedCiphertexts(cipherChunks: string[], keySet: HEKeySet): AnalysisResult {
  const { seal, context } = keySet;
  const decryptor = new seal.Decryptor(context, keySet.secretKey);
  const encoder = new seal.CKKSEncoder(context);

  const outputs: number[] = [];
  for (const chunkBase64 of cipherChunks) {
    const cipher = new seal.Ciphertext();
    const plain = new seal.Plaintext();
    try {
      const rawChunk = base64ToBytes(chunkBase64);
      try {
        cipher.loadFromArray(context, rawChunk);
      } catch {
        cipher.loadFromBase64(context, chunkBase64);
      }
      decryptor.decrypt(cipher, plain);
      const decoded = encoder.decodeFloat64(plain) as Float64Array;
      outputs.push(decoded[0] ?? 0);
    } catch {
      throw new Error(
        'INCOMPATIBLE_RESULT_CIPHERTEXT: 서버 결과 암호문 포맷을 현재 클라이언트(node-seal)가 해석할 수 없습니다.',
      );
    } finally {
      cipher.delete();
      plain.delete();
    }
  }

  decryptor.delete();
  encoder.delete();

  return mapSlotsToResult(outputs);
}

function tryParseLengthPrefixedPayload(base64Payload: string, expectedCount: number): string[] | null {
  let bytes: Uint8Array;
  try {
    bytes = base64ToBytes(base64Payload);
  } catch {
    return null;
  }

  let offset = 0;
  const parts: string[] = [];

  while (offset + 4 <= bytes.length && parts.length < expectedCount) {
    const length = readUint32BE(bytes, offset);
    offset += 4;

    if (length <= 0 || offset + length > bytes.length) {
      return null;
    }

    const chunk = bytes.slice(offset, offset + length);
    offset += length;
    parts.push(bytesToBase64(chunk));
  }

  if (parts.length !== expectedCount || offset !== bytes.length) {
    return null;
  }

  return parts;
}

function readUint32BE(bytes: Uint8Array, offset: number): number {
  return ((bytes[offset] << 24) | (bytes[offset + 1] << 16) | (bytes[offset + 2] << 8) | bytes[offset + 3]) >>> 0;
}

function base64ToBytes(base64: string): Uint8Array {
  const normalized = base64.replace(/\s+/g, '');
  const binary = atob(normalized);
  const output = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    output[i] = binary.charCodeAt(i);
  }
  return output;
}

function bytesToBase64(bytes: Uint8Array): string {
  let binary = '';
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
}

/**
 * 복호화된 슬롯 배열을 AnalysisResult 객체로 매핑한다.
 * 값은 [0, 1] 범위로 클리핑한다 (CKKS 부동소수점 오차 방어).
 *
 * overallScore: 학습 타깃은 NHANES `health_risk_score` 정규화(값↑ = 위험↑).
 * System-Design·UI는 종합 건강 점수(값↑ = 양호)이므로, 슬롯에 들어온 위험 스코어만 `1 - x` 로 변환한다.
 * 슬롯이 비어 있으면(undefined) 보정하지 않고 0으로 둔다(불완전 복호화).
 */
export function mapSlotsToResult(slots: number[]): AnalysisResult {
  const result = {} as AnalysisResult;
  RESULT_FIELD_ORDER.forEach((field, i) => {
    const raw = slots[i];
    const hasSlot = raw !== undefined && raw !== null && !Number.isNaN(Number(raw));
    let v = hasSlot ? Math.max(0, Math.min(1, Number(raw))) : 0;
    if (field === 'overallScore' && hasSlot) {
      v = 1 - v;
    }
    result[field] = v;
  });
  return result;
}
