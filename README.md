# ShadeTube for Home Assistant

A Home Assistant take on [ShadeTube](https://github.com/shadesofdeath/ShadeTube): search YouTube Music
and play it on any HA speaker. Two parts:

| Part | Folder | What it does |
|------|--------|--------------|
| Add-on | `shadetube/` | Search (ytmusicapi), audio proxy (yt-dlp), web UI in the HA sidebar |
| Integration + card | `custom_components/shadetube/` | A `media_player.shadetube` entity with a queue, a `shadetube.search` service and a Lovelace card |

## Install

1. **Add-on**: Settings → Add-ons → Add-on Store → ⋮ → Repositories → add this repo's URL. Install **ShadeTube**.
   In *Configuration* set `base_url` to the address your speakers use to reach HA, e.g. `http://192.168.1.10:8099`. Start it.
2. **Integration**: copy `custom_components/shadetube` into `/config/custom_components/` (or add the repo to HACS as a custom repository), restart HA.
   Settings → Devices & services → Add integration → **ShadeTube**. Enter the same URL and pick your speaker.
3. **Card**: the card loads automatically. Add it to a dashboard:
   ```yaml
   type: custom:shadetube-card
   entity: media_player.shadetube
   ```

## Spotify library (optional)
The app's web UI can show your Spotify playlists, saved albums and liked songs and play them from matching YouTube Music recordings.
It uses Spotify's official login (PKCE), not the unofficial web-player cookie method.

1. Create an app at <https://developer.spotify.com/dashboard>. Redirect URI: `http://127.0.0.1:8099/callback`. Tick **Web API**.
2. Paste its Client ID into the app option `spotify_client_id`, save, restart the app.
3. In the web UI open **Spotify**, click **Connect Spotify**, approve, then copy the address of the page that fails to load and paste it back.

Spotify's limits for new developer apps: the app owner needs Premium, up to five authorised users, and only playlists you own or collaborate on return their tracks.

## Use from automations
```yaml
service: media_player.play_media
target: { entity_id: media_player.shadetube }
data:
  media_content_type: music
  media_content_id: "Daft Punk Get Lucky"   # free text: plays the top match
```
Add `enqueue: add` to queue instead of playing now.

## Notes
- Speakers must reach `base_url` over your LAN. Cast, Sonos, DLNA, and Music Assistant-backed players work with plain HTTP audio.
- yt-dlp breaks when YouTube changes; the add-on upgrades it on every start, so restart it if playback fails.
- Not included from the Windows app: Spotify library login, EQ/crossfade, downloads, lyrics, stats.
- For personal use. Streaming YouTube audio this way is against YouTube's terms.
