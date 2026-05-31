/**
 * E2E 드라이버 — 프론트엔드 crypto(node-seal)를 Node.js에서 재현해
 * 실제 프로덕션 경로(브라우저 crypto → 백엔드 → HE 서버 → 복호화)를 검증한다.
 *
 * 흐름: keygen → 임의 인바디 입력 정규화·암호화 → POST /api/v1/analyze
 *       → 결과 암호문 복호화 → 5개 위험도 출력 → 평문 추론과 비교
 *
 * 실행: node Tests/e2e/e2e_driver.mjs [backendBaseUrl]
 *   (Frontend/node_modules 의 node-seal 사용)
 */
import SEALLib from '../../Frontend/node_modules/node-seal/dist/index_throws.js';

const BACKEND = process.argv[2] || 'http://localhost:8077/api/v1';

const HE = { polyModulusDegree: 16384, coeffModulusBits: [60, 40, 40, 40, 60], scale: 2 ** 40 };
const FIELD_ORDER = ['height','weight','skeletalMuscleMass','bodyFatMass','bodyFatPercentage','bmi','basalMetabolicRate','totalBodyWater'];
const NORM = {
  height:{min:100,max:250}, weight:{min:20,max:300}, skeletalMuscleMass:{min:5,max:80},
  bodyFatMass:{min:1,max:150}, bodyFatPercentage:{min:2,max:60}, bmi:{min:10,max:60},
  basalMetabolicRate:{min:500,max:5000}, totalBodyWater:{min:10,max:80},
};
const RESULT_FIELDS = ['obesityRisk','muscleLoss','metabolicRisk','hydrationRisk','overallScore'];

// 임의 인바디 입력 (한국 성인 남성 예시)
const INPUT = { height:178, weight:82, skeletalMuscleMass:35, bodyFatMass:18,
                bodyFatPercentage:22, bmi:25.9, basalMetabolicRate:1700, totalBodyWater:42 };

function normalize(input) {
  return FIELD_ORDER.map(f => (input[f] - NORM[f].min) / (NORM[f].max - NORM[f].min));
}

async function main() {
  console.log('=== E2E 드라이버 (node-seal 프론트 crypto 재현) ===');
  console.log('백엔드:', BACKEND);
  const seal = await SEALLib();

  // 1. 컨텍스트 + 키 생성 (프론트 seal.ts/keygen.ts 재현)
  const parms = new seal.EncryptionParameters(seal.SchemeType.ckks);
  parms.setPolyModulusDegree(HE.polyModulusDegree);
  parms.setCoeffModulus(seal.CoeffModulus.Create(HE.polyModulusDegree, Int32Array.from(HE.coeffModulusBits)));
  const context = new seal.SEALContext(parms, true, seal.SecLevelType.tc128);
  if (!context.keyContextData().qualifiers().parametersSet()) throw new Error('CKKS 파라미터 설정 실패');

  const keyGenerator = new seal.KeyGenerator(context);
  const secretKey = keyGenerator.secretKey();
  const publicKey = keyGenerator.createPublicKey();
  const relinKeys = keyGenerator.createRelinKeys();
  const galoisKeys = keyGenerator.createGaloisKeys();
  console.log('[1] 키 생성 완료 (SK는 클라이언트 보관)');

  // 2. 정규화 + 암호화 (encrypt.ts 재현, 슬롯 0~7 + 0 패딩)
  const encoder = new seal.CKKSEncoder(context);
  const encryptor = new seal.Encryptor(context, publicKey);
  const slotCount = HE.polyModulusDegree / 2;
  const vec = new Float64Array(slotCount);
  normalize(INPUT).forEach((v, i) => { vec[i] = v; });
  const plain = new seal.Plaintext();
  encoder.encode(vec, HE.scale, plain);
  const cipher = new seal.Ciphertext();
  encryptor.encrypt(plain, cipher);
  const ciphertextB64 = cipher.saveToBase64(seal.ComprModeType.zstd);
  const relinB64 = relinKeys.saveToBase64(seal.ComprModeType.zstd);
  const galoisB64 = galoisKeys.saveToBase64(seal.ComprModeType.zstd);
  console.log(`[2] 암호화 완료 (ciphertext ${(ciphertextB64.length/1024).toFixed(1)}KB, relin ${(relinB64.length/1024/1024).toFixed(1)}MB, galois ${(galoisB64.length/1024/1024).toFixed(1)}MB)`);

  // 3. 백엔드 POST /analyze
  const reqBody = {
    ciphertext: ciphertextB64,
    evalKeys: { relinKeys: relinB64, galoisKeys: galoisB64 },
    heParams: { polyModulusDegree: HE.polyModulusDegree, coeffModulusBits: HE.coeffModulusBits, scale: HE.scale },
    metadata: { fieldOrder: FIELD_ORDER, clientVersion: '2.0.0' },
  };
  console.log('[3] POST /analyze ...');
  const t0 = Date.now();
  let resp, text;
  try {
    resp = await fetch(`${BACKEND}/analyze`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(reqBody),
    });
    text = await resp.text();
  } catch (e) {
    console.error('  ✗ 네트워크 오류:', e.message); process.exit(2);
  }
  const dt = Date.now() - t0;
  console.log(`    HTTP ${resp.status} (${dt}ms)`);
  if (!resp.ok) { console.error('  ✗ 백엔드 응답 실패:', text.slice(0, 300)); process.exit(3); }
  const result = JSON.parse(text);
  console.log(`    resultFieldOrder: ${JSON.stringify(result.resultFieldOrder)}`);
  console.log(`    remainingLevel: ${result.heContext?.remainingLevel}`);

  // 4. 결과 복호화 (decrypt.ts 재현 — [4byte len][cipher]*5 패킹)
  console.log('[4] 결과 복호화 ...');
  const decryptor = new seal.Decryptor(context, secretKey);
  const rawBytes = Buffer.from(result.resultCiphertext, 'base64');
  const chunks = [];
  let off = 0;
  while (off + 4 <= rawBytes.length && chunks.length < 5) {
    const len = rawBytes.readUInt32BE(off); off += 4;
    if (len <= 0 || off + len > rawBytes.length) break;
    chunks.push(rawBytes.subarray(off, off + len)); off += len;
  }
  console.log(`    파싱된 청크: ${chunks.length}/5`);
  const heScores = [];
  for (const ch of chunks) {
    try {
      const c = new seal.Ciphertext();
      c.loadFromBase64(context, ch.toString('base64'));
      const p = new seal.Plaintext();
      decryptor.decrypt(c, p);
      const decoded = encoder.decodeFloat64(p);
      heScores.push(decoded[0]);
    } catch (e) {
      heScores.push(`복호화실패:${e.message?.slice(0,40)}`);
    }
  }

  // 5. 평문 추론 비교 (NumPy 모델 = he_core 와 동일 W1→x²→dot)
  console.log('\n=== 결과 ===');
  RESULT_FIELDS.forEach((f, i) => {
    const v = heScores[i];
    const disp = typeof v === 'number' ? Math.max(0, Math.min(1, v)).toFixed(4) + (Math.abs(v) > 5 ? `  (raw ${v.toExponential(2)} — garbage?)` : '') : v;
    console.log(`  ${f.padEnd(16)} ${disp}`);
  });
  console.log('\n(평문 대비 정확도는 별도 plaintext 추론과 비교 필요 — 우선 E2E 경로 동작 여부 확인)');
}

main().catch(e => { console.error('E2E 실패:', e); process.exit(1); });
