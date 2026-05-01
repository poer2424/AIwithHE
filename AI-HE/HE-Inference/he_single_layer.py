import tenseal as ts
import numpy as np
import math

class HEParameterError(ValueError): pass
class HECiphertextError(ValueError): pass
class HEInferenceError(RuntimeError): pass

class HEInterfacePoC:
    # 시스템 설계서 규격에 따른 기본 스케일
    EXPECTED_SCALE = 2**40

    def __init__(self):
        """인스턴스 간 결과 일관성을 위해 고정 시드 기반 가중치 생성"""
        rng = np.random.default_rng(seed=42)
        self.W = rng.uniform(-1, 1, (8, 5)).tolist()
        self.b = [0.1, -0.05, 0.2, 0.15, -0.1]

    def verify_pipeline(self, context_bytes: bytes, ciphertext_bytes: bytes, 
                        relin_bytes: bytes = None, galois_bytes: bytes = None) -> bytes:
        """인터페이스 파이프라인 무결성 검증 및 단층 연산 수행"""
        if not context_bytes:
            raise HEParameterError("INVALID_HE_PARAMS: context_bytes 누락")
        if not ciphertext_bytes:
            raise HECiphertextError("INVALID_CIPHERTEXT: ciphertext_bytes 누락")

        try:
            # 1. HE 컨텍스트 복원 및 평가키 로드
            ctx = ts.context_from(context_bytes)
            if relin_bytes: ctx.load_relin_keys(relin_bytes)
            if galois_bytes: ctx.load_galois_keys(galois_bytes)

            # 서버 내 Secret Key 존재 여부 확인 (Zero-Trust 보안)
            if ctx.has_secret_key():
                raise HEParameterError("INVALID_HE_PARAMS: 서버 내 Secret Key 감지됨")

            # 2. 암호문 역직렬화 및 물리적 무결성 확인
            enc_x = ts.ckks_vector_from(ctx, ciphertext_bytes)

            # 상대 오차(rel_tol=1e-9) 기반 스케일 검사
            if not math.isclose(enc_x.scale(), self.EXPECTED_SCALE, rel_tol=1e-9):
                raise HEParameterError(f"INVALID_HE_PARAMS: 예상 스케일({self.EXPECTED_SCALE})과 불일치")
            
            if enc_x.size() == 0:
                raise HECiphertextError("INVALID_CIPHERTEXT: 수신된 벡터가 비어있음")

            # 3. 단층 선형 변환 수행
            output = enc_x.matmul(self.W) + self.b
            
            return output.serialize()

        except (HEParameterError, HECiphertextError):
            raise
        except Exception as e:
            # 상세 메시지를 포함하여 원본 예외 체이닝
            raise HEInferenceError(f"HE_INFERENCE_FAILED: {str(e)}") from e