"""HE 추론 모듈 REST 서버 (FastAPI, 포트 8001)

엔드포인트:
  POST /api/inference  — HE 추론 실행
  GET  /health         — 서버 상태 확인

실행 방법:
  cd AI-HE/HE-Inference
  uvicorn server:app --host 0.0.0.0 --port 8001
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
)

# 가중치 파일 경로: 환경변수 > 기본값(Training/checkpoints/weights.npz)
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


app = FastAPI(title="HE Inference Server", version="1.0.0", lifespan=lifespan)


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
    tensealContextBlob: str | None = Field(
        default=None,
        validation_alias=AliasChoices("tensealContextBlob", "tenseal_context_blob"),
    )
    relinKeys: str = Field(default="", validation_alias=AliasChoices("relinKeys", "relin_keys"))
    galoisKeys: str = Field(default="", validation_alias=AliasChoices("galoisKeys", "galois_keys"))
    heParams: HeParamsDTO = Field(validation_alias=AliasChoices("heParams", "he_params"))


class InferenceResponse(BaseModel):
    resultCiphertext: str  # Base64 (4-byte 길이 프리픽스 패킹된 5개 SEAL 암호문)


# ── 엔드포인트 ─────────────────────────────────────────────────────────────────

@app.post("/api/inference", response_model=InferenceResponse)
async def run_inference(req: InferenceRequest):
    if engine is None:
        raise HTTPException(
            status_code=503,
            detail={"code": "HE_MODEL_NOT_READY", "message": "가중치 파일이 로드되지 않았습니다."},
        )

    try:
        ciphertext_bytes = base64.b64decode(req.ciphertext)

        if req.tensealContextBlob:
            context_bytes = base64.b64decode(req.tensealContextBlob)
            if len(context_bytes) < 1024:
                raise HEParameterError("INVALID_HE_PARAMS: tensealContextBlob 크기 비정상")
            _validate_client_context(context_bytes)
        else:
            p = req.heParams
            ctx = ts.context(
                ts.SCHEME_TYPE.CKKS,
                poly_modulus_degree=p.poly_modulus_degree,
                coeff_mod_bit_sizes=p.coeff_mod_bit_sizes,
            )
            ctx.global_scale = p.scale
            ctx.generate_relin_keys()
            ctx.generate_galois_keys()
            ctx.make_context_public()
            ctx.auto_relin = True
            ctx.auto_rescale = True
            context_bytes = ctx.serialize(
                save_public_key=True,
                save_secret_key=False,
                save_galois_keys=True,
                save_relin_keys=True,
            )

        result_bytes = engine.forward(context_bytes, ciphertext_bytes, None, None)

        # 4. 결과 Base64 인코딩 후 반환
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


def _validate_client_context(context_bytes: bytes) -> None:
    ctx = ts.context_from(context_bytes)
    ctx.auto_relin = True
    ctx.auto_rescale = True
    if ctx.has_secret_key():
        raise HEParameterError("INVALID_HE_PARAMS: SecretKey 포함 불가")
    if not ctx.has_public_key():
        raise HEParameterError("INVALID_HE_PARAMS: PublicKey 없음")
    if not ctx.has_relin_keys():
        raise HEParameterError("MISSING_EVAL_KEYS: RelinKeys 없음")
    if not ctx.has_galois_keys():
        raise HEParameterError("MISSING_EVAL_KEYS: GaloisKeys 없음")


@app.get("/health")
async def health():
    return {"status": "ok", "engineReady": engine is not None}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
