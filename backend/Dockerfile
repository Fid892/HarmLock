# HarmLock FastAPI Backend + ML Inference Runtime + YouTube Integration (Linux / CPU)
# Build from the REPOSITORY ROOT (so root-level YouTube modules are included):
#   docker build -f backend/Dockerfile -t harmlock-backend .
# Run with external model/tokenizer mounted read-only (never baked into image):
#   docker run --rm -p 8000:8000 \
#     --env-file backend/.env \
#     -v /path/to/harmlock_artifacts:/models:ro \
#     -e HARMLOCK_MODEL_PATH=/models/best_model.pt \
#     -e HARMLOCK_TOKENIZER_PATH=/models/tokenizer \
#     harmlock-backend

FROM python:3.12-slim

ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY backend/requirements.txt ./

# Install CPU PyTorch wheel first (override TORCH_INDEX_URL if targeting CUDA),
# then install the remaining backend and ML dependencies.
RUN pip install --upgrade pip \
 && pip install --index-url "${TORCH_INDEX_URL}" "torch>=2.2.0" \
 && pip install -r requirements.txt

COPY backend/__init__.py backend/database.py backend/models.py backend/schemas.py backend/security.py backend/auth_router.py backend/evidence_reports_router.py backend/main.py backend/youtube_integration.py ./
COPY backend/ml_service ./ml_service
COPY youtube_search_service.py youtube_comment_service.py youtube_reply_service.py youtube_detection_pipeline.py ./

RUN useradd --create-home --shell /bin/bash harmlock \
 && chown -R harmlock:harmlock /app
USER harmlock

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
