#!/usr/bin/with-contenv bashio
export BASE_URL="$(bashio::config 'base_url')"
export APP_VERSION="$(bashio::addon.version)"
export DEFAULT_PLAYER="$(bashio::config 'default_player')"
# YouTube changes often; keep yt-dlp fresh on every start
/venv/bin/pip install -q -U yt-dlp || bashio::log.warning "yt-dlp update failed, using bundled version"
bashio::log.info "SpotTube starting on :8099 (base_url=${BASE_URL:-unset})"
exec /venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8099 --app-dir /app
