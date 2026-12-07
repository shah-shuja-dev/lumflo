# LumFlo web + worker image. CPU-only; opencv-headless and numpy<2 so
# onnxruntime (pinned to the spike's version) loads. ffmpeg gives cv2 its RTSP
# reader. Models and fixtures are mounted at runtime, not baked in.
FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend

COPY backend/requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt \
        "numpy<2" onnxruntime==1.23.2 opencv-python-headless psutil onnx

COPY backend /app/backend

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend \
    DJANGO_SETTINGS_MODULE=lumflo.settings

EXPOSE 8000
CMD ["daphne", "-b", "0.0.0.0", "-p", "8000", "lumflo.asgi:application"]
