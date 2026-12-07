FROM node:22-slim AS client
WORKDIR /client
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts
COPY scripts/build_client.mjs scripts/build_client.mjs
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-noto-core fontconfig && rm -rf /var/lib/apt/lists/*
COPY requirements.txt requirements.lock ./
RUN pip install -r requirements.txt
COPY app ./app
COPY --from=client /client/app/static/vendor/supabase.js ./app/static/vendor/supabase.js
COPY scripts ./scripts
RUN mkdir -p /usr/local/share/fonts/studio && cp app/static/fonts/*.ttf /usr/local/share/fonts/studio/ && fc-cache -f
RUN useradd --create-home --uid 10001 studio && mkdir -p /app/data && chown -R studio:studio /app
USER studio
ARG RELEASE_COMMIT=unknown
ENV RELEASE_COMMIT=$RELEASE_COMMIT DATA_DIR=/app/data
EXPOSE 10000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD python scripts/health_check.py --base-url http://127.0.0.1:${PORT:-10000}
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1"]
