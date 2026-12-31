# Changelog

## 0.19.2
- Party mode: guest songs now go into the queue after your next song (and after any guest songs already waiting there), instead of at the very end. Your own queue carries on after them.

## 0.19.1
- Party mode: the queue limit now only counts songs guests added. Before, your own queued songs (for example a whole playlist) counted too, so guests saw "the queue is full" straight away.

## 0.19.0
- **Party mode: guests add songs with a QR code.** New **Party** page in the sidebar. Turn it on, pick the speaker, and show the QR code (or press "Show big on screen" to fill the tablet with it). Anyone on your Wi-Fi scans it, types a name, searches and adds songs to the queue from their own phone. A guest can only search, see what's playing and next, and add songs: no skipping, no volume, no access to your Spotify or settings.
- Rules you control: songs per guest in a time window (default 3 in 10 minutes), a queue limit, and a longest song length. The same song can't be added twice, and a guest who clears their browser doesn't get a fresh allowance on the same phone. Songs show "added by <name>" in the queue. "Make a new code" stops the old QR code working straight away.
- If nothing is playing, the first guest song starts by itself (and is retried if the speaker is busy).
- New app option **lock_admin** (off by default). Turn it on to make the full SpotTube controls reachable only from Home Assistant, so guests who know the address can't open the main app. Guests and speakers keep working. A tablet that opens SpotTube directly at the app's address (not through Home Assistant) is locked out when this is on.
- The app has its own small QR code generator, so nothing extra is installed.

## 0.18.2
- Fix: pressing play (on a song, or the play button in the player bar) right after stopping or clearing the speakers could fail with an error ("502 Bad Gateway" in the log) because the speaker refuses new commands for a few seconds. Playing a song now retries up to 3 more times, 3 seconds apart, and the player bar's play button retries too, so it just starts a few seconds late instead of failing.

## 0.18.1
- Fix: after a song finished, the next few songs could be skipped one after another with "The data provided is invalid or could not be processed". A speaker that has only just finished a song can refuse the next command for a few seconds, and each refusal used to throw that song away. SpotTube now tries the same song again (up to 3 more times, 3 seconds apart) and only gives up after that, keeping the song at the front of the queue and pausing for 15 seconds before the next attempt.

## 0.18.0
- Fix for the tablet freezing on a white screen while the music keeps playing. The visualisers were being drawn at the tablet's full screen resolution, 60 times a second, which can overwhelm its graphics memory. They are now drawn at a smaller size (and about 30 times a second on touch screens) and stretched up, which looks the same but is far lighter.
- New **SD / HD** button on the video panel. Touch screens now start with the lighter 480p picture; tap it for HD (up to 720p). Computers start with HD. Your choice is remembered per device.
- The log showed the video solver (Node) being killed for lack of memory ("returncode: -9"). Video lookups now run one at a time so they don't pile up on a small machine.
- Songs sent to a speaker no longer include an empty artist or album, which a speaker could refuse ("The data provided is invalid"), causing the next few songs to be skipped.

## 0.17.5
- Fix: the error "couldn't play the video (error 4)" could appear even though the video was available. The log showed YouTube refusing the smaller 480p copy with "Sign in to confirm you're not a bot" while the normal copy worked. Now, if the smaller copy is refused, SpotTube serves the normal one, the page goes back to the normal picture if the small one fails, and a refused lookup is retried once.
- Optional: if YouTube keeps asking for a sign-in, put a `cookies.txt` exported from a logged-in browser at `share/spottube/cookies.txt` (the Home Assistant "share" folder). SpotTube uses it automatically (copied first, never changed). This needs the app to be rebuilt, so update it from the store as usual.

## 0.17.4
- Fix for "This device couldn't play the video (error 4: format not supported)". Video choice is now limited to plain downloadable H.264 MP4 files (no streaming playlists, no AV1), the file type is sent correctly, and the smaller 480p fallback is an all-in-one MP4 that every device plays.
- The add-on log now prints which video format it picked ("SpotTube video ..."), so a stubborn case can be diagnosed.

## 0.17.3
- Fix for touch screens: the Equaliser / Soundscope buttons (and the Auto button) were squeezed to the width of an icon button and overlapped each other. They now keep their natural width and sit side by side.

## 0.17.2
- Soundscope is now much bigger: it fills the whole video area (and spills past the edges), with the caption and switch on top.
- More movement: it zooms and kicks on every bass beat, spins faster, sends out rings on beats, wobbles with the mids, and has a second, smaller layer turning the opposite way.

## 0.17.1
- Fix: in full screen, the Equaliser / Soundscope switch and caption were hidden under the player controls at the bottom. They now sit above the controls.

## 0.17.0
- **Soundscope visualiser.** A second look for songs with no music video, inspired by the old PlayStation CD player's Soundscope: a spinning, mirrored kaleidoscope with fading trails that reacts to the song. Bass makes it bigger and faster, the highs shift the colours.
- A switch under the picture ("Equaliser" / "Soundscope") picks which one you see; tapping the picture also switches. Your choice is remembered on that device.

## 0.16.2
- Fix for slow or failing music videos (and some slow songs): the log showed "Signature solving failed" and "n challenge solving failed" from yt-dlp. SpotTube had no copy of the script yt-dlp needs to solve YouTube's puzzles, so YouTube gave out throttled (slow) or missing video links. The app now installs that script (the `yt-dlp-ejs` package, updated on every start) and lets yt-dlp download it as a backup. After updating, those warnings should be gone from the log and videos should start much faster.

## 0.16.1
- Fix: a music video that was slow to start could show "The video isn't loading (network 2, ready 1)" with a small square at the top of the page, even though it was still on its way. SpotTube now waits for a slow start (the title shows "loading video…") and only switches to the smaller picture if nothing at all has arrived after 12 seconds. The message appears only after a full minute. If the video arrives late, the message goes away on its own.
- The video's address is now looked up as soon as the video is found, so videos start sooner.

## 0.16.0
- **Equaliser for songs with no music video.** Instead of a blank "No music video" note, the video view now shows the cover and a live graphic equaliser. SpotTube analyses the song's audio once and draws 24-32 bars that follow the song's position on your speaker; they drop to zero when you pause. (If the analysis fails, the bars move with a gentle animation instead.)
- Auto full screen now stays up for songs without a video and shows the equaliser, so a tablet display never drops back to the normal page between songs.

## 0.15.1
- **Save to my playlists**: open a playlist you found in search and press the new "Save to my playlists" button. It then appears on the Playlists page under "Saved from search" (press the button again to remove it). Works with or without Spotify connected. These saved playlists live in SpotTube; they are not created in your Spotify account.

## 0.15.0
- Search now also finds **playlists** (YouTube Music's own and community ones) and shows them in a row under Albums. Open one to see its songs, press Play or Shuffle, or play from any song.

## 0.14.3
- Fix: the SpotTube page could keep showing an old cached copy after an update (no version label, no new buttons such as the stop button). The page is now never cached and its script and style files are requested with the version number, so a new version always loads fresh.

## 0.14.2
- **Stop and clear all speakers** is now a square stop button in the player bar at the bottom of SpotTube, on every page, next to the queue button. It stops every speaker playing SpotTube and empties all queues.
- Home Assistant: a new button entity "SpotTube Stop and clear all speakers" (`button.spottube_stop_and_clear_all_speakers`, or similar) you can put on any dashboard or in an automation. This part needs the HACS update and a Home Assistant restart.

## 0.14.0
- Music videos: SpotTube now looks at many candidate videos instead of taking the first one. It prefers the **official music video**, then the **most viewed** one, and leaves out lyric videos, visualisers, official-audio uploads, covers, live versions, remixes, slowed/sped-up edits and similar. A video must match the song's title and artist and its length (within 45 seconds).
- If a song has no real music video, SpotTube falls back to the most viewed lyric video, visualiser or official-audio video (covers, live versions, remixes etc. are still never used). Only if there is none of those does it show "No music video for this song".

## 0.13.2
- Removed the harmless "bashio::addon.version is deprecated" warning from the log (the app now asks for its version the new way, and falls back to the old way on older Home Assistant).

## 0.13.1
- Fixed: after an update the page could keep showing the old version (for example no "Stop and clear all speakers" button), because the browser or the Home Assistant app kept a saved copy. The add-on now tells browsers to re-check its files every time.
- The sidebar now shows the version of the page you're looking at (and the app's, if they differ), so you can tell at a glance whether you have the latest.

## 0.13.0
- New: **Stop and clear all speakers** (on the Queue page and the Now playing page). It stops every speaker that is playing SpotTube and empties every queue. There is also a Home Assistant action, `shadetube.stop_all`, for dashboards and automations.
- Fixed: speakers starting something different by themselves. After a restart the add-on no longer treats an old song as still playing, and it now notices when a speaker has been given something that isn't SpotTube (Siri, Apple Music, another app) and lets go of its queue instead of taking over again when that ends. A song a speaker never started is dropped after 2 minutes.

## 0.12.2
- The log no longer fills up with a line for every check of what's playing (`GET /api/now`). Everything else, such as plays, errors and the watcher's notes, is still logged.

## 0.12.1
- Groups of speakers (a Home Assistant media player group, such as a group of HomePods): if the group refuses a song, the add-on now starts each speaker in the group itself, and remembers to do that for this group. Pause, volume and next still go to the group. Speakers started this way aren't locked together, so they can be a fraction of a second apart.
- Speaker memory (MP3 and group handling) is now kept in one file, `speaker_flags.json`.

## 0.12.0
- HomePods and other AirPlay speakers: if a speaker refuses a song ("The command to the player failed"), the add-on now sends it again as MP3 (converted on the fly, which these speakers accept) and remembers that speaker, so later songs go straight to MP3.
- The add-on log says when it does this.

## 0.11.2
- The video sync now uses much less memory (it works through the audio in small blocks and listens to a little less of each song), so it is less likely to overload a small Home Assistant device such as a Raspberry Pi.

## 0.11.1
- The Home Assistant player now belongs to a "SpotTube" device, so a new setup gets the tidy entity ID `media_player.spottube` instead of a long one. Existing setups keep their current ID (rename it under the entity's settings if you like).

## 0.11.0
- Better video sync: the add-on now compares the song's audio with the music video's own soundtrack and works out exactly where the song sits in the video (like ShadeTube does), including videos with a long intro or an edited middle. This is done once per song and remembered.
- The panel shows "syncing…" while it works (a few seconds the first time), then "auto +0.0s".
- The − / + buttons now adjust for your speaker's delay, once per speaker, so you no longer have to nudge every song. Songs that can't be matched automatically still use per-song nudging.
- The picture eases back into step for small drifts instead of jumping.
- This update installs one extra Python package (numpy), so the first update takes a little longer.

## 0.10.2
- Fixed: a song without a music video no longer leaves a frozen white screen when the video is full screen. The video screen now stays up and shows the cover with "No music video for this song", and the next song with a video carries on from there.
- Auto full screen still closes by itself on a song with no video (it only leaves the browser's own full screen, started with the button, up for the cover, because closing that from code froze some tablets).
- Video code no longer stops working if a device lacks a full screen feature.

## 0.10.1
- Fixed: the next song in the queue now starts more reliably when a song ends. It no longer depends on the speaker reporting an exact position: it also counts how long the song has actually been playing, and handles speakers that go to idle, off or standby, or stop paused at the end.
- The add-on log now says what it sees at the end of each song (lines starting "SpotTube watcher"), and `/api/debug/rooms` shows the current state, to help if a speaker still doesn't move on.

## 0.10.0
- New: **Auto full screen video**. When a song has a music video the page goes full-window by itself, and it closes again when the next song has none.
- Turn it on with the **Auto** button on the video panel, or the button on the Now playing and Video pages.
- Fixed: the video is now looked up even while the panel is hidden, and the Video page keeps the picture in step with the speaker.

## 0.9.0
- New: touch layout for tablets and phones: bigger buttons and rows, swipeable shelves, a bigger search box.
- New: **Now playing** page (tap the song in the bottom bar): big cover, controls, volume, like, and a tappable Up next list.
- Video: if a device can't play the picture, it retries with a smaller 480p one, shows "Tap to start the video" when autoplay is blocked, and says what went wrong instead of a white screen.

## 0.8.1
- New: full screen for the video (button or double-click) with play/pause, previous and next that hide when idle.
- New: media controls on the video panel.
- New: **Video** tab in the sidebar.

## 0.8.0
- New: music videos. The video button in the player bar shows the song's official music video, silent, in step with the speaker, with −/+ buttons to nudge the sync.

## 0.7.0
- Play and add-to-queue buttons moved to the left of each song.
- New: heart buttons to like songs (Spotify Liked Songs), including the song that is playing.
- New: **Add to library** on album pages (syncs to Spotify).

## 0.6.0
- Search now shows albums as well as songs, and album pages open from search.
- The album name under the playing song opens that album.

## 0.5.1
- Shelves have left/right buttons instead of a scroll bar.
- Search remembers your last searches (Recent searches, with remove and clear).

## 0.5.0
- Renamed to **SpotTube**.
- Home page now follows ShadeTube: quick-access grid, New releases, Coming soon, Spotify's own shelves and Your albums.
- Added a diagnostic view at `/api/spotify/home?debug=true` for missing shelves.

## 0.4.0
- Spotify sign-in without Premium (the `sp_dc` cookie method), with your playlists, albums, liked songs and a home feed.
- The play queue is visible: a Queue page with next up, jump and remove, and "Next:" in the player bar.

## 0.1.0 – 0.3.0
- First versions: search YouTube Music, play on Home Assistant speakers, the Home Assistant integration and card, install fixes, and the new look.
