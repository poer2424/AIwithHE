import tenseal as ts
import time
import numpy as np

class HEBenchmarkV2:
    def __init__(self):
        """
        [단계 1] 동형암호 환경(Context) 초기화 (v2.0 규격 반영)
        - 다항식 차수(N): 16384 (128-bit 보안 표준 충족)
        - 모듈러스 체인: [60, 40, 40, 40, 60] (연산 깊이 확장)
        """
        self.context = ts.context(
            ts.SCHEME_TYPE.CKKS,
            poly_modulus_degree=16384,
            coeff_mod_bit_sizes=[60, 40, 40, 40, 60]
        )
        self.context.global_scale = 2**40
        
        print("[*] 서버 전송용 연산키(RelinKeys, GaloisKeys) 생성 중... (N=16384로 인해 수 초 소요)")
        self.context.generate_relin_keys()  
        self.context.generate_galois_keys() 

        # [단계 2] 전처리(Min-Max 정규화) 기준값 설정
        self.mins = np.array([100.0, 20.0, 5.0, 1.0, 2.0, 10.0, 500, 10.0])
        self.maxs = np.array([250.0, 300.0, 80.0, 150.0, 60.0, 60.0, 5000, 80.0])

    def preprocess(self, raw_data):
        return (np.array(raw_data) - self.mins) / (self.maxs - self.mins)

    def run_benchmark(self, raw_data):
        print(f"\n{'='*20} v2.0 설계서 기반 실측 시작 {'='*20}")
        
        norm_data = self.preprocess(raw_data)
        
        # 1. 암호화 소요 시간 및 암호문 단일 용량 측정 (프론트엔드 -> 서버)
        t0 = time.perf_counter()
        enc_v = ts.ckks_vector(self.context, norm_data.tolist())
        t_enc = (time.perf_counter() - t0) * 1000  
        
        enc_bytes = enc_v.serialize()
        enc_size = len(enc_bytes) / 1024  
        
        # 2. 복호화 소요 시간 측정 (v2.0 Bypass 규격: 5번 독립 복호화 시뮬레이션)
        # 서버에서 5개의 결과 암호문이 왔다고 가정
        mock_outputs = [ts.ckks_vector_from(self.context, enc_bytes) for _ in range(5)]
        
        t0 = time.perf_counter()
        for enc_out in mock_outputs:
            _ = enc_out.decrypt()
        t_dec = (time.perf_counter() - t0) * 1000  
        
        # 3. 서버 전송용 Payload 측정 (EvalKeys)
        server_context_bytes = self.context.serialize(
            save_public_key=True,
            save_secret_key=False,
            save_galois_keys=True,
            save_relin_keys=True
        )
        total_eval_keys_size = len(server_context_bytes) / (1024 * 1024)  
        
        # 결과 출력
        print(f"▶ 입력 암호화(Enc) 속도: {t_enc:.2f} ms")
        print(f"▶ 출력 복호화(Dec 5회 총합) 속도: {t_dec:.2f} ms")
        print(f"▶ 단일 암호문 용량: {enc_size:.2f} KB")
        print(f"▶ 총 EvalKeys(Relin+Galois) 전송량: {total_eval_keys_size:.2f} MB")
        print(f"{'='*60}\n")

if __name__ == "__main__":
    # 사용자 신체 지표 기준
    my_data = [195.0, 97.5, 45.0, 18.0, 18.5, 25.5, 2100, 55.0]
    tester = HEBenchmarkV2()
    tester.run_benchmark(my_data)