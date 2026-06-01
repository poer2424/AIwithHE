# TenSEAL reference header

`reference_header.bin`은 TenSEAL이 직렬화한 context의 외곽 field1 바이트입니다.  
HE 파라미터(N=16384, coeff [60,40,40,40,60])와 프론트 `HE_PARAMS`가 일치해야 합니다.

생성:

```bash
cd AI-HE/HE-Inference
python3 -m venv .venv && .venv/bin/pip install tenseal
.venv/bin/python scripts/export_reference_header.py
```
