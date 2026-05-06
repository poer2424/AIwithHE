import tenseal as ts
import numpy as np
import time

class HEOperatorV2:
    def __init__(self):
        # 동형암호(CKKS) 환경 설정 (v2.0 규격)
        self.context = ts.context(
            ts.SCHEME_TYPE.CKKS,
            poly_modulus_degree=16384,
            coeff_mod_bit_sizes=[60, 40, 40, 40, 60]
        )
        self.context.global_scale = 2**40
        self.context.auto_relin = True
        self.context.auto_rescale = True
        
        self.context.generate_relin_keys()
        self.context.generate_galois_keys()

        self.mins = np.array([100.0, 20.0, 5.0, 1.0, 2.0, 10.0, 500, 10.0])
        self.maxs = np.array([250.0, 300.0, 80.0, 150.0, 60.0, 60.0, 5000, 80.0])

    def encrypt_input(self, raw_data):
        norm_data = (np.array(raw_data) - self.mins) / (self.maxs - self.mins)
        return ts.ckks_vector(self.context, norm_data.tolist())

    def secure_inference_v2(self, enc_v, W1, b1, W2_cols, b2):
        """v2.0 아키텍처: 다층 신경망 및 Bypass 병렬 내적 적용"""
        # 1. Layer 1 (선형 변환)
        hidden = enc_v.matmul(W1) + b1
        
        # 2. Activation (비선형 제곱 근사)
        hidden_sq = hidden.square()
        
        # 3. Layer 2 (Bypass 5분할 내적)
        output_list = []
        for i, col in enumerate(W2_cols):
            # 배열 붕괴(Wraparound) 방지를 위한 단일 내적 및 서버 측 편향치 합산
            enc_dot = hidden_sq.dot(col) + b2[i]
            output_list.append(enc_dot)
            
        return output_list

    def decrypt_output(self, enc_res_list):
        # 5개의 암호문을 각각 복호화하여 0번 인덱스만 추출 및 취합
        return [enc.decrypt()[0] for enc in enc_res_list]

def run_demo_v2():
    print(f"{'='*20} AI-HE v2.0 추론 파이프라인 정합성 검증 {'='*20}")
    op = HEOperatorV2()

    raw_input = [195.0, 97.5, 45.0, 18.0, 18.5, 25.5, 2100, 55.0] 
    
    # 2-Layer 더미 가중치 생성 (W1: 8x8, W2: 8x5)
    W1 = np.random.uniform(-1, 1, (8, 8)).tolist()
    b1 = np.random.uniform(-0.1, 0.1, 8).tolist()
    
    # W2는 v2.0 규격에 맞게 열 벡터(Column) 리스트로 분리
    W2_raw = np.random.uniform(-1, 1, (8, 5))
    W2_cols = [W2_raw[:, i].tolist() for i in range(5)]
    b2 = np.random.uniform(-0.1, 0.1, 5).tolist()

    # --- 서버 측 추론 (소요 시간 측정) ---
    enc_x = op.encrypt_input(raw_input)
    
    start_time = time.perf_counter()
    enc_y_list = op.secure_inference_v2(enc_x, W1, b1, W2_cols, b2)
    end_time = (time.perf_counter() - start_time) * 1000

    # --- 평문 연산 (정답 생성) ---
    norm_x = (np.array(raw_input) - op.mins) / (op.maxs - op.mins)
    hidden_plain = np.dot(norm_x, W1) + b1
    hidden_sq_plain = np.square(hidden_plain)
    plain_y = np.dot(hidden_sq_plain, W2_raw) + b2

    # --- 오차 검증 ---
    dec_y = op.decrypt_output(enc_y_list)
    mae = np.mean(np.abs(np.array(dec_y) - plain_y))

    print(f"▶ 서버 추론(Layer1 -> Sq -> Layer2) 소요 시간: {end_time:.2f} ms")
    print(f"▶ 평균 절대 오차 (MAE): {mae:.10e}")
    
    if mae < 1e-5:
        print("\n[✔] 검증 성공: v2.0 Bypass 아키텍처가 배열 오염 없이 완벽히 동작합니다.")
    else:
        print("\n[!] 검증 실패: 허용 오차 초과")
    print(f"{'='*68}")

if __name__ == "__main__":
    run_demo_v2()