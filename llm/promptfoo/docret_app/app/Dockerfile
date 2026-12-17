# Reuses the ExampleCo app image for its Python, CPU torch, Chroma, sentence-transformers and the baked-in
# MiniLM embedding model: builds in seconds, offline, and shares ~2.6 GB of layers instead of adding them.
# So keep the sample_app-support-app image (build it with `docker compose build` in ../sample_app if missing).
FROM sample_app-support-app:latest
WORKDIR /app
RUN rm -rf /app/*
COPY . .
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
EXPOSE 8080
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
