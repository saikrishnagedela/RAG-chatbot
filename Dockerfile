# =============================================================
# Netflix-RAG — production Dockerfile (multi-stage)
# Stage 1: build the React frontend (Vite)
# Stage 2: Python runtime + serve everything via Flask + gunicorn
# =============================================================

# ----- Stage 1: React build -----
FROM node:20-alpine AS react-build
WORKDIR /web
COPY frontend-react/package.json frontend-react/package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY frontend-react/ ./
RUN npm run build
# → /web/dist contains the static React bundle

# ----- Stage 2: Python runtime -----
FROM python:3.11-slim

# System dependencies.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential gcc libpq-dev curl ca-certificates \
        && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python deps (cached layer).
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# App source.
COPY . .

# Bring in the React build from stage 1.
COPY --from=react-build /web/dist /app/frontend-react/dist

# Pre-download the sentence-transformer model (best-effort).
RUN python -c "from sentence_transformers import SentenceTransformer; \
    SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')" \
    || echo "[WARN] could not pre-download model — will retry at runtime"

RUN mkdir -p /app/vector_db /app/embeddings /app/dataset /app/charts /app/database

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
  CMD curl -fsS http://localhost:5000/health || exit 1

CMD ["gunicorn", "-w", "3", "-k", "gthread", "--threads", "4", \
     "-b", "0.0.0.0:5000", "--timeout", "120", \
     "--access-logfile", "-", "--error-logfile", "-", \
     "backend.app:app"]
