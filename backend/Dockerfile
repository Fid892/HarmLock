# HarmLock FastAPI Backend + ML Inference Runtime (Linux / CPU)
# Build from the REPOSITORY ROOT (required for root-level youtube_*.py modules):
#   docker build -f backend/Dockerfile -t harmlock-backend .
#
# Run with external PostgreSQL config and optional read-only ML artifacts
# (never bake .env files, credentials, or model weights into the image):
#   docker run --rm -p 8000:8000 \
#     --env-file backend/.env \
#     -e DB_HOST=host.docker.internal \
#     -v /path/to/harmlock_artifacts:/models:ro \
#     -e HARMLOCK_MODEL_PATH=/models/best_model.pt \
#     -e HARMLOCK_TOKENIZER_PATH=/models/tokenizer \
#     harmlock-backend
#
# Note: Inside a container, DB_HOST=localhost refers to the container itself,
# not the host machine. Use DATABASE_URL or a reachable PostgreSQL hostname.

FROM python:3.12-slim

ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app/backend

COPY backend/requirements.txt ./

# Install CPU PyTorch wheel first (override TORCH_INDEX_URL if targeting CUDA),
# then install the remaining backend and ML dependencies.
RUN pip install --upgrade pip \
 && pip install --index-url "${TORCH_INDEX_URL}" "torch>=2.2.0" \
 && pip install -r requirements.txt

# Copy root-level YouTube integration modules (resolved via parents[1] in search_router.py)
COPY youtube_search_service.py \
     youtube_comment_service.py \
     youtube_reply_service.py \
     youtube_detection_pipeline.py \
     /app/

# Copy all required backend runtime modules and ML service package
COPY backend/main.py \
     backend/database.py \
     backend/models.py \
     backend/schemas.py \
     backend/security.py \
     backend/auth_router.py \
     backend/search_models.py \
     backend/search_schemas.py \
     backend/search_storage.py \
     backend/search_classification.py \
     backend/search_router.py \
     backend/monitoring_models.py \
     backend/monitoring_router.py \
     backend/notification_models.py \
     backend/notification_service.py \
     backend/notification_router.py \
     ./
COPY backend/ml_service ./ml_service

RUN useradd --create-home --shell /bin/bash harmlock \
 && chown -R harmlock:harmlock /app
USER harmlock

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
