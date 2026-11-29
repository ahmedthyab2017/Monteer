# دَبْلَة — Dabla Full Visual Studio · دار الإبداع للحلول البرمجية
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg chromium nodejs npm fonts-noto-core fonts-noto-color-emoji \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt package.json ./
RUN pip install --no-cache-dir -r requirements.txt && npm install --omit=dev --silent
COPY server ./server
COPY web ./web
COPY assets ./assets
ENV CHROME_PATH=/usr/bin/chromium DABLA_DATA=/app/data DABLA_NODE_MODULES=/app/node_modules \
    X264_PRESET=veryfast PYTHONUNBUFFERED=1 PORT=8080
EXPOSE 8080
CMD ["sh", "-c", "uvicorn server.app:app --host 0.0.0.0 --port ${PORT:-8080}"]
