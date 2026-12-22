# SpotTube for Home Assistant

A Home Assistant take on [ShadeTube](https://github.com/shadesofdeath/ShadeTube): search YouTube Music
and play it on any HA speaker. Two parts:

| Part | Folder | What it does |
|------|--------|--------------|
| Add-on | `shadetube/` | Search (ytmusicapi), audio proxy (yt-dlp), web UI in the HA sidebar |
| Integration + card | `custom_components/shadetube/` | A `media_player.spottube` entity with a queue, a `shadetube.search` service and a Lovelace card |

## Install

1. **Add-on**: Settings → Add-ons → Add-on Store → ⋮ → Repositories → add this repo's URL. Install **SpotTube**.
   In *Configuration* set `base_url` to the address your speakers use to reach HA, e.g. `http://192.168.1.10:8099`. Start it.
2. **Integration**: copy `custom_components/shadetube` into `/config/custom_components/` (or add the repo to HACS as a custom repository), restart HA.
   Settings → Devices & services → Add integration → **SpotTube**. Enter the same URL and pick your speaker.
3. **Card**: the card loads automatically. Add it to a dashboard:
   ```yaml
   type: custom:shadetube-card
   entity: media_player.spottube
   ```

## Spotify library (optional, no Premium needed)
The web UI can show your Spotify playlists, saved albums and liked songs and play them from matching YouTube Music recordings.
It signs in the way the Windows ShadeTube app does: with your `sp_dc` cookie from open.spotify.com, exchanged for a web-player token
and used against Spotify's internal Pathfinder API. No developer app, no Premium.

1. Log in at <https://open.spotify.com> in your browser.
2. Developer tools (F12) → Application/Storage → Cookies → `https://open.spotify.com` → copy the `sp_dc` value.
3. In the app's web UI open **Spotify**, paste it and click **Connect**.

Notes: this isn't an official Spotify feature and breaks Spotify's terms; it can stop working when Spotify changes things
(the app re-learns query hashes and the rotating signing secret on its own, but not every change). The cookie is a login for your
account, stored in the app's private `/data` folder. Changing your Spotify password signs it out.
The signing secret is read at runtime from the SpotTube author's published list, with a built-in fallback.
Playlist track counts aren't shown (the library list doesn't include them).
The Home page mirrors ShadeTube's: a grid of Liked Songs, pinned and recently played playlists/albums on top, then
**New releases** (last two weeks, from artists you follow), **Coming soon** (announced releases; the first load scans your
followed artists in the background and fills in over a minute or two, then refreshes every 12 hours), Spotify's own shelves
(Made For You, Daily Mixes...) when Spotify returns them for your account, and **Your albums**.
If a shelf is missing, open `<addon-url>/api/spotify/home?debug=true` to see exactly which sections Spotify sent; the add-on
log also prints this once per start.

Tests for the Spotify client run offline: `python3 tests/test_spotify_web.py`.

## Queue
Press **+** on a song to queue it, or Play on a song inside an album, playlist or Liked Songs to queue the rest after it.
The **Queue** page (sidebar, or the queue button in the player bar) shows what's playing and what's next, with remove, play now
and clear. The player bar shows the next song and a count. Queues are per speaker and survive an app restart (playback is not resumed).

## Use from automations
```yaml
service: media_player.play_media
target: { entity_id: media_player.spottube }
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


## Liking songs and saving albums

Each song row has a heart (and the player bar has one for what's playing): it adds the song to your Spotify **Liked Songs**,
and removes it again. Album pages have an **Add to library** button that saves the album to your Spotify library. Both sync to
your other Spotify apps. Songs and albums from YouTube Music search are matched to Spotify by title and artist; if no
confident match is found you'll get a message instead of a wrong song being liked. The play / add-to-queue buttons sit on the left of each row.

## Music video

The video button in the player bar opens a small panel with the song's official music video. The sound still plays on your
speaker; the video is silent and the page keeps it on the speaker's position. The add-on finds the video through YouTube Music
(the song's linked video, else a search) and streams it from YouTube through the add-on at up to 720p. The add-on lines the video up with the song automatically (it compares the two soundtracks, like ShadeTube does) and remembers the result. The **− / +**
buttons then adjust for your speaker's delay, once per speaker in that browser; for a song that can't be matched they nudge that song only. Songs without a music video show "No music video found". The video plays in the web UI only, not on the speaker.

The video also has **full screen** (button in the panel, or double-click the picture) with play/pause, previous and next that hide
when the mouse is still, and the **Video** entry in the sidebar opens it as a full page.

## Tablets and touch screens

On touch devices the buttons, rows and menus are larger, the shelves swipe, and tapping the song in the player bar opens a
**Now playing** page (big cover, controls, volume, "Up next" you can tap). To show SpotTube in a dashboard, add a **Panel (1 card)**
view with a Webpage card for `http://<your HA IP>:8099`.

If the video doesn't play on a device, the panel says why (for example "error 4: format not supported"). It first retries
with a smaller 480p picture, and shows "Tap to start the video" if the browser blocks autoplay.

**Auto full screen video:** turn it on with the **Auto** button on the video panel, or the "Auto full screen video" button on the Now playing
and Video pages. When a song has a music video the page switches to a full-window video by itself, and it closes again when the next song has none.
(Browsers only allow their own full screen after a tap, so this uses a window-sized view that needs no tap. If you've started the browser's
full screen yourself, it also leaves it when a song has no video.) The exit button in the video's corner leaves it for the current song.

## Changelog

`shadetube/CHANGELOG.md` is what Home Assistant shows in Settings → Apps → SpotTube (Changelog) and when you update.

**Entity name:** a new setup creates `media_player.spottube`. If you set it up on an older version, your player may have a long ID such as
`media_player.shadetube_01m99m6n…`. To get a tidy one, open **Settings → Devices & services → SpotTube → the entity → ⚙ → Entity ID** and change it
(then use the new ID in cards and automations).

## Stopping everything

The **Stop and clear all speakers** button (Queue and Now playing pages) stops every speaker that is playing SpotTube and empties every queue.
In Home Assistant, the action `shadetube.stop_all` does the same, e.g. as a dashboard button or an automation (say, at bedtime).
