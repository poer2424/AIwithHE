import numpy as np
import tenseal as ts
import os

from he_core import HEInferenceEngine

def calculate_cosine_similarity(v1, v2):
    dot_product = np.dot(v1, v2)
    norm_v1 = np.linalg.norm(v1)
    norm_v2 = np.linalg.norm(v2)
    if norm_v1 == 0 or norm_v2 == 0:
        return 0.0
    return dot_product / (norm_v1 * norm_v2)

def generate_korean_mock_data(num_samples):
    means = np.array([174.0, 74.5, 33.0, 15.0, 20.0, 24.5, 1600.0, 40.0])
    stds = np.array([6.0, 10.0, 4.0, 5.0, 4.0, 3.0, 200.0, 5.0])
    raw_data = np.random.normal(loc=means, scale=stds, size=(num_samples, 8))
    
    min_vals = np.array([100.0, 20.0,  5.0,   1.0,  2.0, 10.0,  500.0, 10.0])
    max_vals = np.array([250.0, 300.0, 80.0, 150.0, 60.0, 60.0, 5000.0, 80.0])
    
    raw_data = np.clip(raw_data, min_vals, max_vals)
    normalized_data = (raw_data - min_vals) / (max_vals - min_vals)
    
    return normalized_data.tolist()

def run_batch_error_analysis():
    print("=== AI·HE 인바디 정규화 기반 다중 추론 오차 분석 시작 ===")
    
    weight_path = "../Training/checkpoints/weights.npz"
    if not os.path.exists(weight_path):
        # 경로를 현재 디렉터리로도 한 번 더 시도해봅니다
        weight_path = "weights.npz" 
        if not os.path.exists(weight_path):
            print(f"[!] 에러: 가중치 파일을 찾을 수 없습니다: {weight_path}")
            return

    scale = 2**40
    context = ts.context(
        ts.SCHEME_TYPE.CKKS,
        poly_modulus_degree=16384,
        coeff_mod_bit_sizes=[60, 40, 40, 40, 60]
    )
    context.global_scale = scale
    context.auto_rescale = True
    context.auto_relin = True
    context.generate_galois_keys()
    context.generate_relin_keys()

    engine = HEInferenceEngine(weight_path)
    print(f"[*] 모델 가중치 로드 완료")

    NUM_TESTS = 30 
    np.random.seed(42)
    test_dataset = generate_korean_mock_data(NUM_TESTS)
    print(f"[*] 인바디 Min-Max 정규화 적용 데이터셋 생성 완료 (총 {NUM_TESTS}개 샘플)")

    # 평문 정답 생성을 위한 가중치 변환
    W1_plain = np.array(engine.W1)
    b1_plain = np.array(engine.b1)
    
    # engine.W2_cols (크기 5의 리스트, 각각 길이 8)를 numpy의 column_stack을 이용해 8x5 행렬로 원복합니다.
    W2_plain = np.column_stack(engine.W2_cols)
    b2_plain = np.array(engine.b2)

    total_mse = 0.0
    total_cos_sim = 0.0
    global_max_error = 0.0 
    
    context_bytes = context.serialize(
        save_public_key=True, 
        save_secret_key=False, 
        save_galois_keys=True,  
        save_relin_keys=True    
    )

    print("\n[ 🏃‍♂️ 추론 테스트 진행 중... ]")
    for i, input_vector in enumerate(test_dataset):
        # --- 평문 추론 ---
        h1 = np.dot(input_vector, W1_plain) + b1_plain
        h_sq = np.square(h1)
        plaintext_output = np.dot(h_sq, W2_plain) + b2_plain

        # --- 암호문 추론 ---
        enc_x = ts.ckks_vector(context, input_vector)
        ciphertext_bytes = enc_x.serialize()
        
        # Bypass 규격으로 직렬화된 데이터 수신 (순수 바이너리)
        enc_output_bytes = engine.forward(context_bytes, ciphertext_bytes)
        
        # [핵심 수정] Pickle 대신 프론트엔드와 동일한 방식의 바이너리 언패킹 수행
        offset = 0
        he_output_list = []
        
        for _ in range(5):  # 출력값이 5개이므로 5번 반복
            # 1. 처음 4바이트를 읽어 데이터 길이 추출 (Big-Endian)
            length = int.from_bytes(enc_output_bytes[offset:offset+4], byteorder='big')
            offset += 4
            
            # 2. 파악한 길이만큼 실제 암호문 바이트 추출
            cipher_bytes = enc_output_bytes[offset:offset+length]
            offset += length
            
            # 3. 추출한 바이트를 암호문 객체로 복원 후 복호화
            enc_val = ts.ckks_vector_from(context, cipher_bytes)
            
            # (중요) v2.0 엔진에서 서버가 b2를 이미 더했으므로 여기서는 추가로 더하지 않음!
            dec_val = enc_val.decrypt()[0]
            he_output_list.append(dec_val)
            
        he_output = np.array(he_output_list)

        # --- 오차 계산 ---
        mse = np.mean(np.square(plaintext_output - he_output))
        max_abs = np.max(np.abs(plaintext_output - he_output))
        cos_sim = calculate_cosine_similarity(plaintext_output, he_output)

        total_mse += mse
        total_cos_sim += cos_sim
        
        if max_abs > global_max_error:
            global_max_error = max_abs
        
        if (i + 1) % 5 == 0:
            print(f"  ▶ {i + 1}/{NUM_TESTS} 완료... (현재 CosSim: {cos_sim:.6f}, MSE: {mse:.2e})")

    # 3. 최종 평균 지표 산출
    avg_mse = total_mse / NUM_TESTS
    avg_cos_sim = total_cos_sim / NUM_TESTS

    print("\n[ 📈 정량적 오차 지표 (보고서 기입용) ]")
    print(f"  ▶ 테스트 횟수        : {NUM_TESTS}회")
    print(f"  ▶ 평균 MSE           : {avg_mse:.10e}")
    print(f"  ▶ 전체 Max Error     : {global_max_error:.10e}")  
    print(f"  ▶ 평균 Cos Similarity: {avg_cos_sim:.6f}")
    
    # 콘솔 출력을 위해 마지막 샘플만 비교 출력
    print("\n[ 🔍 마지막 테스트 샘플 비교 ]")
    print("  평문 정답:", plaintext_output)
    print("  암호 추론:", he_output)
    
    print("\n[ 🏁 최종 결론 ]")
    if global_max_error < 1e-3 and avg_cos_sim > 0.999:
        print(f"  [*] 정상 통과: 전체 {NUM_TESTS}번의 테스트 중 가장 튀는 오차값조차 기준치(0.001 미만)를 통과했습니다.")
    else:
        print("  [!] 경고: 오차율이 기준치를 초과했습니다.")

if __name__ == "__main__":
    run_batch_error_analysis()