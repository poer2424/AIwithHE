/**
 * TenSEAL context_from() 직렬화 blob 조립 (TenSEAL 0.3.x 실측 형식).
 * node-seal 키(none) + reference 헤더(TenSEAL 동일 파라미터) 결합.
 */

import type { HEKeySet } from './keygen';
import { HE_PARAMS } from './heParams';

const REFERENCE_HEADER_URL = '/poc/reference_header.bin';

const AUTO_FLAGS = 7;

function encodeVarint(value: number): Uint8Array {
  const out: number[] = [];
  let v = value >>> 0;
  while (v > 0x7f) {
    out.push(0x80 | (v & 0x7f));
    v >>>= 7;
  }
  out.push(v & 0x7f);
  return Uint8Array.from(out);
}

function pbBytes(fieldNum: number, payload: Uint8Array): Uint8Array {
  const tag = encodeVarint((fieldNum << 3) | 2);
  const len = encodeVarint(payload.length);
  const out = new Uint8Array(tag.length + len.length + payload.length);
  out.set(tag, 0);
  out.set(len, tag.length);
  out.set(payload, tag.length + len.length);
  return out;
}

function pbUint32(fieldNum: number, value: number): Uint8Array {
  const tag = encodeVarint((fieldNum << 3) | 0);
  const body = encodeVarint(value);
  const out = new Uint8Array(tag.length + body.length);
  out.set(tag, 0);
  out.set(body, tag.length);
  return out;
}

function pbDouble(fieldNum: number, value: number): Uint8Array {
  const tag = encodeVarint((fieldNum << 3) | 1);
  const buf = new ArrayBuffer(8);
  new DataView(buf).setFloat64(0, value, true);
  const body = new Uint8Array(buf);
  const out = new Uint8Array(tag.length + body.length);
  out.set(tag, 0);
  out.set(body, tag.length);
  return out;
}

function concat(...parts: Uint8Array[]): Uint8Array {
  const n = parts.reduce((a, p) => a + p.length, 0);
  const out = new Uint8Array(n);
  let o = 0;
  for (const p of parts) {
    out.set(p, o);
    o += p.length;
  }
  return out;
}

function saveNone(seal: HEKeySet['seal'], obj: { saveToArray(mode: unknown): unknown }): Uint8Array {
  const arr = obj.saveToArray(seal.ComprModeType.none) as Uint8Array | number[];
  return arr instanceof Uint8Array ? arr : Uint8Array.from(arr);
}

function uint8ToBase64(bytes: Uint8Array): string {
  let binary = '';
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
}

async function loadReferenceHeader(): Promise<Uint8Array> {
  const res = await fetch(REFERENCE_HEADER_URL);
  if (!res.ok) {
    throw new Error(
      'reference_header.bin 없음: AI-HE/HE-Inference/scripts/export_reference_header.py 실행 후 ' +
      'Frontend/public/poc/reference_header.bin 생성 필요.',
    );
  }
  return new Uint8Array(await res.arrayBuffer());
}

/** 클라이언트 TenSEAL context blob (Base64) — HE 서버 context_from용 */
export async function buildTenSEALContextBlobBase64(keySet: HEKeySet): Promise<string> {
  const header = await loadReferenceHeader();
  const pk = saveNone(keySet.seal, keySet.publicKey);
  const rk = saveNone(keySet.seal, keySet.relinKeys);
  const gk = saveNone(keySet.seal, keySet.galoisKeys);
  const inner = concat(
    pbBytes(1, pk),
    pbUint32(2, AUTO_FLAGS),
    pbDouble(3, HE_PARAMS.scale),
    pbBytes(4, rk),
    pbBytes(5, gk),
  );
  const blob = concat(pbBytes(1, header), pbBytes(2, inner));
  return uint8ToBase64(blob);
}
