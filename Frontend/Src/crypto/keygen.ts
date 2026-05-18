/**
 * crypto/keygen.ts
 *
 * CKKS 키 생성 모듈 (node-seal v7)
 *
 * 키 관리 정책 (System-Design.md § 4):
 *   - SecretKey(SK): 브라우저 메모리에만 보관, 절대 서버로 전송하지 않음
 *   - PublicKey(PK): 암호화 전용, 클라이언트 내부에서만 사용
 *   - RelinKeys: 곱셈 후 암호문 차수 축소용 → 서버로 전송
 *   - GaloisKeys: 슬롯 회전 연산용 → 서버로 전송
 *   - 매 분석마다 새 키 쌍 생성, 재사용 금지
 */

import type { SecretKey, PublicKey, RelinKeys, GaloisKeys } from 'node-seal';
import { initSeal, type SealLib, type SealContext } from './seal';
export { HE_PARAMS } from './heParams';

export interface HEKeySet {
  secretKey: SecretKey;
  publicKey: PublicKey;
  relinKeys: RelinKeys;
  galoisKeys: GaloisKeys;
  /** 복호화에 재사용하기 위해 컨텍스트를 함께 보관 */
  seal: SealLib;
  context: SealContext;
}

export interface SerializedEvalKeys {
  publicKey: string;   // Base64 (zstd 압축) — 공개 키, SK 역산 불가
  relinKeys: string;   // Base64 (zstd 압축)
  galoisKeys: string;  // Base64 (zstd 압축)
}

/**
 * CKKS 키 쌍을 생성하여 반환한다.
 *
 * SK는 반환된 HEKeySet 안에서만 유지해야 하며
 * localStorage / sessionStorage / Cookie에 저장하거나 서버로 전송해서는 안 된다.
 */
export async function generateKeys(): Promise<HEKeySet> {
  const { seal, context } = await initSeal();

  const keyGen = new seal.KeyGenerator(context);

  return {
    secretKey:  keyGen.secretKey(),
    publicKey:  keyGen.createPublicKey(),
    relinKeys:  keyGen.createRelinKeys(),
    galoisKeys: keyGen.createGaloisKeys(),
    seal,
    context,
  };
}

/**
 * EvalKeys(RelinKeys + GaloisKeys)를 zstd 압축 Base64 문자열로 직렬화한다.
 * 서버 전송 전용이며 SK는 절대 포함하지 않는다.
 */
export function serializeEvalKeys(keySet: HEKeySet): SerializedEvalKeys {
  const comprMode = keySet.seal.ComprModeType.zstd;
  return {
    publicKey:  keySet.publicKey.saveToBase64(comprMode),
    relinKeys:  keySet.relinKeys.saveToBase64(comprMode),
    galoisKeys: keySet.galoisKeys.saveToBase64(comprMode),
  };
}
