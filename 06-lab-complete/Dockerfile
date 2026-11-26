# ============================================================
# Production Dockerfile — multi-stage, non-root
# ============================================================

# Stage 1: builder — chỉ để cài dependencies
FROM python:3.11-slim AS builder

WORKDIR /build
COPY requirements.txt .
# --prefix: gom toàn bộ package vào /install để copy sang stage sau
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# Stage 2: runtime — image thật được deploy
FROM python:3.11-slim AS runtime

RUN useradd --create-home --uid 10001 appuser

WORKDIR /app

# /usr/local nằm sẵn trong đường tìm package của Python, user nào cũng đọc được
COPY --from=builder /install /usr/local
COPY app/ ./app/
COPY utils/ ./utils/

USER appuser

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8000

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.getenv('PORT', '8000') + '/health', timeout=3)" || exit 1

# exec: uvicorn thay chỗ shell và là PID 1, nên nhận được SIGTERM khi `docker stop`.
# --timeout-graceful-shutdown 8: chờ request đang chạy, vẫn xong trước hạn 10s của Docker.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 2 --timeout-graceful-shutdown 8 --no-access-log"]
