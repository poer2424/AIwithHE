import tenseal as ts
import numpy as np
import math
import os

class HEParameterError(ValueError): pass
class HECiphertextError(ValueError): pass
class HEModelError(Exception): pass
class HEInferenceError(RuntimeError): pass

class HEInferenceEngine:
    # 시스템 설계서 규격에 따른 기본 스케일
    EXPECTED_SCALE = 2**40
    # 명세에 따른 고정 가중치 파일명 지정
    DEFAULT_WEIGHTS_PATH = "weights.npz"

    def __init__(self, weights_path: str = DEFAULT_WEIGHTS_PATH):
        """가중치 파일 무결성 및 신경망 형상 검증"""
        if not os.path.exists(weights_path):
            raise HEModelError(f"MODEL_WEIGHTS_NOT_FOUND: 가중치 파일 경로 오류 ({weights_path})")
            
        try:
            data = np.load(weights_path)
            
            # 1. 무결성 검사는 파일 원본 상태인 (5, 8)로 진행 (PyTorch Linear 원본 규격)
            required_shapes = {'W1': (8, 8), 'b1': (8,), 'W2': (5, 8), 'b2': (5,)}
            
            for key, shape in required_shapes.items():
                if key not in data:
                    raise HEModelError(f"MODEL_LOAD_FAILED: 파라미터 {key} 누락")
                if data[key].shape != shape:
                    raise HEModelError(f"INVALID_MODEL_SHAPE: {key} 형상 불일치 (expected {shape}, got {data[key].shape})")

            # 2. TenSEAL 연산(1x8 @ 8x5)을 위해 변수 할당 시점에 명시적으로 전치(.T) 적용
            self.W1, self.b1 = data['W1'].T.tolist(), data['b1'].tolist()
            self.W2, self.b2 = data['W2'].T.tolist(), data['b2'].tolist()
                
        except HEModelError:
            raise
        except Exception as e:
            raise HEModelError(f"MODEL_LOAD_FAILED: {str(e)}") from e

    def forward(self, context_bytes: bytes, ciphertext_bytes: bytes,
                relin_bytes: bytes = None, galois_bytes: bytes = None) -> bytes:
        """다층 신경망 암호문 순전파 (Input -> Linear -> Square -> Linear -> Output)"""
        if not context_bytes:
            raise HEParameterError("INVALID_HE_PARAMS: context_bytes 누락")
        if not ciphertext_bytes:
            raise HECiphertextError("INVALID_CIPHERTEXT: ciphertext_bytes 누락")

        try:
            # 1. HE 컨텍스트 복원 및 평가키 로드
            ctx = ts.context_from(context_bytes)
            if relin_bytes: ctx.load_relin_keys(relin_bytes)
            if galois_bytes: ctx.load_galois_keys(galois_bytes)

            # 암호학적 상태 및 보안 검증
            if ctx.has_secret_key():
                raise HEParameterError("INVALID_HE_PARAMS: Secret Key 노출")

            if not ctx.has_relin_keys():
                raise HEParameterError("MISSING_EVAL_KEYS: Relin Keys 미보유 상태")
                
            enc_x = ts.ckks_vector_from(ctx, ciphertext_bytes)

            # 상대 오차 기반 스케일 무결성 확인
            if not math.isclose(enc_x.scale(), self.EXPECTED_SCALE, rel_tol=1e-9):
                raise HEParameterError("INVALID_HE_PARAMS: 입력 스케일 부정합")

            if enc_x.size() == 0:
                raise HECiphertextError("INVALID_CIPHERTEXT: 빈 벡터 수신")

            # 2. 다층 신경망 연산 (TenSEAL 객체 재할당을 통한 Depth 제어)
            # Layer 1: 선형 변환 및 스케일 리셋
            hidden = (enc_x.matmul(self.W1) + self.b1).rescale_to_next() 
            
            # Activation: 제곱 근사 및 재선형화 후 스케일 리셋
            hidden_sq = (hidden.square().relinearize()).rescale_to_next()
            
            # Layer 2: 최종 출력층 (스케일 2^80 유지)
            output = hidden_sq.matmul(self.W2) + self.b2
            
            return output.serialize()

        except (HEParameterError, HECiphertextError, HEModelError):
            raise
        except Exception as e:
            # 상세 메시지를 포함하여 원본 예외 체이닝
            raise HEInferenceError(f"HE_INFERENCE_FAILED: {str(e)}") from e