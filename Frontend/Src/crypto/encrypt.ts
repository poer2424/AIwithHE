/**
 * crypto/encrypt.ts
 *
 * 인바디 평문 데이터 → CKKS 암호문 변환 모듈 (node-seal v7)
 *
 * 처리 순서 (System-Design.md § 3):
 *   1. Min-Max 정규화 → [0, 1] 범위
 *   2. FIELD_ORDER 순서로 Float64Array 벡터 구성
 *   3. 미사용 슬롯을 0으로 패딩 (총 polyModulusDegree/2 슬롯)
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
 */
export function normalizeInput(input: InbodyInput): Float64Array {
  const vec = FIELD_ORDER.map((field) => {
    const { min, max } = NORMALIZATION[field];
    return (input[field] - min) / (max - min);
  });

  // CKKS 슬롯 수 = polyModulusDegree / 2 = 4096
  // 사용 슬롯(0~7) 이후는 0으로 패딩 (System-Design.md § 3 CKKS 슬롯 배치)
  const slotCount = HE_PARAMS.polyModulusDegree / 2;
  const padded = new Float64Array(slotCount);
  vec.forEach((v, i) => { padded[i] = v; });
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
