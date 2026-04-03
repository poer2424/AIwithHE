import tenseal as ts
import time
import numpy as np

class HEBenchmark:
    def __init__(self):
        """
        [단계 1] 동형암호 환경(Context) 초기화
        - System-Design.md 4-2 파라미터 명세 100% 반영
        """
        self.context = ts.context(
            ts.SCHEME_TYPE.CKKS,
            poly_modulus_degree=8192,
            coeff_mod_bit_sizes=[60, 40, 40, 60]
        )
        self.context.global_scale = 2**40
        
        print("[*] 서버 전송용 연산키(RelinKeys, GaloisKeys) 생성 중...")
        self.context.generate_relin_keys()  # 곱셈 후 차수 유지를 위한 키
        self.context.generate_galois_keys() # 벡터 슬롯 회전을 위한 키

        """
        [단계 2] 전처리(Min-Max 정규화) 기준값 설정
        - System-Design.md 3-2 공통 데이터 모델 규약 반영
        - 순서: [키, 체중, 골격근량, 체지방량, 체지방률, BMI, 기초대사량, 체수분량]
        """
        self.mins = np.array([100.0, 20.0, 5.0, 1.0, 2.0, 10.0, 500, 10.0])
        self.maxs = np.array([250.0, 300.0, 80.0, 150.0, 60.0, 60.0, 5000, 80.0])

    def preprocess(self, raw_data):
        """입력된 평문 데이터를 0.0 ~ 1.0 사이로 정규화"""
        return (np.array(raw_data) - self.mins) / (self.maxs - self.mins)

    def run_benchmark(self, raw_data):
        """
        [단계 3] 성능 실측 (Latency 및 Payload Size)
        """
        print(f"\n{'='*20} 설계서 기반 실측 시작 {'='*20}")
        
        # 1. 정규화 적용
        norm_data = self.preprocess(raw_data)
        
        # 2. 암호화 소요 시간 및 암호문(Ciphertext) 용량 측정
        t0 = time.time()
        enc_v = ts.ckks_vector(self.context, norm_data.tolist())
        t_enc = (time.time() - t0) * 1000  # ms 변환
        enc_size = len(enc_v.serialize()) / 1024  # KB 변환
        
        # 3. 복호화 소요 시간 측정
        t0 = time.time()
        dec_v = enc_v.decrypt()
        t_dec = (time.time() - t0) * 1000  # ms 변환
        
        # 4. 서버 전송용 Payload 측정 (보안 정책 반영)
        # 중요: API 명세에 따라 SecretKey(비밀키)는 절대 직렬화에 포함하지 않음 (save_secret_key=False)
        server_context_bytes = self.context.serialize(
            save_public_key=True,
            save_secret_key=False,
            save_galois_keys=True,
            save_relin_keys=True
        )
        total_eval_keys_size = len(server_context_bytes) / (1024 * 1024)  # MB 변환
        
        # 결과 출력
        print(f"▶ 암호화 속도: {t_enc:.2f} ms")
        print(f"▶ 복호화 속도: {t_dec:.2f} ms")
        print(f"▶ 암호문 용량: {enc_size:.2f} KB")
        print(f"▶ 총 EvalKeys(Relin+Galois) API 전송량: {total_eval_keys_size:.2f} MB")
        print(f"{'='*55}\n")

if __name__ == "__main__":
    # 테스트용 샘플 데이터 
    # [195cm, 97kg, 골격근 45kg, 체지방 18kg, 체지방률 18.5%, BMI 25.5, 대사량 2100, 수분 55L]
    my_data = [195.0, 97.0, 45.0, 18.0, 18.5, 25.5, 2100, 55.0]
    
    tester = HEBenchmark()
    tester.run_benchmark(my_data)