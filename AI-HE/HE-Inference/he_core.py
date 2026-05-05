import tenseal as ts
import numpy as np
import math
import os

class HEParameterError(ValueError): pass
class HECiphertextError(ValueError): pass
class HEModelError(Exception): pass
class HEInferenceError(RuntimeError): pass

class HEInferenceEngine:
    # 시스템 설계서 규격에 따른 기본 스케일 (입/출력 동일 스케일 유지)
    EXPECTED_SCALE = 2**40
    # 명세에 따른 고정 가중치 파일명 지정
    DEFAULT_WEIGHTS_PATH = "weights.npz"

    def __init__(self, weights_path: str = DEFAULT_WEIGHTS_PATH):
        """가중치 파일 무결성 및 신경망 형상 검증 (Fail-Fast Architecture)"""
        if not os.path.exists(weights_path):
            raise HEModelError(f"MODEL_WEIGHTS_NOT_FOUND: 가중치 파일 경로 오류 ({weights_path})")
            
        try:
            data = np.load(weights_path)
            
            # 1. 입력 파라미터 무결성 및 형상 검증 (PyTorch 신경망 원본 규격 기준)
            required_shapes = {'W1': (8, 8), 'b1': (8,), 'W2': (5, 8), 'b2': (5,)}
            
            for key, shape in required_shapes.items():
                if key not in data:
                    raise HEModelError(f"MODEL_LOAD_FAILED: 파라미터 {key} 누락")
                if data[key].shape != shape:
                    raise HEModelError(f"INVALID_MODEL_SHAPE: {key} 형상 불일치 (expected {shape}, got {data[key].shape})")

            # 2. TenSEAL 연산을 위해 변수 할당 시점에 명시적으로 전치(.T) 적용
            self.W1, self.b1 = data['W1'].T.tolist(), data['b1'].tolist()
            
            # 3. 동형암호 연산 무결성 확보를 위한 가중치 행렬 분할 (Bypass 병렬 내적용)
            W2_raw = data['W2'].T
            self.W2_cols = [W2_raw[:, i].tolist() for i in range(5)]
            
            # 클라이언트 연산 최소화를 위한 서버 측 편향치 로드
            self.b2 = data['b2'].tolist()
                
        except HEModelError:
            raise
        except Exception as e:
            raise HEModelError(f"MODEL_LOAD_FAILED: {str(e)}") from e

    def forward(self, context_bytes: bytes, ciphertext_bytes: bytes,
                relin_bytes: bytes = None, galois_bytes: bytes = None) -> bytes:
        """다층 신경망 암호문 순전파 (Input -> Linear -> Square -> Dot Bypass -> Output)"""
        if not context_bytes:
            raise HEParameterError("INVALID_HE_PARAMS: context_bytes 누락")
        if not ciphertext_bytes:
            raise HECiphertextError("INVALID_CIPHERTEXT: ciphertext_bytes 누락")

        try:
            # 1. HE 컨텍스트 복원 및 평가키 로드
            ctx = ts.context_from(context_bytes)
            if relin_bytes: ctx.load_relin_keys(relin_bytes)
            if galois_bytes: ctx.load_galois_keys(galois_bytes)

            # 암호학적 상태 및 보안 검증 (서버 측 복호화 권한 원천 차단)
            if ctx.has_secret_key():
                raise HEParameterError("INVALID_HE_PARAMS: Secret Key 노출")

            # 행렬 연산(회전)에 필수적인 Galois Keys 누락 방어벽
            if not ctx.has_galois_keys():
                raise HEParameterError("MISSING_EVAL_KEYS: Galois Keys 미보유 상태 (연산 불가)")

            if not ctx.has_relin_keys():
                raise HEParameterError("MISSING_EVAL_KEYS: Relin Keys 미보유 상태")
                
            enc_x = ts.ckks_vector_from(ctx, ciphertext_bytes)

        

            # 1. 다층 신경망 연산 (TenSEAL 객체 재할당을 통한 정밀한 Depth 제어)
            # Layer 1: 선형 변환
            hidden = (enc_x.matmul(self.W1) + self.b1)
            
            # Activation: 제곱 근사
            hidden_sq = (hidden.square())
            
            # Layer 2: 최종 출력층 (메모리 오염 방지를 위한 스칼라 암호문 5개 독립 추출)
            output_list = []
            for i, col in enumerate(self.W2_cols):
                # 독립적인 병렬 내적(dot) 및 편향치(b2) 덧셈 수행
                enc_dot = hidden_sq.dot(col) + self.b2[i]
                output_list.append(enc_dot.serialize())
            
            # 2. 네트워크 통신 오버헤드 최소화를 위한 순수 바이너리 패킹 (Binary Serialization)
            packed_payload = b""
            for b_data in output_list:
                packed_payload += len(b_data).to_bytes(4, byteorder='big')
                packed_payload += b_data
            
            return packed_payload

        except (HEParameterError, HECiphertextError, HEModelError):
            raise
        except Exception as e:
            # 상세 메시지를 포함하여 원본 예외 체이닝
            raise HEInferenceError(f"HE_INFERENCE_FAILED: {str(e)}") from e