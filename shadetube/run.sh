#!/usr/bin/with-contenv bashio
export BASE_URL="$(bashio::config 'base_url')"
# newer Home Assistant calls add-ons "apps"; fall back to the old name on older versions
export APP_VERSION="$(bashio::app.version 2>/dev/null || bashio::addon.version)"
export DEFAULT_PLAYER="$(bashio::config 'default_player')"
export LOCK_ADMIN="$(bashio::config 'lock_admin')"
# YouTube changes often; keep yt-dlp fresh on every start
/venv/bin/pip install -q -U yt-dlp yt-dlp-ejs || bashio::log.warning "yt-dlp update failed, using bundled version"
bashio::log.info "SpotTube starting on :8099 (base_url=${BASE_URL:-unset})"
exec /venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8099 --app-dir /app
