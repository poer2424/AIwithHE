import tenseal as ts
import numpy as np
import math
import os
import struct

class HEParameterError(ValueError): pass
class HECiphertextError(ValueError): pass
class HEModelError(Exception): pass
class HEInferenceError(RuntimeError): pass


# ── Protobuf 헬퍼 ─────────────────────────────────────────────────────────────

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

def _parse_proto(data: bytes) -> dict:
    """protobuf 메시지를 {field_num: (type, scalar_val, bytes_payload)} 딕셔너리로 파싱."""
    offset = 0
    fields = {}
    while offset < len(data):
        tag, offset = _decode_varint(data, offset)
        fn = tag >> 3
        wt = tag & 0x07
        if wt == 0:
            val, offset = _decode_varint(data, offset)
            fields[fn] = ('varint', val, None)
        elif wt == 1:
            val = struct.unpack_from('<d', data, offset)[0]
            offset += 8
            fields[fn] = ('double', val, None)
        elif wt == 2:
            length, offset = _decode_varint(data, offset)
            payload = data[offset:offset + length]
            offset += length
            fields[fn] = ('bytes', length, payload)
        else:
            break
    return fields

def _pb_bytes(field_num: int, data: bytes) -> bytes:
    """protobuf bytes 필드 인코딩 (wire type 2)."""
    tag = bytes([(field_num << 3) | 2])
    return tag + _encode_varint(len(data)) + data

def _pb_varint(field_num: int, value: int) -> bytes:
    """protobuf varint 필드 인코딩 (wire type 0)."""
    tag = bytes([field_num << 3])
    return tag + _encode_varint(value)

def _pb_double(field_num: int, value: float) -> bytes:
    """protobuf double 필드 인코딩 (wire type 1)."""
    tag = bytes([(field_num << 3) | 1])
    return tag + struct.pack('<d', value)


# ── TenSEAL Context 조립 ──────────────────────────────────────────────────────
#
# TenSEAL context serialize() 결과 구조 (protobuf):
#   Outer field 1 (bytes): SEAL EncryptionParameters (SEAL 4.x 네이티브 직렬화)
#   Outer field 2 (bytes): Inner blob
#     Inner field 2 (varint): scheme 메타 상수 (CKKS=7)
#     Inner field 3 (double): global_scale
#     Inner field 4 (bytes): relin_keys  (SEAL 4.x 네이티브, zstd 압축)
#     Inner field 5 (bytes): galois_keys (SEAL 4.x 네이티브, zstd 압축)
#
# node-seal 7.x 도 동일한 MS SEAL 4.x 직렬화 형식을 사용하므로
# saveToBase64(ComprModeType.zstd) 결과를 base64 디코딩한 bytes를
# 그대로 inner field 4/5 로 사용할 수 있다.

def extract_parms_and_meta(tenseal_ctx_bytes: bytes):
    """
    TenSEAL context bytes에서 SEAL EncryptionParameters bytes와
    scheme 메타 varint를 추출한다.

    Returns
    -------
    parms_bytes : bytes  — SEAL EncryptionParameters 직렬화
    meta_varint : int    — scheme 메타 상수 (Inner field 2 값, 일반적으로 7)
    """
    outer = _parse_proto(tenseal_ctx_bytes)
    if 1 not in outer or 2 not in outer:
        raise HEParameterError("INVALID_HE_PARAMS: TenSEAL context 구조 오류 (field 1/2 누락)")
    parms_bytes = outer[1][2]
    inner_blob  = outer[2][2]
    inner = _parse_proto(inner_blob)
    if 2 not in inner:
        raise HEParameterError("INVALID_HE_PARAMS: TenSEAL context 구조 오류 (inner field 2 누락)")
    meta_varint = inner[2][1]
    return parms_bytes, meta_varint


def build_tenseal_context_bytes(
    parms_bytes:  bytes,
    meta_varint:  int,
    relin_bytes:  bytes,
    galois_bytes: bytes,
    global_scale: float,
    pub_key_bytes: bytes | None = None,
) -> bytes:
    """
    클라이언트의 eval keys (relin / galois) 를 포함하는
    TenSEAL context protobuf bytes를 조립한다.

    node-seal saveToBase64(ComprModeType.zstd) → base64 디코딩한 bytes를
    relin_bytes / galois_bytes / pub_key_bytes 로 전달하면 된다.

    pub_key_bytes: PublicKey bytes (SEAL 네이티브). TenSEAL matmul 등
                  내부 암호화가 필요한 연산에 필수.
                  PK는 공개 정보이므로 전송해도 프라이버시에 문제 없음.
    """
    inner = b""
    if pub_key_bytes:
        inner += _pb_bytes(1, pub_key_bytes)   # field 1: public_key
    inner += _pb_varint(2, meta_varint)         # field 2: meta (CKKS=7)
    inner += _pb_double(3, global_scale)        # field 3: scale
    inner += _pb_bytes(4, relin_bytes)          # field 4: relin_keys
    inner += _pb_bytes(5, galois_bytes)         # field 5: galois_keys
    return _pb_bytes(1, parms_bytes) + _pb_bytes(2, inner)


# ── SEAL ↔ TenSEAL 암호문 직렬화 변환 ───────────────────────────────────────
# node-seal(MS SEAL JS)은 SEAL 네이티브 바이너리를 생성하고,
# TenSEAL은 내부적으로 SEAL 바이너리를 CKKSVectorProto(protobuf)로 래핑합니다.
# CKKSVectorProto schema: field1=size(varint-wrapped), field2=ciphertext(bytes), field3=scale(double)

def _seal_to_tenseal_ckks_bytes(ctx: ts.Context, seal_bytes: bytes, size: int) -> bytes:
    """SEAL 네이티브 암호문 바이트를 TenSEAL CKKSVector protobuf 형식으로 래핑."""
    scale = ctx.global_scale
    size_varint = _encode_varint(size)
    f1 = bytes([0x0a]) + _encode_varint(len(size_varint)) + size_varint  # field 1: size
    f2 = bytes([0x12]) + _encode_varint(len(seal_bytes)) + seal_bytes    # field 2: ciphertext
    f3 = bytes([0x19]) + struct.pack('<d', scale)                         # field 3: scale
    return f1 + f2 + f3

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


# ── HE 추론 엔진 ──────────────────────────────────────────────────────────────

class HEInferenceEngine:
    EXPECTED_SCALE = 2**40
    DEFAULT_WEIGHTS_PATH = "weights.npz"

    def __init__(self, weights_path: str = DEFAULT_WEIGHTS_PATH):
        """가중치 파일 무결성 및 신경망 형상 검증 (Fail-Fast Architecture)"""
        if not os.path.exists(weights_path):
            raise HEModelError(f"MODEL_WEIGHTS_NOT_FOUND: 가중치 파일 경로 오류 ({weights_path})")

        try:
            data = np.load(weights_path)

            # 형상 검증 (은닉 차원 H에 무관) — 입력 8·출력 5는 고정 계약,
            # H는 W1에서 동적으로 읽어 b1/W2/b2 정합성만 검사한다.
            #   W1: (H, 8)  b1: (H,)  W2: (5, H)  b2: (5,)
            INPUT_DIM, OUTPUT_DIM = 8, 5
            for key in ('W1', 'b1', 'W2', 'b2'):
                if key not in data:
                    raise HEModelError(f"MODEL_LOAD_FAILED: 파라미터 {key} 누락")

            if data['W1'].ndim != 2 or data['W1'].shape[1] != INPUT_DIM:
                raise HEModelError(f"INVALID_MODEL_SHAPE: W1 (expected (H, {INPUT_DIM}), got {data['W1'].shape})")
            H = data['W1'].shape[0]
            expected = {'b1': (H,), 'W2': (OUTPUT_DIM, H), 'b2': (OUTPUT_DIM,)}
            for key, shape in expected.items():
                if data[key].shape != shape:
                    raise HEModelError(f"INVALID_MODEL_SHAPE: {key} 형상 불일치 (expected {shape}, got {data[key].shape}) [H={H}]")

            self.hidden_dim = H
            self.W1, self.b1 = data['W1'].T.tolist(), data['b1'].tolist()

            W2_raw = data['W2'].T
            self.W2_cols = [W2_raw[:, i].tolist() for i in range(OUTPUT_DIM)]
            self.b2 = data['b2'].tolist()

            self._input_size = len(self.W1)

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
            ctx = ts.context_from(context_bytes)
            ctx.auto_relin = True
            ctx.auto_rescale = True

            if ctx.has_secret_key():
                raise HEParameterError("INVALID_HE_PARAMS: Secret Key 노출")
            if not ctx.has_galois_keys():
                raise HEParameterError("MISSING_EVAL_KEYS: Galois Keys 미보유 상태 (연산 불가)")
            if not ctx.has_relin_keys():
                raise HEParameterError("MISSING_EVAL_KEYS: Relin Keys 미보유 상태")

            tenseal_ct_bytes = _seal_to_tenseal_ckks_bytes(ctx, ciphertext_bytes, self._input_size)
            enc_x = ts.ckks_vector_from(ctx, tenseal_ct_bytes)

            hidden = enc_x.matmul(self.W1) + self.b1
            hidden_sq = hidden.square()

            output_list = []
            for i, col in enumerate(self.W2_cols):
                enc_dot = hidden_sq.dot(col) + self.b2[i]
                output_list.append(_tenseal_ckks_to_seal_bytes(enc_dot.serialize()))

            packed_payload = b""
            for b_data in output_list:
                packed_payload += len(b_data).to_bytes(4, byteorder='big')
                packed_payload += b_data

            return packed_payload

        except (HEParameterError, HECiphertextError, HEModelError):
            raise
        except Exception as e:
            raise HEInferenceError(f"HE_INFERENCE_FAILED: {str(e)}") from e
