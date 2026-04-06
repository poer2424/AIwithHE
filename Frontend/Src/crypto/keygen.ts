/**
 * crypto/keygen.ts
 *
 * CKKS 키 생성 모듈
 * - SecretKey(SK): 브라우저 메모리에만 보관, 절대 서버로 전송하지 않음
 * - PublicKey(PK): 암호화 전용, 클라이언트 내부에서만 사용
 * - RelinKeys: 곱셈 후 암호문 차수 축소용, 서버로 전송
 * - GaloisKeys: 슬롯 회전 연산용, 서버로 전송
 *
 * TODO (4주차): SEAL.js WASM 로드 후 실제 키 생성 구현
 * 참고: https://github.com/morfix-io/node-seal
 */

// HE 파라미터 (System-Design.md § 4 기준)
export const HE_PARAMS = {
  polyModulusDegree: 8192,
  coeffModulusBits: [60, 40, 40, 60],
  scale: Math.pow(2, 40),  // 2^40
  securityLevel: 128,
} as const;

export interface HEKeySet {
  secretKey: unknown;   // SEAL SecretKey 객체 (타입은 SEAL 로드 후 확정)
  publicKey: unknown;
  relinKeys: unknown;
  galoisKeys: unknown;
}

export interface SerializedEvalKeys {
  relinKeys: string;   // Base64
  galoisKeys: string;  // Base64
}

/**
 * CKKS 키 쌍 생성
 * @returns HEKeySet — SK는 반환 후 메모리에서만 보관할 것
 *
 * TODO (4주차): 실제 구현
 */
export async function generateKeys(): Promise<HEKeySet> {
  // SEAL WASM 초기화 및 키 생성 로직이 여기에 들어옴
  throw new Error('generateKeys: 미구현 (4주차 예정)');
}

/**
 * EvalKeys(RelinKeys + GaloisKeys)를 Base64로 직렬화하여 반환
 * 서버 전송용
 *
 * TODO (4주차): 실제 구현
 */
export async function serializeEvalKeys(_keySet: HEKeySet): Promise<SerializedEvalKeys> {
  throw new Error('serializeEvalKeys: 미구현 (4주차 예정)');
}
