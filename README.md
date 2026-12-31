# SpotTube for Home Assistant

A Home Assistant take on [ShadeTube](https://github.com/shadesofdeath/ShadeTube): search music, play it on any Home Assistant speaker,
and put the music video (or a live visualiser) on a tablet. It started as a port of ShadeTube and has grown from there.

Repo: <https://github.com/melhaipau/ShadeAssistant>

## What it does

- **Plays music on your speakers.** Search YouTube Music and play on any `media_player` (HomePods, Cast, Sonos, DLNA, Music Assistant...).
  The audio is streamed through the app, so speakers only need to reach it over your network.
- **Search for songs, albums and playlists.** Open an album or playlist, play it, shuffle it, or play from any song.
  Search history is remembered. A playlist found in search can be saved to **Playlists** with **Save to my playlists**.
- **Spotify library without Premium** (optional). Browse your Spotify playlists, saved albums, liked songs, new releases and
  Spotify's own shelves. Songs play from the matching YouTube Music recording. Like songs and save albums, synced back to Spotify.
- **A visible queue** that moves on to the next song by itself, per speaker, and survives restarts.
- **Music videos** that follow what's playing, with automatic audio-to-video sync, full screen and an **Auto full screen** mode.
- **Visualisers for songs with no video:** a live **Equaliser** or a **Soundscope**-style kaleidoscope, driven by the song's own audio.
- **Party mode:** guests scan a QR code and add songs to the queue from their own phones.
- **Touch layout** for wall tablets, with a Now playing page.
- **Stop and clear all speakers** in one tap (player bar, Queue page, Now playing page, plus a Home Assistant button).

## Parts

| Part | Folder | What it does |
|------|--------|--------------|
| App (add-on) | `shadetube/` | Search (ytmusicapi), audio and video proxy (yt-dlp, ffmpeg), the web UI in the HA sidebar |
| Integration + card | `custom_components/shadetube/` | A `media_player.spottube` entity with a queue, services (`shadetube.search`, `shadetube.stop_all`), a **Stop and clear all speakers** button entity and a Lovelace card |

## Install

1. **App**: Settings → Apps (Add-ons) → Store → ⋮ → Repositories → add this repo's URL. Install **SpotTube**.
   In *Configuration* set `base_url` to the address your speakers use to reach Home Assistant, e.g. `http://192.168.1.11:8099`. Start it.
2. **Integration**: add this repo to HACS as a custom repository (or copy `custom_components/shadetube` into `/config/custom_components/`), restart HA.
   Settings → Devices & services → Add integration → **SpotTube**. Enter the same URL and pick your speaker.
3. **Card** (optional): it loads automatically. Add it to a dashboard:
   ```yaml
   type: custom:shadetube-card
   entity: media_player.spottube
   ```

**Updating:** upload the new files to GitHub, then Settings → Apps → SpotTube → Check for updates → Update. Changes to the integration
also need a HACS update and a Home Assistant restart. `shadetube/CHANGELOG.md` is shown in Home Assistant when you update.
The version is shown at the bottom of the web UI's sidebar.

**Entity name:** a new setup creates `media_player.spottube`. If you set it up on an older version, your player may have a long ID such as
`media_player.shadetube_01m99m6n…`. To get a tidy one, open Settings → Devices & services → SpotTube → the entity → ⚙ → Entity ID
and change it (then use the new ID in cards and automations).

## Playing music

- Pick a speaker in the player bar, search, and press play. Press **+** to queue a song. Play and queue buttons are on the left of each row.
- Playing a song inside an album, playlist or Liked Songs queues the rest after it.
- The **Queue** page shows what's playing and what's next, with remove, play now and clear. Queues are per speaker.
- **HomePods / AirPlay:** if a speaker refuses the normal audio format, SpotTube retries with an MP3 version and remembers that for the speaker.
- **Speaker groups:** a group is tried as one player first; if that fails, SpotTube starts each member itself (the members aren't locked in sync).
- If a speaker starts playing something that isn't SpotTube's (for example someone uses Siri), SpotTube lets go of that speaker instead of fighting it.

### Search, albums and playlists

Search shows **Albums**, **Playlists** and **Songs**. Opening a playlist from search shows **Save to my playlists**: saved playlists appear on the
**Playlists** page under "Saved from search", with or without Spotify connected. These are kept inside SpotTube (they are YouTube Music
playlists, not created in your Spotify account). The album page shows the album you're listening to from the now-playing area too.

### Liking songs and saving albums (Spotify)

Each song row has a heart (and the player bar has one for what's playing): it adds the song to your Spotify **Liked Songs**,
and removes it again. Album pages have **Add to library**. Both sync to your other Spotify apps. Songs from YouTube Music search are matched
to Spotify by title and artist; if there's no confident match you get a message instead of a wrong song being liked.

## Spotify library (optional, no Premium needed)

It signs in the way the ShadeTube app does: with your `sp_dc` cookie from open.spotify.com, exchanged for a web-player token
and used against Spotify's internal Pathfinder API. No developer app, no Premium.

1. Log in at <https://open.spotify.com> in your browser.
2. Developer tools (F12) → Application/Storage → Cookies → `https://open.spotify.com` → copy the `sp_dc` value.
3. In the app's web UI open **Spotify**, paste it and click **Connect**.

The Home page mirrors ShadeTube's: a grid of Liked Songs and recent playlists/albums, then **New releases**, **Coming soon**
(the first load scans your followed artists in the background and fills in over a minute or two, then refreshes every 12 hours),
Spotify's own shelves when Spotify returns them for your account, and **Your albums**. Shelves scroll with left/right buttons.
If a shelf is missing, open `<app-url>/api/spotify/home?debug=true` to see which sections Spotify sent.

Notes: this isn't an official Spotify feature and breaks Spotify's terms; it can stop working when Spotify changes things
(the app re-learns query hashes and the rotating signing secret on its own, but not every change). The cookie is a login for your
account, stored in the app's private `/data` folder. Changing your Spotify password signs it out.

## Music video

The video button in the player bar opens a panel with the song's music video. The sound still plays on your speaker; the video is
silent and the page keeps it on the speaker's position. The **Video** entry in the sidebar opens it as a full page.

**Choosing the video:** SpotTube looks at many candidates from YouTube Music and prefers the **official music video**, then the **most viewed**
one that fits. It skips covers, live versions, remixes, slowed or sped-up edits and reactions, and checks the title, artist and length match.
If there's no real video it falls back to the most viewed lyric video, visualiser or official-audio video. Only if there is none of those does a
song count as having no video.

**Sync:** the app lines the video up with the song automatically (it compares the two soundtracks, like ShadeTube does) and remembers the result.
The **− / +** buttons adjust for your speaker's delay, once per speaker in that browser.

**Full screen and Auto:** full screen is the button in the panel (or double-click the picture), with play/pause, previous and next that hide when
the mouse is still. **Auto** (button on the panel, or "Auto full screen video" on the Now playing and Video pages) goes full screen by itself with each song:
the video, or the visualiser if the song has none. It uses a window-sized view that needs no tap.

**Quality:** the **SD / HD** button on the video panel switches between 480p (the default on touch screens, easy on a tablet) and up to 720p (the default on computers).

**Slow starts:** a video can take a while to start. The title shows "loading video…" and SpotTube keeps waiting, only switching to a smaller picture if
nothing arrives, and showing an error only after a minute. If a device can't play the video, the panel says why, and offers "Tap to start the video"
when the browser blocks autoplay.

### Visualisers for songs with no video

Songs without a music video show their cover and a live visualiser. Switch between them under the picture (or tap the picture); the choice is remembered per device.

- **Equaliser:** 24-32 bars with peak markers.
- **Soundscope:** a big, spinning, mirrored kaleidoscope with fading trails, in the spirit of the old PlayStation CD player's Soundscope.
  Bass drives the zoom and spin, beats send out rings, mids make it wobble and the highs shift the colours.

The song plays on a speaker, so the page can't listen to it. SpotTube analyses the song's audio once (32 bands, 20 times a second) and the page draws
from the speaker's position, so the visuals follow the real music and stop when you pause. If the analysis fails, the equaliser moves with a gentle animation.

## Tablets and touch screens

On touch devices the buttons, rows and menus are larger, the shelves swipe, and tapping the song in the player bar opens a
**Now playing** page (big cover, controls, volume, "Up next" you can tap). To show SpotTube in a dashboard, add a **Panel (1 card)**
view with a Webpage card for `http://<your HA IP>:8099`.

## Party mode (guests add songs with a QR code)

Open **Party** in the sidebar, choose the speaker the guests' songs should play on, and turn it on. A QR code appears; **Show big on screen** fills the screen with it
(good for a wall tablet). Guests on your Wi-Fi scan it, enter a name and get a simple page where they can search, add songs and see what's playing and up next.

- Guests **can** only: search, add songs, see the queue. **They can't** skip, pause, change volume, clear the queue or see your Spotify.
- **Rules** (on the Party page): songs per guest in a number of minutes (default 3 in 10), a limit on waiting guest songs (30; your own queued songs don't count), and a longest song (10 minutes). The same song can't be queued twice.
  The limit is per guest and per phone address, so clearing the browser doesn't give a fresh allowance.
- Songs show "added by <name>" in the queue. They go in after your next song (and after guest songs already waiting there), so your own queue carries on after them. If nothing is playing, the first guest song starts it.
- **Make a new code** at any time: the old QR code and link stop working at once. Turning party mode off does the same for guests, without changing the code.
- The QR code points at `base_url` (for example `http://192.168.1.11:8099/guest?t=...`), so set that to an address guests' phones can reach. Guests must be on a network that can reach it
  (your normal Wi-Fi, or a guest network if your router lets it reach Home Assistant).
- **Security:** the QR code carries a secret, so only people who see it can add songs. But the full SpotTube controls are on the same port, and anyone who knows that address can open them.
  If that matters, turn on **lock_admin** in the app configuration: the controls then only work from Home Assistant (the sidebar panel and the integration), while guests and your speakers
  still work. A tablet that opens SpotTube directly at `http://<ip>:8099` is locked out when it's on; open SpotTube from the Home Assistant sidebar instead.

## Stopping everything

The square **Stop and clear all speakers** button in the player bar (every page), and the buttons on the Queue and Now playing pages, stop every speaker
that is playing SpotTube and empty every queue. In Home Assistant:

- a button entity, **SpotTube Stop and clear all speakers**, for dashboards;
- the action `shadetube.stop_all`, e.g. in an automation (say, at bedtime).

## Use from automations

```yaml
service: media_player.play_media
target: { entity_id: media_player.spottube }
data:
  media_content_type: music
  media_content_id: "Daft Punk Get Lucky"   # free text: plays the top match
```
Add `enqueue: add` to queue instead of playing now.

## Troubleshooting

- **Playback fails or videos are slow:** yt-dlp breaks when YouTube changes; the app upgrades it (and its `yt-dlp-ejs` solver script) on every start, so restart it.
  The log lines "Signature solving failed" / "n challenge solving failed" mean the solver script is missing, which makes video links slow or missing.
- **The tablet screen goes white while the music plays:** use the **SD** setting on the video panel (the default on touch screens) and keep the app up to date; the visualisers are drawn small and stretched to spare the tablet's graphics memory.
  If the log shows `Error running node process (returncode: -9)`, the machine ran out of memory while solving YouTube's puzzle; close other heavy add-ons or give the host more RAM.
- **The web UI looks old after an update** (no version in the sidebar, new buttons missing): the browser or app is showing a saved copy. Clear its cache once:
  Chrome → Ctrl+Shift+Delete → "Cached images and files"; Home Assistant app → Settings → Companion app → Troubleshooting → Reset frontend cache;
  Fully Kiosk → Clear Cache. From version 0.14.3 the page is no longer saved, so this shouldn't come back.
- **"Sign in to confirm you're not a bot" in the log:** YouTube sometimes refuses the app's lookups. SpotTube retries and falls back to the normal picture, but if it keeps happening, export a
  `cookies.txt` from a browser that is logged in to YouTube (a "cookies.txt" browser extension does this) and put it at `share/spottube/cookies.txt` in your Home Assistant `share` folder.
  SpotTube copies and uses it automatically. Use a spare Google account if you'd rather not use your main one.
- **A speaker refuses a song right after another stopped** (log: "The data provided is invalid", or a 502 when you press play): speakers often refuse commands for a few seconds after finishing or being stopped.
  SpotTube retries the same song (3 more times, 3 seconds apart) rather than skipping it or failing; the song then starts a few seconds late.
- **Speakers play something at random:** use **Stop and clear all speakers**. Rooms no longer resume their last song after a restart.
- **See what the app is doing:** the app log prints "SpotTube watcher", "SpotTube sync" and fallback lines; `<app-url>/api/debug/rooms` shows each speaker's state.
- Speakers must reach `base_url` over your LAN.

## Tests

They run offline: `python3 tests/test_spotify_web.py`, `test_watcher.py`, `test_align.py`, `test_videopick.py`, `test_viz.py`, `test_party.py`, `test_guest.py`.

## Credits and notes

- Based on [ShadeTube](https://github.com/shadesofdeath/ShadeTube) by shadesofdeath (Spotify sign-in method, home page layout, video sync idea).
- Built on yt-dlp, ytmusicapi and ffmpeg.
- For personal use. Streaming YouTube audio and video this way is against YouTube's terms, and the Spotify sign-in is against Spotify's.
- Not included from the Windows app: crossfade/EQ settings, downloads, lyrics, stats.
