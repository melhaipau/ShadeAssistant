# Changelog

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
