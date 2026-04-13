import tenseal as ts
import numpy as np
import time

class HEOperator:
    def __init__(self):
        # 동형암호(CKKS) 환경 설정 및 연산키 생성
        self.context = ts.context(
            ts.SCHEME_TYPE.CKKS,
            poly_modulus_degree=8192,
            coeff_mod_bit_sizes=[60, 40, 40, 60]
        )
        self.context.global_scale = 2**40
        self.context.generate_relin_keys()
        self.context.generate_galois_keys()

        # 인바디 지표 정규화(Min-Max) 기준값 설정
        self.mins = np.array([100.0, 20.0, 5.0, 1.0, 2.0, 10.0, 500, 10.0])
        self.maxs = np.array([250.0, 300.0, 80.0, 150.0, 60.0, 60.0, 5000, 80.0])

    def encrypt_input(self, raw_data):
        # 입력 데이터 정규화 및 암호화 처리
        norm_data = (np.array(raw_data) - self.mins) / (self.maxs - self.mins)
        return ts.ckks_vector(self.context, norm_data.tolist())

    def secure_inference(self, enc_v, weight_matrix, bias_vector):
        # 암호문 상태에서의 행렬 연산(추론) 수행
        result = enc_v.matmul(weight_matrix)
        result += bias_vector
        return result

    def decrypt_output(self, enc_res):
        # 결과 복호화
        return enc_res.decrypt()

def run_demo():
    print(f"{'='*20} 3주차 AI-HE-B 추론 연산 모듈 검증 {'='*20}")
    op = HEOperator()

    # 테스트 입력값 [키, 체중, 골격근, 체지방, 체지방률, BMI, 기초대사, 체수분]
    raw_input = [195.0, 97.5, 45.0, 18.0, 18.5, 25.5, 2100, 55.0] 
    
    # 더미 모델 가중치 및 편향
    mock_weights = np.random.uniform(-1, 1, (8, 5)).tolist()
    mock_bias = [0.1, -0.05, 0.2, 0.15, -0.1]

    # 실행 및 소요 시간 측정
    start_time = time.perf_counter()
    enc_x = op.encrypt_input(raw_input)
    enc_y = op.secure_inference(enc_x, mock_weights, mock_bias)
    end_time = (time.perf_counter() - start_time) * 1000

    # 연산 정합성 검증 (평문 연산과 비교)
    dec_y = op.decrypt_output(enc_y)
    norm_x = (np.array(raw_input) - op.mins) / (op.maxs - op.mins)
    plain_y = np.dot(norm_x, mock_weights) + mock_bias
    mae = np.mean(np.abs(np.array(dec_y) - plain_y))

    print(f"▶ 추론 소요 시간: {end_time:.2f} ms")
    print(f"▶ 평균 절대 오차 (MAE): {mae:.10e}")
    
    if mae < 1e-5:
        print("\n[✔] 검증 성공: 동형암호 연산이 논리적으로 완벽하게 수행되었습니다.")
    print(f"{'='*65}")

if __name__ == "__main__":
    run_demo()