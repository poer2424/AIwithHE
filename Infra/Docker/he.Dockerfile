FROM --platform=linux/amd64 python:3.11-slim
WORKDIR /app

RUN apt-get update && apt-get install -y build-essential cmake && rm -rf /var/lib/apt/lists/*

COPY AI-HE/HE-Inference/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY AI-HE/HE-Inference/ .

EXPOSE 8001
ENV HE_WEIGHTS_PATH=/checkpoints/weights.npz
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8001"]