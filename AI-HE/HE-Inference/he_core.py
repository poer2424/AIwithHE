import tenseal as ts
import numpy as np
import math
import os
import struct

class HEParameterError(ValueError): pass
class HECiphertextError(ValueError): pass
class HEModelError(Exception): pass
class HEInferenceError(RuntimeError): pass


# ── SEAL ↔ TenSEAL 직렬화 변환 ───────────────────────────────────────────────
# node-seal(MS SEAL JS)은 SEAL 네이티브 바이너리를 생성하고,
# TenSEAL은 내부적으로 SEAL 바이너리를 CKKSVectorProto(protobuf)로 래핑합니다.
# CKKSVectorProto schema: field1=size(uint64), field2=scale(double), field3=ciphertext(bytes)

def _encode_varint(value: int) -> bytes:
    result = b''
    while value > 0x7F:
        result += bytes([0x80 | (value & 0x7F)])
        value >>= 7
    result += bytes([value & 0x7F])
    return result

def _decode_varint(data: bytes, offset: int):
    result, shift = 0, 0
    while True:
        b = data[offset]; offset += 1
        result |= (b & 0x7F) << shift
        shift += 7
        if not (b & 0x80):
            break
    return result, offset

def _seal_to_tenseal_ckks_bytes(ctx: ts.Context, seal_bytes: bytes, size: int) -> bytes:
    """SEAL 네이티브 암호문 바이트를 TenSEAL CKKSVector protobuf 형식으로 래핑."""
    scale = ctx.global_scale
    size_varint = _encode_varint(size)
    f1 = bytes([0x0a]) + _encode_varint(len(size_varint)) + size_varint  # field 1: size (bytes-wrapped varint)
    f2 = bytes([0x12]) + _encode_varint(len(seal_bytes)) + seal_bytes    # field 2: ciphertext (bytes)
    f3 = bytes([0x19]) + struct.pack('<d', scale)                         # field 3: scale (double LE)
    return f1 + f2 + f3

def _maybe_decompress_zstd(data: bytes) -> bytes:
    """node-seal ciphertext는 ComprModeType.zstd 프레임일 수 있음."""
    if len(data) >= 4 and data[:4] == bytes([0x28, 0xB5, 0x2F, 0xFD]):
        try:
            import zstandard as zstd
            return zstd.ZstdDecompressor().decompress(data)
        except Exception as e:
            raise HECiphertextError(f"INVALID_CIPHERTEXT: zstd 해제 실패 ({e})") from e
    return data


def _load_encrypted_vector(ctx: ts.Context, ciphertext_bytes: bytes, vector_size: int):
    """TenSEAL serialize 우선, 실패 시 SEAL native(+zstd 해제) 래핑."""
    try:
        return ts.ckks_vector_from(ctx, ciphertext_bytes)
    except Exception:
        pass
    seal_bytes = _maybe_decompress_zstd(ciphertext_bytes)
    tenseal_ct_bytes = _seal_to_tenseal_ckks_bytes(ctx, seal_bytes, vector_size)
    try:
        return ts.ckks_vector_from(ctx, tenseal_ct_bytes)
    except Exception as e:
        raise HECiphertextError(
            f"INVALID_CIPHERTEXT: 암호문을 CKKSVector로 복원할 수 없습니다 ({e})",
        ) from e


def _tenseal_ckks_to_seal_bytes(tenseal_bytes: bytes) -> bytes:
    """TenSEAL CKKSVector protobuf에서 SEAL 네이티브 암호문 바이트(field 2)를 추출."""
    offset = 0
    while offset < len(tenseal_bytes):
        tag_varint, offset = _decode_varint(tenseal_bytes, offset)
        field_num = tag_varint >> 3
        wire_type = tag_varint & 0x07
        if wire_type == 0:
            _, offset = _decode_varint(tenseal_bytes, offset)
        elif wire_type == 1:
            offset += 8
        elif wire_type == 2:
            length, offset = _decode_varint(tenseal_bytes, offset)
            value = tenseal_bytes[offset:offset + length]
            offset += length
            if field_num == 2:
                return value
        else:
            break
    raise HECiphertextError("INVALID_CIPHERTEXT: TenSEAL 직렬화에서 ciphertext 필드를 찾을 수 없습니다.")


class HEInferenceEngine:
    EXPECTED_SCALE = 2**40
    DEFAULT_WEIGHTS_PATH = "weights.npz"

    def __init__(self, weights_path: str = DEFAULT_WEIGHTS_PATH):
        """가중치 파일 무결성 및 신경망 형상 검증 (Fail-Fast Architecture)"""
        if not os.path.exists(weights_path):
            raise HEModelError(f"MODEL_WEIGHTS_NOT_FOUND: 가중치 파일 경로 오류 ({weights_path})")

        try:
            data = np.load(weights_path)

            required_shapes = {'W1': (8, 8), 'b1': (8,), 'W2': (5, 8), 'b2': (5,)}

            for key, shape in required_shapes.items():
                if key not in data:
                    raise HEModelError(f"MODEL_LOAD_FAILED: 파라미터 {key} 누락")
                if data[key].shape != shape:
                    raise HEModelError(f"INVALID_MODEL_SHAPE: {key} 형상 불일치 (expected {shape}, got {data[key].shape})")

            self.W1, self.b1 = data['W1'].T.tolist(), data['b1'].tolist()

            W2_raw = data['W2'].T
            self.W2_cols = [W2_raw[:, i].tolist() for i in range(5)]
            self.b2 = data['b2'].tolist()

            # 입력 벡터 크기 = W1의 행 수 (TenSEAL matmul 시 size 필드에 사용)
            self._input_size = len(self.W1)

        except HEModelError:
            raise
        except Exception as e:
            raise HEModelError(f"MODEL_LOAD_FAILED: {str(e)}") from e

    def forward(self, context_bytes: bytes, ciphertext_bytes: bytes,
                relin_bytes: bytes = None, galois_bytes: bytes = None) -> bytes:  # relin/galois unused, kept for compat
        """다층 신경망 암호문 순전파 (Input -> Linear -> Square -> Dot Bypass -> Output)"""
        if not context_bytes:
            raise HEParameterError("INVALID_HE_PARAMS: context_bytes 누락")
        if not ciphertext_bytes:
            raise HECiphertextError("INVALID_CIPHERTEXT: ciphertext_bytes 누락")

        try:
            # 1. HE 컨텍스트 복원 (relin/galois 키 포함)
            ctx = ts.context_from(context_bytes)
            ctx.auto_relin = True
            ctx.auto_rescale = True

            if ctx.has_secret_key():
                raise HEParameterError("INVALID_HE_PARAMS: Secret Key 노출")
            if not ctx.has_galois_keys():
                raise HEParameterError("MISSING_EVAL_KEYS: Galois Keys 미보유 상태 (연산 불가)")
            if not ctx.has_relin_keys():
                raise HEParameterError("MISSING_EVAL_KEYS: Relin Keys 미보유 상태")

            enc_x = _load_encrypted_vector(ctx, ciphertext_bytes, self._input_size)

            # 2. Layer 1: 선형 변환
            hidden = enc_x.matmul(self.W1) + self.b1

            # Activation: 제곱 근사
            hidden_sq = hidden.square()

            # Layer 3: Bypass 병렬 내적 (5개 스칼라 암호문 독립 추출)
            output_list = []
            for i, col in enumerate(self.W2_cols):
                enc_dot = hidden_sq.dot(col) + self.b2[i]
                # TenSEAL protobuf → SEAL 네이티브 바이트 추출 (node-seal 복호화 호환)
                output_list.append(_tenseal_ckks_to_seal_bytes(enc_dot.serialize()))

            # 3. 바이너리 패킹 (4-byte big-endian 길이 프리픽스)
            packed_payload = b""
            for b_data in output_list:
                packed_payload += len(b_data).to_bytes(4, byteorder='big')
                packed_payload += b_data

            return packed_payload

        except (HEParameterError, HECiphertextError, HEModelError):
            raise
        except Exception as e:
            raise HEInferenceError(f"HE_INFERENCE_FAILED: {str(e)}") from e