/**
 * crypto/seal.ts
 *
 * node-seal v7 WASM 모듈 싱글톤 초기화 및 SEAL 컨텍스트 관리
 *
 * - 최초 호출 시 WASM 로드 + CKKS 컨텍스트 생성
 * - 이후 호출은 캐싱된 인스턴스를 반환 (세션당 1회 초기화)
 */

import initialize, { type MainModule, type SEALContext as NodeSealContext } from 'node-seal';
import { HE_PARAMS } from './heParams';

export type SealLib = MainModule;
export type SealContext = NodeSealContext;

// 세션 내 싱글톤
let _seal: SealLib | null = null;
let _context: SealContext | null = null;

/**
 * SEAL WASM 모듈 및 CKKS 컨텍스트를 초기화하여 반환.
 * 최초 호출 시에만 실제 초기화를 수행하고 이후에는 캐시를 반환한다.
 */
export async function initSeal(): Promise<{ seal: SealLib; context: SealContext }> {
  if (_seal && _context) {
    return { seal: _seal, context: _context };
  }

  try {
    _seal = await initialize();
  } catch (e) {
    throw new Error(`SEAL WASM 모듈 로드 실패: ${String(e)}`);
  }

  // CKKS 암호화 파라미터 설정 (System-Design.md § 4)
  const parms = new _seal.EncryptionParameters(_seal.SchemeType.ckks);
  parms.setPolyModulusDegree(HE_PARAMS.polyModulusDegree);

  const coeffModulus = _seal.CoeffModulus.Create(
    HE_PARAMS.polyModulusDegree,
    Int32Array.from(HE_PARAMS.coeffModulusBits),
  );
  parms.setCoeffModulus(coeffModulus);

  // tc128 = 128비트 표준 보안 수준
  _context = new _seal.SEALContext(parms, true, _seal.SecLevelType.tc128);

  // 파라미터 유효성 확인
  const qualifiers = _context.keyContextData().qualifiers();
  if (!qualifiers.parametersSet()) {
    _seal = null;
    _context = null;
    throw new Error('SEAL 컨텍스트 초기화 실패: 파라미터가 유효하지 않습니다.');
  }

  return { seal: _seal, context: _context };
}

/** 싱글톤 상태를 초기화합니다 (테스트 또는 세션 리셋 시 사용). */
export function resetSeal(): void {
  _seal = null;
  _context = null;
}
