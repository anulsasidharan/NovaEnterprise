# Backend Dockerfile — Phase 14 (P14-4)
FROM python:3.12-slim

WORKDIR /app

# Install system dependencies (curl needed for healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first (layer caching)
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source
COPY backend/ ./backend/
COPY agents/ ./agents/
COPY rag/ ./rag/
COPY memory/ ./memory/
COPY integrations/ ./integrations/
COPY sample_data/ ./sample_data/

# Create data directory for SQLite and memory.db
RUN mkdir -p data

ENV PYTHONPATH=/app \
    LLM_PROVIDER=fake \
    VECTOR_STORE=memory \
    GRAPH_STORE=memory \
    USE_FAKE_REDIS=true

EXPOSE 8001

CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8001"]
