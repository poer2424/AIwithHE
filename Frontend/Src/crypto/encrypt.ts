/**
 * crypto/encrypt.ts
 *
 * 인바디 평문 데이터 → CKKS 암호문 변환 모듈 (node-seal v7)
 *
 * 처리 순서 (System-Design.md § 3):
 *   1. Min-Max 정규화 → [0, 1] 범위
 *   2. FIELD_ORDER 순서로 Float64Array 벡터 구성
 *   3. 8개 특성값을 polyModulusDegree/2 슬롯에 반복(tile) — TenSEAL matmul 호환 필수
 *   4. CKKSEncoder로 Plaintext 변환
 *   5. PublicKey로 암호화
 *   6. zstd 압축 후 Base64 직렬화
 */

import { FIELD_ORDER, NORMALIZATION } from '../types/inbody';
import type { InbodyInput } from '../types/inbody';
import type { HEKeySet } from './keygen';
import { HE_PARAMS } from './heParams';

export interface EncryptResult {
  ciphertext: string;  // zstd 압축 Base64 직렬화된 CKKS 암호문
}

/**
 * 입력값을 Min-Max 정규화하여 [0, 1] 범위의 Float64Array로 변환한다.
 * AI 팀 학습 시 동일한 min/max 사용 필수 (System-Design.md § 3).
 *
 * 슬롯 배치 방식: TILE (타일링)
 * TenSEAL의 matmul은 size=8 벡터를 n_slots=8192 암호문에서 처리할 때,
 * 회전 연산이 8192슬롯 전체를 순환한다. 0으로 패딩하면 회전이 패딩값을
 * 계산에 포함시켜 오답이 발생한다.
 * 대신 8-element 벡터를 8192슬롯에 반복(tile)하면 x[i] = x[i mod 8]이 되어
 * 회전 연산이 주기 8을 유지, TenSEAL matmul이 올바르게 동작한다.
 */
export function normalizeInput(input: InbodyInput): Float64Array {
  const vec = FIELD_ORDER.map((field) => {
    const { min, max } = NORMALIZATION[field];
    return (input[field] - min) / (max - min);
  });

  // CKKS 슬롯 수 = polyModulusDegree / 2 = 8192
  // 8개 특성값을 8192슬롯에 반복(tile)하여 TenSEAL matmul 호환성 확보
  const slotCount = HE_PARAMS.polyModulusDegree / 2;
  const padded = new Float64Array(slotCount);
  for (let i = 0; i < slotCount; i++) {
    padded[i] = vec[i % vec.length];
  }
  return padded;
}

/**
 * 정규화된 인바디 벡터를 CKKS로 암호화하여 Base64 암호문을 반환한다.
 */
export function encryptInput(
  input: InbodyInput,
  keySet: HEKeySet,
): EncryptResult {
  const { seal, context } = keySet;

  const normalizedVec = normalizeInput(input);

  // Plaintext → Ciphertext 변환
  const encoder  = new seal.CKKSEncoder(context);
  const plainText = new seal.Plaintext();
  encoder.encode(normalizedVec, HE_PARAMS.scale, plainText);

  const encryptor  = new seal.Encryptor(context, keySet.publicKey);
  const cipherText = new seal.Ciphertext();
  encryptor.encrypt(plainText, cipherText);

  const ciphertext = cipherText.saveToBase64(seal.ComprModeType.zstd);

  // WASM 메모리 해제
  encoder.delete();
  encryptor.delete();
  plainText.delete();
  cipherText.delete();

  return { ciphertext };
}
