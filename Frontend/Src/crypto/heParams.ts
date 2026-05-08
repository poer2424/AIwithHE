/**
 * crypto/heParams.ts
 *
 * CKKS 동형암호 파라미터 상수 (System-Design.md § 4 기준)
 * - 프론트엔드/백엔드/AI 팀이 동일한 파라미터를 사용해야 함
 * - 파라미터 변경 시 System-Design.md 업데이트 후 팀 합의 필요
 */

export const HE_PARAMS = {
  polyModulusDegree: 16384,
  coeffModulusBits: [60, 40, 40, 40, 60] as readonly number[],
  scale: 2 ** 40,          // ≈ 1.1 × 10¹²  (소수점 ~12자리 정밀도)
  securityLevel: 128,
} as const;

export const CLIENT_VERSION = '2.0.0';
