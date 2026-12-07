#!/usr/bin/with-contenv bashio
export BASE_URL="$(bashio::config 'base_url')"
export DEFAULT_PLAYER="$(bashio::config 'default_player')"
export SPOTIFY_CLIENT_ID="$(bashio::config 'spotify_client_id')"
# YouTube changes often; keep yt-dlp fresh on every start
/venv/bin/pip install -q -U yt-dlp || bashio::log.warning "yt-dlp update failed, using bundled version"
bashio::log.info "ShadeTube starting on :8099 (base_url=${BASE_URL:-unset})"
exec /venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8099 --app-dir /app
