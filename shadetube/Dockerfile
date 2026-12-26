ARG BUILD_FROM=ghcr.io/home-assistant/base:latest
FROM $BUILD_FROM
RUN apk add --no-cache python3 py3-pip ffmpeg nodejs
RUN python3 -m venv /venv \
 && /venv/bin/pip install --no-cache-dir fastapi "uvicorn[standard]" httpx yt-dlp yt-dlp-ejs ytmusicapi numpy
COPY app /app
COPY run.sh /run.sh
RUN chmod a+x /run.sh
CMD ["/run.sh"]
