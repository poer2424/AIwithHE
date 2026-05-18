"""HE 추론 모듈 REST 서버 (FastAPI, 포트 8001)

엔드포인트:
  POST /api/inference  — HE 추론 실행
  GET  /health         — 서버 상태 확인

실행 방법:
  cd AI-HE/HE-Inference
  uvicorn server:app --host 0.0.0.0 --port 8001

프라이버시 보장 원칙:
  - 서버는 SecretKey를 생성·보유하지 않는다.
  - 클라이언트가 생성한 RelinKeys / GaloisKeys(eval keys)를
    TenSEAL context 에 직접 주입하여 추론한다.
  - 결과 암호문은 클라이언트의 SecretKey로만 복호화 가능하다.
"""
from __future__ import annotations

import base64
import os
import traceback
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List

import tenseal as ts
from fastapi import FastAPI, HTTPException
from pydantic import AliasChoices, BaseModel, Field

from he_core import (
    HEInferenceEngine,
    HEParameterError,
    HECiphertextError,
    HEModelError,
    HEInferenceError,
    extract_parms_and_meta,
    build_tenseal_context_bytes,
)

WEIGHTS_PATH = os.environ.get(
    "HE_WEIGHTS_PATH",
    str(Path(__file__).parent.parent / "Training" / "checkpoints" / "weights.npz"),
)

engine: HEInferenceEngine | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global engine
    try:
        engine = HEInferenceEngine(WEIGHTS_PATH)
        print(f"[HE Server] 가중치 로드 완료: {WEIGHTS_PATH}")
    except HEModelError as e:
        print(f"[HE Server] 경고: 가중치 로드 실패 — {e}")
        engine = None
    yield
    engine = None


app = FastAPI(title="HE Inference Server", version="2.0.0", lifespan=lifespan)


# ── 요청 / 응답 스키마 ─────────────────────────────────────────────────────────

class HeParamsDTO(BaseModel):
    poly_modulus_degree: int = Field(
        validation_alias=AliasChoices("poly_modulus_degree", "polyModulusDegree"),
    )
    coeff_mod_bit_sizes: List[int] = Field(
        validation_alias=AliasChoices("coeff_mod_bit_sizes", "coeffModulusBits"),
    )
    scale: float


class InferenceRequest(BaseModel):
    ciphertext: str
    relinKeys: str  = Field(validation_alias=AliasChoices("relinKeys",  "relin_keys"))
    galoisKeys: str = Field(validation_alias=AliasChoices("galoisKeys", "galois_keys"))
    publicKey: str  = Field(validation_alias=AliasChoices("publicKey",  "public_key"))
    heParams: HeParamsDTO = Field(validation_alias=AliasChoices("heParams", "he_params"))


class InferenceResponse(BaseModel):
    resultCiphertext: str  # Base64 (4-byte 길이 프리픽스 패킹된 5개 SEAL 암호문)


# ── 파라미터 캐시 (동일 파라미터 반복 직렬화 방지) ────────────────────────────

_parms_cache: dict[tuple, tuple[bytes, int]] = {}

def _get_parms_and_meta(poly_degree: int, coeff_bits: tuple[int, ...], scale: float):
    """
    heParams 에 해당하는 SEAL EncryptionParameters bytes와 scheme 메타 varint를
    캐시에서 반환하거나 새로 생성한다.

    Note: 서버는 이 context를 키 생성 없이 serialize 한 뒤 parms만 추출한다.
          SecretKey / PublicKey / eval keys 는 일절 생성하지 않는다.
    """
    cache_key = (poly_degree, coeff_bits, scale)
    if cache_key in _parms_cache:
        return _parms_cache[cache_key]

    ctx = ts.context(
        ts.SCHEME_TYPE.CKKS,
        poly_modulus_degree=poly_degree,
        coeff_mod_bit_sizes=list(coeff_bits),
    )
    ctx.global_scale = scale

    raw = ctx.serialize(
        save_secret_key=False,
        save_public_key=False,
        save_relin_keys=False,
        save_galois_keys=False,
    )
    parms_bytes, meta_varint = extract_parms_and_meta(raw)

    result = (parms_bytes, meta_varint)
    _parms_cache[cache_key] = result
    return result


# ── 엔드포인트 ─────────────────────────────────────────────────────────────────

@app.post("/api/inference", response_model=InferenceResponse)
async def run_inference(req: InferenceRequest):
    if engine is None:
        raise HTTPException(
            status_code=503,
            detail={"code": "HE_MODEL_NOT_READY", "message": "가중치 파일이 로드되지 않았습니다."},
        )

    try:
        # 1. Base64 디코딩
        ciphertext_bytes  = base64.b64decode(req.ciphertext)
        relin_bytes       = base64.b64decode(req.relinKeys)
        galois_bytes      = base64.b64decode(req.galoisKeys)
        pub_key_bytes     = base64.b64decode(req.publicKey)

        p = req.heParams

        # 2. SEAL EncryptionParameters 추출 (키 없이, 캐시 활용)
        parms_bytes, meta_varint = _get_parms_and_meta(
            p.poly_modulus_degree,
            tuple(p.coeff_mod_bit_sizes),
            p.scale,
        )

        # 3. 클라이언트 eval keys + 공개키로 TenSEAL context 조립
        #    서버는 SK를 생성하지 않는다. PK는 공개 정보이므로 포함해도 무방하며
        #    TenSEAL matmul 등 내부 암호화 연산에 필요하다.
        context_bytes = build_tenseal_context_bytes(
            parms_bytes   = parms_bytes,
            meta_varint   = meta_varint,
            relin_bytes   = relin_bytes,
            galois_bytes  = galois_bytes,
            global_scale  = p.scale,
            pub_key_bytes = pub_key_bytes,
        )

        # 4. HE 추론 실행
        result_bytes = engine.forward(context_bytes, ciphertext_bytes)

        # 5. 결과 Base64 인코딩 후 반환
        return InferenceResponse(resultCiphertext=base64.b64encode(result_bytes).decode())

    except HEParameterError as e:
        raise HTTPException(status_code=400, detail={"code": "INVALID_HE_PARAMS", "message": str(e)})
    except HECiphertextError as e:
        raise HTTPException(status_code=400, detail={"code": "INVALID_CIPHERTEXT", "message": str(e)})
    except HEInferenceError as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail={"code": "HE_INFERENCE_FAILED", "message": str(e)})
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail={"code": "HE_INFERENCE_FAILED", "message": str(e)})


@app.get("/health")
async def health():
    return {"status": "ok", "engineReady": engine is not None}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
