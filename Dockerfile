# Hugging Face Spaces (Docker SDK, free CPU). Listens on 7860, runs as uid 1000.
FROM node:20-bookworm-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
# The rewrite destination is baked in at build time, so set it here too.
ENV WORKER_URL=http://127.0.0.1:8787 NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.11-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg libglib2.0-0 ca-certificates curl \
 && rm -rf /var/lib/apt/lists/*
# Node 20 runtime for `next start`, copied from the node image.
COPY --from=web /usr/local/bin/node /usr/local/bin/node
COPY --from=web /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    FFMPEG=/usr/bin/ffmpeg FFPROBE=/usr/bin/ffprobe \
    SC_DATA_DIR=/home/user/app/data \
    HF_HOME=/home/user/.cache/huggingface \
    SC_WHISPER_MODEL=base \
    WORKER_URL=http://127.0.0.1:8787 \
    NEXT_TELEMETRY_DISABLED=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860
WORKDIR /home/user/app

COPY --chown=user worker/requirements.txt worker/requirements.txt
RUN pip install --no-cache-dir --user -r worker/requirements.txt

COPY --chown=user . .
COPY --chown=user --from=web /web/.next web/.next
COPY --chown=user --from=web /web/node_modules web/node_modules
RUN mkdir -p data "$HF_HOME" \
 && python -m worker.fetch_models

EXPOSE 7860
CMD ["bash", "deploy/start-cloud.sh"]
